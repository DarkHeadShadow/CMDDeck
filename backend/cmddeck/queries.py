"""Olvasó lekérdezések: kategóriafa, sheet, keresés, adatlap, forrás, különbség."""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
from typing import Any

from . import evidence, parsing
from .platform_info import host_fingerprint

PLATFORMS = ("linux", "debian", "ubuntu", "kali", "windows")
WINDOWS_ROOTS = frozenset({"windows", "windows-cmd"})
MIXED_ROOTS = frozenset({"git", "docker"})
# Kapcsolóként kezelt keresőszó: -h, -H, --output, -Number. Ezeket pontosan,
# kis- és nagybetű-érzékenyen keressük, mert a -h és a -H mást jelent.
_OPTION_TERM = re.compile(r"^--?[A-Za-z0-9?][\w-]*$")
# FTS5-szintaxis karakterei; kiszűrjük, hogy a bevitel ne alkothasson FTS-lekérdezést.
_FTS_UNSAFE = re.compile(r'[^\w\s.-]', re.UNICODE)


# ------------------------------------------------------------ kategóriák


def category_tree(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """A teljes kategóriafa gyermekekkel és bejegyzésszámmal."""
    rows = [dict(r) for r in conn.execute(
        "SELECT c.*, (SELECT COUNT(*) FROM tool_categories tc WHERE tc.category_id = c.id) AS entry_count"
        " FROM categories c ORDER BY c.ord")]
    by_id = {row["id"]: {**row, "children": []} for row in rows}
    roots = []
    for row in rows:
        node = by_id[row["id"]]
        (by_id[row["parent_id"]]["children"] if row["parent_id"] else roots).append(node)
    return roots


def category_sheet(conn: sqlite3.Connection, category_id: str, platform: str | None = None,
                   forensic: str | None = None) -> dict[str, Any] | None:
    """Egy kategória sheetje: a szakaszok és bennük a bejegyzések.

    Gyökérkategóriánál (pl. Linux) minden szakasz, szakasznál csak az az egy.
    """
    category = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
    if not category:
        return None
    children = conn.execute("SELECT * FROM categories WHERE parent_id = ? ORDER BY ord", (category_id,)).fetchall()
    sections = children or [category]
    os_name = root_os(conn, category_id)
    return {
        "category": dict(category),
        "os": os_name,
        "sections": [
            {
                "category": dict(section),
                "entries": [
                    entry for row in conn.execute(
                        "SELECT tool_id FROM tool_categories WHERE category_id = ? ORDER BY ord, tool_id",
                        (section["id"],))
                    if (entry := _sheet_entry(conn, row[0], os_name, platform, forensic))
                ],
            }
            for section in sections
        ],
    }


def root_os(conn: sqlite3.Connection, category_id: str) -> str | None:
    """A kategória rendszere a gyökér azonosítójából. Konvenció: a WINDOWS_ROOTS
    gyökerei Windowsok, a MIXED_ROOTS (git, docker) és a saját gyökérkategóriák
    vegyesek (None: minden platform változata látszik), minden más beépített Linux."""
    current = category_id
    while True:
        row = conn.execute("SELECT parent_id, origin FROM categories WHERE id = ?", (current,)).fetchone()
        if not row or not row["parent_id"]:
            if row and row["origin"] == "user":
                return None
            if current in MIXED_ROOTS:
                return None
            return "windows" if current in WINDOWS_ROOTS else "linux"
        current = row["parent_id"]


# ------------------------------------------------------------ keresés


def search(conn: sqlite3.Connection, query: str, platform: str | None = None, limit: int = 50,
           forensic: str | None = None) -> list[dict[str, Any]]:
    """Keresés névben, aliasban, leírásban, kapcsolóban és kategóriában.

    - A szöveges szavak az FTS5-indexben, ékezet nélkül és előtagként keresnek
      („halozat” → „hálózat”, „lem” → „lemezek”).
    - A kapcsolónak látszó szavak pontos, kis-/nagybetű-érzékeny egyezést kérnek a
      kiemelt kapcsolókban és a forrásokból bontott kapcsolókban.
    - Minden feltételnek teljesülnie kell (ÉS kapcsolat).
    """
    terms = query.split()
    option_terms = [t for t in terms if _OPTION_TERM.match(t)]
    words = [w for w in (_FTS_UNSAFE.sub(" ", t).strip() for t in terms if t not in option_terms) if w]

    # Rendezés: szöveges keresésnél FTS-relevancia (bm25) szerint, így az aliasban
    # is szereplő „lemezek” szónál az lsblk megelőzi a csak kategóriában találókat;
    # egyébként név szerint.
    if words:
        # Minden szót idézőjelbe teszünk és előtagként keresünk; így a szó nem
        # értelmeződhet FTS-operátorként (AND, OR, NEAR).
        fts = " AND ".join(f'"{piece}"*' for w in words for piece in w.split())
        ordered = [r[0] for r in conn.execute(
            "SELECT tool_id FROM search_index WHERE search_index MATCH ? ORDER BY rank", (fts,))]
    else:
        ordered = [r[0] for r in conn.execute("SELECT id FROM tools ORDER BY name COLLATE NOCASE")]
    for term in option_terms:
        matched = _tools_with_option(conn, term)
        ordered = [tool_id for tool_id in ordered if tool_id in matched]

    entries = []
    for tool_id in ordered:
        entry = _sheet_entry(conn, tool_id, None, platform, forensic)
        if entry:
            entries.append(entry)
    return entries[:limit]


def _tools_with_option(conn: sqlite3.Connection, term: str) -> set[str]:
    found = {r[0] for r in conn.execute(
        "SELECT DISTINCT v.tool_id FROM options o JOIN sources s ON s.id = o.source_id"
        " JOIN variants v ON v.id = s.variant_id"
        " WHERE o.short_form = ? COLLATE BINARY OR o.long_form = ? COLLATE BINARY", (term, term))}
    # A kiemelt kapcsolók 'flag' mezője pl. "-o, --output <oszlopok>"; vesszőnél és
    # szóköznél bontjuk, és pontos (kis-/nagybetű-érzékeny) egyezést nézünk.
    for row in conn.execute("SELECT tool_id, key_options_json FROM variants"):
        for option in json.loads(row["key_options_json"]):
            if term in re.split(r"[,\s]+", option.get("flag", "")):
                found.add(row["tool_id"])
    return found


# ------------------------------------------------------------ bejegyzés és adatlap


def _matches_platform(variant: sqlite3.Row, platform: str | None) -> bool:
    """Platformszűrő: windows / linux (bármely disztribúció) / debian / ubuntu / kali.
    A disztribúció nélküli (NULL) Linux-változat minden disztribúción érvényes."""
    if not platform:
        return True
    if platform == "windows":
        return variant["os"] == "windows"
    if variant["os"] != "linux":
        return False
    return platform == "linux" or variant["distro"] in (None, platform)


def _sheet_entry(conn: sqlite3.Connection, tool_id: str, os_name: str | None,
                 platform: str | None, forensic: str | None = None) -> dict[str, Any] | None:
    """Egy sheet-kártya adatai.

    forensic: 'no_modify' / 'may_modify' szűrő. A kártya csak az ilyen címkéjű példákat
    mutatja, és ha nincs ilyen példája, a bejegyzés kimarad. Így pl. a mount kártyája a
    „nem módosít” szűrőnél eltűnik, a dd-é viszont a képalkotó példával megmarad.
    """
    tool = conn.execute("SELECT * FROM tools WHERE id = ?", (tool_id,)).fetchone()
    variants = [v for v in conn.execute("SELECT * FROM variants WHERE tool_id = ? ORDER BY os, id", (tool_id,))
                if (os_name is None or v["os"] == os_name) and _matches_platform(v, platform)]
    if not tool or not variants:
        return None
    variant = variants[0]
    examples = _examples(conn, variant["id"])
    if forensic:
        examples = [e for e in examples if e["forensic"] == forensic]
        if not examples:
            return None
    return {
        "tool_id": tool["id"],
        "name": tool["name"],
        "origin": tool["origin"],
        "favorite": _is_favorite(conn, tool["id"]),
        "summary_hu": tool["summary_hu"],
        "summary_en": tool["summary_en"],
        "variant_id": variant["id"],
        "platforms": _platform_badges(conn, tool_id),
        "syntax": variant["syntax"],
        "syntax_en": variant["syntax_en"],
        "key_options": json.loads(variant["key_options_json"]),
        "examples": examples[:3],
        "version": _version_label(variant),
        "status": variant_status(conn, variant["id"]),
        "status_detail": imported_labels(conn, variant["id"]),
        "effects": sorted({e for ex in examples for e in ex["effects"]}),
        "forensic": forensic_summary(examples),
    }


def forensic_summary(examples: list[dict[str, Any]]) -> str | None:
    """A kártya összesített forenzikus címkéje: ha bármelyik példa módosíthat, az a
    mérvadó (óvatos irány); címke nélküli (pl. tldr) példáknál None."""
    labels = {e["forensic"] for e in examples}
    if "may_modify" in labels:
        return "may_modify"
    return "no_modify" if "no_modify" in labels else None


def variant_sheet(conn: sqlite3.Connection, variant_id: str) -> dict[str, Any] | None:
    """A 8 fülű programadatlap adatai (a Dokumentáció szövege külön kérhető)."""
    variant = conn.execute("SELECT * FROM variants WHERE id = ?", (variant_id,)).fetchone()
    if not variant:
        return None
    tool = conn.execute("SELECT * FROM tools WHERE id = ?", (variant["tool_id"],)).fetchone()
    sources = [_source_meta(conn, row) for row in conn.execute(
        # Elsődleges forrás: használható tartalmú, valódi gyűjtésből származó, friss lap;
        # a próbaadat csak akkor, ha nincs más.
        "SELECT s.*, d.kind AS dataset_kind, d.host_fingerprint, d.label AS dataset_label FROM sources s"
        " JOIN datasets d ON d.id = s.dataset_id WHERE s.variant_id = ? ORDER BY"
        " s.status IN ('ok', 'help_not_updated', 'incomplete') DESC, d.kind = 'sample',"
        " s.collected_at_utc DESC, s.id DESC", (variant_id,))]
    explanations: dict[str, list[dict[str, Any]]] = {}
    for row in conn.execute(
        "SELECT e.id, e.tab, e.author, e.review_status, d.kind AS origin, e.text FROM explanations e"
        " JOIN datasets d ON d.id = e.dataset_id WHERE e.variant_id = ? ORDER BY e.id", (variant_id,)
    ):
        explanations.setdefault(row["tab"], []).append(dict(row))
    options_source = next((s["id"] for s in sources if _options(conn, s["id"])), None)
    options = _options(conn, options_source) if options_source else []
    local = evidence.for_variant(conn, variant_id)
    return {
        "tool": {"id": tool["id"], "name": tool["name"], "aliases": json.loads(tool["aliases_json"]),
                 "summary_hu": tool["summary_hu"], "summary_en": tool["summary_en"], "origin": tool["origin"]},
        "favorite": _is_favorite(conn, tool["id"]),
        "notes": [dict(r) for r in conn.execute(
            "SELECT uuid, text, created_at, updated_at FROM user_items WHERE kind = 'note' AND ref = ?"
            " ORDER BY created_at, uuid", (tool["id"],))],
        "variant": {k: variant[k] for k in variant.keys() if k != "key_options_json"},
        "version": _version_label(variant),
        "key_options": json.loads(variant["key_options_json"]),
        "platforms": _platform_badges(conn, tool["id"]),
        "other_variants": [dict(r) for r in conn.execute(
            "SELECT id, os, distro, shell FROM variants WHERE tool_id = ? AND id != ? ORDER BY os, id",
            (tool["id"], variant_id))],
        "categories": [dict(r) for r in conn.execute(
            "SELECT c.id, c.name_hu, c.name_en, c.color, c.icon, c.origin, tc.origin AS link_origin"
            " FROM categories c JOIN tool_categories tc"
            " ON tc.category_id = c.id WHERE tc.tool_id = ? ORDER BY c.ord", (tool["id"],))],
        "status": variant_status(conn, variant_id),
        "status_detail": imported_labels(conn, variant_id),
        "sources": sources,
        "primary_source_id": sources[0]["id"] if sources else None,
        "options_source_id": options_source,
        "options": options,
        "option_rows": option_rows(conn, variant, options_source, options, local),
        "source_syntax": _source_syntax(conn, sources[0]["id"] if sources else None, tool["name"]),
        "local_version": next((s["program_version"] for s in local.sources if s["program_version"]), None),
        "verification": {"local_sources": local.describe()},
        "explanations": explanations,
        "examples": _examples(conn, variant_id),
        "equivalents": equivalents_for(conn, variant_id),
    }


def option_rows(conn: sqlite3.Connection, variant: sqlite3.Row, source_id: int | None,
                options: list[dict[str, Any]], local: evidence.Evidence) -> list[dict[str, Any]]:
    """A Kapcsolók fül sorai: előbb a katalógus kiemelt kapcsolói (magyar szöveggel),
    utána a forrásban talált többi kapcsoló.

    verified: True = a helyi forrásban szerepel; False = van helyi forrás, de ebben a
    verzióban nem szerepel; None = nincs helyi forrás, nem igazolható.
    """
    sections = _sections(conn, source_id) if source_id else []
    norm = (lambda f: f) if local.case_sensitive else str.lower

    def find(forms: list[str]) -> dict[str, Any] | None:
        wanted = {norm(f) for f in forms}
        return next((o for o in options if {norm(o["short_form"] or ""), norm(o["long_form"] or "")} & wanted), None)

    rows: list[dict[str, Any]] = []
    covered: set[int] = set()
    for key in json.loads(variant["key_options_json"]):
        forms = evidence.flag_forms(key["flag"])
        match = find(forms)
        if match:
            covered.add(id(match))
        # Alparancs (pl. 'sc query', 'wevtutil el'): nem kapcsoló, szóként keressük.
        words = [w for w in re.split(r"[,\s]+", key["flag"]) if w] if not forms else []
        verdicts = [local.has_flag(f) for f in forms] + [local.has_token(w) for w in words]
        rows.append({
            "flag": key["flag"], "hu": key.get("hu", ""), "text_en": key.get("en", ""), "en": match["desc_en"] if match else "",
            "value_type": match["value_type"] if match else None, "key": True,
            "verified": None if not local.available else any(verdicts),
            "section": _section_at(sections, match["start_line"]) if match else None,
        })
    source_is_local = any(s["id"] == source_id for s in local.sources)
    for option in options:
        if id(option) in covered:
            continue
        rows.append({
            "flag": ", ".join(f for f in (option["short_form"], option["long_form"]) if f),
            "hu": option["desc_hu"] or "", "text_en": "", "en": option["desc_en"], "value_type": option["value_type"],
            "key": False, "verified": True if source_is_local else None,
            "section": _section_at(sections, option["start_line"]),
        })
    return rows


def _sections(conn: sqlite3.Connection, source_id: int) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(
        "SELECT name, ord, start_line, text FROM sections WHERE source_id = ? ORDER BY ord", (source_id,))]


