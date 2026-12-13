"""Súgószöveg dekódolása, megjelenítési másolat, szakasz- és kapcsolóbontás.

Soralapú elemző a megjelenítési másolaton (nem roff-forráson): szakaszcímeket,
kapcsolósorokat és szintaxissort ismer fel man, --help, CMD /? és Get-Help
formátumban. Bizonytalan esetben a teljes eredeti szöveg mindig elérhető marad a
Dokumentáció fülön, és a nyers bájtokból bármikor újra lehet elemezni.

PARSER_VERSION: ha az elemző kimenete változik, növelni kell; induláskor a tárolt
szakaszok és kapcsolók ebből a verzióból újraépülnek (catalog.reparse_sources).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# ANSI CSI- és OSC-sorozatok (színek, kurzormozgatás).
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
# A man formázott kimenete „áthúzással” jelöli a kiemelést: 'X\bX' és '_\bX'.
_OVERSTRIKE = re.compile(r".\x08")
PARSER_VERSION = 3

# Szakaszcím: nagybetűs sor a sor elején (man: NAME; Get-Help: SYNTAX).
_SECTION = re.compile(r"^([A-Z][A-Z0-9 \-]{2,})\s*$")
# Címkés szakaszcím a CMD /? és a --help kimenetében: 'USAGE:', 'Parameter List:',
# '    Options:'. Csak ezeknél a forrástípusoknál használjuk, mert a man-szövegben
# kettőspontra végződő mondat is lehet.
_LABEL_SECTION = re.compile(r"^\s{0,4}([A-Z][A-Za-z ]{2,30}):\s*$")
# robocopy-stílusú alcím: ':: Copy options :' → 'COPY OPTIONS'.
_COLON_SECTION = re.compile(r"^::\s*([A-Za-z][A-Za-z /]{2,40}?)\s*:\s*$")
_LABEL_SECTION_KINDS = {"cmd_help", "program_help", "docker_help", "bash_help"}
# CMD-kapcsolósor (Windows /? súgók), mért minták alapján:
#   ipconfig: '   /all             Display full configuration information.'
#   tasklist: '   /S     system           Specifies the remote system ...'
#   robocopy: '             /LEV:n :: only copy the top n LEVels ...'
_CMD_OPTION = re.compile(
    r"^\s{0,24}(?P<long>/[A-Za-z0-9?][A-Za-z0-9?\-]*)(?::(?P<value>\S+?))?"
    r"(?:\s+::\s+(?P<desc1>\S.*)|\s{2,}(?:(?P<value2>[\[a-z][^\s]*)\s{2,})?(?P<desc2>\S.*))?\s*$"
)
# Szintaxissor a --help és /? kimenetben: 'Usage: lsblk [options]', 'Usage :: ROBOCOPY …'.
_USAGE = re.compile(r"^\s*usage\s*(?:::|:)\s*(?P<rest>.*)$", re.IGNORECASE)
# Get-Help -Full paraméterblokk metaadat-sorai: nem a leírás részei.
_PS_PARAMETER_META = re.compile(
    r"^\s*(Required\?|Position\?|Default value|Accept pipeline input\?|Accept wildcard characters\?"
    r"|Aliases|Dynamic\?|Is dynamic\?|Parameter set name)", re.IGNORECASE)
_SYNTAX_SECTIONS = ("SYNOPSIS", "SYNTAX", "USAGE")
# POSIX-kapcsolósor: '  -a, --all   leírás', '  --json', '  -o, --output <list>  leírás'.
_POSIX_OPTION = re.compile(
    r"^\s{1,8}(?:(?P<short>-[A-Za-z0-9?])(?:,\s*)?)?"
    r"(?P<long>--[A-Za-z0-9][\w-]*)?(?:[ =](?P<value><[^>]+>|[a-z]+))?"
    r"(?:\s{2,}(?P<desc>\S.*))?$"
)
# PowerShell Get-Help -Full paraméter: '    -Number <UInt32[]>'.
_PS_PARAMETER = re.compile(r"^\s{2,8}(?P<long>-[A-Z][A-Za-z0-9]*)(?:\s+<(?P<value>[^>]+)>)?\s*$")


@dataclass(frozen=True)
class Section:
    name: str
    ord: int
    start_line: int
    text: str


@dataclass(frozen=True)
class Option:
    ord: int
    short_form: str | None
    long_form: str | None
    value_type: str | None
    desc_en: str
    start_line: int


def decode(raw: bytes, declared: str | None = None) -> tuple[str, str]:
    """Bájtok → szöveg; visszaadja a ténylegesen használt kódolást is.

    Platformfüggő: a PowerShell 5.1 átirányított kimenete gyakran UTF-16 LE BOM-mal,
    a CMD a konzol kódlapját (pl. cp852) használja, Linuxon UTF-8 a szokásos.
    Sorrend: BOM → megadott kódolás → UTF-8 → cp1252 hibatűrő tartalék. A tartalék
    sosem dob kivételt, a nyers bájtok pedig ettől függetlenül változatlanok maradnak.
    """
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace"), "utf-16"
    if _looks_like_utf16le(raw):
        # Mért eset: az `sfc /?` BOM nélküli UTF-16 LE-t ír a csőbe.
        return raw.decode("utf-16-le", errors="replace"), "utf-16-le"
    for encoding in filter(None, (declared, "utf-8")):
        try:
            return raw.decode(encoding), encoding
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("cp1252", errors="replace"), "cp1252"


def _looks_like_utf16le(raw: bytes) -> bool:
    """BOM nélküli UTF-16 LE felismerése: latin betűs szövegnél minden második bájt 0.
    Legalább 8 bájt és a páratlan pozíciók 90%-a nulla – ASCII/UTF-8 szövegben
    nullbájt gyakorlatilag nem fordul elő, így téves találat nem várható."""
    if len(raw) < 8 or len(raw) % 2:
        return False
    odd = raw[1::2]
    return odd.count(0) >= 0.9 * len(odd)


def display_copy(text: str) -> str:
    """Megjelenítési másolat vezérlőkódok nélkül, egységes sorvégekkel.

    Csak ezt a másolatot tisztítjuk (terv 6.2/5). HTML-t nem értelmezünk: a felület
    szövegként (React szöveg-csomópontként) írja ki, így a súgóbeli HTML nem fut le.
    """
    text = _ANSI.sub("", text)
    text = _OVERSTRIKE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch for ch in text if ch in "\n\t" or ch >= " ")
    return text.strip("\n") + "\n"


def split_sections(text: str, kind: str | None = None) -> list[Section]:
    """Szakaszokra bontás címsorok mentén; a cím előtti rész: 'PREAMBLE'.

    A címkés címek ('Parameter List:') nagybetűs névvel tárolódnak ('PARAMETER LIST'),
    így a felület egységesen kezeli őket a man-szakaszokkal.
    """
    sections: list[Section] = []
    name, start, body = "PREAMBLE", 1, []
    labels = kind in _LABEL_SECTION_KINDS
    for number, line in enumerate(text.splitlines(), start=1):
        match = _SECTION.match(line) or (
            (_LABEL_SECTION.match(line) or _COLON_SECTION.match(line)) if labels else None)
        if match:
            _append_section(sections, name, start, body)
            name, start, body = match.group(1).strip().upper(), number, []
        else:
            body.append(line)
    _append_section(sections, name, start, body)
    return sections


def _append_section(sections: list[Section], name: str, start: int, body: list[str]) -> None:
    content = "\n".join(body).strip("\n")
    if content.strip():
        sections.append(Section(name, len(sections), start, content))


def parse_options(text: str, kind: str) -> list[Option]:
    """Kapcsolók kigyűjtése; a formátum forrástípusonként eltér.

    - ps_get_help: '-Name <Type>' sor, alatta behúzott leírás;
    - cmd_help: '/X' (CMD) vagy '-x' (pl. netstat, ping) sor;
    - minden más: POSIX '-a, --all  leírás' vagy man-stílusú, alatta behúzott leírás.
    A leírás a kapcsolónál mélyebben behúzott folytatósorokkal együtt kerül tárolásra.
    """
    patterns = {"ps_get_help": [_PS_PARAMETER], "cmd_help": [_CMD_OPTION, _POSIX_OPTION]}.get(kind, [_POSIX_OPTION])
    lines = text.splitlines()
    options: list[Option] = []
    seen: set[tuple[str | None, str | None]] = set()
    for index, line in enumerate(lines):
        match = next((m for m in (_option_match(p, line) for p in patterns) if m), None)
        if not match:
            continue
        groups = match.groupdict()
        short, long = groups.get("short"), groups.get("long")
        if (short, long) in seen:  # pl. a szintaxisrészben és a leírásban is szerepel
            continue
        seen.add((short, long))
        first = (groups.get("desc") or groups.get("desc1") or groups.get("desc2") or "").strip()
        indent = len(line) - len(line.lstrip())
        rest = _continuation(lines, index, indent, skip_blank=not first)
        value = groups.get("value") or groups.get("value2")
        options.append(Option(
            ord=len(options),
            short_form=short,
            long_form=long,
            value_type=(value or "").strip("<>") or None,
            desc_en=" ".join(filter(None, [first, rest])),
            start_line=index + 1,
        ))
    return options


def extract_syntax(sections: list[Section], program: str) -> tuple[str, str] | None:
    """A forrás szintaxisrésze: (szakasznév, szöveg), vagy None, ha nem található.

    Sorrend: SYNOPSIS/SYNTAX/USAGE szakasz → 'Usage:' sor és folytatása → a programnév
    nagybetűs vagy kisbetűs alakjával kezdődő sor (CMD: 'TASKLIST [/S system …]').
    """
    for section in sections:
        if section.name in _SYNTAX_SECTIONS:
            lines = section.text.splitlines()
            if section.name == "USAGE":
                # CMD 'USAGE:' alatt a szintaxis után magyarázó szöveg jön: csak az első bekezdés.
                lines = _first_paragraph(lines)
            return section.name, _dedent(lines)
    head = re.compile(rf"^\s*{re.escape(program)}(?:\.exe)?\s+[\[/<\-\w]", re.IGNORECASE)
    for section in sections:
        lines = section.text.splitlines()
        for index, line in enumerate(lines):
            usage = _USAGE.match(line)
            if usage or head.match(line):
                block = [usage.group("rest")] if usage and usage.group("rest").strip() else [line] if not usage else []
                for follow in lines[index + 1:]:
                    if not follow.strip():
                        if block:
                            break
                        continue
                    if block and len(follow) - len(follow.lstrip()) == 0 and not head.match(follow):
                        break
                    block.append(follow)
                if block:
                    return section.name, _dedent(block)
    return None


def _first_paragraph(lines: list[str]) -> list[str]:
    block: list[str] = []
    for line in lines:
        if not line.strip():
            if block:
                break
            continue
        block.append(line)
    return block


def _dedent(lines: list[str]) -> str:
    indents = [len(l) - len(l.lstrip()) for l in lines if l.strip()]
    cut = min(indents, default=0)
    return "\n".join(l[cut:].rstrip() for l in lines).strip("\n")


def _option_match(pattern: re.Pattern[str], line: str) -> re.Match[str] | None:
    """Csak akkor kapcsolósor, ha tényleg van rövid vagy hosszú alakja: egy
    behúzott leírássor a POSIX-mintára formailag kapcsoló nélkül is illeszkedik."""
    match = pattern.match(line)
    if match and (match.groupdict().get("short") or match.group("long")):
        return match
    return None


def _is_option_line(line: str) -> bool:
    return any(_option_match(p, line) for p in (_POSIX_OPTION, _PS_PARAMETER, _CMD_OPTION))


def _continuation(lines: list[str], index: int, indent: int, skip_blank: bool) -> str:
    """A kapcsolósor után következő, nála mélyebben behúzott sorok (első bekezdés).

    man és Get-Help: a leírás a következő sortól indul (skip_blank: az üres sorokat
    a leírás előtt átugorjuk); --help és /?: a leírás a kapcsoló sorában kezdődik, és
    a mélyebben behúzott sorokban folytatódik (netstat -b, robocopy /COPY).
    """
    collected: list[str] = []
    for line in lines[index + 1:]:
        if not line.strip():
            if collected or not skip_blank:
                break
            continue
        deeper = len(line) - len(line.lstrip()) > indent
        if not deeper or _is_option_line(line) or _SECTION.match(line) or _PS_PARAMETER_META.match(line):
            break
        collected.append(line.strip())
    return " ".join(collected)
