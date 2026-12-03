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
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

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


class _DB:
    def __init__(self, kind: str, conn):
        self.kind, self.conn = kind, conn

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
            _initialized.add(key)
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
    }


def create_proposal(p: dict, conversation_id: str | None = None, message_id: str | None = None) -> dict:
    pid = _new_id()
    with _db() as db:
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


def list_proposals(status: str | None = None, message_ids: list[str] | None = None) -> list[dict]:
    sql, params = "SELECT * FROM proposals WHERE 1 = 1", []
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


def approve_proposal(pid: str, field: str, value, final_new) -> dict | None:
    """Mark a pending proposal approved and write the field, in one transaction.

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
        return _write_project(db, {field: value})


def dismiss_proposal(pid: str) -> bool:
    with _db() as db:
        return db.x(
            "UPDATE proposals SET status = 'dismissed', resolved_at = ? WHERE id = ? AND status = 'pending'",
            (now(), pid),
        ) == 1


# ---------- conversations ----------
def create_conversation(title: str, mode: str) -> str:
    cid, ts = _new_id(), now()
    with _db() as db:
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
    eid = _new_id()
    with _db() as db:
        db.x("INSERT INTO notebook_entries (id, created_at, trigger, trends, meta) VALUES (?, ?, ?, ?, ?)",
             (eid, now(), trigger, json.dumps(trends), json.dumps(meta or {})))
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
