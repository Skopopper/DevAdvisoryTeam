"""Numbered replies: "1) yes  2) send it  3) done" answering a numbered list in the last advisor reply.

The list's items start with an owner: an advisor's first name ("1. **Priya:** finish the brief") or
the founder ("3. Skope: confirm the stage"; "You:" is still read for old chats but never written).
Item N of the reply goes to the owner of item N. Skope's own items go to Amara. A number with no
matching item, or an item whose owner can't be read, is not guessed: it is routed by keywords.
No AI call: plain text parsing.
"""
import re

from advisor.addressing import names
from advisor.agents import FOUNDER_NAME, load_agent

ORCH = "orchestrator"
SELF_LABELS = {FOUNDER_NAME.lower(), "you"}  # "you" only so old chats still work
ITEM_TEXT_MAX = 400

# A list item in an advisor's reply, at the start of a line: "1.", "1)", "**1.**", "- 1." or "a)".
_LIST_LINE = re.compile(r"^\s*(?:[-*]\s+)?[*_]{0,2}(?P<key>\d{1,2}|[a-hA-H])[.)][*_]{0,2}\s+(?P<rest>\S.*)$")
# The owner at the start of an item: "Priya:", "**Priya:**", "**Priya**:", "Priya —", "Hyun-woo -".
_OWNER = re.compile(
    r"^[*_]{0,2}(?P<name>[A-Za-z][A-Za-z-]*(?: [A-Za-z][A-Za-z-]*)?)[*_]{0,2}\s*"
    r"(?::|[–—]|\s-\s)[*_]{0,2}\s*"
)
# A marker in Skope's reply: "1)", "1.", "1:", "a)". At a line start, or mid-line ("1) yes  2) no").
_REPLY_MARK = re.compile(r"(?:^|(?<=\s))(?P<key>\d{1,2}|[a-hA-H])(?P<punct>[).:])(?=\s|$)", re.MULTILINE)


def _index(key: str) -> int:
    return int(key) if key.isdigit() else ord(key.lower()) - ord("a") + 1


def _owner(rest: str) -> str | None:
    """Agent id that owns an item, "self" for Skope (or an old "You"), or None if unreadable."""
    m = _OWNER.match(rest)
    if not m:
        return None
    name = m.group("name").strip().lower()
    if name in SELF_LABELS:
        return "self"
    return names().get(name)  # "hyun woo" is in names(); "Priya Smith" or "Next step" is not an owner


def _clean(text: str) -> str:
    text = re.sub(r"[*_]{2}", "", text)
    return " ".join(text.split())[:ITEM_TEXT_MAX]


def parse_list(text: str) -> dict[int, dict] | None:
    """The last numbered list with owners in an advisor's reply: {n: {"text", "owner"}}, or None.

    A list restarts at 1 (or a). An item runs until the next item or a blank line. It counts only
    when it has at least 2 items and at least half of them have a readable owner.
    """
    lists, cur, last = [], None, None
    for line in (text or "").splitlines():
        m = _LIST_LINE.match(line)
        if m:
            n = _index(m.group("key"))
            if cur is None or n == 1 or (last is not None and n <= last):
                cur = {}
                lists.append(cur)
            rest = m.group("rest")
            cur[n] = {"text": rest, "owner": _owner(rest)}
            last = n
        elif cur is not None and last is not None and line.strip():
            if last in cur and not cur[last].get("closed"):
                cur[last]["text"] += " " + line.strip()
        elif cur is not None and last is not None and last in cur:
            cur[last]["closed"] = True  # a blank line ends the item
    for lst in reversed(lists):
        owned = sum(1 for i in lst.values() if i["owner"])
        if len(lst) >= 2 and owned >= 2 and owned * 2 >= len(lst):
            return {n: {"text": _clean(i["text"]), "owner": i["owner"]} for n, i in lst.items()}
    return None


def parse_reply(message: str) -> dict[int, str] | None:
    """Skope's numbered reply: {n: answer text}, or None if the message isn't one.

    It must start with a marker. Later markers must count up; a mid-line marker must be exactly the
    next number (so "I'll do 2. Then..." doesn't split an answer), and all markers are the same kind
    (numbers or letters).
    """
    text = (message or "").strip()
    marks = []
    for m in _REPLY_MARK.finditer(text):
        key, start = m.group("key"), m.start()
        if not marks:
            if start != 0:
                return None
        else:
            prev_key = marks[-1][0]
            if key.isdigit() != prev_key.isdigit():
                continue
            n, prev = _index(key), _index(prev_key)
            line_start = start == 0 or text[start - 1] == "\n" or text[:start].endswith("\n")
            if (line_start and n <= prev) or (not line_start and n != prev + 1):
                continue
        marks.append((key, start, m.end()))
    if not marks:
        return None
    out = {}
    for i, (key, _, end) in enumerate(marks):
        stop = marks[i + 1][1] if i + 1 < len(marks) else len(text)
        answer = " ".join(text[end:stop].split())
        if answer:
            out[_index(key)] = answer
    return out or None


