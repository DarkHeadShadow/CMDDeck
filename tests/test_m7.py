"""M7: saját parancsok, példák, kategóriák, jegyzetek, kedvencek, JSON-mentés és -import.

Fő elvárások:
- a saját tartalmat a katalógus újratöltése nem írja felül és nem törli;
- beépített elem nem szerkeszthető (csak saját példa, jegyzet, kedvenc, saját kategória adható hozzá);
- az export → import másik (vagy ugyanazon) adatbázisba veszteség nélkül visszaadja a tartalmat,
  ismételt import nem duplikál;
- hibás bemenetnél semmi nem változik.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from cmddeck import __main__ as cli
from cmddeck import bundles, catalog, db, queries, userdata
from conftest import CATALOG_DIR

TOOL = {
    "name": "Saját mentés-szkript",
    "aliases": ["backup.sh", "mentés"],
    "summary_hu": "Napi mentés rsync-kel a NAS-ra",
    "summary_en": "Daily rsync backup to the NAS",
    "overview_hu": "A szkript a /srv mappát tükrözi; csak olvas a forrásból.",
    "categories": [],
    "variants": [
        {"os": "linux", "shell": "bash", "syntax": "backup.sh [--dry-run]",
         "examples": [{"command": "backup.sh --dry-run", "desc_hu": "Próbafuttatás", "desc_en": "Dry run",
                       "effects": ["read"], "forensic": "no_modify"}]},
        {"os": "windows", "shell": "powershell", "syntax": "robocopy C:\\adat \\\\nas\\mentes /MIR",
         "examples": [{"command": "robocopy C:\\adat \\\\nas\\mentes /MIR /L", "desc_hu": "Csak lista",
                       "effects": ["read"]}]},
    ],
}


def _tool(**changes):
    return {**json.loads(json.dumps(TOOL)), **changes}


@pytest.fixture
def mine(conn: sqlite3.Connection) -> dict[str, str]:
    """Egy saját kategória és benne egy saját program."""
    category = userdata.create_category(conn, {"name_hu": "Saját eszközök", "name_en": "My tools", "color": "red", "icon": "🧰"})
    tool = userdata.create_tool(conn, _tool(categories=[category, "linux-files"]))
    return {"category": category, "tool": tool}


# --- saját program -------------------------------------------------------------------

def test_user_tool_appears_in_sheet_search_and_datasheet(conn, mine):
    assert mine["tool"].startswith("u-sajat-mentes-szkript")
    sheet = queries.category_sheet(conn, mine["category"])
    # Saját gyökérkategória vegyes: a kártya mindkét platform változatát ismeri.
    assert sheet["os"] is None
    entry = sheet["sections"][0]["entries"][0]
    assert entry["origin"] == "user" and entry["status"] == "user"
    assert set(entry["platforms"]) == {"linux", "windows"}
    # Beépített Linux-szakaszban is megjelenik (ott csak a Linux-változattal).
    linux_files = queries.category_sheet(conn, "linux-files")
    assert any(e["tool_id"] == mine["tool"] for s in linux_files["sections"] for e in s["entries"])
    # Ékezet nélküli keresés névre, aliasra, leírásra.
    for term in ("mentes-szkript", "backup.sh", "rsync", "NAS"):
        assert mine["tool"] in [e["tool_id"] for e in queries.search(conn, term)], term
    variant = queries.search(conn, "rsync")[0]["variant_id"]
    sheet = queries.variant_sheet(conn, variant)
    assert sheet["tool"]["origin"] == "user"
    assert sheet["explanations"]["overview"][0]["origin"] == "user"
    assert sheet["examples"][0]["origin"] == "user" and sheet["examples"][0]["forensic"] == "no_modify"


def test_user_content_survives_catalog_reload(conn, mine):
    lsblk = "lsblk@linux"
    userdata.add_example(conn, lsblk, {"command": "lsblk -o NAME,SERIAL", "desc_hu": "Sorozatszám"})
    userdata.set_category_link(conn, "lsblk", mine["category"], True)
    note = userdata.add_note(conn, "lsblk", "A USB-lemez itt sdb.")
    userdata.set_favorite(conn, "lsblk", True)
    catalog.load_builtin(conn, CATALOG_DIR)
    catalog.load_builtin(conn, CATALOG_DIR)  # kétszer: idempotens
    assert userdata.tool_form(conn, mine["tool"])["name"] == TOOL["name"]
    assert [e["command"] for e in queries.variant_sheet(conn, lsblk)["examples"] if e["origin"] == "user"] == [
        "lsblk -o NAME,SERIAL"]
    linked = {r[0] for r in conn.execute("SELECT tool_id FROM tool_categories WHERE category_id = ?", (mine["category"],))}
    assert linked == {mine["tool"], "lsblk"}
    assert [n["uuid"] for n in userdata.notes(conn, "lsblk")] == [note]
    assert userdata.favorite_ids(conn) == ["lsblk"]
    # A beépített besorolás és a katalóguspéldák nem duplikálódtak.
    assert conn.execute("SELECT COUNT(*) FROM tool_categories WHERE tool_id = 'lsblk' AND origin = 'builtin'").fetchone()[0] >= 1
    assert conn.execute("SELECT COUNT(*) FROM examples WHERE variant_id = ? AND dataset_id = 'catalog'"
                        " GROUP BY command HAVING COUNT(*) > 1", (lsblk,)).fetchone() is None


def test_update_and_delete_user_tool(conn, mine):
    changed = _tool(name="Mentés v2", categories=[mine["category"]], variants=TOOL["variants"][:1])
    userdata.update_tool(conn, mine["tool"], changed)
    form = userdata.tool_form(conn, mine["tool"])
    assert form["name"] == "Mentés v2" and len(form["variants"]) == 1 and form["categories"] == [mine["category"]]
    assert mine["tool"] not in [e["tool_id"] for s in queries.category_sheet(conn, "linux-files")["sections"]
                                for e in s["entries"]]
    userdata.add_note(conn, mine["tool"], "jegyzet")
    userdata.set_favorite(conn, mine["tool"], True)
    userdata.delete_tool(conn, mine["tool"])
    assert not conn.execute("SELECT 1 FROM tools WHERE id = ?", (mine["tool"],)).fetchone()
    assert not conn.execute("SELECT 1 FROM user_items WHERE ref = ?", (mine["tool"],)).fetchone()
    assert queries.search(conn, "rsync") == []


def test_builtin_items_are_protected(conn):
    with pytest.raises(userdata.UserDataError):
        userdata.update_tool(conn, "lsblk", _tool())
    with pytest.raises(userdata.UserDataError):
        userdata.delete_tool(conn, "lsblk")
    with pytest.raises(userdata.UserDataError):
        userdata.update_category(conn, "linux", {"name_hu": "x"})
    with pytest.raises(userdata.UserDataError):
        userdata.delete_category(conn, "linux")
    catalog_example = conn.execute("SELECT id FROM examples WHERE dataset_id = 'catalog' LIMIT 1").fetchone()[0]
    with pytest.raises(userdata.UserDataError):
        userdata.delete_example(conn, catalog_example)
    with pytest.raises(userdata.UserDataError):
        userdata.update_example(conn, catalog_example, {"command": "x"})
    # Beépített kategóriába saját besorolás sem tehető (az a katalógusé).
    with pytest.raises(userdata.UserDataError):
        userdata.set_category_link(conn, "lsblk", "linux-files", True)


@pytest.mark.parametrize("bad", [
    {"name": ""},
    {"name": "x" * 81},
    {"variants": []},
    {"variants": [{"os": "macos", "shell": "zsh"}]},
    {"variants": [{"os": "linux", "shell": "powershell"}]},
    {"variants": [{"os": "windows", "shell": "cmd", "distro": "kali"}]},
    {"variants": [{"os": "linux"}, {"os": "linux", "shell": "bash"}]},
    {"variants": [{"os": "linux", "examples": [{"command": ""}]}]},
    {"variants": [{"os": "linux", "examples": [{"command": "x", "effects": ["robban"]}]}]},
    {"variants": [{"os": "linux", "examples": [{"command": "x", "forensic": "talan"}]}]},
    {"categories": ["nincs-ilyen"]},
    {"aliases": "nem lista"},
])
def test_invalid_tool_changes_nothing(conn, bad):
    tools_before = conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
    with pytest.raises(userdata.UserDataError):
        userdata.create_tool(conn, _tool(**bad))
    assert conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0] == tools_before


def test_same_name_gets_unique_id(conn):
    first = userdata.create_tool(conn, _tool())
    second = userdata.create_tool(conn, _tool())
    assert first != second and second.startswith(first)


# --- kategóriák, jegyzetek, kedvencek ------------------------------------------------------

def test_user_categories_tree_and_cycle_guard(conn, mine):
    child = userdata.create_category(conn, {"name_hu": "Hálózat", "parent_id": mine["category"]})
    tree = {c["id"]: c for c in queries.category_tree(conn)}
    assert tree[mine["category"]]["origin"] == "user"
    assert [c["id"] for c in tree[mine["category"]]["children"]] == [child]
    with pytest.raises(userdata.UserDataError):
        userdata.update_category(conn, mine["category"], {"name_hu": "x", "parent_id": child})
    # Beépített gyökér alá is tehető saját alkategória; ott a gyökér rendszere érvényes.
    under_windows = userdata.create_category(conn, {"name_hu": "Saját Windows", "parent_id": "windows"})
    assert queries.category_sheet(conn, under_windows)["os"] == "windows"
    userdata.delete_category(conn, mine["category"])
    assert not conn.execute("SELECT 1 FROM categories WHERE id IN (?, ?)", (mine["category"], child)).fetchone()
    # A program megmarad, csak a besorolása szűnik meg.
    assert conn.execute("SELECT 1 FROM tools WHERE id = ?", (mine["tool"],)).fetchone()


def test_notes_are_searchable_and_editable(conn):
    note = userdata.add_note(conn, "lsblk", "A külső lemez sorozatszáma: WD-XYZ123")
    assert "lsblk" in [e["tool_id"] for e in queries.search(conn, "WD-XYZ123")]
    assert queries.variant_sheet(conn, "lsblk@linux")["notes"][0]["text"].startswith("A külső")
    userdata.update_note(conn, note, "új szöveg")
    assert queries.search(conn, "WD-XYZ123") == []
    userdata.delete_note(conn, note)
    assert userdata.notes(conn, "lsblk") == []
    with pytest.raises(userdata.UserDataError):
        userdata.add_note(conn, "lsblk", "   ")
    with pytest.raises(userdata.UserDataError):
        userdata.add_note(conn, "nincs-ilyen", "x")


def test_favorites(conn):
    userdata.set_favorite(conn, "lsblk", True)
    userdata.set_favorite(conn, "lsblk", True)  # ismételten sem duplikál
    userdata.set_favorite(conn, "get-disk", True)
    assert [e["tool_id"] for e in queries.favorites(conn)] == ["get-disk", "lsblk"]
    assert [e["tool_id"] for e in queries.favorites(conn, "windows")] == ["get-disk"]
    assert queries.search(conn, "lsblk")[0]["favorite"] is True
    userdata.set_favorite(conn, "lsblk", False)
    assert [e["tool_id"] for e in queries.favorites(conn)] == ["get-disk"]


# --- export és import ---------------------------------------------------------------------------

def _fill(conn, mine) -> None:
    userdata.add_example(conn, "lsblk@linux", {"command": "lsblk -o NAME,SERIAL", "desc_hu": "Sorozatszám",
                                               "effects": ["read"], "forensic": "no_modify"})
    userdata.set_category_link(conn, "lsblk", mine["category"], True)
    userdata.add_note(conn, "lsblk", "lsblk-jegyzet")
    userdata.add_note(conn, mine["tool"], "saját-jegyzet")
    userdata.set_favorite(conn, mine["tool"], True)


def _fresh(tmp_path: Path, name: str) -> sqlite3.Connection:
    other = db.connect(tmp_path / f"{name}.sqlite3")
    catalog.load_builtin(other, CATALOG_DIR)
    return other


def test_export_import_roundtrip_into_fresh_database(conn, mine, tmp_path):
    _fill(conn, mine)
    exported = userdata.export(conn)
    assert exported["format"] == "cmddeck-userdata" and len(exported["tools"]) == 1
    other = _fresh(tmp_path, "masik gep é")
    raw = json.dumps(exported, ensure_ascii=False).encode()
    data = userdata.parse_export(raw)
    preview = userdata.preview(other, data)
    assert preview["counts"]["tools"]["new"] == 1 and preview["problems"] == []
    assert not other.execute("SELECT 1 FROM tools WHERE origin = 'user'").fetchone()  # az előnézet nem ír
    userdata.commit(other, data)
    again = userdata.export(other)
    for key in ("categories", "tools", "examples", "category_links", "notes", "favorites"):
        assert again[key] == exported[key], key
    assert mine["tool"] in [e["tool_id"] for e in queries.search(other, "rsync")]
    # Ismételt import: minden változatlan, semmi nem duplikálódik.
    second = userdata.commit(other, data)
    assert all(c["new"] == 0 and c["updated"] == 0 for c in second["counts"].values()), second["counts"]


def test_import_merge_rules(conn, mine, tmp_path):
    _fill(conn, mine)
    data = userdata.export(conn)
    note = next(n for n in data["notes"] if n["ref"] == "lsblk")
    # Helyben újabb jegyzet: a régebbi importált változat nem írja felül.
    userdata.update_note(conn, note["uuid"], "helyben javítva")
    result = userdata.commit(conn, data)
    assert result["counts"]["notes"]["skipped"] == 1
    assert {p["code"] for p in result["problems"]} == {"local_newer"}
    assert userdata.notes(conn, "lsblk")[0]["text"] == "helyben javítva"
    # Hiányzó hivatkozások és beépített azonosítók: kihagyás, nem hiba.
    data["notes"].append({"uuid": "6a1f8a54-6f43-4a6e-9c39-1d2a7c9c0b11", "ref": "nincs-ilyen", "text": "x"})
    data["examples"].append({"variant_id": "nincs-ilyen", "command": "x"})
    data["tools"].append({**_tool(), "id": "lsblk"})
    data["categories"].append({"id": "linux", "name_hu": "x"})
    data["favorites"].append("nincs-ilyen")
    codes = {(p["section"], p["code"]) for p in userdata.preview(conn, data)["problems"]}
    assert {("notes", "missing_ref"), ("examples", "unknown_variant"), ("tools", "invalid"),
            ("categories", "invalid"), ("favorites", "missing_ref")} <= codes
    assert conn.execute("SELECT origin FROM tools WHERE id = 'lsblk'").fetchone()[0] == "builtin"


def test_import_invalid_tool_is_skipped_rest_imported(conn, tmp_path):
    other = _fresh(tmp_path, "b")
    data = {"format": "cmddeck-userdata", "version": 1,
            "tools": [{**_tool(name=""), "id": "u-rossz"}, {**_tool(), "id": "u-jo"}],
            "categories": [{"id": "u-gyerek", "parent_id": "u-szulo", "name_hu": "Gyerek"},
                           {"id": "u-szulo", "name_hu": "Szülő"}]}
    result = userdata.commit(other, data)
    assert result["counts"]["tools"] == {"new": 1, "updated": 0, "unchanged": 0, "skipped": 1}
    # A szülő később szerepel a listában, mégis mindkettő bekerül.
    assert result["counts"]["categories"]["new"] == 2
    detail = next(p for p in result["problems"] if p["id"] == "u-rossz")
    assert detail["detail_hu"] and detail["detail_en"] and detail["detail_hu"] != detail["detail_en"]


@pytest.mark.parametrize("raw", [b"nem json", b"[]", b'{"format": "mas"}',
                                 b'{"format": "cmddeck-userdata", "version": 99}',
                                 b'{"format": "cmddeck-userdata", "version": 1, "tools": {}}'])
def test_parse_export_rejects(raw):
    with pytest.raises(userdata.UserDataError):
        userdata.parse_export(raw)


def test_imported_dataset_delete_still_cascades_after_rebuild(conn):
    # A 0006 újraépítette a datasets táblát: a rá mutató idegen kulcsoknak továbbra is működniük kell.
    conn.execute("INSERT INTO datasets (id, kind, label, created_at) VALUES ('imp', 'imported', 'x', 'now')")
    conn.execute("INSERT INTO sources (variant_id, dataset_id, kind, command, status, lang, encoding, sha256, raw, display_text,"
                 " collected_at_utc) SELECT 'lsblk@linux', 'imp', kind, command, status, lang, encoding, sha256, raw, display_text,"
                 " collected_at_utc FROM sources LIMIT 1")
    assert bundles.delete_imported(conn, "imp")
    assert not conn.execute("SELECT 1 FROM sources WHERE dataset_id = 'imp'").fetchone()
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


# --- API és CLI ------------------------------------------------------------------------------------

def test_api_user_flow(client):
    category = client.post("/api/v1/user/categories", json={"name_hu": "API kategória"}).json()["id"]
    created = client.post("/api/v1/user/tools", json=_tool(categories=[category])).json()
    assert created["variant_id"].startswith(created["id"])
    assert client.get(f"/api/v1/variants/{created['variant_id']}").json()["tool"]["origin"] == "user"
    assert client.put(f"/api/v1/favorites/{created['id']}", json={"on": True}).status_code == 200
    assert [e["tool_id"] for e in client.get("/api/v1/favorites").json()["items"]] == [created["id"]]
    note = client.post(f"/api/v1/tools/{created['id']}/notes", json={"text": "API-jegyzet"}).json()["uuid"]
    assert client.put(f"/api/v1/notes/{note}", json={"text": "módosítva"}).status_code == 200
    example = client.post("/api/v1/variants/lsblk@linux/examples", json={"command": "lsblk -d"}).json()["id"]
    assert client.put(f"/api/v1/examples/{example}", json={"command": "lsblk -dn"}).status_code == 200
    exported = client.get("/api/v1/user/export")
    assert "attachment" in exported.headers["content-disposition"]
    preview = client.post("/api/v1/user/import/preview", content=exported.content).json()
    assert preview["counts"]["tools"]["unchanged"] == 1
    assert client.post(f"/api/v1/imports/{preview['import_id']}/commit", json={}).status_code == 200
    # Hibák kétnyelvűen, 400-zal; beépített elem védett.
    bad = client.put("/api/v1/user/tools/lsblk", json=_tool())
    assert bad.status_code == 400 and bad.json()["detail_en"]
    assert client.delete("/api/v1/user/categories/linux").status_code == 400
    assert client.post("/api/v1/user/import/preview", content=b"nem json").status_code == 400
    assert client.delete(f"/api/v1/examples/{example}").status_code == 200
    assert client.delete(f"/api/v1/notes/{note}").status_code == 200
    assert client.delete(f"/api/v1/user/tools/{created['id']}").status_code == 200
    assert client.delete(f"/api/v1/user/categories/{category}").status_code == 200


def test_api_user_writes_need_csrf(client):
    response = client.post("/api/v1/user/categories", json={"name_hu": "x"}, headers={"X-CMDDeck-CSRF": "rossz"})
    assert response.status_code == 403


def test_cli_export_import(tmp_path, monkeypatch, capsys):
    first, second = tmp_path / "Első gép", tmp_path / "Második gép"
    monkeypatch.setenv("CMDDECK_DATA_DIR", str(first))
    first.mkdir()
    conn = db.connect(first / "cmddeck.sqlite3")
    catalog.load_builtin(conn, CATALOG_DIR)
    userdata.create_tool(conn, _tool())
    conn.close()
    out = tmp_path / "saját mentés.json"
    assert cli.main(["export-user", "--out", str(out)]) == 0
    assert cli.main(["export-user", "--out", str(out)]) == 2  # nem írja felül
    monkeypatch.setenv("CMDDECK_DATA_DIR", str(second))
    assert cli.main(["import-user", str(out), "--yes"]) == 0
    conn = db.connect(second / "cmddeck.sqlite3")
    assert conn.execute("SELECT COUNT(*) FROM tools WHERE origin = 'user'").fetchone()[0] == 1
    conn.close()
    bad = tmp_path / "rossz.json"
    bad.write_text("{}", encoding="utf-8")
    assert cli.main(["import-user", str(bad), "--yes"]) == 2
