"""tldr-pages import (terv 3. fejezet és 6.2/8, M5).

A tldr-pages közösségi példagyűjtemény (CC BY 4.0). A CMDDeck nem tölt le semmit: a
felhasználó adja meg a kiadás zip-fájlját vagy kibontott mappáját, mi pedig csak
olvassuk (nem bontjuk ki lemezre, nem futtatunk belőle semmit).

Mi kerül be?
* A katalógusban is szereplő programok oldalai (név vagy álnév szerint). A többi
  oldalt kihagyjuk és megszámoljuk.
* Platformonként: a Windows-változat a ``windows/``, a Linux-változatok a ``linux/``
  oldalt kapják; ha ilyen nincs, a ``common/`` oldalt.
* Forrásként az eredeti markdown (fajta: tldr, licenc: CC-BY-4.0), példaként a
  leírás + parancs. Ha a kiadásban van magyar fordítás (``pages.hu``) és a parancs
  betűre egyezik, a magyar leírást is átvesszük.
* A tldr-példák hatása és forenzikus címkéje ismeretlen: üresen hagyjuk, a felület
  „hatás nincs besorolva” jelzést mutat. „Nem tesztelt” állapotúak.

Az adathalmaz ``tldr-<kiadás>`` (fajta: imported), így a felületen „Importált (tldr …)”
jelzés látszik, és az Import panelen törölhető.
"""

from __future__ import annotations

import io
import json
import re
import sqlite3
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from . import snapshots
from .catalog import rebuild_search_index
from .db import transaction, utc_now
from .messages import BilingualError

LICENSE = "CC-BY-4.0"
ATTRIBUTION = "© tldr-pages contributors, CC BY 4.0"
PLATFORMS = ("common", "linux", "windows")
MAX_PAGES = 30_000
MAX_PAGE_BYTES = 64 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
# Oldal ord-eltolása: a tldr-példák a katalóguspéldák után jelennek meg.
EXAMPLE_ORDER_BASE = 1000

# pages/<platform>/<név>.md, pages.<nyelv>/<platform>/<név>.md, vagy nyelvi zipben
# közvetlenül <platform>/<név>.md (ez angolnak számít).
_PAGE_PATH = re.compile(r"(?:^|/)pages(?:\.(?P<lang>[A-Za-z_]+))?/(?P<platform>[a-z]+)/(?P<name>[^/]+)\.md$")
_BARE_PATH = re.compile(r"^(?P<platform>[a-z]+)/(?P<name>[^/]+)\.md$")
# Kiadásjelölés: betű (ékezetes is), szám, pont; minden más kötőjel lesz.
_RELEASE = re.compile(r"[^\w.]+")


class TldrError(BilingualError):
    """Nem olvasható vagy hibás tldr-kiadás; semmi nem kerül be belőle."""


@dataclass
class Page:
    name: str
    platform: str
    lang: str
    raw: bytes
    description: str = ""
    examples: list[tuple[str, str]] = field(default_factory=list)  # (leírás, parancs)


@dataclass
class TldrRelease:
    release: str
    pages: dict[tuple[str, str, str], Page]  # (nyelv, platform, név) -> oldal
    skipped_files: int = 0

    @property
    def dataset_id(self) -> str:
        return f"tldr-{self.release}"

    @property
    def label(self) -> str:
        return f"tldr {self.release}"


# ------------------------------------------------------------------ olvasás


