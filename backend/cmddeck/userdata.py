"""Saját tartalom (M7): saját parancsok, példák, kategóriák, jegyzetek, kedvencek, JSON-mentés és -import.

Elvek:
- A saját tartalom a 'user' adathalmazban és 'user' eredetű sorokban él; a katalógus
  újratöltése, a gyűjtés és a tldr-import soha nem írja felül, és fordítva.
- A saját programok és kategóriák azonosítója 'u-' előtagú (catalog.USER_PREFIX), így
  beépített azonosítóval nem ütközhet; az export–import ezért gépek között is stabil.
- A program a saját parancsot sem futtatja: csak tárolja, megmutatja, kimásolhatóvá teszi.
- Minden bemenetet itt ellenőrzünk (típus, hossz, felsorolt értékek), az API és a CLI
  ugyanezt használja. Hibánál semmi nem változik (egy tranzakció).
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Any

from . import __version__
from .catalog import EFFECTS, FORENSIC, USER_PREFIX, rebuild_search_index
from .db import transaction, utc_now
from .messages import BilingualError

USER_DATASET = "user"
EXPORT_FORMAT = "cmddeck-userdata"
EXPORT_VERSION = 1
MAX_EXPORT_BYTES = 16 * 1024 * 1024
COLORS = ("green", "blue", "purple", "yellow", "red")
SHELLS = {"linux": ("bash",), "windows": ("cmd", "powershell")}
DISTROS = (None, "debian", "ubuntu", "kali")
# Ésszerű felső korlátok: a felület és az export kezelhető maradjon.
LIMITS = {"name": 80, "alias": 40, "aliases": 10, "summary": 500, "overview": 20000, "syntax": 2000,
          "command": 2000, "desc": 1000, "examples": 50, "variants": 6, "note": 20000, "icon": 8,
          "category_name": 60, "categories": 20}
# Saját példa beépített változaton: a katalógus példái után jelenjen meg.
_USER_EXAMPLE_ORD = 2000
_USER_CATEGORY_ORD = 1000


class UserDataError(BilingualError):
    """Érvénytelen saját adat vagy nem módosítható (beépített) elem."""


# ------------------------------------------------------------ ellenőrzés


def _text(data: dict[str, Any], key: str, limit: int, required: bool = False, what: str = "") -> str:
    value = data.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise UserDataError(f"{what or key}: szöveg kell", f"{what or key}: must be text")
    value = value.strip()
    if required and not value:
        raise UserDataError(f"{what or key}: kötelező mező", f"{what or key}: required field")
    if len(value) > limit:
        raise UserDataError(f"{what or key}: legfeljebb {limit} karakter", f"{what or key}: at most {limit} characters")
    return value


def _list(data: dict[str, Any], key: str, limit: int) -> list[Any]:
    value = data.get(key) or []
    if not isinstance(value, list):
        raise UserDataError(f"{key}: lista kell", f"{key}: must be a list")
    if len(value) > limit:
        raise UserDataError(f"{key}: legfeljebb {limit} elem", f"{key}: at most {limit} items")
    return value


def _dict(value: Any, what: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise UserDataError(f"{what}: objektum kell", f"{what}: must be an object")
    return value


def clean_example(raw: Any) -> dict[str, Any]:
    data = _dict(raw, "példa")
    effects = _list(data, "effects", len(EFFECTS))
    unknown = {e for e in effects if e not in EFFECTS}
    if unknown:
        raise UserDataError(f"Ismeretlen hatás: {', '.join(map(str, unknown))}",
                            f"Unknown effect: {', '.join(map(str, unknown))}")
    forensic = data.get("forensic") or None
    if forensic is not None and forensic not in FORENSIC:
        raise UserDataError(f"Ismeretlen forenzikus címke: {forensic}", f"Unknown forensic label: {forensic}")
    return {
        "command": _text(data, "command", LIMITS["command"], True, "parancs"),
        "desc_hu": _text(data, "desc_hu", LIMITS["desc"], False, "leírás"),
        "desc_en": _text(data, "desc_en", LIMITS["desc"], False, "description"),
        # Sorrend megőrzése, ismétlés nélkül.
        "effects": list(dict.fromkeys(effects)),
        "forensic": forensic,
    }


def clean_tool(raw: Any) -> dict[str, Any]:
    """Saját program ellenőrzött, normalizált alakja (mentéshez és exporthoz egyaránt)."""
    data = _dict(raw, "program")
    aliases = [a.strip() for a in _list(data, "aliases", LIMITS["aliases"]) if isinstance(a, str) and a.strip()]
    if any(len(a) > LIMITS["alias"] for a in aliases):
        raise UserDataError(f"Alias: legfeljebb {LIMITS['alias']} karakter", f"Alias: at most {LIMITS['alias']} characters")
    categories = _list(data, "categories", LIMITS["categories"])
    if not all(isinstance(c, str) for c in categories):
        raise UserDataError("Kategória: azonosító kell", "Category: id required")
    variants = []
    seen: set[tuple[str, str | None, str]] = set()
    raw_variants = _list(data, "variants", LIMITS["variants"])
    if not raw_variants:
        raise UserDataError("Legalább egy platform (változat) kell", "At least one platform (variant) is required")
    for raw_variant in raw_variants:
        variant = _dict(raw_variant, "változat")
        os_name = variant.get("os")
        if os_name not in SHELLS:
            raise UserDataError(f"Ismeretlen rendszer: {os_name}", f"Unknown OS: {os_name}")
        shell = variant.get("shell") or SHELLS[os_name][0]
        if shell not in SHELLS[os_name]:
            raise UserDataError(f"{os_name}: érvénytelen shell: {shell}", f"{os_name}: invalid shell: {shell}")
        distro = variant.get("distro") or None
        if distro not in DISTROS or (distro and os_name != "linux"):
            raise UserDataError(f"Érvénytelen disztribúció: {distro}", f"Invalid distribution: {distro}")
        key = (os_name, distro, shell)
        if key in seen:
            raise UserDataError("Ugyanaz a platform kétszer szerepel", "The same platform appears twice")
        seen.add(key)
        variants.append({
            "os": os_name, "distro": distro, "shell": shell,
            "syntax": _text(variant, "syntax", LIMITS["syntax"], False, "szintaxis"),
            "examples": [clean_example(e) for e in _list(variant, "examples", LIMITS["examples"])],
        })
    # Rögzített sorrend: az export–import összevetésnél a sorrend ne számítson eltérésnek.
    variants.sort(key=lambda v: (v["os"], v["distro"] or "", v["shell"]))
    return {
        "name": _text(data, "name", LIMITS["name"], True, "név"),
        "aliases": list(dict.fromkeys(aliases)),
        "summary_hu": _text(data, "summary_hu", LIMITS["summary"], False, "összefoglaló"),
        "summary_en": _text(data, "summary_en", LIMITS["summary"], False, "summary"),
        "overview_hu": _text(data, "overview_hu", LIMITS["overview"], False, "áttekintés"),
        "categories": list(dict.fromkeys(categories)),
        "variants": variants,
    }


def clean_category(raw: Any) -> dict[str, Any]:
    data = _dict(raw, "kategória")
    color = data.get("color") or "green"
    if color not in COLORS:
        raise UserDataError(f"Ismeretlen szín: {color}", f"Unknown colour: {color}")
    name_hu = _text(data, "name_hu", LIMITS["category_name"], True, "név")
    parent = data.get("parent_id") or None
    if parent is not None and not isinstance(parent, str):
        raise UserDataError("Szülőkategória: azonosító kell", "Parent category: id required")
    return {
        "name_hu": name_hu,
        "name_en": _text(data, "name_en", LIMITS["category_name"]) or name_hu,
        "color": color,
        "icon": _text(data, "icon", LIMITS["icon"]) or "📁",
        "parent_id": parent,
    }


# ------------------------------------------------------------ azonosítók


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:40] or "elem"


def _new_id(conn: sqlite3.Connection, table: str, name: str) -> str:
    base = f"{USER_PREFIX}{_slug(name)}"
    candidate, counter = base, 2
    while conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (candidate,)).fetchone():  # noqa: S608 – fix táblanév
        candidate, counter = f"{base}-{counter}", counter + 1
    return candidate


def variant_id(tool_id: str, variant: dict[str, Any]) -> str:
    distro = f"-{variant['distro']}" if variant["distro"] else ""
    return f"{tool_id}--{variant['os']}{distro}-{variant['shell']}"


# ------------------------------------------------------------ kategóriák


def _require_user_category(conn: sqlite3.Connection, category_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
    if not row:
        raise UserDataError("Nincs ilyen kategória", "No such category")
    if row["origin"] != "user":
        raise UserDataError("Beépített kategória nem módosítható", "Built-in categories cannot be changed")
    return row


def _check_parent(conn: sqlite3.Connection, parent_id: str | None, own_id: str | None = None) -> None:
    current = parent_id
    while current:
        if current == own_id:
            raise UserDataError("Egy kategória nem lehet a saját alkategóriája", "A category cannot be its own child")
        row = conn.execute("SELECT parent_id FROM categories WHERE id = ?", (current,)).fetchone()
        if not row:
            raise UserDataError("Ismeretlen szülőkategória", "Unknown parent category")
        current = row["parent_id"]


def _write_category(conn: sqlite3.Connection, category_id: str, data: dict[str, Any], exists: bool) -> None:
    if exists:
        conn.execute("UPDATE categories SET parent_id = ?, name_hu = ?, name_en = ?, color = ?, icon = ?"
                     " WHERE id = ? AND origin = 'user'",
                     (data["parent_id"], data["name_hu"], data["name_en"], data["color"], data["icon"], category_id))
        return
    order = conn.execute("SELECT COALESCE(MAX(ord), 0) FROM categories").fetchone()[0]
    conn.execute("INSERT INTO categories (id, parent_id, name_hu, name_en, color, icon, ord, origin)"
                 " VALUES (?, ?, ?, ?, ?, ?, ?, 'user')",
                 (category_id, data["parent_id"], data["name_hu"], data["name_en"], data["color"], data["icon"],
                  max(order + 1, _USER_CATEGORY_ORD)))


def create_category(conn: sqlite3.Connection, raw: Any) -> str:
    data = clean_category(raw)
    with transaction(conn):
        _check_parent(conn, data["parent_id"])
        category_id = _new_id(conn, "categories", data["name_hu"])
        _write_category(conn, category_id, data, exists=False)
    return category_id


def update_category(conn: sqlite3.Connection, category_id: str, raw: Any) -> None:
    data = clean_category(raw)
    with transaction(conn):
        _require_user_category(conn, category_id)
        _check_parent(conn, data["parent_id"], category_id)
        _write_category(conn, category_id, data, exists=True)
        rebuild_search_index(conn)  # a kategórianév kereshető


def delete_category(conn: sqlite3.Connection, category_id: str) -> None:
    """Saját kategória törlése alkategóriáival együtt; a benne lévő programok megmaradnak."""
    with transaction(conn):
        _require_user_category(conn, category_id)
        conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        rebuild_search_index(conn)


# ------------------------------------------------------------ saját programok


def _require_user_tool(conn: sqlite3.Connection, tool_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM tools WHERE id = ?", (tool_id,)).fetchone()
    if not row:
        raise UserDataError("Nincs ilyen program", "No such tool")
    if row["origin"] != "user":
        raise UserDataError("Beépített program nem szerkeszthető; saját példát vagy jegyzetet adhatsz hozzá",
                            "Built-in tools cannot be edited; add your own example or note instead")
    return row


def _write_tool(conn: sqlite3.Connection, tool_id: str, data: dict[str, Any], updated_at: str) -> None:
    """Saját program teljes cseréje (a változatai és példái újra létrejönnek)."""
    missing = [c for c in data["categories"]
               if not conn.execute("SELECT 1 FROM categories WHERE id = ?", (c,)).fetchone()]
    if missing:
        raise UserDataError(f"Ismeretlen kategória: {', '.join(missing)}", f"Unknown category: {', '.join(missing)}")
    conn.execute(
        "INSERT INTO tools (id, name, aliases_json, summary_hu, summary_en, origin, updated_at)"
        " VALUES (?, ?, ?, ?, ?, 'user', ?) ON CONFLICT(id) DO UPDATE SET name = excluded.name,"
        " aliases_json = excluded.aliases_json, summary_hu = excluded.summary_hu,"
        " summary_en = excluded.summary_en, updated_at = excluded.updated_at",
        (tool_id, data["name"], json.dumps(data["aliases"], ensure_ascii=False), data["summary_hu"],
         data["summary_en"], updated_at))
    # A változatokhoz kötött példák és magyarázatok kaszkádolva törlődnek.
    conn.execute("DELETE FROM variants WHERE tool_id = ?", (tool_id,))
    conn.execute("DELETE FROM tool_categories WHERE tool_id = ?", (tool_id,))
    for order, category_id in enumerate(data["categories"]):
        conn.execute("INSERT INTO tool_categories (tool_id, category_id, ord, origin) VALUES (?, ?, ?, 'user')",
                     (tool_id, category_id, _USER_CATEGORY_ORD + order))
    for variant in data["variants"]:
        vid = variant_id(tool_id, variant)
        conn.execute("INSERT INTO variants (id, tool_id, os, distro, shell, syntax, key_options_json, dataset_id)"
                     " VALUES (?, ?, ?, ?, ?, ?, '[]', ?)",
                     (vid, tool_id, variant["os"], variant["distro"], variant["shell"], variant["syntax"], USER_DATASET))
        for order, example in enumerate(variant["examples"]):
            _insert_example(conn, vid, order, example)
        if data["overview_hu"]:
            conn.execute("INSERT INTO explanations (variant_id, dataset_id, tab, lang, author, review_status, text)"
                         " VALUES (?, ?, 'overview', 'hu', 'saját', 'draft', ?)", (vid, USER_DATASET, data["overview_hu"]))


def _insert_example(conn: sqlite3.Connection, vid: str, order: int, example: dict[str, Any]) -> int:
    cursor = conn.execute(
        "INSERT INTO examples (variant_id, dataset_id, ord, command, desc_hu, desc_en, effects_json, forensic,"
        " review_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'untested')",
        (vid, USER_DATASET, order, example["command"], example["desc_hu"], example["desc_en"],
         json.dumps(example["effects"]), example["forensic"]))
    return int(cursor.lastrowid)


def create_tool(conn: sqlite3.Connection, raw: Any) -> str:
    data = clean_tool(raw)
    with transaction(conn):
        tool_id = _new_id(conn, "tools", data["name"])
        _write_tool(conn, tool_id, data, utc_now())
        rebuild_search_index(conn)
    return tool_id


def update_tool(conn: sqlite3.Connection, tool_id: str, raw: Any) -> None:
    data = clean_tool(raw)
    with transaction(conn):
        _require_user_tool(conn, tool_id)
        _write_tool(conn, tool_id, data, utc_now())
        rebuild_search_index(conn)


def delete_tool(conn: sqlite3.Connection, tool_id: str) -> None:
    with transaction(conn):
        _require_user_tool(conn, tool_id)
        conn.execute("DELETE FROM tools WHERE id = ?", (tool_id,))
        # A rá mutató jegyzetek és a kedvencjelölés is megy (nincs idegen kulcs, ezért kézzel).
        conn.execute("DELETE FROM user_items WHERE ref = ?", (tool_id,))
        rebuild_search_index(conn)


def tool_form(conn: sqlite3.Connection, tool_id: str) -> dict[str, Any]:
    """Saját program a szerkesztő számára, a mentéssel azonos alakban (export is ezt használja)."""
    tool = _require_user_tool(conn, tool_id)
    variants = []
    overview = ""
    for variant in conn.execute("SELECT * FROM variants WHERE tool_id = ? ORDER BY os, distro, shell", (tool_id,)):
        examples = [{"command": e["command"], "desc_hu": e["desc_hu"], "desc_en": e["desc_en"] or "",
                     "effects": json.loads(e["effects_json"]), "forensic": e["forensic"]}
                    for e in conn.execute("SELECT * FROM examples WHERE variant_id = ? AND dataset_id = ? ORDER BY ord",
                                          (variant["id"], USER_DATASET))]
        variants.append({"os": variant["os"], "distro": variant["distro"], "shell": variant["shell"],
                         "syntax": variant["syntax"], "examples": examples})
        row = conn.execute("SELECT text FROM explanations WHERE variant_id = ? AND dataset_id = ? AND tab = 'overview'",
                           (variant["id"], USER_DATASET)).fetchone()
        overview = overview or (row["text"] if row else "")
    return {
        "id": tool["id"], "name": tool["name"], "aliases": json.loads(tool["aliases_json"]),
        "summary_hu": tool["summary_hu"], "summary_en": tool["summary_en"], "overview_hu": overview,
        "categories": [r[0] for r in conn.execute(
            "SELECT category_id FROM tool_categories WHERE tool_id = ? ORDER BY ord", (tool_id,))],
        "variants": variants, "updated_at": tool["updated_at"],
    }


# ------------------------------------------------------------ saját példa és besorolás beépített programhoz


def add_example(conn: sqlite3.Connection, vid: str, raw: Any) -> int:
    example = clean_example(raw)
    with transaction(conn):
        if not conn.execute("SELECT 1 FROM variants WHERE id = ?", (vid,)).fetchone():
            raise UserDataError("Nincs ilyen változat", "No such variant")
        order = conn.execute("SELECT COALESCE(MAX(ord), ?) FROM examples WHERE variant_id = ? AND dataset_id = ?",
                             (_USER_EXAMPLE_ORD - 1, vid, USER_DATASET)).fetchone()[0]
        example_id = _insert_example(conn, vid, max(order + 1, _USER_EXAMPLE_ORD), example)
        rebuild_search_index(conn)
    return example_id


def update_example(conn: sqlite3.Connection, example_id: int, raw: Any) -> None:
    example = clean_example(raw)
    with transaction(conn):
        cursor = conn.execute(
            "UPDATE examples SET command = ?, desc_hu = ?, desc_en = ?, effects_json = ?, forensic = ?"
            " WHERE id = ? AND dataset_id = ?",
            (example["command"], example["desc_hu"], example["desc_en"], json.dumps(example["effects"]),
             example["forensic"], example_id, USER_DATASET))
        if not cursor.rowcount:
            raise UserDataError("Csak saját példa szerkeszthető", "Only your own examples can be edited")
        rebuild_search_index(conn)


def delete_example(conn: sqlite3.Connection, example_id: int) -> None:
    with transaction(conn):
        cursor = conn.execute("DELETE FROM examples WHERE id = ? AND dataset_id = ?", (example_id, USER_DATASET))
        if not cursor.rowcount:
            raise UserDataError("Csak saját példa törölhető", "Only your own examples can be deleted")
        rebuild_search_index(conn)


def set_category_link(conn: sqlite3.Connection, tool_id: str, category_id: str, on: bool) -> None:
    """Beépített (vagy saját) program saját kategóriába sorolása, illetve kivétele onnan."""
    with transaction(conn):
        _require_user_category(conn, category_id)
        if not conn.execute("SELECT 1 FROM tools WHERE id = ?", (tool_id,)).fetchone():
            raise UserDataError("Nincs ilyen program", "No such tool")
        if on:
            conn.execute("INSERT OR IGNORE INTO tool_categories (tool_id, category_id, ord, origin)"
                         " VALUES (?, ?, ?, 'user')", (tool_id, category_id, _USER_CATEGORY_ORD))
        else:
            conn.execute("DELETE FROM tool_categories WHERE tool_id = ? AND category_id = ? AND origin = 'user'",
                         (tool_id, category_id))
        rebuild_search_index(conn)


# ------------------------------------------------------------ jegyzetek és kedvencek


def notes(conn: sqlite3.Connection, tool_id: str) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(
        "SELECT uuid, ref, text, created_at, updated_at FROM user_items WHERE kind = 'note' AND ref = ?"
        " ORDER BY created_at, uuid", (tool_id,))]


def add_note(conn: sqlite3.Connection, tool_id: str, text: Any) -> str:
    body = _text({"text": text}, "text", LIMITS["note"], True, "jegyzet")
    with transaction(conn):
        if not conn.execute("SELECT 1 FROM tools WHERE id = ?", (tool_id,)).fetchone():
            raise UserDataError("Nincs ilyen program", "No such tool")
        note_id = str(uuid.uuid4())
        now = utc_now()
        conn.execute("INSERT INTO user_items (uuid, kind, ref, text, created_at, updated_at)"
                     " VALUES (?, 'note', ?, ?, ?, ?)", (note_id, tool_id, body, now, now))
        rebuild_search_index(conn)
    return note_id


def update_note(conn: sqlite3.Connection, note_id: str, text: Any) -> None:
    body = _text({"text": text}, "text", LIMITS["note"], True, "jegyzet")
    with transaction(conn):
        cursor = conn.execute("UPDATE user_items SET text = ?, updated_at = ? WHERE uuid = ? AND kind = 'note'",
                              (body, utc_now(), note_id))
        if not cursor.rowcount:
            raise UserDataError("Nincs ilyen jegyzet", "No such note")
        rebuild_search_index(conn)


def delete_note(conn: sqlite3.Connection, note_id: str) -> None:
    with transaction(conn):
        cursor = conn.execute("DELETE FROM user_items WHERE uuid = ? AND kind = 'note'", (note_id,))
        if not cursor.rowcount:
            raise UserDataError("Nincs ilyen jegyzet", "No such note")
        rebuild_search_index(conn)


def is_favorite(conn: sqlite3.Connection, tool_id: str) -> bool:
    return conn.execute("SELECT 1 FROM user_items WHERE kind = 'favorite' AND ref = ?", (tool_id,)).fetchone() is not None


def set_favorite(conn: sqlite3.Connection, tool_id: str, on: bool) -> None:
    with transaction(conn):
        if not conn.execute("SELECT 1 FROM tools WHERE id = ?", (tool_id,)).fetchone():
            raise UserDataError("Nincs ilyen program", "No such tool")
        if on:
            now = utc_now()
            conn.execute("INSERT OR IGNORE INTO user_items (uuid, kind, ref, created_at, updated_at)"
                         " VALUES (?, 'favorite', ?, ?, ?)", (str(uuid.uuid4()), tool_id, now, now))
        else:
            conn.execute("DELETE FROM user_items WHERE kind = 'favorite' AND ref = ?", (tool_id,))


def favorite_ids(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT ref FROM user_items u JOIN tools t ON t.id = u.ref WHERE u.kind = 'favorite'"
        " ORDER BY t.name COLLATE NOCASE")]


# ------------------------------------------------------------ JSON-mentés (export) és import


def export(conn: sqlite3.Connection) -> dict[str, Any]:
    """Minden saját tartalom egy verziózott JSON-ban. Eredeti súgószöveget nem tartalmaz,
    gépazonosítót sem; a jegyzetek viszont személyesek lehetnek (a felület figyelmeztet)."""
    return {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "app_version": __version__,
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "categories": [
            {"id": r["id"], "parent_id": r["parent_id"], "name_hu": r["name_hu"], "name_en": r["name_en"],
             "color": r["color"], "icon": r["icon"]}
            for r in conn.execute("SELECT * FROM categories WHERE origin = 'user' ORDER BY ord, id")],
        "tools": [tool_form(conn, r[0]) for r in conn.execute("SELECT id FROM tools WHERE origin = 'user' ORDER BY id")],
        "examples": [
            {"variant_id": r["variant_id"], "command": r["command"], "desc_hu": r["desc_hu"],
             "desc_en": r["desc_en"] or "", "effects": json.loads(r["effects_json"]), "forensic": r["forensic"]}
            for r in conn.execute(
                "SELECT e.* FROM examples e JOIN variants v ON v.id = e.variant_id JOIN tools t ON t.id = v.tool_id"
                " WHERE e.dataset_id = ? AND t.origin = 'builtin' ORDER BY e.variant_id, e.ord", (USER_DATASET,))],
        "category_links": [
            {"tool_id": r[0], "category_id": r[1]} for r in conn.execute(
                "SELECT tc.tool_id, tc.category_id FROM tool_categories tc JOIN tools t ON t.id = tc.tool_id"
                " WHERE tc.origin = 'user' AND t.origin = 'builtin' ORDER BY tc.tool_id, tc.category_id")],
        "notes": [dict(r) for r in conn.execute(
            "SELECT uuid, ref, text, created_at, updated_at FROM user_items WHERE kind = 'note' ORDER BY created_at, uuid")],
        "favorites": favorite_ids(conn),
    }


def parse_export(raw: bytes) -> dict[str, Any]:
    """Importálandó fájl beolvasása és formai ellenőrzése (írás nélkül)."""
    if len(raw) > MAX_EXPORT_BYTES:
        raise UserDataError("A fájl túl nagy", "The file is too large")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise UserDataError(f"Nem érvényes JSON: {error}", f"Not valid JSON: {error}") from error
    if not isinstance(data, dict) or data.get("format") != EXPORT_FORMAT:
        raise UserDataError("Ez nem CMDDeck saját-adat mentés", "This is not a CMDDeck personal-data export")
    if data.get("version") != EXPORT_VERSION:
        raise UserDataError(f"Nem támogatott verzió: {data.get('version')}", f"Unsupported version: {data.get('version')}")
    for key in ("categories", "tools", "examples", "category_links", "notes", "favorites"):
        if not isinstance(data.get(key, []), list):
            raise UserDataError(f"{key}: lista kell", f"{key}: must be a list")
    return data


def _counter() -> dict[str, dict[str, int]]:
    return {key: {"new": 0, "updated": 0, "unchanged": 0, "skipped": 0}
            for key in ("categories", "tools", "examples", "category_links", "notes", "favorites")}


def _apply(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    """Az import tényleges végrehajtása egy már megnyitott tranzakcióban. Az előnézet ugyanezt
    futtatja, majd visszagörgeti, így a kettő eredménye garantáltan egyezik."""
    counts = _counter()
    problems: list[dict[str, Any]] = []

    def skip(section: str, ident: Any, code: str, error: UserDataError | None = None) -> None:
        """Kihagyott elem. A felület a kódot fordítja (invalid, builtin_id, unknown_parent,
        unknown_variant, missing_ref, local_newer, id_conflict); érvénytelennél a részlet kétnyelvű."""
        counts[section]["skipped"] += 1
        if len(problems) < 50:
            problems.append({"section": section, "id": str(ident), "code": code,
                             "detail_hu": error.hu if error else "", "detail_en": error.en if error else ""})

    # Kategóriák: a szülőnek előbb kell léteznie, ezért ismételt menetekben dolgozunk.
    pending = [c for c in data.get("categories", []) if isinstance(c, dict)]
    while pending:
        progressed, rest = False, []
        for item in pending:
            category_id = item.get("id")
            parent = item.get("parent_id")
            if parent and not conn.execute("SELECT 1 FROM categories WHERE id = ?", (parent,)).fetchone():
                rest.append(item)
                continue
            progressed = True
            try:
                if not (isinstance(category_id, str) and category_id.startswith(USER_PREFIX)):
                    raise UserDataError("érvénytelen azonosító", "invalid id")
                clean = clean_category(item)
            except UserDataError as error:
                skip("categories", category_id, "invalid", error)
                continue
            existing = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
            if existing and existing["origin"] != "user":
                skip("categories", category_id, "builtin_id")
                continue
            if existing and all(existing[k] == clean[k] for k in ("parent_id", "name_hu", "name_en", "color", "icon")):
                counts["categories"]["unchanged"] += 1
                continue
            _write_category(conn, category_id, clean, exists=bool(existing))
            counts["categories"]["updated" if existing else "new"] += 1
        if not progressed:
            for item in rest:
                skip("categories", item.get("id"), "unknown_parent")
            break
        pending = rest

    for item in data.get("tools", []):
        tool_id = item.get("id") if isinstance(item, dict) else None
        try:
            if not (isinstance(tool_id, str) and tool_id.startswith(USER_PREFIX)):
                raise UserDataError("érvénytelen azonosító", "invalid id")
            clean = clean_tool(item)
            existing = conn.execute("SELECT origin FROM tools WHERE id = ?", (tool_id,)).fetchone()
            if existing and existing["origin"] != "user":
                skip("tools", tool_id, "builtin_id")
                continue
            if existing and _same_tool(tool_form(conn, tool_id), clean):
                counts["tools"]["unchanged"] += 1
                continue
            conn.execute("SAVEPOINT tool_import")
            try:
                _write_tool(conn, tool_id, clean, item.get("updated_at") or utc_now())
            except BaseException:
                conn.execute("ROLLBACK TO tool_import")
                raise
            finally:
                conn.execute("RELEASE tool_import")
            counts["tools"]["updated" if existing else "new"] += 1
        except UserDataError as error:
            skip("tools", tool_id, "invalid", error)

    for item in data.get("examples", []):
        vid = item.get("variant_id") if isinstance(item, dict) else None
        try:
            clean = clean_example(item)
        except UserDataError as error:
            skip("examples", vid, "invalid", error)
            continue
        if not conn.execute("SELECT 1 FROM variants WHERE id = ?", (vid,)).fetchone():
            skip("examples", vid, "unknown_variant")
            continue
        existing = conn.execute("SELECT * FROM examples WHERE variant_id = ? AND dataset_id = ? AND command = ?",
                                (vid, USER_DATASET, clean["command"])).fetchone()
        if existing:
            same = (existing["desc_hu"], existing["desc_en"] or "", json.loads(existing["effects_json"]),
                    existing["forensic"]) == (clean["desc_hu"], clean["desc_en"], clean["effects"], clean["forensic"])
            if same:
                counts["examples"]["unchanged"] += 1
                continue
            conn.execute("UPDATE examples SET desc_hu = ?, desc_en = ?, effects_json = ?, forensic = ? WHERE id = ?",
                         (clean["desc_hu"], clean["desc_en"], json.dumps(clean["effects"]), clean["forensic"],
                          existing["id"]))
            counts["examples"]["updated"] += 1
            continue
        order = conn.execute("SELECT COALESCE(MAX(ord), ?) FROM examples WHERE variant_id = ? AND dataset_id = ?",
                             (_USER_EXAMPLE_ORD - 1, vid, USER_DATASET)).fetchone()[0]
        _insert_example(conn, vid, max(order + 1, _USER_EXAMPLE_ORD), clean)
        counts["examples"]["new"] += 1

    for item in data.get("category_links", []):
        tool_id = item.get("tool_id") if isinstance(item, dict) else None
        category_id = item.get("category_id") if isinstance(item, dict) else None
        tool = conn.execute("SELECT 1 FROM tools WHERE id = ?", (tool_id,)).fetchone()
        category = conn.execute("SELECT origin FROM categories WHERE id = ?", (category_id,)).fetchone()
        if not tool or not category or category["origin"] != "user":
            skip("category_links", f"{tool_id} → {category_id}", "missing_ref")
            continue
        cursor = conn.execute("INSERT OR IGNORE INTO tool_categories (tool_id, category_id, ord, origin)"
                              " VALUES (?, ?, ?, 'user')", (tool_id, category_id, _USER_CATEGORY_ORD))
        counts["category_links"]["new" if cursor.rowcount else "unchanged"] += 1

    for item in data.get("notes", []):
        note = item if isinstance(item, dict) else {}
        note_id, ref = note.get("uuid"), note.get("ref")
        try:
            uuid.UUID(str(note_id))
            body = _text(note, "text", LIMITS["note"], True, "jegyzet")
        except UserDataError as error:
            skip("notes", note_id, "invalid", error)
            continue
        except ValueError:
            skip("notes", note_id, "invalid", UserDataError("érvénytelen azonosító", "invalid id"))
            continue
        if not conn.execute("SELECT 1 FROM tools WHERE id = ?", (ref,)).fetchone():
            skip("notes", note_id, "missing_ref")
            continue
        existing = conn.execute("SELECT * FROM user_items WHERE uuid = ?", (note_id,)).fetchone()
        updated = str(note.get("updated_at") or utc_now())
        if existing and existing["kind"] != "note":
            skip("notes", note_id, "id_conflict")
        elif not existing:
            conn.execute("INSERT INTO user_items (uuid, kind, ref, text, created_at, updated_at)"
                         " VALUES (?, 'note', ?, ?, ?, ?)", (note_id, ref, body, str(note.get("created_at") or updated), updated))
            counts["notes"]["new"] += 1
        elif existing["text"] == body:
            counts["notes"]["unchanged"] += 1
        elif updated > existing["updated_at"]:
            # Ütközésnél az újabb módosítás nyer; a régebbi importált változat nem írja felül a helyit.
            conn.execute("UPDATE user_items SET text = ?, updated_at = ? WHERE uuid = ?", (body, updated, note_id))
            counts["notes"]["updated"] += 1
        else:
            skip("notes", note_id, "local_newer")

    for tool_id in data.get("favorites", []):
        if not isinstance(tool_id, str) or not conn.execute("SELECT 1 FROM tools WHERE id = ?", (tool_id,)).fetchone():
            skip("favorites", tool_id, "missing_ref")
            continue
        now = utc_now()
        cursor = conn.execute("INSERT OR IGNORE INTO user_items (uuid, kind, ref, created_at, updated_at)"
                              " VALUES (?, 'favorite', ?, ?, ?)", (str(uuid.uuid4()), tool_id, now, now))
        counts["favorites"]["new" if cursor.rowcount else "unchanged"] += 1

    return {"counts": counts, "problems": problems,
            "created_at_utc": data.get("created_at_utc"), "app_version": data.get("app_version")}


def _same_tool(current: dict[str, Any], clean: dict[str, Any]) -> bool:
    return all(current[key] == clean[key] for key in clean)


def preview(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    """Mit tenne az import – a változtatás visszagörgetve, semmi nem marad meg belőle."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        return _apply(conn, data)
    finally:
        conn.execute("ROLLBACK")


def commit(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    with transaction(conn):
        result = _apply(conn, data)
        rebuild_search_index(conn)
    return result


class PendingImport:
    """Előnézett saját-adat import az ImportManagerben (a véglegesítés így megkülönböztethető)."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
