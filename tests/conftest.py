"""Every test gets its own empty SQLite database and never touches Postgres or the dev database."""
import pytest


@pytest.fixture(autouse=True)
def _isolated_sqlite(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "test.sqlite3"))
    yield tmp_path / "test.sqlite3"