def _section_at(sections: list[dict[str, Any]], line: int) -> str | None:
    """Az a szakasz, amelybe a megadott sor esik (az ugráshoz)."""
    current = None
    for section in sections:
        if section["start_line"] <= line:
            current = section["name"]
    return current


def _source_syntax(conn: sqlite3.Connection, source_id: int | None, program: str) -> dict[str, Any] | None:
    """A forrásból kinyert szintaxis (SYNOPSIS / SYNTAX / Usage / CMD fejsor)."""
    if source_id is None:
        return None
    sections = [parsing.Section(s["name"], s["ord"], s["start_line"], s["text"]) for s in _sections(conn, source_id)]
    found = parsing.extract_syntax(sections, program)
    return {"source_id": source_id, "section": found[0], "text": found[1]} if found else None


def imported_labels(conn: sqlite3.Connection, variant_id: str) -> str | None:
    """Az importált források eredete, pl. „Kali 2026.2” (terv: „importált (Kali, verzió)”)."""
    labels = [r[0] for r in conn.execute(
        "SELECT DISTINCT d.label FROM sources s JOIN datasets d ON d.id = s.dataset_id"
        " WHERE s.variant_id = ? AND d.kind = 'imported' ORDER BY d.label", (variant_id,))]
    return ", ".join(labels) or None


