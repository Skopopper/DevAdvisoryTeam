"""Numbered replies: "1) yes  2) send it  3) done" answering a numbered list in the last advisor reply.

Every number is paired, in code, with the item of that number in the most recent advisor reply's
list, so the model never guesses which item a number means (find(), pairs_block()). Owners only
decide who answers: when the list's items start with an owner (plan()), the list's items start with an owner: an advisor's first name ("1. **Priya:** finish the brief") or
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


def _title(rest: str) -> str:
    """The item's own title: its bold lead ("**Settings screen** - ..."), else the words before the
    first ":", dash or full stop, else its first 6 words. The owner prefix ("Priya:") is skipped."""
    m = _OWNER.match(rest)
    if m and _owner(rest):
        rest = rest[m.end():]
    bold = re.match(r"^\s*(?:\*\*|__)(.+?)(?:\*\*|__)", rest)
    if bold:
        t = bold.group(1)
    else:
        plain = _clean(rest)
        cut = re.search(r":|\s[\u2013\u2014-]\s|[\u2013\u2014]|\.(?:\s|$)|,|\s\(", plain)
        t = plain[:cut.start()] if cut and cut.start() > 0 else plain
        words = t.split()
        if len(words) > 8:
            t = " ".join(words[:8]) + "…"
    return _clean(t).strip(" :.-\u2013\u2014") or _clean(rest)[:40]


def owned(lst: dict[int, dict]) -> bool:
    """Owner routing applies only when at least 2 items, and at least half, have a readable owner."""
    n = sum(1 for i in lst.values() if i["owner"])
    return n >= 2 and n * 2 >= len(lst)


def _raw_lists(text: str) -> list[dict]:
    """Lists in reading order. A list restarts at 1 (or a), or when a number doesn't count up.
    An item runs until the next item or a blank line."""
    lists, cur, last = [], None, None
    for line in (text or "").splitlines():
        m = _LIST_LINE.match(line)
        if m:
            n = _index(m.group("key"))
            if cur is None or n == 1 or (last is not None and n <= last):
                cur = {}
                lists.append(cur)
            rest = m.group("rest")
            cur[n] = {"text": rest, "owner": _owner(rest), "title": _title(rest)}
            last = n
        elif cur is not None and last is not None and line.strip():
            if last in cur and not cur[last].get("closed"):
                cur[last]["text"] += " " + line.strip()
        elif cur is not None and last is not None and last in cur:
            cur[last]["closed"] = True  # a blank line ends the item
    return lists


def parse_list(text: str) -> dict[int, dict] | None:
    """The last numbered or lettered list (at least 2 items) in an advisor's reply:
    {n: {"text", "title", "owner"}}, or None. Owners may be missing (owner None); see owned().
    """
    lists = _raw_lists(text)
    found = all_lists(text, lists)
    return found[-1] if found else None


def all_lists(text: str, _parsed: list | None = None) -> list[dict[int, dict]]:
    """Every numbered or lettered list with at least 2 items in a reply, in order."""
    if _parsed is None:
        return all_lists(text, _raw_lists(text))
    return [{n: {"text": _clean(i["text"]), "title": i["title"], "owner": i["owner"]} for n, i in lst.items()}
            for lst in _parsed if len(lst) >= 2]


def parse_reply(message: str) -> dict[int, str] | None:
    """Skope's numbered reply: {n: answer text}, or None if the message isn't one.

    It must start with a marker. Later markers must count up; a mid-line "N." or "N:" must be exactly
    the next number (so "I'll do 2. Then..." doesn't split an answer) while a mid-line "N)" may skip
    ("2) x 4) y"), and all markers are the same kind (numbers or letters).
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
            # mid-line: "3)" may skip numbers ("2) x 4) y"); "3." or "3:" must be the next number
            if n <= prev or (not line_start and m.group("punct") != ")" and n != prev + 1):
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


def _field(turn, key):
    return turn.get(key) if isinstance(turn, dict) else getattr(turn, key)


def find(message: str, history: list) -> dict | None:
    """Pair Skope's numbered reply with the list in the most recent advisor reply, in code.

    Looks only at advisor replies after Skope's last message, newest first, and uses the first that
    has a list of at least 2 items. Returns {"speaker", "writer" (agent id or None), "owned",
    "pairs": [{"n", "answer", "list_text", "title", "owner"}]} (list_text None = no such item), or
    None when the message isn't a numbered reply, there is no list, or no number matches an item.
    """
    reply = parse_reply(message)
    if not reply:
        return None
    for turn in reversed(history):
        if _field(turn, "role") == "user":
            return None
        lists = all_lists(_field(turn, "content"))
        if lists:
            speaker = _field(turn, "speaker") or "the advisor"
            break
    else:
        return None
    by_name = {load_agent(a)["display_name"].lower(): a for a in names().values()}
    writer = by_name.get(speaker.lower())
    # Several lists in that reply (e.g. screens 1-5, then next steps 1-3): use the one that has all
    # of Skope's numbers; if more than one does, don't guess, ask which list.
    fits = [lst for lst in lists if any(n in lst for n in reply)]
    if not fits:
        return None
    full = [lst for lst in fits if all(n in lst for n in reply)]
    choice = full if full else fits
    if len(choice) > 1:
        n = next(iter(reply))
        return {"speaker": speaker, "writer": writer, "ambiguous": True,
                "options": [lst[n]["title"] for lst in choice if n in lst], "n": n}
    lst = choice[0]
    pairs = [{"n": n, "answer": a, "list_text": lst[n]["text"] if n in lst else None,
              "title": lst[n]["title"] if n in lst else None, "owner": lst[n]["owner"] if n in lst else None}
             for n, a in reply.items()]
    return {"speaker": speaker, "writer": writer, "owned": owned(lst), "pairs": pairs}


def plan(message: str, history: list, cap: int) -> dict | None:
    """Per-item routing by owner, or None when the list has no owners (find() still pairs items).

    Returns {"speaker", "writer", "pairs", "groups": {agent_id: [pair]}, "order": [agent_id],
    "unmatched": [pair], "dropped": [pair]} (owner "self" = Skope, whose items go to Amara).
    """
    found = find(message, history)
    if not found or found.get("ambiguous") or not found["owned"]:
        return None
    groups, order, unmatched = {}, [], []
    for entry in found["pairs"]:
        if entry["owner"] is None:
            unmatched.append(entry)
            continue
        aid = ORCH if entry["owner"] == "self" else entry["owner"]
        if aid not in groups:
            groups[aid] = []
            order.append(aid)
        groups[aid].append(entry)
    if not groups:
        return None
    dropped = []
    for aid in order[cap:]:
        dropped.extend(groups.pop(aid))
    order = order[:cap]
    return {**found, "groups": groups, "order": order, "unmatched": unmatched, "dropped": dropped}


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


def _q(text: str) -> str:
    return text.rstrip(" .")


def _pair_lines(p: dict, whose: str) -> str:
    if p["list_text"] is None:
        return (f"{FOUNDER_NAME}'s answer to {p['n']}: '{_q(p['answer'])}'.\n"
                f"{whose} has no item {p['n']}. Don't guess what it refers to: ask {FOUNDER_NAME} one short question about it.")
    return (f"Item {p['n']} of {whose}: '{_q(p['list_text'])}'.\n"
            f"{FOUNDER_NAME}'s answer: '{_q(p['answer'])}'.\n"
            f'Label your answer "{p["n"]} ({p["title"]}): ..." (the item\'s own title, not a paraphrase of {FOUNDER_NAME}\'s words).')


def _whose(speaker: str, agent_id: str | None, writer: str | None) -> str:
    return "your last reply" if agent_id and agent_id == writer else f"{speaker}'s last reply"


def pairs_block(pairs: list[dict], speaker: str, agent_id: str | None = None, writer: str | None = None) -> str:
    """A numbered reply to a list without owners: every pair goes to whoever answers."""
    whose = _whose(speaker, agent_id, writer)
    lines = [
        f'<numbered_reply list_by="{speaker}">',
        f"{FOUNDER_NAME} replied by number to the numbered list in {whose}. The app has already matched each "
        "number to its list item below; use these pairs, not your own guess about what a number means. "
        "Answer each, starting with the label given.",
    ]
    lines += ["\n" + _pair_lines(p, whose) for p in pairs]
    lines.append("</numbered_reply>")
    return "\n".join(lines)


def block(items: list[dict], speaker: str, keyword_routed: list[dict] = (),
          agent_id: str | None = None, writer: str | None = None) -> str:
    """Owner routing: only this advisor's items, each paired with Skope's answer."""
    whose = _whose(speaker, agent_id, writer)
    lines = [
        f'<numbered_reply list_by="{speaker}">',
        f"{FOUNDER_NAME} replied by number to the numbered list in {whose}. The app has already matched each "
        "number to its list item. These items were routed to you: answer only these, each starting with the "
        "label given. The other items went to other advisors: don't answer them or take them over.",
    ]
    own = [i for i in items if i["owner"] == "self"]
    if own:
        lines.append(
            f"{'Item' if len(own) == 1 else 'Items'} {_nums(own)} {'is' if len(own) == 1 else 'are'} {FOUNDER_NAME}'s own "
            f"{'task' if len(own) == 1 else 'tasks'}: acknowledge each in one short line "
            "and update the plan, or propose a project update, only if needed."
        )
    lines += ["\n" + _pair_lines(i, whose) for i in items]
    for i in keyword_routed:
        if i["list_text"] is None:
            lines.append("\n" + _pair_lines(i, whose))
        else:
            lines.append(
                "\n" + _pair_lines(i, whose) + f"\nThat item has no readable owner, so it reached you by keyword "
                f"routing. If it isn't clearly yours, ask {FOUNDER_NAME} one short question instead of guessing."
            )
    lines.append("</numbered_reply>")
    return "\n".join(lines)


def which_list_text(found: dict) -> str:
    """The one short question when a number fits more than one list in the last reply. No AI call."""
    n, opts = found["n"], found["options"]
    listed = " or ".join(f'"{o}"' for o in opts)
    whose = "My last reply" if found.get("writer") else f"{found['speaker']}'s last reply"
    return (f"Which item {n} do you mean: {listed}? {whose} had more than one numbered list. "
            f'Send it again starting with the item\'s name, e.g. "{opts[0]}: ...".')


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
