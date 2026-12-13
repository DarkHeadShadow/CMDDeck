"""Verziózott sémamigráció: friss telepítés, ismételhetőség, hibás lépés visszagörgetése."""

import sqlite3
from pathlib import Path

import pytest

from cmddeck import db

PLAN_TABLES = {
    "datasets", "categories", "tools", "tool_categories", "variants", "sources", "sections",
    "options", "explanations", "examples", "equivalents", "doc_changes", "user_items",
    "collection_runs", "collection_results", "app_meta", "search_index", "schema_migrations",
}


def tables(conn) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def test_fresh_database_has_every_table_of_the_plan(tmp_path: Path):
    conn = db.connect(tmp_path / "fresh.sqlite3")
    assert PLAN_TABLES <= tables(conn)
    assert db.current_version(conn) == db.available_migrations()[-1][0]


def test_migration_is_idempotent(tmp_path: Path):
    path = tmp_path / "again.sqlite3"
    db.connect(path).close()
    conn = db.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == len(db.available_migrations())


def test_failing_migration_is_rolled_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "0001_ok.sql").write_text("CREATE TABLE a (x INTEGER);", encoding="utf-8")
    (migrations / "0002_broken.sql").write_text("CREATE TABLE b (x INTEGER);\nNOT SQL AT ALL;", encoding="utf-8")
    monkeypatch.setattr(db, "MIGRATIONS_DIR", migrations)

    with pytest.raises(sqlite3.OperationalError):
        db.connect(tmp_path / "broken.sqlite3")

    conn = sqlite3.connect(tmp_path / "broken.sqlite3")
    assert "a" in tables(conn) and "b" not in tables(conn)
    assert conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] == 1