def variant_status(conn: sqlite3.Connection, variant_id: str) -> str:
    """Bejegyzésállapot, a legerősebb jelzéstől a leggyengébbig:

    recheck          – a forrás megváltozott, az ellenőrzött magyar szöveg újranézendő;
    verified_local   – ezen a gépen gyűjtött, teljes forrás van;
    help_not_updated – ezen a gépen gyűjtött, de hiányos (pl. Update-Help nélküli) súgó;
    not_installed / not_collectable – a legutóbbi helyi gyűjtés szerint;
    imported         – más gépről vagy importból származó forrás;
    catalog          – csak a beépített katalógus;
    user             – saját (felhasználó által felvett) program.
    """
    if conn.execute("SELECT 1 FROM variants v JOIN tools t ON t.id = v.tool_id"
                    " WHERE v.id = ? AND t.origin = 'user'", (variant_id,)).fetchone():
        return "user"
    if conn.execute(
        "SELECT 1 FROM explanations WHERE variant_id = ? AND review_status = 'recheck'"
        " UNION SELECT 1 FROM examples WHERE variant_id = ? AND review_status = 'recheck'",
        (variant_id, variant_id)).fetchone():
        return "recheck"
    rows = conn.execute(
        "SELECT s.status, d.kind, d.host_fingerprint FROM sources s JOIN datasets d ON d.id = s.dataset_id"
        " WHERE s.variant_id = ?", (variant_id,)).fetchall()
    local = [r["status"] for r in rows if r["kind"] == "collected" and r["host_fingerprint"] == host_fingerprint()]
    if "ok" in local:
        return "verified_local"
    if local:
        return "help_not_updated"
    # A gyűjtési napló a helyi adatbázisé, tehát ezé a gépé.
    last = conn.execute(
        "SELECT r.status FROM collection_results r WHERE r.variant_id = ? AND r.run_id ="
        " (SELECT MAX(run_id) FROM collection_results WHERE variant_id = ?)", (variant_id, variant_id)).fetchall()
    statuses = {r["status"] for r in last}
    if statuses and statuses <= {"not_installed"}:
        return "not_installed"
    if statuses and statuses <= {"not_installed", "not_collectable"}:
        return "not_collectable"
    if any(r["kind"] in ("collected", "imported") for r in rows):
        return "imported"
    return "catalog"


