"""DevAdvisoryTeam API: one FastAPI app, run by Vercel as a Python function.

Modes: "auto" (router picks up to 3 advisors), "team" (same, then Amara merges),
"orchestrator" (Amara alone: what's next / on track), or one advisor id. The router sends
meme / trending questions to Jonas (trend scout, web search); he can also be picked directly.

Owner-only: every route except /api/login and the cron route needs the X-App-Password
header with APP_PASSWORD. The cron route needs "Authorization: Bearer <CRON_SECRET>".

Routes (all under /api):
  POST   /api/login                    {password}                        -> 204 or 401
  GET    /api/experts                                                    -> roster + whether storage is on
  POST   /api/analyze                  {message}                         -> NLTK + spaCy analysis and routing
  POST   /api/chat                     {message, mode, history, conversation_id?}
                                       -> analysis, routing, answers, merged plan, proposals, conversation_id
  GET    /api/resources                                                  -> links parsed from docs/resources.md
  GET    /api/conversations                                              -> saved chats, newest first
  GET    /api/conversations/{id}                                         -> one chat with messages + proposals
  DELETE /api/conversations/{id}
  GET    /api/project                                                    -> project file + pending proposals
  PUT    /api/project                  {app_idea?, stage?, ...}          -> saved project
  POST   /api/proposals/{id}/approve   {value?}  (value = edited value)  -> project
  POST   /api/proposals/{id}/dismiss
  GET    /api/notebook                                                   -> Jonas's entries, newest first
  POST   /api/notebook/run                                               -> new entry (manual run)
  GET    /api/cron/jonas               (Vercel cron, Bearer CRON_SECRET)  -> new entry (scheduled run)
Locally (not on Vercel) it also serves public/ so `uvicorn api.index:app` is all you need.
"""
import asyncio
import hmac
import logging
import os
import sys
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import Depends, FastAPI, Header, HTTPException  # noqa: E402
from fastapi.responses import Response  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from advisor import memory, notebook, storage  # noqa: E402
from advisor.agents import DIRECT, load_agent, public_roster  # noqa: E402
from advisor.claude_client import ask  # noqa: E402
from advisor.nlp import analyze  # noqa: E402
from advisor.router import route  # noqa: E402
from advisor.resources import load_resources  # noqa: E402

log = logging.getLogger("devadvisoryteam")

MAX_MESSAGE_CHARS = 2000
MAX_HISTORY = 6
MAX_EXPERTS = int(os.environ.get("MAX_EXPERTS", "3"))
ORCH = "orchestrator"
CRON_DEDUP_HOURS = 6  # a repeated cron delivery within this window doesn't run Jonas twice

# Whole-team mode: advisors write short input for Amara's merge instead of a full answer,
# so several answers plus the merge stay well inside max_tokens.
TEAM_INPUT_NOTE = (
    "<team_mode>\n"
    "Your answer is input for Amara (Chief of Staff), who merges it with the other advisors' input "
    "into one plan for the founder. Write brief input: about 150 words at most, 2-4 concrete points "
    "from your stage only. No greeting, no hand-offs or \"ask another advisor\" lines, and no "
    "stage/milestone block; Amara adds that.\n"
    "</team_mode>"
)

app = FastAPI(title="DevAdvisoryTeam", docs_url=None, redoc_url=None)


# ---------- password gate (owner only) ----------
def _password_ok(pw: str | None) -> bool:
    """Only APP_PASSWORD opens the gate (GUEST_KEY is ignored). An empty submission never matches."""
    expected = os.environ.get("APP_PASSWORD", "")
    if not expected:
        raise HTTPException(500, "APP_PASSWORD is not configured on the server.")
    if not pw:
        return False
    return hmac.compare_digest(pw.encode(), expected.encode())


def require_password(x_app_password: str | None = Header(default=None)) -> None:
    if not _password_ok(x_app_password):
        raise HTTPException(401, "Wrong password")


def _cron_ok(authorization: str | None) -> bool:
    """Vercel cron sends "Authorization: Bearer <CRON_SECRET>". Unset secret = always refused."""
    secret = os.environ.get("CRON_SECRET", "")
    if not secret or not authorization:
        return False
    return hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode())


