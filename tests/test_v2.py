"""v2 tests (SQLite, no API calls): storage, project memory proposals and approval,
chat history, Jonas's Notebook, the cron secret, and the owner-only rules."""
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor import memory, notebook, storage  # noqa: E402

PW = {"X-App-Password": "test-only-pw"}


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("APP_PASSWORD", "test-only-pw")
    monkeypatch.delenv("GUEST_KEY", raising=False)
    from api.index import app

    return TestClient(app)


def fake_ask(monkeypatch, reply="Answer.", record=None):
    """Replace the chat's Claude call. reply may be a function of (system_prompt, content)."""
    import api.index as idx

    async def _ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None, fetch=False):
        if record is not None:
            record.append({"system": system_prompt, "content": user_content, "fetch": fetch})
        text = reply(system_prompt, user_content) if callable(reply) else reply
        return {"text": text, "stop_reason": "end_turn"}

    monkeypatch.setattr(idx, "ask", _ask)


# ---------- storage (SQLite) ----------
def test_storage_uses_sqlite_and_creates_tables(_isolated_sqlite):
    assert storage.backend() == "sqlite" and storage.available()
    storage.ensure_schema()
    assert _isolated_sqlite.exists()
    import sqlite3
    names = {r[0] for r in sqlite3.connect(_isolated_sqlite).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"project", "conversations", "messages", "proposals", "notebook_entries"} <= names


def test_backend_selection(monkeypatch):
    monkeypatch.setenv("POSTGRES_URL", "postgres://user:pw@example.invalid/db")
    assert storage.backend() == "postgres"
    monkeypatch.delenv("POSTGRES_URL")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pw@example.invalid/db")
    assert storage.backend() == "postgres"
    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv("VERCEL", "1")
    assert storage.backend() is None and not storage.available()  # read-only filesystem: no SQLite on Vercel


def test_project_defaults_and_partial_save():
    p = storage.get_project()
    assert p == {"app_idea": "", "stage": None, "next_milestone": "", "deadlines": [], "key_decisions": [],
                 "updated_at": None}
    storage.save_project({"app_idea": "Dog-walking app", "deadlines": ["Beta by 2027-01-15"]})
    p = storage.save_project({"stage": 2})
    assert p["app_idea"] == "Dog-walking app" and p["stage"] == 2 and p["deadlines"] == ["Beta by 2027-01-15"]
    assert p["updated_at"]


def test_conversations_messages_and_delete():
    cid = storage.create_conversation("First chat", "auto")
    storage.add_messages(cid, "auto", [{"role": "user", "content": "hi"},
                                       {"role": "assistant", "content": "hello", "agent_id": "orchestrator",
                                        "speaker": "Amara", "meta": {"reason": "x"}}])
    storage.add_messages(cid, "team", [{"role": "user", "content": "again"}])
    conv = storage.get_conversation(cid)
    assert [m["content"] for m in conv["messages"]] == ["hi", "hello", "again"]
    assert conv["messages"][1]["meta"] == {"reason": "x"} and conv["last_mode"] == "team"
    other = storage.create_conversation("Second chat", "auto")
    storage.add_messages(other, "auto", [{"role": "user", "content": "x"}])
    listed = storage.list_conversations()
    assert [c["id"] for c in listed] == [other, cid]  # most recently updated first
    assert listed[1]["message_count"] == 3
    assert storage.delete_conversation(cid) and storage.get_conversation(cid) is None
    assert not storage.delete_conversation(cid)


def test_notebook_entries_newest_first():
    for i in range(4):
        storage.add_notebook_entry("manual", [{"title": f"T{i}", "why": "w", "status": "new", "sources": []}])
    entries = storage.list_notebook_entries()
    assert [e["trends"][0]["title"] for e in entries] == ["T3", "T2", "T1", "T0"]
    assert [e["trends"][0]["title"] for e in storage.list_notebook_entries(limit=3)] == ["T3", "T2", "T1"]
    assert storage.recent_entry_exists("manual", 1) and not storage.recent_entry_exists("scheduled", 1)


