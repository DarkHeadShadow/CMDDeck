"""Indító: `python -m cmddeck [run] [--no-browser]`, `collect [--all | ID ...]`, `import <csomag>`,
`import-tldr <zip|mappa> [--release X]`, `build-collector`,
`backup [--out fájl]`, `restore <mentés> [--yes]`, `stop`, `version`,
`export-user [--out fájl]`, `import-user <fájl> [--yes]`,
`export-bundle [ADATHALMAZ ... | --all] [--out fájl|mappa]` (súgóadatok átvitele saját gépek között),
`serve --config <server.json>` (szerver mód, közös katalógus), `user add|list|passwd|role|disable|enable|delete`.

Szabad portot kér a 127.0.0.1-en, betölti a beépített katalógust, egyszer
használatos indító azonosítóval megnyitja a böngészőt. Ha már fut egy példány,
újat nem indít, hanem a futó felületet nyitja meg.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sqlite3
import sys
import urllib.request
import webbrowser
from pathlib import Path

from . import __version__, accounts, backup, catalog, db
from .collectors import service as collection
from .platform_info import data_dir
from .security import INSTANCE_HEADER, SessionManager

# Fejlesztői elrendezés: <projekt>/backend/cmddeck/__main__.py. A PyInstaller-csomag
# (M6) a _MEIPASS mappába bont ki, ugyanebben a relatív szerkezetben.
PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
CATALOG_DIR = PROJECT_ROOT / "catalog"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


COMMANDS = ["run", "collect", "import", "import-tldr", "build-collector", "backup", "restore", "stop", "version",
            "export-user", "import-user", "export-bundle", "serve", "user"]
USER_ACTIONS = ("add", "list", "passwd", "role", "disable", "enable", "delete")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cmddeck")
    parser.add_argument("command", nargs="?", default="run", choices=COMMANDS)
    parser.add_argument("collectors", nargs="*", help="collect: gyűjtőazonosítók; import: csomagfájl")
    parser.add_argument("--yes", action="store_true", help="import: véglegesítés kérdés nélkül")
    parser.add_argument("--release", help="import-tldr: a kiadás jelölése (pl. 2.3); alapból a fájlnévből")
    parser.add_argument("--out", type=Path, help="build-collector: kimeneti .pyz; backup, export-user: célfájl")
    parser.add_argument("--all", action="store_true", help="collect: minden, erre a rendszerre szóló gyűjtő; export-bundle: minden gyűjtött és importált adathalmaz")
    parser.add_argument("--no-browser", action="store_true", help="ne nyisson böngészőt, csak írja ki az URL-t")
    parser.add_argument("--config", type=Path, help="serve: a szerver beállításfájlja (JSON), pl. /etc/cmddeck/server.json")
    parser.add_argument("--role", choices=("reader", "editor"), help="user add: szerep (alap: reader)")
    parser.add_argument("--password-stdin", action="store_true", help="user add/passwd: jelszó a szabványos bemenetről")
    args = parser.parse_args(argv)
    _setup_output()

    if args.command == "version":
        print(f"CMDDeck {__version__} · sémaverzió {db.latest_version()} · adatkönyvtár: {data_dir()}")
        return 0
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    if args.command == "backup":
        return _backup(directory, args.out)
    if args.command == "stop":
        return _stop(directory / "instance.json")
    if args.command == "restore":
        if len(args.collectors) != 1:
            parser.error("restore: pontosan egy mentésfájlt adj meg")
        return _restore(directory, Path(args.collectors[0]), args.yes)
    try:
        return _dispatch(args, parser, directory)
    except db.SchemaTooNewError as error:
        print(f"Nem indítható: {error}", file=sys.stderr)
        return 3


def _dispatch(args: argparse.Namespace, parser: argparse.ArgumentParser, directory: Path) -> int:
    if args.command == "collect":
        return _collect(directory, args.collectors, args.all)
    if args.command == "import":
        if len(args.collectors) != 1:
            parser.error("import: pontosan egy csomagfájlt adj meg")
        return _import(directory, Path(args.collectors[0]), args.yes)
    if args.command == "import-tldr":
        if len(args.collectors) != 1:
            parser.error("import-tldr: pontosan egy zip-fájlt vagy mappát adj meg")
        return _import_tldr(directory, Path(args.collectors[0]), args.release, args.yes)
    if args.command == "export-user":
        return _export_user(directory, args.out)
    if args.command == "export-bundle":
        return _export_bundle(directory, args.collectors, args.all, args.out)
    if args.command == "import-user":
        if len(args.collectors) != 1:
            parser.error("import-user: pontosan egy JSON-fájlt adj meg")
        return _import_user(directory, Path(args.collectors[0]), args.yes)
    if args.command == "serve":
        if args.collectors or not args.config:
            parser.error("serve: csak --config <fájl> adható meg")
        return _serve_shared(directory, args.config)
    if args.command == "user":
        return _user_command(directory, args, parser)
    if args.command == "build-collector":
        default = (directory if getattr(sys, "frozen", False) else PROJECT_ROOT / "dist") / "cmddeck-collector.pyz"
        return _build_collector(args.out or default)
    if args.collectors:
        parser.error("a run parancs nem kap további argumentumot")
    lock_file = directory / "instance.json"

    existing = _launch_url_from_running(lock_file)
    if existing:
        print(f"A CMDDeck már fut, megnyitás: {existing.split('/launch')[0]}/")
        _open(existing, args.no_browser)
        return 0

    conn = _open_db(directory)
    # Minden induláskor betöltjük: idempotens, és csak a 'catalog' és 'sample'
    # adathalmazt frissíti; a gyűjtött, importált és saját adat érintetlen.
    report = catalog.load_builtin(conn, CATALOG_DIR)
    print(f"Katalógus: {report.tools} program, {report.variants} változat")
    return _serve(conn, lock_file, args.no_browser, directory / "cmddeck.sqlite3")


def _setup_output() -> None:
    """Átirányított kimenet (napló, szolgáltatás, csomagolt exe) soronként íródjon ki,
    és egy nem ábrázolható karakter se állítsa le a programot."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(line_buffering=True, errors="replace")


