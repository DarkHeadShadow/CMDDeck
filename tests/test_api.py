"""Helyi API: munkamenet és kérésvédelem, adatvégpontok, megjelenítés kiszolgálása."""

import re

import pytest

from conftest import FRONTEND_DIST


# ---------------------------------------------------------------- biztonság


def test_data_requires_session(anonymous):
    assert anonymous.get("/api/v1/health").status_code == 200
    assert anonymous.get("/api/v1/categories").status_code == 401


def test_launch_token_is_single_use(anonymous, sessions):
    token = sessions.new_launch_token()
    first = anonymous.get(f"/launch?token={token}", follow_redirects=False)
    assert first.status_code == 303
    cookie = first.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert anonymous.get(f"/launch?token={token}", follow_redirects=False).status_code == 403


def test_unknown_host_is_refused(client):
    assert client.get("/api/v1/categories", headers={"host": "evil.example"}).status_code == 421


def test_post_requires_csrf_and_same_origin(client):
    body = {"composer_id": "lsblk-columns", "selection": {}}
    assert client.post("/api/v1/compose", json=body).status_code == 200
    assert client.post("/api/v1/compose", json=body, headers={"X-CMDDeck-CSRF": "rossz"}).status_code == 403
    assert client.post("/api/v1/compose", json=body, headers={"Origin": "http://evil.example"}).status_code == 403


def test_second_instance_gets_launch_token_only_with_secret(anonymous, sessions):
    assert anonymous.post("/api/v1/instance/launch-token").status_code == 403
    response = anonymous.post("/api/v1/instance/launch-token",
                              headers={"X-CMDDeck-Instance": sessions.instance_secret})
    assert anonymous.get(f"/launch?token={response.json()['token']}", follow_redirects=False).status_code == 303


def test_shutdown_needs_csrf(client):
    assert client.post("/api/v1/shutdown", headers={"X-CMDDeck-CSRF": ""}).status_code == 403
    assert client.post("/api/v1/shutdown").status_code == 200
    assert client.shutdown_calls == [True]


def test_no_endpoint_runs_commands(client):
    # Az összeállító csak szöveget ad vissza; futtató végpont nincs.
    paths = {route.path for route in client.app.routes}
    assert not any(re.search(r"run|exec|shell", p) for p in paths)


# ---------------------------------------------------------------- adatok


def test_category_tree(client):
    roots = client.get("/api/v1/categories").json()
    assert [r["id"] for r in roots] == ["linux", "windows", "kali-osint", "kali-forensics", "kali-recon", "windows-cmd", "debian", "proxmox", "docker", "git"]
    assert all(child["icon"] and child["name_hu"] for r in roots for child in r["children"])


def test_category_sheet_with_platform_filter(client):
    sheet = client.get("/api/v1/categories/windows-network/sheet").json()
    names = [e["name"] for s in sheet["sections"] for e in s["entries"]]
    assert "ping" in names and "curl.exe" in names
    assert client.get("/api/v1/categories/linux/sheet", params={"platform": "beos"}).status_code == 422
    assert client.get("/api/v1/categories/nincs/sheet").status_code == 404


def test_search_endpoint(client):
    items = client.get("/api/v1/tools", params={"q": "lemezek", "platform": "windows"}).json()["items"]
    assert items[0]["tool_id"] == "get-disk"


def test_lsblk_datasheet(client):
    sheet = client.get("/api/v1/variants/lsblk@linux").json()
    assert sheet["tool"]["name"] == "lsblk"
    assert {"overview", "outputs", "errors"} <= set(sheet["explanations"])
    assert [e["name"] for e in sheet["equivalents"]] == ["Get-Disk"]
    assert [c["id"] for c in sheet["composers"]] == ["lsblk-columns"]
    assert all(s["origin"] == "sample" for s in sheet["sources"])
    assert {"-J", "-o"} <= {o["short_form"] for o in sheet["options"]}


def test_get_disk_datasheet(client):
    sheet = client.get("/api/v1/variants/get-disk@windows").json()
    assert sheet["variant"]["module_name"] == "Storage"
    assert sheet["sources"][0]["status"] == "help_not_updated"
    assert [c["id"] for c in sheet["composers"]] == ["get-disk-fields"]


def test_source_document_and_diff(client):
    sheet = client.get("/api/v1/variants/lsblk@linux").json()
    by_kind = {s["kind"]: s["id"] for s in sheet["sources"]}
    man, helpflag = by_kind["man"], by_kind["program_help"]
    document = client.get(f"/api/v1/sources/{man}").json()
    assert [s["name"] for s in document["sections"]][:2] == ["PREAMBLE", "NAME"]
    diff = client.get(f"/api/v1/sources/{man}/diff/{helpflag}").json()
    assert diff["changed_lines"] > 0


def test_equivalents(client):
    pairs = {(e["linux_name"], e["windows_name"]) for e in client.get("/api/v1/equivalents").json()}
    assert ("lsblk", "Get-Disk") in pairs and ("grep", "Select-String") in pairs


@pytest.mark.parametrize("selection, expected", [
    ({}, "lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE"),
    ({"columns": ["NAME", "SIZE"]}, "lsblk -o NAME,SIZE"),
])
def test_compose_endpoint(client, selection, expected):
    response = client.post("/api/v1/compose", json={"composer_id": "lsblk-columns", "selection": selection})
    assert response.json()["command"] == expected


def test_compose_rejects_invalid(client):
    response = client.post("/api/v1/compose", json={"composer_id": "sc-query", "selection": {"service": "a b"}})
    assert response.status_code == 400
    assert client.post("/api/v1/compose", json={"composer_id": "nincs", "selection": {}}).status_code == 404


# ---------------------------------------------------------------- felület


@pytest.mark.skipif(not (FRONTEND_DIST / "index.html").exists(), reason="A felület nincs lefordítva (npm run build)")
def test_built_frontend_is_served_offline(client):
    response = client.get("/")
    assert response.status_code == 200 and '<div id="root">' in response.text
    assert "default-src 'self'" in response.headers["content-security-policy"]
    # Offline indulás: a lefordított felület semmilyen külső erőforrást nem tölt be.
    for asset in FRONTEND_DIST.joinpath("assets").glob("*.css"):
        assert not re.search(r"url\(\s*['\"]?https?://", asset.read_text(encoding="utf-8"))
    assert not re.search(r'(src|href)="https?://', response.text)