# ---------- memory: parsing and proposals ----------
PROJECT = {"app_idea": "Dog walking", "stage": 1, "next_milestone": "", "deadlines": ["Beta by May"],
           "key_decisions": [], "updated_at": None}


def test_extract_updates_strips_block():
    text = ('Great progress.\n<project_update>\n[{"field": "stage", "value": 2},'
            ' {"field": "key_decisions", "op": "add", "item": "Use Lovable"}]\n</project_update>')
    clean, raw = memory.extract_updates(text)
    assert clean == "Great progress." and len(raw) == 2


def test_extract_updates_handles_cut_off_and_junk():
    clean, raw = memory.extract_updates('Plan.\n<project_update>\n[{"field": "stage", "va')
    assert clean == "Plan." and raw == []
    assert memory.extract_updates("No block here.") == ("No block here.", [])


def test_proposals_validate_and_fill_old_values():
    raw = [
        {"field": "stage", "value": 2},
        {"field": "stage", "value": 9},                     # out of range
        {"field": "secret_field", "value": "x"},            # unknown field
        {"field": "app_idea", "value": "Dog walking"},      # no change
        {"field": "deadlines", "op": "add", "item": "beta by may"},   # already there (case-insensitive)
        {"field": "deadlines", "op": "remove", "item": "BETA BY MAY"},
        {"field": "key_decisions", "op": "add", "item": "Build with Lovable"},
    ]
    got = memory.proposals_from(raw, PROJECT)
    assert [(p["field"], p["op"]) for p in got] == [("stage", "set"), ("deadlines", "remove"), ("key_decisions", "add")]
    assert got[0]["old"] == 1 and got[0]["new"] == 2
    assert got[1]["item"] == "Beta by May" and got[1]["new"] == []
    assert got[2]["old"] == [] and got[2]["new"] == ["Build with Lovable"]
    assert memory.describe(got[0]) == "Current stage: 1 – Idea & validation → 2 – Design"


def test_resolve_is_stale_safe_and_supports_edits():
    p = memory.make_proposal({"field": "next_milestone", "value": "Finish wireframes"}, PROJECT)
    assert memory.resolve(p, PROJECT) == ("Finish wireframes", "Finish wireframes")
    assert memory.resolve(p, PROJECT, edited="Finish 5 wireframes")[0] == "Finish 5 wireframes"
    with pytest.raises(memory.StaleProposal):
        memory.resolve(p, PROJECT | {"next_milestone": "Something else"})
    add = memory.make_proposal({"field": "key_decisions", "op": "add", "item": "A"}, PROJECT)
    # list ops apply to the current list, keeping changes made since
    assert memory.resolve(add, PROJECT | {"key_decisions": ["B"]})[0] == ["B", "A"]
    with pytest.raises(ValueError):
        memory.resolve(memory.make_proposal({"field": "stage", "value": 3}, PROJECT), PROJECT, edited=12)


def mkproject(**kw):
    """A project in the database (phase A). Returns its dict."""
    return storage.create_project({"name": "Dog walker"} | kw)


# ---------- memory through the API ----------
AMARA_REPLY = ('You finished validation, so you are in Design now.\n<project_update>\n'
               '[{"field": "stage", "value": 2}, {"field": "deadlines", "op": "add", "item": "Designs done by 2027-01-10"}]\n'
               '</project_update>')


def test_amara_gets_project_file_and_proposes_without_saving(client, monkeypatch):
    proj = mkproject(app_idea="Dog-walking marketplace", stage=1)
    calls = []
    fake_ask(monkeypatch, AMARA_REPLY, calls)
    r = client.post("/api/chat", headers=PW, json={"message": "I validated my idea. What's next?", "mode": "auto",
                                                   "project_id": proj["id"]})
    body = r.json()
    assert r.status_code == 200 and [a["id"] for a in body["answers"]] == ["orchestrator"]
    assert "<project_file" in calls[0]["content"] and "Dog-walking marketplace" in calls[0]["content"]
    amara = body["answers"][0]
    assert "<project_update>" not in amara["content"] and "<project_update>" not in amara["text"]
    assert [p["field"] for p in amara["proposals"]] == ["stage", "deadlines"]
    assert all(p["status"] == "pending" for p in amara["proposals"])
    assert storage.get_project_by_id(proj["id"])["stage"] == 1  # nothing saved until approved