def _open_db(directory: Path) -> sqlite3.Connection:
    """Adatbázis megnyitása; programfrissítés után a migráció előtt automatikus mentés."""
    saved = backup.prepare_open(directory)
    if saved:
        print(f"Frissítés: a migráció előtti állapot mentve: {saved}")
    return db.connect(directory / "cmddeck.sqlite3")


def _backup(directory: Path, out: Path | None) -> int:
    """Kézi mentés; futó szerver mellett is biztonságos (SQLite backup API)."""
    target = out or directory / backup.BACKUP_DIR / f"cmddeck-{backup._stamp()}.sqlite3"
    try:
        info = backup.create(directory / backup.DB_NAME, target)
    except (OSError, backup.BackupError, sqlite3.Error) as error:
        print(f"A mentés nem sikerült: {error}", file=sys.stderr)
        return 2
    print(f"Mentés kész: {info.path} (séma {info.schema_version}, {info.tools} program)")
    return 0


def _restore(directory: Path, source: Path, yes: bool) -> int:
    """Visszaállítás leállított program mellett, előtte automatikus biztonsági mentéssel."""
    try:
        info = backup.inspect(source)
    except backup.BackupError as error:
        print(f"A visszaállítás nem lehetséges: {error}", file=sys.stderr)
        return 2
    print(f"Mentés: {source} (séma {info.schema_version}, {info.tools} program)")
    if not yes and input("A jelenlegi adatokat erre cseréled? [i/N] ").strip().lower() not in ("i", "igen", "y", "yes"):
        print("Megszakítva; semmi nem változott.")
        return 1
    running = _launch_url_from_running(directory / "instance.json") is not None
    try:
        safety = backup.restore(directory, source, running)
    except (OSError, backup.BackupError, sqlite3.Error) as error:
        print(f"A visszaállítás nem sikerült: {error}", file=sys.stderr)
        return 2
    if safety:
        print(f"A korábbi állapot mentve: {safety}")
    print("Visszaállítva. Indítsd el a CMDDecket.")
    return 0


