"""M10: verziókülönbségek kiemelése és opcionális, csak helyi Ollama-piszkozat."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from cmddeck import catalog, ollama, queries

HELP_V1 = """Usage: demo [options]

Options:
  -a, --all        show all entries
  -o, --output <list>  output format
  -q, --quiet      be quiet
"""
HELP_V2 = """Usage: demo [options]

Options:
  -a, --all        show every entry, including hidden ones
  -o, --output <list>  output format
  -J, --json       JSON output
"""


def _add(conn, dataset, kind, label, text, when, version):
    conn.execute("INSERT OR IGNORE INTO datasets (id, kind, label, created_at) VALUES (?, ?, ?, ?)",
                 (dataset, kind, label, when))
    meta = {"variant_id": "lsblk@linux", "kind": "program_help", "command": "lsblk --help", "status": "ok",
            "collected_at_utc": when, "program_version": version}
    return catalog.insert_source(conn, dataset, meta, text.encode())


@pytest.fixture
def versions(conn):
    old = _add(conn, "imported-old", "imported", "Debian 12", HELP_V1, "2026-01-01T00:00:00+00:00", "2.38")
    new = _add(conn, "collected-new", "collected", "Ubuntu 24.04", HELP_V2, "2026-12-01T00:00:00+00:00", "2.39")
    conn.commit()
    return old, new


# ------------------------------------------------------------------ verziók


def test_version_matrix_marks_added_removed_and_changed(conn, versions):
    old, new = versions
    group = next(g for g in queries.version_matrix(conn, "lsblk@linux")["groups"] if g["kind"] == "program_help")
    assert [c["source_id"] for c in group["columns"]] == [old, new]  # időrend
    assert [c["program_version"] for c in group["columns"]] == ["2.38", "2.39"]
    rows = {r["key"]: r for r in group["rows"]}
    assert rows["--quiet"]["present"] == [True, False] and rows["--quiet"]["differs"]
    assert rows["--json"]["present"] == [False, True] and rows["--json"]["differs"]
    assert rows["--all"]["present"] == [True, True] and rows["--all"]["changed"]
    assert not rows["--output"]["differs"]
    assert group["differing"] == 3


def test_version_matrix_ignores_sample_and_single_sources(conn):
    # Csak próbaadat van: nincs mit összevetni.
    assert queries.version_matrix(conn, "lsblk@linux")["groups"] == []


def test_versions_api(client, versions):
    data = client.get("/api/v1/variants/lsblk@linux/versions").json()
    assert data["groups"][0]["differing"] == 3
    assert client.get("/api/v1/variants/nincs@linux/versions").status_code == 404


# ------------------------------------------------------------------ Ollama: beállítás


def test_ollama_is_off_by_default(conn):
    settings = ollama.load_settings(conn)
    assert settings.enabled is False and settings.url == "http://127.0.0.1:11434"
    with pytest.raises(ollama.OllamaError, match="ki van kapcsolva"):
        ollama.draft(conn, "lsblk@linux", "overview")


@pytest.mark.parametrize("url", ["http://192.168.1.50:11434", "http://example.com", "ftp://127.0.0.1",
                                 "http://user:pw@127.0.0.1:11434", "http://127.0.0.1:11434/api", "http://127.0.0.1:99999"])
def test_only_loopback_ollama_is_accepted(conn, url):
    with pytest.raises(ollama.OllamaError):
        ollama.save_settings(conn, True, url, "m")


@pytest.mark.parametrize("url", ["http://127.0.0.1:11434", "http://localhost:11434/", "http://[::1]:11434"])
def test_loopback_urls_are_saved(conn, url):
    assert ollama.save_settings(conn, True, url, "llama3").url == url.rstrip("/")
    assert ollama.load_settings(conn).enabled


def test_settings_api_rejects_remote(client):
    response = client.put("/api/v1/settings/ollama", json={"enabled": True, "url": "http://10.0.0.5:11434", "model": "x"})
    assert response.status_code == 400 and "this machine" in response.json()["detail_en"]
    assert client.get("/api/v1/settings/ollama").json()["enabled"] is False


# ------------------------------------------------------------------ Ollama: piszkozat egy hamis helyi szerverrel


class _FakeOllama(BaseHTTPRequestHandler):
    prompts: list[dict] = []

    def log_message(self, *_args):  # csendes teszt
        pass

    def _send(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        self._send({"models": [{"name": "qwen3:8b"}, {"name": "llama3.2:3b"}]})

    def do_POST(self):  # noqa: N802
        _FakeOllama.prompts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self._send({"response": "  Az lsblk a blokkeszközöket listázza fa szerkezetben.  "})


@pytest.fixture
def fake_ollama():
    server = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _FakeOllama.prompts = []
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_draft_is_not_stored_until_approved(client, conn, fake_ollama):
    assert client.put("/api/v1/settings/ollama", json={"enabled": True, "url": fake_ollama, "model": ""}).status_code == 200
    assert client.get("/api/v1/ollama/models").json()["models"] == ["llama3.2:3b", "qwen3:8b"]
    assert client.post("/api/v1/variants/lsblk@linux/ai-draft", json={"tab": "overview"}).status_code == 409  # nincs modell
    client.put("/api/v1/settings/ollama", json={"enabled": True, "url": fake_ollama, "model": "qwen3:8b"})
    before = conn.execute("SELECT COUNT(*) FROM explanations").fetchone()[0]

    draft = client.post("/api/v1/variants/lsblk@linux/ai-draft", json={"tab": "overview"}).json()
    assert draft["text"] == "Az lsblk a blokkeszközöket listázza fa szerkezetben." and draft["model"] == "qwen3:8b"
    sent = _FakeOllama.prompts[-1]
    assert sent["model"] == "qwen3:8b" and sent["stream"] is False and "lsblk" in sent["prompt"]
    assert conn.execute("SELECT COUNT(*) FROM explanations").fetchone()[0] == before  # piszkozat: nincs mentve

    approved = client.post("/api/v1/variants/lsblk@linux/ai-approve",
                           json={"tab": "overview", "text": draft["text"] + " Szerkesztve.", "model": draft["model"],
                                 "source_sha256": draft["source_sha256"]}).json()
    sheet = client.get("/api/v1/variants/lsblk@linux").json()
    ai = [e for e in sheet["explanations"]["overview"] if e["author"].startswith("ai:")]
    assert ai == [{"id": approved["id"], "tab": "overview", "author": "ai:qwen3:8b", "review_status": "reviewed",
                   "origin": "user", "text": draft["text"] + " Szerkesztve."}]

    # Katalógus újratöltése után is megmarad (saját adat), majd törölhető.
    catalog.load_builtin(conn, __import__("conftest").CATALOG_DIR)
    assert conn.execute("SELECT COUNT(*) FROM explanations WHERE id = ?", (approved["id"],)).fetchone()[0] == 1
    assert client.delete(f"/api/v1/ai-texts/{approved['id']}").json() == {"ok": True}
    assert client.delete(f"/api/v1/ai-texts/{approved['id']}").status_code == 404


def test_catalog_text_cannot_be_deleted_as_ai(client, conn):
    row = conn.execute("SELECT id FROM explanations WHERE dataset_id = 'catalog' LIMIT 1").fetchone()
    if row:
        assert client.delete(f"/api/v1/ai-texts/{row['id']}").status_code == 404


def test_unreachable_ollama_gives_clear_error(conn):
    ollama.save_settings(conn, True, "http://127.0.0.1:1", "m")
    with pytest.raises(ollama.OllamaError) as error:
        ollama.draft(conn, "lsblk@linux", "overview")
    assert "Is Ollama running" in error.value.en


def test_proxy_environment_is_ignored(conn, fake_ollama, monkeypatch):
    """A rendszerproxy nem téríti el a helyi kérést."""
    monkeypatch.setenv("HTTP_PROXY", "http://203.0.113.1:8080")
    monkeypatch.setenv("http_proxy", "http://203.0.113.1:8080")
    ollama.save_settings(conn, True, fake_ollama, "m")
    assert ollama.list_models(ollama.load_settings(conn)) == ["llama3.2:3b", "qwen3:8b"]
