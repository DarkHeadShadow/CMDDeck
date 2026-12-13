"""Parancsösszeállító: karakterpontosság, .exe-szabály, idézőjelezés, elutasítás."""

import pytest

from cmddeck import catalog
from cmddeck.compose import ComposeError, compose, program_name, quote
from conftest import CATALOG_DIR

COMPOSERS = catalog.load_composers(CATALOG_DIR)


def run(composer_id: str, selection: dict | None = None) -> str:
    return compose(COMPOSERS[composer_id], selection or {}).command


def test_lsblk_default_matches_plan_exactly():
    assert run("lsblk-columns") == "lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE"


def test_lsblk_explicit_selection_order_follows_definition_not_clicks():
    selection = {"columns": ["FSTYPE", "SERIAL", "NAME", "SIZE", "MODEL"]}
    assert run("lsblk-columns", selection) == "lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE"


def test_lsblk_flags_and_extra_column():
    selection = {"nodeps": True, "paths": True, "columns": ["NAME", "UUID"]}
    assert run("lsblk-columns", selection) == "lsblk -d -p -o NAME,UUID"


def test_lsblk_no_columns_gives_plain_command():
    assert run("lsblk-columns", {"columns": []}) == "lsblk"


def test_get_disk_default_matches_plan_exactly():
    assert run("get-disk-fields") == "Get-Disk | Select-Object Number, FriendlyName, Size, SerialNumber, PartitionStyle"


def test_sc_is_always_rendered_as_sc_exe():
    assert run("sc-query", {"service": "wuauserv"}) == "sc.exe query wuauserv"


def test_curl_is_always_rendered_as_curl_exe():
    assert run("curl-head", {"url": "https://example.com"}) == "curl.exe -I https://example.com"
    assert run("curl-head", {"url": "https://example.com/a", "follow": True, "head": False}) == \
        "curl.exe -L https://example.com/a"


@pytest.mark.parametrize("program, shell, expected", [
    ("sc", "powershell", "sc.exe"), ("curl", "powershell", "curl.exe"), ("where", "cmd", "where.exe"),
    ("wget", "powershell", "wget.exe"), ("curl", "bash", "curl"), ("lsblk", "bash", "lsblk"),
    ("Get-Disk", "powershell", "Get-Disk"),
])
def test_program_name_rule(program, shell, expected):
    assert program_name(program, shell) == expected


@pytest.mark.parametrize("value, shell, expected", [
    ("plain", "bash", "plain"),
    ("két szó", "bash", "'két szó'"),
    ("it's", "bash", "'it'\\''s'"),
    ("két szó", "powershell", "'két szó'"),
    ("it's", "powershell", "'it''s'"),
    ("$env:x", "powershell", "'$env:x'"),
    ("két szó", "cmd", '"két szó"'),
])
def test_quoting_per_shell(value, shell, expected):
    assert quote(value, shell) == expected


@pytest.mark.parametrize("value", ['a"b', "50%", "a^b", "a!b"])
def test_cmd_refuses_unquotable_values(value):
    with pytest.raises(ComposeError):
        quote(value, "cmd")


@pytest.mark.parametrize("composer_id, selection", [
    ("lsblk-columns", {"columns": ["FSUSE%"]}),                 # a verzióban nem igazolt
    ("lsblk-columns", {"columns": ["NAME", "NINCS"]}),          # ismeretlen érték
    ("lsblk-columns", {"columns": "NAME"}),                     # nem lista
    ("sc-query", {}),                                            # kötelező érték hiányzik
    ("sc-query", {"service": "wuauserv; Remove-Item C:\\"}),     # engedélyező lista elutasítja
    ("curl-head", {"url": "file:///etc/passwd"}),
    ("curl-head", {"url": "https://example.com/$(whoami)"}),
])
def test_invalid_requests_are_rejected(composer_id, selection):
    with pytest.raises(ComposeError):
        run(composer_id, selection)
