"""Storage: Postgres when DATABASE_URL (or POSTGRES_URL) is set, otherwise a local SQLite file.

- Postgres: Neon via the Vercel Marketplace sets DATABASE_URL / POSTGRES_URL. One short
  connection per operation (serverless-friendly; works with Neon's pooled URL).
- SQLite: local dev and tests. Path from SQLITE_PATH, default `.data/devadvisory.sqlite3`
  (gitignored). Not used on Vercel: its filesystem is read-only, so without a database URL
  storage is simply unavailable there and the app keeps working without memory/history.

Tables are created automatically if missing. SQL is written with `?` placeholders and
converted to `%s` for Postgres. JSON values are stored as TEXT so both backends match.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("devadvisoryteam")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SQLITE = ROOT / ".data" / "devadvisory.sqlite3"

PROJECT_FIELDS = ("app_idea", "stage", "next_milestone", "deadlines", "key_decisions")
_LIST_FIELDS = ("deadlines", "key_decisions")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS project (
        id INTEGER PRIMARY KEY,
        app_idea TEXT NOT NULL DEFAULT '',
        stage INTEGER,
        next_milestone TEXT NOT NULL DEFAULT '',
        deadlines TEXT NOT NULL DEFAULT '[]',
        key_decisions TEXT NOT NULL DEFAULT '[]',
        updated_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        last_mode TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        position INTEGER NOT NULL,
        role TEXT NOT NULL,
        agent_id TEXT,
        speaker TEXT,
        content TEXT NOT NULL,
        mode TEXT NOT NULL,
        meta TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages (conversation_id, position)",
    """CREATE TABLE IF NOT EXISTS proposals (
        id TEXT PRIMARY KEY,
        conversation_id TEXT,
        message_id TEXT,
        field TEXT NOT NULL,
        op TEXT NOT NULL,
        item TEXT,
        old_value TEXT NOT NULL,
        new_value TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL,
        resolved_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS notebook_entries (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        trigger TEXT NOT NULL,
        trends TEXT NOT NULL,
        meta TEXT NOT NULL DEFAULT '{}'
    )""",
    "CREATE INDEX IF NOT EXISTS notebook_by_date ON notebook_entries (created_at)",
]


# ---- v2 phase A: projects, notes archive, ideas shelf, flat notebook items ----
# Created in ONE transaction by _migrate() (rolled back as a whole on failure). Nothing is
# copied from the old tables and nothing is dropped or deleted. Safe to run any number of times.
NEW_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        app_idea TEXT NOT NULL DEFAULT '',
        stage INTEGER,
        next_milestone TEXT NOT NULL DEFAULT '',
        deadlines TEXT NOT NULL DEFAULT '[]',
        key_decisions TEXT NOT NULL DEFAULT '[]',
        notes_raw TEXT NOT NULL DEFAULT '',
        notes_compact TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS notes_archive (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        body TEXT NOT NULL,
        archived_at TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS notes_archive_by_project ON notes_archive (project_id, archived_at)",
    """CREATE TABLE IF NOT EXISTS ideas (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        summary TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL,
        source_ref TEXT,
        created_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'open'
    )""",
    """CREATE TABLE IF NOT EXISTS notebook_items (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        position INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        trigger TEXT NOT NULL,
        title TEXT NOT NULL,
        why TEXT NOT NULL,
        status TEXT NOT NULL,
        sources TEXT NOT NULL DEFAULT '[]'
    )""",
    "CREATE INDEX IF NOT EXISTS notebook_items_by_date ON notebook_items (created_at)",
]
# (table, column, declaration): added only if missing; always nullable.
NEW_COLUMNS = [
    ("conversations", "project_id", "TEXT"),
    ("proposals", "project_id", "TEXT"),
    ("proposals", "kind", "TEXT DEFAULT 'field'"),
]
PROJECT_EDIT = ("name",) + PROJECT_FIELDS + ("notes_raw",)
IDEA_STATUSES = ("open", "promoted", "dropped")


class StorageUnavailable(RuntimeError):
    pass


def _database_url() -> str:
    return os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""


def backend() -> str | None:
    """'postgres', 'sqlite', or None (on Vercel without a database URL)."""
    if _database_url():
        return "postgres"
    if os.environ.get("VERCEL"):
        return None
    return "sqlite"


def available() -> bool:
    return backend() is not None


def sqlite_path() -> Path:
    return Path(os.environ.get("SQLITE_PATH") or DEFAULT_SQLITE)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _new_id() -> str:
    return uuid.uuid4().hex


_initialized: set[str] = set()


_state: dict[str, bool] = {}  # connection key -> did the v2 phase A schema step succeed


class _DB:
    def __init__(self, kind: str, conn, ready: bool = False):
        self.kind, self.conn, self.ready = kind, conn, ready

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.kind == "postgres" else sql

    def q(self, sql: str, params: tuple = ()) -> list[dict]:
        cur = self.conn.execute(self._sql(sql), params)
        return [dict(r) for r in cur.fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.q(sql, params)
        return rows[0] if rows else None

    def x(self, sql: str, params: tuple = ()) -> int:
        return self.conn.execute(self._sql(sql), params).rowcount

    def has_column(self, table: str, column: str) -> bool:
        if self.kind == "sqlite":
            return any(r["name"] == column for r in self.q(f"PRAGMA table_info({table})"))
        return self.one(
            "SELECT 1 AS ok FROM information_schema.columns WHERE table_schema = current_schema() "
            "AND table_name = ? AND column_name = ?", (table, column)) is not None


def _migrate(db: _DB) -> bool:
    """Create the phase A tables and columns in a single transaction. On any failure: roll
    everything back, log a clear error, and return False so the app keeps running on the old tables."""
    conn = db.conn
    try:
        if db.kind == "sqlite":
            conn.execute("BEGIN")  # sqlite3 runs DDL inside it, so a rollback undoes it all
        for stmt in NEW_SCHEMA:
            db.x(stmt)
        for table, column, decl in NEW_COLUMNS:
            if not db.has_column(table, column):
                db.x(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        log.error("SkoDevTeam: the projects/ideas schema step FAILED and was rolled back. The app keeps "
                  "running on the old tables; projects, ideas and the flat notebook are unavailable "
                  "until this is fixed.", exc_info=True)
        return False


@contextmanager
def _db():
    kind = backend()
    if kind is None:
        raise StorageUnavailable("No database is connected (set DATABASE_URL).")
    if kind == "postgres":
        import psycopg
        from psycopg.rows import dict_row

        url = _database_url()
        # prepare_threshold=None: no server-side prepared statements (safe with poolers).
        conn = psycopg.connect(url, row_factory=dict_row, connect_timeout=10, prepare_threshold=None)
        key = f"pg:{url}"
    else:
        path = sqlite_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10)
        conn.row_factory = sqlite3.Row
        key = f"sqlite:{path.resolve()}"
    db = _DB(kind, conn)
    try:
        if key not in _initialized:
            for stmt in SCHEMA:
                db.x(stmt)
            conn.commit()
            _state[key] = _migrate(db)
            _initialized.add(key)
        db.ready = _state.get(key, False)
        yield db
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_schema() -> None:
    with _db():
        pass


def new_schema_ready() -> bool:
    """True when the phase A tables exist (projects, ideas, flat notebook)."""
    with _db() as db:
        return db.ready


# ---------- project ----------
def _project_out(row: dict | None) -> dict:
    if not row:
        return {"app_idea": "", "stage": None, "next_milestone": "", "deadlines": [], "key_decisions": [],
                "updated_at": None}
    out = {k: row[k] for k in PROJECT_FIELDS} | {"updated_at": row["updated_at"]}
    for f in _LIST_FIELDS:
        out[f] = json.loads(out[f] or "[]")
    return out


def _project(db: _DB) -> dict:
    return _project_out(db.one("SELECT * FROM project WHERE id = 1"))


def get_project() -> dict:
    with _db() as db:
        return _project(db)


def _write_project(db: _DB, values: dict) -> dict:
    merged = _project(db) | {k: v for k, v in values.items() if k in PROJECT_FIELDS}
    params = (
        merged["app_idea"], merged["stage"], merged["next_milestone"],
        json.dumps(merged["deadlines"]), json.dumps(merged["key_decisions"]), now(),
    )
    db.x(
        "INSERT INTO project (id, app_idea, stage, next_milestone, deadlines, key_decisions, updated_at) "
        "VALUES (1, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET app_idea = excluded.app_idea, "
        "stage = excluded.stage, next_milestone = excluded.next_milestone, deadlines = excluded.deadlines, "
        "key_decisions = excluded.key_decisions, updated_at = excluded.updated_at",
        params,
    )
    return _project(db)


def save_project(values: dict) -> dict:
    """Partial update: only the given fields change. Sets updated_at."""
    with _db() as db:
        return _write_project(db, values)


# ---------- proposals ----------
def _proposal_out(row: dict) -> dict:
    return {
        "id": row["id"], "conversation_id": row["conversation_id"], "message_id": row["message_id"],
        "field": row["field"], "op": row["op"], "item": row["item"],
        "old": json.loads(row["old_value"]), "new": json.loads(row["new_value"]),
        "status": row["status"], "created_at": row["created_at"], "resolved_at": row["resolved_at"],
        "project_id": row.get("project_id"), "kind": row.get("kind") or "field",
    }


def create_proposal(p: dict, conversation_id: str | None = None, message_id: str | None = None,
                    project_id: str | None = None, kind: str = "field") -> dict:
    """kind: 'field' (a project field change from Amara), 'promote' or 'tidy' (draft cards)."""
    pid = _new_id()
    with _db() as db:
        if db.ready:
            db.x(
                "INSERT INTO proposals (id, conversation_id, message_id, field, op, item, old_value, new_value, "
                "status, created_at, project_id, kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
                (pid, conversation_id, message_id, p["field"], p["op"], p.get("item"),
                 json.dumps(p["old"]), json.dumps(p["new"]), now(), project_id, kind),
            )
        else:
            db.x(
                "INSERT INTO proposals (id, conversation_id, message_id, field, op, item, old_value, new_value, "
                "status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)",
                (pid, conversation_id, message_id, p["field"], p["op"], p.get("item"),
                 json.dumps(p["old"]), json.dumps(p["new"]), now()),
            )
        return _proposal_out(db.one("SELECT * FROM proposals WHERE id = ?", (pid,)))


def get_proposal(pid: str) -> dict | None:
    with _db() as db:
        row = db.one("SELECT * FROM proposals WHERE id = ?", (pid,))
        return _proposal_out(row) if row else None


def list_proposals(status: str | None = None, message_ids: list[str] | None = None,
                   project_id: str | None = None) -> list[dict]:
    sql, params = "SELECT * FROM proposals WHERE 1 = 1", []
    if project_id is not None:
        sql += " AND project_id = ?"
        params.append(project_id)
    if status:
        sql += " AND status = ?"
        params.append(status)
    if message_ids is not None:
        if not message_ids:
            return []
        sql += f" AND message_id IN ({', '.join('?' for _ in message_ids)})"
        params += message_ids
    with _db() as db:
        return [_proposal_out(r) for r in db.q(sql + " ORDER BY created_at", tuple(params))]


def approve_proposal(pid: str, field: str, value, final_new, project_id: str | None = None) -> dict | None:
    """Mark a pending proposal approved and write the field, in one transaction.

    project_id: the project (projects table) to write; None writes the legacy single project.
    Returns the updated project, or None if the proposal was no longer pending.
    """
    with _db() as db:
        n = db.x(
            "UPDATE proposals SET status = 'approved', new_value = ?, resolved_at = ? "
            "WHERE id = ? AND status = 'pending'",
            (json.dumps(final_new), now(), pid),
        )
        if n != 1:
            return None
        if project_id:
            return _write_project_row(db, project_id, {field: value})
        return _write_project(db, {field: value})


def dismiss_proposal(pid: str) -> bool:
    with _db() as db:
        return db.x(
            "UPDATE proposals SET status = 'dismissed', resolved_at = ? WHERE id = ? AND status = 'pending'",
            (now(), pid),
        ) == 1


# ---------- conversations ----------
def create_conversation(title: str, mode: str, project_id: str | None = None) -> str:
    cid, ts = _new_id(), now()
    with _db() as db:
        if db.ready:
            db.x("INSERT INTO conversations (id, title, last_mode, created_at, updated_at, project_id) "
                 "VALUES (?, ?, ?, ?, ?, ?)", (cid, title, mode, ts, ts, project_id))
        else:
            db.x("INSERT INTO conversations (id, title, last_mode, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                 (cid, title, mode, ts, ts))
    return cid


def conversation_exists(cid: str) -> bool:
    with _db() as db:
        return db.one("SELECT id FROM conversations WHERE id = ?", (cid,)) is not None


def add_messages(cid: str, mode: str, messages: list[dict]) -> list[str]:
    """Append messages ({role, content, agent_id?, speaker?, meta?}) and bump the conversation."""
    ids = []
    with _db() as db:
        row = db.one("SELECT COUNT(*) AS n FROM messages WHERE conversation_id = ?", (cid,))
        pos = int(row["n"])
        for m in messages:
            mid = _new_id()
            db.x(
                "INSERT INTO messages (id, conversation_id, position, role, agent_id, speaker, content, mode, "
                "meta, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (mid, cid, pos, m["role"], m.get("agent_id"), m.get("speaker"), m["content"], mode,
                 json.dumps(m.get("meta") or {}), now()),
            )
            ids.append(mid)
            pos += 1
        db.x("UPDATE conversations SET updated_at = ?, last_mode = ? WHERE id = ?", (now(), mode, cid))
    return ids


def list_conversations(limit: int = 200) -> list[dict]:
    with _db() as db:
        if db.ready:
            return db.q(
                "SELECT c.id, c.title, c.last_mode, c.created_at, c.updated_at, c.project_id, "
                "(SELECT p.name FROM projects p WHERE p.id = c.project_id) AS project_name, "
                "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count "
                "FROM conversations c ORDER BY c.updated_at DESC LIMIT ?",
                (limit,),
            )
        return db.q(
            "SELECT c.id, c.title, c.last_mode, c.created_at, c.updated_at, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count "
            "FROM conversations c ORDER BY c.updated_at DESC LIMIT ?",
            (limit,),
        )


def get_conversation(cid: str) -> dict | None:
    with _db() as db:
        conv = db.one("SELECT * FROM conversations WHERE id = ?", (cid,))
        if not conv:
            return None
        msgs = db.q("SELECT * FROM messages WHERE conversation_id = ? ORDER BY position", (cid,))
    for m in msgs:
        m["meta"] = json.loads(m["meta"] or "{}")
    return conv | {"messages": msgs}


def get_message(mid: str) -> dict | None:
    with _db() as db:
        return db.one("SELECT * FROM messages WHERE id = ?", (mid,))


def delete_conversation(cid: str) -> bool:
    with _db() as db:
        db.x("DELETE FROM messages WHERE conversation_id = ?", (cid,))
        db.x("DELETE FROM proposals WHERE conversation_id = ?", (cid,))
        return db.x("DELETE FROM conversations WHERE id = ?", (cid,)) == 1


# ---------- notebook ----------
def _entry_out(row: dict) -> dict:
    return {"id": row["id"], "created_at": row["created_at"], "trigger": row["trigger"],
            "trends": json.loads(row["trends"]), "meta": json.loads(row["meta"] or "{}")}


def add_notebook_entry(trigger: str, trends: list[dict], meta: dict | None = None) -> dict:
    eid, ts = _new_id(), now()
    with _db() as db:
        db.x("INSERT INTO notebook_entries (id, created_at, trigger, trends, meta) VALUES (?, ?, ?, ?, ?)",
             (eid, ts, trigger, json.dumps(trends), json.dumps(meta or {})))
        if db.ready:  # new runs also go into the flat list (old entries are not copied)
            for i, t in enumerate(trends):
                db.x("INSERT INTO notebook_items (id, run_id, position, created_at, trigger, title, why, status, "
                     "sources) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (_new_id(), eid, i, ts, trigger, t["title"], t["why"], t["status"],
                      json.dumps(t.get("sources") or [])))
        return _entry_out(db.one("SELECT * FROM notebook_entries WHERE id = ?", (eid,)))


def list_notebook_entries(limit: int = 50) -> list[dict]:
    """Newest first."""
    with _db() as db:
        return [_entry_out(r) for r in
                db.q("SELECT * FROM notebook_entries ORDER BY created_at DESC LIMIT ?", (limit,))]


def recent_entry_exists(trigger: str, hours: float) -> bool:
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="microseconds")
    with _db() as db:
        return db.one("SELECT id FROM notebook_entries WHERE trigger = ? AND created_at >= ?",
                      (trigger, since)) is not None


# ---------- projects (phase A) ----------
def _require_ready(db: _DB) -> None:
    if not db.ready:
        raise StorageUnavailable("Projects are unavailable: the database schema step failed (see the server log).")


def _proj_out(row: dict | None) -> dict | None:
    if not row:
        return None
    out = dict(row)
    for f in _LIST_FIELDS:
        out[f] = json.loads(out[f] or "[]")
    return out


def _project_row(db: _DB, pid: str) -> dict | None:
    return _proj_out(db.one("SELECT * FROM projects WHERE id = ?", (pid,)))


def _write_project_row(db: _DB, pid: str, values: dict) -> dict:
    cols, params = [], []
    for k, v in values.items():
        if k in ("notes_compact",) or k in PROJECT_EDIT:
            cols.append(f"{k} = ?")
            params.append(json.dumps(v) if k in _LIST_FIELDS else v)
    cols.append("updated_at = ?")
    params += [now(), pid]
    db.x(f"UPDATE projects SET {', '.join(cols)} WHERE id = ?", tuple(params))
    return _project_row(db, pid)


def create_project(values: dict) -> dict:
    pid, ts = _new_id(), now()
    v = {"name": "", "app_idea": "", "stage": None, "next_milestone": "", "deadlines": [], "key_decisions": [],
         "notes_raw": ""} | {k: val for k, val in values.items() if k in PROJECT_EDIT}
    with _db() as db:
        _require_ready(db)
        return _insert_project(db, pid, ts, v)


def _insert_project(db: _DB, pid: str, ts: str, v: dict) -> dict:
    db.x("INSERT INTO projects (id, name, app_idea, stage, next_milestone, deadlines, key_decisions, notes_raw, "
         "notes_compact, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', 'active', ?, ?)",
         (pid, v["name"], v["app_idea"], v["stage"], v["next_milestone"], json.dumps(v["deadlines"]),
          json.dumps(v["key_decisions"]), v["notes_raw"], ts, ts))
    return _project_row(db, pid)


def get_project_by_id(pid: str) -> dict | None:
    with _db() as db:
        _require_ready(db)
        return _project_row(db, pid)


def list_projects(status: str = "active") -> list[dict]:
    with _db() as db:
        _require_ready(db)
        rows = db.q("SELECT * FROM projects WHERE status = ? ORDER BY updated_at DESC", (status,))
        return [_proj_out(r) for r in rows]


def update_project(pid: str, values: dict) -> dict | None:
    """Partial update of name, the project fields and notes_raw. None if the project doesn't exist."""
    with _db() as db:
        _require_ready(db)
        if _project_row(db, pid) is None:
            return None
        return _write_project_row(db, pid, {k: v for k, v in values.items() if k in PROJECT_EDIT})


def set_project_status(pid: str, status: str) -> dict | None:
    if status not in ("active", "archived"):
        raise ValueError(status)
    with _db() as db:
        _require_ready(db)
        if _project_row(db, pid) is None:
            return None
        db.x("UPDATE projects SET status = ?, updated_at = ? WHERE id = ?", (status, now(), pid))
        return _project_row(db, pid)


def set_conversation_project(cid: str, pid: str | None) -> None:
    with _db() as db:
        _require_ready(db)
        db.x("UPDATE conversations SET project_id = ? WHERE id = ?", (pid, cid))


def list_notes_archive(pid: str) -> list[dict]:
    with _db() as db:
        _require_ready(db)
        return db.q("SELECT id, kind, body, archived_at FROM notes_archive WHERE project_id = ? "
                    "ORDER BY archived_at DESC", (pid,))


def approve_tidy(proposal_id: str, pid: str, compact: str, deadlines: list[str], key_decisions: list[str],
                 final_new) -> dict | None:
    """Approve a tidy proposal: archive the raw text (and the old compact text), save the new compact
    text, clear the raw box, and add the accepted deadlines/decisions. One transaction.
    Returns the project, or None if the proposal was no longer pending."""
    with _db() as db:
        _require_ready(db)
        n = db.x("UPDATE proposals SET status = 'approved', new_value = ?, resolved_at = ? "
                 "WHERE id = ? AND status = 'pending'", (json.dumps(final_new), now(), proposal_id))
        if n != 1:
            return None
        cur = _project_row(db, pid)
        ts = now()
        if cur["notes_raw"].strip():
            db.x("INSERT INTO notes_archive (id, project_id, kind, body, archived_at) VALUES (?, ?, 'raw', ?, ?)",
                 (_new_id(), pid, cur["notes_raw"], ts))
        if cur["notes_compact"].strip():
            db.x("INSERT INTO notes_archive (id, project_id, kind, body, archived_at) VALUES (?, ?, 'compact', ?, ?)",
                 (_new_id(), pid, cur["notes_compact"], ts))
        return _write_project_row(db, pid, {"notes_compact": compact, "notes_raw": "",
                                            "deadlines": deadlines, "key_decisions": key_decisions})


def approve_promote(proposal_id: str, draft: dict, final_new, conversation_id: str | None,
                    idea_id: str | None) -> dict | None:
    """Approve a promote proposal: create the project, attach the chat, mark the idea promoted."""
    with _db() as db:
        _require_ready(db)
        n = db.x("UPDATE proposals SET status = 'approved', new_value = ?, resolved_at = ? "
                 "WHERE id = ? AND status = 'pending'", (json.dumps(final_new), now(), proposal_id))
        if n != 1:
            return None
        project = _insert_project(db, _new_id(), now(), {
            "name": draft["name"], "app_idea": draft["app_idea"], "stage": draft["stage"],
            "next_milestone": draft["next_milestone"], "deadlines": draft["deadlines"],
            "key_decisions": draft["key_decisions"], "notes_raw": ""})
        if conversation_id:
            db.x("UPDATE conversations SET project_id = ? WHERE id = ?", (project["id"], conversation_id))
        if idea_id:
            db.x("UPDATE ideas SET status = 'promoted' WHERE id = ?", (idea_id,))
        return project


# ---------- ideas shelf ----------
def add_idea(title: str, summary: str, source: str, source_ref: str | None = None) -> dict:
    iid = _new_id()
    with _db() as db:
        _require_ready(db)
        db.x("INSERT INTO ideas (id, title, summary, source, source_ref, created_at, status) "
             "VALUES (?, ?, ?, ?, ?, ?, 'open')", (iid, title, summary, source, source_ref, now()))
        return db.one("SELECT * FROM ideas WHERE id = ?", (iid,))


def get_idea(iid: str) -> dict | None:
    with _db() as db:
        _require_ready(db)
        return db.one("SELECT * FROM ideas WHERE id = ?", (iid,))


def idea_by_source_ref(source: str, ref: str) -> dict | None:
    with _db() as db:
        _require_ready(db)
        return db.one("SELECT * FROM ideas WHERE source = ? AND source_ref = ? AND status != 'dropped'",
                      (source, ref))


def list_ideas(include_dropped: bool = False) -> list[dict]:
    with _db() as db:
        _require_ready(db)
        where = "" if include_dropped else " WHERE status != 'dropped'"
        return db.q(f"SELECT * FROM ideas{where} ORDER BY created_at DESC")


def update_idea(iid: str, values: dict) -> dict | None:
    allowed = {k: v for k, v in values.items() if k in ("title", "summary", "status")}
    if allowed.get("status") not in (None,) + IDEA_STATUSES:
        raise ValueError("Unknown status")
    with _db() as db:
        _require_ready(db)
        if db.one("SELECT id FROM ideas WHERE id = ?", (iid,)) is None:
            return None
        if allowed:
            db.x(f"UPDATE ideas SET {', '.join(f'{k} = ?' for k in allowed)} WHERE id = ?",
                 tuple(allowed.values()) + (iid,))
        return db.one("SELECT * FROM ideas WHERE id = ?", (iid,))


def search_ideas(keywords: list[str]) -> list[dict]:
    """Plain database search (no AI): open and promoted ideas whose title or summary contains any
    keyword (case-insensitive). Each row gets 'hits': keywords found in the title (x2) or summary."""
    kws = [k.lower() for k in keywords if k]
    if not kws:
        return []
    clause = " OR ".join("(LOWER(title) LIKE ? OR LOWER(summary) LIKE ?)" for _ in kws)
    params = tuple(x for k in kws for x in (f"%{k}%", f"%{k}%"))
    with _db() as db:
        _require_ready(db)
        rows = db.q(f"SELECT * FROM ideas WHERE status != 'dropped' AND ({clause})", params)
    for r in rows:
        t, sm = r["title"].lower(), r["summary"].lower()
        r["matched"] = sum(1 for k in kws if k in t or k in sm)
        r["score"] = sum(2 * (k in t) + (k in sm) for k in kws)
    rows.sort(key=lambda r: (-r["score"], r["created_at"]))
    return rows


# ---------- notebook items (flat list) ----------
def list_notebook_items(limit: int = 100) -> list[dict]:
    """Individual trend items, newest first (a run's items stay in their original order)."""
    with _db() as db:
        _require_ready(db)
        rows = db.q("SELECT * FROM notebook_items ORDER BY created_at DESC, position ASC LIMIT ?", (limit,))
    for r in rows:
        r["sources"] = json.loads(r["sources"] or "[]")
    return rows


def get_notebook_item(item_id: str) -> dict | None:
    with _db() as db:
        _require_ready(db)
        r = db.one("SELECT * FROM notebook_items WHERE id = ?", (item_id,))
    if r:
        r["sources"] = json.loads(r["sources"] or "[]")
    return r
