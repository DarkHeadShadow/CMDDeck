"""Súgóadatok átvitele saját gépek között: adathalmaz → `cmddeck-bundle` → import (pl. a közös szerverre)."""

from __future__ import annotations

import json

import pytest

from cmddeck import bundles, catalog, db
from cmddeck.__main__ import main
from conftest import CATALOG_DIR
from test_m4 import encode, fake_bundle


def _second_db(tmp_path):
    other = db.connect(tmp_path / "masik.sqlite3")
    catalog.load_builtin(other, CATALOG_DIR)
    return other


def test_imported_dataset_round_trips_with_same_id_and_label(conn, tmp_path):
    original = bundles.parse(encode(fake_bundle()))
    bundles.commit(conn, original)
    exported = bundles.export_dataset(conn, original.dataset_id, "test")
    assert exported["export_type"] == "own_machines"
    assert "hostname" not in json.dumps(exported["machine"])

    other = _second_db(tmp_path)
    reparsed = bundles.parse(encode(exported))
    assert (reparsed.dataset_id, reparsed.label) == (original.dataset_id, "Kali 2026.2")
    result = bundles.commit(other, reparsed)
    assert result["counts"] == {"new": 1}
    raw = other.execute("SELECT raw FROM sources WHERE dataset_id = ?", (original.dataset_id,)).fetchone()[0]
    assert bytes(raw) == b"NAME\n  whois - client\n"
    # Újraexportálás és újraimport: nincs duplikáció.
    assert bundles.commit(other, bundles.parse(encode(exported)))["counts"] == {"unchanged": 1}


def test_only_latest_valid_source_is_exported(conn):
    bundles.commit(conn, bundles.parse(encode(fake_bundle("régi\n"))))
    parsed = bundles.parse(encode(fake_bundle("új\n")))
    bundles.commit(conn, parsed)
    exported = bundles.export_dataset(conn, parsed.dataset_id, "test")
    assert len(exported["sources"]) == 1
    assert exported["sources"][0]["raw_b64"] == "w7pqCg=="  # "új\n"


def test_collected_dataset_becomes_imported_on_target(conn, tmp_path):
    conn.execute("INSERT INTO datasets (id, kind, host_fingerprint, os, label, created_at)"
                 " VALUES ('collected-0123456789abcdef', 'collected', '0123456789abcdef', 'windows', 'Helyben', 'x')")
    meta = {"variant_id": "whois@linux", "kind": "man", "status": "ok", "command": "man whois", "runtime": "",
            "encoding": "utf-8", "collected_at_utc": "2026-12-13T00:00:00+00:00", "license": "local-only"}
    from cmddeck import snapshots
    snapshots.save(conn, "collected-0123456789abcdef", meta, b"help\n")
    conn.commit()
    exported = bundles.export_dataset(conn, "collected-0123456789abcdef", "test")
    parsed = bundles.parse(encode(exported))
    assert parsed.dataset_id == "imported-0123456789abcdef-windows" and parsed.label == "Windows"
    other = _second_db(tmp_path)
    bundles.commit(other, parsed)
    kind = other.execute("SELECT kind FROM datasets WHERE id = ?", (parsed.dataset_id,)).fetchone()[0]
    assert kind == "imported"  # a célgépen sosem lesz „helyben ellenőrzött”


@pytest.mark.parametrize("dataset_id", ["user", "nincs-ilyen"])
def test_only_collected_or_imported_can_be_exported(conn, dataset_id):
    with pytest.raises(bundles.BundleError):
        bundles.export_dataset(conn, dataset_id, "test")


def test_cli_lists_writes_and_never_overwrites(tmp_path, monkeypatch, capsys):
    data = tmp_path / "adat"
    monkeypatch.setenv("CMDDECK_DATA_DIR", str(data))
    data.mkdir()
    conn = db.connect(data / "cmddeck.sqlite3")
    catalog.load_builtin(conn, CATALOG_DIR)
    parsed = bundles.parse(encode(fake_bundle()))
    bundles.commit(conn, parsed)
    conn.close()

    assert main(["export-bundle"]) == 0
    assert parsed.dataset_id in capsys.readouterr().out
    target = tmp_path / "kali.cmddeck.json"
    assert main(["export-bundle", parsed.dataset_id, "--out", str(target)]) == 0
    assert bundles.parse(target.read_bytes()).dataset_id == parsed.dataset_id
    assert main(["export-bundle", parsed.dataset_id, "--out", str(target)]) == 2  # nem írja felül
    folder = tmp_path / "mind"
    folder.mkdir()
    assert main(["export-bundle", "--all", "--out", str(folder)]) == 0
    assert (folder / f"{parsed.dataset_id}.cmddeck.json").exists()
