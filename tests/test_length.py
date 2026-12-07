"""Answer length: short by default (about 100-150 words), up to about 400 on "go deeper",
per-advisor max_tokens 1500, and advisors told not to repeat each other. No API calls."""
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor import claude_client as cc, depth  # noqa: E402
from advisor.agents import load_agent  # noqa: E402
from tests.test_v2 import PW, client  # noqa: E402,F401

STAGE = ["idea-validation", "product-designer", "build-lead", "release-compliance",
         "growth-advisor", "revenue-advisor", "retention-support", "business-ops"]
ADVISORS = STAGE + ["trend-scout"]
SKILL = (ROOT / ".claude/skills/advisor-answer/SKILL.md").read_text()


# ---------- caps ----------
@pytest.mark.parametrize("aid", ADVISORS)
def test_every_advisor_cap_is_1500(aid):
    assert load_agent(aid)["max_tokens"] == 1500


def test_amara_keeps_her_cap():
    assert load_agent("orchestrator")["max_tokens"] == 1500


def test_cap_reaches_the_api_and_the_cut_off_note_stays(monkeypatch):
    calls = []

    async def create(**kw):
        calls.append(kw)
        return NS(content=[NS(type="text", text="Long answer", citations=None)], stop_reason="max_tokens",
                  usage=NS(input_tokens=1, output_tokens=1500, server_tool_use=None))

    monkeypatch.setattr(cc, "_get_client", lambda: NS(messages=NS(create=create)))
    a = load_agent("revenue-advisor")
    out = asyncio.run(cc.ask(a["system_prompt"], "q", 0, a["max_tokens"]))
    assert calls[0]["max_tokens"] == 1500
    assert "(Answer cut off at the length limit.)" in out["text"]


def test_jonas_search_room_is_not_lowered():
    a = load_agent("trend-scout")
    assert max(a["max_tokens"], cc.MAX_TOKENS_WITH_SEARCH) == cc.MAX_TOKENS_WITH_SEARCH


# ---------- prompts ----------
def test_skill_has_length_go_deeper_and_no_repeat_rules():
    assert "100–150 words" in SKILL and "400 words" in SKILL
    assert "Lead with the answer" in SKILL
    assert "No repeats" in SKILL and "Ingrid owns that" in SKILL
    assert "never shortened" in SKILL  # Amara's Where you are block
    assert "150 words or less" not in SKILL


@pytest.mark.parametrize("aid", ADVISORS + ["orchestrator"])
def test_agent_prompts_have_length_and_no_repeat_rules(aid):
    p = load_agent(aid)["system_prompt"]
    assert "100-150 words" in p and "400" in p and "lead with the answer" in p.lower()
    assert "Don't restate what another advisor" in p and "Ingrid owns that" in p


def test_amara_where_you_are_block_is_untouched():
    p = (ROOT / ".claude/agents/orchestrator.md").read_text()
    assert "**Where you are:** stage N – name · **Next milestone:** one concrete deliverable · **By when:**" in p
    assert "not counted and never shortened" in p


# ---------- go deeper ----------
@pytest.mark.parametrize("msg", [
    "Go deeper on the pricing part", "can you expand on step 2?", "More detail please",
    "Elaborate on the paywall", "I want more details about TestFlight", "explain it in more detail",
    "Let's dig deeper", "GO DEEPER",
])
def test_go_deeper_wording_is_recognized(msg):
    assert depth.wants_depth(msg)


@pytest.mark.parametrize("msg", [
    "How should I price my app?", "What's next?", "Is the deep link broken?", "Give me a detailed-free summary",
    "",
])
def test_normal_messages_are_not_go_deeper(msg):
    assert not depth.wants_depth(msg)


def record(monkeypatch):
    import api.index as idx
    seen = []

    async def _ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None, fetch=False):
        seen.append({"content": user_content, "max_tokens": max_tokens})
        return {"text": "Plan." if "<advisor_answers>" in user_content else "input", "stop_reason": "end_turn"}

    monkeypatch.setattr(idx, "ask", _ask)
    return seen


def test_go_deeper_note_only_when_asked(client, monkeypatch):
    seen = record(monkeypatch)
    client.post("/api/chat", headers=PW, json={"message": "How should I price my app?", "mode": "revenue-advisor"})
    client.post("/api/chat", headers=PW, json={"message": "Go deeper on pricing", "mode": "revenue-advisor"})
    assert "<go_deeper>" not in seen[0]["content"]
    assert "<go_deeper>" in seen[1]["content"] and "400 words" in seen[1]["content"]
    assert seen[0]["max_tokens"] == 1500                       # normal reply: the 1500 cap
    assert seen[1]["max_tokens"] == depth.DEEP_MAX_TOKENS == 2500  # go deeper: room for ~400 words plus thinking


def test_go_deeper_cap_helper():
    assert depth.max_tokens_for(1500, False) == 1500
    assert depth.max_tokens_for(None, False) is None
    assert depth.max_tokens_for(1500, True) == 2500
    assert depth.max_tokens_for(3000, True) == 3000


def test_go_deeper_in_team_mode_reaches_advisors_and_the_merge(client, monkeypatch):
    seen = record(monkeypatch)
    q = "Go deeper: should I add ads with AdMob or a paywall, and how do I write the store description for launch?"
    body = client.post("/api/chat", headers=PW, json={"message": q, "mode": "team"}).json()
    assert len(body["answers"]) >= 2
    assert all("<go_deeper>" in s["content"] for s in seen)
    assert all(s["max_tokens"] == depth.DEEP_MAX_TOKENS for s in seen)  # advisors and the merge
    # the deeper note comes after the team note, so it lifts the team-mode limit
    first = seen[0]["content"]
    assert first.index("<team_mode>") < first.index("<go_deeper>")


def test_advisors_are_told_who_else_is_answering(client, monkeypatch):
    seen = record(monkeypatch)
    q = "Should I add ads with AdMob or a paywall, and how do I write the store description for launch?"
    body = client.post("/api/chat", headers=PW, json={"message": q, "mode": "auto"}).json()
    names = [a["display_name"] for a in body["answers"]]
    assert len(names) >= 2
    for name, s in zip(names, seen):
        block = s["content"].split("<also_answering>")[1].split("</also_answering>")[0]
        assert name not in block and all(n in block for n in names if n != name)


def test_single_advisor_gets_no_also_answering_block(client, monkeypatch):
    seen = record(monkeypatch)
    client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator"})
    assert "<also_answering>" not in seen[0]["content"]
