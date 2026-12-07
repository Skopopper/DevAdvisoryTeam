"""Phase A tests (SQLite, no API calls): the non-destructive schema step, projects, brainstorm mode,
the flat notebook, the ideas shelf and "revisit", promote, and notes (archive / tidy)."""
import json
import logging
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor import drafts, ideas, memory, storage  # noqa: E402
from tests.test_v2 import PW, client, fake_ask, mkproject  # noqa: E402,F401


def fake_amara_json(monkeypatch, payload, record=None):
    """Replace the Claude call used by Promote / Tidy notes (advisor.claude_client.ask)."""
    import advisor.claude_client as cc

    async def _ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None):
        if record is not None:
            record.append(user_content)
        text = payload(user_content) if callable(payload) else payload
        return {"text": text if isinstance(text, str) else json.dumps(text), "stop_reason": "end_turn"}

    monkeypatch.setattr(cc, "ask", _ask)


def add_items(n, trigger="manual", prefix="T"):
    trends = [{"title": f"{prefix}{i}", "why": f"why {i}", "status": "new", "sources": [f"https://example.com/{i}"]}
              for i in range(n)]
    return storage.add_notebook_entry(trigger, trends)


# ---------- schema step: non-destructive, idempotent, all-or-nothing ----------
def _old_database(path):
    """A database as the previous version left it: old tables with data, no phase A tables."""
    con = sqlite3.connect(path)
    for stmt in storage.SCHEMA:
        con.execute(stmt)
    con.execute("INSERT INTO project (id, app_idea, stage, deadlines, key_decisions, updated_at) "
                "VALUES (1, 'Old idea', 2, '[\"Beta\"]', '[]', 'x')")
    con.execute("INSERT INTO conversations VALUES ('c1', 'Old chat', 'auto', 't', 't')")
    con.execute("INSERT INTO notebook_entries VALUES ('e1', 't', 'manual', '[{\"title\": \"Old\"}]', '{}')")
    con.execute("INSERT INTO proposals (id, field, op, old_value, new_value, created_at) "
                "VALUES ('p1', 'stage', 'set', '1', '2', 't')")
    con.commit()
    con.close()


