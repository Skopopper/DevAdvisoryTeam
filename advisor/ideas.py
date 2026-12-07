"""Ideas shelf helpers: brainstorm check-in, the "revisit" lookup, and the idea block for Amara.

None of this calls an AI. The shelf is never loaded into any prompt by default; only when you
type "revisit ..." does the server look for a matching idea with a plain database search and
attach that one idea to Amara's context.
"""
from __future__ import annotations

import math
import re
from urllib.parse import urlsplit

from advisor import storage

_BRAINSTORM = re.compile(r"\s*brainstorm(?:\s+mode)?\s*[.!?]*\s*", re.I)
_REVISIT = re.compile(r"\brevisit\b", re.I)
_STOP = {"the", "a", "an", "my", "our", "that", "this", "those", "these", "idea", "ideas", "app", "apps",
         "about", "again", "one", "to", "of", "for", "on", "and", "in", "with", "please", "i", "we", "let", "lets",
         "s", "us", "it", "is", "from", "shelf"}
CHECKIN_ITEMS = 3


def is_brainstorm(message: str) -> bool:
    """True when the whole message is just "brainstorm" (or "brainstorm mode")."""
    return _BRAINSTORM.fullmatch(message or "") is not None


def wants_revisit(message: str) -> bool:
    return _REVISIT.search(message or "") is not None


def keywords(message: str) -> list[str]:
    """Search words from what follows "revisit": lowercase, no filler words, a trailing plural s dropped."""
    m = _REVISIT.search(message or "")
    if not m:
        return []
    words = re.findall(r"[a-z0-9']+", message[m.end():].lower())
    out = []
    for w in words:
        w = w.replace("'", "")
        if w in _STOP or len(w) < 2:
            continue
        if len(w) > 3 and w.endswith("s"):
            w = w[:-1]
        if w not in out:
            out.append(w)
    return out


def find_matches(message: str) -> list[dict]:
    """Shelf ideas matching the words after "revisit": at least half the words must be found."""
    kws = keywords(message)
    if not kws:
        return []
    need = math.ceil(len(kws) / 2)
    return [r for r in storage.search_ideas(kws) if r["matched"] >= need]


def idea_block(idea: dict) -> str:
    return (
        f'<idea_file title="{idea["title"].replace(chr(34), chr(39))}" saved="{idea["created_at"][:10]}" '
        f'status="{idea["status"]}">\n{idea["summary"] or "(no summary)"}\n</idea_file>'
    )


def _host(url: str) -> str:
    return (urlsplit(url).netloc or url).removeprefix("www.")


def checkin_text(items: list[dict]) -> str:
    if not items:
        return ("Jonas here. My notebook is empty so far. Tap **Fresh run** on the Notebook page and I'll "
                "scout the web (that one costs a search); the scheduled runs fill it too.")
    lines = ["Jonas here, checking in from my notebook. These are my newest saved items "
             "(no new search, nothing fetched just now):", ""]
    for i, it in enumerate(items, 1):
        links = ", ".join(f"[{_host(u)}]({u})" for u in it["sources"])
        trig = "scheduled" if it["trigger"] == "scheduled" else "manual"
        lines.append(f"{i}. **{it['title']}** ({it['created_at'][:10]}, {trig}, {it['status']}): {it['why']}"
                     + (f" Sources: {links}" if links else ""))
    lines += ["", "Want a fresh look? Use **Fresh run** on the Notebook page. Save anything good to your ideas shelf."]
    return "\n".join(lines)
