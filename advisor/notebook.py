"""Jonas's Notebook: a run finds the top 3 memes / internet trends and saves them as an entry.

A run (manual "Run Now" or the scheduled cron) reads Jonas's last 3 entries, asks him for
today's top 3 with the same web-search limit as chat (max 3 searches), and saves an entry:
date, trigger, and per trend {title, why, status ("new" | "still trending"), sources}.
Source links are kept only if they appear in the actual web search results or citations,
so a made-up link never reaches the notebook. Normal chats with Jonas never create entries.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

from advisor import claude_client, storage
from advisor.agents import FOUNDER_NAME, load_agent

TRENDS_PER_ENTRY = 3
MAX_SOURCES_PER_TREND = 3
PREVIOUS_ENTRIES = 3
STATUSES = ("new", "still trending")


class NotebookError(RuntimeError):
    pass


def build_prompt(previous: list[dict], today: str) -> str:
    if previous:
        lines = []
        for e in previous:
            titles = "; ".join(t["title"] for t in e["trends"]) or "(none)"
            lines.append(f"- {e['created_at'][:10]} ({e['trigger']}): {titles}")
        prev = "\n".join(lines)
    else:
        prev = "(no earlier entries)"
    return (
        f"<notebook_run date=\"{today}\">\n"
        "This is a Notebook run, not a chat. Ignore the usual answer format.\n"
        "Find the top 3 memes or internet trends right now (any topic, not only apps). "
        "You have at most 3 web searches; plan them.\n"
        "For each trend: a short title, one or two sentences on why it is trending, its status, "
        "and 1-3 source links copied exactly from your search results. If you mention the founder, call them "
        f"{FOUNDER_NAME} (never \"the user\").\n"
        "Status: \"still trending\" if it is the same trend as one in your last entries below, "
        "otherwise \"new\".\n"
        f"Your last entries (newest first):\n{prev}\n"
        "Reply with only this JSON, no other text:\n"
        '{"trends": [{"title": "...", "why": "...", "status": "new", "sources": ["https://..."]}]}\n'
        "</notebook_run>"
    )


def _norm(url: str) -> str:
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/"), p.query, ""))


def _json_from(text: str) -> dict | None:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = [fenced.group(1)] if fenced else []
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    for c in candidates:
        try:
            data = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    return None


def parse_trends(text: str, allowed_urls: list[str], previous: list[dict] | None = None) -> list[dict]:
    """Validated trends (max 3). Links not found in the search results are dropped, and a
    trend left with no link is dropped."""
    data = _json_from(text or "")
    if not data or not isinstance(data.get("trends"), list):
        return []
    allowed = {_norm(u): u for u in allowed_urls if _norm(u)}
    prev_titles = {t["title"].casefold() for e in (previous or []) for t in e["trends"]}
    out = []
    for t in data["trends"]:
        if not isinstance(t, dict):
            continue
        title = " ".join(str(t.get("title", "")).split())[:120]
        why = " ".join(str(t.get("why", "")).split())[:500]
        if not title or not why:
            continue
        sources = []
        for s in t.get("sources") or []:
            url = allowed.get(_norm(str(s)))
            if url and url not in sources:
                sources.append(url)
        if not sources:
            continue
        status = str(t.get("status", "new")).strip().lower()
        if status not in STATUSES:
            status = "new"
        if title.casefold() in prev_titles:
            status = "still trending"
        out.append({"title": title, "why": why, "status": status,
                    "sources": sources[:MAX_SOURCES_PER_TREND]})
        if len(out) == TRENDS_PER_ENTRY:
            break
    return out


async def run(trigger: str) -> dict:
    """Run Jonas once and save a notebook entry. Raises NotebookError if nothing usable came back."""
    if trigger not in ("scheduled", "manual"):
        raise ValueError(trigger)
    previous = storage.list_notebook_entries(limit=PREVIOUS_ENTRIES)
    today = datetime.now(timezone.utc).date().isoformat()
    agent = load_agent("trend-scout")
    res = await claude_client.ask(agent["system_prompt"], build_prompt(previous, today),
                                  agent["web_search_max_uses"])
    if res.get("error"):
        raise NotebookError(res["error"])
    allowed = list(res.get("search_urls") or []) + [s["url"] for s in res.get("sources") or []]
    trends = parse_trends(res.get("text", ""), allowed, previous)
    if not trends:
        raise NotebookError("Jonas didn't return any trends with verifiable sources this time. Try again later.")
    return storage.add_notebook_entry(trigger, trends, {"usage": res.get("usage")})
