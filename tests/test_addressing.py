"""Name addressing ("Amara, ...") and "rerun", checked before keyword routing. No API calls."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor import addressing  # noqa: E402
from advisor.agents import APP_AGENTS, load_agent  # noqa: E402
from tests.test_v2 import PW, client  # noqa: E402,F401

THE_BUG = "Amara, why did Diego take the last request? I am asking the whole prompt to be rerun on Auto."


# ---------- parsing ----------
def test_names_come_from_the_agent_files():
    n = addressing.names()
    for aid in APP_AGENTS:
        assert n[load_agent(aid)["display_name"].split()[0].lower()] == aid
    assert n["hyunwoo"] == "revenue-advisor"


@pytest.mark.parametrize("msg, ids", [
    ("Amara, what's next?", ["orchestrator"]),
    ("Amara: what's next?", ["orchestrator"]),
    ("@Amara what's next?", ["orchestrator"]),
    ("Hey Amara, what's next?", ["orchestrator"]),
    ("hello jonas! what's trending", ["trend-scout"]),
    ("Priya — is this onboarding ok?", ["product-designer"]),
    ("Hyun-woo, pricing?", ["revenue-advisor"]),
    ("Amara and Ingrid, is this idea worth it?", ["orchestrator", "idea-validation"]),
    ("Diego, Priya and Kwame: quick check", ["build-lead", "product-designer", "release-compliance"]),
    ("@Amara @Diego hi", ["orchestrator", "build-lead"]),
    ("Amara, Diego said to use Expo", ["orchestrator"]),  # Diego is in the question, not addressed
    (THE_BUG, ["orchestrator"]),
])
def test_names_at_the_start_are_addressed(msg, ids):
    assert addressing.addressed(msg)[0] == ids


@pytest.mark.parametrize("msg", [
    "why did Diego take the last request?",
    "I asked Amara yesterday about deadlines",
    "Diego's plan uses Expo, is that fine?",
    "Amara Smith said my idea is good",
    "Amaranth: an app idea for gardeners",
    "Hey, how do I price my app?",
    "Amara and Ingrid said yes, now what?",
])
def test_a_name_later_or_not_addressing_does_not_count(msg):
    assert addressing.addressed(msg)[0] == []


@pytest.mark.parametrize("msg", [
    "rerun", "Rerun.", "rerun that", "rerun on Auto", "Rerun that on auto mode", "re-run it",
    "run that again", "run it again!", "redo that", "redo", "please rerun my last message",
])
def test_rerun_commands(msg):
    assert addressing.is_rerun(msg)


@pytest.mark.parametrize("msg", [
    "I am asking the whole prompt to be rerun on Auto",
    THE_BUG,
    "rerun the numbers on my subscription pricing for the yearly plan",
    "redo my onboarding screens so they feel friendlier",
    "should I rerun my TestFlight beta?",
    "",
])
def test_long_or_other_messages_are_not_reruns(msg):
    assert not addressing.is_rerun(msg)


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


PRICE_Q = "Should I add ads with AdMob or a paywall, and how do I write the store description for launch?"


def test_the_reported_bug_goes_to_amara_not_diego(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, THE_BUG)
    assert [a["id"] for a in body["answers"]] == ["orchestrator"]
    assert body["routing"][0]["reason"].startswith("addressed by name")
    assert body["routing"][0]["score"] is None and len(seen) == 1


def test_a_name_later_in_the_message_does_not_route(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "Why did Diego suggest AdMob ads instead of a paywall for my app's pricing?")
    assert "build-lead" not in [a["id"] for a in body["answers"]]
    assert not any(r["reason"].startswith("addressed") for r in body["routing"])


def test_multiple_names_answer_together(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "Amara and Ingrid, is a habit tracker still a good idea?")
    assert [a["id"] for a in body["answers"]] == ["orchestrator", "idea-validation"]
    assert all(r["reason"].startswith("addressed by name") for r in body["routing"])


def test_addressing_in_team_mode_merges_the_named_advisors(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, "Leila and Hyun-woo, launch price and store copy?", mode="team")
    assert [a["id"] for a in body["answers"]] == ["growth-advisor", "revenue-advisor"]
    assert body["merged"] and "<advisor_answers>" in seen[-1]["content"]


def test_single_advisor_mode_keeps_the_picked_advisor(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "Amara, what do you think?", mode="product-designer")
    assert [a["id"] for a in body["answers"]] == ["product-designer"]


def test_analyze_shows_the_addressed_advisor_before_answers(client):
    r = client.post("/api/analyze", headers=PW, json={"message": THE_BUG, "mode": "auto"}).json()
    assert r["directed"] and [x["id"] for x in r["routing"]] == ["orchestrator"]
    plain = client.post("/api/analyze", headers=PW, json={"message": PRICE_Q}).json()
    assert not plain["directed"] and plain["routing"]


def history_with(question):
    return [{"role": "user", "content": question},
            {"role": "assistant", "content": "Earlier answer.", "speaker": "Diego"}]


def test_rerun_resends_the_previous_message_through_auto_routing(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, "rerun on Auto", history=history_with(PRICE_Q))
    plain = client.post("/api/analyze", headers=PW, json={"message": PRICE_Q}).json()["routing"]
    assert [a["id"] for a in body["answers"]] == [r["id"] for r in plain]
    assert body["rerun"] == {"message": PRICE_Q}
    assert all(r["reason"].startswith("rerun of your previous message") for r in body["routing"])
    for s in seen:
        assert f"<question>\n{PRICE_Q}\n</question>" in s["content"]
        assert "rerun on Auto" not in s["content"]
        assert "Earlier answer." not in s["content"]  # history before the rerun message only


def test_rerun_command_words_are_not_routed(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "redo that", history=history_with("How should I price my subscription app?"))
    assert "revenue-advisor" in [a["id"] for a in body["answers"]]
    assert body["analysis"]["nltk"]["keywords"]  # the analysis is of the previous message
    assert "redo" not in [w for w, _ in body["analysis"]["nltk"]["keywords"]]


def test_rerun_skips_an_earlier_rerun_command(client, monkeypatch):
    record(monkeypatch)
    hist = history_with(PRICE_Q) + [{"role": "user", "content": "rerun"},
                                    {"role": "assistant", "content": "Again.", "speaker": "Leila"}]
    body = chat(client, "run that again", history=hist)
    assert body["rerun"] == {"message": PRICE_Q}


def test_named_rerun_uses_the_named_advisor(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "Amara, rerun that", history=history_with(PRICE_Q))
    assert [a["id"] for a in body["answers"]] == ["orchestrator"]
    assert body["rerun"] == {"message": PRICE_Q}
    assert body["routing"][0]["reason"].startswith("addressed by name")


def test_rerun_with_no_previous_message_says_so(client, monkeypatch):
    seen = record(monkeypatch)
    body = chat(client, "rerun")
    assert seen == [] and body["notice"] and body["saved"] is False
    assert body["answers"][0]["text"].startswith("There's no previous message in this chat to rerun.")
    assert "\n" not in body["answers"][0]["text"]
    r = client.post("/api/analyze", headers=PW, json={"message": "rerun"}).json()
    assert r["directed"] and r["routing"][0]["id"] == "orchestrator"


def test_long_message_with_rerun_is_a_normal_message(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "Should I rerun my TestFlight beta before the App Store review?",
                history=history_with(PRICE_Q))
    assert "rerun" not in body
    assert "release-compliance" in [a["id"] for a in body["answers"]]


def test_rerun_is_saved_as_typed(client, monkeypatch):
    record(monkeypatch)
    body = chat(client, "rerun", history=history_with(PRICE_Q))
    assert body["saved"] and body["conversation_id"]
    msgs = client.get(f"/api/conversations/{body['conversation_id']}", headers=PW).json()["messages"]
    assert msgs[0]["content"] == "rerun"