def _require_storage() -> None:
    if not storage.available():
        raise HTTPException(503, "No database is connected. Set DATABASE_URL (Neon) in Vercel.")


# ---------- request models ----------
class LoginIn(BaseModel):
    password: str = Field(max_length=200)


class AnalyzeIn(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)
    speaker: str | None = Field(default=None, max_length=80)


class ChatIn(AnalyzeIn):
    mode: str = "auto"  # "auto" | "team" | "orchestrator" | an advisor id (incl. the trend scout)
    history: list[Turn] = Field(default_factory=list)
    conversation_id: str | None = Field(default=None, max_length=64)


class ProjectIn(BaseModel):
    app_idea: str | None = None
    stage: int | None = None
    next_milestone: str | None = None
    deadlines: list[str] | None = None
    key_decisions: list[str] | None = None


class ApproveIn(BaseModel):
    value: Any = None  # edited value (list fields: the edited item)


# ---------- helpers ----------
def _render_history(history: list[Turn]) -> str:
    lines = []
    for t in history[-MAX_HISTORY:]:
        who = "User" if t.role == "user" else (t.speaker or "Advisor")
        lines.append(f"{who}: {t.content.strip()}")
    return "\n\n".join(lines)


def _user_content(message: str, history: list[Turn], analysis: dict, project_block: str = "") -> str:
    s = analysis["nltk"]["sentiment"]
    ents = ", ".join(f'{e["text"]} ({e["label"]})' for e in analysis["spacy"]["entities"]) or "none"
    parts = []
    if project_block:
        parts.append(project_block)
    if history:
        parts.append(f"<conversation_so_far>\n{_render_history(history)}\n</conversation_so_far>")
    parts.append(
        "<nlp_analysis>\n"
        f"sentiment: {s['label']} (compound {s['compound']:+.2f})\n"
        f"entities: {ents}\n"
        f"keywords: {', '.join(w for w, _ in analysis['nltk']['keywords']) or 'none'}\n"
        "</nlp_analysis>"
    )
    parts.append(f"<question>\n{message.strip()}\n</question>")
    return "\n\n".join(parts)


def _routing_for(mode: str, analysis: dict) -> list[dict]:
    if mode in DIRECT:
        return [{"id": mode, "score": None, "reason": "picked by you"}]
    if mode in ("auto", "team"):
        return route(analysis, MAX_EXPERTS)
    raise HTTPException(400, f"Unknown mode: {mode}")


def _display_content(res: dict) -> str:
    """Answer text plus its web sources (shown and saved together)."""
    sources = "\n".join(
        f"- [{s['title'].replace('[', '').replace(']', '')}]({s['url']})" for s in res.get("sources") or []
    )
    return (res.get("text") or "") + (f"\n\n**Sources**\n{sources}" if sources else "")


def _load_project() -> dict | None:
    if not storage.available():
        return None
    try:
        return storage.get_project()
    except Exception:  # database down: answer without the project file
        log.exception("could not load project")
        return None


def _strip_updates(res: dict) -> list[dict]:
    """Remove <project_update> blocks from an answer; return the raw updates."""
    if not res.get("text"):
        return []
    res["text"], raw = memory.extract_updates(res["text"])
    return raw


def _title(message: str) -> str:
    t = " ".join(message.split())
    return t if len(t) <= 60 else t[:57].rstrip() + "…"


