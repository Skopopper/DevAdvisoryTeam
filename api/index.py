"""DevAdvisoryTeam API: one FastAPI app, run by Vercel as a Python function.

Modes: "auto" (router picks up to 3 stage advisors), "team" (same, then Amara merges),
"orchestrator" (Amara alone: what's next / on track), or one advisor id. The trend scout
(web search) is only reachable by picking it; the router never returns it.

Routes (all under /api; everything except /api/login needs the X-App-Password header,
whose value may be APP_PASSWORD or the optional GUEST_KEY):
  POST /api/login      {password}                     -> 204 or 401
  GET  /api/experts                                   -> display names + personas (from .claude/agents)
  POST /api/analyze    {message}                      -> NLTK + spaCy analysis and routing
  POST /api/chat       {message, mode, history}       -> analysis, routing, advisor answers, merged plan
  GET  /api/resources                                 -> links parsed from docs/resources.md
Locally (not on Vercel) it also serves public/ so `uvicorn api.index:app` is all you need.
"""
import asyncio
import hmac
import os
import sys
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import Depends, FastAPI, Header, HTTPException  # noqa: E402
from fastapi.responses import Response  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from advisor.agents import DIRECT, load_agent, public_roster  # noqa: E402
from advisor.claude_client import ask  # noqa: E402
from advisor.nlp import analyze  # noqa: E402
from advisor.router import route  # noqa: E402
from advisor.resources import load_resources  # noqa: E402

MAX_MESSAGE_CHARS = 2000
MAX_HISTORY = 6
MAX_EXPERTS = int(os.environ.get("MAX_EXPERTS", "3"))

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


# ---------- password gate ----------
def _password_ok(pw: str | None) -> bool:
    """APP_PASSWORD (required) or the optional GUEST_KEY (secret-link login) opens the gate.

    An unset or empty GUEST_KEY is ignored, and an empty submission never matches.
    """
    expected = os.environ.get("APP_PASSWORD", "")
    if not expected:
        raise HTTPException(500, "APP_PASSWORD is not configured on the server.")
    if not pw:
        return False
    guest = os.environ.get("GUEST_KEY", "")
    got = pw.encode()
    ok_password = hmac.compare_digest(got, expected.encode())
    ok_guest = bool(guest) and hmac.compare_digest(got, guest.encode())  # evaluated even if the password matched
    return ok_password or ok_guest


def require_password(x_app_password: str | None = Header(default=None)) -> None:
    if not _password_ok(x_app_password):
        raise HTTPException(401, "Wrong password")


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
    mode: str = "auto"  # "auto" | "team" | "orchestrator" | an advisor id (incl. on-demand ones)
    history: list[Turn] = Field(default_factory=list)


# ---------- helpers ----------
def _render_history(history: list[Turn]) -> str:
    lines = []
    for t in history[-MAX_HISTORY:]:
        who = "User" if t.role == "user" else (t.speaker or "Advisor")
        lines.append(f"{who}: {t.content.strip()}")
    return "\n\n".join(lines)


def _user_content(message: str, history: list[Turn], analysis: dict) -> str:
    s = analysis["nltk"]["sentiment"]
    ents = ", ".join(f'{e["text"]} ({e["label"]})' for e in analysis["spacy"]["entities"]) or "none"
    parts = []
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


# ---------- routes ----------
@app.post("/api/login", status_code=204)
def login(body: LoginIn) -> Response:
    if not _password_ok(body.password):
        raise HTTPException(401, "Wrong password")
    return Response(status_code=204)


@app.get("/api/experts", dependencies=[Depends(require_password)])
def experts() -> dict:
    return {"experts": public_roster(), "max_experts": MAX_EXPERTS}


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
    advisor_content = f"{content}\n\n{TEAM_INPUT_NOTE}" if will_merge else content
    results = await asyncio.gather(
        *(ask(a["system_prompt"], advisor_content, a["web_search_max_uses"]) for a in agents)
    )
    answers = [
        {"id": a["id"], "display_name": a["display_name"], **res} for a, res in zip(agents, results)
    ]

    merged = None
    good = [a for a in answers if a.get("text")]
    if will_merge and len(good) >= 2:
        orch = load_agent("orchestrator")
        bundle = "\n\n".join(
            f'<answer advisor="{a["display_name"]}" id="{a["id"]}">\n{a["text"]}\n</answer>' for a in good
        )
        merge_prompt = (
            f"{content}\n\n<advisor_answers>\n{bundle}\n</advisor_answers>\n\n"
            "Merge step: write the team's single plan from these answers, following your instructions."
        )
        merged = {"id": orch["id"], "display_name": orch["display_name"], **await ask(orch["system_prompt"], merge_prompt)}

    return {"mode": body.mode, "analysis": analysis, "routing": routing, "answers": answers, "merged": merged}


@app.get("/api/resources", dependencies=[Depends(require_password)])
def resources() -> dict:
    return {"sections": load_resources()}


# Local dev only: Vercel serves public/ itself.
if not os.environ.get("VERCEL"):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=ROOT / "public", html=True), name="static")