def equivalents_for(conn: sqlite3.Connection, variant_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT e.note_hu, e.note_en, v.id AS variant_id, v.os, t.name FROM equivalents e"
        " JOIN variants v ON v.id = CASE WHEN e.linux_variant_id = ? THEN e.windows_variant_id"
        " ELSE e.linux_variant_id END JOIN tools t ON t.id = v.tool_id"
        " WHERE ? IN (e.linux_variant_id, e.windows_variant_id) ORDER BY t.name",
        (variant_id, variant_id))
    return [dict(r) for r in rows]


def all_equivalents(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT e.note_hu, e.note_en, e.linux_variant_id, lt.name AS linux_name, lt.summary_hu AS linux_summary_hu,"
        " lt.summary_en AS linux_summary_en, e.windows_variant_id, wt.name AS windows_name,"
        " wv.shell AS windows_shell FROM equivalents e"
        " JOIN variants lv ON lv.id = e.linux_variant_id JOIN tools lt ON lt.id = lv.tool_id"
        " JOIN variants wv ON wv.id = e.windows_variant_id JOIN tools wt ON wt.id = wv.tool_id"
        " ORDER BY lt.name")
    return [dict(r) for r in rows]


# ------------------------------------------------------------ források


def source_document(conn: sqlite3.Connection, source_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT s.*, d.kind AS dataset_kind, d.host_fingerprint, d.label AS dataset_label FROM sources s"
        " JOIN datasets d ON d.id = s.dataset_id WHERE s.id = ?", (source_id,)).fetchone()
    if not row:
        return None
    sections = [dict(r) for r in conn.execute(
        "SELECT name, ord, start_line, text FROM sections WHERE source_id = ? ORDER BY ord", (source_id,))]
    return {**_source_meta(conn, row), "display_text": row["display_text"], "sections": sections,
            "options": _options(conn, source_id)}