def _tables(path):
    return {r[0] for r in sqlite3.connect(path).execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_schema_step_adds_tables_and_columns_but_migrates_nothing(_isolated_sqlite):
    _old_database(_isolated_sqlite)
    storage.ensure_schema()
    assert storage.new_schema_ready()
    assert {"projects", "notes_archive", "ideas", "notebook_items"} <= _tables(_isolated_sqlite)
    assert storage.list_projects() == [] and storage.list_projects("archived") == []
    assert storage.list_ideas() == [] and storage.list_notebook_items() == []
    # old data untouched, new columns empty
    assert storage.get_project()["app_idea"] == "Old idea"
    assert [c["title"] for c in storage.list_conversations()] == ["Old chat"]
    assert storage.list_conversations()[0]["project_id"] is None
    assert [e["trends"][0]["title"] for e in storage.list_notebook_entries()] == ["Old"]
    p = storage.get_proposal("p1")
    assert p["project_id"] is None and p["kind"] == "field"


def test_schema_step_is_idempotent(_isolated_sqlite):
    _old_database(_isolated_sqlite)
    storage.ensure_schema()
    pid = mkproject()["id"]
    storage._initialized.clear()  # act like a new server process
    storage._state.clear()
    storage.ensure_schema()
    storage._initialized.clear()
    storage._state.clear()
    storage.ensure_schema()
    assert storage.new_schema_ready() and [p["id"] for p in storage.list_projects()] == [pid]
    cols = [r[1] for r in sqlite3.connect(_isolated_sqlite).execute("PRAGMA table_info(proposals)")]
    assert cols.count("project_id") == 1 and cols.count("kind") == 1


def test_schema_failure_rolls_back_and_app_keeps_running(client, monkeypatch, _isolated_sqlite, caplog):
    _old_database(_isolated_sqlite)
    monkeypatch.setattr(storage, "NEW_SCHEMA", [storage.NEW_SCHEMA[0], "CREATE TABLE broken ("])
    with caplog.at_level(logging.ERROR, logger="devadvisoryteam"):
        storage.ensure_schema()
    assert "FAILED and was rolled back" in caplog.text
    assert not storage.new_schema_ready()
    tables = _tables(_isolated_sqlite)
    assert "projects" not in tables and "broken" not in tables       # the good statement rolled back too
    cols = [r[1] for r in sqlite3.connect(_isolated_sqlite).execute("PRAGMA table_info(conversations)")]
    assert "project_id" not in cols
    # the old tables still work: chat is saved and history lists it
    fake_ask(monkeypatch, "Answer.")
    r = client.post("/api/chat", headers=PW, json={"message": "How do I price my app?", "mode": "revenue-advisor",
                                                   "project_id": "ignored-while-unavailable"})
    assert r.status_code == 200 and r.json()["saved"]
    assert len(client.get("/api/conversations", headers=PW).json()["conversations"]) == 2
    assert client.get("/api/projects", headers=PW).status_code == 503
    assert client.get("/api/experts", headers=PW).json()["projects"] is False


# ---------- projects ----------
def test_projects_create_edit_archive_restore_no_delete(client):
    pid = client.post("/api/projects", headers=PW, json={"name": "Blind dates"}).json()["project"]["id"]
    r = client.put(f"/api/projects/{pid}", headers=PW,
                   json={"name": "Blind Dates v2", "app_idea": "Dating without photos", "stage": 2,
                         "next_milestone": "Wireframes", "deadlines": ["Beta by May"], "key_decisions": ["Flutter"]})
    p = r.json()["project"]
    assert (p["name"], p["stage"], p["deadlines"], p["status"]) == ("Blind Dates v2", 2, ["Beta by May"], "active")
    assert client.post("/api/projects", headers=PW, json={"app_idea": "no name"}).status_code == 422

    assert client.post(f"/api/projects/{pid}/archive", headers=PW).json()["project"]["status"] == "archived"
    listing = client.get("/api/projects", headers=PW).json()
    assert listing["projects"] == [] and [p["id"] for p in listing["archived"]] == [pid]
    assert client.put(f"/api/projects/{pid}", headers=PW, json={"stage": 3}).status_code == 409  # restore first
    assert client.post(f"/api/projects/{pid}/restore", headers=PW).json()["project"]["status"] == "active"
    assert client.delete(f"/api/projects/{pid}", headers=PW).status_code == 405                   # no delete
    assert client.post("/api/projects/nope/archive", headers=PW).status_code == 404


def test_chats_link_to_projects_by_id_and_survive_rename_and_archive(client, monkeypatch):
    proj = mkproject(name="Alpha")
    fake_ask(monkeypatch, "Answer.")
    cid = client.post("/api/chat", headers=PW, json={"message": "How do I price it?", "mode": "revenue-advisor",
                                                     "project_id": proj["id"]}).json()["conversation_id"]
    client.put(f"/api/projects/{proj['id']}", headers=PW, json={"name": "Beta"})
    listed = client.get("/api/conversations", headers=PW).json()["conversations"]
    assert listed[0]["project_id"] == proj["id"] and listed[0]["project_name"] == "Beta"  # id link, new name
    assert client.get(f"/api/conversations/{cid}", headers=PW).json()["project_id"] == proj["id"]
    client.post(f"/api/projects/{proj['id']}/archive", headers=PW)
    assert [c["id"] for c in client.get("/api/conversations", headers=PW).json()["conversations"]] == [cid]
    r = client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator",
                                                   "project_id": proj["id"]})
    assert r.status_code == 409  # archived projects can't be chatted into until restored
    assert client.post("/api/chat", headers=PW, json={"message": "hi", "mode": "orchestrator",
                                                      "project_id": "nope"}).status_code == 404


def test_amara_reads_only_the_active_project_with_compact_notes(client, monkeypatch):
    a = mkproject(name="Alpha", app_idea="Alpha idea", notes_raw="RAW-ALPHA-SECRET")
    b = mkproject(name="Beta", app_idea="Beta idea")
    storage.update_project(a["id"], {"notes_raw": "RAW-ALPHA-SECRET"})
    with storage._db() as db:
        storage._write_project_row(db, a["id"], {"notes_compact": "Compact alpha notes"})
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator",
                                               "project_id": a["id"]})
    c = calls[0]["content"]
    assert "Alpha idea" in c and "Compact alpha notes" in c
    assert "RAW-ALPHA-SECRET" not in c and "Beta" not in c


