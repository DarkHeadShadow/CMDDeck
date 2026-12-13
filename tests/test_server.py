"""Szerver mód (közös katalógus Proxmox LXC-n): fiókok, belépés, szerepek, védelmek, parancssor."""

from __future__ import annotations

import io
import json

import pytest
from fastapi.testclient import TestClient

from cmddeck import accounts
from cmddeck.__main__ import load_server_config, main, server_origins
from cmddeck.api import create_app
from cmddeck.security import SESSION_COOKIE, SessionManager
from conftest import CATALOG_DIR, FRONTEND_DIST

ORIGIN = "https://testserver"
PASSWORD = "nagyon-titkos-123"


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return _Clock()


@pytest.fixture
def server(conn, clock):
    accounts.add_user(conn, "olvaso", PASSWORD, "reader")
    accounts.add_user(conn, "szerkeszto", PASSWORD, "editor")
    sessions = SessionManager(allowed_hosts={"testserver"}, allowed_origins={ORIGIN}, clock=clock)
    throttle = accounts.LoginThrottle(clock=clock)
    app = create_app(conn, CATALOG_DIR, FRONTEND_DIST, sessions, server=True, throttle=throttle)
    client = TestClient(app, base_url=ORIGIN)
    client.sessions = sessions  # type: ignore[attr-defined]
    return client


def login(client, username, password=PASSWORD):
    response = client.post("/api/v1/login", json={"username": username, "password": password}, headers={"Origin": ORIGIN})
    if response.status_code == 200:
        client.headers.update({"X-CMDDeck-CSRF": response.json()["csrf_token"], "Origin": ORIGIN})
    return response


# ------------------------------------------------------------------ fiókok


def test_password_hash_is_salted_and_verifiable():
    first, second = accounts.hash_password("jelszo-12345"), accounts.hash_password("jelszo-12345")
    assert first != second and first.startswith("scrypt$") and "jelszo" not in first
    assert accounts.verify_password("jelszo-12345", first)
    assert not accounts.verify_password("jelszo-12346", first)
    assert not accounts.verify_password("x", "hibás-formátum")


@pytest.mark.parametrize("name", ["ab", "Nagy Betű", "-kezd", "a" * 33, "ékezet"])
def test_invalid_usernames(conn, name):
    with pytest.raises(accounts.AccountError):
        accounts.add_user(conn, name, PASSWORD, "reader")


def test_account_rules(conn):
    with pytest.raises(accounts.AccountError, match="legalább"):
        accounts.add_user(conn, "rovid", "123", "reader")
    with pytest.raises(accounts.AccountError):
        accounts.add_user(conn, "szerep", PASSWORD, "admin")
    accounts.add_user(conn, "Anna.K", PASSWORD, "reader")  # kisbetűre alakítva
    with pytest.raises(accounts.AccountError, match="Már van"):
        accounts.add_user(conn, "anna.k", PASSWORD, "editor")
    assert accounts.authenticate(conn, "ANNA.K", PASSWORD).username == "anna.k"
    assert accounts.authenticate(conn, "anna.k", "rossz-jelszo-1") is None
    assert accounts.authenticate(conn, "nincs-ilyen", PASSWORD) is None
    accounts.set_disabled(conn, "anna.k", True)
    assert accounts.authenticate(conn, "anna.k", PASSWORD) is None


def test_throttle_grows_and_resets(clock):
    throttle = accounts.LoginThrottle(clock=clock)
    for _ in range(4):
        throttle.failed("x", "1.2.3.4")
    assert throttle.retry_after("x", "1.2.3.4") == 0
    throttle.failed("x", "1.2.3.4")
    assert throttle.retry_after("x", "1.2.3.4") == 2
    throttle.failed("x", "1.2.3.4")
    assert throttle.retry_after("x", "1.2.3.4") == 4
    assert throttle.retry_after("x", "5.6.7.8") == 0  # más kliens nem érintett
    throttle.succeeded("x", "1.2.3.4")
    assert throttle.retry_after("x", "1.2.3.4") == 0


# ------------------------------------------------------------------ belépés és szerepek


def test_everything_needs_login_except_public(server):
    assert server.get("/api/v1/health").status_code == 200
    session = server.get("/api/v1/session").json()
    assert session == {"csrf_token": "", "mode": "server", "user": None}
    assert server.get("/api/v1/categories").status_code == 401
    assert server.get("/").status_code == 200  # a felület (belépőképernyő) betölthető


def test_login_sets_secure_cookie_and_session(server):
    assert login(server, "olvaso", "rossz-jelszo-9").status_code == 401
    response = login(server, "olvaso")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert response.json()["user"] == {"username": "olvaso", "role": "reader"}
    assert server.get("/api/v1/categories").status_code == 200
    assert server.get("/api/v1/meta").json()["mode"] == "server"


def test_wrong_password_and_unknown_user_look_the_same(server):
    wrong = login(server, "olvaso", "rossz-jelszo-9").json()
    unknown = login(server, "senki", "rossz-jelszo-9").json()
    assert wrong == unknown