def source_diff(conn: sqlite3.Connection, left_id: int, right_id: int) -> dict[str, Any] | None:
    """Két forrás soronkénti különbsége (pl. PowerShell 5.1 és 7 súgója).
    A sorvégi szóközt figyelmen kívül hagyjuk: az nem tartalmi eltérés."""
    texts = {r["id"]: r["display_text"] for r in conn.execute(
        "SELECT id, display_text FROM sources WHERE id IN (?, ?)", (left_id, right_id))}
    if left_id not in texts or right_id not in texts:
        return None
    left = [line.rstrip() for line in texts[left_id].splitlines()]
    right = [line.rstrip() for line in texts[right_id].splitlines()]
    lines: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=left, b=right, autojunk=False).get_opcodes():
        if tag == "equal":
            lines += [{"op": "same", "text": t} for t in left[i1:i2]]
        else:
            lines += [{"op": "removed", "text": t} for t in left[i1:i2]]
            lines += [{"op": "added", "text": t} for t in right[j1:j2]]
    return {"left_id": left_id, "right_id": right_id,
            "changed_lines": sum(line["op"] != "same" for line in lines), "lines": lines}


def _source_meta(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "variant_id": row["variant_id"],
        "kind": row["kind"],
        "command": row["command"],
        "status": row["status"],
        "runtime": row["runtime"],
        "lang": row["lang"],
        "encoding": row["encoding"],
        "sha256": row["sha256"],
        "size_bytes": len(row["raw"]),
        "collected_at_utc": row["collected_at_utc"],
        "license": row["license"],
        "program_version": row["program_version"],
        "exit_code": row["exit_code"],
        "collector_id": row["collector_id"],
        "origin": row["dataset_kind"],
        "origin_label": row["dataset_label"],
        "change": _pending_change(conn, row["id"]),
        "verified_locally": row["dataset_kind"] == "collected" and row["host_fingerprint"] == host_fingerprint(),
    }