def _save_chat(body: ChatIn, answers: list[dict], merged: dict | None, reasons: dict,
               amara: dict | None, raw_updates: list[dict], project: dict | None) -> tuple[str | None, list[dict]]:
    """Save the user message and the answers; create proposals from Amara's updates."""
    cid = body.conversation_id
    if not cid or not storage.conversation_exists(cid):
        cid = storage.create_conversation(_title(body.message), body.mode)

    def as_msg(a: dict) -> dict:
        return {"role": "assistant", "agent_id": a["id"], "speaker": a["display_name"], "content": a["content"],
                "meta": {"reason": reasons.get(a["id"], "")}}

    msgs = [{"role": "user", "content": body.message.strip()}]
    owners: list[dict] = []  # answer dicts, aligned with msgs[1:]
    if merged and not merged.get("error"):
        inputs = [{"id": a["id"], "speaker": a["display_name"], "content": a["content"], "error": a.get("error"),
                   "reason": reasons.get(a["id"], "")} for a in answers]
        msgs.append(as_msg(merged) | {"meta": {"merged": True, "reason": "", "inputs": inputs}})
        owners.append(merged)
    else:
        for a in answers:
            if not a.get("error"):
                msgs.append(as_msg(a))
                owners.append(a)
    ids = storage.add_messages(cid, body.mode, msgs)

    proposals = []
    if amara is not None and raw_updates and project is not None:
        msg_id = next((mid for mid, o in zip(ids[1:], owners) if o is amara), None)
        for p in memory.proposals_from(raw_updates, project):
            proposals.append(memory.public(storage.create_proposal(p, cid, msg_id)))
    return cid, proposals


# ---------- routes ----------
@app.post("/api/login", status_code=204)
def login(body: LoginIn) -> Response:
    if not _password_ok(body.password):
        raise HTTPException(401, "Wrong password")
    return Response(status_code=204)


@app.get("/api/experts", dependencies=[Depends(require_password)])
def experts() -> dict:
    return {"experts": public_roster(), "max_experts": MAX_EXPERTS, "storage": storage.available()}


@app.post("/api/analyze", dependencies=[Depends(require_password)])
def analyze_route(body: AnalyzeIn) -> dict:
    analysis = analyze(body.message)
    return {"analysis": analysis, "routing": route(analysis, MAX_EXPERTS)}


@app.post("/api/chat", dependencies=[Depends(require_password)])
async def chat(body: ChatIn) -> dict:
    analysis = analyze(body.message)
    routing = _routing_for(body.mode, analysis)
    content = _user_content(body.message, body.history, analysis)

    agents = [load_agent(r["id"]) for r in routing]
    will_merge = body.mode == "team" and len(agents) >= 2
    project = _load_project() if will_merge or any(a["id"] == ORCH for a in agents) else None
    # Only Amara sees the project file.
    amara_content = _user_content(body.message, body.history, analysis,
                                  memory.project_block(project) if project is not None else "")

    def content_for(agent: dict) -> str:
        if will_merge:
            return f"{content}\n\n{TEAM_INPUT_NOTE}"
        return amara_content if agent["id"] == ORCH else content

    results = await asyncio.gather(
        *(ask(a["system_prompt"], content_for(a), a["web_search_max_uses"], a["max_tokens"]) for a in agents)
    )
    answers = [
        {"id": a["id"], "display_name": a["display_name"], **res} for a, res in zip(agents, results)
    ]

    merged = None
    good = [a for a in answers if a.get("text")]
    if will_merge and len(good) >= 2:
        orch = load_agent(ORCH)
        bundle = "\n\n".join(
            f'<answer advisor="{a["display_name"]}" id="{a["id"]}">\n{a["text"]}\n</answer>' for a in good
        )
        merge_prompt = (
            f"{amara_content}\n\n<advisor_answers>\n{bundle}\n</advisor_answers>\n\n"
            "Merge step: write the team's single plan from these answers, following your instructions."
        )
        merged = {"id": orch["id"], "display_name": orch["display_name"], **await ask(orch["system_prompt"], merge_prompt, 0, orch["max_tokens"])}

    # Amara's proposed project updates: stripped from every answer, kept only from Amara's.
    amara, raw_updates = None, []
    for a in answers + ([merged] if merged else []):
        raw = _strip_updates(a)
        if a["id"] == ORCH and (a is merged or not merged):
            amara, raw_updates = a, raw
    for a in answers + ([merged] if merged else []):
        a["content"] = _display_content(a)
        a.pop("search_urls", None)

    reasons = {r["id"]: r["reason"] for r in routing}
    conversation_id, proposals, saved = None, [], False
    if storage.available():
        try:
            conversation_id, proposals = _save_chat(body, answers, merged, reasons, amara, raw_updates, project)
            saved = True
        except Exception:
            log.exception("could not save chat")
    if amara is not None:
        amara["proposals"] = proposals

    return {"mode": body.mode, "analysis": analysis, "routing": routing, "answers": answers, "merged": merged,
            "conversation_id": conversation_id, "saved": saved}