def test_login_needs_origin(server):
    response = server.post("/api/v1/login", json={"username": "olvaso", "password": PASSWORD})
    assert response.status_code == 403
    response = server.post("/api/v1/login", json={"username": "olvaso", "password": PASSWORD},
                           headers={"Origin": "https://evil.example"})
    assert response.status_code == 403


def test_reader_can_read_and_compose_but_not_write(server):
    login(server, "olvaso")
    assert server.get("/api/v1/variants/lsblk@linux").status_code == 200
    compose = server.post("/api/v1/compose", json={"composer_id": "lsblk", "selection": {}})
    assert compose.status_code != 403
    denied = server.put("/api/v1/favorites/lsblk", json={"on": True})
    assert denied.status_code == 403 and denied.json()["detail_en"] == "Readers cannot make changes."
    assert server.post("/api/v1/collections", json={"all": True}).status_code == 403


def test_editor_can_write_with_csrf(server):
    login(server, "szerkeszto")
    assert server.put("/api/v1/favorites/lsblk", json={"on": True}).status_code == 200
    no_csrf = server.put("/api/v1/favorites/lsblk", json={"on": False}, headers={"X-CMDDeck-CSRF": "hamis"})
    assert no_csrf.status_code == 403


def test_disable_and_role_change_take_effect_immediately(server, conn):
    login(server, "szerkeszto")
    accounts.set_role(conn, "szerkeszto", "reader")
    assert server.put("/api/v1/favorites/lsblk", json={"on": True}).status_code == 403
    accounts.set_disabled(conn, "szerkeszto", True)
    assert server.get("/api/v1/categories").status_code == 401
    accounts.set_disabled(conn, "szerkeszto", False)
    assert server.get("/api/v1/categories").status_code == 401  # a munkamenet megszűnt, újra be kell lépni


def test_logout_ends_session(server):
    login(server, "olvaso")
    old = server.cookies.get(SESSION_COOKIE)
    assert server.post("/api/v1/logout").json() == {"ok": True}
    server.cookies.set(SESSION_COOKIE, old)
    assert server.get("/api/v1/categories").status_code == 401


def test_idle_session_expires(server, clock):
    login(server, "olvaso")
    clock.now += 12 * 3600 + 1
    assert server.get("/api/v1/categories").status_code == 401


def test_throttled_login_returns_429(server):
    for _ in range(5):
        login(server, "olvaso", "rossz-jelszo-9")
    response = login(server, "olvaso")  # helyes jelszóval is várni kell
    assert response.status_code == 429 and "wait" in response.json()["detail_en"]


@pytest.mark.parametrize("path, method", [("/launch?token=x", "get"), ("/api/v1/instance/launch-token", "post"),
                                          ("/api/v1/instance/shutdown", "post"), ("/api/v1/shutdown", "post")])
def test_local_only_routes_are_blocked(server, path, method):
    login(server, "szerkeszto")
    assert getattr(server, method)(path).status_code == 404


def test_unknown_host_is_rejected(server):
    assert server.get("/api/v1/health", headers={"Host": "evil.example"}).status_code == 421


def test_local_mode_has_no_login(client):
    assert client.post("/api/v1/login", json={"username": "a", "password": "b"}).status_code == 404
    assert client.get("/api/v1/session").json()["mode"] == "local"


# ------------------------------------------------------------------ beállítás és parancssor


def test_server_origins():
    hosts, origins = server_origins(["192.168.1.20", "cmddeck.lan"], 8443)
    assert hosts == {"192.168.1.20:8443", "cmddeck.lan:8443"}
    assert origins == {"https://192.168.1.20:8443", "https://cmddeck.lan:8443"}
    hosts, origins = server_origins(["cmddeck.lan"], 443)
    assert "cmddeck.lan" in hosts and "https://cmddeck.lan" in origins


def test_server_config_requires_tls_files(tmp_path):
    config = tmp_path / "server.json"
    config.write_text(json.dumps({"hostnames": ["x"], "cert": str(tmp_path / "nincs.pem"), "key": "k"}))
    with pytest.raises(SystemExit, match="HTTPS"):
        load_server_config(config)
    config.write_text(json.dumps({"hostnames": []}))
    with pytest.raises(SystemExit, match="hostnames"):
        load_server_config(config)


def test_user_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CMDDECK_DATA_DIR", str(tmp_path / "adat"))
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORD + "\n"))
    assert main(["user", "add", "anna", "--role", "editor", "--password-stdin"]) == 0
    assert main(["user", "role", "anna", "reader"]) == 0
    assert main(["user", "disable", "anna"]) == 0
    capsys.readouterr()
    assert main(["user", "list"]) == 0
    assert "anna" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("rovid\n"))
    assert main(["user", "passwd", "anna", "--password-stdin"]) == 2
    assert main(["user", "delete", "anna"]) == 0
    assert main(["user", "delete", "anna"]) == 2
