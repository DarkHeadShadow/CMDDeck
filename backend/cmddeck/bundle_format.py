"""A `cmddeck-bundle` csomagformátum közös leírása (terv 8. és 6.2/8–9).

Csak a standard könyvtárra épül, mert a hordozható gyűjtőbe (Kali) is bekerül.

Felépítés (JSON, UTF-8):

    {
      "format": "cmddeck-bundle", "format_version": 1,
      "export_type": "own_machines",          # saját gépek közötti, NEM terjeszthető
      "created_at_utc": "...",
      "producer": {"name": "cmddeck-collector", "version": "...", "registry_sha256": "..."},
      "machine": {"fingerprint": "<16 hex>", "os": "linux", "distro": "kali",
                  "distro_version": "2026.2", "pretty_name": "Kali GNU/Linux Rolling", "arch": "x86_64"},
      "sources": [{"variant_id", "kind", "command", "status", "runtime", "encoding", "exit_code",
                   "program_path", "program_sha256", "program_version", "collected_at_utc",
                   "license", "collector_id", "sha256", "raw_b64"}],
      "results": [{"collector_id", "variant_id", "runtime", "status", "message"}],
      "notice_hu": "..."
    }

Az eredeti súgó (raw_b64) licenc miatt csak 'own_machines' csomagban lehet: a terjeszthető
csomagtípus ('distributable') forrást nem tartalmazhat (terv 6.2/8). A gépnév sosem kerül a
csomagba, csak a SHA-256-alapú ujjlenyomat.
"""

from __future__ import annotations

FORMAT = "cmddeck-bundle"
FORMAT_VERSION = 1
EXPORT_OWN_MACHINES = "own_machines"
EXPORT_DISTRIBUTABLE = "distributable"
EXPORT_TYPES = {EXPORT_OWN_MACHINES, EXPORT_DISTRIBUTABLE}

MAX_BUNDLE_BYTES = 64 * 1024 * 1024
MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_SOURCES = 5000

NOTICE_HU = ("Eredeti, helyben gyűjtött súgószöveget tartalmaz. Csak saját gépek között használd, "
             "ne tedd közzé (a man-oldalak és a Microsoft-súgó licence ezt nem engedi).")


def machine_label(machine: dict) -> str:
    """Rövid, emberi címke az importált adathalmazhoz: „Kali 2026.2”, „Ubuntu 24.04”."""
    distro = (machine.get("distro") or machine.get("os") or "").strip()
    name = {"kali": "Kali", "debian": "Debian", "ubuntu": "Ubuntu", "windows": "Windows", "linux": "Linux"}.get(
        distro.lower(), distro.capitalize() or "Ismeretlen")
    version = (machine.get("distro_version") or "").strip()
    return f"{name} {version}".strip()
