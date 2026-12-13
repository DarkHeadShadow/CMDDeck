"""Opcionális helyi Ollama-piszkozat (terv 7. és 11. fejezet, M10).

Szabályok:

* Alapból kikapcsolva; a beállítás az adatbázis app_meta táblájában van.
* Csak a saját gépen futó Ollamához kapcsolódhat (127.0.0.1, localhost, ::1): így az
  alkalmazás továbbra sem küld adatot a hálózatra. Rendszerproxyt és átirányítást
  nem követünk, hogy a kérés semmiképp ne kerüljön máshová.
* Az eredmény csak piszkozat: nem tároljuk, amíg a felhasználó kézzel jóvá nem hagyja.
  Jóváhagyáskor a saját ('user') adathalmazba kerül, ``ai:<modell>`` szerzővel, így a
  felületen mindig „AI-piszkozat” jelzéssel látszik.
"""

from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from .db import transaction
from .messages import BilingualError

DEFAULT_URL = "http://127.0.0.1:11434"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
TABS = ("overview", "outputs", "errors")
AUTHOR_PREFIX = "ai:"
SOURCE_CHARS = 12_000        # ennyi karakter megy a modellnek az eredeti súgóból
DRAFT_MAX_CHARS = 8_000      # jóváhagyott szöveg felső határa
LIST_TIMEOUT_S = 3
GENERATE_TIMEOUT_S = 180
_KEYS = {"enabled": "ollama.enabled", "url": "ollama.url", "model": "ollama.model"}


class OllamaError(BilingualError):
    """Kétnyelvű hiba (a felület a választott nyelven mutatja); ``status`` az API-válasz kódja."""

    def __init__(self, hu: str, en: str = "", status: int = 400) -> None:
        super().__init__(hu, en)
        self.status = status


@dataclass
class Settings:
    enabled: bool = False
    url: str = DEFAULT_URL
    model: str = ""

    def public(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "url": self.url, "model": self.model}


# ------------------------------------------------------------------ beállítás


def load_settings(conn: sqlite3.Connection) -> Settings:
    values = dict(conn.execute("SELECT key, value FROM app_meta WHERE key LIKE 'ollama.%'").fetchall())
    return Settings(enabled=values.get(_KEYS["enabled"]) == "1",
                    url=values.get(_KEYS["url"], DEFAULT_URL), model=values.get(_KEYS["model"], ""))


def check_url(url: str) -> str:
    """Csak http(s)://<loopback>[:port] fogadható el, útvonal és hitelesítő adat nélkül."""
    url = url.strip().rstrip("/")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # érvénytelen portnál ValueError
    except ValueError as error:
        raise OllamaError("Érvénytelen cím", "Invalid address") from error
    if parts.scheme not in ("http", "https") or host not in LOOPBACK_HOSTS:
        raise OllamaError("Csak a saját gépen futó Ollama engedélyezett (127.0.0.1, localhost, ::1)",
                          "Only an Ollama running on this machine is allowed (127.0.0.1, localhost, ::1)")
    if parts.username or parts.password or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise OllamaError("A cím csak séma, gép és port lehet", "The address may only be scheme, host and port")
    return url


