"""`cmddeck-bundle` csomagok importja: ellenőrzés, előnézet, véglegesítés (terv 6.2/8–9).

Biztonsági döntések:

* Az import csak adatot olvas: semmit nem futtat, fájlt nem ír a csomag alapján.
* Méretkorlát (64 MiB csomag, 2 MiB forrás, 5000 forrás), szigorú mezőtípusok, és minden
  forrás SHA-256-a egyezik a tartalmával – különben az EGÉSZ csomagot elutasítjuk, mert
  egy sérült csomag részleges betöltése félrevezető lenne.
* Az importált adat saját adathalmazba kerül ('imported-<ujjlenyomat>', kind=imported),
  ezért sosem lesz „helyben ellenőrzött”, és a helyi igazolásban (evidence) sem számít.
* Ismeretlen változatra (más katalógusverzió) hivatkozó forrást kihagyunk és jelzünk.
* Előnézet és véglegesítés két lépés: a felhasználó előbb látja, mi kerül be.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from . import snapshots
from .messages import BilingualError
from .bundle_format import (EXPORT_DISTRIBUTABLE, EXPORT_TYPES, FORMAT, FORMAT_VERSION, MAX_BUNDLE_BYTES,
                            MAX_SOURCE_BYTES, MAX_SOURCES, machine_label)
from .collectors.contract import SOURCE_KINDS, VALID_STATUSES
from .db import transaction, utc_now
from .platform_info import host_fingerprint

_FINGERPRINT = re.compile(r"^[0-9a-f]{16}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SHORT_TEXT = 200
PREVIEW_TTL_S = 15 * 60
MAX_PENDING = 4


class BundleError(BilingualError):
    """Érvénytelen vagy sérült csomag; semmi nem kerül be belőle."""


@dataclass
class ParsedBundle:
    machine: dict[str, Any]
    created_at_utc: str
    producer: dict[str, Any]
    sources: list[tuple[dict[str, Any], bytes]]
    results: list[dict[str, Any]]
    sha256: str
    warnings: list[str] = field(default_factory=list)
    warnings_en: list[str] = field(default_factory=list)

    @property
    def dataset_id(self) -> str:
        # A disztribúció is része az azonosítónak: két rendszer azonos ujjlenyomattal
        # (pl. régebbi gyűjtő WSL alatt) se keveredjen egy adathalmazba.
        system = re.sub(r"[^a-z0-9]+", "-", (self.machine.get("distro") or self.machine["os"]).lower()).strip("-")
        return f"imported-{self.machine['fingerprint']}-{system or self.machine['os']}"

    @property
    def label(self) -> str:
        return machine_label(self.machine)


# --------------------------------------------------------------- ellenőrzés


def parse(data: bytes) -> ParsedBundle:
    if len(data) > MAX_BUNDLE_BYTES:
        raise BundleError(f"A csomag nagyobb, mint {MAX_BUNDLE_BYTES // (1024 * 1024)} MiB",
                          f"The bundle is larger than {MAX_BUNDLE_BYTES // (1024 * 1024)} MiB")
    try:
        bundle = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BundleError(f"Nem olvasható JSON: {error}", f"Unreadable JSON: {error}") from error
    if not isinstance(bundle, dict) or bundle.get("format") != FORMAT:
        raise BundleError("Ez nem CMDDeck-csomag (format ≠ cmddeck-bundle)", "This is not a CMDDeck bundle (format ≠ cmddeck-bundle)")
    if bundle.get("format_version") != FORMAT_VERSION:
        raise BundleError(f"Nem támogatott csomagverzió: {bundle.get('format_version')}",
                          f"Unsupported bundle version: {bundle.get('format_version')}")
    if bundle.get("export_type") not in EXPORT_TYPES:
        raise BundleError("Ismeretlen exporttípus", "Unknown export type")
    raw_sources = _list(bundle, "sources")
    if bundle["export_type"] == EXPORT_DISTRIBUTABLE and raw_sources:
        # Terv 6.2/8: eredeti súgó csak saját gépek közötti csomagban lehet.
        raise BundleError("Terjeszthető csomag nem tartalmazhat eredeti súgót",
                          "A distributable bundle must not contain original help")
    if len(raw_sources) > MAX_SOURCES:
        raise BundleError(f"Túl sok forrás (legfeljebb {MAX_SOURCES})", f"Too many sources (at most {MAX_SOURCES})")

    machine = _machine(bundle.get("machine"))
    parsed = ParsedBundle(
        machine=machine,
        created_at_utc=_text(bundle, "created_at_utc", required=True),
        producer={k: str(v)[:_SHORT_TEXT] for k, v in (bundle.get("producer") or {}).items() if isinstance(v, str)},
        sources=[_source(item, index) for index, item in enumerate(raw_sources)],
        results=[_result(item) for item in _list(bundle, "results")[:MAX_SOURCES * 2]],
        sha256=hashlib.sha256(data).hexdigest(),
    )
    if machine["fingerprint"] == host_fingerprint():
        parsed.warnings.append("A csomag erről a gépről származik; importálva is „importált” marad, "
                               "nem „helyben ellenőrzött”. Helyi ellenőrzéshez használd a Gyűjtés gombot.")
        parsed.warnings_en.append("This bundle comes from this machine; after import it stays “imported”, "
                                  "not “verified locally”. Use the Collect button for local verification.")
    return parsed


def _machine(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise BundleError("Hiányzó machine blokk", "Missing machine block")
    fingerprint = value.get("fingerprint")
    if not isinstance(fingerprint, str) or not _FINGERPRINT.match(fingerprint):
        raise BundleError("Érvénytelen gép-ujjlenyomat", "Invalid machine fingerprint")
    if value.get("os") not in ("linux", "windows"):
        raise BundleError("Érvénytelen operációs rendszer", "Invalid operating system")
    machine = {"fingerprint": fingerprint, "os": value["os"]}
    for key in ("distro", "distro_version", "pretty_name", "arch"):
        item = value.get(key)
        machine[key] = item[:_SHORT_TEXT] if isinstance(item, str) else None
    return machine


def _source(item: Any, index: int) -> tuple[dict[str, Any], bytes]:
    where, where_en = f"{index + 1}. forrás", f"source {index + 1}"
    if not isinstance(item, dict):
        raise BundleError(f"{where}: nem objektum", f"{where_en}: not an object")
    if item.get("kind") not in SOURCE_KINDS:
        raise BundleError(f"{where}: ismeretlen forrástípus", f"{where_en}: unknown source kind")
    if item.get("status") not in VALID_STATUSES:
        raise BundleError(f"{where}: csak érvényes (ok / help_not_updated) forrás importálható",
                          f"{where_en}: only valid (ok / help_not_updated) sources can be imported")
    digest = item.get("sha256")
    if not isinstance(digest, str) or not _SHA256.match(digest):
        raise BundleError(f"{where}: hiányzó vagy hibás SHA-256", f"{where_en}: missing or malformed SHA-256")
    try:
        raw = base64.b64decode(item.get("raw_b64", ""), validate=True)
    except (binascii.Error, TypeError, ValueError) as error:
        raise BundleError(f"{where}: hibás base64-tartalom", f"{where_en}: malformed base64 content") from error
    if len(raw) > MAX_SOURCE_BYTES:
        raise BundleError(f"{where}: nagyobb, mint 2 MiB", f"{where_en}: larger than 2 MiB")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise BundleError(f"{where}: a tartalom SHA-256-a nem egyezik (sérült csomag)",
                          f"{where_en}: content SHA-256 mismatch (corrupted bundle)")
    meta = {
        "variant_id": _text(item, "variant_id", required=True),
        "kind": item["kind"], "status": item["status"],
        "command": _text(item, "command", limit=500, required=True),
        "runtime": _text(item, "runtime") or "",
        "encoding": _text(item, "encoding"),
        "program_path": _text(item, "program_path", limit=500),
        "program_sha256": _text(item, "program_sha256", limit=64),
        "program_version": _text(item, "program_version"),
        "collected_at_utc": _text(item, "collected_at_utc", required=True),
        "license": _text(item, "license") or "local-only",
        "collector_id": _text(item, "collector_id"),
        "exit_code": item.get("exit_code") if isinstance(item.get("exit_code"), int) else None,
    }
    return meta, raw


def _result(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise BundleError("Hibás results-elem", "Malformed results item")
    return {key: _text(item, key) or "" for key in ("collector_id", "variant_id", "runtime", "status", "message")}


def _list(bundle: dict, key: str) -> list:
    value = bundle.get(key, [])
    if not isinstance(value, list):
        raise BundleError(f"'{key}': lista szükséges", f"'{key}': a list is required")
    return value


def _text(item: dict, key: str, limit: int = _SHORT_TEXT, required: bool = False) -> str | None:
    value = item.get(key)
    if value is None or value == "":
        if required:
            raise BundleError(f"Hiányzó mező: {key}", f"Missing field: {key}")
        return None
    if not isinstance(value, str):
        raise BundleError(f"'{key}': szöveg szükséges", f"'{key}': text is required")
    return value[:limit]


# ----------------------------------------------------------- előnézet, mentés


def preview(conn: sqlite3.Connection, parsed: ParsedBundle) -> dict[str, Any]:
    """Mi történne véglegesítéskor – írás nélkül."""
    known = {row[0] for row in conn.execute("SELECT id FROM variants")}
    items, skipped = [], []
    for meta, raw in parsed.sources:
        if meta["variant_id"] not in known:
            skipped.append({"variant_id": meta["variant_id"], "kind": meta["kind"],
                            "reason_hu": "Ez a katalógusverzió nem ismeri a változatot",
                            "reason_en": "This catalog version does not know the variant"})
            continue
        latest = conn.execute(
            "SELECT sha256 FROM sources WHERE variant_id = ? AND dataset_id = ? AND kind = ? AND runtime = ?"
            " ORDER BY collected_at_utc DESC, id DESC LIMIT 1",
            (meta["variant_id"], parsed.dataset_id, meta["kind"], meta["runtime"])).fetchone()
        state = "new" if latest is None else "unchanged" if latest[0] == hashlib.sha256(raw).hexdigest() else "changed"
        items.append({"variant_id": meta["variant_id"], "kind": meta["kind"], "runtime": meta["runtime"],
                      "program_version": meta["program_version"], "state": state, "size_bytes": len(raw)})
    counts: dict[str, int] = {}
    for item in items:
        counts[item["state"]] = counts.get(item["state"], 0) + 1
    result_counts: dict[str, int] = {}
    for result in parsed.results:
        result_counts[result["status"]] = result_counts.get(result["status"], 0) + 1
    return {
        "machine": parsed.machine, "label": parsed.label, "dataset_id": parsed.dataset_id,
        "created_at_utc": parsed.created_at_utc, "producer": parsed.producer, "bundle_sha256": parsed.sha256,
        "counts": counts, "skipped": skipped, "collection_results": result_counts,
        "warnings": parsed.warnings, "warnings_en": parsed.warnings_en, "items": items,
    }


def commit(conn: sqlite3.Connection, parsed: ParsedBundle) -> dict[str, Any]:
    """Véglegesítés egy tranzakcióban: vagy minden forrás bekerül, vagy egy sem."""
    known = {row[0] for row in conn.execute("SELECT id FROM variants")}
    counts: dict[str, int] = {}
    with transaction(conn):
        conn.execute(
            "INSERT INTO datasets (id, kind, host_fingerprint, os, label, created_at) VALUES (?, 'imported', ?, ?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET label = excluded.label, os = excluded.os",
            (parsed.dataset_id, parsed.machine["fingerprint"], parsed.machine["os"], parsed.label, utc_now()))
        for meta, raw in parsed.sources:
            if meta["variant_id"] not in known:
                counts["skipped"] = counts.get("skipped", 0) + 1
                continue
            _, _, status = snapshots.save(conn, parsed.dataset_id, meta, raw)
            key = "changed" if status == "changed" else "unchanged" if status == "unchanged" else "new"
            counts[key] = counts.get(key, 0) + 1
        conn.execute(
            "INSERT INTO collection_runs (collector, started_at, finished_at, result, log) VALUES (?, ?, ?, ?, ?)",
            (f"import:{parsed.machine['fingerprint']}", utc_now(), utc_now(), json.dumps({"counts": counts}),
             json.dumps({"bundle_sha256": parsed.sha256, "label": parsed.label,
                         "created_at_utc": parsed.created_at_utc, "results": parsed.results[:2000]},
                        ensure_ascii=False)))
    return {"dataset_id": parsed.dataset_id, "label": parsed.label, "counts": counts}


def list_datasets(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT d.id, d.kind, d.label, d.os, d.host_fingerprint, d.created_at,"
        " (SELECT COUNT(*) FROM sources s WHERE s.dataset_id = d.id) AS source_count"
        " FROM datasets d ORDER BY d.kind, d.id")
    return [{**dict(row), "is_local": row["kind"] == "collected" and row["host_fingerprint"] == host_fingerprint()}
            for row in rows]


def delete_imported(conn: sqlite3.Connection, dataset_id: str) -> bool:
    """Importált adathalmaz törlése (forrásaival együtt). Más fajtát nem töröl."""
    with transaction(conn):
        cursor = conn.execute("DELETE FROM datasets WHERE id = ? AND kind = 'imported'", (dataset_id,))
    return cursor.rowcount > 0


class ImportManager:
    """Előnézett, még nem véglegesített csomagok rövid ideig a memóriában (lemezre nem írjuk).
    Csomagot (ParsedBundle) és tldr-kiadást (tldr.TldrRelease) egyaránt tárol."""

    def __init__(self) -> None:
        self._pending: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def stage(self, parsed: Any) -> str:
        with self._lock:
            self._expire()
            while len(self._pending) >= MAX_PENDING:
                self._pending.pop(next(iter(self._pending)))
            token = secrets.token_urlsafe(16)
            self._pending[token] = (time.monotonic(), parsed)
            return token

    def take(self, token: str) -> Any | None:
        with self._lock:
            self._expire()
            entry = self._pending.pop(token, None)
            return entry[1] if entry else None

    def _expire(self) -> None:
        limit = time.monotonic() - PREVIEW_TTL_S
        for key in [k for k, (t, _) in self._pending.items() if t < limit]:
            del self._pending[key]


# --------------------------------------------------------------- export


def exportable_datasets(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Csomagba írható adathalmazok: a helyben gyűjtött és az importált súgók."""
    rows = conn.execute(
        "SELECT d.id, d.kind, d.label, d.os,"
        " (SELECT COUNT(*) FROM sources s WHERE s.dataset_id = d.id) AS source_count"
        " FROM datasets d WHERE d.kind IN ('collected', 'imported') ORDER BY d.kind, d.id")
    return [dict(row) for row in rows]


