"""M8: új kategóriák (Windows CMD, Debian, Proxmox, Docker, Git), snap, Windows-hálózat."""

from __future__ import annotations

import json

import pytest

from cmddeck import queries
from cmddeck.collectors.contract import CollectorSpec
from conftest import CATALOG_DIR


@pytest.mark.parametrize("root, expected", [("windows-cmd", "windows"), ("debian", "linux"), ("proxmox", "linux"),
                                            ("docker", None), ("git", None), ("windows", "windows"), ("linux", "linux")])
def test_root_os(conn, root, expected):
    assert queries.root_os(conn, root) == expected
    child = conn.execute("SELECT id FROM categories WHERE parent_id = ? LIMIT 1", (root,)).fetchone()
    assert queries.root_os(conn, child["id"]) == expected


def test_mixed_roots_show_both_platforms(conn):
    def variants(platform):
        sheet = queries.category_sheet(conn, "git", platform)
        return {e["variant_id"] for s in sheet["sections"] for e in s["entries"]}
    assert sheet_os(conn, "git") is None
    assert "git-status@windows" in variants("windows")
    assert "git-status@linux" in variants("linux")


def test_cmd_sheet_has_cmd_programs_only(conn):
    sheet = queries.category_sheet(conn, "windows-cmd")
    entries = [e for s in sheet["sections"] for e in s["entries"]]
    assert len(entries) >= 60
    shells = {r["shell"] for r in conn.execute(
        "SELECT v.shell FROM tool_categories tc JOIN variants v ON v.tool_id = tc.tool_id"
        " WHERE tc.category_id LIKE 'windows-cmd%' AND v.os = 'windows'")}
    assert shells == {"cmd"}


def test_shared_name_becomes_windows_variant(conn):
    """A CMD ping/find a meglévő program Windows-változata, nem külön program."""
    for name in ("ping", "find", "nslookup"):
        oses = {r["os"] for r in conn.execute("SELECT os FROM variants WHERE tool_id = ?", (name,))}
        assert oses == {"linux", "windows"}, name


def test_snap_and_network_entries(conn):
    assert conn.execute("SELECT distro FROM variants WHERE id = 'snap@linux'").fetchone()["distro"] == "ubuntu"
    network = {r["tool_id"] for r in conn.execute("SELECT tool_id FROM tool_categories WHERE category_id = 'windows-network'")}
    assert {"get-nettcpconnection", "netsh-advfirewall", "net-use", "get-dnsclientcache"} <= network


def test_new_collectors_are_valid_and_cover_variants(conn):
    data = json.loads((CATALOG_DIR / "collectors.json").read_text(encoding="utf-8-sig"))
    specs = [CollectorSpec.from_dict(c) for c in data["collectors"]]
    covered = {s.variant_id for s in specs}
    for root in ("windows-cmd", "debian", "proxmox", "docker", "git"):
        rows = conn.execute("SELECT v.id FROM variants v JOIN tool_categories tc ON tc.tool_id = v.tool_id"
                            " JOIN categories c ON c.id = tc.category_id WHERE c.id = ? OR c.parent_id = ?", (root, root))
        missing = {r["id"] for r in rows} - covered
        assert not missing, (root, missing)
    # a git help Windowson böngészőt nyitna: csak a -h változat megengedett
    assert all(s.argv[-1] == "-h" for s in specs if s.id.startswith("git-") and s.os == "windows")


def sheet_os(conn, category_id):
    return queries.category_sheet(conn, category_id)["os"]