def save_settings(conn: sqlite3.Connection, enabled: bool, url: str, model: str) -> Settings:
    settings = Settings(enabled=bool(enabled), url=check_url(url or DEFAULT_URL), model=model.strip()[:200])
    with transaction(conn):
        for field, key in _KEYS.items():
            value = getattr(settings, field)
            conn.execute("INSERT INTO app_meta (key, value) VALUES (?, ?)"
                         " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                         (key, ("1" if value else "0") if field == "enabled" else value))
    return settings


# ------------------------------------------------------------------ HTTP


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:  # type: ignore[override]
        return None


# Üres ProxyHandler: a rendszerproxy (HTTP_PROXY stb.) nem érvényes; átirányítást nem követünk.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _call(url: str, path: str, payload: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
    base = check_url(url)
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(base + path, data=data, method="POST" if data else "GET",
                                     headers={"Content-Type": "application/json"})
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return json.loads(response.read(4_000_000).decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise OllamaError(f"Az Ollama hibát jelzett ({error.code})", f"Ollama returned an error ({error.code})") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise OllamaError("Az Ollama nem érhető el ezen a címen. Fut az Ollama?",
                          "Ollama is not reachable at this address. Is Ollama running?") from error
    except ValueError as error:
        raise OllamaError("Érthetetlen válasz az Ollamától", "Unreadable response from Ollama") from error


def list_models(settings: Settings) -> list[str]:
    data = _call(settings.url, "/api/tags", None, LIST_TIMEOUT_S)
    return sorted(m.get("name", "") for m in data.get("models", []) if m.get("name"))


# ------------------------------------------------------------------ piszkozat


_TASKS = {
    "overview": ("Írj 3–6 mondatos, közérthető magyar áttekintést: mire való a program, mikor használjuk, "
                 "és mire kell figyelni (adatvesztés, emelt jog, hálózat)."),
    "outputs": "Írd le magyarul röviden, milyen kimenetet ad a program, és hogyan kell értelmezni a fontosabb mezőket.",
    "errors": "Írd le magyarul röviden a kilépési kódokat és a gyakori hibaüzeneteket, és mit jelentenek.",
}


def build_prompt(conn: sqlite3.Connection, variant_id: str, tab: str) -> tuple[str, str | None]:
    """A modellnek küldött utasítás és a felhasznált forrás SHA-256-ja (változásfigyeléshez)."""
    row = conn.execute(
        "SELECT t.name, t.summary_en, v.os, v.shell, v.syntax_en FROM variants v JOIN tools t ON t.id = v.tool_id"
        " WHERE v.id = ?", (variant_id,)).fetchone()
    if row is None:
        raise OllamaError("Nincs ilyen változat", "No such variant", status=404)
    source = conn.execute(
        "SELECT s.display_text, s.sha256 FROM sources s JOIN datasets d ON d.id = s.dataset_id"
        " WHERE s.variant_id = ? AND s.status IN ('ok', 'help_not_updated', 'incomplete')"
        " ORDER BY d.kind = 'sample', s.collected_at_utc DESC LIMIT 1", (variant_id,)).fetchone()
    original = source["display_text"][:SOURCE_CHARS] if source else "(nincs gyűjtött eredeti súgó)"
    prompt = (
        "Rendszergazdai parancsreferenciához írsz magyar nyelvű szöveget. Csak az alábbi eredeti "
        "dokumentáció alapján dolgozz; ha valami nincs benne, ne találd ki. Parancsot és kapcsolót "
        "ne fordíts le. Csak a kért szöveget add vissza, bevezető és záró mondat nélkül.\n\n"
        f"Program: {row['name']} ({row['os']}, {row['shell']})\n"
        f"Szintaxis: {row['syntax_en'] or ''}\nRövid leírás (angol): {row['summary_en'] or ''}\n\n"
        f"Feladat: {_TASKS[tab]}\n\n--- EREDETI DOKUMENTÁCIÓ ---\n{original}\n--- VÉGE ---\n"
    )
    return prompt, source["sha256"] if source else None


def draft(conn: sqlite3.Connection, variant_id: str, tab: str) -> dict[str, Any]:
    if tab not in TABS:
        raise OllamaError("Ismeretlen fül", "Unknown tab")
    settings = load_settings(conn)
    if not settings.enabled:
        raise OllamaError("Az AI-piszkozat ki van kapcsolva (Beállítások)", "AI drafts are disabled (Settings)", status=409)
    if not settings.model:
        raise OllamaError("Nincs kiválasztott modell (Beállítások)", "No model selected (Settings)", status=409)
    prompt, sha = build_prompt(conn, variant_id, tab)
    data = _call(settings.url, "/api/generate",
                 {"model": settings.model, "prompt": prompt, "stream": False, "options": {"temperature": 0.2}},
                 GENERATE_TIMEOUT_S)
    text = str(data.get("response", "")).strip()
    if not text:
        raise OllamaError("A modell üres választ adott", "The model returned an empty answer")
    return {"variant_id": variant_id, "tab": tab, "model": settings.model, "text": text[:DRAFT_MAX_CHARS],
            "source_sha256": sha}


def approve(conn: sqlite3.Connection, variant_id: str, tab: str, text: str, model: str,
            source_sha256: str | None) -> int:
    """Kézi jóváhagyás: a (szerkesztett) szöveg a saját adatok közé kerül, AI-szerzővel."""
    if tab not in TABS:
        raise OllamaError("Ismeretlen fül", "Unknown tab")
    text = text.strip()
    if not text or len(text) > DRAFT_MAX_CHARS:
        raise OllamaError(f"A szöveg üres vagy hosszabb {DRAFT_MAX_CHARS} karakternél",
                          f"The text is empty or longer than {DRAFT_MAX_CHARS} characters")
    if not conn.execute("SELECT 1 FROM variants WHERE id = ?", (variant_id,)).fetchone():
        raise OllamaError("Nincs ilyen változat", "No such variant", status=404)
    with transaction(conn):
        cursor = conn.execute(
            "INSERT INTO explanations (variant_id, dataset_id, tab, lang, author, review_status, source_sha256, text)"
            " VALUES (?, 'user', ?, 'hu', ?, 'reviewed', ?, ?)",
            (variant_id, tab, AUTHOR_PREFIX + (model.strip()[:200] or "ismeretlen"), source_sha256, text))
    return int(cursor.lastrowid)


def delete_approved(conn: sqlite3.Connection, explanation_id: int) -> None:
    """Csak jóváhagyott AI-szöveg törölhető így (katalógusszöveg nem)."""
    with transaction(conn):
        deleted = conn.execute("DELETE FROM explanations WHERE id = ? AND dataset_id = 'user' AND author LIKE 'ai:%'",
                               (explanation_id,)).rowcount
    if not deleted:
        raise OllamaError("Nincs ilyen AI-szöveg", "No such AI text", status=404)
