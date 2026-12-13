"""A gyűjtők közös szerződése (terv 6.2).

Egy gyűjtőbejegyzés (CollectorSpec) a katalógusban rögzíti, PONTOSAN mit futtatunk:
a programot, a teljes argumentumlistát, az elfogadott kilépési kódokat és a
csatornát. A gyűjtő ezen kívül semmit nem futtat, nincs találgatás, nincs
felhasználói bemenet, és shell-értelmezés is csak a rögzített CMD-sablonnál van.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

SOURCE_KINDS = {"man", "info", "program_help", "bash_help", "cmd_help", "ps_get_help", "pydoc", "docker_help"}
CHANNELS = {"stdout", "stderr", "both"}
# PowerShell-parancsnév: Ige-Főnév alak. A PowerShell-adapter ezt illeszti a rögzített
# szkriptbe, ezért szigorúan ellenőrizzük – idézőjel vagy pontosvessző nem lehet benne.
_CMDLET_NAME = re.compile(r"^[A-Z][a-z]+-[A-Za-z][A-Za-z0-9]*$")

DEFAULT_TIMEOUT_S = 10.0
DEFAULT_MAX_BYTES = 2 * 1024 * 1024

# Gyűjtési eredmény-állapotok. A sikeresek forrást hoznak létre, a többi csak naplózódik.
VALID_STATUSES = {"ok", "help_not_updated"}
FAILURE_STATUSES = {"not_installed", "not_collectable", "timeout", "too_large", "error"}


class SpecError(ValueError):
    """Érvénytelen gyűjtőbejegyzés a katalógusban."""


@dataclass(frozen=True)
class CollectorSpec:
    id: str
    variant_id: str
    os: str
    kind: str
    requires: str                     # ennek a programnak kell léteznie (különben: not_installed)
    argv: tuple[str, ...] = ()        # a futtatott parancs; PowerShellnél üres (a cmdlet adja)
    cmdlet: str | None = None         # csak ps_get_help
    channel: str = "stdout"
    accept_exit: frozenset[int] = frozenset({0})
    env: tuple[tuple[str, str], ...] = ()
    version_argv: tuple[str, ...] = ()
    version_pattern: str | None = None
    reviewed_side_effects: bool = False
    timeout_s: float = DEFAULT_TIMEOUT_S
    max_bytes: int = DEFAULT_MAX_BYTES
    note_hu: str = ""
    extra: dict[str, Any] = field(default_factory=dict, compare=False, hash=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CollectorSpec":
        for key in ("id", "variant_id", "os", "kind", "requires"):
            if not data.get(key):
                raise SpecError(f"Gyűjtőbejegyzés: hiányzó '{key}' ({data.get('id')})")
        if data["os"] not in ("linux", "windows"):
            raise SpecError(f"{data['id']}: ismeretlen os")
        if data["kind"] not in SOURCE_KINDS:
            raise SpecError(f"{data['id']}: ismeretlen forrástípus: {data['kind']}")
        channel = data.get("channel", "stdout")
        if channel not in CHANNELS:
            raise SpecError(f"{data['id']}: ismeretlen csatorna: {channel}")
        if data["kind"] == "ps_get_help":
            if not _CMDLET_NAME.match(data.get("cmdlet", "")):
                raise SpecError(f"{data['id']}: érvénytelen cmdlet-név")
        elif not data.get("argv"):
            raise SpecError(f"{data['id']}: hiányzó argv")
        if not all(isinstance(a, str) for a in data.get("argv", [])):
            raise SpecError(f"{data['id']}: az argv csak szöveg lehet")
        for pattern in [data.get("version_pattern"), *data.get("not_collectable_patterns", []),
                        *data.get("volatile_line_patterns", [])]:
            if pattern is not None:
                try:
                    re.compile(pattern)
                except re.error as error:
                    raise SpecError(f"{data['id']}: hibás minta: {error}") from error
        return cls(
            id=data["id"],
            variant_id=data["variant_id"],
            os=data["os"],
            kind=data["kind"],
            requires=data["requires"],
            argv=tuple(data.get("argv", ())),
            cmdlet=data.get("cmdlet"),
            channel=channel,
            accept_exit=frozenset(data.get("accept_exit", [0])),
            env=tuple(sorted(data.get("env", {}).items())),
            version_argv=tuple(data.get("version_argv", ())),
            version_pattern=data.get("version_pattern"),
            reviewed_side_effects=bool(data.get("reviewed_side_effects", False)),
            timeout_s=float(data.get("timeout_s", DEFAULT_TIMEOUT_S)),
            max_bytes=int(data.get("max_bytes", DEFAULT_MAX_BYTES)),
            note_hu=data.get("note_hu", ""),
            extra={
                # Ismert, PATH-on kívüli telepítési helyek (terv 6.2/3), pl. Windows-programok.
                "fixed_paths": tuple(data.get("fixed_paths", ())),
                # Ha a kimenet ilyen mintát tartalmaz (pl. „rendszergazda kell”), a súgó
                # ezen a gépen nem gyűjthető – ez nem hiba és nem érvényes forrás.
                "not_collectable_patterns": tuple(data.get("not_collectable_patterns", ())),
                # "oem": a Windows-konzol kódlapja; egyébként a megadott kódolás vagy UTF-8.
                "encoding": data.get("encoding"),
                # Futásonként változó sorok (pl. robocopy „Started : <időpont>”). A nyers
                # bájtokat változatlanul tároljuk; csak a változásfigyelés hagyja figyelmen kívül.
                "volatile_line_patterns": tuple(data.get("volatile_line_patterns", ())),
                "license": data.get("license", "local-only"),
                # Kilépési kód, amely azt jelenti: ehhez a programhoz nincs súgó (pl. man: 16 =
                # „No manual entry”). Ez a terv szerinti „hiányzó súgó”, nem hiba.
                "missing_help_exit": frozenset(data.get("missing_help_exit", ())),
            },
        )

    def display_command(self) -> str:
        """A futtatott parancs olvasható alakja (a forrás 'command' mezőjébe)."""
        if self.kind == "ps_get_help":
            return f"Get-Help -Name {self.cmdlet} -Full"
        return " ".join(f'"{a}"' if " " in a else a for a in self.argv)


@dataclass
class Outcome:
    """Egy gyűjtő egy futtatókörnyezetben elért eredménye.

    A PowerShell-gyűjtő egy bejegyzésből több eredményt ad (5.1 és 7), ezért a
    futtatókörnyezet (runtime) az eredmény része, és a forrás azonosítójába is bekerül.
    """
    status: str
    raw: bytes = b""
    encoding: str | None = None
    runtime: str = ""
    exit_code: int | None = None
    program_path: str | None = None
    program_sha256: str | None = None
    program_version: str | None = None
    message: str = ""
