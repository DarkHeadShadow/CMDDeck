"""M6: hordozható mód, mentés, visszaállítás, frissítés (migráció előtti mentés), visszalépés elleni védelem.

Minden teszt ékezetes, szóközös útvonalon fut (tesztmátrix kötelező sora).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from cmddeck import __main__ as cli
from cmddeck import backup, catalog, db, platform_info
from conftest import CATALOG_DIR


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Adatkönyvtár betöltött katalógussal; a CLI is ezt látja (CMDDECK_DATA_DIR)."""
    directory = tmp_path / "Adat mappa ő"
    directory.mkdir()
    monkeypatch.setenv("CMDDECK_DATA_DIR", str(directory))
    conn = db.connect(directory / backup.DB_NAME)
    catalog.load_builtin(conn, CATALOG_DIR)
    conn.execute("INSERT INTO app_meta (key, value) VALUES ('m6.jelölő', 'eredeti')")
    conn.close()
    return directory


def _setting(directory: Path) -> str | None:
    conn = sqlite3.connect(directory / backup.DB_NAME)
    try:
        row = conn.execute("SELECT value FROM app_meta WHERE key = 'm6.jelölő'").fetchone()
    finally:
        conn.close()
    return row[0] if row else None


def _set(directory: Path, value: str) -> None:
    conn = db.connect(directory / backup.DB_NAME)
    conn.execute("UPDATE app_meta SET value = ? WHERE key = 'm6.jelölő'", (value,))
    conn.close()


# --- hordozható mód ---------------------------------------------------------------

def test_portable_marker_switches_data_dir(tmp_path: Path):
    exe_dir = tmp_path / "Hordozható CMDDeck"
    exe_dir.mkdir()
    assert platform_info.portable_data_dir(exe_dir) is None
    (exe_dir / platform_info.PORTABLE_MARKER).write_text("x", encoding="utf-8")
    assert platform_info.portable_data_dir(exe_dir) == exe_dir / "data"


def test_portable_ignored_when_not_frozen():
    # Fejlesztői futásnál a python.exe mappája soha nem lesz adatkönyvtár.
    assert platform_info.portable_data_dir() is None


def test_env_override_beats_portable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CMDDECK_DATA_DIR", str(tmp_path / "x"))
    assert platform_info.data_dir() == tmp_path / "x"


# --- mentés és visszaállítás ---------------------------------------------------------

def test_backup_cli_and_restore_roundtrip(data: Path, tmp_path: Path):
    out = tmp_path / "mentések é" / "első mentés.sqlite3"
    assert cli.main(["backup", "--out", str(out)]) == 0
    info = backup.inspect(out)
    assert info.schema_version == db.latest_version() and info.tools > 0

    _set(data, "módosított")
    assert cli.main(["restore", str(out), "--yes"]) == 0
    assert _setting(data) == "eredeti"
    # A visszaállítás előtti állapot automatikus mentésben megmaradt.
    safety = sorted((data / backup.BACKUP_DIR).glob("pre-restore-*.sqlite3"))
    assert len(safety) == 1
    conn = sqlite3.connect(safety[0])
    assert conn.execute("SELECT value FROM app_meta WHERE key='m6.jelölő'").fetchone()[0] == "módosított"
    conn.close()


def test_backup_never_overwrites(data: Path, tmp_path: Path):
    out = tmp_path / "m.sqlite3"
    out.write_bytes(b"meglevo")
    assert cli.main(["backup", "--out", str(out)]) == 2
    assert out.read_bytes() == b"meglevo"


def test_backup_default_location(data: Path):
    assert cli.main(["backup"]) == 0
    assert len(list((data / backup.BACKUP_DIR).glob("cmddeck-*.sqlite3"))) == 1


def test_backup_includes_uncheckpointed_wal(data: Path, tmp_path: Path):
    # Nyitott (futó szervert utánzó) kapcsolat: a változás még a WAL-ban van.
    conn = db.connect(data / backup.DB_NAME)
    conn.execute("UPDATE app_meta SET value='walban' WHERE key='m6.jelölő'")
    out = tmp_path / "élő.sqlite3"
    backup.create(data / backup.DB_NAME, out)
    conn.close()
    check = sqlite3.connect(out)
    assert check.execute("SELECT value FROM app_meta WHERE key='m6.jelölő'").fetchone()[0] == "walban"
    check.close()


@pytest.mark.parametrize("content", [b"", b"nem adatbazis" * 100])
def test_restore_rejects_invalid_file(data: Path, tmp_path: Path, content: bytes):
    bad = tmp_path / "rossz.sqlite3"
    bad.write_bytes(content)
    assert cli.main(["restore", str(bad), "--yes"]) == 2
    assert _setting(data) == "eredeti"
    assert not (data / backup.BACKUP_DIR).exists()


def test_restore_rejects_foreign_sqlite(data: Path, tmp_path: Path):
    other = tmp_path / "idegen.sqlite3"
    conn = sqlite3.connect(other)
    conn.execute("CREATE TABLE t (x)")
    conn.close()
    with pytest.raises(backup.BackupError):
        backup.inspect(other)


def test_restore_rejects_newer_schema(data: Path, tmp_path: Path):
    out = tmp_path / "jövő.sqlite3"
    backup.create(data / backup.DB_NAME, out)
    conn = sqlite3.connect(out)
    conn.execute("INSERT INTO schema_migrations VALUES (9999, 'jovo', 'x')")
    conn.commit()
    conn.close()
    with pytest.raises(backup.BackupError, match="újabb"):
        backup.inspect(out)


