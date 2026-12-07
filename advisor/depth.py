"""Answer length: short by default, longer when the founder asks to go deeper.

Advisors aim for about 100-150 words (see the `advisor-answer` skill). When the message asks for
more detail ("go deeper", "expand", "more detail", "elaborate"), a <go_deeper> note lets them write
up to about 400 words for that one reply. No AI call: a plain word match.
"""
import re

DEEP_WORDS = 400
# A ~400-word answer plus thinking overruns the normal 1500-token cap (a live Haiku test stopped at
# 336 words), so go-deeper replies alone get more room. Billing is per token used, not per cap.
DEEP_MAX_TOKENS = 2500

_DEEPER = re.compile(
    r"\b(?:"
    r"go(?:ing)?\s+deeper|dig\s+deeper|deeper\s+dive|deep\s+dive"
    r"|expand(?:s|ed|ing)?"
    r"|elaborat(?:e|es|ed|ing|ion)"
    r"|more\s+details?|more\s+detailed|in\s+(?:more\s+)?detail|more\s+in-?depth|in\s+(?:more\s+)?depth"
    r")\b",
    re.IGNORECASE,
)

GO_DEEPER_NOTE = (
    "<go_deeper>\n"
    f"The founder asked for more detail. For this reply only you may write up to about {DEEP_WORDS} words "
    "(this replaces the usual length limit, including the team-mode limit). Still lead with the answer, "
    "stay in your lane, and don't repeat what another advisor in this reply owns.\n"
    "</go_deeper>"
)


def wants_depth(message: str) -> bool:
    return bool(_DEEPER.search(message or ""))


def co_advisors_note(agent_id: str, agents: list[dict]) -> str:
    """Tells each advisor who else answers this message, so they don't repeat each other."""
    others = [f'{a["display_name"]} (`{a["id"]}`)' for a in agents if a["id"] != agent_id]
    if not others:
        return ""
    return (
        "<also_answering>\n"
        f"Also answering this message: {', '.join(others)}. Don't restate what they cover or own; "
        "at most one short line such as \"Ingrid owns that\".\n"
        "</also_answering>"
    )


def max_tokens_for(agent_cap: int | None, go_deeper: bool) -> int | None:
    """The agent's own cap, raised to DEEP_MAX_TOKENS for a go-deeper reply."""
    return max(agent_cap or 0, DEEP_MAX_TOKENS) if go_deeper else agent_cap