# ---------- brainstorm mode ----------
def test_brainstorm_default_sends_no_project_file_to_anyone(client, monkeypatch):
    mkproject(app_idea="Hidden project idea")
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    client.post("/api/chat", headers=PW, json={"message": "What's next for me?", "mode": "orchestrator"})
    client.post("/api/chat", headers=PW, json={"message": "How should I price my app?", "mode": "auto"})
    assert calls and not any("<project_file" in c["content"] or "Hidden project idea" in c["content"] for c in calls)
    # and Amara proposes nothing in brainstorm mode
    fake_ask(monkeypatch, '<project_update>[{"field": "stage", "value": 2}]</project_update>Hi.')
    body = client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator"}).json()
    assert body["answers"][0]["proposals"] == []


@pytest.mark.parametrize("message", ["brainstorm", "  Brainstorm! ", "brainstorm mode"])
def test_brainstorm_checkin_shows_three_newest_items_with_no_ai_or_search_call(client, monkeypatch, message):
    add_items(2, "scheduled", "Old")
    add_items(3, "manual", "New")
    import advisor.claude_client as cc
    import api.index as idx

    async def boom(*a, **k):
        raise AssertionError("the check-in must not call Claude or search the web")

    monkeypatch.setattr(idx, "ask", boom)
    monkeypatch.setattr(cc, "ask", boom)
    body = client.post("/api/chat", headers=PW, json={"message": message, "mode": "auto"}).json()
    assert body["brainstorm"] and [a["id"] for a in body["answers"]] == ["trend-scout"]
    text = body["answers"][0]["content"]
    assert "New0" in text and "New1" in text and "New2" in text and "Old" not in text   # 3 newest overall
    assert "https://example.com/0" in text and "manual" in text
    assert body["conversation_id"] is None and storage.list_conversations() == []
    # an empty notebook still answers, without a search
    storage_empty = client.post("/api/chat", headers=PW, json={"message": "brainstorm"}).json()
    assert storage_empty["answers"]


def test_checkin_with_empty_notebook(client):
    text = client.post("/api/chat", headers=PW, json={"message": "brainstorm"}).json()["answers"][0]["content"]
    assert "empty" in text and "Fresh run" in text


def test_word_brainstorm_inside_a_sentence_is_a_normal_chat(client, monkeypatch):
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    body = client.post("/api/chat", headers=PW, json={"message": "Can we brainstorm app names?", "mode": "auto"}).json()
    assert "brainstorm" not in body and calls


# ---------- Jonas's Notebook: flat list ----------
def test_notebook_is_a_flat_newest_first_list(client, monkeypatch):
    add_items(2, "scheduled", "S")
    add_items(3, "manual", "M")
    items = client.get("/api/notebook", headers=PW).json()["items"]
    assert [i["title"] for i in items] == ["M0", "M1", "M2", "S0", "S1"]
    assert items[0]["trigger"] == "manual" and items[3]["trigger"] == "scheduled"
    assert items[0]["why"] == "why 0" and items[0]["sources"] == ["https://example.com/0"] and items[0]["created_at"]


# ---------- ideas shelf ----------
def test_save_idea_from_notebook_item_and_chat_message(client, monkeypatch):
    add_items(1, "manual", "Meme")
    item = storage.list_notebook_items()[0]
    r = client.post(f"/api/ideas/from-notebook/{item['id']}", headers=PW).json()
    assert r["idea"]["title"] == "Meme0" and r["idea"]["source"] == "jonas" and not r["existing"]
    assert "https://example.com/0" in r["idea"]["summary"]
    assert client.post(f"/api/ideas/from-notebook/{item['id']}", headers=PW).json()["existing"]   # saved once

    fake_ask(monkeypatch, "**A pet-sitter swap app**\nNeighbours trade dog-sitting.")
    body = client.post("/api/chat", headers=PW, json={"message": "Give me an idea", "mode": "orchestrator"}).json()
    mid = body["answers"][0]["message_id"]
    idea = client.post(f"/api/ideas/from-message/{mid}", headers=PW).json()["idea"]
    assert idea["title"] == "A pet-sitter swap app" and idea["source"] == "chat" and idea["status"] == "open"
    assert len(client.get("/api/ideas", headers=PW).json()["ideas"]) == 2
    client.put(f"/api/ideas/{idea['id']}", headers=PW, json={"status": "dropped"})
    assert len(client.get("/api/ideas", headers=PW).json()["ideas"]) == 1           # removed from the shelf


