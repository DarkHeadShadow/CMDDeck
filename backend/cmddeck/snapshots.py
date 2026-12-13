"""Forrás-pillanatképek mentése változásfigyeléssel (terv 6.2/6).

Közös a helyi gyűjtésnek és az importnak: adathalmazonként, változatonként, forrás-
típusonként és futtatókörnyezetenként követjük a legutóbbi pillanatképet.

* azonos tartalom (SHA-256, vagy az illékony sorok nélkül azonos szöveg): 'unchanged';
* korábbi tartalomhoz visszatérés (A → B → A): nincs duplikátum, a régi sor lesz a legújabb;
* új tartalom: új sor + soros diff (doc_changes), és az ellenőrzött magyar szöveg
  „Újraellenőrzendő” állapotba kerül.
"""

from __future__ import annotations

import difflib
import hashlib
import re
import sqlite3
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

from . import catalog, parsing

MAX_DIFF_LINES = 4000


def save(conn: sqlite3.Connection, dataset_id: str, meta: dict[str, Any], raw: bytes,
         volatile_line_patterns: Iterable[str] = (), mark_recheck: bool = True) -> tuple[int, int | None, str]:
    """Pillanatkép mentése a hívó tranzakciójában. Visszaad: (forrás-id, változás-id, állapot),
    ahol az állapot 'unchanged', 'changed' vagy a meta['status'] (első pillanatkép).

    mark_recheck=False: a változás naplózódik, de a magyar szövegek és tesztelt példák
    nem lesznek újraellenőrzendők (pl. tldr-oldal: nem erre épülnek)."""
    key = (meta["variant_id"], dataset_id, meta["kind"], meta.get("runtime", ""))
    latest = conn.execute(
        "SELECT id, sha256, display_text, collected_at_utc FROM sources WHERE variant_id = ? AND dataset_id = ?"
        " AND kind = ? AND runtime = ? ORDER BY collected_at_utc DESC, id DESC LIMIT 1", key).fetchone()
    digest = hashlib.sha256(raw).hexdigest()
    if latest is not None and (latest["sha256"] == digest
                               or _same_content(volatile_line_patterns, latest["display_text"], raw, meta.get("encoding"))):
        return latest["id"], None, "unchanged"

    meta = dict(meta)
    if not meta.get("collected_at_utc"):
        # Windowson az óra felbontása ~15 ms: az új időt szigorúan az előző utánra toljuk,
        # hogy a „legújabb pillanatkép” sorrendje egyértelmű legyen.
        moment = datetime.now(timezone.utc)
        if latest is not None:
            moment = max(moment, datetime.fromisoformat(latest["collected_at_utc"]) + timedelta(microseconds=1))
        meta["collected_at_utc"] = moment.isoformat(timespec="microseconds")
    now = meta["collected_at_utc"]

    source_id = catalog.insert_source(conn, dataset_id, meta, raw)
    if source_id is None:
        row = conn.execute("SELECT id FROM sources WHERE variant_id = ? AND dataset_id = ? AND kind = ?"
                           " AND runtime = ? AND sha256 = ?", (*key, digest)).fetchone()
        source_id = row["id"]
        conn.execute("UPDATE sources SET collected_at_utc = ? WHERE id = ?", (now, source_id))
    if latest is None:
        return source_id, None, meta["status"]

    new_text = conn.execute("SELECT display_text FROM sources WHERE id = ?", (source_id,)).fetchone()[0]
    diff = list(difflib.unified_diff(latest["display_text"].splitlines(), new_text.splitlines(),
                                     "előző", "új", lineterm=""))[:MAX_DIFF_LINES]
    change_id = conn.execute(
        "INSERT INTO doc_changes (old_source_id, new_source_id, diff_text, detected_at) VALUES (?, ?, ?, ?)",
        (latest["id"], source_id, "\n".join(diff), datetime.now(timezone.utc).isoformat(timespec="seconds"))).lastrowid
    if not mark_recheck:
        return source_id, change_id, "changed"
    # A forrás változott: az erre épülő, már ellenőrzött magyar szöveg újraellenőrzendő.
    conn.execute("UPDATE explanations SET review_status = 'recheck' WHERE variant_id = ? AND review_status = 'reviewed'",
                 (meta["variant_id"],))
    conn.execute("UPDATE examples SET review_status = 'recheck' WHERE variant_id = ? AND review_status = 'tested'",
                 (meta["variant_id"],))
    return source_id, change_id, "changed"


def _same_content(patterns: Iterable[str], old_display: str, raw: bytes, encoding: str | None) -> bool:
    """Tartalmi egyezés az illékony sorok (pl. robocopy „Started :” időbélyeg) nélkül."""
    compiled = [re.compile(p) for p in patterns]
    if not compiled:
        return False
    new_display = parsing.display_copy(parsing.decode(raw, encoding)[0])

    def stable(text: str) -> list[str]:
        return [line for line in text.splitlines() if not any(p.search(line) for p in compiled)]

    return stable(old_display) == stable(new_display)
