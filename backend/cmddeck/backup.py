"""Mentés, visszaállítás és frissítés előtti biztonsági mentés (terv 11. fejezet, M6).

Elvek:
- A mentés az SQLite online backup API-jával készül, ezért futó szerver mellett
  is konzisztens (a WAL-ban lévő, még vissza nem írt lapokat is tartalmazza).
- Visszaállítás csak leállított program mellett lehetséges, előtte ellenőrzünk
  (épség, CMDDeck-séma, nem újabb a programnál), és a jelenlegi adatbázisról
  automatikusan biztonsági mentés készül. A csere atomikus (os.replace).
- Frissítéskor (új programverzió, új migrációk) a migráció előtt automatikus
  mentés készül, így a frissítés visszafordítható.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import db

DB_NAME = "cmddeck.sqlite3"
BACKUP_DIR = "backups"
# Ennyi automatikus mentést tartunk meg típusonként; a kézi mentést sosem töröljük.
KEEP_AUTOMATIC = 5


class BackupError(RuntimeError):
    """Érvénytelen mentésfájl vagy nem végezhető el a visszaállítás."""


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    schema_version: int
    tools: int


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _copy(source: sqlite3.Connection, target_path: Path) -> None:
    """Online mentés célfájlba; a célfájl egyetlen, WAL nélküli SQLite-fájl lesz."""
    target = sqlite3.connect(str(target_path))
    try:
        source.backup(target)
        target.execute("PRAGMA journal_mode = DELETE")
    finally:
        target.close()


def create(db_path: Path, out: Path) -> BackupInfo:
    """Kézi mentés. Hibakezelés: félbemaradt fájl nem marad hátra."""
    if not db_path.is_file():
        raise BackupError(f"Nincs menthető adatbázis: {db_path}")
    if out.exists():
        raise BackupError(f"A célfájl már létezik, nem írom felül: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(out.name + ".part")
    source = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        _copy(source, partial)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    finally:
        source.close()
    os.replace(partial, out)
    return inspect(out)


def inspect(path: Path) -> BackupInfo:
    """Mentésfájl ellenőrzése: SQLite, ép, CMDDeck-séma, nem újabb a programnál."""
    if not path.is_file():
        raise BackupError(f"A mentésfájl nem található: {path}")
    try:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("A mentésfájl sérült (integrity_check).")
            version = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] or 0
            tools = conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.DatabaseError as error:
        raise BackupError(f"Nem CMDDeck-mentés: {error}") from error
    if version < 1:
        raise BackupError("Nem CMDDeck-mentés: üres sématörténet.")
    if version > db.latest_version():
        raise BackupError(
            f"A mentés újabb programverzióból való (séma {version} > {db.latest_version()}); "
            "előbb frissítsd a CMDDecket."
        )
    return BackupInfo(path, version, tools)


def automatic(directory: Path, reason: str) -> Path | None:
    """Automatikus mentés a backups mappába (pl. 'pre-update', 'pre-restore').

    Nincs adatbázis → nincs mit menteni (első indítás), None a válasz.
    """
    db_path = directory / DB_NAME
    if not db_path.is_file():
        return None
    target = directory / BACKUP_DIR / f"{reason}-{_stamp()}.sqlite3"
    suffix = 1
    while target.exists():  # ugyanabban a másodpercben is egyedi név
        target = target.with_name(f"{reason}-{_stamp()}-{suffix}.sqlite3")
        suffix += 1
    create(db_path, target)
    _prune(directory / BACKUP_DIR, reason)
    return target


def _prune(folder: Path, reason: str) -> None:
    for old in sorted(folder.glob(f"{reason}-*.sqlite3"))[:-KEEP_AUTOMATIC]:
        old.unlink(missing_ok=True)


def pending_upgrade(directory: Path) -> int | None:
    """Frissítés felismerése: a meglévő adatbázis sémaverziója, ha migráció vár rá."""
    db_path = directory / DB_NAME
    if not db_path.is_file():
        return None
    conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        version = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] or 0
    except sqlite3.DatabaseError:
        return None  # a db.connect majd értelmes hibát ad
    finally:
        conn.close()
    return version if 0 < version < db.latest_version() else None


def prepare_open(directory: Path) -> Path | None:
    """Megnyitás előtt: ha frissítés (migráció) következik, előbb mentünk."""
    old = pending_upgrade(directory)
    return automatic(directory, f"pre-update-v{old}") if old is not None else None


def restore(directory: Path, source: Path, running: bool) -> Path | None:
    """Visszaállítás a mentésből; visszaadja a korábbi állapot biztonsági mentését.

    running: él-e futó CMDDeck-példány ugyanezen az adatkönyvtáron (a hívó dönti el
    a zárfájlból). Futó szerver alatt a fájlcsere adatvesztést okozna, ezért tiltott.
    """
    if running:
        raise BackupError("A CMDDeck fut; visszaállítás előtt lépj ki belőle (Kilépés gomb).")
    inspect(source)
    safety = automatic(directory, "pre-restore")
    db_path = directory / DB_NAME
    staged = directory / (DB_NAME + ".restore")
    staged.unlink(missing_ok=True)
    reader = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    try:
        _copy(reader, staged)
    finally:
        reader.close()
    # A régi WAL/SHM fájlok az új adatbázisra nem érvényesek, ezért törlendők.
    for extra in ("-wal", "-shm"):
        Path(str(db_path) + extra).unlink(missing_ok=True)
    os.replace(staged, db_path)
    return safety
