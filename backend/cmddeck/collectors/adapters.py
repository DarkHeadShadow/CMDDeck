"""Gyűjtő-adapterek: egy CollectorSpec → egy vagy több Outcome.

* process – minden olyan forrás, amely egy rögzített argv-vel futtatott program
  kimenete (man, info, --help, bash help, CMD /?, pydoc, docker --help);
* powershell – Get-Help egy ellenőrzött cmdlet-névvel, Windows PowerShell 5.1-ben és
  PowerShell 7-ben külön-külön (eltérő paraméter- és típusnevek miatt).

Egyik adapter sem kap felhasználói bemenetet; minden a katalógusbejegyzésből jön.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from ..parsing import decode
from . import runner
from .contract import CollectorSpec, Outcome

# Get-Help ezt írja, ha a helyi súgófájlok hiányoznak (nem futott Update-Help). Ilyenkor
# csak az automatikusan generált szintaxis érhető el: érvényes, de hiányos forrás.
_HELP_NOT_UPDATED = re.compile(r"Get-Help cannot find the Help files|Update-Help", re.IGNORECASE)
_PS_META = re.compile(r"^CMDDECK-META\|(?P<ps>[^|]*)\|(?P<source>[^|]*)\|(?P<version>[^|\r\n]*)", re.MULTILINE)
_PS_MISSING_EXIT = 3


def collect(spec: CollectorSpec) -> list[Outcome]:
    if spec.kind == "ps_get_help":
        return collect_powershell(spec)
    return [collect_process(spec)]


# ------------------------------------------------------------- folyamat


def collect_process(spec: CollectorSpec) -> Outcome:
    env = runner.clean_environment(dict(spec.env))
    program = _locate(spec.requires, spec.extra.get("fixed_paths", ()), env)
    if program is None:
        return Outcome("not_installed", message=f"A(z) {spec.requires} nem található")
    argv = list(spec.argv)
    # Az argv[0]-t a feloldott útvonalra cseréljük: pontosan azt futtatjuk, aminek
    # az ujjlenyomatát eltároltuk (nem egy később a PATH-ra kerülő másik példányt).
    if Path(argv[0]).stem.lower() == Path(spec.requires).stem.lower():
        argv[0] = program
    base = Outcome("error", program_path=program, program_sha256=runner.file_sha256(program),
                   program_version=_program_version(spec, program, env))
    result = runner.run_limited(argv, env, spec.timeout_s, spec.max_bytes)
    base.exit_code = result.exit_code
    if result.status != "ok":
        base.status, base.message = result.status, result.message
        return base
    raw = {"stdout": result.stdout, "stderr": result.stderr,
           "both": result.stdout + result.stderr}[spec.channel]
    encoding = _encoding_for(spec)
    # A dekódolás felismeri a BOM-ot és a BOM nélküli UTF-16-ot is (pl. sfc.exe).
    text, encoding = decode(raw, encoding)
    for pattern in spec.extra.get("not_collectable_patterns", ()):
        if re.search(pattern, text):
            base.status, base.message = "not_collectable", "A súgó ezen a gépen nem gyűjthető (pl. jogosultság)"
            return base
    if result.exit_code in spec.extra.get("missing_help_exit", frozenset()):
        base.status, base.message = "not_collectable", "Ehhez a programhoz nincs ilyen súgó (pl. nincs man-oldal)"
        return base
    if result.exit_code not in spec.accept_exit:
        base.message = f"Nem elfogadott kilépési kód: {result.exit_code}"
        return base
    if not text.strip():
        base.message = "Üres súgókimenet"
        return base
    base.status, base.raw, base.encoding = "ok", raw, encoding
    return base


def _locate(name: str, fixed_paths: tuple[str, ...], env: dict[str, str]) -> str | None:
    found = runner.find_program(name, env)
    if found:
        return found
    for candidate in fixed_paths:
        path = Path(os.path.expandvars(candidate))
        if path.is_file():
            return str(path.resolve())
    return None


def _encoding_for(spec: CollectorSpec) -> str | None:
    declared = spec.extra.get("encoding")
    if declared == "oem":
        # Windows: a CMD-programok csőbe az OEM-kódlapon írnak (pl. cp852), nem UTF-8-ban.
        return runner.oem_encoding() or "utf-8"
    return declared


def _program_version(spec: CollectorSpec, program: str, env: dict[str, str]) -> str | None:
    """Verziólekérdezés a katalógusban rögzített parancsával; hiba esetén None."""
    if not spec.version_argv:
        return None
    argv = [program, *spec.version_argv[1:]]
    result = runner.run_limited(argv, env, spec.timeout_s, 64 * 1024)
    if result.status != "ok":
        return None
    text = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    if spec.version_pattern:
        match = re.search(spec.version_pattern, text)
        return (match.group(1) if match.groups() else match.group(0)).strip() if match else None
    first = text.strip().splitlines()
    return first[0][:120] if first else None


# ----------------------------------------------------------- PowerShell


def powershell_runtimes(env: dict[str, str]) -> list[str]:
    """Elérhető PowerShell-futtatókörnyezetek feloldott útvonala.

    Windows: a beépített Windows PowerShell 5.1 (rögzített helyen is keressük) és a
    PowerShell 7 (pwsh), ha telepítve van. Linuxon csak a pwsh jöhet szóba.
    """
    candidates: list[str | None] = []
    if runner.IS_WINDOWS:
        system_root = env.get("SYSTEMROOT", r"C:\Windows")
        candidates.append(_locate("powershell.exe",
                                  (rf"{system_root}\System32\WindowsPowerShell\v1.0\powershell.exe",), env))
    candidates.append(_locate("pwsh", (), env))
    seen: list[str] = []
    for path in candidates:
        if path and path not in seen:
            seen.append(path)
    return seen


def powershell_script(cmdlet: str) -> str:
    """A rögzített Get-Help szkript. A cmdlet-nevet a CollectorSpec már szigorúan
    ellenőrizte (Ige-Főnév), így idézőjelek közé illesztve sem tud kódot bevinni."""
    return (
        "$ProgressPreference='SilentlyContinue';"
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
        f"$c=Get-Command -Name '{cmdlet}' -CommandType Cmdlet,Function -ErrorAction SilentlyContinue;"
        f"if(-not $c){{exit {_PS_MISSING_EXIT}}};"
        "[Console]::Error.WriteLine('CMDDECK-META|'+$PSVersionTable.PSVersion+'|'+$c.Source+'|'+$c.Version);"
        f"Get-Help -Name '{cmdlet}' -Full | Out-String -Width 4096"
    )


def collect_powershell(spec: CollectorSpec) -> list[Outcome]:
    env = runner.clean_environment(dict(spec.env))
    runtimes = powershell_runtimes(env)
    if not runtimes:
        return [Outcome("not_installed", message="Nincs PowerShell ezen a gépen")]
    return [_collect_in_runtime(spec, path, env) for path in runtimes]


def _collect_in_runtime(spec: CollectorSpec, shell_path: str, env: dict[str, str]) -> Outcome:
    shell_name = Path(shell_path).stem.lower()
    outcome = Outcome("error", runtime="PowerShell 7" if shell_name == "pwsh" else "Windows PowerShell",
                      program_path=shell_path, program_sha256=runner.file_sha256(shell_path))
    # -NonInteractive: semmilyen kérdés (pl. az 5.1 „Update-Help futtatása?” ajánlata) nem jelenik meg.
    argv = [shell_path, "-NoProfile", "-NonInteractive", "-NoLogo", "-Command", powershell_script(spec.cmdlet or "")]
    result = runner.run_limited(argv, env, spec.timeout_s * 3, spec.max_bytes)  # a PS indulása lassú
    outcome.exit_code = result.exit_code
    if result.status != "ok":
        outcome.status, outcome.message = result.status, result.message
        return outcome
    meta = _PS_META.search(result.stderr.decode("utf-8", errors="replace"))
    if meta:
        outcome.runtime = f"PowerShell {meta['ps']}"
        outcome.program_version = f"{meta['source']} {meta['version']}".strip() or None
    if result.exit_code == _PS_MISSING_EXIT:
        outcome.status, outcome.message = "not_installed", f"A(z) {spec.cmdlet} itt nem érhető el"
        return outcome
    if result.exit_code != 0 or not result.stdout.strip():
        outcome.message = f"Get-Help sikertelen (kilépési kód: {result.exit_code})"
        return outcome
    text = result.stdout.decode("utf-8", errors="replace")
    outcome.status = "help_not_updated" if _HELP_NOT_UPDATED.search(text) else "ok"
    outcome.raw, outcome.encoding = result.stdout, "utf-8"
    return outcome