def test_shelf_is_never_in_context_by_default(client, monkeypatch):
    storage.add_idea("Blind dates app", "Dating without photos", "chat")
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    client.post("/api/chat", headers=PW, json={"message": "What about blind dates and dating apps?", "mode": "orchestrator"})
    client.post("/api/chat", headers=PW, json={"message": "I might revisit this later", "mode": "orchestrator"})
    assert all("Blind dates app" not in c["content"] and "<idea_file" not in c["content"] for c in calls)


def test_revisit_attaches_only_the_matching_idea_to_amara(client, monkeypatch):
    storage.add_idea("Blind dates app", "Dating without photos", "chat")
    storage.add_idea("Plant swap", "Neighbours trade cuttings", "jonas")
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    body = client.post("/api/chat", headers=PW, json={"message": "Let's revisit the blind dates app", "mode": "auto"}).json()
    assert [a["id"] for a in body["answers"]] == ["orchestrator"] and len(calls) == 1   # no extra AI call
    c = calls[0]["content"]
    assert "<idea_file" in c and "Dating without photos" in c and "Plant swap" not in c


def test_revisit_with_several_matches_asks_which_without_any_ai_call(client, monkeypatch):
    first = storage.add_idea("Blind dates app", "Dating without photos", "chat")
    storage.add_idea("Blind date nights for dog owners", "Meetups", "chat")
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    body = client.post("/api/chat", headers=PW, json={"message": "revisit blind dates", "mode": "auto"}).json()
    assert calls == [] and len(body["needs_choice"]["options"]) == 2 and "answers" not in body
    # picking one attaches only that item
    body = client.post("/api/chat", headers=PW, json={"message": "revisit blind dates", "mode": "auto",
                                                      "idea_id": first["id"]}).json()
    assert len(calls) == 1 and "Dating without photos" in calls[0]["content"] and "Meetups" not in calls[0]["content"]
    assert body["answers"][0]["id"] == "orchestrator"


def test_revisit_with_no_match_is_a_normal_chat(client, monkeypatch):
    storage.add_idea("Plant swap", "Neighbours trade cuttings", "jonas")
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    body = client.post("/api/chat", headers=PW, json={"message": "revisit the rocket idea", "mode": "orchestrator"}).json()
    assert body["answers"] and "<idea_file" not in calls[0]["content"]


def test_revisit_keywords():
    assert ideas.keywords("Let's revisit the blind dates app") == ["blind", "date"]
    assert ideas.keywords("no trigger word here") == [] and ideas.wants_revisit("Revisit it") and not ideas.wants_revisit("review it")


# ---------- promote to project ----------
DRAFT = {"name": "Blind Dates", "app_idea": "Dating without photos", "stage": 1, "next_milestone": "Interview 5 people",
         "deadlines": ["Interviews by 2027-02-01"], "key_decisions": ["Start with iOS"]}


def test_promote_a_chat_creates_a_project_only_on_approval(client, monkeypatch):
    fake_ask(monkeypatch, "Plan.")
    cid = client.post("/api/chat", headers=PW, json={"message": "Idea: dating without photos", "mode": "orchestrator"}
                      ).json()["conversation_id"]
    seen = []
    fake_amara_json(monkeypatch, DRAFT, seen)
    r = client.post("/api/promote", headers=PW, json={"conversation_id": cid})
    card = r.json()["proposal"]
    assert r.status_code == 200 and card["kind"] == "promote" and card["draft"]["name"] == "Blind Dates"
    assert "dating without photos" in seen[0].lower() and len(seen) == 1                   # one AI call
    assert storage.list_projects() == []                                                    # nothing saved yet

    r = client.post(f"/api/proposals/{card['id']}/approve", headers=PW,
                    json={"value": DRAFT | {"name": "Blind Dates MVP", "stage": 2}})
    proj = r.json()["project"]
    assert proj["name"] == "Blind Dates MVP" and proj["stage"] == 2 and proj["status"] == "active"
    assert client.get(f"/api/conversations/{cid}", headers=PW).json()["project_id"] == proj["id"]
    assert client.post(f"/api/proposals/{card['id']}/approve", headers=PW).status_code == 409


