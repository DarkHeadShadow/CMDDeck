"""M3: elemző, újraelemzés, helyi igazolás, igazolt összeállító, változásfigyelés."""

from __future__ import annotations

import sqlite3

import pytest

from cmddeck import catalog, evidence, parsing, queries
from cmddeck.collectors import service
from cmddeck.collectors.contract import CollectorSpec, Outcome
from cmddeck.compose import ComposeError, apply_evidence, compose
from conftest import CATALOG_DIR

# Mért, rövidített Windows-minták (ezen a gépen gyűjtött súgókból).
IPCONFIG = """USAGE:
    ipconfig [/allcompartments] [/? | /all |
                                 /renew [adapter] | /release [adapter] |

where
    adapter             Connection name

    Options:
       /?               Display this help message
       /all             Display full configuration information.
       /flushdns        Purges the DNS Resolver cache.
"""
ROBOCOPY = """   ROBOCOPY     ::     Robust File Copy for Windows
              Usage :: ROBOCOPY source destination [file [file]...] [options]

::
:: Copy options :
::

                 /S :: copy Subdirectories, but not empty ones.
             /LEV:n :: only copy the top n LEVels of the source directory tree.
  /COPY:copyflag[s] :: what to COPY for files (default is /COPY:DAT).
                       (copyflags : D=Data, A=Attributes, T=Timestamps).
"""
TASKLIST = """TASKLIST [/S system [/U username [/P [password]]]]
         [/M [module] | /SVC | /V] [/FI filter] [/FO format] [/NH]

Parameter List:
   /S     system           Specifies the remote system to connect to.

   /SVC                    Displays services hosted in each process.
"""
NETSTAT = """NETSTAT [-a] [-b] [interval]

  -a            Displays all connections and listening ports.
  -b            Displays the executable involved in creating each connection or
                listening port. Note that this option
                can be time-consuming.
  -p proto      Shows connections for the protocol specified by proto.
"""
PS_HELP = """NAME
    Get-Disk

SYNTAX
    Get-Disk [[-Number] <uint[]>] [-AsJob] [<CommonParameters>]

    Get-Disk [-UniqueId <string[]>] [<CommonParameters>]

PARAMETERS
    -AsJob
        Required?                    false
        Position?                    Named

    -Number <uint[]>
        Specifies the disk number.

        Required?                    false
"""


# ------------------------------------------------------------------ elemző


def options(text: str, kind: str) -> dict[str, parsing.Option]:
    return {(o.long_form or o.short_form): o for o in parsing.parse_options(text, kind)}


def test_cmd_options_and_labelled_sections():
    found = options(IPCONFIG, "cmd_help")
    assert {"/?", "/all", "/flushdns"} <= found.keys()
    assert "/renew" not in found  # a szintaxissor nem kapcsolósor
    assert found["/all"].desc_en == "Display full configuration information."
    names = [s.name for s in parsing.split_sections(IPCONFIG, "cmd_help")]
    assert names[:2] == ["USAGE", "OPTIONS"]
    # man-szövegben a „Címke:” sor nem szakaszcím.
    assert [s.name for s in parsing.split_sections(IPCONFIG, "man")] == ["PREAMBLE"]


def test_robocopy_double_colon_value_and_continuation():
    found = options(ROBOCOPY, "cmd_help")
    assert found["/LEV"].value_type == "n"
    assert found["/S"].desc_en == "copy Subdirectories, but not empty ones."
    assert "copyflags : D=Data" in found["/COPY"].desc_en  # mélyebben behúzott folytatósor
    assert "COPY OPTIONS" in [s.name for s in parsing.split_sections(ROBOCOPY, "cmd_help")]


def test_tasklist_value_column_and_netstat_dash_options():
    found = options(TASKLIST, "cmd_help")
    assert found["/S"].value_type == "system"
    assert found["/S"].desc_en == "Specifies the remote system to connect to."
    assert found["/SVC"].value_type is None
    net = options(NETSTAT, "cmd_help")
    assert net["-b"].desc_en.endswith("can be time-consuming.")
    assert net["-p"].value_type == "proto"


def test_powershell_metadata_lines_are_not_descriptions():
    found = options(PS_HELP, "ps_get_help")
    assert found["-AsJob"].desc_en == ""
    assert found["-Number"].desc_en == "Specifies the disk number."
    assert found["-Number"].value_type == "uint[]"


