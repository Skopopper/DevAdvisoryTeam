"""SkoDevTeam API: one FastAPI app, run by Vercel as a Python function.

Modes: "auto" (router picks up to 3 advisors), "team" (same, then Amara merges),
"orchestrator" (Amara alone: what's next / on track), or one advisor id. The router sends
meme / trending questions to Jonas (trend scout, web search); he can also be picked directly.

Owner-only: every route except /api/login and the cron route needs the X-App-Password
header with APP_PASSWORD. The cron route needs "Authorization: Bearer <CRON_SECRET>".

Routes (all under /api):
  POST   /api/login                    {password}                        -> 204 or 401
  GET    /api/experts                                                    -> roster + whether storage is on
  POST   /api/analyze                  {message, mode?, history?}        -> NLTK + spaCy analysis and routing
  POST   /api/chat                     {message, mode, history, conversation_id?}
                                       -> analysis, routing, answers, merged plan, proposals, conversation_id
  GET    /api/resources                                                  -> links parsed from docs/resources.md
  GET    /api/conversations                                              -> saved chats, newest first
  GET    /api/conversations/{id}                                         -> one chat with messages + proposals
  DELETE /api/conversations/{id}
  GET    /api/projects                                                   -> active + archived projects
  POST   /api/projects                 {name, app_idea?, ...}            -> new project
  GET    /api/projects/{id}                                              -> project + pending cards
  PUT    /api/projects/{id}            {name?, app_idea?, notes_raw?...} -> saved project
  POST   /api/projects/{id}/archive | /restore                           (no delete in this version)
  POST   /api/projects/{id}/notes/tidy                                   -> tidy card (Amara, 1 AI call)
  GET    /api/projects/{id}/notes/archive                                -> archived raw/old compact notes
  POST   /api/promote                  {conversation_id | idea_id}       -> promote card (Amara, 1 AI call)
  POST   /api/proposals/{id}/approve   {value?}  (value = edited card)   -> project (field, promote or tidy card)
  POST   /api/proposals/{id}/dismiss
  GET    /api/ideas | POST /api/ideas | PUT /api/ideas/{id}              -> the ideas shelf
  POST   /api/ideas/from-notebook/{item_id} | /api/ideas/from-message/{message_id}
  GET    /api/notebook                                                   -> Jonas's items, one per trend, newest first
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

from advisor import addressing, depth, numbered, drafts, ideas, links, memory, notebook, storage  # noqa: E402
from advisor.agents import DIRECT, FOUNDER_NAME, load_agent, public_roster  # noqa: E402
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

app = FastAPI(title="SkoDevTeam", docs_url=None, redoc_url=None)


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


def _projects_ready() -> bool:
    if not storage.available():
        return False
    try:
        return storage.new_schema_ready()
    except Exception:
        log.exception("could not check the database schema")
        return False


def _require_projects() -> None:
    """Projects, ideas and the flat notebook need the phase A tables."""
    _require_storage()
    if not storage.new_schema_ready():
        raise HTTPException(503, "Projects and ideas are unavailable: the database update failed. "
                                 "Chat still works; see the server log.")


def _active_project(pid: str) -> dict:
    _require_projects()
    p = storage.get_project_by_id(pid)
    if p is None:
        raise HTTPException(404, "Project not found")
    if p["status"] != "active":
        raise HTTPException(409, "This project is archived. Restore it first.")
    return p


# ---------- request models ----------
class LoginIn(BaseModel):
    password: str = Field(max_length=200)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)
    speaker: str | None = Field(default=None, max_length=80)


class AnalyzeIn(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    mode: str = "auto"  # "auto" | "team" | "orchestrator" | an advisor id (incl. the trend scout)
    history: list[Turn] = Field(default_factory=list)  # /api/analyze uses it only to resolve "rerun"


class ChatIn(AnalyzeIn):
    conversation_id: str | None = Field(default=None, max_length=64)
    project_id: str | None = Field(default=None, max_length=64)  # None = brainstorm (no project file)
    idea_id: str | None = Field(default=None, max_length=64)     # chosen after a "revisit" lookup


class ProjectIn(BaseModel):
    name: str | None = None
    notes_raw: str | None = None
    app_idea: str | None = None
    stage: int | None = None
    next_milestone: str | None = None
    deadlines: list[str] | None = None
    key_decisions: list[str] | None = None


class ApproveIn(BaseModel):
    value: Any = None  # edited value (list fields: the edited item; promote/tidy cards: the edited object)


class PromoteIn(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=64)
    idea_id: str | None = Field(default=None, max_length=64)


class IdeaIn(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    summary: str | None = Field(default=None, max_length=2000)
    status: str | None = None


# ---------- helpers ----------
def _render_history(history: list[Turn]) -> str:
    lines = []
    for t in history[-MAX_HISTORY:]:
        who = FOUNDER_NAME if t.role == "user" else (t.speaker or "Advisor")
        lines.append(f"{who}: {t.content.strip()}")
    return "\n\n".join(lines)


def _user_content(message: str, history: list[Turn], analysis: dict, extra_blocks: str = "") -> str:
    s = analysis["nltk"]["sentiment"]
    ents = ", ".join(f'{e["text"]} ({e["label"]})' for e in analysis["spacy"]["entities"]) or "none"
    parts = []
    if extra_blocks:
        parts.append(extra_blocks)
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


def _chat_project(project_id: str | None) -> dict | None:
    """The active project for this chat, or None (brainstorm). Only Amara ever sees it."""
    if not project_id or not storage.available():
        return None
    try:
        if not storage.new_schema_ready():
            return None
        p = storage.get_project_by_id(project_id)
    except Exception:  # database down: answer without a project file
        log.exception("could not load project")
        return None
    if p is None:
        raise HTTPException(404, "Project not found")
    if p["status"] != "active":
        raise HTTPException(409, "This project is archived. Restore it, or switch to Brainstorm.")
    return p


def _revisit(body: "ChatIn") -> tuple[dict | None, list[dict]]:
    """(idea to attach, ambiguous matches). A plain database search; no AI call."""
    if not _projects_ready():
        return None, []
    try:
        if body.idea_id:
            idea = storage.get_idea(body.idea_id)
            return (idea if idea and idea["status"] != "dropped" else None), []
        if not ideas.wants_revisit(body.message):
            return None, []
        found = ideas.find_matches(body.message)
    except Exception:
        log.exception("idea lookup failed")
        return None, []
    return (found[0], []) if len(found) == 1 else (None, found)


ADDRESSED_REASON = "addressed by name (keyword routing skipped)"
RERUN_REASON = "rerun of your previous message"
NO_RERUN_TEXT = "There's no previous message in this chat to rerun. Type your question and I'll route it."


def _resolve(body: "AnalyzeIn") -> dict:
    """Name addressing and "rerun", checked before keyword routing. No AI call.

    Returns {"message", "history", "mode", "ids", "rerun"}, or {"no_previous": True} for a rerun
    with nothing to rerun. Name addressing applies in Auto and Whole team modes (in a single-advisor
    mode the picked advisor answers) and to a rerun. A rerun re-sends the previous user message in
    this chat (the command's own words are not routed) through Auto routing, or to the advisors the
    command addresses ("Amara, rerun that").
    """
    ids, rest = addressing.addressed(body.message)
    out = {"message": body.message, "history": body.history, "mode": body.mode, "ids": [], "rerun": False}
    if addressing.is_rerun(rest):
        for i in range(len(body.history) - 1, -1, -1):
            turn = body.history[i]
            if turn.role == "user" and not addressing.is_rerun(addressing.addressed(turn.content)[1]):
                prev_ids, _ = addressing.addressed(turn.content)
                return {"message": turn.content, "history": body.history[:i], "rerun": True,
                        "mode": "team" if body.mode == "team" and len(ids) >= 2 else "auto",
                        "ids": (ids or prev_ids)[:MAX_EXPERTS]}
        return {"no_previous": True}
    # A numbered reply ("1) yes 2) done") to a list in the last advisor reply: every number is paired
    # with its list item in code, in every mode, so no advisor guesses which item a number means.
    pairing = numbered.find(rest, body.history)
    if pairing and pairing.get("ambiguous"):  # the number fits more than one list: ask, don't guess
        return {**out, "which_list": pairing}
    out["pairing"] = pairing
    if body.mode in ("auto", "team"):
        out["ids"] = ids[:MAX_EXPERTS]  # a name at the start wins
        if not out["ids"] and pairing:
            if pairing["owned"]:  # items start with owners: item N goes to the owner of item N
                out["numbered"] = numbered.plan(body.message, body.history, MAX_EXPERTS)
            elif pairing["writer"]:  # no owners: the advisor who wrote the list answers
                out["ids"] = [pairing["writer"]]
                out["ids_reason"] = numbered.reason(
                    [p for p in pairing["pairs"] if p["list_text"]] or pairing["pairs"], pairing["speaker"])
            # else: normal routing below; the pairs still go to whoever answers
    return out


def _numbered_routing(nplan: dict) -> list[dict]:
    """Owners of the reply's items, then (if items had no owner) normal routing of those items' text."""
    routing = [{"id": aid, "score": None, "reason": numbered.reason(nplan["groups"][aid], nplan["speaker"])}
               for aid in nplan["order"]]
    left = MAX_EXPERTS - len(routing)
    if nplan["unmatched"]:
        text = " ".join(i["answer"] + (" " + i["list_text"] if i["list_text"] else "") for i in nplan["unmatched"])
        ns = numbered._nums(nplan["unmatched"])
        taken = {r["id"] for r in routing}
        extra = [r for r in route(analyze(text), MAX_EXPERTS) if r["id"] not in taken]
        if left > 0 and extra:
            for r in extra[:left]:
                routing.append({**r, "reason": f"item {ns}: no matching owner in {nplan['speaker']}'s list, "
                                               f"routed by keywords · {r['reason']}"})
            nplan["keyword_ids"] = [r["id"] for r in routing[len(nplan["order"]):]]
        else:  # every slot is taken: Amara (or the first owner) gets them and asks one short question
            r = next((r for r in routing if r["id"] == ORCH), routing[0])
            r["reason"] += f" · item {ns}: no matching owner in the list, will ask"
            nplan["keyword_ids"] = [r["id"]]
    return routing


def _routing_after(resolved: dict, analysis: dict) -> list[dict]:
    if resolved.get("numbered"):
        return _numbered_routing(resolved["numbered"])
    if resolved["ids"]:
        reason = resolved.get("ids_reason") or (ADDRESSED_REASON + (f" · {RERUN_REASON}" if resolved["rerun"] else ""))
        return [{"id": i, "score": None, "reason": reason} for i in resolved["ids"]]
    routing = _routing_for(resolved["mode"], analysis)
    if resolved["rerun"]:
        routing = [{**r, "reason": f"{RERUN_REASON} · {r['reason']}"} for r in routing]
    return routing


def _which_list_reply(body: "ChatIn", analysis: dict, found: dict) -> dict:
    """One short question, no AI call: which list a number means when the last reply had several."""
    who = load_agent(found["writer"] or ORCH)
    text = numbered.which_list_text(found)
    return {"mode": body.mode, "analysis": analysis, "notice": True, "merged": None,
            "routing": [{"id": who["id"], "score": None,
                         "reason": f"item {found['n']} fits more than one list: asking which"}],
            "answers": [{"id": who["id"], "display_name": who["display_name"], "text": text, "content": text,
                         "stop_reason": "end_turn"}],
            "conversation_id": None, "saved": False}


def _no_rerun_reply(body: "ChatIn", analysis: dict) -> dict:
    amara = load_agent(ORCH)
    return {"mode": body.mode, "analysis": analysis, "notice": True, "merged": None,
            "routing": [{"id": amara["id"], "score": None, "reason": "rerun: nothing to rerun"}],
            "answers": [{"id": amara["id"], "display_name": amara["display_name"], "text": NO_RERUN_TEXT,
                         "content": NO_RERUN_TEXT, "stop_reason": "end_turn"}],
            "conversation_id": None, "saved": False}


def _brainstorm_reply(body: "ChatIn", analysis: dict) -> dict:
    """Jonas checks in with his newest saved items. No web search and no AI call."""
    items = []
    if _projects_ready():
        try:
            items = storage.list_notebook_items(ideas.CHECKIN_ITEMS)
        except Exception:
            log.exception("could not load notebook items")
    jonas = load_agent("trend-scout")
    text = ideas.checkin_text(items)
    return {"mode": body.mode, "analysis": analysis, "brainstorm": True, "merged": None,
            "routing": [{"id": jonas["id"], "score": None,
                         "reason": "brainstorm check-in: his saved notebook, no web search"}],
            "answers": [{"id": jonas["id"], "display_name": jonas["display_name"], "text": text, "content": text,
                         "stop_reason": "end_turn"}],
            "conversation_id": None, "saved": False}


def _public_proposal(p: dict) -> dict:
    return memory.public(p) if p["kind"] == "field" else drafts.public(p)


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
        cid = storage.create_conversation(_title(body.message), body.mode, project["id"] if project else None)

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
    for mid, owner in zip(ids[1:], owners):
        owner["message_id"] = mid

    proposals = []
    if amara is not None and raw_updates and project is not None:
        msg_id = next((mid for mid, o in zip(ids[1:], owners) if o is amara), None)
        for p in memory.proposals_from(raw_updates, project):
            proposals.append(memory.public(storage.create_proposal(p, cid, msg_id, project["id"])))
    return cid, proposals


# ---------- routes ----------
@app.post("/api/login", status_code=204)
def login(body: LoginIn) -> Response:
    if not _password_ok(body.password):
        raise HTTPException(401, "Wrong password")
    return Response(status_code=204)


@app.get("/api/experts", dependencies=[Depends(require_password)])
def experts() -> dict:
    return {"experts": public_roster(), "max_experts": MAX_EXPERTS, "storage": storage.available(),
            "projects": _projects_ready()}


@app.post("/api/analyze", dependencies=[Depends(require_password)])
def analyze_route(body: AnalyzeIn) -> dict:
    resolved = _resolve(body)
    if resolved.get("no_previous"):
        return {"analysis": analyze(body.message), "routing": [{"id": ORCH, "score": None,
                "reason": "rerun: nothing to rerun"}], "directed": True}
    if resolved.get("which_list"):
        found = resolved["which_list"]
        return {"analysis": analyze(body.message), "directed": True, "routing": [{
            "id": found["writer"] or ORCH, "score": None, "reason": f"item {found['n']} fits more than one list: asking which"}]}
    analysis = analyze(resolved["message"])
    directed = bool(resolved["ids"]) or resolved["rerun"] or bool(resolved.get("numbered"))
    routing = _routing_after(resolved, analysis) if directed else route(analysis, MAX_EXPERTS)
    return {"analysis": analysis, "routing": routing, "directed": directed}


@app.post("/api/chat", dependencies=[Depends(require_password)])
async def chat(body: ChatIn) -> dict:
    resolved = _resolve(body)
    if resolved.get("no_previous"):
        return _no_rerun_reply(body, analyze(body.message))
    if resolved.get("which_list"):
        return _which_list_reply(body, analyze(body.message), resolved["which_list"])
    # q = what the advisors answer: the message itself, or for a rerun the previous message (with the
    # history before it). The founder's own words (body) are what gets saved.
    q = body.model_copy(update={"message": resolved["message"], "history": resolved["history"]})
    analysis = analyze(q.message)
    if ideas.is_brainstorm(q.message):
        return _brainstorm_reply(body, analysis)
    project = _chat_project(body.project_id)  # None = brainstorm: no project file goes to anyone
    idea, choices = _revisit(q)
    if choices:  # several shelf ideas match: ask which, no AI call
        return {"needs_choice": {"message": "Which idea do you want to revisit?",
                                 "options": [{"id": c["id"], "title": c["title"], "summary": c["summary"][:160]}
                                             for c in choices[:6]]}}
    routing = _routing_after(resolved, analysis)
    nplan = resolved.get("numbered")
    pairing = resolved.get("pairing")
    if idea is not None and resolved["mode"] == "auto" and not resolved["ids"] and not nplan:
        routing = [{"id": ORCH, "score": None, "reason": "you asked to revisit a saved idea"}]
    content = _user_content(q.message, q.history, analysis)

    agents = [load_agent(r["id"]) for r in routing]
    will_merge = resolved["mode"] == "team" and len(agents) >= 2 and not pairing  # numbered replies never merge
    # Only Amara sees the active project's file (with its compact notes) and a revisited idea.
    blocks = "\n\n".join(b for b in (memory.project_block(project) if project is not None else "",
                                      ideas.idea_block(idea) if idea is not None else "") if b)
    amara_content = _user_content(q.message, q.history, analysis, blocks)

    go_deeper = depth.wants_depth(q.message)

    def content_for(agent: dict) -> str:
        base = content if will_merge or agent["id"] != ORCH else amara_content
        if nplan:  # only this advisor's items (list item + Skope's answer), plus the normal history
            mine = nplan["groups"].get(agent["id"], [])
            loose = nplan["unmatched"] if agent["id"] in nplan.get("keyword_ids", []) else []
            base = _user_content(numbered.block(mine, nplan["speaker"], loose, agent["id"], nplan["writer"]),
                                 q.history, analysis, blocks if agent["id"] == ORCH else "")
        elif pairing:  # a list without owners (or a name at the start): every pair goes to whoever answers
            base = _user_content(numbered.pairs_block(pairing["pairs"], pairing["speaker"], agent["id"],
                                                      pairing["writer"]),
                                 q.history, analysis, blocks if agent["id"] == ORCH else "")
        notes = [depth.co_advisors_note(agent["id"], agents)]
        if will_merge:
            notes.append(TEAM_INPUT_NOTE)
        if go_deeper:  # after the team note: it lifts that note's length limit for this reply
            notes.append(depth.GO_DEEPER_NOTE)
        return "\n\n".join([base] + [n for n in notes if n])

    # The web fetch tool is attached only when this message contains a link (no link = no tool, no cost).
    # The team merge below never gets it: the advisors already read the page.
    fetch_kw = {"fetch": True} if links.find_urls(q.message) else {}
    results = await asyncio.gather(
        *(ask(a["system_prompt"], content_for(a), a["web_search_max_uses"],
              depth.max_tokens_for(a["max_tokens"], go_deeper), **fetch_kw)
          for a in agents)
    )
    answers = [
        {"id": a["id"], "display_name": a["display_name"], **res} for a, res in zip(agents, results)
    ]
    if nplan and nplan["dropped"] and answers:  # owners over the cap: say so, don't drop items silently
        note = numbered.dropped_note(nplan["dropped"], MAX_EXPERTS)
        answers[-1]["text"] = f"{answers[-1].get('text') or ''}\n\n{note}".strip()

    merged = None
    good = [a for a in answers if a.get("text")]
    if will_merge and len(good) >= 2:
        orch = load_agent(ORCH)
        bundle = "\n\n".join(
            f'<answer advisor="{a["display_name"]}" id="{a["id"]}">\n{a["text"]}\n</answer>' for a in good
        )
        merge_prompt = (
            f"{amara_content}\n\n<advisor_answers>\n{bundle}\n</advisor_answers>\n\n"
            + (f"{depth.GO_DEEPER_NOTE}\n\n" if go_deeper else "")
            + "Merge step: write the team's single plan from these answers, following your instructions."
        )
        merged = {"id": orch["id"], "display_name": orch["display_name"], **await ask(orch["system_prompt"], merge_prompt, 0,
                                                                         depth.max_tokens_for(orch["max_tokens"], go_deeper))}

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

    out = {"mode": body.mode, "analysis": analysis, "routing": routing, "answers": answers, "merged": merged,
           "conversation_id": conversation_id, "saved": saved}
    if resolved["rerun"]:
        out["rerun"] = {"message": q.message}
    return out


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
        if p["kind"] == "field":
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


# ---------- projects ----------
def _view(p: dict) -> dict:
    raw = p["notes_raw"]
    return p | {"notes_chars": len(raw), "tidy_suggested": len(raw) >= memory.NOTES_TIDY_SUGGEST_AT,
                "compact_max": memory.NOTES_COMPACT_MAX}


def _detail(p: dict) -> dict:
    pending = [_public_proposal(x) for x in storage.list_proposals(status="pending", project_id=p["id"])]
    return {"project": _view(p), "stages": memory.STAGES, "pending": pending}


@app.get("/api/projects", dependencies=[Depends(require_password)])
def projects() -> dict:
    _require_projects()
    return {"projects": [_view(p) for p in storage.list_projects("active")],
            "archived": [_view(p) for p in storage.list_projects("archived")], "stages": memory.STAGES}


@app.post("/api/projects", dependencies=[Depends(require_password)], status_code=201)
def create_project(body: ProjectIn) -> dict:
    _require_projects()
    try:
        values = memory.clean_project(body.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    if "name" not in values:
        raise HTTPException(422, "The project needs a name.")
    return _detail(storage.create_project(values))


@app.get("/api/projects/{pid}", dependencies=[Depends(require_password)])
def project(pid: str) -> dict:
    _require_projects()
    p = storage.get_project_by_id(pid)
    if p is None:
        raise HTTPException(404, "Project not found")
    return _detail(p)


@app.put("/api/projects/{pid}", dependencies=[Depends(require_password)])
def update_project(pid: str, body: ProjectIn) -> dict:
    _active_project(pid)
    try:
        values = memory.clean_project(body.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    return {"project": _view(storage.update_project(pid, values))}


@app.post("/api/projects/{pid}/archive", dependencies=[Depends(require_password)])
def archive_project(pid: str) -> dict:
    _require_projects()
    p = storage.set_project_status(pid, "archived")
    if p is None:
        raise HTTPException(404, "Project not found")
    return {"project": _view(p)}


@app.post("/api/projects/{pid}/restore", dependencies=[Depends(require_password)])
def restore_project(pid: str) -> dict:
    _require_projects()
    p = storage.set_project_status(pid, "active")
    if p is None:
        raise HTTPException(404, "Project not found")
    return {"project": _view(p)}


@app.get("/api/projects/{pid}/notes/archive", dependencies=[Depends(require_password)])
def notes_archive(pid: str) -> dict:
    _require_projects()
    if storage.get_project_by_id(pid) is None:
        raise HTTPException(404, "Project not found")
    return {"archive": storage.list_notes_archive(pid)}


@app.post("/api/projects/{pid}/notes/tidy", dependencies=[Depends(require_password)])
async def tidy_notes(pid: str) -> dict:
    p = _active_project(pid)
    if not p["notes_raw"].strip():
        raise HTTPException(422, "There are no raw notes to tidy.")
    try:
        draft = await drafts.tidy_notes(p)
    except drafts.DraftError as e:
        raise HTTPException(502, str(e)) from None
    prop = storage.create_proposal({"field": "notes_compact", "op": "set", "item": drafts.notes_hash(p["notes_raw"]),
                                    "old": p["notes_compact"], "new": draft}, project_id=pid, kind="tidy")
    return {"proposal": drafts.public(prop)}


@app.post("/api/promote", dependencies=[Depends(require_password)])
async def promote(body: PromoteIn) -> dict:
    _require_projects()
    if bool(body.conversation_id) == bool(body.idea_id):
        raise HTTPException(422, "Give a conversation_id or an idea_id.")
    cid = None
    if body.conversation_id:
        conv = storage.get_conversation(body.conversation_id)
        if conv is None:
            raise HTTPException(404, "Chat not found")
        kind, ref, text, cid = "conversation", f"conversation:{conv['id']}", drafts.transcript(conv["messages"]), conv["id"]
    else:
        idea = storage.get_idea(body.idea_id)
        if idea is None:
            raise HTTPException(404, "Idea not found")
        kind, ref, text = "idea", f"idea:{idea['id']}", f"{idea['title']}\n{idea['summary']}"
    try:
        draft = await drafts.draft_project(kind, text)
    except drafts.DraftError as e:
        raise HTTPException(502, str(e)) from None
    prop = storage.create_proposal({"field": "promote", "op": "set", "item": ref, "old": None, "new": draft},
                                   conversation_id=cid, kind="promote")
    return {"proposal": drafts.public(prop)}


# ---------- approving and dismissing cards ----------
def _approve_promote(p: dict, edited) -> dict:
    try:
        draft = drafts.clean_draft(edited if edited is not None else p["new"])
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    kind, _, ref = (p["item"] or "").partition(":")
    project = storage.approve_promote(p["id"], draft, draft, ref if kind == "conversation" else None,
                                      ref if kind == "idea" else None)
    if project is None:
        raise HTTPException(409, "This proposal was already resolved.")
    return {"project": _view(project), "proposal": drafts.public(storage.get_proposal(p["id"]))}


def _approve_tidy(p: dict, edited) -> dict:
    project = _active_project(p["project_id"])
    if drafts.notes_hash(project["notes_raw"]) != p["item"]:
        raise HTTPException(409, "The notes changed since this was drafted. Dismiss it and tidy again.")
    try:
        tidy = drafts.clean_tidy(edited if edited is not None else p["new"], project, capped=edited is None)
        deadlines, decisions = drafts.merged_lists(project, tidy)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    updated = storage.approve_tidy(p["id"], project["id"], tidy["compact"], deadlines, decisions, tidy)
    if updated is None:
        raise HTTPException(409, "This proposal was already resolved.")
    return {"project": _view(updated), "proposal": drafts.public(storage.get_proposal(p["id"]))}


@app.post("/api/proposals/{pid}/approve", dependencies=[Depends(require_password)])
def approve(pid: str, body: ApproveIn | None = None) -> dict:
    _require_storage()
    p = storage.get_proposal(pid)
    if p is None:
        raise HTTPException(404, "Proposal not found")
    if p["status"] != "pending":
        raise HTTPException(409, f"This proposal was already {p['status']}.")
    edited = body.value if body else None
    if p["kind"] == "promote":
        return _approve_promote(p, edited)
    if p["kind"] == "tidy":
        return _approve_tidy(p, edited)
    project = _active_project(p["project_id"]) if p["project_id"] else storage.get_project()
    try:
        value, final_new = memory.resolve(p, project, edited)
    except memory.StaleProposal as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    updated = storage.approve_proposal(pid, p["field"], value, final_new, p["project_id"])
    if updated is None:
        raise HTTPException(409, "This proposal was already resolved.")
    return {"project": _view(updated) if p["project_id"] else updated,
            "proposal": memory.public(storage.get_proposal(pid))}


@app.post("/api/proposals/{pid}/dismiss", dependencies=[Depends(require_password)])
def dismiss(pid: str) -> dict:
    _require_storage()
    p = storage.get_proposal(pid)
    if p is None:
        raise HTTPException(404, "Proposal not found")
    if not storage.dismiss_proposal(pid):
        raise HTTPException(409, f"This proposal was already {p['status']}.")
    return {"proposal": _public_proposal(storage.get_proposal(pid))}


# ---------- ideas shelf ----------
def _idea_title(text: str) -> str:
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    first = first.strip().lstrip("#*>-• ").replace("**", "").strip()
    return first if len(first) <= 80 else first[:77].rstrip() + "…"


@app.get("/api/ideas", dependencies=[Depends(require_password)])
def list_ideas() -> dict:
    _require_projects()
    return {"ideas": storage.list_ideas()}


@app.post("/api/ideas", dependencies=[Depends(require_password)], status_code=201)
def create_idea(body: IdeaIn) -> dict:
    _require_projects()
    title = " ".join((body.title or "").split())
    if not title:
        raise HTTPException(422, "The idea needs a title.")
    return {"idea": storage.add_idea(title[:120], (body.summary or "").strip(), "chat")}


@app.put("/api/ideas/{iid}", dependencies=[Depends(require_password)])
def update_idea(iid: str, body: IdeaIn) -> dict:
    _require_projects()
    values = {k: (" ".join(v.split()) if k == "title" else v) for k, v in body.model_dump(exclude_unset=True).items()
              if v is not None}
    if "title" in values and not values["title"]:
        raise HTTPException(422, "The idea needs a title.")
    try:
        idea = storage.update_idea(iid, values)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    if idea is None:
        raise HTTPException(404, "Idea not found")
    return {"idea": idea}


@app.post("/api/ideas/from-notebook/{item_id}", dependencies=[Depends(require_password)])
def idea_from_notebook(item_id: str) -> dict:
    _require_projects()
    item = storage.get_notebook_item(item_id)
    if item is None:
        raise HTTPException(404, "Notebook item not found")
    existing = storage.idea_by_source_ref("jonas", item_id)
    if existing:
        return {"idea": existing, "existing": True}
    links = "\n".join(item["sources"])
    summary = item["why"] + (f"\nSources:\n{links}" if links else "")
    return {"idea": storage.add_idea(item["title"], summary, "jonas", item_id), "existing": False}


@app.post("/api/ideas/from-message/{message_id}", dependencies=[Depends(require_password)])
def idea_from_message(message_id: str, body: IdeaIn | None = None) -> dict:
    _require_projects()
    msg = storage.get_message(message_id)
    if msg is None:
        raise HTTPException(404, "Message not found")
    existing = storage.idea_by_source_ref("chat", message_id)
    if existing:
        return {"idea": existing, "existing": True}
    title = " ".join(((body.title if body else None) or _idea_title(msg["content"]) or "Saved idea").split())
    return {"idea": storage.add_idea(title[:120], msg["content"].strip()[:2000], "chat", message_id),
            "existing": False}


# ---------- Jonas's Notebook ----------
@app.get("/api/notebook", dependencies=[Depends(require_password)])
def notebook_items() -> dict:
    _require_projects()
    return {"items": storage.list_notebook_items()}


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