def test_promote_an_idea_marks_it_promoted_and_dismiss_creates_nothing(client, monkeypatch):
    idea = storage.add_idea("Blind dates app", "Dating without photos", "chat")
    fake_amara_json(monkeypatch, "Sure!\n```json\n" + json.dumps(DRAFT) + "\n```")
    card = client.post("/api/promote", headers=PW, json={"idea_id": idea["id"]}).json()["proposal"]
    assert client.post(f"/api/proposals/{card['id']}/dismiss", headers=PW).status_code == 200
    assert storage.list_projects() == [] and storage.get_idea(idea["id"])["status"] == "open"

    card = client.post("/api/promote", headers=PW, json={"idea_id": idea["id"]}).json()["proposal"]
    proj = client.post(f"/api/proposals/{card['id']}/approve", headers=PW).json()["project"]
    assert proj["name"] == "Blind Dates" and storage.get_idea(idea["id"])["status"] == "promoted"


def test_promote_input_checks(client, monkeypatch):
    assert client.post("/api/promote", headers=PW, json={}).status_code == 422
    assert client.post("/api/promote", headers=PW, json={"idea_id": "nope"}).status_code == 404
    idea = storage.add_idea("X idea", "y", "chat")
    fake_amara_json(monkeypatch, "I can't do that.")
    assert client.post("/api/promote", headers=PW, json={"idea_id": idea["id"]}).status_code == 502
    fake_amara_json(monkeypatch, {"name": "", "app_idea": "", "stage": 99})
    assert client.post("/api/promote", headers=PW, json={"idea_id": idea["id"]}).status_code == 502
    assert storage.list_projects() == []


# ---------- notes ----------
def test_raw_notes_are_saved_but_never_read_by_amara(client, monkeypatch):
    proj = mkproject(app_idea="Idea")
    r = client.put(f"/api/projects/{proj['id']}", headers=PW, json={"notes_raw": "line one\nline two"})
    assert r.json()["project"]["notes_raw"] == "line one\nline two"
    calls = []
    fake_ask(monkeypatch, "Answer.", calls)
    client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator", "project_id": proj["id"]})
    assert "line one" not in calls[0]["content"]
    assert client.put(f"/api/projects/{proj['id']}", headers=PW,
                      json={"notes_raw": "x" * (memory.NOTES_RAW_MAX + 1)}).status_code == 422


def test_tidy_suggestion_flag_at_3000_characters(client):
    proj = mkproject()
    p = client.put(f"/api/projects/{proj['id']}", headers=PW, json={"notes_raw": "a" * 2999}).json()["project"]
    assert not p["tidy_suggested"]
    p = client.put(f"/api/projects/{proj['id']}", headers=PW, json={"notes_raw": "a" * 3000}).json()["project"]
    assert p["tidy_suggested"] and p["notes_chars"] == 3000 and p["compact_max"] == 1500


TIDY = {"compact": "## Decisions\n- Use Flutter", "deadlines": ["Beta by 2027-03-01", "Beta by 2027-03-01"],
        "key_decisions": ["Use Flutter", "Flutter"]}