def test_stage_advisors_do_not_get_project_file_or_propose(client, monkeypatch):
    proj = mkproject(app_idea="Secret idea text")
    calls = []
    fake_ask(monkeypatch, AMARA_REPLY, calls)  # even if an advisor wrote a block, it is ignored
    body = client.post("/api/chat", headers=PW, json={"message": "How should I price my app?", "mode": "auto",
                                                      "project_id": proj["id"]}).json()
    assert body["answers"] and all(a["id"] != "orchestrator" for a in body["answers"])
    assert not any("<project_file" in c["content"] for c in calls)
    assert all("proposals" not in a and "<project_update>" not in a["content"] for a in body["answers"])
    assert storage.list_proposals() == []


def test_team_merge_gets_project_file_but_advisor_inputs_do_not(client, monkeypatch):
    proj = mkproject(app_idea="Dog walking")
    calls = []
    fake_ask(monkeypatch, lambda s, c: AMARA_REPLY if "<advisor_answers>" in c else "input", calls)
    q = "Should I add ads with AdMob or a paywall, and how do I write the store description for launch?"
    body = client.post("/api/chat", headers=PW, json={"message": q, "mode": "team", "project_id": proj["id"]}).json()
    n = len(body["answers"])
    assert n >= 2 and body["merged"]["id"] == "orchestrator"
    assert not any("<project_file" in c["content"] for c in calls[:n])
    assert "<project_file" in calls[n]["content"]
    assert [p["field"] for p in body["merged"]["proposals"]] == ["stage", "deadlines"]


def _propose(client, monkeypatch, pid=None):
    fake_ask(monkeypatch, AMARA_REPLY)
    if pid is None:
        pid = mkproject(stage=1)["id"]
    else:
        storage.update_project(pid, {"stage": 1, "deadlines": []})
    body = client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator",
                                                      "project_id": pid}).json()
    return {p["field"]: p for p in body["answers"][0]["proposals"]}, pid


def test_approve_dismiss_and_edit(client, monkeypatch):
    props, pid = _propose(client, monkeypatch)
    r = client.post(f"/api/proposals/{props['stage']['id']}/approve", headers=PW)
    assert r.status_code == 200 and r.json()["project"]["stage"] == 2
    assert r.json()["proposal"]["status"] == "approved"
    assert client.post(f"/api/proposals/{props['stage']['id']}/approve", headers=PW).status_code == 409
    assert client.post(f"/api/proposals/{props['deadlines']['id']}/dismiss", headers=PW).status_code == 200
    assert storage.get_project_by_id(pid)["deadlines"] == []

    props, _ = _propose(client, monkeypatch, pid)  # stage is back to 1
    r = client.post(f"/api/proposals/{props['deadlines']['id']}/approve", headers=PW,
                    json={"value": "Designs done by 2027-01-20"})
    assert r.json()["project"]["deadlines"] == ["Designs done by 2027-01-20"]
    r = client.post(f"/api/proposals/{props['stage']['id']}/approve", headers=PW, json={"value": 3})
    assert r.json()["project"]["stage"] == 3
    assert client.post("/api/proposals/nope/approve", headers=PW).status_code == 404


def test_stale_proposal_is_refused(client, monkeypatch):
    props, pid = _propose(client, monkeypatch)
    client.put(f"/api/projects/{pid}", headers=PW, json={"stage": 4})  # owner edits the project directly
    r = client.post(f"/api/proposals/{props['stage']['id']}/approve", headers=PW)
    assert r.status_code == 409 and storage.get_project_by_id(pid)["stage"] == 4