def _pending_change(conn: sqlite3.Connection, source_id: int) -> dict[str, Any] | None:
    """A forrást létrehozó, még tudomásul nem vett változás (ha van): a felület ezzel
    jelöli a megváltozott forrást, és az előző pillanatképpel összevethetővé teszi."""
    row = conn.execute(
        "SELECT id, old_source_id, detected_at FROM doc_changes WHERE new_source_id = ?"
        " AND acknowledged_at IS NULL ORDER BY id DESC LIMIT 1", (source_id,)).fetchone()
    return dict(row) if row else None


def _options(conn: sqlite3.Connection, source_id: int) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(
        "SELECT short_form, long_form, value_type, desc_en, desc_hu, start_line FROM options"
        " WHERE source_id = ? ORDER BY ord", (source_id,))]


def _examples(conn: sqlite3.Connection, variant_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT e.id, e.command, e.desc_hu, e.desc_en, e.expected_hu, e.expected_en, e.effects_json, e.forensic,"
        " e.review_status, e.tested_note_hu, e.tested_note_en, e.license, d.kind AS origin, d.label AS origin_label"
        " FROM examples e JOIN datasets d ON d.id = e.dataset_id"
        " WHERE e.variant_id = ? ORDER BY e.ord", (variant_id,))
    examples = []
    for row in rows:
        item = dict(row)
        item["effects"] = json.loads(item.pop("effects_json"))
        examples.append(item)
    return examples


def _is_favorite(conn: sqlite3.Connection, tool_id: str) -> bool:
    return conn.execute("SELECT 1 FROM user_items WHERE kind = 'favorite' AND ref = ?", (tool_id,)).fetchone() is not None


def favorites(conn: sqlite3.Connection, platform: str | None = None, forensic: str | None = None) -> list[dict[str, Any]]:
    """A kedvencnek jelölt programok kártyái (a Kedvencek nézethez), név szerint."""
    ids = [r[0] for r in conn.execute(
        "SELECT t.id FROM user_items u JOIN tools t ON t.id = u.ref WHERE u.kind = 'favorite'"
        " ORDER BY t.name COLLATE NOCASE")]
    return [entry for tool_id in ids if (entry := _sheet_entry(conn, tool_id, None, platform, forensic))]


