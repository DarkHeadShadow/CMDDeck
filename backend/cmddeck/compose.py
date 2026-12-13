"""Interaktív parancsösszeállító (terv 5. fejezet).

A katalógus összeállító-definícióiból (catalog/composers.json) és a felhasználó
választásaiból parancsszöveget állít elő. Soha nem futtat semmit. A parancsszöveg
kizárólag itt készül, így a karakterpontosság egy helyen tesztelhető.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .messages import BilingualError

if TYPE_CHECKING:
    from .evidence import Evidence

# Platformfüggő: Windows PowerShellben ezek a nevek álnevek, nem a programok –
# `sc` = Set-Content, `curl` és `wget` = Invoke-WebRequest (5.1), `where` = Where-Object.
# Ezért Windowson mindig a `.exe` alakot írjuk ki; CMD-ben is helyes, így egységes.
WINDOWS_EXE_REQUIRED = {"sc", "curl", "wget", "where"}

# Szabad szöveg csak típusos értékként, engedélyező listával (terv 5. fejezet).
VALUE_TYPES: dict[str, re.Pattern[str]] = {
    "service_name": re.compile(r"^[A-Za-z0-9_.\-]{1,80}$"),
    "hostname": re.compile(
        r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?"
        r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)*$"
    ),
    "http_url": re.compile(r"^https?://[A-Za-z0-9.\-]{1,253}(?::\d{1,5})?(?:/[A-Za-z0-9._~/\-]*)?$"),
    "device_name": re.compile(r"^/dev/[a-z0-9]{2,16}$"),
    "file_name": re.compile(r"^[^\x00-\x1f\"'`$%!^&|<>;*?]{1,255}$"),
}

# Idézőjel nélkül biztonságos karakterek minden támogatott shellben.
_SAFE_BARE = re.compile(r"^[A-Za-z0-9_./:,=@+\-]+$")
# CMD-ben ezek idézőjelen belül is értelmeződnek (változó, escape, idézőjel), ezért
# biztonságosan nem idézhetők: az ilyen értéket elutasítjuk, nem próbáljuk menteni.
_CMD_UNQUOTABLE = re.compile(r'["%!^\r\n]')


class ComposeError(BilingualError):
    """Érvénytelen összeállítási kérés: ismeretlen elem, nem elérhető kapcsoló, hibás érték."""


@dataclass
class Composition:
    command: str
    effects: list[str]
    warnings_hu: list[str] = field(default_factory=list)
    warnings_en: list[str] = field(default_factory=list)


def quote(value: str, shell: str) -> str:
    """Shellenkénti idézőjelezés.

    - bash: egyszeres idézőjel; a benne lévő ' → '\\'' (lezár, escape-el, újranyit).
    - powershell: egyszeres idézőjel (nincs benne változóbehelyettesítés); ' → ''.
    - cmd: kettős idézőjel; a CMD-ben nem idézhető karaktereket elutasítjuk.
    """
    if _SAFE_BARE.match(value):
        return value
    if shell == "bash":
        return "'" + value.replace("'", "'\\''") + "'"
    if shell == "powershell":
        return "'" + value.replace("'", "''") + "'"
    if shell == "cmd":
        if _CMD_UNQUOTABLE.search(value):
            raise ComposeError("Ez az érték CMD-ben nem idézhető biztonságosan.",
                               "This value cannot be quoted safely in CMD.")
        return f'"{value}"'
    raise ComposeError(f"Ismeretlen shell: {shell}", f"Unknown shell: {shell}")


def program_name(program: str, shell: str) -> str:
    """A program kiírt neve; Windowson az álnévvel ütköző programok .exe alakban."""
    if shell in {"powershell", "cmd"} and program.lower() in WINDOWS_EXE_REQUIRED:
        return f"{program}.exe"
    return program


def compose(definition: dict[str, Any], selection: dict[str, Any]) -> Composition:
    """Parancs összeállítása egy definícióból és a választásokból.

    selection: részazonosító → kiválasztott értékek listája (list_option, pipe_select),
    bool (flag) vagy szöveg (value). A kimenet sorrendje a definíció sorrendje, nem a
    kattintásoké, így azonos választás mindig azonos, karakterpontos parancsot ad.
    """
    shell = definition["shell"]
    tokens = [program_name(definition["program"], shell)]
    effects = list(definition.get("effects", ["read"]))
    warnings: list[tuple[str, str]] = []
    pipeline: list[str] = []

    for part in definition["parts"]:
        kind = part["type"]
        chosen = selection.get(part["id"])
        if kind == "literal":
            if part.get("available") is False:
                raise ComposeError(f"'{part['value']}' ebben a helyi verzióban nem szerepel.",
                                   f"'{part['value']}' is not present in the local version.")
            tokens.append(part["value"])
        elif kind == "flag":
            if chosen is True and part.get("available") is False:
                raise ComposeError(f"'{part['flag']}' ebben a verzióban nem elérhető.",
                                   f"'{part['flag']}' is not available in this version.")
            if chosen is True or (chosen is None and part.get("default", False) and part.get("available") is not False):
                tokens.append(part["flag"])
                _add_effects(part, effects, warnings)
        elif kind == "list_option":
            values = _chosen_choices(part, chosen, effects, warnings)
            if values:
                tokens += [part["option"], part.get("separator", ",").join(values)]
        elif kind == "pipe_select":
            values = _chosen_choices(part, chosen, effects, warnings)
            if values:
                pipeline.append(f"{part['cmdlet']} " + ", ".join(values))
        elif kind == "value":
            text = _typed_value(part, chosen)
            if text is not None and part.get("available") is False:
                raise ComposeError(f"'{part['option']}' ebben a helyi verzióban nem szerepel.",
                                   f"'{part['option']}' is not present in the local version.")
            if text is not None:
                prefix = [part["option"]] if part.get("option") else []
                tokens += prefix + [quote(text, shell)]
        else:
            raise ComposeError(f"Ismeretlen résztípus a definícióban: {kind}", f"Unknown part type in the definition: {kind}")

    command = " ".join(tokens)
    if pipeline:
        command = " | ".join([command, *pipeline])
    return Composition(command=command, effects=_unique(effects),
                       warnings_hu=[hu for hu, _ in warnings], warnings_en=[en for _, en in warnings])


def apply_evidence(definition: dict[str, Any], local: "Evidence") -> dict[str, Any]:
    """A definíció másolata, minden elemén a helyi igazolás eredményével (terv 5. fejezet).

    - Van helyi forrás: csak az abban szereplő kapcsoló és érték választható; a többi
      'available: false', „ebben a verzióban nincs” indoklással. A helyi bizonyíték a
      katalógus óvatos 'available: false' jelölését is felülírja (pl. újabb util-linux).
    - Nincs helyi forrás: a katalógus szerinti elérhetőség marad, minden elem
      'verified: null' – a felület „nem igazolt” figyelmeztetést mutat.
    - 'verify': 'none' a részen: a súgó nem sorolja fel az értékeket (pl. a Get-Disk
      kimeneti mezőit), ezért helyben nem igazolhatók; a katalógus szerinti lista marad.
    Az API ugyanezt a másolatot adja a felületnek és használja az összeállításhoz.
    """
    result = copy.deepcopy(definition)
    missing_hu, missing_en = "Ebben a helyi verzióban nincs", "Not in this local version"

    def mark(item: dict[str, Any], verified: bool | None) -> None:
        item["verified"] = verified
        if verified is True:
            item["available"] = True
            item.pop("reason_hu", None)
            item.pop("reason_en", None)
        elif verified is False:
            item["available"] = False
            item["reason_hu"] = missing_hu
            item["reason_en"] = missing_en

    for part in result["parts"]:
        kind = part["type"]
        if kind == "flag":
            mark(part, local.has_flag(part["flag"]))
        elif kind == "literal":
            mark(part, local.has_token(part["value"]))
        elif kind == "value" and part.get("option"):
            mark(part, local.has_flag(part["option"]))
        elif kind in ("list_option", "pipe_select"):
            option_ok = local.has_flag(part["option"]) if kind == "list_option" else None
            for choice in part["choices"]:
                if part.get("verify") == "none":
                    choice["verified"] = None
                elif option_ok is False:
                    mark(choice, False)
                else:
                    mark(choice, local.has_token(choice["value"]))
    result["verification"] = {
        "mode": "local" if local.available else "none",
        "sources": local.describe(),
        "note_hu": (
            "Igazolás a gépen gyűjtött súgóból." if local.available
            else "Nincs helyben gyűjtött súgó: a kapcsolók nem igazoltak ezen a gépen (Gyűjtés gomb)."
        ),
        "note_en": (
            "Verified against help collected on this machine." if local.available
            else "No locally collected help: options are not verified on this machine (Collect button)."
        ),
    }
    return result


def _chosen_choices(part: dict[str, Any], chosen: Any, effects: list[str],
                    warnings: list[tuple[str, str]]) -> list[str]:
    """A kiválasztott értékek a definíció sorrendjében. Nem elérhető (a verzióban
    nem igazolt) érték kiválasztása hiba – a felület ezt eleve tiltja, de az API is."""
    choices = part["choices"]
    if chosen is None:
        # Alapérték csak akkor kerül a parancsba, ha elérhető (pl. a helyi súgó igazolja).
        wanted = {c["value"] for c in choices if c.get("default") and c.get("available") is not False}
    elif isinstance(chosen, list) and all(isinstance(v, str) for v in chosen):
        wanted = set(chosen)
    else:
        raise ComposeError(f"'{part['id']}': értéklista szükséges.", f"'{part['id']}': a list of values is required.")
    known = {c["value"]: c for c in choices}
    unknown = wanted - known.keys()
    if unknown:
        raise ComposeError(f"'{part['id']}': ismeretlen érték: {', '.join(sorted(unknown))}",
                           f"'{part['id']}': unknown value: {', '.join(sorted(unknown))}")
    result = []
    for choice in choices:
        if choice["value"] not in wanted:
            continue
        if choice.get("available") is False:
            raise ComposeError(f"'{choice['value']}' ebben a verzióban nem elérhető.",
                               f"'{choice['value']}' is not available in this version.")
        _add_effects(choice, effects, warnings)
        result.append(choice["value"])
    return result


def _typed_value(part: dict[str, Any], chosen: Any) -> str | None:
    if chosen in (None, ""):
        if part.get("required"):
            raise ComposeError(f"'{part['id']}': kötelező érték.", f"'{part['id']}': a value is required.")
        return None
    pattern = VALUE_TYPES.get(part["value_type"])
    if pattern is None:
        raise ComposeError(f"Ismeretlen értéktípus: {part['value_type']}", f"Unknown value type: {part['value_type']}")
    if not isinstance(chosen, str) or not pattern.match(chosen):
        raise ComposeError(f"'{part['id']}': érvénytelen {part['value_type']} érték.",
                           f"'{part['id']}': invalid {part['value_type']} value.")
    return chosen


def _add_effects(item: dict[str, Any], effects: list[str], warnings: list[tuple[str, str]]) -> None:
    effects += item.get("effects", [])
    if item.get("warning_hu"):
        warnings.append((item["warning_hu"], item.get("warning_en") or item["warning_hu"]))


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))
