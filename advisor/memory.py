"""Project memory: the project file Amara sees, and her proposed updates.

Amara never writes the project herself. When a conversation implies a change, she ends her
answer with a <project_update> block (rules in .claude/agents/orchestrator.md). The server
strips the block from the visible answer, validates it here, fills in the current ("old")
value from the database, and stores a pending proposal. Only an approved proposal changes
the project.

Fields: app_idea and next_milestone (text), stage (1-8), deadlines and key_decisions (lists of
short strings). Text fields and stage use op "set"; lists use "add" or "remove", so a
proposal can never wipe a list.
"""
from __future__ import annotations

import json
import re

STAGES = {
    1: "Idea & validation", 2: "Design", 3: "Build with AI", 4: "Test & release",
    5: "Launch & marketing", 6: "Revenue", 7: "After launch", 8: "Business",
}

FIELDS = {
    "app_idea": {"kind": "text", "label": "App idea", "max": 1000},
    "stage": {"kind": "stage", "label": "Current stage"},
    "next_milestone": {"kind": "text", "label": "Next milestone", "max": 300},
    "deadlines": {"kind": "list", "label": "Deadlines", "max": 200, "max_items": 20},
    "key_decisions": {"kind": "list", "label": "Key decisions", "max": 300, "max_items": 30},
}
MAX_PROPOSALS_PER_ANSWER = 3
NAME_MAX = 80
NOTES_RAW_MAX = 20000
NOTES_COMPACT_MAX = 1500  # the compact version is capped; it is the only notes text Amara reads
NOTES_TIDY_SUGGEST_AT = 3000

_BLOCK = re.compile(r"<project_update>(.*?)(?:</project_update>|$)", re.S | re.I)


class StaleProposal(ValueError):
    """The project changed since the proposal was made (its 'old' value no longer matches)."""


# ---------- validation ----------
def clean_value(field: str, value):
    """Validate one value for a field (a list item for list fields). Raises ValueError."""
    spec = FIELDS.get(field)
    if spec is None:
        raise ValueError(f"Unknown field: {field}")
    if spec["kind"] == "stage":
        if value in (None, ""):
            return None
        try:
            stage = int(value)
        except (TypeError, ValueError):
            raise ValueError("Stage must be a number from 1 to 8.") from None
        if stage not in STAGES:
            raise ValueError("Stage must be a number from 1 to 8.")
        return stage
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ValueError(f"{spec['label']}: expected text.")
    text = " ".join(str(value).split())
    if len(text) > spec["max"]:
        raise ValueError(f"{spec['label']}: at most {spec['max']} characters.")
    return text


def clean_project(values: dict) -> dict:
    """Validate a full or partial project edit from the Project page."""
    out = {}
    for field, value in values.items():
        if field == "name":
            name = " ".join(str(value or "").split())
            if not name:
                raise ValueError("The project needs a name.")
            if len(name) > NAME_MAX:
                raise ValueError(f"Name: at most {NAME_MAX} characters.")
            out["name"] = name
            continue
        if field == "notes_raw":
            text = str(value or "").replace("\r\n", "\n")
            if len(text) > NOTES_RAW_MAX:
                raise ValueError(f"Notes: at most {NOTES_RAW_MAX} characters.")
            out["notes_raw"] = text
            continue
        spec = FIELDS.get(field)
        if spec is None:
            continue
        if spec["kind"] == "list":
            if not isinstance(value, list):
                raise ValueError(f"{spec['label']}: expected a list.")
            items = [clean_value(field, v) for v in value]
            items = [i for i in dict.fromkeys(items) if i]
            if len(items) > spec["max_items"]:
                raise ValueError(f"{spec['label']}: at most {spec['max_items']} items.")
            out[field] = items
        else:
            out[field] = clean_value(field, value)
    return out


# ---------- parsing Amara's answer ----------
def extract_updates(text: str) -> tuple[str, list[dict]]:
    """Remove every <project_update> block from the answer; return (clean text, raw updates).

    An unterminated block (answer cut off) is removed to the end and ignored if it doesn't parse.
    """
    raw: list[dict] = []
    for m in _BLOCK.finditer(text or ""):
        body = m.group(1).strip()
        body = re.sub(r"^```(?:json)?|```$", "", body).strip()
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else [data]
        raw += [d for d in items if isinstance(d, dict)]
    clean = _BLOCK.sub("", text or "").rstrip()
    return clean, raw


def _find_item(items: list[str], item: str) -> str | None:
    low = item.casefold()
    return next((i for i in items if i.casefold() == low), None)