def test_project_page_api(client):
    r = client.post("/api/projects", headers=PW, json={"name": "  Habit   app ", "app_idea": "  Habit   tracker ",
                                                         "stage": 3, "key_decisions": ["Flutter", "Flutter", " "]})
    assert r.status_code == 201
    pid = r.json()["project"]["id"]
    p = client.get(f"/api/projects/{pid}", headers=PW).json()
    assert p["project"]["name"] == "Habit app" and p["project"]["app_idea"] == "Habit tracker"
    assert p["project"]["key_decisions"] == ["Flutter"] and p["stages"]["3"] == "Build with AI" and p["pending"] == []
    assert client.put(f"/api/projects/{pid}", headers=PW, json={"stage": 9}).status_code == 422
    assert client.put(f"/api/projects/{pid}", headers=PW, json={"name": " "}).status_code == 422


# ---------- chat history ----------
def test_chat_is_saved_and_can_be_continued_and_deleted(client, monkeypatch):
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    first = client.post("/api/chat", headers=PW, json={"message": "How do I price my app?", "mode": "revenue-advisor"}).json()
    cid = first["conversation_id"]
    assert cid and first["saved"]
    history = [{"role": "user", "content": f"m{i}"} for i in range(10)]
    second = client.post("/api/chat", headers=PW, json={"message": "And a free trial?", "mode": "revenue-advisor",
                                                         "conversation_id": cid, "history": history}).json()
    assert second["conversation_id"] == cid
    # advisors still get only the last 6 messages
    assert "m3" not in calls[-1]["content"] and "m4" in calls[-1]["content"] and "m9" in calls[-1]["content"]

    listed = client.get("/api/conversations", headers=PW).json()["conversations"]
    assert [c["id"] for c in listed] == [cid] and listed[0]["title"] == "How do I price my app?"
    conv = client.get(f"/api/conversations/{cid}", headers=PW).json()
    assert [(m["role"], m["content"]) for m in conv["messages"]] == [
        ("user", "How do I price my app?"), ("assistant", "Answer."),
        ("user", "And a free trial?"), ("assistant", "Answer.")]
    assert conv["messages"][1]["agent_id"] == "revenue-advisor" and conv["messages"][1]["mode"] == "revenue-advisor"

    assert client.delete(f"/api/conversations/{cid}", headers=PW).status_code == 204
    assert client.get(f"/api/conversations/{cid}", headers=PW).status_code == 404
    assert client.delete(f"/api/conversations/{cid}", headers=PW).status_code == 404


def test_reopened_chat_shows_its_proposals(client, monkeypatch):
    fake_ask(monkeypatch, AMARA_REPLY)
    proj = mkproject(stage=1)
    body = client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator",
                                                      "project_id": proj["id"]}).json()
    conv = client.get(f"/api/conversations/{body['conversation_id']}", headers=PW).json()
    assert [p["field"] for p in conv["messages"][1]["proposals"]] == ["stage", "deadlines"]


def test_team_plan_saved_as_one_message_with_inputs(client, monkeypatch):
    fake_ask(monkeypatch, lambda s, c: "Plan." if "<advisor_answers>" in c else "input")
    q = "Should I add ads with AdMob or a paywall, and how do I write the store description for launch?"
    body = client.post("/api/chat", headers=PW, json={"message": q, "mode": "team"}).json()
    msgs = client.get(f"/api/conversations/{body['conversation_id']}", headers=PW).json()["messages"]
    assert len(msgs) == 2 and msgs[1]["meta"]["merged"] and len(msgs[1]["meta"]["inputs"]) == len(body["answers"])


def test_chat_works_without_a_database(client, monkeypatch):
    monkeypatch.setenv("VERCEL", "1")  # on Vercel with no DATABASE_URL
    fake_ask(monkeypatch, AMARA_REPLY)
    r = client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator"})
    assert r.status_code == 200 and r.json()["conversation_id"] is None
    assert r.json()["answers"][0]["proposals"] == []
    assert client.get("/api/experts", headers=PW).json()["storage"] is False
    for path in ("/api/projects", "/api/ideas", "/api/notebook", "/api/conversations"):
        assert client.get(path, headers=PW).status_code == 503