@pytest.mark.parametrize(("text", "kind", "program", "section", "start"), [
    (PS_HELP, "ps_get_help", "Get-Disk", "SYNTAX", "Get-Disk [[-Number]"),
    (IPCONFIG, "cmd_help", "ipconfig", "USAGE", "ipconfig [/allcompartments]"),
    (ROBOCOPY, "cmd_help", "robocopy", "PREAMBLE", "ROBOCOPY source destination"),
    (TASKLIST, "cmd_help", "tasklist", "PREAMBLE", "TASKLIST [/S system"),
    ("Usage:\n lsblk [options] [<device> ...]\n\nOptions:\n -a, --all  x\n", "program_help", "lsblk",
     "USAGE", "lsblk [options]"),
])
def test_extract_syntax(text, kind, program, section, start):
    found = parsing.extract_syntax(parsing.split_sections(text, kind), program)
    assert found and found[0] == section and found[1].startswith(start)


def test_usage_section_keeps_only_first_paragraph():
    _, text = parsing.extract_syntax(parsing.split_sections(IPCONFIG, "cmd_help"), "ipconfig")
    assert "adapter             Connection name" not in text
    _, ps = parsing.extract_syntax(parsing.split_sections(PS_HELP, "ps_get_help"), "Get-Disk")
    assert "-UniqueId" in ps  # Get-Help SYNTAX: minden paraméterkészlet megmarad


def test_reparse_runs_once_per_parser_version(conn: sqlite3.Connection):
    conn.execute("UPDATE app_meta SET value = '1' WHERE key = 'parser_version'")
    conn.execute("DELETE FROM sections")
    report = catalog.load_builtin(conn, CATALOG_DIR)
    assert report.sources_reparsed > 0
    assert conn.execute("SELECT COUNT(*) FROM sections").fetchone()[0] > 0
    assert catalog.load_builtin(conn, CATALOG_DIR).sources_reparsed == 0


# ------------------------------------------------------- helyi igazolás


def store_local(conn, variant_id: str, text: str, kind: str = "program_help", runtime: str = "") -> None:
    spec = CollectorSpec.from_dict({"id": f"t-{variant_id}-{kind}", "variant_id": variant_id, "os": "linux",
                                    "kind": kind, "requires": "x", "argv": ["x"], "cmdlet": "Get-Disk",
                                    "reviewed_side_effects": True})
    run_id = service.start_run(conn, [spec])
    service.execute_run(conn, run_id, [spec],
                        lambda s: [Outcome("ok", raw=text.encode(), encoding="utf-8", runtime=runtime)])


LSBLK_HELP = """Usage:
 lsblk [options] [<device> ...]

Options:
 -d, --nodeps         don't print slaves or holders
 -o, --output <list>  output columns

Available output columns:
        NAME  device name
        UUID  filesystem UUID
     FSUSE%  filesystem use percentage
"""


def test_evidence_case_sensitivity_and_boundaries(conn):
    store_local(conn, "lsblk@linux", LSBLK_HELP)
    local = evidence.for_variant(conn, "lsblk@linux")
    assert local.has_flag("-d") and local.has_flag("--nodeps")
    assert local.has_flag("-D") is False          # Linuxon -d ≠ -D
    assert local.has_flag("-p") is False
    assert local.has_token("FSUSE%") and local.has_token("UUID")
    assert local.has_token("SIZE") is False
    assert local.has_flag("--out") is False       # részszó nem igazol
    store_local(conn, "dir@windows", "  /S          Displays files in subdirectories.\n", kind="cmd_help")
    win = evidence.for_variant(conn, "dir@windows")
    assert win.has_flag("/s") and win.has_flag("/S")  # CMD-ben kis- és nagybetű mindegy


def test_no_local_source_means_unverifiable(conn):
    local = evidence.for_variant(conn, "lsblk@linux")  # csak próbaadat van: az nem igazol
    assert not local.available and local.has_flag("-d") is None


def test_composer_uses_local_evidence(conn):
    definition = catalog.load_composers(CATALOG_DIR)["lsblk-columns"]
    unverified = apply_evidence(definition, evidence.for_variant(conn, "lsblk@linux"))
    assert unverified["verification"]["mode"] == "none"
    with pytest.raises(ComposeError):  # a katalógus óvatos tiltása helyi forrás nélkül marad
        compose(unverified, {"columns": ["NAME", "FSUSE%"]})

    store_local(conn, "lsblk@linux", LSBLK_HELP)
    verified = apply_evidence(definition, evidence.for_variant(conn, "lsblk@linux"))
    assert verified["verification"]["mode"] == "local"
    parts = {p["id"]: p for p in verified["parts"]}
    assert parts["nodeps"]["verified"] is True and parts["paths"]["available"] is False
    choices = {c["value"]: c for c in parts["columns"]["choices"]}
    assert choices["FSUSE%"]["available"] is True        # a helyi súgó igazolja
    assert choices["SIZE"]["available"] is False          # a helyi súgóban nincs
    assert compose(verified, {"columns": ["NAME", "UUID", "FSUSE%"], "nodeps": True}).command == \
        "lsblk -d -o NAME,UUID,FSUSE%"
    with pytest.raises(ComposeError):
        compose(verified, {"paths": True})
    with pytest.raises(ComposeError):
        compose(verified, {"columns": ["SIZE"]})
    # Alapértelmezésként kijelölt, de nem igazolt elem nem kerül a parancsba.
    assert compose(verified, {}).command == "lsblk -o NAME"


