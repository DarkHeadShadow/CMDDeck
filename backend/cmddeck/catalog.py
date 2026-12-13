"""A beépített katalógus és a próbaadat betöltése az adatbázisba.

Bemenetek (catalog/ mappa), mind verziózott JSON:

* categories.json      – kategóriafa (rendszer → kategória/szakasz)
* tools/*.json         – programok, változatok, kiemelt kapcsolók, példák, magyar szöveg
* equivalents.json     – Windows–Linux megfeleltetés
* composers.json       – összeállító-definíciók (ezeket az API olvassa, itt csak ellenőrizzük)
* guides.json          – vezetett folyamatok (M9; az API olvassa, itt csak ellenőrizzük)
* sample/sources.json  – próbaadat: saját írású, rövidített súgóminták

Adatelkülönítés: a katalógus tartalma a 'catalog', a próbaforrások a 'sample'
adathalmazba kerülnek. A gépi gyűjtés (M2) és az import (M4) saját adathalmazt kap,
ezért a katalógus újratöltése azokat sosem írja felül.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import parsing
from .db import transaction, utc_now

SCHEMA_VERSION = 1
MAX_SOURCE_BYTES = 2 * 1024 * 1024  # terv 6.2/4: forrásonként legfeljebb 2 MiB
CATALOG_DATASET = "catalog"
SAMPLE_DATASET = "sample"
EFFECTS = {"read", "file_write", "state_change", "network_send", "elevated", "data_loss", "sensitive"}
# Forenzikus címke: a vizsgált adatot (bemenet, eszköz, képfájl, élő rendszer) a parancs
# nem változtatja / változtathatja. A kimenet külön célhelyre írása nem számít módosításnak.
FORENSIC = {"no_modify", "may_modify"}
# A saját (felhasználói) programok és kategóriák azonosítójának előtagja; a katalógus nem használhatja.
USER_PREFIX = "u-"


class CatalogError(ValueError):
    """Érvénytelen katalógus. A betöltés ilyenkor semmit sem módosít."""


@dataclass
class LoadReport:
    categories: int = 0
    tools: int = 0
    variants: int = 0
    sources_added: int = 0
    sources_unchanged: int = 0
    sources_reparsed: int = 0


def load_builtin(conn: sqlite3.Connection, catalog_dir: Path) -> LoadReport:
    """A teljes beépített katalógus és próbaadat betöltése egyetlen tranzakcióban.

    Hibakezelés: előbb minden fájlt beolvasunk és szerkezetileg ellenőrzünk, csak
    utána írunk. Írás közbeni hiba (pl. CHECK-megkötés) esetén a tranzakció
    visszagörgetődik, így hibás katalógus után egyetlen korábbi rekord sem változik.
    Az újratöltés idempotens: azonos tartalom nem duplikálódik.
    """
    categories = _read_versioned(catalog_dir / "categories.json")["categories"]
    tools = [tool for path in sorted((catalog_dir / "tools").glob("*.json"))
             for tool in _read_versioned(path)["tools"]]
    equivalents = _read_versioned(catalog_dir / "equivalents.json")["equivalents"]
    composers = _read_versioned(catalog_dir / "composers.json")["composers"]
    sample_dir = catalog_dir / "sample"
    samples = _read_versioned(sample_dir / "sources.json")["sources"]
    _validate(categories, tools, equivalents, composers)
    _validate_guides(_read_guides(catalog_dir), categories, tools)

    report = LoadReport()
    try:
        with transaction(conn):
            _ensure_dataset(conn, CATALOG_DATASET, "catalog", "Beépített katalógus")
            _ensure_dataset(conn, SAMPLE_DATASET, "sample", "Próbaadat (saját írású minták)")
            for order, category in enumerate(categories):
                _upsert_category(conn, category, order)
                report.categories += 1
            # Csak a beépített besorolásokat töröljük; a felhasználóét (origin = user) nem.
            conn.execute("DELETE FROM tool_categories WHERE origin = 'builtin'")
            # A sheeten a bejegyzések a katalógusfájl sorrendjében jelennek meg.
            for order, tool in enumerate(tools):
                _upsert_tool(conn, tool, order)
                report.tools += 1
                for variant in tool["variants"]:
                    _upsert_variant(conn, tool["id"], variant)
                    _replace_catalog_texts(conn, variant)
                    report.variants += 1
            conn.execute("DELETE FROM equivalents")
            for pair in equivalents:
                conn.execute(
                    "INSERT INTO equivalents (linux_variant_id, windows_variant_id, note_hu, note_en)"
                    " VALUES (?, ?, ?, ?)",
                    (pair["linux"], pair["windows"], pair.get("note_hu", ""), pair.get("note_en", "")),
                )
            for sample in samples:
                raw = _read_limited(_inside(sample_dir, sample["file"]))
                added = insert_source(conn, SAMPLE_DATASET, sample, raw) is not None
                report.sources_added += added
                report.sources_unchanged += not added
            report.sources_reparsed = reparse_sources(conn)
            rebuild_search_index(conn)
    except sqlite3.IntegrityError as error:
        raise CatalogError(f"Érvénytelen katalógusrekord: {error}") from error
    return report


def load_composers(catalog_dir: Path) -> dict[str, dict[str, Any]]:
    """Az összeállító-definíciók azonosító szerint (az API ezt tartja memóriában)."""
    composers = _read_versioned(catalog_dir / "composers.json")["composers"]
    return {c["id"]: c for c in composers}


# ------------------------------------------------------------------ írás


def _ensure_dataset(conn: sqlite3.Connection, dataset_id: str, kind: str, label: str) -> None:
    conn.execute(
        "INSERT INTO datasets (id, kind, label, created_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(id) DO UPDATE SET label = excluded.label",
        (dataset_id, kind, label, utc_now()),
    )


def _upsert_category(conn: sqlite3.Connection, category: dict[str, Any], order: int) -> None:
    conn.execute(
        "INSERT INTO categories (id, parent_id, name_hu, name_en, color, icon, ord, origin, warning_hu, warning_en)"
        " VALUES (:id, :parent, :name_hu, :name_en, :color, :icon, :ord, 'builtin', :warning_hu, :warning_en)"
        " ON CONFLICT(id) DO UPDATE SET parent_id = excluded.parent_id, name_hu = excluded.name_hu,"
        " name_en = excluded.name_en, color = excluded.color, icon = excluded.icon, ord = excluded.ord,"
        " warning_hu = excluded.warning_hu, warning_en = excluded.warning_en",
        {**category, "parent": category.get("parent"), "ord": order,
         "warning_hu": category.get("warning_hu"), "warning_en": category.get("warning_en")},
    )


def _upsert_tool(conn: sqlite3.Connection, tool: dict[str, Any], order: int) -> None:
    conn.execute(
        "INSERT INTO tools (id, name, aliases_json, summary_hu, summary_en)"
        " VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET name = excluded.name,"
        " aliases_json = excluded.aliases_json, summary_hu = excluded.summary_hu,"
        " summary_en = excluded.summary_en",
        (tool["id"], tool["name"], json.dumps(tool.get("aliases", []), ensure_ascii=False),
         tool["summary_hu"], tool.get("summary_en", "")),
    )
    for category_id in tool["categories"]:
        conn.execute(
            "INSERT OR IGNORE INTO tool_categories (tool_id, category_id, ord) VALUES (?, ?, ?)",
            (tool["id"], category_id, order),
        )


def _upsert_variant(conn: sqlite3.Connection, tool_id: str, variant: dict[str, Any]) -> None:
    # Upsert, nem törlés+beszúrás: a változatra a gyűjtött és importált források
    # is hivatkoznak, törléskor az ON DELETE CASCADE azokat is elvinné.
    conn.execute(
        "INSERT INTO variants (id, tool_id, os, distro, shell, subcommand, package, program_version,"
        " module_name, module_version, syntax, syntax_en, key_options_json, dataset_id)"
        " VALUES (:id, :tool_id, :os, :distro, :shell, :subcommand, :package, :program_version,"
        " :module_name, :module_version, :syntax, :syntax_en, :key_options, :dataset)"
        " ON CONFLICT(id) DO UPDATE SET os = excluded.os, distro = excluded.distro,"
        " shell = excluded.shell, subcommand = excluded.subcommand, package = excluded.package,"
        " program_version = excluded.program_version, module_name = excluded.module_name,"
        " module_version = excluded.module_version, syntax = excluded.syntax, syntax_en = excluded.syntax_en,"
        " key_options_json = excluded.key_options_json",
        {
            "id": variant["id"], "tool_id": tool_id, "os": variant["os"],
            "distro": variant.get("distro"), "shell": variant["shell"],
            "subcommand": variant.get("subcommand"), "package": variant.get("package"),
            "program_version": variant.get("program_version"),
            "module_name": variant.get("module_name"), "module_version": variant.get("module_version"),
            "syntax": variant["syntax"],
            # Angol szintaxis: a magyar helyőrzők (pl. [kapcsolók]) angolul; ha nincs, azonos.
            "syntax_en": variant.get("syntax_en", ""),
            "key_options": json.dumps(variant.get("key_options", []), ensure_ascii=False),
            "dataset": CATALOG_DATASET,
        },
    )


def _replace_catalog_texts(conn: sqlite3.Connection, variant: dict[str, Any]) -> None:
    """A katalógus saját magyarázatait és példáit cseréli. Csak a 'catalog'
    adathalmaz sorait törli: más adathalmaz (pl. saját jegyzet) érintetlen marad."""
    key = (variant["id"], CATALOG_DATASET)
    conn.execute("DELETE FROM explanations WHERE variant_id = ? AND dataset_id = ?", key)
    conn.execute("DELETE FROM examples WHERE variant_id = ? AND dataset_id = ?", key)
    for tab, text in variant.get("explanations", {}).items():
        conn.execute(
            "INSERT INTO explanations (variant_id, dataset_id, tab, lang, author, review_status, text)"
            " VALUES (?, ?, ?, 'hu', ?, 'draft', ?)",
            (*key, tab, "CMDDeck katalógus", text),
        )
    for order, example in enumerate(variant.get("examples", [])):
        # 'tested': a katalógus rögzíti, hol és mikor próbáltuk ki (terv 3.3: Windows 11-en
        # egyenként kipróbálva). Enélkül a példa „Nem tesztelt”.
        tested = example.get("tested_hu")
        conn.execute(
            "INSERT INTO examples (variant_id, dataset_id, ord, command, desc_hu, desc_en, expected_hu,"
            " expected_en, effects_json, forensic, review_status, tested_note_hu, tested_note_en)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*key, order, example["command"], example["hu"], example.get("en", ""),
             example.get("expected_hu", ""), example.get("expected_en", ""),
             json.dumps(example.get("effects", ["read"])), example.get("forensic"),
             "tested" if tested else "untested", tested, example.get("tested_en")),
        )


def insert_source(conn: sqlite3.Connection, dataset_id: str, meta: dict[str, Any], raw: bytes) -> int | None:
    """Forrás mentése szakaszokkal és kapcsolókkal. Az új sor azonosítója, vagy None.

    Azonos (változat, adathalmaz, típus, futtatókörnyezet, SHA-256) esetén nem
    duplikálunk és nem írunk felül: a korábbi érvényes változat megmarad.
    """
    text, encoding = parsing.decode(raw, meta.get("encoding"))
    display = parsing.display_copy(text) if raw else ""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO sources (variant_id, dataset_id, kind, command, status, runtime, lang,"
        " encoding, sha256, raw, display_text, program_path, program_sha256, collected_at_utc, license,"
        " collector_id, program_version, exit_code)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (meta["variant_id"], dataset_id, meta["kind"], meta["command"], meta["status"],
         meta.get("runtime", ""), meta.get("lang", "en"), encoding, hashlib.sha256(raw).hexdigest(),
         raw, display, meta.get("program_path"), meta.get("program_sha256"),
         meta.get("collected_at_utc") or utc_now(), meta.get("license", "unknown"),
         meta.get("collector_id"), meta.get("program_version"), meta.get("exit_code")),
    )
    if cursor.rowcount == 0:
        return None
    source_id = cursor.lastrowid
    _derive_structure(conn, source_id, display, meta["kind"])
    return source_id


def _derive_structure(conn: sqlite3.Connection, source_id: int, display: str, kind: str) -> None:
    """Szakaszok és kapcsolók előállítása a megjelenítési másolatból (újraépíthető adat)."""
    for section in parsing.split_sections(display, kind):
        conn.execute(
            "INSERT INTO sections (source_id, name, ord, start_line, text) VALUES (?, ?, ?, ?, ?)",
            (source_id, section.name, section.ord, section.start_line, section.text),
        )
    for option in parsing.parse_options(display, kind):
        conn.execute(
            "INSERT INTO options (source_id, ord, short_form, long_form, value_type, desc_en, start_line)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (source_id, option.ord, option.short_form, option.long_form, option.value_type,
             option.desc_en, option.start_line),
        )


def reparse_sources(conn: sqlite3.Connection, force: bool = False) -> int:
    """Új elemzőverziónál minden forrás szakaszait és kapcsolóit újraépíti.

    A nyers bájtok és a megjelenítési másolat nem változik; csak a belőlük származtatott
    sorok. Hívó: load_builtin (tranzakción belül). Visszaadja az újraelemzett források számát.
    """
    row = conn.execute("SELECT value FROM app_meta WHERE key = 'parser_version'").fetchone()
    if not force and row is not None and int(row[0]) == parsing.PARSER_VERSION:
        return 0
    count = 0
    for source in conn.execute("SELECT id, kind, display_text FROM sources").fetchall():
        conn.execute("DELETE FROM sections WHERE source_id = ?", (source["id"],))
        conn.execute("DELETE FROM options WHERE source_id = ?", (source["id"],))
        _derive_structure(conn, source["id"], source["display_text"], source["kind"])
        count += 1
    conn.execute("INSERT INTO app_meta (key, value) VALUES ('parser_version', ?)"
                 " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(parsing.PARSER_VERSION),))
    return count


def rebuild_search_index(conn: sqlite3.Connection) -> None:
    """A keresőindex teljes újraépítése a tárolt adatokból; bármikor eldobható."""
    conn.execute("DELETE FROM search_index")
    for tool in conn.execute("SELECT * FROM tools").fetchall():
        parts = [tool["id"], tool["name"], tool["summary_hu"], tool["summary_en"],
                 *json.loads(tool["aliases_json"])]
        parts += [f"{row['name_hu']} {row['name_en']}" for row in conn.execute(
            "SELECT c.name_hu, c.name_en FROM categories c JOIN tool_categories tc"
            " ON tc.category_id = c.id WHERE tc.tool_id = ?", (tool["id"],))]
        for variant in conn.execute("SELECT * FROM variants WHERE tool_id = ?", (tool["id"],)):
            parts.append(variant["syntax"])
            parts += [f"{o.get('flag', '')} {o.get('hu', '')} {o.get('en', '')}" for o in json.loads(variant["key_options_json"])]
            parts += [row[0] for row in conn.execute(
                "SELECT text FROM explanations WHERE variant_id = ?", (variant["id"],))]
            # Az angol (és a tldr-ből importált) példaszöveg is kereshető.
            parts += [" ".join(row) for row in conn.execute(
                "SELECT command, desc_hu, desc_en FROM examples WHERE variant_id = ?", (variant["id"],))]
        # A saját jegyzetek is kereshetők (az index bármikor újraépíthető, a jegyzet nem függ tőle).
        parts += [row[0] for row in conn.execute(
            "SELECT text FROM user_items WHERE kind = 'note' AND ref = ?", (tool["id"],))]
        conn.execute("INSERT INTO search_index (tool_id, content) VALUES (?, ?)",
                     (tool["id"], "\n".join(parts)))


# ------------------------------------------------------------ ellenőrzés


def _validate(categories: list[dict], tools: list[dict], equivalents: list[dict], composers: list[dict]) -> None:
    """Szerkezeti ellenőrzés írás előtt: kötelező mezők, létező hivatkozások."""
    for category in categories:
        _require(category, ("id", "name_hu", "name_en", "color", "icon"), "kategória")
    category_ids = {c["id"] for c in categories}
    for category in categories:
        if category.get("parent") and category["parent"] not in category_ids:
            raise CatalogError(f"{category['id']}: ismeretlen szülőkategória")
    variant_ids: set[str] = set()
    tool_ids: set[str] = set()
    for tool in tools:
        _require(tool, ("id", "name", "summary_hu", "categories", "variants"), "program")
        if tool["id"].startswith(USER_PREFIX):
            raise CatalogError(f"{tool['id']}: a '{USER_PREFIX}' előtag a saját tartalomé")
        if tool["id"] in tool_ids:
            raise CatalogError(f"{tool['id']}: ismétlődő programazonosító")
        tool_ids.add(tool["id"])
        for category_id in tool["categories"]:
            if category_id not in category_ids:
                raise CatalogError(f"{tool['id']}: ismeretlen kategória: {category_id}")
        for variant in tool["variants"]:
            _require(variant, ("id", "os", "shell", "syntax"), "változat")
            variant_ids.add(variant["id"])
            for example in variant.get("examples", []):
                # M5: minden katalóguspélda kétnyelvű és forenzikusan besorolt (terv 4.:
                # „Külön címke … szűrhető minden kategóriában”) – hiányosan nem töltünk be.
                _require(example, ("command", "hu", "en", "forensic"), "példa")
                if example["forensic"] not in FORENSIC:
                    raise CatalogError(f"{variant['id']}: ismeretlen forenzikus címke: {example['forensic']}")
                unknown = set(example.get("effects", [])) - EFFECTS
                if unknown:
                    raise CatalogError(f"{variant['id']}: ismeretlen hatás: {', '.join(unknown)}")
    for pair in equivalents:
        if pair["linux"] not in variant_ids or pair["windows"] not in variant_ids:
            raise CatalogError(f"Megfeleltetés ismeretlen változattal: {pair}")
    for composer in composers:
        _require(composer, ("id", "variant_id", "shell", "program", "parts"), "összeállító")
        if composer["variant_id"] not in variant_ids:
            raise CatalogError(f"{composer['id']}: ismeretlen változat")


def load_guides(catalog_dir: Path) -> list[dict[str, Any]]:
    """A vezetett folyamatok a fájl sorrendjében (az API ezt tartja memóriában)."""
    return _read_guides(catalog_dir)


def _read_guides(catalog_dir: Path) -> list[dict[str, Any]]:
    path = catalog_dir / "guides.json"
    return _read_versioned(path)["guides"] if path.exists() else []


GUIDE_OS = ("linux", "windows")


def _validate_guides(guides: list[dict], categories: list[dict], tools: list[dict]) -> None:
    """Vezetett folyamatok: kétnyelvű szöveg, és minden parancsos lépés hatás- és
    forenzikus besorolású, hogy a lépéseknél ugyanaz a figyelmeztetés látsszon, mint az adatlapon."""
    category_ids = {c["id"] for c in categories}
    variant_ids = {v["id"] for t in tools for v in t["variants"]}
    seen: set[str] = set()
    for guide in guides:
        _require(guide, ("id", "icon", "os", "title_hu", "title_en", "summary_hu", "summary_en", "steps"), "folyamat")
        if guide["id"] in seen:
            raise CatalogError(f"{guide['id']}: ismétlődő folyamatazonosító")
        seen.add(guide["id"])
        if guide["os"] not in GUIDE_OS:
            raise CatalogError(f"{guide['id']}: ismeretlen rendszer: {guide['os']}")
        if guide.get("category") and guide["category"] not in category_ids:
            raise CatalogError(f"{guide['id']}: ismeretlen kategória: {guide['category']}")
        if not guide["steps"]:
            raise CatalogError(f"{guide['id']}: nincs lépése")
        for number, step in enumerate(guide["steps"], 1):
            _require(step, ("title_hu", "title_en", "text_hu", "text_en"), "lépés")
            where = f"{guide['id']} {number}. lépés"
            if "command" not in step:
                continue
            if step.get("forensic") not in FORENSIC:
                raise CatalogError(f"{where}: hiányzó vagy ismeretlen forenzikus címke")
            unknown = set(step.get("effects", [])) - EFFECTS
            if unknown or not step.get("effects"):
                raise CatalogError(f"{where}: hiányzó vagy ismeretlen hatás")
            if step.get("variant_id") and step["variant_id"] not in variant_ids:
                raise CatalogError(f"{where}: ismeretlen változat: {step['variant_id']}")


def _require(item: Any, keys: tuple[str, ...], what: str) -> None:
    if not isinstance(item, dict) or any(key not in item for key in keys):
        raise CatalogError(f"Hiányos {what}-rekord; kötelező mezők: {', '.join(keys)}")


def _read_versioned(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(_read_limited(path).decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CatalogError(f"{path.name}: nem olvasható JSON ({error})") from error
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise CatalogError(f"{path.name}: hiányzó vagy nem támogatott schema_version")
    return data


def _read_limited(path: Path) -> bytes:
    """Méretkorláttal olvas; az OS-hibát CatalogError-rá alakítja az egységes kezelésért."""
    try:
        if path.stat().st_size > MAX_SOURCE_BYTES:
            raise CatalogError(f"{path.name}: nagyobb, mint {MAX_SOURCE_BYTES} bájt")
        return path.read_bytes()
    except OSError as error:
        raise CatalogError(f"{path.name}: nem olvasható ({error.strerror})") from error


def _inside(base: Path, relative: str) -> Path:
    """Csak a megadott mappán belüli fájlra lehet hivatkozni ('../' kizárva)."""
    target = (base / relative).resolve()
    if not target.is_relative_to(base.resolve()):
        raise CatalogError(f"{relative}: a mappán kívüli útvonal nem engedélyezett")
    return target
