"""M5: kétnyelvű tartalom, forenzikus címke és szűrő, megfeleltetés, kétnyelvű hibák, tldr-import.

A tldr-oldalak itt saját írású, tldr-formátumú tesztoldalak (nem a tldr-pages szövegei):
a formátum és az importlogika ellenőrzéséhez ennyi elég, valódi kiadás nincs a gépen.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pytest

from cmddeck import bundles, catalog, compose, queries, tldr
from conftest import CATALOG_DIR

HUNGARIAN = re.compile("[áéíóöőúüűÁÉÍÓÖŐÚÜŰ]")


def _tools() -> list[dict]:
    return [t for f in sorted((CATALOG_DIR / "tools").glob("*.json"))
            for t in json.loads(f.read_text(encoding="utf-8"))["tools"]]


# --------------------------------------------------------- kétnyelvű katalógus


def test_every_catalog_text_has_english_pair():
    for tool in _tools():
        assert tool["summary_en"] and not HUNGARIAN.search(tool["summary_en"]), tool["id"]
        for variant in tool["variants"]:
            assert not HUNGARIAN.search(variant.get("syntax_en", variant["syntax"])), variant["id"]
            for key in variant.get("key_options", []):
                assert key.get("en") and not HUNGARIAN.search(key["en"]), (variant["id"], key["flag"])
            for example in variant.get("examples", []):
                for hu, en in (("hu", "en"), ("expected_hu", "expected_en"), ("tested_hu", "tested_en")):
                    if example.get(hu):
                        assert example.get(en) and not HUNGARIAN.search(example[en]), (variant["id"], example["command"])
    categories = json.loads((CATALOG_DIR / "categories.json").read_text(encoding="utf-8"))["categories"]
    for category in categories:
        assert not HUNGARIAN.search(category["name_en"])
        if category.get("warning_hu"):
            assert category.get("warning_en") and not HUNGARIAN.search(category["warning_en"])


def test_english_fields_reach_the_api(conn):
    entry = next(e for s in queries.category_sheet(conn, "linux-disks")["sections"] for e in s["entries"]
                 if e["name"] == "lsblk")
    assert entry["summary_en"] and entry["syntax_en"] == "lsblk [options] [device…]"
    assert entry["examples"][0]["desc_en"]
    sheet = queries.variant_sheet(conn, "lsblk@linux")
    key = next(r for r in sheet["option_rows"] if r["key"])
    assert key["hu"] and key["text_en"]
    forensics = next(c for c in queries.category_tree(conn) if c["id"] == "kali-forensics")
    assert "if=" in forensics["warning_en"]


def test_catalog_rejects_example_without_english_or_forensic_label(tmp_path: Path, conn):
    broken = tmp_path / "catalog"
    import shutil

    shutil.copytree(CATALOG_DIR, broken)
    path = broken / "tools" / "linux.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["tools"][0]["variants"][0]["examples"][0]["forensic"]
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(catalog.CatalogError):
        catalog.load_builtin(conn, broken)


# ------------------------------------------------------------ forenzikus címke


def test_every_example_is_forensically_labelled_and_consistent():
    for tool in _tools():
        for variant in tool["variants"]:
            for example in variant.get("examples", []):
                assert example["forensic"] in ("no_modify", "may_modify"), (variant["id"], example["command"])
    # Néhány szakmailag kényes eset rögzítve:
    labels = {e["command"]: e["forensic"] for t in _tools() for v in t["variants"] for e in v.get("examples", [])}
    assert labels["sudo mount -o ro /dev/sdb1 /mnt/vizsgalat"] == "may_modify"   # ext journal-visszajátszás
    assert labels["ipconfig /flushdns"] == "may_modify"                          # illékony bizonyítékot töröl
    assert labels["sudo dc3dd if=/dev/sdb of=kep.dd hash=sha256 log=kep.log"] == "no_modify"


def test_forensic_filter_on_sheet_and_search(conn):
    sheet = queries.category_sheet(conn, "linux", forensic="no_modify")
    entries = [e for s in sheet["sections"] for e in s["entries"]]
    assert entries and all(ex["forensic"] == "no_modify" for e in entries for ex in e["examples"])
    assert all(e["forensic"] == "no_modify" for e in entries)
    may = {e["name"] for s in queries.category_sheet(conn, "linux", forensic="may_modify")["sections"] for e in s["entries"]}
    assert {"mount", "rm"} <= may
    # A dd a „nem módosít” szűrőnél is megmarad (a képalkotás a forrást nem írja).
    found = {e["name"] for e in queries.search(conn, "dd", forensic="no_modify")}
    assert "dd" in found


def test_forensic_filter_api_validates(client):
    assert client.get("/api/v1/categories/linux/sheet?forensic=no_modify").status_code == 200
    assert client.get("/api/v1/categories/linux/sheet?forensic=x").status_code == 422
    assert client.get("/api/v1/tools?q=dd&forensic=may_modify").status_code == 200


# --------------------------------------------------------------- megfeleltetés


def test_equivalents_have_shell_and_bilingual_note(client):
    pairs = client.get("/api/v1/equivalents").json()
    assert len(pairs) >= 25
    ls_pairs = {p["windows_name"]: p for p in pairs if p["linux_name"] == "ls"}
    assert ls_pairs["Get-ChildItem"]["windows_shell"] == "powershell"
    assert ls_pairs["dir"]["windows_shell"] == "cmd"
    assert ls_pairs["Get-ChildItem"]["note_en"] == "In CMD: dir"
    assert all(p["linux_summary_en"] for p in pairs)


# ------------------------------------------------------------- kétnyelvű hibák


def test_api_errors_are_bilingual(client):
    body = client.get("/api/v1/variants/nincs-ilyen").json()
    assert body == {"detail": "Nincs ilyen változat", "detail_en": "No such variant"}
    bad = client.post("/api/v1/imports/preview", content=b"{}").json()
    assert bad["detail"].startswith("Ez nem CMDDeck-csomag") and bad["detail_en"].startswith("This is not a CMDDeck bundle")


def test_compose_errors_and_notes_are_bilingual():
    definition = {"shell": "bash", "program": "lsblk", "parts": [
        {"id": "dev", "type": "value", "value_type": "path", "label_hu": "Eszköz", "required": True}]}
    with pytest.raises(compose.ComposeError) as error:
        compose.compose(definition, {})
    assert error.value.hu == "'dev': kötelező érték." and error.value.en == "'dev': a value is required."


def test_bundle_errors_are_bilingual():
    with pytest.raises(bundles.BundleError) as error:
        bundles.parse(b'{"format": "cmddeck-bundle", "format_version": 1, "export_type": "own_machines",'
                      b' "machine": {"fingerprint": "zz", "os": "linux"}, "created_at_utc": "x"}')
    assert error.value.en == "Invalid machine fingerprint"


# -------------------------------------------------------------------- tldr


def _page(name: str, description: str, examples: list[tuple[str, str]]) -> str:
    lines = [f"# {name}", "", f"> {description}", "> More information: <https://example.invalid>.", ""]
    for desc, command in examples:
        lines += [f"- {desc}:", "", f"`{command}`", ""]
    return "\n".join(lines)


PAGES = {
    "pages/common/lsblk.md": _page("lsblk", "Test page for block devices.",
                                   [("Show all devices", "lsblk"), ("Show file systems", "lsblk {{[-f|--fs]}}")]),
    "pages.hu/common/lsblk.md": _page("lsblk", "Tesztoldal.", [("Minden eszköz", "lsblk")]),
    "pages/common/ping.md": _page("ping", "Common test page.", [("Ping a host", "ping {{host}}")]),
    "pages/windows/ping.md": _page("ping", "Windows test page.", [("Ping four times", "ping -n 4 {{host}}")]),
    "pages/common/whois.md": _page("whois", "Test page.", [("Query a domain", "whois {{example.com}}")]),
    "pages/windows/netsh-wlan.md": _page("netsh wlan", "Test page.", [("Show profiles", "netsh wlan show profiles")]),
    "pages/linux/no-such-tool-xyz.md": _page("no-such-tool-xyz", "Unmatched.", [("Run it", "no-such-tool-xyz")]),
    "pages/osx/lsblk.md": _page("lsblk", "Other platform, ignored.", [("x", "x")]),
}


def _write_release(folder: Path, pages: dict[str, str] = PAGES) -> Path:
    for rel, text in pages.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return folder


def _zip(pages: dict[str, str] = PAGES) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for rel, text in pages.items():
            archive.writestr(rel, text)
    return buffer.getvalue()


def test_parse_page_extracts_description_and_examples():
    description, examples = tldr.parse_page(PAGES["pages/common/lsblk.md"])
    assert description == "Test page for block devices."   # a „More information” sor kimarad
    assert examples == [("Show all devices", "lsblk"), ("Show file systems", "lsblk {{[-f|--fs]}}")]


def test_tldr_preview_matches_catalog_by_platform(conn, tmp_path):
    release = tldr.load(_write_release(tmp_path / "tldr"), "9.9")
    summary = tldr.preview(conn, release)
    assert summary["label"] == "tldr 9.9" and summary["license"] == "CC-BY-4.0"
    assert summary["pages"] == 6 and summary["translated_pages"] == 1
    assert summary["unmatched_pages"] == 1          # no-such-tool-xyz
    assert summary["skipped_files"] == 1             # osx: nem támogatott platform
    matched = {(v["id"], p.platform) for v, p, _ in tldr._matches(conn, release)}
    assert ("ping@windows", "windows") in matched    # a Windows-oldal megelőzi a common-t
    assert ("ping@linux", "common") in matched
    assert ("lsblk@linux", "common") in matched


def test_tldr_commit_marks_imported_and_keeps_attribution(conn, tmp_path):
    release = tldr.load(_write_release(tmp_path / "tldr"), "9.9")
    result = tldr.commit(conn, release)
    assert result["dataset_id"] == "tldr-9.9" and result["counts"]["examples"] >= 6
    whois = queries.variant_sheet(conn, "whois@linux")
    assert whois["status"] == "imported" and whois["status_detail"] == "tldr 9.9"
    imported = [e for e in whois["examples"] if e["license"] == "CC-BY-4.0"]
    assert imported[0]["origin_label"] == "tldr 9.9" and imported[0]["effects"] == []
    assert imported[0]["forensic"] is None and imported[0]["review_status"] == "untested"
    # A katalóguspéldák elöl maradnak, a tldr-példák utánuk jönnek.
    assert whois["examples"][0]["license"] == ""
    source = next(s for s in whois["sources"] if s["kind"] == "tldr")
    assert source["license"] == "CC-BY-4.0" and not source["verified_locally"]
    lsblk = [e for e in queries.variant_sheet(conn, "lsblk@linux")["examples"] if e["license"]]
    assert lsblk[0]["desc_hu"] == "Minden eszköz" and lsblk[0]["desc_en"] == "Show all devices"
    assert lsblk[1]["desc_hu"] == "" and lsblk[1]["command"] == "lsblk {{[-f|--fs]}}"
    # A tldr-példa szövege kereshető.
    assert "whois" in {e["name"] for e in queries.search(conn, "domain")}


def test_tldr_reimport_is_idempotent_and_does_not_flag_tested_examples(conn, tmp_path):
    folder = _write_release(tmp_path / "tldr")
    tldr.commit(conn, tldr.load(folder, "9.9"))
    count = conn.execute("SELECT COUNT(*) FROM examples WHERE dataset_id = 'tldr-9.9'").fetchone()[0]
    again = tldr.commit(conn, tldr.load(folder, "9.9"))
    assert again["counts"]["new"] == 0 and again["counts"]["unchanged"] > 0
    assert conn.execute("SELECT COUNT(*) FROM examples WHERE dataset_id = 'tldr-9.9'").fetchone()[0] == count
    # Változott tldr-oldal: változásként naplózódik, de a Windows 11-en tesztelt példa tesztelt marad.
    (folder / "pages/windows/netsh-wlan.md").write_text(_page("netsh wlan", "Changed.", [("Show", "netsh wlan show")]),
                                                         encoding="utf-8")
    changed = tldr.commit(conn, tldr.load(folder, "9.9"))
    assert changed["counts"]["changed"] == 1
    statuses = {e["review_status"] for e in queries.variant_sheet(conn, "netsh-wlan@windows")["examples"]
                if not e["license"]}
    assert "recheck" not in statuses and "tested" in statuses


def test_tldr_zip_limits_and_errors(conn):
    release = tldr.load_bytes(_zip(), "9.9")
    assert len(release.pages) == 7
    huge = dict(PAGES, **{"pages/common/huge.md": "# huge\n" + "x" * (tldr.MAX_PAGE_BYTES + 1)})
    assert "huge" not in {name for _, _, name in tldr.load_bytes(_zip(huge)).pages}
    with pytest.raises(tldr.TldrError) as error:
        tldr.load_bytes(b"not a zip")
    assert error.value.en == "Not a zip file"
    with pytest.raises(tldr.TldrError):
        tldr.load_bytes(_zip({"pages.hu/common/ls.md": "# ls"}))   # angol oldal nélkül nem kiadás


def test_tldr_api_flow_and_delete(client, conn):
    preview = client.post("/api/v1/imports/tldr/preview?release=9.9", content=_zip(),
                          headers={"Content-Type": "application/zip"})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["label"] == "tldr 9.9" and body["attribution"].endswith("CC BY 4.0")
    committed = client.post(f"/api/v1/imports/{body['import_id']}/commit", content=b"{}").json()
    assert committed["dataset_id"] == "tldr-9.9"
    datasets = {d["id"]: d for d in client.get("/api/v1/datasets").json()}
    assert datasets["tldr-9.9"]["kind"] == "imported"
    assert client.delete("/api/v1/datasets/tldr-9.9").json() == {"ok": True}
    assert conn.execute("SELECT COUNT(*) FROM examples WHERE dataset_id = 'tldr-9.9'").fetchone()[0] == 0
    bad = client.post("/api/v1/imports/tldr/preview", content=b"xx", headers={"Content-Type": "application/zip"})
    assert bad.status_code == 400 and bad.json()["detail_en"] == "Not a zip file"


def test_cli_import_tldr(tmp_path, monkeypatch, capsys):
    from cmddeck import __main__ as cli

    monkeypatch.setenv("CMDDECK_DATA_DIR", str(tmp_path / "adat"))
    folder = _write_release(tmp_path / "tldr-9.9")
    assert cli.main(["import-tldr", str(folder), "--yes"]) == 0
    out = capsys.readouterr().out
    assert "tldr 9.9" in out and "6 angol oldal" in out and "CC BY 4.0" in out


def test_tldr_release_label_keeps_accented_letters(conn):
    assert tldr.load_bytes(_zip(), "próba 1/../x").release == "próba-1-..-x"
    assert tldr.load_bytes(_zip(), "2.3").dataset_id == "tldr-2.3"