def _export_user(directory: Path, out: Path | None) -> int:
    """Saját tartalom JSON-mentése (parancsok, példák, kategóriák, jegyzetek, kedvencek)."""
    from . import userdata

    conn = _open_db(directory)
    catalog.load_builtin(conn, CATALOG_DIR)
    data = userdata.export(conn)
    target = out or directory / f"cmddeck-sajat-{backup._stamp()}.json"
    if target.exists():
        print(f"A célfájl már létezik, nem írom felül: {target}", file=sys.stderr)
        return 2
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saját adatok mentve: {target} · {len(data['tools'])} program, {len(data['categories'])} kategória, "
          f"{len(data['examples'])} példa, {len(data['notes'])} jegyzet, {len(data['favorites'])} kedvenc")
    return 0


def _export_bundle(directory: Path, ids: list[str], all_: bool, out: Path | None) -> int:
    """Gyűjtött/importált súgóadatok csomagba írása (pl. helyi gépről a közös szerverre).

    Azonosító nélkül csak listáz. Egy adathalmaznál az --out fájl, többnél mappa (alapból
    az aktuális mappa). Meglévő fájlt nem ír felül. Csak olvas, a katalógust sem tölti újra.
    """
    from . import bundles

    conn = _open_db(directory)
    available = bundles.exportable_datasets(conn)
    if not ids and not all_:
        if not available:
            print("Nincs gyűjtött vagy importált adathalmaz.")
            return 0
        print("Exportálható adathalmazok (cmddeck export-bundle <azonosító> | --all):")
        for item in available:
            print(f"  {item['id']:<45} {item['source_count']:>5} forrás  {item['label']}")
        return 0
    targets = [item["id"] for item in available] if all_ else ids
    if out and len(targets) == 1 and not out.is_dir():
        paths = {targets[0]: out}
    else:
        folder = out or Path.cwd()
        paths = {dataset_id: folder / f"{dataset_id}.cmddeck.json" for dataset_id in targets}
    status = 0
    for dataset_id, path in paths.items():
        if path.exists():
            print(f"A célfájl már létezik, nem írom felül: {path}", file=sys.stderr)
            status = 2
            continue
        try:
            bundle = bundles.export_dataset(conn, dataset_id, __version__)
        except bundles.BundleError as error:
            print(f"{dataset_id}: {error}", file=sys.stderr)
            status = 2
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
        print(f"{path} · {len(bundle['sources'])} forrás · {bundles.machine_label(bundle['machine'])}")
    if status == 0:
        print("A csomag eredeti súgót tartalmaz: csak saját gépek között használd, ne tedd közzé.")
    return status


def _import_user(directory: Path, path: Path, yes: bool) -> int:
    """Saját-adat mentés visszatöltése: előnézet, majd megerősítés (vagy --yes)."""
    from . import userdata

    conn = _open_db(directory)
    catalog.load_builtin(conn, CATALOG_DIR)
    try:
        data = userdata.parse_export(path.read_bytes())
    except (OSError, userdata.UserDataError) as error:
        print(f"Az import nem lehetséges: {error}", file=sys.stderr)
        return 2
    summary = userdata.preview(conn, data)
    for section, counts in summary["counts"].items():
        print(f"{section:<15} {counts}")
    for problem in summary["problems"]:
        print(f"Kihagyva: {problem['section']} {problem['id']}: {problem['code']} {problem['detail_hu']}".rstrip())
    if not yes and input("Véglegesíted az importot? [i/N] ").strip().lower() not in ("i", "igen", "y", "yes"):
        print("Megszakítva; semmi nem változott.")
        return 1
    userdata.commit(conn, data)
    print("Importálva.")
    return 0


def _collect(directory: Path, ids: list[str], everything: bool) -> int:
    """Parancssori gyűjtés. A szerverrel azonos adatbázisba ír (WAL + busy_timeout)."""
    if everything == bool(ids):
        print("Adj meg gyűjtőazonosítókat, vagy használd a --all kapcsolót.", file=sys.stderr)
        return 2
    db_path = directory / "cmddeck.sqlite3"
    conn = _open_db(directory)
    catalog.load_builtin(conn, CATALOG_DIR)
    manager = collection.CollectionManager(lambda: db.connect(db_path), collection.load_specs(CATALOG_DIR, conn))
    try:
        run_id = manager.start(conn, None if everything else ids)
    except KeyError as error:
        print(f"Ismeretlen vagy más rendszerre szóló gyűjtő: {error.args[0]}", file=sys.stderr)
        return 2
    manager.wait()
    report = collection.run_report(conn, run_id) or {"results": []}
    for item in report["results"]:
        runtime = f" [{item['runtime']}]" if item["runtime"] else ""
        change = " (VÁLTOZOTT)" if item["change_id"] else ""
        print(f"{item['status']:<16} {item['collector_id']}{runtime}{change} {item['message']}".rstrip())
    print(f"Összesítés: {(report.get('result') or {}).get('counts')}")
    return 0


