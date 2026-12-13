"""M2 gyűjtők: futtató, adapterek, mentés, változáskövetés és API (terv 6.2)."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

from cmddeck import queries
from cmddeck.collectors import adapters, runner, service
from cmddeck.collectors.contract import CollectorSpec, Outcome, SpecError
from conftest import CATALOG_DIR

PY = sys.executable


def spec(**overrides) -> CollectorSpec:
    data = {"id": "t", "variant_id": "lsblk@linux", "os": "linux", "kind": "program_help",
            "requires": "python", "argv": [PY, "-c", "print('x')"], "reviewed_side_effects": True}
    data.update(overrides)
    return CollectorSpec.from_dict(data)


def py_spec(code: str, **overrides) -> CollectorSpec:
    """Teszt-„program”: a futó Python-értelmező egy rögzített kódrészlettel."""
    return spec(requires=PY, argv=[PY, "-I", "-c", code], **overrides)


# ------------------------------------------------------------- szerződés


def test_spec_rejects_bad_cmdlet_and_missing_argv():
    with pytest.raises(SpecError):
        spec(kind="ps_get_help", cmdlet="Get-Disk'; Remove-Item x", argv=[])
    with pytest.raises(SpecError):
        spec(argv=[])
    with pytest.raises(SpecError):
        spec(channel="pipe")
    with pytest.raises(SpecError):
        spec(version_pattern="(")


def test_registry_is_valid_against_catalog(conn: sqlite3.Connection):
    specs = service.load_specs(CATALOG_DIR, conn)
    assert specs and all(s.reviewed_side_effects for s in specs.values())
    # Interaktív / szervert indító programok nem szerepelhetnek (terv 6.2/2).
    banned = {"diskpart", "recon-ng", "ewfacquire", "spiderfoot"}
    assert not banned & {Path(s.requires).stem.lower() for s in specs.values()}
    # Mért Windows-kilépési kódok rögzítve vannak.
    assert specs["robocopy-help"].accept_exit == {16}
    assert specs["netstat-help"].channel == "stderr"
    assert specs["sc-help"].argv == ("sc.exe",)


def test_registry_with_unknown_variant_is_rejected(conn, tmp_path):
    from cmddeck.catalog import CatalogError

    (tmp_path / "collectors.json").write_text(json.dumps({"schema_version": 1, "collectors": [
        {"id": "x", "variant_id": "nincs@linux", "os": "linux", "kind": "man", "requires": "man", "argv": ["man", "x"]}]}))
    with pytest.raises(CatalogError):
        service.load_specs(tmp_path, conn)


# ---------------------------------------------------------------- futtató


def test_process_ok_records_program_path_and_hash():
    outcome = adapters.collect_process(py_spec("print('Usage: x [-a]')"))
    assert outcome.status == "ok"
    assert outcome.raw.strip() == b"Usage: x [-a]"
    assert outcome.program_path and len(outcome.program_sha256 or "") == 64
    assert outcome.exit_code == 0


def test_timeout_is_separate_status():
    outcome = adapters.collect_process(py_spec("import time; time.sleep(30)", timeout_s=1))
    assert outcome.status == "timeout" and outcome.raw == b""


def test_oversize_is_separate_status():
    outcome = adapters.collect_process(py_spec("import sys; sys.stdout.write('a' * 500000)", max_bytes=1000))
    assert outcome.status == "too_large" and outcome.raw == b""


def test_unaccepted_exit_code_is_error_and_accepted_is_ok():
    code = "import sys; print('help'); sys.exit(16)"
    assert adapters.collect_process(py_spec(code)).status == "error"
    assert adapters.collect_process(py_spec(code, accept_exit=[16])).status == "ok"


def test_stderr_channel_and_empty_help():
    code = "import sys; sys.stderr.write('usage on stderr')"
    assert adapters.collect_process(py_spec(code, channel="stderr")).raw == b"usage on stderr"
    assert adapters.collect_process(py_spec(code)).status == "error"  # stdout üres → hiányzó súgó


def test_missing_program_is_not_installed():
    outcome = adapters.collect_process(spec(requires="cmddeck-nincs-ilyen", argv=["cmddeck-nincs-ilyen", "--help"]))
    assert outcome.status == "not_installed"


def test_not_collectable_pattern_on_utf16_output():
    # Mint az sfc.exe: BOM nélküli UTF-16LE figyelmeztetés rendszergazdai jogról.
    code = "import sys; sys.stdout.buffer.write('You must be an administrator'.encode('utf-16-le'))"
    outcome = adapters.collect_process(py_spec(code, not_collectable_patterns=["administrator"]))
    assert outcome.status == "not_collectable"


def test_stdin_is_closed_so_prompts_do_not_hang():
    outcome = adapters.collect_process(py_spec("x = input('Folytatja? '); print('never')", timeout_s=5))
    assert outcome.status == "error"  # EOFError → nem nulla kilépés, nem időtúllépés


def test_environment_disables_pagers():
    env = runner.clean_environment()
    assert env["PAGER"] == "cat" and env["TERM"] == "dumb"
    assert "PSModulePath" not in env and "PSMODULEPATH" not in {k.upper() for k in env}


def test_oem_encoding_is_used_for_cmd_sources():
    raw = "Érvénytelen kapcsoló".encode("cp852")
    outcome = adapters.collect_process(py_spec(f"import sys; sys.stdout.buffer.write({raw!r})", encoding="cp852"))
    assert outcome.encoding == "cp852" and outcome.raw == raw


# -------------------------------------------------------------- PowerShell


def test_powershell_script_contains_only_validated_name():
    script = adapters.powershell_script("Get-Disk")
    assert "'Get-Disk'" in script and "Out-String -Width 4096" in script


@pytest.mark.skipif(not adapters.powershell_runtimes(runner.clean_environment()), reason="nincs PowerShell")
def test_real_powershell_get_help():
    item = spec(id="gci", variant_id="get-childitem@windows", os="windows", kind="ps_get_help",
                requires="powershell", cmdlet="Get-ChildItem", argv=[])
    outcomes = adapters.collect_powershell(item)
    assert outcomes and all(o.status in ("ok", "help_not_updated") for o in outcomes)
    assert all(o.runtime.startswith("PowerShell ") and b"Get-ChildItem" in o.raw for o in outcomes)


@pytest.mark.skipif(not adapters.powershell_runtimes(runner.clean_environment()), reason="nincs PowerShell")
def test_real_powershell_missing_cmdlet_is_not_installed():
    item = spec(id="x", variant_id="get-disk@windows", os="windows", kind="ps_get_help",
                requires="powershell", cmdlet="Get-CmddeckNincsIlyen", argv=[])
    assert {o.status for o in adapters.collect_powershell(item)} == {"not_installed"}


# ----------------------------------------------------------------- mentés


def fake(*outcomes: Outcome):
    queue = list(outcomes)
    return lambda _spec: [queue.pop(0)]


def run(conn, item, outcome):
    run_id = service.start_run(conn, [item])
    service.execute_run(conn, run_id, [item], fake(outcome))
    return service.run_report(conn, run_id)


def collected(conn, variant="lsblk@linux"):
    return conn.execute("SELECT * FROM sources WHERE variant_id = ? AND dataset_id LIKE 'collected-%'"
                        " ORDER BY id", (variant,)).fetchall()


def ok(text: str) -> Outcome:
    return Outcome("ok", raw=text.encode(), encoding="utf-8", exit_code=0, program_path="/usr/bin/lsblk")


def test_repeat_collection_does_not_duplicate(conn):
    item = spec()
    assert run(conn, item, ok("Usage: lsblk [-a]\n"))["results"][0]["status"] == "ok"
    assert run(conn, item, ok("Usage: lsblk [-a]\n"))["results"][0]["status"] == "unchanged"
    assert len(collected(conn)) == 1
    assert queries.variant_status(conn, "lsblk@linux") == "verified_local"


def test_change_creates_snapshot_diff_and_recheck(conn):
    conn.execute("UPDATE explanations SET review_status = 'reviewed' WHERE variant_id = 'lsblk@linux'")
    item = spec()
    run(conn, item, ok("Usage: lsblk [-a]\n"))
    report = run(conn, item, ok("Usage: lsblk [-a] [-b]\n"))
    assert report["results"][0]["change_id"]
    assert len(collected(conn)) == 2
    diff = conn.execute("SELECT diff_text FROM doc_changes").fetchone()[0]
    assert "+Usage: lsblk [-a] [-b]" in diff
    assert queries.variant_status(conn, "lsblk@linux") == "recheck"


def test_failure_never_overwrites_valid_source(conn):
    item = spec()
    run(conn, item, ok("Usage: lsblk [-a]\n"))
    for failure in ("timeout", "too_large", "error", "not_installed"):
        report = run(conn, item, Outcome(failure, message="hiba"))
        assert report["results"][0]["status"] == failure
    rows = collected(conn)
    assert len(rows) == 1 and rows[0]["raw"] == b"Usage: lsblk [-a]\n"
    assert queries.variant_status(conn, "lsblk@linux") == "verified_local"


def test_raw_bytes_are_stored_unchanged_and_display_is_clean(conn):
    raw = b"N\x08NA\x08AM\x08ME\x08E \x1b[1mbold\x1b[0m\n"
    run(conn, spec(), Outcome("ok", raw=raw, encoding="utf-8"))
    row = collected(conn)[0]
    assert row["raw"] == raw and row["display_text"].startswith("NAME bold")
    assert row["collector_id"] == "t" and row["collected_at_utc"]


def test_revert_to_previous_content_does_not_duplicate(conn):
    item = spec()
    for text in ("A\n", "B\n", "A\n"):
        run(conn, item, ok(text))
    assert len(collected(conn)) == 2
    latest = conn.execute("SELECT display_text FROM sources WHERE dataset_id LIKE 'collected-%'"
                          " ORDER BY collected_at_utc DESC, id DESC LIMIT 1").fetchone()[0]
    assert latest.strip() == "A"
    assert conn.execute("SELECT COUNT(*) FROM doc_changes").fetchone()[0] == 2


def test_volatile_lines_do_not_count_as_change(conn):
    item = spec(volatile_line_patterns=[r"^\s*Started\s*:"])
    run(conn, item, ok("Started : 14:32\nUsage\n"))
    assert run(conn, item, ok("Started : 14:33\nUsage\n"))["results"][0]["status"] == "unchanged"


def test_status_not_installed_and_help_not_updated(conn):
    run(conn, spec(variant_id="df@linux"), Outcome("not_installed"))
    assert queries.variant_status(conn, "df@linux") == "not_installed"
    run(conn, spec(variant_id="du@linux"), Outcome("help_not_updated", raw=b"NAME\n du\n", encoding="utf-8"))
    assert queries.variant_status(conn, "du@linux") == "help_not_updated"


def test_unreviewed_spec_is_never_run(conn):
    calls: list[str] = []
    item = spec(reviewed_side_effects=False)
    run_id = service.start_run(conn, [item])
    service.execute_run(conn, run_id, [item], lambda s: calls.append(s.id) or [])
    assert calls == []
    assert service.run_report(conn, run_id)["results"][0]["status"] == "not_collectable"


def test_powershell_runtimes_are_separate_sources(conn):
    item = spec(variant_id="get-disk@windows", os="windows", kind="ps_get_help", cmdlet="Get-Disk", argv=[])
    run_id = service.start_run(conn, [item])
    service.execute_run(conn, run_id, [item], lambda s: [
        Outcome("ok", raw=b"NAME\n Get-Disk\n", encoding="utf-8", runtime="PowerShell 5.1"),
        Outcome("ok", raw=b"NAME\n Get-Disk 7\n", encoding="utf-8", runtime="PowerShell 7.7")])
    assert {r["runtime"] for r in collected(conn, "get-disk@windows")} == {"PowerShell 5.1", "PowerShell 7.7"}
    assert conn.execute("SELECT COUNT(*) FROM doc_changes").fetchone()[0] == 0


# --------------------------------------------------------------------- API


@pytest.fixture
def collecting_client(conn, sessions, tmp_path):
    from fastapi.testclient import TestClient

    from cmddeck import db
    from cmddeck.api import create_app
    from conftest import FRONTEND_DIST

    item = spec(os=__import__("cmddeck.platform_info", fromlist=["x"]).running_os())
    db_path = conn.execute("PRAGMA database_list").fetchone()["file"]
    manager = service.CollectionManager(lambda: db.connect(Path(db_path)), {item.id: item},
                                        collect=lambda s: [ok("Usage: lsblk\n")])
    app = create_app(conn, CATALOG_DIR, FRONTEND_DIST, sessions, collections=manager)
    client = TestClient(app)
    client.get(f"/launch?token={sessions.new_launch_token()}", follow_redirects=False)
    client.csrf = client.get("/api/v1/session").json()["csrf_token"]  # type: ignore[attr-defined]
    client.manager = manager  # type: ignore[attr-defined]
    return client


def test_api_collection_flow(collecting_client):
    c = collecting_client
    headers = {"X-CMDDeck-CSRF": c.csrf, "Origin": "http://testserver"}
    assert [x["id"] for x in c.get("/api/v1/collectors").json()] == ["t"]
    assert c.post("/api/v1/collections", json={"collectors": ["t"]}).status_code == 403  # CSRF nélkül
    assert c.post("/api/v1/collections", json={"collectors": ["rm -rf"]}, headers=headers).status_code == 400
    assert c.post("/api/v1/collections", json={}, headers=headers).status_code == 400
    response = c.post("/api/v1/collections", json={"all": True}, headers=headers)
    assert response.status_code == 202
    c.manager.wait(10)
    report = c.get(f"/api/v1/collections/{response.json()['run_id']}").json()
    assert not report["running"] and report["results"][0]["status"] == "ok"
    assert c.get("/api/v1/variants/lsblk@linux").json()["status"] == "verified_local"
    assert c.get("/api/v1/changes").json() == []