def _platform_badges(conn: sqlite3.Connection, tool_id: str) -> list[str]:
    badges = []
    for row in conn.execute("SELECT DISTINCT os, distro FROM variants WHERE tool_id = ? ORDER BY os", (tool_id,)):
        badges.append(row["distro"] or row["os"])
    return badges


def _version_label(variant: sqlite3.Row) -> str:
    """Program- és modulverzió. Verziószám nélküli modulnevet nem írunk ide (az nem
    verzió); a modul neve az adatlap Áttekintés fülén külön sorban szerepel."""
    parts = [variant["program_version"]]
    if variant["module_name"] and variant["module_version"]:
        parts.append(f"{variant['module_name']} {variant['module_version']}")
    return " · ".join(p for p in parts if p)


# ------------------------------------------------------------ verziókülönbségek (M10)

VERSION_COLUMNS_MAX = 6
_USABLE = ("ok", "help_not_updated", "incomplete")


def _option_key(option: dict[str, Any]) -> str:
    """A kapcsoló azonosítója: a hosszú alak, ha van (az a stabilabb), különben a rövid.
    Kis- és nagybetű-érzékeny, mert a -h és a -H két külön kapcsoló."""
    return option["long_form"] or option["short_form"] or ""


def version_matrix(conn: sqlite3.Connection, variant_id: str) -> dict[str, Any]:
    """Kapcsolószintű összevetés a változat forrásai között (terv: verziókülönbségek kiemelése).

    Csak azonos fajtájú forrásokat vetünk össze (man a man-nel, --help a --help-pel),
    mert a különböző fajták természetüknél fogva más kapcsolókat írnak le. Forrásfajtánként
    legfeljebb VERSION_COLUMNS_MAX oszlop (a legújabbak), időrendben balról jobbra.
    Sor: egy kapcsoló; ``present`` oszloponként, ``changed`` ha a leírása eltér ott, ahol megvan.
    """
    rows = conn.execute(
        "SELECT s.id, s.kind, s.runtime, s.program_version, s.collected_at_utc, s.sha256,"
        " d.kind AS origin, d.label AS origin_label FROM sources s JOIN datasets d ON d.id = s.dataset_id"
        f" WHERE s.variant_id = ? AND s.status IN ({','.join('?' * len(_USABLE))}) AND d.kind != 'sample'"
        " ORDER BY s.collected_at_utc DESC, s.id DESC", (variant_id, *_USABLE)).fetchall()
    by_kind: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        by_kind.setdefault(row["kind"], []).append(row)
    groups = []
    for kind, sources in by_kind.items():
        columns = []
        for row in sources:
            options = _options(conn, row["id"])
            if options:
                columns.append((row, {_option_key(o): o for o in options if _option_key(o)}))
            if len(columns) == VERSION_COLUMNS_MAX:
                break
        if len(columns) < 2:
            continue
        columns.reverse()  # időrend: a legrégebbi balra
        keys: list[str] = []
        for _row, options in columns:
            keys += [k for k in options if k not in keys]
        matrix = []
        for key in keys:
            present = [key in options for _row, options in columns]
            texts = {" ".join(options[key]["desc_en"].split()) for _row, options in columns if key in options}
            first = next(options[key] for _row, options in columns if key in options)
            matrix.append({"key": key, "short_form": first["short_form"], "long_form": first["long_form"],
                           "desc_en": first["desc_en"], "present": present,
                           "changed": len(texts) > 1, "differs": not all(present) or len(texts) > 1})
        groups.append({
            "kind": kind,
            "columns": [{"source_id": row["id"], "runtime": row["runtime"], "program_version": row["program_version"],
                         "collected_at_utc": row["collected_at_utc"], "origin": row["origin"],
                         "origin_label": row["origin_label"], "sha256": row["sha256"]} for row, _o in columns],
            "rows": matrix,
            "differing": sum(r["differs"] for r in matrix),
        })
    return {"variant_id": variant_id, "groups": groups}