def _import(directory: Path, bundle_path: Path, yes: bool) -> int:
    """Csomag importja parancssorból: előnézet, majd megerősítés (vagy --yes)."""
    from . import bundles

    conn = _open_db(directory)
    catalog.load_builtin(conn, CATALOG_DIR)
    try:
        parsed = bundles.parse(bundle_path.read_bytes())
    except (OSError, bundles.BundleError) as error:
        print(f"Az import nem lehetséges: {error}", file=sys.stderr)
        return 2
    summary = bundles.preview(conn, parsed)
    print(f"Forrásgép: {summary['label']} ({summary['machine']['fingerprint']}) · készült: {summary['created_at_utc']}")
    print(f"Források: {summary['counts']} · kihagyva (ismeretlen változat): {len(summary['skipped'])}")
    for warning in summary["warnings"]:
        print(f"Figyelem: {warning}")
    if not yes and input("Véglegesíted az importot? [i/N] ").strip().lower() not in ("i", "igen", "y", "yes"):
        print("Megszakítva; semmi nem változott.")
        return 1
    print(f"Importálva: {bundles.commit(conn, parsed)['counts']}")
    return 0


def _import_tldr(directory: Path, path: Path, release: str | None, yes: bool) -> int:
    """tldr-pages kiadás importja (offline: a felhasználó adja a zipet vagy mappát)."""
    from . import tldr

    conn = _open_db(directory)
    catalog.load_builtin(conn, CATALOG_DIR)
    try:
        loaded = tldr.load(path, release)
    except (OSError, tldr.TldrError) as error:
        print(f"A tldr-import nem lehetséges: {error}", file=sys.stderr)
        return 2
    summary = tldr.preview(conn, loaded)
    print(f"{summary['label']}: {summary['pages']} angol oldal ({summary['translated_pages']} fordított), "
          f"ebből {summary['matched_pages']} illeszkedik a katalógusra → {summary['variants']} változat, "
          f"{summary['examples']} példa. Licenc: {summary['attribution']}")
    if not yes and input("Véglegesíted az importot? [i/N] ").strip().lower() not in ("i", "igen", "y", "yes"):
        print("Megszakítva; semmi nem változott.")
        return 1
    print(f"Importálva: {tldr.commit(conn, loaded)['counts']}")
    return 0


def _build_collector(out: Path) -> int:
    if getattr(sys, "frozen", False):
        # Telepített kiadásban nincsenek .py források: a csomagoláskor elkészített
        # (ugyanabból a forrásból épült) .pyz-t másoljuk ki.
        import hashlib
        import shutil

        prebuilt = PROJECT_ROOT / "collector" / "cmddeck-collector.pyz"
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(prebuilt, out)
        digest = hashlib.sha256(out.read_bytes()).hexdigest()
    else:
        from .build_collector import build

        digest = build(Path(__file__).resolve().parent, CATALOG_DIR / "collectors.json", out)
    print(f"Hordozható gyűjtő: {out}\nSHA-256: {digest}\nFuttatás a forrásgépen: python3 {out.name} [--out csomag.json]")
    return 0


