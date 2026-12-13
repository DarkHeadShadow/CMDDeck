"""Helyi igazolás: mi szerepel a gépen gyűjtött súgóban (terv 5. fejezet és 6.2/9).

„Igazolt” egy kapcsoló vagy érték, ha a **ezen a gépen** gyűjtött, érvényes forrás
(ok vagy help_not_updated állapot) tartalmazza. Próbaadat, katalógus vagy más gépről
importált forrás sosem igazol – ezek csak tájékoztatnak.

Ha egy változathoz nincs helyi forrás, nincs mihez mérni: az eredmény „nem igazolható”
(None), nem „hiányzik” (False). A felület a kettőt külön jelzi.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from .platform_info import host_fingerprint

# Windowson a CMD-kapcsolók (/S = /s) és a PowerShell-paraméterek (-Recurse = -recurse)
# kis- és nagybetűre érzéketlenek; Linuxon a -h és a -H két külön kapcsoló.
_CASE_INSENSITIVE_SHELLS = {"cmd", "powershell"}


@dataclass
class Evidence:
    case_sensitive: bool
    sources: list[dict[str, Any]] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    forms: set[str] = field(default_factory=set)

    @property
    def available(self) -> bool:
        return bool(self.sources)

    def _norm(self, value: str) -> str:
        return value if self.case_sensitive else value.lower()

    def has_flag(self, flag: str) -> bool | None:
        """A kapcsoló szerepel-e a helyi forrás kapcsolólistájában vagy szövegében.

        A szöveges keresés csak tartalék (pl. a szintaxissorban említett, de külön
        sorban nem leírt kapcsoló); határolókkal, hogy a -o ne illeszkedjen a --output-ra.
        """
        if not self.available:
            return None
        if self._norm(flag) in self.forms:
            return True
        return self.has_token(flag)

    def has_token(self, token: str) -> bool | None:
        """Érték (pl. lsblk-oszlop: UUID, FSUSE%) önálló szóként szerepel-e a forrásban."""
        if not self.available:
            return None
        flags = 0 if self.case_sensitive else re.IGNORECASE
        pattern = re.compile(rf"(?<![\w%/\-]){re.escape(token)}(?![\w%])", flags)
        return any(pattern.search(text) for text in self.texts)

    def describe(self) -> list[dict[str, Any]]:
        return self.sources


def flag_forms(flag: str) -> list[str]:
    """Katalógusbeli kiemelt kapcsoló alakjai: '-o, --output' → ['-o', '--output'].
    Az értékrészt levágjuk: '-p proto' → '-p', '/r:n' → '/r', '--color=auto' → '--color'."""
    forms = []
    for part in re.split(r"[,\s]+", flag):
        if part.startswith(("-", "/")):
            forms.append(re.split(r"[:=]", part, maxsplit=1)[0] if len(part) > 2 else part)
    return forms


def for_variant(conn: sqlite3.Connection, variant_id: str) -> Evidence:
    variant = conn.execute("SELECT shell FROM variants WHERE id = ?", (variant_id,)).fetchone()
    evidence = Evidence(case_sensitive=(variant is None or variant["shell"] not in _CASE_INSENSITIVE_SHELLS))
    # Forrástípusonként és futtatókörnyezetenként a legfrissebb helyi pillanatkép.
    rows = conn.execute(
        "SELECT s.id, s.kind, s.runtime, s.command, s.program_version, s.collected_at_utc, s.display_text"
        " FROM sources s JOIN datasets d ON d.id = s.dataset_id"
        " WHERE s.variant_id = ? AND d.kind = 'collected' AND d.host_fingerprint = ?"
        " AND s.status IN ('ok', 'help_not_updated')"
        " AND s.collected_at_utc = (SELECT MAX(s2.collected_at_utc) FROM sources s2"
        "   WHERE s2.variant_id = s.variant_id AND s2.dataset_id = s.dataset_id"
        "   AND s2.kind = s.kind AND s2.runtime = s.runtime)"
        " ORDER BY s.kind, s.runtime", (variant_id, host_fingerprint())).fetchall()
    for row in rows:
        evidence.sources.append({k: row[k] for k in ("id", "kind", "runtime", "command", "program_version",
                                                     "collected_at_utc")})
        evidence.texts.append(row["display_text"])
        for option in conn.execute("SELECT short_form, long_form FROM options WHERE source_id = ?", (row["id"],)):
            evidence.forms.update(evidence._norm(f) for f in (option["short_form"], option["long_form"]) if f)
    return evidence