# ---------- Jonas's Notebook ----------
SEARCH_URLS = ["https://knowyourmeme.com/memes/a", "https://www.example.com/news/b/", "https://trends.google.com/c"]
JONAS_JSON = """{"trends": [
 {"title": "Meme A", "why": "Everyone remixes it.", "status": "new", "sources": ["https://knowyourmeme.com/memes/a", "https://made-up.example/x"]},
 {"title": "Trend B", "why": "Big news.", "status": "still trending", "sources": ["https://www.example.com/news/b"]},
 {"title": "Trend C", "why": "Made up.", "status": "new", "sources": ["https://not-in-results.example/c"]},
 {"title": "Trend D", "why": "Rising searches.", "status": "weird", "sources": ["https://trends.google.com/c"]}
]}"""


def fake_jonas(monkeypatch, text=JONAS_JSON, record=None, error=None):
    import advisor.claude_client as cc

    async def _ask(system_prompt, user_content, web_search_max_uses=0):
        if record is not None:
            record.append({"content": user_content, "max_uses": web_search_max_uses})
        if error:
            return {"text": "", "error": error}
        return {"text": text, "stop_reason": "end_turn", "sources": [], "search_urls": SEARCH_URLS,
                "usage": {"web_search_requests": 3}}

    monkeypatch.setattr(cc, "ask", _ask)


def test_parse_trends_keeps_only_real_links():
    trends = notebook.parse_trends("```json\n" + JONAS_JSON + "\n```", SEARCH_URLS)
    assert [t["title"] for t in trends] == ["Meme A", "Trend B", "Trend D"]   # C had no real link
    assert trends[0]["sources"] == ["https://knowyourmeme.com/memes/a"]
    assert trends[1]["sources"] == ["https://www.example.com/news/b/"]       # matched despite trailing slash
    assert [t["status"] for t in trends] == ["new", "still trending", "new"]  # unknown status -> new
    assert notebook.parse_trends("Sorry, no JSON today.", SEARCH_URLS) == []


def test_run_reads_last_three_entries_and_saves(monkeypatch):
    for i in range(4):
        storage.add_notebook_entry("scheduled", [{"title": f"Old {i}", "why": "w", "status": "new", "sources": []}])
    storage.add_notebook_entry("manual", [{"title": "Meme A", "why": "w", "status": "new", "sources": []}])
    calls = []
    fake_jonas(monkeypatch, record=calls)
    entry = asyncio.run(notebook.run("manual"))
    prompt = calls[0]["content"]
    assert calls[0]["max_uses"] == 3 and "<notebook_run" in prompt
    assert "Meme A" in prompt and "Old 3" in prompt and "Old 2" in prompt and "Old 1" not in prompt
    assert entry["trigger"] == "manual" and len(entry["trends"]) == 3
    assert entry["trends"][0]["status"] == "still trending"  # same title as a recent entry
    assert storage.list_notebook_entries()[0]["id"] == entry["id"]


def test_run_without_usable_trends_saves_nothing(monkeypatch):
    fake_jonas(monkeypatch, text="no json")
    with pytest.raises(notebook.NotebookError):
        asyncio.run(notebook.run("manual"))
    fake_jonas(monkeypatch, error="Claude API error 529.")
    with pytest.raises(notebook.NotebookError):
        asyncio.run(notebook.run("scheduled"))
    assert storage.list_notebook_entries() == []


def test_notebook_api_run_now_and_list(client, monkeypatch):
    fake_jonas(monkeypatch)
    r = client.post("/api/notebook/run", headers=PW)
    assert r.status_code == 200 and r.json()["entry"]["trigger"] == "manual"
    items = client.get("/api/notebook", headers=PW).json()["items"]
    assert len(items) == 3 and items[0]["trigger"] == "manual" and items[0]["title"] == "Meme A"
    assert client.post("/api/notebook/run").status_code == 401
    fake_jonas(monkeypatch, text="nothing")
    assert client.post("/api/notebook/run", headers=PW).status_code == 502


