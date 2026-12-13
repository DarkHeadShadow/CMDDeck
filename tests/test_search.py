"""Keresés: platformszűrő, ékezetfüggetlenség, relevancia, kis-/nagybetű-érzékeny kapcsolók."""

import pytest

from cmddeck import queries


def ids(conn, q: str, platform: str | None = None) -> list[str]:
    return [entry["tool_id"] for entry in queries.search(conn, q, platform)]


def test_disks_suggests_lsblk_on_linux_and_get_disk_on_windows(conn):
    # Terv: a „lemezek” keresés Linuxon az lsblk-t, Windowson a Get-Disket ajánlja elsőként.
    assert ids(conn, "lemezek", "linux")[0] == "lsblk"
    assert ids(conn, "lemezek", "windows")[0] == "get-disk"


def test_accent_insensitive(conn):
    assert ids(conn, "halozat") == ids(conn, "hálózat")
    assert {"ip", "ipconfig"} <= set(ids(conn, "halozat"))


def test_prefix_and_alias(conn):
    assert "lsblk" in ids(conn, "blokk")
    assert ids(conn, "Get-Disk")[0] == "get-disk"


def test_short_options_are_case_sensitive(conn):
    assert "lsblk" in ids(conn, "-J")
    assert "lsblk" not in ids(conn, "-j")


def test_long_option_is_exact(conn):
    assert "lsblk" in ids(conn, "--output")
    assert ids(conn, "--outp") == []


def test_platform_filter(conn):
    assert all(e["variant_id"].endswith("@windows") for e in queries.search(conn, "", "windows"))
    # A disztribúció nélküli Linux-változat Ubuntun és Debianon is megjelenik.
    assert "lsblk" in ids(conn, "lsblk", "ubuntu")
    # Windowson az lsblk nem jelenik meg; a Get-Disk igen, mert megfelelőként említi.
    assert "lsblk" not in ids(conn, "lsblk", "windows")
    assert "get-disk" in ids(conn, "lsblk", "windows")


def test_same_name_different_program_is_a_separate_variant(conn):
    linux = queries.search(conn, "ping", "linux")[0]
    windows = queries.search(conn, "ping", "windows")[0]
    assert (linux["variant_id"], windows["variant_id"]) == ("ping@linux", "ping@windows")
    assert linux["key_options"] != windows["key_options"]


@pytest.mark.parametrize("q", ['"', "*", "lsblk OR", "NEAR(", "a:b", "-", "^x", "'; DROP TABLE tools; --"])
def test_special_characters_are_harmless(conn, q):
    queries.search(conn, q)
    assert conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0] > 0


def test_search_index_is_rebuildable(conn):
    from cmddeck import catalog
    conn.execute("DELETE FROM search_index")
    assert ids(conn, "lemezek") == []
    catalog.rebuild_search_index(conn)
    assert "lsblk" in ids(conn, "lemezek")