def export_dataset(conn: sqlite3.Connection, dataset_id: str, producer_version: str) -> dict[str, Any]:
    """Egy gyűjtött vagy importált adathalmaz visszaírása `cmddeck-bundle` csomaggá.

    Célja a saját gépek közötti átvitel (pl. helyi CMDDeck → közös szerver), ezért a csomag
    'own_machines' típusú: eredeti súgót tartalmaz, közzétenni nem szabad. Változatonként,
    forrásfajtánként és futtatókörnyezetenként csak a legutóbbi érvényes forrás kerül bele.
    A gépnév nem kerül bele, csak a már tárolt ujjlenyomat.
    """
    row = conn.execute("SELECT id, kind, host_fingerprint, os, label FROM datasets WHERE id = ?",
                       (dataset_id,)).fetchone()
    if row is None or row["kind"] not in ("collected", "imported"):
        raise BundleError("Nincs ilyen gyűjtött vagy importált adathalmaz",
                          "No such collected or imported dataset")
    if not _FINGERPRINT.match(row["host_fingerprint"] or "") or row["os"] not in ("linux", "windows"):
        raise BundleError("Az adathalmaz gépadatai hiányosak, nem exportálható",
                          "The dataset's machine data is incomplete; it cannot be exported")
    machine: dict[str, Any] = {"fingerprint": row["host_fingerprint"], "os": row["os"],
                               "distro": row["os"], "distro_version": None, "pretty_name": None, "arch": None}
    prefix = f"imported-{row['host_fingerprint']}-"
    if row["kind"] == "imported" and row["id"].startswith(prefix):
        # Az import azonosítója és címkéje hordozza a disztribúciót és a verziót („Kali 2026.2”),
        # így a szerveren ugyanaz az adathalmaz-azonosító és címke jön létre.
        machine["distro"] = row["id"][len(prefix):] or row["os"]
        _, _, version = (row["label"] or "").partition(" ")
        machine["distro_version"] = version.strip() or None

    placeholders = ",".join("?" * len(VALID_STATUSES))
    rows = conn.execute(
        "SELECT s.* FROM sources s WHERE s.dataset_id = ? AND s.status IN (" + placeholders + ")"
        " AND s.id = (SELECT s2.id FROM sources s2 WHERE s2.dataset_id = s.dataset_id"
        "  AND s2.variant_id = s.variant_id AND s2.kind = s.kind AND s2.runtime = s.runtime"
        "  ORDER BY s2.collected_at_utc DESC, s2.id DESC LIMIT 1)"
        " ORDER BY s.variant_id, s.kind, s.runtime",
        (dataset_id, *sorted(VALID_STATUSES))).fetchall()
    sources = []
    for source in rows:
        raw = bytes(source["raw"])
        if len(raw) > MAX_SOURCE_BYTES:
            continue
        sources.append({
            "variant_id": source["variant_id"], "kind": source["kind"], "command": source["command"],
            "status": source["status"], "runtime": source["runtime"], "encoding": source["encoding"],
            "exit_code": source["exit_code"], "program_path": source["program_path"],
            "program_sha256": source["program_sha256"], "program_version": source["program_version"],
            "collected_at_utc": source["collected_at_utc"], "license": source["license"],
            "collector_id": source["collector_id"], "sha256": hashlib.sha256(raw).hexdigest(),
            "raw_b64": base64.b64encode(raw).decode("ascii"),
        })
    if len(sources) > MAX_SOURCES:
        raise BundleError(f"Túl sok forrás (legfeljebb {MAX_SOURCES})", f"Too many sources (at most {MAX_SOURCES})")
    from .bundle_format import EXPORT_OWN_MACHINES, NOTICE_HU
    return {
        "format": FORMAT, "format_version": FORMAT_VERSION, "export_type": EXPORT_OWN_MACHINES,
        "created_at_utc": utc_now(),
        "producer": {"name": "cmddeck-export", "version": producer_version},
        "machine": machine, "sources": sources, "results": [], "notice_hu": NOTICE_HU,
    }