def make_proposal(raw: dict, project: dict) -> dict | None:
    """Turn one raw update into {field, op, item, old, new}; None if invalid or a no-op."""
    field = raw.get("field")
    spec = FIELDS.get(field)
    if spec is None:
        return None
    try:
        if spec["kind"] == "list":
            op = raw.get("op", "add")
            if op not in ("add", "remove"):
                return None
            item = clean_value(field, raw.get("item", raw.get("value")))
            if not item:
                return None
            old = list(project.get(field) or [])
            existing = _find_item(old, item)
            if op == "add":
                if existing or len(old) >= spec["max_items"]:
                    return None
                new = old + [item]
            else:
                if not existing:
                    return None
                item, new = existing, [i for i in old if i != existing]
            return {"field": field, "op": op, "item": item, "old": old, "new": new}
        new = clean_value(field, raw.get("value"))
        old = project.get(field)
        if new == old or (new in (None, "") and old in (None, "")):
            return None
        return {"field": field, "op": "set", "item": None, "old": old, "new": new}
    except ValueError:
        return None


def proposals_from(raw_updates: list[dict], project: dict) -> list[dict]:
    out, seen = [], set()
    for raw in raw_updates:
        p = make_proposal(raw, project)
        if p is None:
            continue
        key = (p["field"], p["op"], json.dumps(p["new"]))
        if key not in seen:
            seen.add(key)
            out.append(p)
        if len(out) == MAX_PROPOSALS_PER_ANSWER:
            break
    return out


# ---------- approving ----------
def resolve(proposal: dict, project: dict, edited=None) -> tuple[object, object]:
    """Compute (value to store, final 'new' value) for approving a proposal, optionally edited.

    Text/stage: refused (StaleProposal) if the field changed since the proposal was made.
    Lists: the add/remove is applied to the current list, so other changes are kept.
    """
    field, op = proposal["field"], proposal["op"]
    spec = FIELDS[field]
    if spec["kind"] == "list":
        item = clean_value(field, edited) if edited is not None else proposal["item"]
        if not item:
            raise ValueError("The item can't be empty.")
        current = list(project.get(field) or [])
        existing = _find_item(current, item)
        if op == "add":
            if existing:
                return current, item
            if len(current) >= spec["max_items"]:
                raise ValueError(f"{spec['label']}: at most {spec['max_items']} items.")
            return current + [item], item
        if not existing:
            raise StaleProposal(f"{spec['label']} no longer contains that item.")
        return [i for i in current if i != existing], existing
    if project.get(field) != proposal["old"]:
        raise StaleProposal(f"{spec['label']} changed since this was proposed. Dismiss it and edit the project directly.")
    value = clean_value(field, edited) if edited is not None else proposal["new"]
    return value, value


def describe(proposal: dict) -> str:
    """One line for the UI: field, old -> new."""
    spec = FIELDS[proposal["field"]]

    def fmt(v):
        if proposal["field"] == "stage" and v:
            return f"{v} – {STAGES[v]}"
        return v if v not in (None, "") else "(empty)"

    if proposal["op"] == "add":
        return f'{spec["label"]}: add "{proposal["item"]}"'
    if proposal["op"] == "remove":
        return f'{spec["label"]}: remove "{proposal["item"]}"'
    return f"{spec['label']}: {fmt(proposal['old'])} → {fmt(proposal['new'])}"


def public(proposal: dict) -> dict:
    return {k: proposal[k] for k in ("id", "field", "op", "item", "old", "new", "status")} | {
        "label": FIELDS[proposal["field"]]["label"], "summary": describe(proposal)}


# ---------- Amara's context ----------
def project_block(project: dict) -> str:
    """The active project's file plus its compact notes. Raw notes are never included."""
    def lst(items):
        return "\n".join(f"- {i}" for i in items) if items else "(none)"

    stage = project.get("stage")
    compact = (project.get("notes_compact") or "").strip()
    notes = f"\nnotes (organized summary):\n{compact}" if compact else ""
    return (
        f'<project_file name="{(project.get("name") or "").replace(chr(34), chr(39))}" '
        f'updated="{project.get("updated_at") or "never"}">\n'
        f"app_idea: {project.get('app_idea') or '(not set)'}\n"
        f"stage: {f'{stage} ({STAGES[stage]})' if stage else '(not set)'}\n"
        f"next_milestone: {project.get('next_milestone') or '(not set)'}\n"
        f"deadlines:\n{lst(project.get('deadlines') or [])}\n"
        f"key_decisions:\n{lst(project.get('key_decisions') or [])}"
        f"{notes}\n"
        "</project_file>"
    )
