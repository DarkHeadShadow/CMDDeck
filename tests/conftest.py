"""Közös tesztkellékek: ideiglenes adatbázis a beépített katalógussal és API-kliens."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from cmddeck import catalog, db  # noqa: E402
from cmddeck.security import SessionManager  # noqa: E402

CATALOG_DIR = ROOT / "catalog"
FRONTEND_DIST = ROOT / "frontend" / "dist"


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    """Friss adatbázis a beépített katalógussal. Az útvonalban ékezet és szóköz is
    van, mert a tesztmátrix ezt minden rendszeren kötelezővé teszi."""
    directory = tmp_path / "adat könyvtár é"
    directory.mkdir()
    connection = db.connect(directory / "cmddeck.sqlite3")
    catalog.load_builtin(connection, CATALOG_DIR)
    yield connection
    connection.close()


@pytest.fixture
def sessions() -> SessionManager:
    return SessionManager(allowed_hosts={"testserver"}, allowed_origins={"http://testserver"})


@pytest.fixture
def anonymous(conn: sqlite3.Connection, sessions: SessionManager):
    """API-kliens munkamenet nélkül."""
    from fastapi.testclient import TestClient

    from cmddeck.api import create_app

    shutdown_calls: list[bool] = []
    app = create_app(conn, CATALOG_DIR, FRONTEND_DIST, sessions, on_shutdown=lambda: shutdown_calls.append(True))
    client = TestClient(app)
    client.shutdown_calls = shutdown_calls  # type: ignore[attr-defined]
    return client


@pytest.fixture
def client(anonymous, sessions: SessionManager):
    """Bejelentkezett kliens: az indító azonosítóval munkamenetet nyit, és a CSRF-tokent
    alapértelmezett fejlécként küldi."""
    response = anonymous.get(f"/launch?token={sessions.new_launch_token()}", follow_redirects=False)
    assert response.status_code == 303
    csrf = anonymous.get("/api/v1/session").json()["csrf_token"]
    anonymous.headers.update({"X-CMDDeck-CSRF": csrf, "Origin": "http://testserver"})
    return anonymous
