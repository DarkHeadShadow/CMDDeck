"""Hordozható gyűjtő-exportáló (terv 6.2/9): `python3 cmddeck-collector.pyz [--out fájl]`.

Kalin (és bármely gépen, ahol nem fut a teljes CMDDeck) a beépített gyűjtőjegyzék
rögzített súgóparancsait futtatja ugyanazzal a korlátozott futtatóval, és egyetlen
`cmddeck-bundle` JSON-fájlt ír. Hálózatot nem használ, semmit nem telepít, adatbázist
nem nyit. A csomagot a fő alkalmazás importálja; ott „importált (Kali 2026.2)” jelzést
kap, sosem „helyben ellenőrzött”-et.

Függőség: csak a Python standard könyvtára (Python 3.9+). Ez a fájl, a collectors csomag
(contract, runner, adapters), a parsing, a platform_info és a bundle_format kerül a .pyz-be.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import pkgutil
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .bundle_format import EXPORT_OWN_MACHINES, FORMAT, FORMAT_VERSION, NOTICE_HU, machine_label
from .collectors import adapters
from .collectors.contract import VALID_STATUSES, CollectorSpec
from .platform_info import host_fingerprint, running_os

REGISTRY_RESOURCE = "collectors.json"


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 9):
        print("A hordozható gyűjtőhöz Python 3.9 vagy újabb kell.", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(prog="cmddeck-collector",
                                     description="CMDDeck hordozható súgógyűjtő (hálózat nélkül).")
    parser.add_argument("--out", type=Path, help="kimeneti csomagfájl (alapértelmezés: a mostani mappában)")
    parser.add_argument("--only", nargs="+", metavar="ID", help="csak ezek a gyűjtők")
    parser.add_argument("--list", action="store_true", help="a futtatható gyűjtők listája, futtatás nélkül")
    args = parser.parse_args(argv)

    raw_registry = load_registry_bytes()
    specs = [s for s in parse_registry(raw_registry) if s.os == running_os()]
    if args.only:
        unknown = set(args.only) - {s.id for s in specs}
        if unknown:
            print(f"Ismeretlen vagy más rendszerre szóló gyűjtő: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        specs = [s for s in specs if s.id in set(args.only)]
    if args.list:
        for spec in specs:
            print(f"{spec.id:<28} {spec.display_command()}")
        return 0

    machine = machine_info()
    bundle = collect_bundle(specs, machine, hashlib.sha256(raw_registry).hexdigest(), progress=_progress)
    out = args.out or Path(f"cmddeck-{machine.get('distro') or machine['os']}-{machine['fingerprint']}-"
                           f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.cmddeck.json")
    write_private(out, json.dumps(bundle, ensure_ascii=False, indent=1).encode("utf-8"))
    counts: dict[str, int] = {}
    for result in bundle["results"]:
        counts[result["status"]] = counts.get(result["status"], 0) + 1
    print(f"Kész: {out} · {len(bundle['sources'])} forrás · {counts}", file=sys.stderr)
    print(NOTICE_HU, file=sys.stderr)
    return 0


def load_registry_bytes() -> bytes:
    """A gyűjtőjegyzék: a .pyz-be csomagolt példány, fejlesztéskor a catalog mappából."""
    try:
        data = pkgutil.get_data(__package__ or "cmddeck", REGISTRY_RESOURCE)
    except OSError:
        data = None
    if data is None:
        # Fejlesztői futtatás (python -m cmddeck.portable): a projekt catalog mappája.
        data = (Path(__file__).resolve().parents[2] / "catalog" / REGISTRY_RESOURCE).read_bytes()
    return data


def parse_registry(raw: bytes) -> list[CollectorSpec]:
    data = json.loads(raw.decode("utf-8-sig"))
    return [CollectorSpec.from_dict(item) for item in data["collectors"]]


def machine_info() -> dict:
    """Gépadatok a csomaghoz. A gépnév NEM kerül bele, csak az ujjlenyomata."""
    info = {"fingerprint": host_fingerprint(), "os": running_os(), "distro": None,
            "distro_version": None, "pretty_name": None, "arch": platform.machine()}
    if running_os() == "linux":
        try:
            release = platform.freedesktop_os_release()
        except OSError:
            release = {}
        info.update(distro=release.get("ID"), distro_version=release.get("VERSION_ID"),
                    pretty_name=release.get("PRETTY_NAME"))
    else:
        info.update(distro="windows", distro_version=platform.version(), pretty_name=f"Windows {platform.release()}")
    return info


def collect_bundle(specs: list[CollectorSpec], machine: dict, registry_sha256: str,
                   collect=adapters.collect, progress=lambda *_: None) -> dict:
    """A gyűjtők futtatása és a csomag összeállítása (adatbázis nélkül).

    Csak átnézett mellékhatású bejegyzés fut (terv 6.2/2). Érvényes eredményből forrás
    lesz; a többi állapot (nincs telepítve, időtúllépés …) csak a results listába kerül.
    """
    sources, results = [], []
    for index, spec in enumerate(specs, start=1):
        progress(index, len(specs), spec.id)
        if not spec.reviewed_side_effects:
            results.append(_result(spec, "", "not_collectable", "A mellékhatások nincsenek átnézve"))
            continue
        try:
            outcomes = collect(spec)
        except Exception as error:  # noqa: BLE001 – egy gyűjtő hibája nem állítja le a csomagot
            outcomes = []
            results.append(_result(spec, "", "error", f"Belső hiba: {type(error).__name__}"))
        for outcome in outcomes:
            results.append(_result(spec, outcome.runtime, outcome.status, outcome.message))
            if outcome.status in VALID_STATUSES:
                sources.append({
                    "variant_id": spec.variant_id, "kind": spec.kind, "command": spec.display_command(),
                    "status": outcome.status, "runtime": outcome.runtime, "encoding": outcome.encoding,
                    "exit_code": outcome.exit_code, "program_path": outcome.program_path,
                    "program_sha256": outcome.program_sha256, "program_version": outcome.program_version,
                    "collected_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "license": spec.extra.get("license", "local-only"), "collector_id": spec.id,
                    "sha256": hashlib.sha256(outcome.raw).hexdigest(),
                    "raw_b64": base64.b64encode(outcome.raw).decode("ascii"),
                })
    return {
        "format": FORMAT, "format_version": FORMAT_VERSION, "export_type": EXPORT_OWN_MACHINES,
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "producer": {"name": "cmddeck-collector", "version": __version__, "registry_sha256": registry_sha256},
        "machine": {**machine, "label": machine_label(machine)},
        "sources": sources, "results": results, "notice_hu": NOTICE_HU,
    }


def _result(spec: CollectorSpec, runtime: str, status: str, message: str) -> dict:
    return {"collector_id": spec.id, "variant_id": spec.variant_id, "runtime": runtime,
            "status": status, "message": message[:500]}


def write_private(path: Path, data: bytes) -> None:
    """A csomag eredeti súgót és programútvonalakat tartalmaz: csak a tulajdonos olvashatja.
    Platformfüggő: Linuxon 0600; Windowson a felhasználói mappa jogai érvényesek."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def _progress(index: int, total: int, collector_id: str) -> None:
    print(f"[{index}/{total}] {collector_id}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    sys.exit(main())
