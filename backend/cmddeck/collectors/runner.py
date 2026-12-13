"""Korlátozott folyamatfuttatás: rögzített argv, időkorlát, méretkorlát, tiszta környezet.

Itt van a gyűjtő összes platformfüggő része: a környezeti változók, a programkeresés,
a folyamatfa leállítása és a Windows konzol-kódlapja.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

IS_WINDOWS = os.name == "nt"

# Windows: ezek a változók kellenek a programok és a PowerShell működéséhez. A
# PSModulePath-t szándékosan NEM adjuk át: ha a CMDDecket PowerShell 7-ből indították,
# az ő modulútvonala a 5.1-be is átszivárogna, és ott rossz modulokat töltene be.
_WINDOWS_PASSTHROUGH = (
    "SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "USERPROFILE",
    "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES",
    "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES", "SYSTEMDRIVE", "USERNAME",
    "COMPUTERNAME", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS",
)
_POSIX_DEFAULT_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


@dataclass
class ProcessResult:
    status: str               # ok | timeout | too_large | not_collectable
    stdout: bytes
    stderr: bytes
    exit_code: int | None
    message: str = ""


def clean_environment(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Minimális, kiszámítható környezet a súgóparancsokhoz.

    Lapozó és interaktív kérdés nélkül gyűjtünk (terv 6.2/4): minden ismert lapozót
    'cat'-re állítunk, a terminált 'dumb'-ra, a színeket kikapcsoljuk. Linuxon LC_ALL=C
    adja a stabil, angol nyelvű és fordítás nélküli kimenetet.
    """
    if IS_WINDOWS:
        env = {k: v for k, v in os.environ.items() if k.upper() in _WINDOWS_PASSTHROUGH}
    else:
        env = {
            "PATH": os.environ.get("PATH") or _POSIX_DEFAULT_PATH,
            "HOME": os.environ.get("HOME", "/"),
            "LC_ALL": "C",
            "LANG": "C",
        }
    env.update({"TERM": "dumb", "PAGER": "cat", "MANPAGER": "cat", "GIT_PAGER": "cat",
                "NO_COLOR": "1", "COLUMNS": "100", "MANWIDTH": "100"})
    env.update(extra or {})
    return env


def find_program(name: str, env: dict[str, str]) -> str | None:
    """A program feloldott, abszolút útvonala a PATH-on (Windowson PATHEXT-tel)."""
    found = shutil.which(name, path=env.get("PATH"))
    return str(Path(found).resolve()) if found else None


def file_sha256(path: str) -> str | None:
    """A program bináris fájljának SHA-256 értéke (terv 6.2/3).

    Hibakezelés: Windowson a WindowsApps alatti végrehajtási álnevek (pl. pwsh.exe)
    nem olvashatók közvetlenül; ilyenkor None, és a gyűjtés ettől még folytatódik.
    """
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def oem_encoding() -> str | None:
    """Windows: a konzol OEM-kódlapja (pl. cp852). A CMD-programok csőbe írt kimenete
    ezt használja; Linuxon és ismeretlen esetben None (ott UTF-8 a feltételezés)."""
    if not IS_WINDOWS:
        return None
    import ctypes

    return f"cp{ctypes.windll.kernel32.GetOEMCP()}"


def run_limited(argv: list[str], env: dict[str, str], timeout_s: float, max_bytes: int) -> ProcessResult:
    """Futtatás shell nélkül, bemenet nélkül, idő- és méretkorláttal.

    - stdin = DEVNULL: interaktív kérdésnél a program azonnal EOF-ot kap, nem vár.
    - Időtúllépéskor és túlméretnél a teljes folyamatfát leállítjuk (pl. a man
      gyermekfolyamatait is), és a részleges kimenetet eldobjuk.
    - Ha a program el sem indítható (pl. Windowson rendszergazdai jogot kér, mint a
      chkdsk), az „súgó nem gyűjthető” állapot, nem összeomlás.
    """
    try:
        process = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, **_platform_popen_options(),
        )
    except OSError as error:
        return ProcessResult("not_collectable", b"", b"", None, f"Nem indítható: {error.strerror or error}")

    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    overflow = threading.Event()

    def pump(stream, name: str) -> None:
        # Darabonként olvasunk, és a korlát átlépésekor jelzünk; így egy elszabadult
        # kimenet sem tölti meg a memóriát. A csövet a végéig ürítjük, hogy a
        # gyermekfolyamat ne akadjon el teli puffernél.
        for chunk in iter(lambda: stream.read(65536), b""):
            if len(buffers["stdout"]) + len(buffers["stderr"]) + len(chunk) > max_bytes:
                overflow.set()
            else:
                buffers[name] += chunk

    readers = [threading.Thread(target=pump, args=(process.stdout, "stdout"), daemon=True),
               threading.Thread(target=pump, args=(process.stderr, "stderr"), daemon=True)]
    for reader in readers:
        reader.start()

    deadline = time.monotonic() + timeout_s
    status = "ok"
    while process.poll() is None:
        if overflow.is_set():
            status = "too_large"
            break
        if time.monotonic() > deadline:
            status = "timeout"
            break
        time.sleep(0.02)
    if status != "ok":
        _kill_tree(process)
    process.wait()
    for reader in readers:
        reader.join(timeout=2)
    if status == "ok" and overflow.is_set():
        status = "too_large"
    if status != "ok":
        message = "Időtúllépés" if status == "timeout" else f"A kimenet nagyobb, mint {max_bytes} bájt"
        return ProcessResult(status, b"", b"", process.returncode, message)
    return ProcessResult("ok", bytes(buffers["stdout"]), bytes(buffers["stderr"]), process.returncode)


def _platform_popen_options() -> dict:
    if IS_WINDOWS:
        # Saját folyamatcsoport (a fa leállításához) és konzolablak nélkül.
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    # Linux: új munkamenet = új folyamatcsoport, így killpg-vel az egész fa leállítható.
    return {"start_new_session": True}


def _kill_tree(process: subprocess.Popen) -> None:
    """A folyamat és minden leszármazottja leállítása.

    Windows: a taskkill /T a gyermekfolyamatokat is leállítja (rögzített parancs,
    csak a saját PID-del). Linux: SIGKILL a teljes folyamatcsoportnak.
    """
    try:
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        pass
    if process.poll() is None:
        process.kill()
