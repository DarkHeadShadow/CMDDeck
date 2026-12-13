"""A hordozható gyűjtő (.pyz) összeállítása: `python -m cmddeck build-collector`.

A .pyz egy szabványos Python-zipalkalmazás: `python3 cmddeck-collector.pyz` futtatja.
Csak a standard könyvtárra épülő modulok kerülnek bele (lásd MODULES), plusz a
gyűjtőjegyzék. A zip-bejegyzések ideje rögzített, így azonos forrásból bitre azonos
fájl készül, és a SHA-256 összevethető a két gépen.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

# Csak standard könyvtárat használó modulok; az adatbázis, az API és a katalógusbetöltő NEM.
MODULES = (
    "__init__.py", "bundle_format.py", "parsing.py", "platform_info.py", "portable.py",
    "collectors/__init__.py", "collectors/contract.py", "collectors/runner.py", "collectors/adapters.py",
)
_FIXED_TIME = (2026, 1, 1, 0, 0, 0)
_MAIN = b"import sys\nfrom cmddeck.portable import main\nsys.exit(main())\n"


def build(package_dir: Path, registry: Path, out: Path) -> str:
    """A .pyz megírása; visszaadja a SHA-256-ját."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        _add(archive, "__main__.py", _MAIN)
        for module in MODULES:
            _add(archive, f"cmddeck/{module}", (package_dir / module).read_bytes())
        _add(archive, "cmddeck/collectors.json", registry.read_bytes())
    return hashlib.sha256(out.read_bytes()).hexdigest()


def _add(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=_FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3  # Unix: különben Windowson 0 lenne, és eltérne a SHA-256
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)