def test_tidy_notes_approval_archives_raw_and_replaces_compact(client, monkeypatch):
    proj = mkproject(key_decisions=["Flutter"])
    with storage._db() as db:
        storage._write_project_row(db, proj["id"], {"notes_compact": "OLD compact", "notes_raw": "My long raw notes"})
    seen = []
    fake_amara_json(monkeypatch, TIDY, seen)
    r = client.post(f"/api/projects/{proj['id']}/notes/tidy", headers=PW)
    card = r.json()["proposal"]
    assert r.status_code == 200 and card["kind"] == "tidy" and len(seen) == 1                # one AI call
    assert "My long raw notes" in seen[0] and "OLD compact" in seen[0]
    assert card["deadlines"] == ["Beta by 2027-03-01"] and card["key_decisions"] == ["Use Flutter"]  # deduped, no repeats
    # nothing changes until approval; the card shows on the project page
    p = storage.get_project_by_id(proj["id"])
    assert p["notes_compact"] == "OLD compact" and p["notes_raw"] == "My long raw notes"
    assert [c["id"] for c in client.get(f"/api/projects/{proj['id']}", headers=PW).json()["pending"]] == [card["id"]]

    r = client.post(f"/api/proposals/{card['id']}/approve", headers=PW)
    p = r.json()["project"]
    assert p["notes_compact"] == "## Decisions\n- Use Flutter" and p["notes_raw"] == ""
    assert p["deadlines"] == ["Beta by 2027-03-01"] and p["key_decisions"] == ["Flutter", "Use Flutter"]
    arch = client.get(f"/api/projects/{proj['id']}/notes/archive", headers=PW).json()["archive"]
    assert {(a["kind"], a["body"]) for a in arch} == {("raw", "My long raw notes"), ("compact", "OLD compact")}
    assert client.post(f"/api/proposals/{card['id']}/approve", headers=PW).status_code == 409


def test_tidy_dismiss_changes_nothing_and_stale_notes_are_refused(client, monkeypatch):
    proj = mkproject()
    client.put(f"/api/projects/{proj['id']}", headers=PW, json={"notes_raw": "first version"})
    fake_amara_json(monkeypatch, TIDY)
    card = client.post(f"/api/projects/{proj['id']}/notes/tidy", headers=PW).json()["proposal"]
    client.post(f"/api/proposals/{card['id']}/dismiss", headers=PW)
    p = storage.get_project_by_id(proj["id"])
    assert p["notes_raw"] == "first version" and p["notes_compact"] == "" and storage.list_notes_archive(proj["id"]) == []

    card = client.post(f"/api/projects/{proj['id']}/notes/tidy", headers=PW).json()["proposal"]
    client.put(f"/api/projects/{proj['id']}", headers=PW, json={"notes_raw": "first version, edited"})
    assert client.post(f"/api/proposals/{card['id']}/approve", headers=PW).status_code == 409
    assert storage.get_project_by_id(proj["id"])["notes_compact"] == ""
    assert client.post(f"/api/projects/{mkproject()['id']}/notes/tidy", headers=PW).status_code == 422   # no notes


def test_compact_notes_are_capped(client, monkeypatch):
    proj = mkproject()
    client.put(f"/api/projects/{proj['id']}", headers=PW, json={"notes_raw": "notes"})
    long = "\n".join(f"- point number {i} about the app" for i in range(200))
    fake_amara_json(monkeypatch, {"compact": long, "deadlines": [], "key_decisions": []})
    card = client.post(f"/api/projects/{proj['id']}/notes/tidy", headers=PW).json()["proposal"]
    assert 0 < len(card["compact"]) <= memory.NOTES_COMPACT_MAX                  # Amara's draft is trimmed
    r = client.post(f"/api/proposals/{card['id']}/approve", headers=PW, json={"value": {"compact": long}})
    assert r.status_code == 422                                                  # an over-long edit is refused
    r = client.post(f"/api/proposals/{card['id']}/approve", headers=PW,
                    json={"value": {"compact": "Short and tidy.", "deadlines": [], "key_decisions": []}})
    assert r.json()["project"]["notes_compact"] == "Short and tidy."


def test_unavailable_tidy_draft_is_a_clear_error(client, monkeypatch):
    proj = mkproject()
    client.put(f"/api/projects/{proj['id']}", headers=PW, json={"notes_raw": "notes"})
    fake_amara_json(monkeypatch, "not json at all")
    assert client.post(f"/api/projects/{proj['id']}/notes/tidy", headers=PW).status_code == 502
    assert drafts.cap_compact("a" * 5000)[:1] == "a" and len(drafts.cap_compact("a " * 3000)) <= 1500
