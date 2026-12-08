"""The two extra AI calls of phase A, both by Amara and both ending in an approval card:

- Promote: draft a project file (name, idea, stage, milestone, deadlines, decisions) from a chat or an idea.
- Tidy notes: draft a compact organized version of a project's raw notes plus suggested deadlines/decisions.

Nothing is saved by these calls. The result is stored as a pending proposal; only approval writes it.
"""
from __future__ import annotations

import hashlib
import json

from advisor import claude_client, memory
from advisor.agents import FOUNDER_NAME, load_agent
from advisor.notebook import _json_from

MAX_SUGGESTED = 5
TRANSCRIPT_CHARS = 6000


class DraftError(RuntimeError):
    pass


def notes_hash(raw: str) -> str:
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


async def _amara_json(task: str) -> dict:
    agent = load_agent("orchestrator")
    res = await claude_client.ask(agent["system_prompt"], task, 0, agent["max_tokens"])
    if res.get("error"):
        raise DraftError(res["error"])
    data = _json_from(res.get("text") or "")
    if data is None:
        raise DraftError("Amara's draft couldn't be read. Try again.")
    return data


# ---------- shared cleaning ----------
def _items(field: str, values, existing: list[str] | None = None, limit: int | None = None) -> list[str]:
    if not isinstance(values, list):
        return []
    out, seen = [], {e.casefold() for e in existing or []}
    for v in values:
        try:
            item = memory.clean_value(field, v)
        except ValueError:
            continue
        if item and item.casefold() not in seen:
            seen.add(item.casefold())
            out.append(item)
        if limit and len(out) == limit:
            break
    return out


def cap_compact(text: str) -> str:
    """Trim to the compact-notes cap at a line or word boundary."""
    text = (text or "").strip()
    if len(text) <= memory.NOTES_COMPACT_MAX:
        return text
    cut = text[:memory.NOTES_COMPACT_MAX]
    cut = cut[:cut.rfind("\n")] if "\n" in cut[-200:] else cut[:cut.rfind(" ")]
    return cut.rstrip()


# ---------- promote ----------
def promote_prompt(kind: str, text: str) -> str:
    what = "conversation" if kind == "conversation" else "saved idea"
    return (
        "<promote_task>\n"
        f"This is a task, not a chat. Ignore the usual answer format and any project_update block. Draft a project "
        f"file for a new app project from the {what} below ({FOUNDER_NAME} is the founder). Use only what it says; leave anything unknown empty "
        "(stage null). The name is short (a few words). Stage is a number 1-8. Deadlines are 'what + date' lines.\n"
        "Reply with only this JSON, no other text:\n"
        '{"name": "...", "app_idea": "...", "stage": 1, "next_milestone": "...", '
        '"deadlines": ["..."], "key_decisions": ["..."]}\n'
        "</promote_task>\n\n"
        f"<source>\n{text}\n</source>"
    )


def clean_draft(data: dict) -> dict:
    """Validate a promote draft (from Amara or edited by the owner). Raises ValueError."""
    if not isinstance(data, dict):
        raise ValueError("The project draft is not valid.")
    name = " ".join(str(data.get("name") or "").split())
    idea = " ".join(str(data.get("app_idea") or "").split())
    if not name:
        name = " ".join(idea.split()[:5])
    spec = memory.FIELDS
    draft = memory.clean_project({
        "name": name or "", "app_idea": idea[:spec["app_idea"]["max"]],
        "stage": data.get("stage"),
        "next_milestone": " ".join(str(data.get("next_milestone") or "").split())[:spec["next_milestone"]["max"]],
        "deadlines": _items("deadlines", data.get("deadlines"), limit=spec["deadlines"]["max_items"]),
        "key_decisions": _items("key_decisions", data.get("key_decisions"), limit=spec["key_decisions"]["max_items"]),
    })
    return draft


async def draft_project(kind: str, text: str) -> dict:
    data = await _amara_json(promote_prompt(kind, text[:TRANSCRIPT_CHARS]))
    try:
        return clean_draft(data)
    except ValueError:
        raise DraftError("Amara's draft had no usable project name. Try again.") from None


