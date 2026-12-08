"""Numbered replies routed item by item to each item's owner, and the founder's name (Skope) in
every prompt. No API calls."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor import drafts, notebook, numbered  # noqa: E402
from advisor.agents import APP_AGENTS, FOUNDER_NAME, load_agent  # noqa: E402
from tests.test_v2 import PW, client  # noqa: E402,F401

AMARA_LIST = """Here's the plan for this week.

1. **Priya:** finish the design brief and send it to Diego by Friday.
2. **Ingrid:** get the revised client questions ready for the next interviews.
3. **Skope:** open your project file and confirm the stage is 2.

**Where you are:** stage 2 – Design · **Next milestone:** design brief and prototype · **By when:** Friday"""
THE_REPLY = "1) Proceed with brief  2) Proceed with draft  3) Done. It's correct."


def hist(text=AMARA_LIST, speaker="Amara"):
    return [{"role": "user", "content": "Plan my week please"},
            {"role": "assistant", "content": text, "speaker": speaker}]


# ---------- the founder's name in every prompt ----------
PROMPT_FILES = sorted((ROOT / ".claude" / "agents").glob("*.md")) + sorted((ROOT / ".claude" / "skills").glob("*/SKILL.md"))
YOU_LABEL = [
    re.compile(r"\bYou\s*\*{0,2}\s*:"),                          # "You:" / "**You:**" as a list owner
    re.compile(r"\*\*You\*\*"),                                  # "**You**" as a label
    re.compile(r"\b(?:the user|the founder)\s*\*{0,2}\s*:", re.I),  # "the user:" as an owner
    re.compile(r"(?<!never )(?<!Never )\b(?:call|label|address)\w*\s+(?:them|the founder|the user|Skope)\s+(?:as\s+)?[\"“]You[\"”]", re.I),
]


@pytest.mark.parametrize("path", PROMPT_FILES, ids=lambda p: p.parent.name if p.name == "SKILL.md" else p.stem)
def test_no_prompt_uses_you_as_the_founders_label(path):
    text = path.read_text()
    for pat in YOU_LABEL:
        assert not pat.search(text), f"{path.name}: {pat.pattern}"


def test_templates_never_label_the_founder_you():
    rendered = [
        notebook.build_prompt([], "2026-12-07"),
        drafts.tidy_prompt({"deadlines": [], "key_decisions": [], "notes_compact": "", "notes_raw": "x"}),
        drafts.promote_prompt("conversation", "hi"),
        drafts.transcript([{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo", "speaker": "Amara"}]),
        numbered.block([{"n": 3, "answer": "done", "list_text": "Skope: confirm", "title": "confirm", "owner": "self"}], "Amara"),
        numbered.pairs_block([{"n": 3, "answer": "menu", "list_text": "Settings screen", "title": "Settings screen", "owner": None}], "Priya"),
    ]
    for text in rendered:
        for pat in YOU_LABEL:
            assert not pat.search(text)
    assert drafts.transcript([{"role": "user", "content": "hi"}]).startswith("Skope: hi")


@pytest.mark.parametrize("aid", APP_AGENTS)
def test_every_agent_prompt_names_skope_and_the_numbered_rule(aid):
    p = load_agent(aid)["system_prompt"]
    assert FOUNDER_NAME == "Skope" and "the founder is Skope" in p
    assert 'never "You" or "the user"' in p
    assert "answer only your own items" in p and "never take ownership of other items" in p
    assert "the item's own title from the list" in p and "not a paraphrase of Skope's words" in p


def test_skill_has_the_name_owner_and_numbered_rules():
    s = (ROOT / ".claude/skills/advisor-answer/SKILL.md").read_text()
    assert "The founder is **Skope**" in s and "`2. **Skope:** confirm the stage`" in s
    assert "## Numbered replies" in s and "**only your own items**" in s and "never work out yourself which item" in s


def test_amara_plan_format_uses_owners_and_skope():
    p = (ROOT / ".claude/agents/orchestrator.md").read_text()
    assert "each starting with its owner in bold" in p and "`**Skope:**` for a step Skope does" in p
    assert "Items owned by Skope come to you" in p


def test_history_shows_skope_not_user(client, monkeypatch):
    seen = record(monkeypatch)
    chat(client, "What's next?", mode="orchestrator", history=hist("Sure."))
    assert "Skope: Plan my week please" in seen[0]["content"] and "User:" not in seen[0]["content"]


# ---------- parsing ----------
def test_parse_the_reported_list_and_reply():
    lst = numbered.parse_list(AMARA_LIST)
    assert {n: i["owner"] for n, i in lst.items()} == {1: "product-designer", 2: "idea-validation", 3: "self"}
    assert numbered.parse_reply(THE_REPLY) == {1: "Proceed with brief", 2: "Proceed with draft", 3: "Done. It's correct."}


@pytest.mark.parametrize("msg, expected", [
    ("1. yes\n2. no\n3. maybe", {1: "yes", 2: "no", 3: "maybe"}),
    ("1: yes\n2: no", {1: "yes", 2: "no"}),
    ("a) yes b) no", {1: "yes", 2: "no"}),
    ("2) send it", {2: "send it"}),
    ("1) I can do v2. 2) sure", {1: "I can do v2.", 2: "sure"}),
])
def test_reply_markers(msg, expected):
    assert numbered.parse_reply(msg) == expected


@pytest.mark.parametrize("msg", ["How should I price my app?", "I'll do 2. Then 3. later", "Done 1) x", "10:30 works", ""])
def test_unnumbered_messages_are_not_replies(msg):
    assert numbered.parse_reply(msg) is None


@pytest.mark.parametrize("text", [
    "1. **Priya:** finish the brief",                 # one item only
    "Just a paragraph with no list.",
])
def test_no_list(text):
    assert numbered.parse_list(text) is None


def test_a_list_without_owners_is_read_but_not_owner_routed():
    lst = numbered.parse_list("1. Do the brief\n2. Do the questions")
    assert set(lst) == {1, 2} and not numbered.owned(lst)


def test_owner_formats():
    lst = numbered.parse_list("1. Priya — brief\n2. **Hyun-woo**: pricing\n3. You: confirm\n4. Check analytics")
    assert [lst[n]["owner"] for n in (1, 2, 3, 4)] == ["product-designer", "revenue-advisor", "self", None]


# ---------- through the chat API ----------
def record(monkeypatch):
    import api.index as idx
    seen = []

    async def _ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None, fetch=False):
        seen.append({"system": system_prompt, "content": user_content})
        return {"text": "Plan." if "<advisor_answers>" in user_content else "Answer.", "stop_reason": "end_turn"}

    monkeypatch.setattr(idx, "ask", _ask)
    return seen


def chat(client, message, mode="auto", history=None):
    return client.post("/api/chat", headers=PW,
                       json={"message": message, "mode": mode, "history": history or []}).json()


def question(content):
    return content.split("<question>")[1].split("</question>")[0]


def by_agent(body, seen):
    return {a["id"]: s["content"] for a, s in zip(body["answers"], seen)}


def test_the_reported_reply_goes_item_by_item(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, THE_REPLY, history=hist())
    assert [a["id"] for a in body["answers"]] == ["product-designer", "idea-validation", "orchestrator"]
    reasons = {r["id"]: r["reason"] for r in body["routing"]}
    assert reasons["product-designer"] == "answering item 1 of Amara's list"
    assert reasons["idea-validation"] == "answering item 2 of Amara's list"
    assert reasons["orchestrator"].startswith("answering item 3 of Amara's list")
    c = by_agent(body, seen)
    # each advisor sees only its own item (list item + Skope's answer), not the others
    assert "Proceed with brief" in question(c["product-designer"]) and "Proceed with draft" not in question(c["product-designer"])
    assert "revised client questions" in question(c["idea-validation"]) and "send it to Diego" not in question(c["idea-validation"])
    assert "Done. It's correct" in question(c["orchestrator"]) and "acknowledge each in one short line" in question(c["orchestrator"])
    # ...plus the normal history
    assert all("<conversation_so_far>" in v and "Amara:" in v for v in c.values())
    assert body["merged"] is None


def test_analyze_previews_the_item_routing(client):
    r = client.post("/api/analyze", headers=PW, json={"message": THE_REPLY, "mode": "auto", "history": hist()}).json()
    assert r["directed"] and [x["id"] for x in r["routing"]] == ["product-designer", "idea-validation", "orchestrator"]


def test_an_advisor_owning_two_items_gets_them_together(client, monkeypatch):
    seen = record(monkeypatch)
    lst = "1. **Priya:** design brief\n2. **Ingrid:** client questions\n3. **Priya:** icon options"
    body = chat(client, "1) go 2) later 3) the blue one", history=hist(lst))
    assert [a["id"] for a in body["answers"]] == ["product-designer", "idea-validation"]
    assert body["routing"][0]["reason"] == "answering items 1 and 3 of Amara's list"
    q = question(seen[0]["content"])
    assert "design brief" in q and "icon options" in q and "client questions" not in q


def test_you_in_an_old_list_still_means_skope(client, monkeypatch):
    record(monkeypatch)
    lst = "1. **Diego:** set up Supabase\n2. **You:** pick a name"
    body = chat(client, "1) ok 2) SnapHabit", history=hist(lst, speaker="Amara"))
    assert [a["id"] for a in body["answers"]] == ["build-lead", "orchestrator"]


def test_skope_items_in_another_advisors_list_go_to_amara(client, monkeypatch):
    record(monkeypatch)
    lst = "1. **Skope:** add the paywall copy\n2. **Diego:** wire up RevenueCat"
    body = chat(client, "1) done 2) yes please", history=hist(lst, speaker="Hyun-woo"))
    assert [a["id"] for a in body["answers"]] == ["orchestrator", "build-lead"]
    assert body["routing"][0]["reason"].startswith("answering item 1 of Hyun-woo's list")


def test_a_number_with_no_item_is_not_guessed(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, "1) Proceed with brief 2) Proceed with draft 3) Done 4) How should I price the yearly subscription?",
                history=hist())
    ids = [a["id"] for a in body["answers"]]
    assert ids[:3] == ["product-designer", "idea-validation", "orchestrator"]  # cap of 3 reached
    amara = by_agent(body, seen)["orchestrator"]
    assert "Skope's answer to 4: 'How should I price" in amara and "ask Skope one short question" in amara
    assert "item 4: no matching owner" in {r["id"]: r["reason"] for r in body["routing"]}["orchestrator"]
    # no other advisor saw item 4
    assert all("answer to 4" not in s["content"] for a, s in zip(body["answers"], seen) if a["id"] != "orchestrator")


def test_an_unmatched_number_is_routed_by_keywords_when_there_is_room(client, monkeypatch):
    seen = record(monkeypatch)
    lst = "1. **Priya:** wireframe set\n2. **Ingrid:** client questions"
    body = chat(client, "1) go 2) ok 3) should I use a subscription or ads for revenue?", history=hist(lst))
    ids = [a["id"] for a in body["answers"]]
    assert ids[:2] == ["product-designer", "idea-validation"] and "revenue-advisor" in ids
    r = {x["id"]: x["reason"] for x in body["routing"]}["revenue-advisor"]
    assert r.startswith("item 3: no matching owner in Amara's list, routed by keywords")
    hy = by_agent(body, seen)["revenue-advisor"]
    assert "subscription or ads" in hy and "wireframe set" not in question(hy)


def test_owners_over_the_cap_are_reported_not_dropped_silently(client, monkeypatch):
    record(monkeypatch)
    lst = "\n".join(f"{n}. **{name}:** task {n}" for n, name in enumerate(["Priya", "Ingrid", "Diego", "Leila"], 1))
    body = chat(client, "1) a 2) b 3) c 4) d", history=hist(lst))
    assert len(body["answers"]) == 3 and "growth-advisor" not in [a["id"] for a in body["answers"]]
    assert "Only 3 advisors answer per message, so item 4 (Leila) wasn't sent." in body["answers"][-1]["content"]


def test_no_numbered_list_in_the_previous_reply_routes_normally(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "1) I'd like a subscription 2) and a paywall", history=hist("Sounds good, tell me more."))
    assert not any(r["reason"].startswith("answering item") for r in body["routing"])
    assert "revenue-advisor" in [a["id"] for a in body["answers"]]


def test_only_the_latest_advisor_replies_count(client, monkeypatch):
    record(monkeypatch)
    old = hist() + [{"role": "user", "content": "thanks"}, {"role": "assistant", "content": "Anytime.", "speaker": "Amara"}]
    body = chat(client, THE_REPLY, history=old)
    assert not any(r["reason"].startswith("answering item") for r in body["routing"])


def test_name_at_the_start_still_wins(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "Amara, 1) proceed 2) proceed 3) done", history=hist())
    assert [a["id"] for a in body["answers"]] == ["orchestrator"]
    assert body["routing"][0]["reason"].startswith("addressed by name")


def test_rerun_is_unaffected(client, monkeypatch):
    record(monkeypatch)
    h = [{"role": "user", "content": "How should I price my subscription app?"},
         {"role": "assistant", "content": AMARA_LIST, "speaker": "Amara"}]
    body = chat(client, "rerun", history=h)
    assert body["rerun"] == {"message": "How should I price my subscription app?"}


def test_unnumbered_messages_are_unchanged(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "Should I add a subscription or ads?", history=hist())
    assert not any(r["reason"].startswith("answering item") for r in body["routing"])
    assert "revenue-advisor" in [a["id"] for a in body["answers"]]


def test_single_advisor_mode_keeps_the_picked_advisor(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, THE_REPLY, mode="product-designer", history=hist())
    assert [a["id"] for a in body["answers"]] == ["product-designer"]


def test_team_mode_numbered_reply_does_not_merge(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, THE_REPLY, mode="team", history=hist())
    assert body["merged"] is None and len(body["answers"]) == 3
    assert not any("<advisor_answers>" in s["content"] for s in seen)


# ---------- lists without owners: numbers are paired with items in code ----------
PRIYA_LIST = """Here's a simple screen list for your habit app:

1. **Welcome screen** – one line on what the app does and a Start button.
2. **Home screen** – today's habits as checkable cards, with a "+" button to add one.
3. **Settings screen** – theme, reminder time and account.
4. Themes: light and dark, plus 3 accent colors.
5. Accessibility. Large text support and VoiceOver labels.

Ask Diego to build them in this order."""
PRIYA_REPLY = "3) This should not be a whole page. This can be a button in a corner or tucked in a menu"


def test_titles_are_read_from_the_list():
    lst = numbered.parse_list(PRIYA_LIST)
    assert [lst[n]["title"] for n in range(1, 6)] == [
        "Welcome screen", "Home screen", "Settings screen", "Themes", "Accessibility"]
    assert not numbered.owned(lst)


def test_priya_example_pairs_3_with_settings_screen(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, PRIYA_REPLY, history=hist(PRIYA_LIST, speaker="Priya"))
    assert [a["id"] for a in body["answers"]] == ["product-designer"]  # the writer answers
    assert body["routing"][0]["reason"] == "answering item 3 of Priya's list"
    q = question(seen[0]["content"])
    assert "Item 3 of your last reply: 'Settings screen – theme, reminder time and account'." in q
    assert "Skope's answer: 'This should not be a whole page. This can be a button in a corner or tucked in a menu'." in q
    assert 'Label your answer "3 (Settings screen): ..."' in q
    assert "Home screen" not in q and '"+" button' not in q  # only the item Skope answered


def test_inline_numbers_on_one_line_are_each_paired(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, "1) keep it 2) fewer cards 4) only dark mode", history=hist(PRIYA_LIST, speaker="Priya"))
    assert [a["id"] for a in body["answers"]] == ["product-designer"]
    q = question(seen[0]["content"])
    for n, title, answer in [(1, "Welcome screen", "keep it"), (2, "Home screen", "fewer cards"), (4, "Themes", "only dark mode")]:
        assert f"Item {n} of your last reply: '" in q and f'"{n} ({title}): ..."' in q and f"Skope's answer: '{answer}'" in q
    assert "Settings screen" not in q


def test_a_number_with_no_item_asks_instead_of_guessing(client, monkeypatch):
    seen = record(monkeypatch)
    chat(client, "3) a button is fine 9) what about widgets?", history=hist(PRIYA_LIST, speaker="Priya"))
    q = question(seen[0]["content"])
    assert "Skope's answer to 9: 'what about widgets?'" in q
    assert "has no item 9. Don't guess what it refers to: ask Skope one short question about it." in q


def test_no_matching_number_at_all_routes_normally(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "8) should I charge a subscription?", history=hist(PRIYA_LIST, speaker="Priya"))
    assert not any(r["reason"].startswith("answering item") for r in body["routing"])


def test_name_at_the_start_wins_but_still_gets_the_pairs(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, "Diego, 3) make it a button in a corner", history=hist(PRIYA_LIST, speaker="Priya"))
    assert [a["id"] for a in body["answers"]] == ["build-lead"]
    assert body["routing"][0]["reason"].startswith("addressed by name")
    q = question(seen[0]["content"])
    assert "Item 3 of Priya's last reply: 'Settings screen" in q and '"3 (Settings screen): ..."' in q


def test_picked_advisor_mode_still_gets_the_pairs(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, PRIYA_REPLY, mode="build-lead", history=hist(PRIYA_LIST, speaker="Priya"))
    assert [a["id"] for a in body["answers"]] == ["build-lead"]
    assert "Item 3 of Priya's last reply: 'Settings screen" in question(seen[0]["content"])


def test_unknown_writer_routes_normally_with_the_pairs(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, PRIYA_REPLY, history=hist(PRIYA_LIST, speaker="Someone"))
    assert not any(r["reason"].startswith("answering item") for r in body["routing"])
    assert all("Item 3 of Someone's last reply: 'Settings screen" in question(s["content"]) for s in seen)


def test_owner_lists_still_route_per_item_with_pairs(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, THE_REPLY, history=hist())
    assert [a["id"] for a in body["answers"]] == ["product-designer", "idea-validation", "orchestrator"]
    c = by_agent(body, seen)
    assert "Item 1 of Amara's last reply: '" in question(c["product-designer"])
    assert "Item 3 of your last reply: '" in question(c["orchestrator"])  # Amara wrote the list


def test_analyze_previews_the_writer(client):
    r = client.post("/api/analyze", headers=PW,
                    json={"message": PRIYA_REPLY, "mode": "auto", "history": hist(PRIYA_LIST, speaker="Priya")}).json()
    assert r["directed"] and [x["id"] for x in r["routing"]] == ["product-designer"]


TWO_LISTS = """Keep it to these:

1. **Onboarding (one short screen):** a single welcome.
2. **Today (home screen):** a list of today's habits.
3. **Add or edit habit:** name, how often.
4. **Progress:** a simple streak count.
5. **Settings:** reminders on or off.

Next steps:
1. **Skope:** sketch these five screens on paper.
2. **Skope:** write one sentence for each screen.
3. **Priya:** turn your sketches into a short design brief."""


def test_a_number_in_two_lists_asks_which_without_an_ai_call(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, "3) This should not be a whole page", history=hist(TWO_LISTS, speaker="Priya"))
    assert seen == [] and body["notice"] and [a["id"] for a in body["answers"]] == ["product-designer"]
    text = body["answers"][0]["text"]
    assert text.startswith('Which item 3 do you mean: "Add or edit habit" or "turn your sketches into a short design brief"?')
    assert "\n" not in text
    r = client.post("/api/analyze", headers=PW, json={"message": "3) no", "history": hist(TWO_LISTS, speaker="Priya")}).json()
    assert r["routing"][0]["reason"] == "item 3 fits more than one list: asking which"


def test_a_number_only_in_one_list_uses_that_list(client, monkeypatch):
    seen = record(monkeypatch)
    chat(client, "5) This should not be a whole page", history=hist(TWO_LISTS, speaker="Priya"))
    q = question(seen[0]["content"])
    assert "Item 5 of your last reply: 'Settings: reminders on or off'." in q and '"5 (Settings): ..."' in q


def test_skill_asks_for_one_numbered_list_per_answer():
    s = (ROOT / ".claude/skills/advisor-answer/SKILL.md").read_text()
    assert "**One numbered list per answer.**" in s
