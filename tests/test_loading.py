"""Adatbetöltés: katalógus, próbaadat elkülönítése, idempotencia, hibatűrés."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from cmddeck import catalog, queries
from conftest import CATALOG_DIR


def count(conn, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_catalog_has_about_thirty_linux_and_windows_entries(conn):
    linux = queries.category_sheet(conn, "linux")
    windows = queries.category_sheet(conn, "windows")
    linux_tools = {e["tool_id"] for s in linux["sections"] for e in s["entries"]}
    windows_tools = {e["tool_id"] for s in windows["sections"] for e in s["entries"]}
    assert len(linux_tools) >= 30 and len(windows_tools) >= 30


def test_sheet_follows_catalog_order(conn):
    files = queries.category_sheet(conn, "windows-files")["sections"][0]["entries"]
    assert [e["tool_id"] for e in files][:3] == ["dir", "robocopy", "findstr"]


def test_every_entry_has_syntax_key_options_and_examples(conn):
    for variant in conn.execute("SELECT * FROM variants"):
        assert variant["syntax"], variant["id"]
        assert 1 <= len(json.loads(variant["key_options_json"])) <= 8, variant["id"]
        examples = conn.execute("SELECT COUNT(*) FROM examples WHERE variant_id = ?", (variant["id"],)).fetchone()[0]
        assert examples >= 1, variant["id"]  # az adatlapon mind; a sheet-kártyán legfeljebb 3 (terv 3.1)


def test_sample_data_is_kept_in_its_own_dataset(conn):
    kinds = {r[0]: r[1] for r in conn.execute("SELECT id, kind FROM datasets")}
    # A saját tartalom adathalmaza (M7, 0006-os migráció) mindig létezik, üresen is.
    assert kinds == {"catalog": "catalog", "sample": "sample", "user": "user"}
    assert {r[0] for r in conn.execute("SELECT DISTINCT dataset_id FROM sources")} == {"sample"}
    assert {r[0] for r in conn.execute("SELECT DISTINCT dataset_id FROM examples")} == {"catalog"}


def test_raw_source_bytes_and_hash_are_unchanged(conn):
    raw, sha = conn.execute(
        "SELECT raw, sha256 FROM sources WHERE variant_id = 'lsblk@linux' AND kind = 'man'").fetchone()
    original = (CATALOG_DIR / "sample" / "texts" / "lsblk-man.txt").read_bytes()
    assert raw == original and sha == hashlib.sha256(original).hexdigest()


def test_man_and_help_are_stored_as_separate_sources(conn):
    kinds = {r[0] for r in conn.execute("SELECT kind FROM sources WHERE variant_id = 'lsblk@linux'")}
    assert kinds == {"man", "program_help"}


def test_reloading_does_not_duplicate(conn):
    before = {t: count(conn, t) for t in ("tools", "variants", "sources", "options", "examples", "explanations", "equivalents")}
    report = catalog.load_builtin(conn, CATALOG_DIR)
    assert report.sources_added == 0 and report.sources_unchanged == 3
    assert {t: count(conn, t) for t in before} == before


def test_reload_keeps_rows_of_other_datasets(conn):
    """A katalógusfrissítés a gyűjtött/importált/saját adatot nem írhatja felül."""
    conn.execute("INSERT INTO datasets (id, kind, created_at) VALUES ('mine', 'imported', 'x')")
    conn.execute("INSERT INTO explanations (variant_id, dataset_id, tab, author, review_status, text)"
                 " VALUES ('lsblk@linux', 'mine', 'overview', 'Szabi', 'reviewed', 'saját')")
    catalog.load_builtin(conn, CATALOG_DIR)
    assert conn.execute("SELECT text FROM explanations WHERE dataset_id = 'mine'").fetchone()[0] == "saját"


def _broken_copy(tmp_path: Path, mutate) -> Path:
    copy = shutil.copytree(CATALOG_DIR, tmp_path / "catalog")
    path = copy / "tools" / "linux.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return copy


def test_constraint_violation_rolls_back_everything(conn, tmp_path: Path):
    def mutate(data):
        data["tools"][0]["summary_hu"] = "MEGVÁLTOZOTT"         # ez íródna be elsőként…
        data["tools"][-1]["variants"][0]["shell"] = "zsh"       # …de ez CHECK-megkötést sért
    with pytest.raises(catalog.CatalogError):
        catalog.load_builtin(conn, _broken_copy(tmp_path, mutate))
    assert conn.execute("SELECT summary_hu FROM tools WHERE id = 'ls'").fetchone()[0] != "MEGVÁLTOZOTT"


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d["tools"][0]["categories"].append("nincs-ilyen"), "ismeretlen kategória"),
    (lambda d: d["tools"][0]["variants"][0]["examples"][0]["effects"].append("robbanás"), "ismeretlen hatás"),
    (lambda d: d["tools"].append(dict(d["tools"][0])), "ismétlődő"),
    (lambda d: d["tools"][0].pop("summary_hu"), "Hiányos"),
    (lambda d: d.update(schema_version=99), "schema_version"),
])
def test_invalid_catalog_is_rejected_before_writing(conn, tmp_path: Path, mutate, message):
    before = count(conn, "tools")
    with pytest.raises(catalog.CatalogError, match=message):
        catalog.load_builtin(conn, _broken_copy(tmp_path, mutate))
    assert count(conn, "tools") == before


def test_sample_file_outside_folder_is_rejected(conn, tmp_path: Path):
    copy = shutil.copytree(CATALOG_DIR, tmp_path / "catalog")
    path = copy / "sample" / "sources.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["sources"][0]["file"] = "../categories.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(catalog.CatalogError, match="kívüli"):
        catalog.load_builtin(conn, copy)


def test_sample_sources_are_never_verified_locally(conn):
    sheet = queries.variant_sheet(conn, "lsblk@linux")
    assert sheet["status"] == "catalog"
    assert sheet["sources"] and not any(s["verified_locally"] for s in sheet["sources"])


def test_local_collected_source_gives_verified_status(conn, monkeypatch):
    monkeypatch.setattr(queries, "host_fingerprint", lambda: "aaaa")
    conn.execute("INSERT INTO datasets (id, kind, host_fingerprint, created_at) VALUES ('c1', 'collected', 'aaaa', 'x')")
    catalog.insert_source(conn, "c1", {"variant_id": "lsblk@linux", "kind": "program_help",
                                       "command": "lsblk --help", "status": "ok"}, b"Usage: lsblk\n")
    assert queries.variant_status(conn, "lsblk@linux") == "verified_local"
    monkeypatch.setattr(queries, "host_fingerprint", lambda: "masik-gep")
    assert queries.variant_status(conn, "lsblk@linux") == "imported"