def _serve(conn: sqlite3.Connection, lock_file: Path, no_browser: bool, db_path: Path) -> int:
    import uvicorn  # későn töltjük be: a második példány így gyorsan kilép

    from .api import create_app

    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    sessions = SessionManager(
        allowed_hosts={f"127.0.0.1:{port}", f"localhost:{port}"},
        allowed_origins={base, f"http://localhost:{port}"},
    )
    server_ref: dict[str, uvicorn.Server] = {}

    def shutdown() -> None:
        # A Kilépés gomb: a szerver a folyamatban lévő kérés után leáll.
        server_ref["server"].should_exit = True

    # A háttérgyűjtés saját kapcsolatot nyit (sqlite3-kapcsolat nem osztható meg szálak között).
    manager = collection.CollectionManager(lambda: db.connect(db_path), collection.load_specs(CATALOG_DIR, conn))
    app = create_app(conn, CATALOG_DIR, FRONTEND_DIST, sessions, on_shutdown=shutdown, collections=manager)
    _write_lock(lock_file, {"url": base + "/", "pid": os.getpid(), "secret": sessions.instance_secret})
    # Kizárólag a loopback címen figyelünk; külső hálózati interfészen soha.
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    server_ref["server"] = server
    launch_url = f"{base}/launch?token={sessions.new_launch_token()}"
    print(f"CMDDeck: {base}/  (leállítás: Kilépés gomb vagy Ctrl+C)")
    _open(launch_url, no_browser)
    try:
        server.run()
    finally:
        lock_file.unlink(missing_ok=True)
    return 0


# ------------------------------------------------------------------ szerver mód (közös katalógus)


def load_server_config(path: Path) -> dict[str, object]:
    """A szerver beállításai. Kötelező: hostnames (a böngészőben használt nevek/címek),
    cert és key (PEM). Alapértékek: bind 0.0.0.0, port 8443."""
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"A beállításfájl nem olvasható: {path}: {error}") from error
    hostnames = config.get("hostnames")
    if not isinstance(hostnames, list) or not hostnames or not all(isinstance(h, str) and h for h in hostnames):
        raise SystemExit("A beállításfájlban a 'hostnames' nem üres lista kell legyen (pl. [\"192.168.1.20\"])")
    port = int(config.get("port", 8443))
    if not 1 <= port <= 65535:
        raise SystemExit("Érvénytelen port")
    for key in ("cert", "key"):
        if not config.get(key) or not Path(str(config[key])).is_file():
            raise SystemExit(f"Hiányzó vagy nem létező '{key}' fájl: HTTPS nélkül a szerver mód nem indul")
    return {"bind": str(config.get("bind", "0.0.0.0")), "port": port, "hostnames": hostnames,
            "cert": str(config["cert"]), "key": str(config["key"])}


def server_origins(hostnames: list[str], port: int) -> tuple[set[str], set[str]]:
    """Engedélyezett Host fejlécek és Originök (HTTPS; a 443-as port elhagyható)."""
    hosts: set[str] = set()
    origins: set[str] = set()
    for name in hostnames:
        literal = f"[{name}]" if ":" in name else name  # IPv6
        hosts.add(f"{literal}:{port}")
        origins.add(f"https://{literal}:{port}")
        if port == 443:
            hosts.add(literal)
            origins.add(f"https://{literal}")
    return hosts, origins


def _serve_shared(directory: Path, config_path: Path) -> int:
    import uvicorn

    from .api import create_app

    config = load_server_config(config_path)
    conn = _open_db(directory)
    report = catalog.load_builtin(conn, CATALOG_DIR)
    print(f"Katalógus: {report.tools} program, {report.variants} változat")
    users = accounts.list_users(conn)
    if not users:
        print("Figyelem: még nincs felhasználó. Létrehozás: cmddeck user add <név> --role editor", file=sys.stderr)
    hosts, origins = server_origins(config["hostnames"], config["port"])  # type: ignore[arg-type]
    sessions = SessionManager(allowed_hosts=hosts, allowed_origins=origins)
    manager = collection.CollectionManager(lambda: db.connect(directory / "cmddeck.sqlite3"),
                                           collection.load_specs(CATALOG_DIR, conn))
    app = create_app(conn, CATALOG_DIR, FRONTEND_DIST, sessions, collections=manager, server=True)
    print(f"CMDDeck szerver mód: {', '.join(sorted(origins))}  ({len(users)} felhasználó)")
    uvicorn.Server(uvicorn.Config(app, host=config["bind"], port=config["port"], log_level="warning",  # type: ignore[arg-type]
                                  ssl_certfile=config["cert"], ssl_keyfile=config["key"],
                                  proxy_headers=False, server_header=False)).run()
    return 0


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    import getpass

    first = getpass.getpass("Jelszó: ")
    if first != getpass.getpass("Jelszó újra: "):
        raise accounts.AccountError("A két jelszó nem egyezik", "The passwords do not match")
    return first


