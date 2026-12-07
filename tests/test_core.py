"""Fast checks with no API calls: NLP output, EntityRuler labels, routing, agent loading,
web-search request shape (fake client), owner-only password gate."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor.agents import APP_AGENTS, ON_DEMAND, STAGE_ADVISORS, load_agent  # noqa: E402
from advisor.nlp import analyze  # noqa: E402
from advisor.resources import load_resources  # noqa: E402
from advisor.router import route  # noqa: E402


def test_analysis_keys_are_stable():
    a = analyze("How should I price my iOS app?")
    assert set(a["nltk"]) >= {"tokens", "token_count", "keywords", "sentiment", "content_words", "sentences"}
    assert set(a["spacy"]) >= {"entities", "noun_chunks", "lemmas"}
    assert a["nltk"]["sentiment"]["label"] in {"positive", "neutral", "negative"}


def test_entity_ruler_prog_lang_and_ids():
    ents = analyze("Should I use Swift, Kotlin or React Native with Firebase?")["spacy"]["entities"]
    got = {(e["text"], e["label"], e["id"]) for e in ents}
    assert ("Swift", "PROG_LANG", "swift") in got
    assert ("Kotlin", "PROG_LANG", "kotlin") in got
    assert ("React Native", "FRAMEWORK", "react_native") in got
    assert ("Firebase", "BACKEND", "firebase") in got


def test_entity_ruler_new_labels():
    msg = ("I built it in Lovable and Claude Code. Should I use AdMob or AppLovin MAX with Unity Ads, "
           "and how does App Tracking Transparency hurt my eCPM? Do I need an LLC and an EIN? "
           "I post on TikTok and use RevenueCat.")
    got = {(e["label"], e["id"]) for e in analyze(msg)["spacy"]["entities"]}
    assert {("AI_TOOL", "ai_builder"), ("AD_NETWORK", "ad_network"), ("PRIVACY_FW", "att"),
            ("BIZ", "llc"), ("BIZ", "ein"), ("SOCIAL", "social"), ("PAYMENTS", "payments")} <= got


def test_negative_sentiment():
    a = analyze("I'm so frustrated, my app keeps crashing and users hate it.")
    assert a["nltk"]["sentiment"]["label"] == "negative"


def test_router_caps_at_three_and_falls_back():
    msg = "Plan pricing, onboarding design, Firebase backend, TestFlight beta and privacy policy for my iOS app"
    assert len(route(analyze(msg))) <= 3


def test_fallback_is_chief_of_staff():
    for msg in ("hello there", "What's next? Am I on track, and what deadline should I set?"):
        assert [r["id"] for r in route(analyze(msg))] == ["orchestrator"]


def test_router_returns_jonas_only_for_memes_and_trending():
    """Stage advisors and the fallback as before; the trend scout only on "meme"/"trending"."""
    cases = json.loads((ROOT / "docs" / "routing-test-set.json").read_text())
    for c in cases + [{"question": "What are the latest trends in AI apps this week?"}]:
        q = c["question"].lower()
        for r in route(analyze(c["question"])):
            assert r["id"] in STAGE_ADVISORS or r["id"] in ("orchestrator", *ON_DEMAND)
            if r["id"] in ON_DEMAND:
                assert "meme" in q or "trending" in q, c["question"]


@pytest.mark.parametrize("msg", [
    "What memes are going around this week?",
    "Which meme should I post for my launch?",
    "What's trending on Instagram today?",
])
def test_memes_and_trending_route_to_jonas(msg):
    assert "trend-scout" in [r["id"] for r in route(analyze(msg))]


@pytest.mark.parametrize("msg", [
    "My video went viral, how do I turn views into downloads?",
    "What are the latest trends in AI apps this week?",
    "How do I price my app?",
])
def test_viral_and_other_questions_do_not_route_to_jonas(msg):
    got = [r["id"] for r in route(analyze(msg))]
    assert "trend-scout" not in got
    if "viral" in msg:
        assert "growth-advisor" in got


def test_every_stage_advisor_is_must_at_least_twice():
    cases = json.loads((ROOT / "docs" / "routing-test-set.json").read_text())
    for adv in STAGE_ADVISORS:
        assert sum(adv in c["must"] for c in cases) >= 2, adv


def test_routing_test_set_all_pass():
    cases = json.loads((ROOT / "docs" / "routing-test-set.json").read_text())
    for c in cases:
        got = {r["id"] for r in route(analyze(c["question"]))}
        assert set(c["must"]) <= got, f"#{c['id']}: got {got}, must {c['must']}"


def test_only_trend_scout_searches_the_web():
    assert load_agent("trend-scout")["web_search_max_uses"] == 3
    assert all(load_agent(a)["web_search_max_uses"] == 0 for a in APP_AGENTS if a != "trend-scout")


@pytest.mark.parametrize("agent_id", APP_AGENTS)
def test_agents_load_with_skills_and_notes(agent_id):
    a = load_agent(agent_id)
    assert a["display_name"] and a["persona"]
    assert "# Skill:" in a["system_prompt"]
    assert "# Your knowledge notes" in a["system_prompt"]


def test_resources_parse():
    sections = load_resources()
    assert len(sections) >= 5 and all(s["links"] for s in sections)


def test_password_gate(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    from api.index import app

    c = TestClient(app)
    assert c.post("/api/login", json={"password": "nope"}).status_code == 401
    assert c.post("/api/login", json={"password": "test-only-pw"}).status_code == 204
    assert c.get("/api/experts").status_code == 401
    r = c.get("/api/experts", headers={"X-App-Password": "test-only-pw"})
    assert r.status_code == 200
    experts = r.json()["experts"]
    assert len(experts) == 10
    by_id = {e["id"]: e for e in experts}
    assert [by_id[a]["stage"] for a in STAGE_ADVISORS] == list(range(1, 9))
    assert by_id["trend-scout"]["role"] == "on-demand" and by_id["trend-scout"]["web_search"]
    assert by_id["orchestrator"]["role"] == "orchestrator"
    assert not any(e["web_search"] for e in experts if e["id"] != "trend-scout")
    # First names only, and unique first letters (avatars show one letter).
    names = [e["display_name"] for e in experts]
    assert all(" " not in n for n in names)
    assert len({n[0] for n in names}) == len(names)


def test_chat_without_api_key_returns_clear_error(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    import advisor.claude_client as cc
    monkeypatch.setattr(cc, "_client", None)
    from api.index import app

    r = TestClient(app).post(
        "/api/chat",
        headers={"X-App-Password": "test-only-pw"},
        json={"message": "How do I price my app?", "mode": "team",
              "history": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello", "speaker": "Leila"}]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["answers"] and all("ANTHROPIC_API_KEY" in a["error"] for a in body["answers"])


class _FakeMessages:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def _resp(content, stop_reason="end_turn", searches=0):
    from types import SimpleNamespace as NS
    return NS(content=content, stop_reason=stop_reason,
              usage=NS(input_tokens=10, output_tokens=5, server_tool_use=NS(web_search_requests=searches)))


def test_web_search_request_shape_and_sources(monkeypatch):
    import asyncio
    from types import SimpleNamespace as NS

    import advisor.claude_client as cc

    cite = NS(url="https://developer.apple.com/news/", title="Apple Developer News")
    paused = _resp([NS(type="server_tool_use"), NS(type="web_search_tool_result", content=[])], "pause_turn", 1)
    final = _resp([NS(type="text", text="Finding.", citations=[cite, cite]),
                   NS(type="web_search_tool_result", content=NS(error_code="max_uses_exceeded"))], searches=2)
    fake = _FakeMessages([paused, final])
    monkeypatch.setattr(cc, "_client", NS(messages=fake))

    out = asyncio.run(cc.ask("sys", "question", web_search_max_uses=3))
    first = fake.calls[0]
    assert first["model"] == "claude-haiku-5-5"
    assert first["tools"] == [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]
    assert first["max_tokens"] == cc.MAX_TOKENS_WITH_SEARCH
    # pause_turn: resend the paused assistant turn, no extra user message
    second = fake.calls[1]["messages"]
    assert [m["role"] for m in second] == ["user", "assistant"]
    assert out["sources"] == [{"url": "https://developer.apple.com/news/", "title": "Apple Developer News"}]
    assert out["usage"]["web_search_requests"] == 3
    assert "3-search limit" in out["text"]


def test_no_tools_without_web_search(monkeypatch):
    import asyncio
    from types import SimpleNamespace as NS

    import advisor.claude_client as cc

    fake = _FakeMessages([_resp([NS(type="text", text="Hi.", citations=None)])])
    monkeypatch.setattr(cc, "_client", NS(messages=fake))
    out = asyncio.run(cc.ask("sys", "question"))
    assert "tools" not in fake.calls[0] and fake.calls[0]["max_tokens"] == cc.MAX_TOKENS
    assert "sources" not in out and out["text"] == "Hi."


def test_direct_modes_accept_chief_of_staff_and_scout(monkeypatch):
    from fastapi.testclient import TestClient

    import advisor.claude_client as cc

    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(cc, "_client", None)
    from api.index import app

    c = TestClient(app)
    h = {"X-App-Password": "test-only-pw"}
    for mode in ("orchestrator", "trend-scout"):
        r = c.post("/api/chat", headers=h, json={"message": "What's trending?", "mode": mode})
        assert r.status_code == 200 and [a["id"] for a in r.json()["answers"]] == [mode]
    assert c.post("/api/chat", headers=h, json={"message": "hi", "mode": "nope"}).status_code == 400


@pytest.mark.parametrize("msg", [
    "Where do I start?",
    "What's next? I finished my designs.",
    "What should I do first: build the app or set up an LLC?",
    "What are my next steps this week?",
])
def test_planning_questions_go_to_chief_of_staff_alone(msg):
    got = route(analyze(msg))
    assert [r["id"] for r in got] == ["orchestrator"] and "planning question" in got[0]["reason"]


def test_planning_phrase_with_clear_stage_topic_stays_with_advisor():
    got = [r["id"] for r in route(analyze("My app got rejected under guideline 4.3 spam. What are my next steps?"))]
    assert got[0] == "release-compliance" and "orchestrator" not in got


def _chat_with_fake_ask(monkeypatch, mode, message):
    from fastapi.testclient import TestClient

    import api.index as idx

    calls = []

    async def fake_ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None):
        calls.append(user_content)
        return {"text": "input", "stop_reason": "end_turn"}

    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    monkeypatch.setattr(idx, "ask", fake_ask)
    r = TestClient(idx.app).post("/api/chat", headers={"X-App-Password": "test-only-pw"},
                                 json={"message": message, "mode": mode})
    assert r.status_code == 200
    return r.json(), calls


TEAM_Q = "Should I add ads with AdMob or a paywall, and how do I write the store description for launch?"


def test_team_mode_asks_advisors_for_brief_input_and_merges(monkeypatch):
    from api.index import TEAM_INPUT_NOTE

    body, calls = _chat_with_fake_ask(monkeypatch, "team", TEAM_Q)
    n = len(body["answers"])
    assert n >= 2 and body["merged"]["id"] == "orchestrator"
    assert all(TEAM_INPUT_NOTE in c for c in calls[:n])   # advisors: brief input for Amara
    assert TEAM_INPUT_NOTE not in calls[n] and "<advisor_answers>" in calls[n]  # merge prompt


def test_auto_mode_advisors_answer_normally(monkeypatch):
    from api.index import TEAM_INPUT_NOTE

    body, calls = _chat_with_fake_ask(monkeypatch, "auto", TEAM_Q)
    assert body["merged"] is None and calls and not any(TEAM_INPUT_NOTE in c for c in calls)


# ---------- owner-only gate: GUEST_KEY is ignored ----------
# Fake values only; real secrets live in environment variables, never in the repo.
def _gate_client(monkeypatch, guest=None):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    if guest is None:
        monkeypatch.delenv("GUEST_KEY", raising=False)
    else:
        monkeypatch.setenv("GUEST_KEY", guest)
    from api.index import app

    return TestClient(app)


def _login(client, pw):
    return client.post("/api/login", json={"password": pw}).status_code


def test_app_password_works_with_guest_key_set(monkeypatch):
    c = _gate_client(monkeypatch, guest="test-guest-key")
    assert _login(c, "test-only-pw") == 204
    assert c.get("/api/experts", headers={"X-App-Password": "test-only-pw"}).status_code == 200


def test_guest_key_is_ignored(monkeypatch):
    c = _gate_client(monkeypatch, guest="test-guest-key")
    assert _login(c, "test-guest-key") == 401
    h = {"X-App-Password": "test-guest-key"}
    for path in ("/api/experts", "/api/projects", "/api/notebook", "/api/conversations"):
        assert c.get(path, headers=h).status_code == 401, path
    assert c.post("/api/chat", headers=h, json={"message": "hi"}).status_code == 401


def test_wrong_password_fails(monkeypatch):
    c = _gate_client(monkeypatch, guest="test-guest-key")
    assert _login(c, "not-the-key") == 401
    assert _login(c, "test-only-pw-extra") == 401
    assert c.get("/api/experts", headers={"X-App-Password": "not-the-key"}).status_code == 401


@pytest.mark.parametrize("guest", [None, ""])
def test_empty_password_never_opens_the_gate(monkeypatch, guest):
    c = _gate_client(monkeypatch, guest=guest)
    assert _login(c, "") == 401
    assert c.get("/api/experts").status_code == 401                                    # no header
    assert c.get("/api/experts", headers={"X-App-Password": ""}).status_code == 401    # empty header
    assert _login(c, "test-only-pw") == 204
