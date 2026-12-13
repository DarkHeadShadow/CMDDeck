"""M9: vezetett folyamatok – katalógus-ellenőrzés és API."""

from __future__ import annotations

import copy
import json
import shutil

import pytest

from cmddeck import catalog, db
from conftest import CATALOG_DIR


def _guides() -> dict:
    return json.loads((CATALOG_DIR / "guides.json").read_text(encoding="utf-8-sig"))


def test_required_guides_exist():
    ids = {g["id"] for g in _guides()["guides"]}
    # terv 11.: nmap, tshark és Windows-hibaelhárítás
    assert {"nmap-own-network", "tshark-capture", "win-network-troubleshoot"} <= ids


def test_every_command_step_is_classified():
    for guide in _guides()["guides"]:
        assert guide["title_en"] and guide["summary_en"]
        for step in guide["steps"]:
            assert step["text_en"]
            if "command" in step:
                assert step["forensic"] in ("no_modify", "may_modify") and step["effects"]


@pytest.mark.parametrize("mutate, message", [
    (lambda g: g["steps"][0].pop("forensic"), "forenzikus"),
    (lambda g: g["steps"][0].update(effects=["boom"]), "hatás"),
    (lambda g: g["steps"][0].update(variant_id="nincs@linux"), "ismeretlen változat"),
    (lambda g: g.update(os="macos"), "ismeretlen rendszer"),
    (lambda g: g.update(category="nincs-ilyen"), "ismeretlen kategória"),
    (lambda g: g.update(steps=[]), "nincs lépése"),
])
def test_invalid_guide_is_rejected_before_writing(tmp_path, mutate, message):
    target = tmp_path / "catalog"
    shutil.copytree(CATALOG_DIR, target)
    data = _guides()
    broken = copy.deepcopy(data["guides"][0])
    mutate(broken)
    data["guides"][0] = broken
    (target / "guides.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    connection = db.connect(tmp_path / "db.sqlite3")
    with pytest.raises(catalog.CatalogError, match=message):
        catalog.load_builtin(connection, target)
    # Ellenőrzési hiba esetén egyetlen rekord sem íródott.
    assert connection.execute("SELECT COUNT(*) FROM tools").fetchone()[0] == 0
    connection.close()


def test_guide_api_list_filter_and_detail(client):
    everything = client.get("/api/v1/guides").json()
    assert len(everything) == len(_guides()["guides"])
    assert all("steps" not in g and g["step_count"] > 0 for g in everything)
    windows = client.get("/api/v1/guides", params={"os": "windows"}).json()
    assert windows and all(g["os"] == "windows" for g in windows)
    detail = client.get("/api/v1/guides/nmap-own-network").json()
    assert detail["steps"][1]["variant_id"] == "nmap@linux"
    missing = client.get("/api/v1/guides/nincs")
    assert missing.status_code == 404 and missing.json()["detail_en"] == "No such guide"


def test_guides_need_session(anonymous):
    assert anonymous.get("/api/v1/guides").status_code == 401
