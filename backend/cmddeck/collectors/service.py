"""Gyűjtési futások: gyűjtőjegyzék betöltése, eredmények mentése, változáskövetés.

Adatbiztonsági döntések (terv 6.2/4–6):

* A gép saját adathalmazt kap ('collected-<gép-ujjlenyomat>'), így a katalógus és a
  próbaadat sosem keveredik a helyben ellenőrzött forrással.
* Sikertelen gyűjtés (időtúllépés, túlméret, hiba, nincs telepítve …) CSAK a
  collection_results naplóba kerül; a korábbi érvényes forrást semmi sem írja felül.
* Azonos tartalom (SHA-256) nem duplikálódik: 'unchanged' eredmény lesz belőle.
* Megváltozott tartalom: új pillanatkép + soros diff (doc_changes), és a változathoz
  tartozó, már ellenőrzött magyar szöveg „Újraellenőrzendő” állapotba kerül.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path

from .. import catalog, platform_info, snapshots
from ..db import transaction, utc_now
from . import adapters
from .contract import FAILURE_STATUSES, VALID_STATUSES, CollectorSpec, Outcome, SpecError

CollectFn = Callable[[CollectorSpec], list[Outcome]]


class CollectionBusy(RuntimeError):
    """Már fut egy gyűjtés; párhuzamos futást nem indítunk."""


# ------------------------------------------------------------ gyűjtőjegyzék


def load_specs(catalog_dir: Path, conn: sqlite3.Connection | None = None) -> dict[str, CollectorSpec]:
    """A catalog/collectors.json beolvasása és ellenőrzése.

    Hibakezelés: bármely hibás bejegyzés az egész jegyzéket elutasítja (CatalogError),
    mert egy félig betöltött jegyzékkel nem lehetne megmondani, mi fut és mi nem.
    """
    path = catalog_dir / "collectors.json"
    if not path.exists():
        return {}
    data = catalog._read_versioned(path)
    specs: dict[str, CollectorSpec] = {}
    known_variants = {row[0] for row in conn.execute("SELECT id FROM variants")} if conn else None
    for item in data.get("collectors", []):
        try:
            spec = CollectorSpec.from_dict(item)
        except SpecError as error:
            raise catalog.CatalogError(str(error)) from error
        if spec.id in specs:
            raise catalog.CatalogError(f"{spec.id}: ismétlődő gyűjtőazonosító")
        if known_variants is not None and spec.variant_id not in known_variants:
            raise catalog.CatalogError(f"{spec.id}: ismeretlen változat: {spec.variant_id}")
        specs[spec.id] = spec
    return specs


def specs_for_this_os(specs: dict[str, CollectorSpec]) -> list[CollectorSpec]:
    current = platform_info.running_os()
    return [spec for spec in specs.values() if spec.os == current]


# ------------------------------------------------------------------- futás


def host_dataset(conn: sqlite3.Connection) -> str:
    fingerprint = platform_info.host_fingerprint()
    dataset_id = f"collected-{fingerprint}"
    conn.execute(
        "INSERT OR IGNORE INTO datasets (id, kind, host_fingerprint, os, label, created_at)"
        " VALUES (?, 'collected', ?, ?, ?, ?)",
        (dataset_id, fingerprint, platform_info.running_os(), "Helyben gyűjtött súgó", utc_now()),
    )
    return dataset_id


def start_run(conn: sqlite3.Connection, specs: Iterable[CollectorSpec]) -> int:
    ids = [spec.id for spec in specs]
    with transaction(conn):
        cursor = conn.execute("INSERT INTO collection_runs (collector, started_at, log) VALUES (?, ?, ?)",
                              ("local", utc_now(), json.dumps({"collectors": ids})))
    return int(cursor.lastrowid)


def execute_run(conn: sqlite3.Connection, run_id: int, specs: list[CollectorSpec],
                collect: CollectFn = adapters.collect) -> dict[str, int]:
    """A futás végrehajtása; minden gyűjtő eredménye külön tranzakcióban kerül mentésre,
    így egy későbbi hiba nem veszi el a már elkészült eredményeket."""
    counts: Counter[str] = Counter()
    try:
        for spec in specs:
            if not spec.reviewed_side_effects:
                # Csak átnézett mellékhatású bejegyzés futhat (terv 6.2/2).
                outcomes = [Outcome("not_collectable", message="A mellékhatások nincsenek átnézve; nem futtatjuk")]
            else:
                try:
                    outcomes = collect(spec)
                except Exception as error:  # noqa: BLE001 – egy gyűjtő hibája nem állítja le a futást
                    outcomes = [Outcome("error", message=f"Belső hiba: {type(error).__name__}: {error}")]
            for outcome in outcomes:
                counts[store_outcome(conn, run_id, spec, outcome)] += 1
        result = "finished"
    except Exception:
        result = "failed"
        raise
    finally:
        with transaction(conn):
            conn.execute("UPDATE collection_runs SET finished_at = ?, result = ? WHERE id = ?",
                         (utc_now(), json.dumps({"state": result, "counts": dict(counts)}), run_id))
    return dict(counts)


def store_outcome(conn: sqlite3.Connection, run_id: int, spec: CollectorSpec, outcome: Outcome) -> str:
    """Egy eredmény mentése. Visszaadja a naplózott állapotot (pl. 'unchanged')."""
    with transaction(conn):
        if outcome.status in FAILURE_STATUSES or outcome.status not in VALID_STATUSES:
            status = outcome.status if outcome.status in FAILURE_STATUSES else "error"
            _log(conn, run_id, spec, outcome.runtime, status, outcome.message)
            return status
        dataset_id = host_dataset(conn)
        source_id, change_id, status = _save_valid(conn, dataset_id, spec, outcome)
        _log(conn, run_id, spec, outcome.runtime, status, outcome.message, source_id, change_id)
        return status


def _save_valid(conn: sqlite3.Connection, dataset_id: str, spec: CollectorSpec,
                outcome: Outcome) -> tuple[int, int | None, str]:
    meta = {
        "variant_id": spec.variant_id, "kind": spec.kind, "command": spec.display_command(),
        "status": outcome.status, "runtime": outcome.runtime, "encoding": outcome.encoding,
        "program_path": outcome.program_path, "program_sha256": outcome.program_sha256,
        "program_version": outcome.program_version, "exit_code": outcome.exit_code,
        "license": spec.extra.get("license", "local-only"), "collector_id": spec.id,
    }
    return snapshots.save(conn, dataset_id, meta, outcome.raw, spec.extra.get("volatile_line_patterns", ()))


def _log(conn: sqlite3.Connection, run_id: int, spec: CollectorSpec, runtime: str, status: str,
         message: str, source_id: int | None = None, change_id: int | None = None) -> None:
    # A 'changed' a naplóban 'ok'-ként szerepel, a változást a change_id jelzi.
    stored = "ok" if status == "changed" else status
    conn.execute(
        "INSERT INTO collection_results (run_id, collector_id, variant_id, runtime, status, message,"
        " source_id, change_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (run_id, spec.id, spec.variant_id, runtime, stored, message[:2000], source_id, change_id, utc_now()),
    )


# --------------------------------------------------------------- lekérdezés


def run_report(conn: sqlite3.Connection, run_id: int) -> dict | None:
    run = conn.execute("SELECT * FROM collection_runs WHERE id = ?", (run_id,)).fetchone()
    if run is None:
        return None
    results = [dict(row) for row in conn.execute(
        "SELECT collector_id, variant_id, runtime, status, message, source_id, change_id"
        " FROM collection_results WHERE run_id = ? ORDER BY id", (run_id,))]
    return {
        "id": run["id"], "started_at": run["started_at"], "finished_at": run["finished_at"],
        "running": run["finished_at"] is None,
        "result": json.loads(run["result"]) if run["result"] else None,
        "results": results,
    }


def recent_changes(conn: sqlite3.Connection, limit: int = 50, pending_only: bool = False) -> list[dict]:
    """Dokumentációváltozások, a legújabb elöl, programnévvel és +/− sorszámmal."""
    where = "WHERE c.acknowledged_at IS NULL" if pending_only else ""
    rows = conn.execute(
        "SELECT c.id, c.old_source_id, c.new_source_id, c.detected_at, c.acknowledged_at, c.diff_text,"
        " s.variant_id, s.kind, s.runtime, s.program_version, t.name AS tool_name, v.os"
        " FROM doc_changes c JOIN sources s ON s.id = c.new_source_id"
        " JOIN variants v ON v.id = s.variant_id JOIN tools t ON t.id = v.tool_id"
        f" {where} ORDER BY c.id DESC LIMIT ?", (limit,))
    result = []
    for row in rows:
        item = dict(row)
        lines = item.pop("diff_text").splitlines()
        item["added"] = sum(1 for l in lines if l.startswith("+") and not l.startswith("+++"))
        item["removed"] = sum(1 for l in lines if l.startswith("-") and not l.startswith("---"))
        result.append(item)
    return result


def change_detail(conn: sqlite3.Connection, change_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM doc_changes WHERE id = ?", (change_id,)).fetchone()
    return dict(row) if row else None


def acknowledge_change(conn: sqlite3.Connection, change_id: int) -> bool:
    """Tudomásulvétel: csak jelölés, a diff és a pillanatképek megmaradnak.
    A magyar szöveg „Újraellenőrzendő” állapotát ez NEM törli – azt a szöveg
    átnézése után az ellenőrző állítja vissza."""
    with transaction(conn):
        cursor = conn.execute("UPDATE doc_changes SET acknowledged_at = COALESCE(acknowledged_at, ?) WHERE id = ?",
                              (utc_now(), change_id))
    return cursor.rowcount > 0


# ------------------------------------------------------------ háttérfutás


class CollectionManager:
    """Egyszerre legfeljebb egy háttérgyűjtés. Saját adatbázis-kapcsolatot nyit, mert az
    sqlite3-kapcsolat szálak között nem osztható meg biztonságosan."""

    def __init__(self, connect: Callable[[], sqlite3.Connection], specs: dict[str, CollectorSpec],
                 collect: CollectFn = adapters.collect) -> None:
        self._connect = connect
        self.specs = specs
        self._collect = collect
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def available(self) -> list[CollectorSpec]:
        return specs_for_this_os(self.specs)

    def start(self, conn: sqlite3.Connection, ids: list[str] | None) -> int:
        """Ellenőrzés és indítás. Ismeretlen vagy más OS-re szóló azonosító: KeyError."""
        allowed = {spec.id: spec for spec in self.available()}
        if ids is None:
            chosen = list(allowed.values())
        else:
            unknown = [i for i in ids if i not in allowed]
            if unknown:
                raise KeyError(", ".join(unknown))
            chosen = [allowed[i] for i in dict.fromkeys(ids)]
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise CollectionBusy("Már fut egy gyűjtés")
            run_id = start_run(conn, chosen)
            self._thread = threading.Thread(target=self._work, args=(run_id, chosen), daemon=True,
                                            name=f"cmddeck-collect-{run_id}")
            self._thread.start()
        return run_id

    def wait(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def _work(self, run_id: int, specs: list[CollectorSpec]) -> None:
        conn = self._connect()
        try:
            execute_run(conn, run_id, specs, self._collect)
        finally:
            conn.close()