def transcript(messages: list[dict]) -> str:
    lines = []
    for m in messages:
        who = FOUNDER_NAME if m["role"] == "user" else (m.get("speaker") or "Advisor")
        lines.append(f"{who}: {m['content'].strip()}")
    text = "\n\n".join(lines)
    return text[-TRANSCRIPT_CHARS:]  # the end of a long chat is the most current part


# ---------- tidy notes ----------
def tidy_prompt(project: dict) -> str:
    def lst(items):
        return "\n".join(f"- {i}" for i in items) or "(none)"

    return (
        "<tidy_task>\n"
        f"This is a task, not a chat. Ignore the usual answer format and any project_update block. Tidy {FOUNDER_NAME}'s "
        f"raw notes into a compact, organized version of at most {memory.NOTES_COMPACT_MAX} characters: short "
        "headed sections or bullets, keep every fact that matters, drop repetition. If there is an earlier compact "
        f"version, merge it in. A task for the founder is labelled \"{FOUNDER_NAME}:\". Also list decisions and "
        "deadlines the notes state that are NOT already in the project "
        f"file (at most {MAX_SUGGESTED} each; deadlines are 'what + date').\n"
        "Reply with only this JSON, no other text:\n"
        '{"compact": "...", "deadlines": ["..."], "key_decisions": ["..."]}\n'
        "</tidy_task>\n\n"
        f"<project_file>\ndeadlines:\n{lst(project['deadlines'])}\nkey_decisions:\n{lst(project['key_decisions'])}\n"
        "</project_file>\n\n"
        f"<earlier_compact_notes>\n{project['notes_compact'] or '(none)'}\n</earlier_compact_notes>\n\n"
        f"<raw_notes>\n{project['notes_raw']}\n</raw_notes>"
    )


def clean_tidy(data: dict, project: dict, capped: bool = True) -> dict:
    """Validate a tidy payload. capped=True trims an over-long compact text (Amara's draft);
    capped=False rejects it (an owner edit). Raises ValueError."""
    if not isinstance(data, dict):
        raise ValueError("The notes draft is not valid.")
    compact = str(data.get("compact") or "").strip()
    if not compact:
        raise ValueError("The organized notes can't be empty.")
    if len(compact) > memory.NOTES_COMPACT_MAX:
        if not capped:
            raise ValueError(f"Organized notes: at most {memory.NOTES_COMPACT_MAX} characters.")
        compact = cap_compact(compact)
    spec = memory.FIELDS
    return {
        "compact": compact,
        "deadlines": _items("deadlines", data.get("deadlines"), project["deadlines"], MAX_SUGGESTED),
        "key_decisions": _items("key_decisions", data.get("key_decisions"), project["key_decisions"], MAX_SUGGESTED),
    }


async def tidy_notes(project: dict) -> dict:
    data = await _amara_json(tidy_prompt(project))
    try:
        return clean_tidy(data, project)
    except ValueError:
        raise DraftError("Amara's tidy draft couldn't be used. Try again.") from None


def merged_lists(project: dict, tidy: dict) -> tuple[list[str], list[str]]:
    """The project's lists with the accepted suggestions added. Raises ValueError past the list caps."""
    spec = memory.FIELDS
    out = []
    for f in ("deadlines", "key_decisions"):
        merged = project[f] + [i for i in tidy[f] if i.casefold() not in {x.casefold() for x in project[f]}]
        if len(merged) > spec[f]["max_items"]:
            raise ValueError(f"{spec[f]['label']}: at most {spec[f]['max_items']} items.")
        out.append(merged)
    return out[0], out[1]


# ---------- cards ----------
def public(p: dict, project: dict | None = None) -> dict:
    base = {"id": p["id"], "kind": p["kind"], "status": p["status"], "project_id": p["project_id"]}
    if p["kind"] == "promote":
        return base | {"draft": p["new"], "source": p["item"]}
    return base | {"compact": p["new"]["compact"], "deadlines": p["new"]["deadlines"],
                   "key_decisions": p["new"]["key_decisions"], "old_compact": p["old"]}