def test_pipe_select_without_help_listing_is_not_verified(conn):
    store_local(conn, "get-disk@windows", PS_HELP, kind="ps_get_help", runtime="PowerShell 7")
    definition = catalog.load_composers(CATALOG_DIR)["get-disk-fields"]
    verified = apply_evidence(definition, evidence.for_variant(conn, "get-disk@windows"))
    assert all(c["verified"] is None for c in verified["parts"][0]["choices"])
    assert compose(verified, {}).command == \
        "Get-Disk | Select-Object Number, FriendlyName, Size, SerialNumber, PartitionStyle"


def test_option_rows_report_verification(conn):
    sheet = queries.variant_sheet(conn, "lsblk@linux")
    assert sheet["option_rows"] and all(r["verified"] is None for r in sheet["option_rows"] if r["key"])
    store_local(conn, "lsblk@linux", LSBLK_HELP)
    sheet = queries.variant_sheet(conn, "lsblk@linux")
    key = {r["flag"]: r for r in sheet["option_rows"] if r["key"]}
    verdicts = {r["verified"] for r in key.values()}
    assert verdicts <= {True, False} and True in verdicts
    assert sheet["source_syntax"]["text"].startswith("lsblk [options]")


def test_subcommand_key_options_are_searched_as_words(conn):
    store_local(conn, "sc@windows", "DESCRIPTION:\n  SC is ...\n  Commands:\n    query-----Queries status\n",
                kind="cmd_help")
    sheet = queries.variant_sheet(conn, "sc@windows")
    query = next(r for r in sheet["option_rows"] if r["flag"] == "query")
    assert query["verified"] is True


# ---------------------------------------------------------------- változások


def test_change_marker_and_acknowledge(conn):
    store_local(conn, "lsblk@linux", "Usage: lsblk A\n")
    store_local(conn, "lsblk@linux", "Usage: lsblk B\n")
    pending = service.recent_changes(conn, pending_only=True)
    assert len(pending) == 1 and pending[0]["tool_name"] == "lsblk"
    assert pending[0]["added"] == 1 and pending[0]["removed"] == 1
    sheet = queries.variant_sheet(conn, "lsblk@linux")
    changed = [s for s in sheet["sources"] if s["change"]]
    assert len(changed) == 1 and changed[0]["change"]["old_source_id"]
    assert service.acknowledge_change(conn, pending[0]["id"])
    assert service.recent_changes(conn, pending_only=True) == []
    assert len(service.recent_changes(conn)) == 1  # a diff megmarad
    assert not any(s["change"] for s in queries.variant_sheet(conn, "lsblk@linux")["sources"])
    assert service.acknowledge_change(conn, 9999) is False


def test_changes_api(client, conn):
    store_local(conn, "lsblk@linux", "Usage: lsblk A\n")
    store_local(conn, "lsblk@linux", "Usage: lsblk B\n")
    items = client.get("/api/v1/changes?pending=true").json()
    assert len(items) == 1
    change_id = items[0]["id"]
    assert "+Usage: lsblk B" in client.get(f"/api/v1/changes/{change_id}").json()["diff_text"]
    no_csrf = {"X-CMDDeck-CSRF": "rossz"}
    assert client.post(f"/api/v1/changes/{change_id}/acknowledge", headers=no_csrf).status_code == 403
    assert client.post(f"/api/v1/changes/{change_id}/acknowledge").json() == {"ok": True}
    assert client.get("/api/v1/changes?pending=true").json() == []
    assert client.post("/api/v1/changes/9999/acknowledge").status_code == 404


def test_composer_api_returns_verification(client, conn):
    data = client.get("/api/v1/composers/lsblk-columns").json()
    assert data["verification"]["mode"] == "none"
    store_local(conn, "lsblk@linux", LSBLK_HELP)
    data = client.get("/api/v1/composers/lsblk-columns").json()
    assert data["verification"]["mode"] == "local"
    rejected = client.post("/api/v1/compose", json={"composer_id": "lsblk-columns", "selection": {"paths": True}})
    assert rejected.status_code == 400
