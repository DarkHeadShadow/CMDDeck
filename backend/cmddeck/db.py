"""SQLite-kapcsolat, tranzakciókezelés és verziózott sémamigráció."""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

MIGRATIONS_DIR = Path(__file__).with_name("migrations")
_MIGRATION_FILE = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Kapcsolatot nyit, bekapcsolja az idegen kulcsokat, lefuttatja a migrációkat."""
    # isolation_level=None: a tranzakciókat kizárólag a transaction() nyitja és zárja,
    # a Python sqlite3 modul nem indít rejtett tranzakciót.
    conn = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL: a háttérben futó gyűjtés saját kapcsolaton ír, közben a felület olvashat.
    # A busy_timeout miatt egyidejű írásnál várakozik, nem dob azonnal „locked” hibát.
    conn.execute("PRAGMA busy_timeout = 5000")
    if str(db_path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    try:
        migrate(conn)
    except BaseException:
        conn.close()  # sikertelen migrációnál ne maradjon nyitott fájlkezelő
        raise
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Mindent vagy semmit: hiba esetén egyetlen korábbi rekord sem változik."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def available_migrations() -> list[tuple[int, str, Path]]:
    found = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = _MIGRATION_FILE.match(path.name)
        if match:
            found.append((int(match.group(1)), match.group(2), path))
    return sorted(found)


def current_version(conn: sqlite3.Connection) -> int:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    return conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] or 0


class SchemaTooNewError(RuntimeError):
    """Az adatbázist újabb CMDDeck-verzió írta; régebbi program nem nyúlhat hozzá."""

    def __init__(self, found: int, supported: int) -> None:
        super().__init__(
            f"Az adatbázis sémaverziója ({found}) újabb, mint amit ez a program ismer ({supported}). "
            "Használd az újabb CMDDeck-verziót, vagy állíts vissza egy régebbi mentést."
        )
        self.found, self.supported = found, supported


def latest_version() -> int:
    migrations = available_migrations()
    return migrations[-1][0] if migrations else 0


def migrate(conn: sqlite3.Connection) -> int:
    """A még hiányzó migrációk futtatása; visszaadja az új sémaverziót.

    Hibakezelés: minden migráció saját tranzakcióban fut. Hibás fájlnál az adott
    lépés teljesen visszagörgetődik, a kivétel továbbmegy, és az alkalmazás nem
    indul el félig migrált adatbázissal.
    """
    version = current_version(conn)
    # Visszalépés elleni védelem: ismeretlen (újabb) séma fölött nem futunk,
    # különben a régi program csendben rossz adatot írhatna.
    if version > latest_version():
        raise SchemaTooNewError(version, latest_version())
    for number, name, path in available_migrations():
        if number <= version:
            continue
        script = path.read_text(encoding="utf-8")
        # Táblaújraépítés (pl. CHECK-megkötés bővítése) az SQLite előírt eljárásával:
        # az idegen kulcsok ellenőrzése a tranzakción kívül kikapcsolva, a végén
        # foreign_key_check. A kapcsoló a fájl első sorában: „-- cmddeck: foreign_keys=off”.
        rebuild = script.startswith(_REBUILD_MARKER)
        if rebuild:
            conn.execute("PRAGMA foreign_keys = OFF")
        try:
            with transaction(conn):
                for statement in _split_statements(script):
                    conn.execute(statement)
                if rebuild and conn.execute("PRAGMA foreign_key_check").fetchone():
                    raise sqlite3.IntegrityError(f"{path.name}: idegenkulcs-hiba az újraépítés után")
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (number, name, utc_now()),
                )
        finally:
            if rebuild:
                conn.execute("PRAGMA foreign_keys = ON")
        version = number
    return version


_REBUILD_MARKER = "-- cmddeck: foreign_keys=off"


def _split_statements(script: str) -> list[str]:
    """Utasításokra bontás. Az executescript() saját COMMIT-ot adna ki, ami
    megtörné a migráció tranzakcióját, ezért utasításonként futtatunk."""
    statements, buffer = [], ""
    for line in script.splitlines(keepends=True):
        if line.lstrip().startswith("--"):
            continue
        buffer += line
        if sqlite3.complete_statement(buffer):
            statements.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        statements.append(buffer.strip())
    return statements