def test_restore_refused_while_running(data: Path, tmp_path: Path):
    out = tmp_path / "m.sqlite3"
    backup.create(data / backup.DB_NAME, out)
    with pytest.raises(backup.BackupError, match="fut"):
        backup.restore(data, out, running=True)


def test_restore_declined_changes_nothing(data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    out = tmp_path / "m.sqlite3"
    backup.create(data / backup.DB_NAME, out)
    _set(data, "maradjon")
    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    assert cli.main(["restore", str(out)]) == 1
    assert _setting(data) == "maradjon"


# --- frissítés -------------------------------------------------------------------------

def _downgrade_to(path: Path, version: int) -> None:
    """Régebbi telepítést utánzunk: csak az első `version` migráció fut le."""
    conn = sqlite3.connect(path)
    conn.isolation_level = None
    for number, _name, file in db.available_migrations():
        if number > version:
            break
        conn.execute("BEGIN")
        for statement in db._split_statements(file.read_text(encoding="utf-8")):
            conn.execute(statement)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO schema_migrations VALUES (?, ?, 'régi')", (number, _name))
        conn.execute("COMMIT")
    conn.close()


def test_update_backs_up_before_migration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    directory = tmp_path / "Frissítés é"
    directory.mkdir()
    monkeypatch.setenv("CMDDECK_DATA_DIR", str(directory))
    old = db.latest_version() - 1
    _downgrade_to(directory / backup.DB_NAME, old)
    assert backup.pending_upgrade(directory) == old

    conn = cli._open_db(directory)
    assert db.current_version(conn) == db.latest_version()
    conn.close()
    saved = list((directory / backup.BACKUP_DIR).glob(f"pre-update-v{old}-*.sqlite3"))
    assert len(saved) == 1 and backup.inspect(saved[0]).schema_version == old
    # Második megnyitás: nincs újabb migráció, nincs újabb mentés.
    cli._open_db(directory).close()
    assert len(list((directory / backup.BACKUP_DIR).glob("*.sqlite3"))) == 1


def test_first_start_makes_no_backup(tmp_path: Path):
    assert backup.prepare_open(tmp_path) is None
    cli._open_db(tmp_path).close()
    assert not (tmp_path / backup.BACKUP_DIR).exists()


def test_newer_schema_refuses_to_start(data: Path, capsys: pytest.CaptureFixture[str]):
    conn = sqlite3.connect(data / backup.DB_NAME)
    conn.execute("INSERT INTO schema_migrations VALUES (9999, 'jovo', 'x')")
    conn.commit()
    conn.close()
    with pytest.raises(db.SchemaTooNewError):
        db.connect(data / backup.DB_NAME)
    assert cli.main(["run", "--no-browser"]) == 3
    assert "újabb" in capsys.readouterr().err


def test_automatic_backups_are_pruned(data: Path):
    for _ in range(backup.KEEP_AUTOMATIC + 3):
        backup.automatic(data, "pre-restore")
    assert len(list((data / backup.BACKUP_DIR).glob("pre-restore-*.sqlite3"))) == backup.KEEP_AUTOMATIC


def test_version_command(capsys: pytest.CaptureFixture[str]):
    assert cli.main(["version"]) == 0
    assert f"sémaverzió {db.latest_version()}" in capsys.readouterr().out


def test_relative_paths_work(data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Valós hiba volt a csomagolt programban: relatív mentésútvonalnál as_uri() kivételt dobott.
    monkeypatch.chdir(tmp_path)
    assert cli.main(["backup", "--out", "relatív mentés.sqlite3"]) == 0
    _set(data, "más")
    assert cli.main(["restore", "relatív mentés.sqlite3", "--yes"]) == 0
    assert _setting(data) == "eredeti"


# --- futó példány leállítása (telepítő frissítés előtt) -------------------------------

def test_instance_shutdown_requires_secret(anonymous, sessions):
    assert anonymous.post("/api/v1/instance/shutdown").status_code == 403
    assert anonymous.post("/api/v1/instance/shutdown", headers={"X-CMDDeck-Instance": "rossz"}).status_code == 403
    assert anonymous.shutdown_calls == []
    ok = anonymous.post("/api/v1/instance/shutdown", headers={"X-CMDDeck-Instance": sessions.instance_secret})
    assert ok.status_code == 200 and anonymous.shutdown_calls == [True]


def test_stop_without_running_instance(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    lock = tmp_path / "instance.json"
    assert cli._stop(lock) == 0
    lock.write_text('{"url": "http://127.0.0.1:9/", "secret": "x"}', encoding="utf-8")  # elavult zárfájl
    assert cli._stop(lock) == 0
    assert "nem fut" in capsys.readouterr().out


def test_collector_pyz_is_platform_independent(tmp_path: Path):
    # Valós eltérés volt: Windowson a zip-fejléc „létrehozó rendszer” bájtja 0, Linuxon 3,
    # így a két gépen épült .pyz SHA-256-ja különbözött.
    import zipfile

    from cmddeck.build_collector import build
    from conftest import ROOT

    out = tmp_path / "g.pyz"
    build(ROOT / "backend" / "cmddeck", CATALOG_DIR / "collectors.json", out)
    with zipfile.ZipFile(out) as archive:
        assert {info.create_system for info in archive.infolist()} == {3}
