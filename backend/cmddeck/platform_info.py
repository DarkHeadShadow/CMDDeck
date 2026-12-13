"""Platformfüggő adatok: adatkönyvtár, futtató rendszer, gépazonosító."""

from __future__ import annotations

import hashlib
import os
import platform
import socket
import sys
from pathlib import Path

# A hordozható (ZIP) kiadás jelzőfájlja az exe mellett. Ha megvan, az adatok
# az exe melletti data mappába kerülnek, a gépen semmi más nem változik.
PORTABLE_MARKER = "portable.txt"


def data_dir() -> Path:
    """Felhasználói adatkönyvtár (terv 12. fejezet).

    - CMDDECK_DATA_DIR: elsőbbséget kap (tesztek, egyedi elhelyezés).
    - Hordozható kiadás: az exe melletti portable.txt esetén <exe mappa>\\data.
    - Windows: %LOCALAPPDATA%\\CMDDeck – felhasználónkénti, rendszergazdai jog nem kell.
    - Linux: $XDG_DATA_HOME/cmddeck, alapból ~/.local/share/cmddeck (XDG-szabvány).
    """
    override = os.environ.get("CMDDECK_DATA_DIR")
    if override:
        return Path(override)
    portable = portable_data_dir()
    if portable:
        return portable
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "CMDDeck"
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "cmddeck"


def portable_data_dir(exe_dir: Path | None = None) -> Path | None:
    """Hordozható mód: a csomagolt exe mellett álló portable.txt esetén <exe>/data.

    Csak csomagolt (PyInstaller) futásnál nézzük automatikusan; fejlesztői
    futásnál a python.exe mappája nem lehet adatkönyvtár.
    """
    if exe_dir is None:
        if not getattr(sys, "frozen", False):
            return None
        exe_dir = Path(sys.executable).resolve().parent
    return exe_dir / "data" if (exe_dir / PORTABLE_MARKER).is_file() else None


def running_os() -> str:
    return "windows" if os.name == "nt" else "linux"


def running_distro() -> str | None:
    """Debian / Ubuntu / Kali az /etc/os-release ID mezőjéből; máshol None."""
    if running_os() != "linux":
        return None
    try:
        distro = platform.freedesktop_os_release().get("ID")
    except OSError:
        return None
    return distro if distro in {"debian", "ubuntu", "kali"} else None


def host_fingerprint() -> str:
    """A gépnév SHA-256 előtagja; ebből dől el a „helyben ellenőrzött” jelzés.

    Platformfüggő: Windowson a COMPUTERNAME (NetBIOS-név) a forrás, mert a
    PowerShell-gyűjtő ezt látja; a DNS-név eltérhet tőle. Kisbetűsítünk, mert
    a gépnév kis-/nagybetűje rendszerenként eltérően jelenik meg.
    """
    if os.name == "nt":
        name = (os.environ.get("COMPUTERNAME") or socket.gethostname()).lower()
        return hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]
    # Linux: a gépnév mellé az /etc/machine-id is bekerül. Mért eset: WSL alatt minden
    # disztribúció (Kali, Ubuntu) a Windows gépnevét örökli, így csak a gépnévből azonos
    # ujjlenyomat lenne – a machine-id viszont telepítésenként egyedi.
    name = socket.gethostname().lower()
    try:
        machine_id = Path("/etc/machine-id").read_text(encoding="ascii").strip()
    except OSError:
        machine_id = ""
    return hashlib.sha256(f"{name}|{machine_id}".encode("utf-8")).hexdigest()[:16]