def parse_page(text: str) -> tuple[str, list[tuple[str, str]]]:
    """tldr-markdown → (rövid leírás, [(példaleírás, parancs)]).

    A formátum: ``# név``, ``> leírás`` sorok, majd ``- Leírás:`` és alatta egy
    backtickes parancssor. A ``{{helyőrző}}`` jelölést változatlanul hagyjuk, hogy a
    felhasználó lássa, mit kell behelyettesíteni.
    """
    description: list[str] = []
    examples: list[tuple[str, str]] = []
    pending: str | None = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith(">"):
            body = line[1:].strip()
            # A „More information: <url>” sor nem leírás (és offline úgysem követhető).
            if body and not body.lower().startswith(("more information", "see also")):
                description.append(body)
        elif line.startswith("- "):
            pending = line[2:].rstrip(":").strip()
        elif line.startswith("`") and line.endswith("`") and len(line) > 1 and pending is not None:
            examples.append((pending, line[1:-1]))
            pending = None
    return " ".join(description), examples


def _iter_zip(archive: zipfile.ZipFile) -> Iterator[tuple[str, int, Any]]:
    for info in archive.infolist():
        if not info.is_dir() and info.filename.endswith(".md"):
            # A deklarált (kibontott) méret alapján szűrünk: zip-bomba ellen.
            yield info.filename, info.file_size, lambda info=info: archive.read(info)


def _iter_dir(path: Path) -> Iterator[tuple[str, int, Any]]:
    for file in sorted(path.rglob("*.md")):
        yield file.relative_to(path).as_posix(), file.stat().st_size, file.read_bytes


def load(path: Path, release: str | None = None) -> TldrRelease:
    """A kiadás (zip vagy kibontott mappa) beolvasása és ellenőrzése, írás nélkül."""
    if not path.exists():
        raise TldrError(f"Nincs ilyen fájl vagy mappa: {path}", f"No such file or folder: {path}")
    # Mappánál a teljes név (a „tldr-2.3” pontja nem kiterjesztés), zipnél a kiterjesztés nélküli.
    base = path.name if path.is_dir() else path.stem
    name = release or base.removeprefix("tldr").strip("-_ .")
    if path.is_dir():
        return _collect(_iter_dir(path), name)
    if not zipfile.is_zipfile(path):
        raise TldrError("Nem tldr-kiadás: zip-fájl vagy mappa kell",
                        "Not a tldr release: a zip file or a folder is required")
    with zipfile.ZipFile(path) as archive:
        return _collect(_iter_zip(archive), name)


def load_bytes(data: bytes, release: str | None = None) -> TldrRelease:
    """Feltöltött zip (a felületről), memóriából, ideiglenes fájl nélkül."""
    buffer = io.BytesIO(data)
    if not zipfile.is_zipfile(buffer):
        raise TldrError("Nem zip-fájl", "Not a zip file")
    with zipfile.ZipFile(buffer) as archive:
        return _collect(_iter_zip(archive), release or "")


def _collect(files: Iterator[tuple[str, int, Any]], release: str) -> TldrRelease:
    result = TldrRelease(release=_RELEASE.sub("-", release).strip("-")[:40] or "ismeretlen", pages={})
    total = 0
    for rel, size, read in files:
        match = _PAGE_PATH.search(rel) or _BARE_PATH.match(rel)
        if not match or match["platform"] not in PLATFORMS or size > MAX_PAGE_BYTES:
            result.skipped_files += 1
            continue
        total += size
        if total > MAX_TOTAL_BYTES or len(result.pages) >= MAX_PAGES:
            raise TldrError("A tldr-kiadás túl nagy", "The tldr release is too large")
        raw = read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            result.skipped_files += 1
            continue
        lang = (match.groupdict().get("lang") or "en").lower()
        description, examples = parse_page(text)
        page = Page(match["name"].lower(), match["platform"], lang, raw, description, examples)
        result.pages[(lang, page.platform, page.name)] = page
    if not any(lang == "en" for lang, _, _ in result.pages):
        raise TldrError("A kiadásban nincs angol tldr-oldal (pages/…)",
                        "The release contains no English tldr pages (pages/…)")
    return result


# ------------------------------------------------------------- párosítás


