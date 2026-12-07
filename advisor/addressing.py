"""Plain-text routing commands, checked before keyword routing (no AI call).

Name addressing: a message that STARTS by addressing advisors by first name ("Amara, ...",
"Amara: ...", "@Amara ...", "Hey Amara, ...", "Amara and Ingrid, ...") goes to those advisors and
skips keyword routing. A name later in the message ("why did Diego take it?") means nothing.

Rerun: a message that is basically just "rerun", "rerun that", "rerun on Auto", "run that again" or
"redo that" re-sends the founder's previous message. Strict on purpose: a long message that happens
to contain "rerun" is a normal message.
"""
import re
from functools import lru_cache

from advisor.agents import APP_AGENTS, load_agent

_GREETING = re.compile(r"(?:hey|hi|hello|ok|okay|yo)\b[\s,]*", re.IGNORECASE)
_JOIN = re.compile(r"\s*(?:,|&|\band\b)\s*", re.IGNORECASE)
# What may follow the last addressed name: , : ; ! ? a spaced dash, or the end of the message.
_END = re.compile(r"\s*(?:[,:;!?]|[-\u2013\u2014](?=\s)|$)")


@lru_cache(maxsize=None)
def names() -> dict[str, str]:
    """Lower-cased first name (from each agent file's display_name) -> agent id. "Hyun-woo" also
    matches "Hyunwoo" and "Hyun woo"."""
    out = {}
    for aid in APP_AGENTS:
        first = load_agent(aid)["display_name"].split()[0].lower()
        out[first] = aid
        if "-" in first:
            out[first.replace("-", "")] = aid
            out[first.replace("-", " ")] = aid
    return out


@lru_cache(maxsize=None)
def _name_re() -> re.Pattern:
    alts = "|".join(re.escape(n) for n in sorted(names(), key=len, reverse=True))
    return re.compile(rf"(?P<at>@?)(?P<name>{alts})\b(?!['\u2019]s\b)", re.IGNORECASE)


def addressed(message: str) -> tuple[list[str], str]:
    """(agent ids addressed at the very start, in order and de-duplicated; the rest of the message).

    Scans name, joiner, name, ... and keeps the longest run that is followed by , : ; ! ? a dash or
    the end ("Amara, Diego said X" addresses only Amara). After an @name a plain space also ends
    the address ("@Amara what's next"), and @names may be separated by spaces ("@Amara @Diego hi").
    """
    text = message or ""
    pos = len(text) - len(text.lstrip())
    g = _GREETING.match(text, pos)
    if g and _name_re().match(text, g.end()):
        pos = g.end()
    found, best = [], None
    while True:
        m = _name_re().match(text, pos)
        if not m:
            break
        found.append(m)
        end = m.end()
        e = _END.match(text, end)
        if e:
            best = (len(found), e.end())
        elif m.group("at") and re.match(r"\s+\S", text[end:]):
            best = (len(found), end)
        j = _JOIN.match(text, end)
        if j and j.end() > end:
            pos = j.end()
        elif m.group("at") and re.match(r"\s+@", text[end:]):
            pos = end + len(text[end:]) - len(text[end:].lstrip())
        else:
            break
    if best is None:
        return [], message
    ids = []
    for m in found[:best[0]]:
        aid = names()[m.group("name").lower()]
        if aid not in ids:
            ids.append(aid)
    return ids, text[best[1]:].strip()


_RERUN = re.compile(
    r"^(?:please\s+)?(?:can\s+you\s+)?"
    r"(?:re-?run|redo|re-do|run\s+(?:that|it|this|my\s+(?:last\s+)?(?:message|question|prompt))\s+again)"
    r"(?:\s+(?:that|it|this|(?:my|the)\s+(?:last\s+|previous\s+)?(?:message|question|prompt)))?"
    r"(?:\s+(?:on|in|with)\s+auto(?:\s+mode)?)?"
    r"(?:\s+please)?$",
    re.IGNORECASE,
)


def is_rerun(text: str) -> bool:
    t = re.sub(r"[.!?,]+", " ", text or "")
    t = re.sub(r"\s+", " ", t).strip()
    return bool(t) and len(t) <= 60 and bool(_RERUN.match(t))