@app.get("/api/resources", dependencies=[Depends(require_password)])
def resources() -> dict:
    return {"sections": load_resources()}


# ---------- chat history ----------
@app.get("/api/conversations", dependencies=[Depends(require_password)])
def conversations() -> dict:
    _require_storage()
    return {"conversations": storage.list_conversations()}


@app.get("/api/conversations/{cid}", dependencies=[Depends(require_password)])
def conversation(cid: str) -> dict:
    _require_storage()
    conv = storage.get_conversation(cid)
    if conv is None:
        raise HTTPException(404, "Chat not found")
    by_msg: dict[str, list] = {}
    for p in storage.list_proposals(message_ids=[m["id"] for m in conv["messages"]]):
        by_msg.setdefault(p["message_id"], []).append(memory.public(p))
    for m in conv["messages"]:
        m["proposals"] = by_msg.get(m["id"], [])
    return conv


@app.delete("/api/conversations/{cid}", status_code=204, dependencies=[Depends(require_password)])
def delete_conversation(cid: str) -> Response:
    _require_storage()
    if not storage.delete_conversation(cid):
        raise HTTPException(404, "Chat not found")
    return Response(status_code=204)


# ---------- project memory ----------
@app.get("/api/project", dependencies=[Depends(require_password)])
def project() -> dict:
    _require_storage()
    return {"project": storage.get_project(), "stages": memory.STAGES,
            "pending": [memory.public(p) for p in storage.list_proposals(status="pending")]}


@app.put("/api/project", dependencies=[Depends(require_password)])
def update_project(body: ProjectIn) -> dict:
    _require_storage()
    try:
        values = memory.clean_project(body.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return {"project": storage.save_project(values)}


@app.post("/api/proposals/{pid}/approve", dependencies=[Depends(require_password)])
def approve(pid: str, body: ApproveIn | None = None) -> dict:
    _require_storage()
    p = storage.get_proposal(pid)
    if p is None:
        raise HTTPException(404, "Proposal not found")
    if p["status"] != "pending":
        raise HTTPException(409, f"This proposal was already {p['status']}.")
    try:
        value, final_new = memory.resolve(p, storage.get_project(), body.value if body else None)
    except memory.StaleProposal as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    updated = storage.approve_proposal(pid, p["field"], value, final_new)
    if updated is None:
        raise HTTPException(409, "This proposal was already resolved.")
    return {"project": updated, "proposal": memory.public(storage.get_proposal(pid))}


@app.post("/api/proposals/{pid}/dismiss", dependencies=[Depends(require_password)])
def dismiss(pid: str) -> dict:
    _require_storage()
    p = storage.get_proposal(pid)
    if p is None:
        raise HTTPException(404, "Proposal not found")
    if not storage.dismiss_proposal(pid):
        raise HTTPException(409, f"This proposal was already {p['status']}.")
    return {"proposal": memory.public(storage.get_proposal(pid))}


# ---------- Jonas's Notebook ----------
@app.get("/api/notebook", dependencies=[Depends(require_password)])
def notebook_entries() -> dict:
    _require_storage()
    return {"entries": storage.list_notebook_entries()}


async def _run_jonas(trigger: str) -> dict:
    try:
        return await notebook.run(trigger)
    except notebook.NotebookError as e:
        raise HTTPException(502, str(e)) from None


@app.post("/api/notebook/run", dependencies=[Depends(require_password)])
async def notebook_run() -> dict:
    _require_storage()
    return {"entry": await _run_jonas("manual")}


@app.get("/api/cron/jonas")
async def cron_jonas(authorization: str | None = Header(default=None)) -> dict:
    if not _cron_ok(authorization):
        raise HTTPException(401, "Unauthorized")
    _require_storage()
    if storage.recent_entry_exists("scheduled", CRON_DEDUP_HOURS):
        return {"skipped": True, "reason": f"a scheduled run already happened in the last {CRON_DEDUP_HOURS} hours"}
    return {"entry": await _run_jonas("scheduled")}


# Local dev only: Vercel serves public/ itself.
if not os.environ.get("VERCEL"):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="static")
