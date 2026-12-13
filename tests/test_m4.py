"""M4: Kali-sheetek, Windows 3.3 szakasz, hordozható gyűjtő, csomagimport."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from cmddeck import bundles, evidence, queries
from cmddeck.build_collector import MODULES, build
from cmddeck.collectors import adapters, service
from cmddeck.collectors.contract import CollectorSpec, Outcome
from cmddeck.portable import collect_bundle, parse_registry
from conftest import CATALOG_DIR, ROOT

KALI = {"fingerprint": "0f1e2d3c4b5a6978", "os": "linux", "distro": "kali", "distro_version": "2026.2",
        "pretty_name": "Kali GNU/Linux Rolling", "arch": "x86_64"}


# ------------------------------------------------------------------ katalógus


def test_kali_roots_and_warnings(conn):
    roots = {r["id"]: r for r in queries.category_tree(conn)}
    assert {"kali-osint", "kali-forensics"} <= roots.keys()
    assert "if=" in roots["kali-forensics"]["warning_hu"]
    assert "hálózati adatküldés" in roots["kali-osint"]["warning_hu"]
    sheet = queries.category_sheet(conn, "kali-forensics")
    names = {e["name"] for s in sheet["sections"] for e in s["entries"]}
    assert {"dd", "dc3dd", "mmls", "fls", "vol", "foremost"} <= names
    assert len(names) >= 24
    osint = {e["name"] for s in queries.category_sheet(conn, "kali-osint")["sections"] for e in s["entries"]}
    assert {"whois", "dig", "theHarvester", "recon-ng", "amass", "exiftool"} <= osint


def test_kali_only_tools_hidden_on_debian_filter(conn):
    kali = {e["name"] for s in queries.category_sheet(conn, "kali-osint", "kali")["sections"] for e in s["entries"]}
    debian = {e["name"] for s in queries.category_sheet(conn, "kali-osint", "debian")["sections"] for e in s["entries"]}
    assert "amass" in kali and "amass" not in debian   # K: Debian tárolóban nincs
    assert "whois" in debian                           # L: Debianon is elérhető


def test_imaging_entries_are_red(conn):
    dd = queries.variant_sheet(conn, "dd@linux")
    assert {"data_loss", "elevated"} <= set(dd["examples"][0]["effects"])


def test_windows_33_section_is_tested_and_sensitive(conn):
    names = {e["name"] for e in queries.category_sheet(conn, "windows-wifi")["sections"][0]["entries"]}
    assert {"netsh wlan", "Get-WinEvent"} <= names
    wlan = queries.variant_sheet(conn, "netsh-wlan@windows")
    key = next(e for e in wlan["examples"] if "key=clear" in e["command"] and "show" in e["command"])
    assert "sensitive" in key["effects"] and key["review_status"] == "tested"
    assert "emelt jog NÉLKÜL" in key["tested_note_hu"]
    export = next(e for e in wlan["examples"] if "export" in e["command"])
    assert export["review_status"] == "untested"   # jelszót ír fájlba: szándékosan nem futtattuk
    change = next(e for e in queries.variant_sheet(conn, "net-user@windows")["examples"] if "*" in e["command"])
    assert change["review_status"] == "untested" and "state_change" in change["effects"]


def test_no_interactive_or_server_program_is_run_by_collectors(conn):
    specs = service.load_specs(CATALOG_DIR, conn)
    man_only = {"recon-ng", "spiderfoot", "ewfacquire", "photorec", "testdisk", "nslookup", "amass", "exiftool"}
    for spec in specs.values():
        if spec.os == "linux" and Path(spec.requires).stem in man_only:
            pytest.fail(f"{spec.id}: {spec.requires} nem futhat (interaktív, szervert indít vagy sudo-t kér)")
    kali_variants = [r[0] for r in conn.execute("SELECT id FROM variants WHERE id LIKE '%@kali'")]
    assert all(f"{v.split('@')[0]}-man" in specs for v in kali_variants)
    assert all(s.extra["missing_help_exit"] == {16} for s in specs.values() if s.kind == "man")


def test_missing_man_page_is_not_collectable():
    spec = CollectorSpec.from_dict({"id": "x", "variant_id": "ls@linux", "os": "linux", "kind": "man",
                                    "requires": sys.executable, "argv": [sys.executable, "-c", "raise SystemExit(16)"],
                                    "missing_help_exit": [16], "reviewed_side_effects": True})
    assert adapters.collect_process(spec).status == "not_collectable"


# ---------------------------------------------------------------- csomag


def fake_bundle(text: str = "NAME\n  whois - client\n", variant: str = "whois@linux", **machine) -> dict:
    spec = CollectorSpec.from_dict({"id": "whois-man", "variant_id": variant, "os": "linux", "kind": "man",
                                    "requires": "man", "argv": ["man", "whois"], "reviewed_side_effects": True})
    skipped = CollectorSpec.from_dict({"id": "yara-help", "variant_id": "yara@linux", "os": "linux",
                                       "kind": "program_help", "requires": "yara", "argv": ["yara", "--help"],
                                       "reviewed_side_effects": True})

    def collect(s):
        if s.id == "yara-help":
            return [Outcome("not_installed", message="nincs")]
        return [Outcome("ok", raw=text.encode(), encoding="utf-8", exit_code=0, program_path="/usr/bin/man")]

    return collect_bundle([spec, skipped], {**KALI, **machine}, "0" * 64, collect=collect)


def encode(bundle: dict) -> bytes:
    return json.dumps(bundle).encode("utf-8")


def test_bundle_structure_has_no_hostname():
    bundle = fake_bundle()
    assert bundle["format"] == "cmddeck-bundle" and bundle["export_type"] == "own_machines"
    assert bundle["machine"]["label"] == "Kali 2026.2"
    assert len(bundle["sources"]) == 1 and {r["status"] for r in bundle["results"]} == {"ok", "not_installed"}
    assert "hostname" not in json.dumps(bundle["machine"]).lower()


@pytest.mark.parametrize("mutate, message", [
    (lambda b: b["sources"][0].update(raw_b64=base64.b64encode(b"masik").decode()), "SHA-256"),
    (lambda b: b.update(format="mas"), "nem CMDDeck"),
    (lambda b: b.update(format_version=2), "csomagverzió"),
    (lambda b: b.update(export_type="distributable"), "Terjeszthető"),
    (lambda b: b["machine"].update(fingerprint="Gépnév"), "ujjlenyomat"),
    (lambda b: b["sources"][0].update(status="timeout"), "érvényes"),
    (lambda b: b["sources"][0].update(kind="shell"), "forrástípus"),
])
def test_invalid_bundles_are_rejected(mutate, message):
    bundle = copy.deepcopy(fake_bundle())
    mutate(bundle)
    with pytest.raises(bundles.BundleError, match=message):
        bundles.parse(encode(bundle))


def test_oversize_bundle_is_rejected(monkeypatch):
    monkeypatch.setattr(bundles, "MAX_BUNDLE_BYTES", 100)
    with pytest.raises(bundles.BundleError, match="nagyobb"):
        bundles.parse(encode(fake_bundle()))


def test_import_is_marked_imported_never_verified(conn):
    parsed = bundles.parse(encode(fake_bundle()))
    summary = bundles.preview(conn, parsed)
    assert summary["counts"] == {"new": 1} and summary["label"] == "Kali 2026.2"
    assert summary["collection_results"] == {"ok": 1, "not_installed": 1}
    assert conn.execute("SELECT COUNT(*) FROM datasets WHERE kind = 'imported'").fetchone()[0] == 0  # előnézet nem ír
    assert bundles.commit(conn, parsed)["counts"] == {"new": 1}
    sheet = queries.variant_sheet(conn, "whois@linux")
    assert sheet["status"] == "imported" and sheet["status_detail"] == "Kali 2026.2"
    source = next(s for s in sheet["sources"] if s["origin"] == "imported")
    assert source["origin_label"] == "Kali 2026.2" and source["verified_locally"] is False
    assert not evidence.for_variant(conn, "whois@linux").available   # import nem igazol helyben
    # A Kali-eredmény (not_installed) nem befolyásolja a helyi állapotot.
    assert queries.variant_status(conn, "yara@linux") == "catalog"


def test_reimport_dedups_and_change_is_tracked(conn):
    bundles.commit(conn, bundles.parse(encode(fake_bundle())))
    assert bundles.commit(conn, bundles.parse(encode(fake_bundle())))["counts"] == {"unchanged": 1}
    assert bundles.preview(conn, bundles.parse(encode(fake_bundle("NAME\n  whois v2\n"))))["counts"] == {"changed": 1}
    bundles.commit(conn, bundles.parse(encode(fake_bundle("NAME\n  whois v2\n"))))
    assert len(service.recent_changes(conn, pending_only=True)) == 1


def test_unknown_variant_is_skipped(conn):
    parsed = bundles.parse(encode(fake_bundle(variant="jovobeli@linux")))
    assert bundles.preview(conn, parsed)["skipped"][0]["variant_id"] == "jovobeli@linux"
    assert bundles.commit(conn, parsed)["counts"] == {"skipped": 1}


def test_same_host_bundle_warns(conn):
    from cmddeck.platform_info import host_fingerprint

    parsed = bundles.parse(encode(fake_bundle(fingerprint=host_fingerprint())))
    assert parsed.warnings and "importált" in parsed.warnings[0]


def test_delete_only_imported_dataset(conn):
    bundles.commit(conn, bundles.parse(encode(fake_bundle())))
    assert bundles.delete_imported(conn, "catalog") is False
    assert bundles.delete_imported(conn, "imported-0f1e2d3c4b5a6978-kali") is True
    assert conn.execute("SELECT COUNT(*) FROM sources WHERE dataset_id LIKE 'imported-%'").fetchone()[0] == 0


# ------------------------------------------------------- hordozható gyűjtő


def test_pyz_contains_only_stdlib_modules_and_is_reproducible(tmp_path):
    package = ROOT / "backend" / "cmddeck"
    first = build(package, CATALOG_DIR / "collectors.json", tmp_path / "a.pyz")
    second = build(package, CATALOG_DIR / "collectors.json", tmp_path / "b.pyz")
    assert first == second
    names = set(zipfile.ZipFile(tmp_path / "a.pyz").namelist())
    assert names == {"__main__.py", "cmddeck/collectors.json", *(f"cmddeck/{m}" for m in MODULES)}
    assert not {"cmddeck/db.py", "cmddeck/api.py", "cmddeck/catalog.py"} & names


def test_pyz_runs_isolated_and_lists_collectors(tmp_path):
    pyz = tmp_path / "c.pyz"
    build(ROOT / "backend" / "cmddeck", CATALOG_DIR / "collectors.json", pyz)
    out = subprocess.run([sys.executable, "-I", str(pyz), "--list"], capture_output=True, text=True,
                         encoding="utf-8", timeout=60, cwd=tmp_path)
    assert out.returncode == 0
    from cmddeck.platform_info import running_os
    expected = {s.id for s in parse_registry((CATALOG_DIR / "collectors.json").read_bytes()) if s.os == running_os()}
    assert {line.split()[0] for line in out.stdout.splitlines()} == expected


def test_pyz_end_to_end_bundle_imports(tmp_path, conn):
    """A .pyz valódi futtatása ezen a gépen egy gyors gyűjtővel, majd a csomag importja."""
    from cmddeck.platform_info import running_os

    pyz = tmp_path / "c.pyz"
    build(ROOT / "backend" / "cmddeck", CATALOG_DIR / "collectors.json", pyz)
    only = "where-help" if running_os() == "windows" else "ls-help"
    out = tmp_path / "csomag.json"
    run = subprocess.run([sys.executable, "-I", str(pyz), "--only", only, "--out", str(out)],
                         capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=tmp_path)
    assert run.returncode == 0, run.stderr
    parsed = bundles.parse(out.read_bytes())
    assert len(parsed.sources) == 1 and parsed.warnings  # erről a gépről: figyelmeztet
    bundles.commit(conn, parsed)
    variant = parsed.sources[0][0]["variant_id"]
    assert queries.variant_status(conn, variant) == "imported"


# ---------------------------------------------------------------------- API


def test_import_api_flow(client, conn):
    preview = client.post("/api/v1/imports/preview", content=encode(fake_bundle()))
    assert preview.status_code == 200
    data = preview.json()
    assert data["label"] == "Kali 2026.2" and data["counts"] == {"new": 1}
    committed = client.post(f"/api/v1/imports/{data['import_id']}/commit")
    assert committed.json()["counts"] == {"new": 1}
    assert client.post(f"/api/v1/imports/{data['import_id']}/commit").status_code == 404  # egyszer használható
    datasets = {d["id"]: d for d in client.get("/api/v1/datasets").json()}
    assert datasets["imported-0f1e2d3c4b5a6978-kali"]["source_count"] == 1
    assert client.delete("/api/v1/datasets/catalog").status_code == 404
    assert client.delete("/api/v1/datasets/imported-0f1e2d3c4b5a6978-kali").json() == {"ok": True}


def test_import_api_rejects_bad_input(client):
    assert client.post("/api/v1/imports/preview", content=b"{nem json").status_code == 400
    huge = client.post("/api/v1/imports/preview", content=b"{}",
                       headers={"content-length": str(bundles.MAX_BUNDLE_BYTES + 1)})
    assert huge.status_code in (400, 413)
    assert client.post("/api/v1/imports/preview", content=encode(fake_bundle()),
                       headers={"X-CMDDeck-CSRF": "rossz"}).status_code == 403


def test_two_systems_with_same_fingerprint_stay_separate(conn):
    """Mért hiba (WSL): Kali és Ubuntu azonos gépnévvel – külön adathalmazba kell kerülniük."""
    bundles.commit(conn, bundles.parse(encode(fake_bundle())))
    ubuntu = bundles.parse(encode(fake_bundle("NAME\n  whois ubuntu\n", distro="ubuntu", distro_version="24.04")))
    assert bundles.preview(conn, ubuntu)["counts"] == {"new": 1}
    bundles.commit(conn, ubuntu)
    labels = {r[0] for r in conn.execute("SELECT label FROM datasets WHERE kind = 'imported'")}
    assert labels == {"Kali 2026.2", "Ubuntu 24.04"}
    assert queries.variant_sheet(conn, "whois@linux")["status_detail"] == "Kali 2026.2, Ubuntu 24.04"


def test_linux_fingerprint_includes_machine_id(monkeypatch, tmp_path):
    from cmddeck import platform_info

    monkeypatch.setattr(platform_info.os, "name", "posix")
    monkeypatch.setattr(platform_info.socket, "gethostname", lambda: "N-004-830")
    ids = iter(["d4e8bd19", "2e5768df"])
    monkeypatch.setattr(platform_info.Path, "read_text", lambda self, encoding=None: next(ids))
    assert platform_info.host_fingerprint() != platform_info.host_fingerprint()