def _user_command(directory: Path, args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Fiókkezelés a szerveren: cmddeck user add|list|passwd|role|disable|enable|delete."""
    if not args.collectors or args.collectors[0] not in USER_ACTIONS:
        parser.error(f"user: művelet kell: {', '.join(USER_ACTIONS)}")
    action, rest = args.collectors[0], args.collectors[1:]
    conn = _open_db(directory)
    try:
        if action == "list":
            for user in accounts.list_users(conn):
                state = "letiltva" if user.disabled else "aktív"
                print(f"{user.username:<32} {user.role:<7} {state}")
            return 0
        needed = 2 if action == "role" else 1
        if len(rest) != needed:
            parser.error(f"user {action}: " + ("név és szerep kell" if action == "role" else "pontosan egy név kell"))
        name = rest[0]
        if action == "add":
            user = accounts.add_user(conn, name, _read_password(args.password_stdin), args.role or "reader")
            print(f"Létrehozva: {user.username} ({user.role})")
        elif action == "passwd":
            accounts.set_password(conn, name, _read_password(args.password_stdin))
            print(f"Jelszó módosítva: {name}")
        elif action == "role":
            print(f"Szerep: {accounts.set_role(conn, name, rest[1]).role}")
        elif action in ("disable", "enable"):
            accounts.set_disabled(conn, name, action == "disable")
            print(f"{name}: {'letiltva (a futó munkamenetei is megszűnnek)' if action == 'disable' else 'engedélyezve'}")
        elif action == "delete":
            accounts.delete_user(conn, name)
            print(f"Törölve: {name}")
    except accounts.AccountError as error:
        print(f"Hiba: {error}", file=sys.stderr)
        return 2
    return 0


def _write_lock(lock_file: Path, data: dict[str, object]) -> None:
    """A zárfájl a példánytitkot is tartalmazza, ezért csak a felhasználó olvashatja.

    Platformfüggő: Linuxon 0600 jogosultsággal hozzuk létre. Windowson a
    %LOCALAPPDATA% alapból csak a felhasználóé, ott a chmod úgysem hatásos.
    """
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    with os.fdopen(os.open(lock_file, flags, 0o600), "w", encoding="utf-8") as handle:
        json.dump(data, handle)


def _stop(lock_file: Path, timeout: float = 10.0) -> int:
    """A futó példány leállítása (telepítő frissítés előtt, szkriptek). 0: nem fut / leállt."""
    import time

    try:
        info = json.loads(lock_file.read_text(encoding="utf-8"))
        request = urllib.request.Request(
            info["url"] + "api/v1/instance/shutdown", method="POST",
            headers={INSTANCE_HEADER: info["secret"]},
        )
        urllib.request.urlopen(request, timeout=2).close()
    except (OSError, ValueError, KeyError):
        print("A CMDDeck nem fut.")
        return 0
    # A szerver a válasz után áll le, és törli a zárfájlt; addig várunk.
    deadline = time.monotonic() + timeout
    while lock_file.exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    if lock_file.exists():
        print("A CMDDeck nem állt le időben.", file=sys.stderr)
        return 1
    print("A CMDDeck leállt.")
    return 0


def _launch_url_from_running(lock_file: Path) -> str | None:
    """Ha él a zárfájlban rögzített példány, új indító URL-t kér tőle.

    Hibakezelés: elavult zárfájl (összeomlás után) vagy nem válaszoló példány
    esetén None-t adunk, és új példány indul, amely felülírja a zárfájlt.
    """
    try:
        info = json.loads(lock_file.read_text(encoding="utf-8"))
        request = urllib.request.Request(
            info["url"] + "api/v1/instance/launch-token", method="POST",
            headers={INSTANCE_HEADER: info["secret"]},
        )
        with urllib.request.urlopen(request, timeout=2) as response:
            return f"{info['url']}launch?token={json.load(response)['token']}"
    except (OSError, ValueError, KeyError):
        return None


def _open(url: str, no_browser: bool) -> None:
    if no_browser:
        print(f"Indító URL (egyszer használható): {url}")
    else:
        webbrowser.open(url)


def _free_port() -> int:
    """Szabad port az operációs rendszertől (0-s port kötése)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


if __name__ == "__main__":
    sys.exit(main())