def test_chatting_with_jonas_does_not_create_entries(client, monkeypatch):
    fake_ask(monkeypatch, "Here are some memes.")
    r = client.post("/api/chat", headers=PW, json={"message": "What memes are trending?", "mode": "auto"})
    assert [a["id"] for a in r.json()["answers"]] == ["trend-scout"]
    assert storage.list_notebook_entries() == []


# ---------- cron auth ----------
def test_cron_right_secret_runs_jonas(client, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "test-cron-secret")
    fake_jonas(monkeypatch)
    r = client.get("/api/cron/jonas", headers={"Authorization": "Bearer test-cron-secret"})
    assert r.status_code == 200 and r.json()["entry"]["trigger"] == "scheduled"
    # a repeated delivery soon after doesn't run twice
    r = client.get("/api/cron/jonas", headers={"Authorization": "Bearer test-cron-secret"})
    assert r.status_code == 200 and r.json()["skipped"]
    assert len(storage.list_notebook_entries()) == 1


@pytest.mark.parametrize("headers", [
    {"Authorization": "Bearer wrong-secret"},
    {"Authorization": "test-cron-secret"},           # missing "Bearer "
    {"Authorization": "Bearer test-cron-secret-x"},
    {},                                               # missing header
    {"X-App-Password": "test-only-pw"},               # the app password is not the cron secret
])
def test_cron_wrong_or_missing_secret_is_refused(client, monkeypatch, headers):
    monkeypatch.setenv("CRON_SECRET", "test-cron-secret")
    calls = []
    fake_jonas(monkeypatch, record=calls)
    assert client.get("/api/cron/jonas", headers=headers).status_code == 401
    assert calls == [] and storage.list_notebook_entries() == []


@pytest.mark.parametrize("secret", [None, ""])
def test_cron_refused_when_secret_not_configured(client, monkeypatch, secret):
    if secret is None:
        monkeypatch.delenv("CRON_SECRET", raising=False)
    else:
        monkeypatch.setenv("CRON_SECRET", secret)
    fake_jonas(monkeypatch)
    for h in ({}, {"Authorization": "Bearer "}, {"Authorization": "Bearer"}):
        assert client.get("/api/cron/jonas", headers=h).status_code == 401


# ---------- owner only ----------
OWNER_ROUTES = [
    ("get", "/api/projects", None), ("post", "/api/projects", {"name": "x"}), ("get", "/api/projects/x", None),
    ("put", "/api/projects/x", {"stage": 2}), ("post", "/api/projects/x/archive", None),
    ("post", "/api/projects/x/restore", None), ("post", "/api/projects/x/notes/tidy", None),
    ("get", "/api/projects/x/notes/archive", None), ("post", "/api/promote", {"idea_id": "x"}),
    ("get", "/api/ideas", None), ("post", "/api/ideas", {"title": "x"}), ("put", "/api/ideas/x", {"title": "y"}),
    ("post", "/api/ideas/from-notebook/x", None), ("post", "/api/ideas/from-message/x", None),
    ("post", "/api/proposals/x/approve", None), ("post", "/api/proposals/x/dismiss", None),
    ("get", "/api/conversations", None), ("get", "/api/conversations/x", None), ("delete", "/api/conversations/x", None),
    ("get", "/api/notebook", None), ("post", "/api/notebook/run", None),
]


@pytest.mark.parametrize("method,path,body", OWNER_ROUTES)
def test_every_v2_route_needs_the_app_password(client, monkeypatch, method, path, body):
    monkeypatch.setenv("GUEST_KEY", "test-guest-key")
    for headers in ({}, {"X-App-Password": "test-guest-key"}, {"X-App-Password": "wrong"}):
        kwargs = {"headers": headers} | ({"json": body} if body else {})
        assert getattr(client, method)(path, **kwargs).status_code == 401, (path, headers)