def plan(message: str, history: list, cap: int) -> dict | None:
    """Per-item routing for a numbered reply, or None to route the message normally.

    history: turns (objects or dicts with role, content, speaker). Only the advisor replies after
    Skope's last message are looked at, newest first; the first with an owner list is used.
    Returns {"speaker", "groups": {agent_id: [item]}, "order": [agent_id], "unmatched": [item],
    "dropped": [item]}, each item {"n", "list_text", "answer", "owner"} (owner "self" = Skope).
    """
    reply = parse_reply(message)
    if not reply:
        return None
    found = None
    for turn in reversed(history):
        role = turn["role"] if isinstance(turn, dict) else turn.role
        if role == "user":
            break
        content = turn["content"] if isinstance(turn, dict) else turn.content
        lst = parse_list(content)
        if lst:
            speaker = (turn.get("speaker") if isinstance(turn, dict) else turn.speaker) or "the advisor"
            found = (speaker, lst)
            break
    if not found:
        return None
    speaker, lst = found
    groups, order, unmatched = {}, [], []
    for n, answer in reply.items():
        item = lst.get(n)
        owner = item["owner"] if item else None
        entry = {"n": n, "answer": answer, "list_text": item["text"] if item else None, "owner": owner}
        if owner is None:
            unmatched.append(entry)
            continue
        aid = ORCH if owner == "self" else owner
        if aid not in groups:
            groups[aid] = []
            order.append(aid)
        groups[aid].append(entry)
    if not groups:
        return None  # nothing matched an owner: not really a reply to this list
    dropped = []
    for aid in order[cap:]:
        dropped.extend(groups.pop(aid))
    order = order[:cap]
    return {"speaker": speaker, "groups": groups, "order": order, "unmatched": unmatched, "dropped": dropped}


def _nums(items: list[dict]) -> str:
    ns = [str(i["n"]) for i in items]
    return ns[0] if len(ns) == 1 else ", ".join(ns[:-1]) + " and " + ns[-1]


def reason(items: list[dict], speaker: str) -> str:
    word = "item" if len(items) == 1 else "items"
    base = f"answering {word} {_nums(items)} of {speaker}'s list"
    own = [i for i in items if i["owner"] == "self"]
    if own:
        base += f" ({FOUNDER_NAME}'s {'item' if len(own) == 1 else 'items'}: {_nums(own)})"
    return base


def block(items: list[dict], speaker: str, keyword_routed: list[dict] = ()) -> str:
    """What one advisor is asked: only its own items, with the list item and Skope's answer."""
    lines = [
        f'<numbered_reply list_by="{speaker}">',
        f"{FOUNDER_NAME} replied to the numbered list in {speaker}'s last message, one answer per item. "
        "These items were routed to you: answer only these. Start each with its number and a few words "
        'naming the item, e.g. "1 (design brief): ...". The other items went to other advisors: don\'t answer '
        "them or take them over.",
    ]
    own = [i for i in items if i["owner"] == "self"]
    if own:
        lines.append(
            f"{'Item' if len(own) == 1 else 'Items'} {_nums(own)} {'is' if len(own) == 1 else 'are'} {FOUNDER_NAME}'s own "
            f"{'task' if len(own) == 1 else 'tasks'}: acknowledge each in one short line "
            '(e.g. "3 (project file): noted.") and update the plan, or propose a project update, only if needed.'
        )
    for i in items:
        lines.append(f"\nItem {i['n']} of {speaker}'s list: {i['list_text']}\n{FOUNDER_NAME}'s answer to {i['n']}: {i['answer']}")
    for i in keyword_routed:
        why = "has no item" if i["list_text"] is None else "has no readable owner for that item"
        ctx = f" (the item: {i['list_text']})" if i["list_text"] else ""
        lines.append(
            f"\n{FOUNDER_NAME}'s answer to {i['n']}: {i['answer']}{ctx}\n"
            f"{speaker}'s list {why} {i['n']}, so this reached you by keyword routing. If it isn't clearly yours, "
            "ask one short question instead of guessing."
        )
    lines.append("</numbered_reply>")
    return "\n".join(lines)


def dropped_note(dropped: list[dict], cap: int) -> str:
    if not dropped:
        return ""
    who = {}
    for i in dropped:
        who.setdefault(i["owner"], []).append(i)
    parts = [f"{_nums(v)} ({names_display(k)})" for k, v in who.items()]
    return (f"_(Only {cap} advisors answer per message, so item{'s' if len(dropped) > 1 else ''} "
            f"{', '.join(parts)} wasn't sent. Send {'them' if len(dropped) > 1 else 'it'} again on {'their' if len(dropped) > 1 else 'its'} own.)_")


def names_display(owner: str) -> str:
    return FOUNDER_NAME if owner == "self" else load_agent(owner)["display_name"]