def _matches(conn: sqlite3.Connection, release: TldrRelease) -> list[tuple[sqlite3.Row, Page, Page | None]]:
    """(változat, angol oldal, magyar oldal vagy None) a katalógus változataira."""
    found = []
    for tool in conn.execute("SELECT id, name, aliases_json FROM tools WHERE origin = 'builtin' ORDER BY id"):
        names = [tool["name"].lower(), tool["id"].lower(), *(a.lower() for a in json.loads(tool["aliases_json"]))]
        for variant in conn.execute("SELECT id, os FROM variants WHERE tool_id = ? ORDER BY id", (tool["id"],)):
            for platform in (variant["os"], "common"):
                page = next((release.pages.get(("en", platform, n)) for n in names
                             if ("en", platform, n) in release.pages), None)
                if page:
                    hu = release.pages.get(("hu", platform, page.name))
                    found.append((variant, page, hu))
                    break
    return found


def preview(conn: sqlite3.Connection, release: TldrRelease) -> dict[str, Any]:
    matches = _matches(conn, release)
    en_pages = sum(1 for lang, _, _ in release.pages if lang == "en")
    used = {(p.platform, p.name) for _, p, _ in matches}
    return {
        "release": release.release, "label": release.label, "dataset_id": release.dataset_id,
        "pages": en_pages, "translated_pages": len(release.pages) - en_pages,
        "matched_pages": len(used), "variants": len(matches),
        "examples": sum(len(p.examples) for _, p, _ in matches),
        "unmatched_pages": en_pages - len(used), "skipped_files": release.skipped_files,
        "license": LICENSE, "attribution": ATTRIBUTION,
    }


def commit(conn: sqlite3.Connection, release: TldrRelease) -> dict[str, Any]:
    """Véglegesítés egy tranzakcióban. Ugyanannak a kiadásnak az újraimportja nem
    duplikál: a forrás pillanatkép-logikával frissül, a példák cserélődnek."""
    matches = _matches(conn, release)
    counts = {"new": 0, "changed": 0, "unchanged": 0, "examples": 0}
    with transaction(conn):
        conn.execute(
            "INSERT INTO datasets (id, kind, host_fingerprint, os, label, created_at)"
            " VALUES (?, 'imported', '', NULL, ?, ?) ON CONFLICT(id) DO UPDATE SET label = excluded.label",
            (release.dataset_id, release.label, utc_now()))
        conn.execute("DELETE FROM examples WHERE dataset_id = ?", (release.dataset_id,))
        for variant, page, hu in matches:
            meta = {"variant_id": variant["id"], "kind": "tldr", "status": "ok",
                    "command": f"tldr {page.platform}/{page.name}", "runtime": "", "lang": "en",
                    "encoding": "utf-8", "license": LICENSE}
            _, _, status = snapshots.save(conn, release.dataset_id, meta, page.raw, mark_recheck=False)
            counts["changed" if status == "changed" else "unchanged" if status == "unchanged" else "new"] += 1
            hu_by_command = {command: desc for desc, command in (hu.examples if hu else [])}
            for order, (desc, command) in enumerate(page.examples):
                conn.execute(
                    "INSERT INTO examples (variant_id, dataset_id, ord, command, desc_hu, desc_en, effects_json,"
                    " forensic, review_status, license) VALUES (?, ?, ?, ?, ?, ?, '[]', NULL, 'untested', ?)",
                    (variant["id"], release.dataset_id, EXAMPLE_ORDER_BASE + order, command,
                     hu_by_command.get(command, ""), desc, LICENSE))
                counts["examples"] += 1
        conn.execute(
            "INSERT INTO collection_runs (collector, started_at, finished_at, result, log) VALUES (?, ?, ?, ?, ?)",
            (f"tldr:{release.release}", utc_now(), utc_now(), str(counts), ATTRIBUTION))
    with transaction(conn):
        rebuild_search_index(conn)  # a tldr-példák is kereshetők legyenek
    return {"dataset_id": release.dataset_id, "label": release.label, "counts": counts}
