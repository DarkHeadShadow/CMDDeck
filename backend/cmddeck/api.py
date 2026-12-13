"""Helyi HTTP API és a lefordított felület kiszolgálása (terv 10. fejezet)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Callable

from fastapi import Body, FastAPI, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, accounts, bundles, catalog, db, evidence, ollama, queries, tldr, userdata
from .collectors.service import (CollectionBusy, CollectionManager, acknowledge_change, change_detail,
                                 recent_changes, run_report)
from .compose import ComposeError, apply_evidence, compose
from .messages import ApiError
from .platform_info import running_distro, running_os
from .security import CSRF_HEADER, INSTANCE_HEADER, SESSION_COOKIE, SessionManager

# Munkamenet nélkül is elérhető útvonalak. A felület statikus fájljai nem tartalmaznak
# adatot; minden adat az /api/ alatt, munkamenethez kötve érhető el.
_PUBLIC_API = {"/api/v1/health", "/api/v1/instance/launch-token", "/api/v1/instance/shutdown"}
# Szerver mód (közös katalógus): bejelentkezés nélkül csak ezek érhetők el.
_SERVER_PUBLIC_API = {"/api/v1/health", "/api/v1/session", "/api/v1/login"}
# Szerver módban tiltott útvonalak: helyi indító, példánykezelés, Kilépés gomb (a szolgáltatást a systemd kezeli).
_SERVER_BLOCKED = ("/launch", "/api/v1/instance/", "/api/v1/shutdown")
# Olvasó szerepkörrel is engedélyezett, nem GET kérések (nem módosítanak tartalmat).
_READER_WRITES = {"/api/v1/compose", "/api/v1/logout"}


class LoginBody(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=accounts.PASSWORD_MAX)


class ComposeRequest(BaseModel):
    composer_id: str = Field(max_length=64)
    selection: dict[str, Any] = Field(default_factory=dict)


class OllamaSettingsBody(BaseModel):
    enabled: bool
    url: str = Field(default=ollama.DEFAULT_URL, max_length=200)
    model: str = Field(default="", max_length=200)


class AiDraftBody(BaseModel):
    tab: str = Field(max_length=16)


class AiApproveBody(BaseModel):
    tab: str = Field(max_length=16)
    text: str = Field(max_length=ollama.DRAFT_MAX_CHARS)
    model: str = Field(default="", max_length=200)
    source_sha256: str | None = Field(default=None, max_length=64)


class CollectionRequest(BaseModel):
    # Csak gyűjtőazonosítók a katalógusból; parancsot vagy argumentumot a kliens nem küldhet.
    collectors: list[str] | None = Field(default=None, max_length=500)
    all: bool = False


def create_app(
    conn: sqlite3.Connection,
    catalog_dir: Path,
    frontend_dist: Path,
    sessions: SessionManager,
    on_shutdown: Callable[[], None] = lambda: None,
    collections: CollectionManager | None = None,
    imports: bundles.ImportManager | None = None,
    server: bool = False,
    throttle: accounts.LoginThrottle | None = None,
) -> FastAPI:
    """Alkalmazásgyár: minden függőség kívülről jön, így tesztből is felépíthető.

    ``server=True``: közös katalógus a hálózaton (Proxmox LXC). Jelszavas belépés,
    olvasó/szerkesztő szerep, Secure süti (HTTPS mögött), a helyi indító és a
    Kilépés gomb letiltva. Alapból (asztali mód) minden a korábbiak szerint működik."""
    throttle = throttle or accounts.LoginThrottle()
    app = FastAPI(title="CMDDeck", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    composers = catalog.load_composers(catalog_dir)
    guides = catalog.load_guides(catalog_dir)

    @app.exception_handler(ApiError)
    async def api_error(_request: Request, error: ApiError) -> JSONResponse:
        # A ``detail`` magyar (CLI, régi kliens); a felület angol módban a ``detail_en``-t mutatja.
        return JSONResponse({"detail": error.hu, "detail_en": error.en}, status_code=error.status)

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        if not sessions.host_ok(request.headers.get("host")):
            return JSONResponse({"detail": "Ismeretlen Host fejléc", "detail_en": "Unknown Host header"},
                                status_code=421)
        path = request.url.path
        session_id = request.cookies.get(SESSION_COOKIE)
        if server:
            denied = _server_guard(request, path, session_id)
            if denied is not None:
                return denied
        elif path.startswith("/api/") and path not in _PUBLIC_API:
            if not sessions.csrf_for(session_id):
                return JSONResponse({"detail": "Nincs érvényes munkamenet; indítsd újra a CMDDecket.",
                                     "detail_en": "No valid session; restart CMDDeck."}, status_code=401)
            if request.method not in ("GET", "HEAD") and not (
                sessions.origin_ok(request.headers.get("origin"))
                and sessions.csrf_ok(session_id, request.headers.get(CSRF_HEADER))
            ):
                return JSONResponse({"detail": "CSRF-ellenőrzés sikertelen", "detail_en": "CSRF check failed"},
                                    status_code=403)
        response = await call_next(request)
        if server:
            # Szerver módban a felület és az API sem kerülhet gyorsítótárba más felhasználó számára.
            response.headers.setdefault("Cache-Control", "no-store")
        # Csak saját eredetű erőforrás: a felület garantáltan offline, idegen kódot nem tölt.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; font-src 'self'; object-src 'none';"
            " frame-ancestors 'none'; base-uri 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def _server_guard(request: Request, path: str, session_id: str | None) -> JSONResponse | None:
        """Szerver mód: bejelentkezés, szerep és CSRF ellenőrzése. None = mehet tovább."""
        if path == "/launch" or path.startswith(_SERVER_BLOCKED[1:]):
            return JSONResponse({"detail": "Szerver módban nem elérhető", "detail_en": "Not available in server mode"},
                                status_code=404)
        if not path.startswith("/api/"):
            return None  # a felület statikus fájljai (a belépőképernyő is ezekből áll)
        writing = request.method not in ("GET", "HEAD")
        if writing and not sessions.origin_ok(request.headers.get("origin")):
            return JSONResponse({"detail": "Idegen eredetű kérés", "detail_en": "Cross-origin request"}, status_code=403)
        if path in _SERVER_PUBLIC_API:
            if path == "/api/v1/login" and not request.headers.get("origin"):
                # A belépésnek nincs még CSRF-tokene: böngészőből az Origin fejléc kötelező.
                return JSONResponse({"detail": "Hiányzó Origin fejléc", "detail_en": "Missing Origin header"}, status_code=403)
            return None
        username = sessions.user_of(session_id)
        user = accounts.get_user(conn, username) if username else None
        if user is None or user.disabled:
            sessions.end_session(session_id)
            return JSONResponse({"detail": "Jelentkezz be.", "detail_en": "Please sign in."}, status_code=401)
        request.state.user = user
        if writing:
            if not sessions.csrf_ok(session_id, request.headers.get(CSRF_HEADER)):
                return JSONResponse({"detail": "CSRF-ellenőrzés sikertelen", "detail_en": "CSRF check failed"}, status_code=403)
            if not user.can_edit and path not in _READER_WRITES:
                return JSONResponse({"detail": "Olvasó szerepkörrel nem módosíthatsz.",
                                     "detail_en": "Readers cannot make changes."}, status_code=403)
        return None

    # ---------------------------------------------------------- munkamenet

    def _session_info(session_id: str | None) -> dict[str, Any]:
        info: dict[str, Any] = {"csrf_token": sessions.csrf_for(session_id) or "", "mode": "server" if server else "local",
                                "user": None}
        if server:
            username = sessions.user_of(session_id)
            user = accounts.get_user(conn, username) if username else None
            if user and not user.disabled:
                info["user"] = {"username": user.username, "role": user.role}
            else:
                info["csrf_token"] = ""
        return info

    @app.post("/api/v1/login")
    def login(body: LoginBody, request: Request) -> Any:
        if not server:
            raise ApiError(404, "Csak szerver módban", "Server mode only")
        client = request.client.host if request.client else "?"
        wait = throttle.retry_after(body.username, client)
        if wait > 0:
            raise ApiError(429, f"Túl sok hibás próbálkozás; várj {int(wait) + 1} másodpercet.",
                           f"Too many failed attempts; wait {int(wait) + 1} seconds.")
        user = accounts.authenticate(conn, body.username, body.password)
        if user is None:
            throttle.failed(body.username, client)
            raise ApiError(401, "Hibás felhasználónév vagy jelszó.", "Wrong username or password.")
        throttle.succeeded(body.username, client)
        sessions.end_session(request.cookies.get(SESSION_COOKIE))  # munkamenet-rögzítés ellen
        session_id = sessions.new_user_session(user.username)
        response = JSONResponse(_session_info(session_id))
        response.set_cookie(SESSION_COOKIE, session_id, httponly=True, samesite="strict", secure=True, path="/")
        return response

    @app.post("/api/v1/logout")
    def logout(request: Request) -> Any:
        sessions.end_session(request.cookies.get(SESSION_COOKIE))
        response = JSONResponse({"ok": True})
        response.delete_cookie(SESSION_COOKIE, path="/", secure=server, httponly=True, samesite="strict")
        return response

    @app.get("/launch")
    def launch(token: str = Query(max_length=64)) -> Any:
        session_id = sessions.redeem_launch_token(token)
        if not session_id:
            return PlainTextResponse("Érvénytelen vagy már felhasznált indító azonosító. "
                                     "Indítsd a CMDDecket újra az indítóval.", status_code=403)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(SESSION_COOKIE, session_id, httponly=True, samesite="strict", path="/")
        return response

    @app.post("/api/v1/instance/launch-token")
    def instance_launch_token(request: Request) -> dict[str, str]:
        # A második példány a zárfájlban lévő titokkal kér új indító azonosítót,
        # így a már futó felületet nyithatja meg (terv 9. fejezet).
        if not sessions.instance_ok(request.headers.get(INSTANCE_HEADER)):
            raise ApiError(403, "Érvénytelen példánytitok", "Invalid instance secret")
        return {"token": sessions.new_launch_token()}

    @app.post("/api/v1/instance/shutdown")
    def instance_shutdown(request: Request) -> dict[str, bool]:
        # `cmddeck stop` és a telepítő frissítés előtt ezzel állítja le a futó példányt;
        # csak a zárfájlban lévő (felhasználó által olvasható) példánytitokkal.
        if not sessions.instance_ok(request.headers.get(INSTANCE_HEADER)):
            raise ApiError(403, "Érvénytelen példánytitok", "Invalid instance secret")
        on_shutdown()
        return {"ok": True}

    @app.get("/api/v1/session")
    def session(request: Request) -> dict[str, Any]:
        return _session_info(request.cookies.get(SESSION_COOKIE))

    @app.post("/api/v1/shutdown")
    def shutdown() -> dict[str, bool]:
        on_shutdown()
        return {"ok": True}

    # ---------------------------------------------------------- adatok

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"app": "cmddeck", "version": __version__}

    @app.get("/api/v1/meta")
    def meta() -> dict[str, Any]:
        return {
            "version": __version__,
            "schema_version": db.current_version(conn),
            "running_os": running_os(),
            "running_distro": running_distro(),
            "mode": "server" if server else "local",
        }

    @app.get("/api/v1/categories")
    def categories() -> list[dict[str, Any]]:
        return queries.category_tree(conn)

    @app.get("/api/v1/categories/{category_id}/sheet")
    def sheet(category_id: str, platform: str | None = Query(None, pattern=_platform_pattern()),
              forensic: str | None = Query(None, pattern=_FORENSIC_PATTERN)) -> dict[str, Any]:
        result = queries.category_sheet(conn, category_id, platform, forensic)
        if result is None:
            raise ApiError(404, "Nincs ilyen kategória", "No such category")
        return result

    @app.get("/api/v1/tools")
    def tools(q: str = Query("", max_length=200),
              platform: str | None = Query(None, pattern=_platform_pattern()),
              limit: int = Query(50, ge=1, le=200),
              forensic: str | None = Query(None, pattern=_FORENSIC_PATTERN)) -> dict[str, Any]:
        return {"items": queries.search(conn, q, platform, limit, forensic)}

    @app.get("/api/v1/variants/{variant_id}")
    def variant(variant_id: str) -> dict[str, Any]:
        result = queries.variant_sheet(conn, variant_id)
        if result is None:
            raise ApiError(404, "Nincs ilyen változat", "No such variant")
        result["composers"] = [{"id": c["id"], "title_hu": c["title_hu"], "title_en": c.get("title_en", "")}
                               for c in composers.values() if c["variant_id"] == variant_id]
        return result

    @app.get("/api/v1/sources/{source_id}")
    def source(source_id: int) -> dict[str, Any]:
        result = queries.source_document(conn, source_id)
        if result is None:
            raise ApiError(404, "Nincs ilyen forrás", "No such source")
        return result

    @app.get("/api/v1/sources/{left_id}/diff/{right_id}")
    def diff(left_id: int, right_id: int) -> dict[str, Any]:
        result = queries.source_diff(conn, left_id, right_id)
        if result is None:
            raise ApiError(404, "Nincs ilyen forrás", "No such source")
        return result

    @app.get("/api/v1/equivalents")
    def equivalents() -> list[dict[str, Any]]:
        return queries.all_equivalents(conn)

    def _verified_composer(composer_id: str) -> dict[str, Any]:
        """A definíció a helyi igazolással: a felület és az összeállítás ugyanazt látja,
        így a felületen tiltott elemet az API sem fogadja el."""
        definition = composers.get(composer_id)
        if definition is None:
            raise ApiError(404, "Nincs ilyen összeállító", "No such composer")
        return apply_evidence(definition, evidence.for_variant(conn, definition["variant_id"]))

    # ------------------------------------------------------- verziók és AI-piszkozat (M10)

    @app.get("/api/v1/variants/{variant_id}/versions")
    def variant_versions(variant_id: str) -> dict[str, Any]:
        if not conn.execute("SELECT 1 FROM variants WHERE id = ?", (variant_id,)).fetchone():
            raise ApiError(404, "Nincs ilyen változat", "No such variant")
        return queries.version_matrix(conn, variant_id)

    def _ollama(call: Callable[[], Any]) -> Any:
        try:
            return call()
        except ollama.OllamaError as error:
            raise ApiError(error.status, error.hu, error.en) from error

    @app.get("/api/v1/settings/ollama")
    def ollama_settings() -> dict[str, Any]:
        return ollama.load_settings(conn).public()

    @app.put("/api/v1/settings/ollama")
    def save_ollama_settings(body: OllamaSettingsBody) -> dict[str, Any]:
        return _ollama(lambda: ollama.save_settings(conn, body.enabled, body.url, body.model).public())

    @app.get("/api/v1/ollama/models")
    def ollama_models(url: str | None = None) -> dict[str, Any]:
        settings = ollama.load_settings(conn)
        if url:
            settings.url = url
        return {"models": _ollama(lambda: ollama.list_models(settings))}

    @app.post("/api/v1/variants/{variant_id}/ai-draft")
    def ai_draft(variant_id: str, body: AiDraftBody) -> dict[str, Any]:
        return _ollama(lambda: ollama.draft(conn, variant_id, body.tab))

    @app.post("/api/v1/variants/{variant_id}/ai-approve")
    def ai_approve(variant_id: str, body: AiApproveBody) -> dict[str, Any]:
        return {"id": _ollama(lambda: ollama.approve(conn, variant_id, body.tab, body.text, body.model,
                                                     body.source_sha256))}

    @app.delete("/api/v1/ai-texts/{explanation_id}")
    def ai_delete(explanation_id: int) -> dict[str, Any]:
        _ollama(lambda: ollama.delete_approved(conn, explanation_id))
        return {"ok": True}

    @app.get("/api/v1/guides")
    def guide_list(os: str | None = None) -> list[dict[str, Any]]:
        """Vezetett folyamatok listája lépések nélkül; os: linux | windows szűrő."""
        return [{key: value for key, value in g.items() if key != "steps"} | {"step_count": len(g["steps"])}
                for g in guides if os in (None, "", g["os"])]

    @app.get("/api/v1/guides/{guide_id}")
    def guide_detail(guide_id: str) -> dict[str, Any]:
        for g in guides:
            if g["id"] == guide_id:
                return g
        raise ApiError(404, "Nincs ilyen vezetett folyamat", "No such guide")

    @app.get("/api/v1/composers/{composer_id}")
    def composer(composer_id: str) -> dict[str, Any]:
        return _verified_composer(composer_id)

    @app.post("/api/v1/compose")
    def compose_command(body: ComposeRequest) -> dict[str, Any]:
        # Csak szöveget állít elő; futtató végpont nincs és nem is lesz.
        definition = _verified_composer(body.composer_id)
        try:
            result = compose(definition, body.selection)
        except ComposeError as error:
            raise ApiError.from_error(400, error) from error
        return {"command": result.command, "effects": result.effects,
                "warnings_hu": result.warnings_hu, "warnings_en": result.warnings_en}

    # ------------------------------------------------------------ gyűjtés (M2)

    def _manager() -> CollectionManager:
        if collections is None:
            raise ApiError(503, "A gyűjtés ebben a módban nem érhető el", "Collection is not available in this mode")
        return collections

    @app.get("/api/v1/collectors")
    def collectors() -> list[dict[str, Any]]:
        return [{"id": s.id, "variant_id": s.variant_id, "kind": s.kind, "command": s.display_command(),
                 "reviewed": s.reviewed_side_effects, "note_hu": s.note_hu} for s in _manager().available()]

    @app.post("/api/v1/collections", status_code=202)
    def start_collection(body: CollectionRequest) -> dict[str, int]:
        if body.all == (body.collectors is not None):
            raise ApiError(400, "Add meg vagy a gyűjtők listáját, vagy az all=true értéket",
                           "Give either a list of collectors or all=true")
        try:
            run_id = _manager().start(conn, None if body.all else body.collectors)
        except KeyError as error:
            raise ApiError(400, f"Ismeretlen vagy más rendszerre szóló gyűjtő: {error.args[0]}",
                           f"Unknown collector or one for another system: {error.args[0]}") from error
        except CollectionBusy as error:
            raise ApiError(409, str(error), "A collection is already running") from error
        return {"run_id": run_id}

    @app.get("/api/v1/collections/{collection_id}")
    def collection(collection_id: int) -> dict[str, Any]:
        report = run_report(conn, collection_id)
        if report is None:
            raise ApiError(404, "Nincs ilyen gyűjtés", "No such collection")
        return report

    @app.get("/api/v1/changes")
    def changes(limit: int = Query(50, ge=1, le=500), pending: bool = False) -> list[dict[str, Any]]:
        return recent_changes(conn, limit, pending_only=pending)

    @app.get("/api/v1/changes/{change_id}")
    def change(change_id: int) -> dict[str, Any]:
        detail = change_detail(conn, change_id)
        if detail is None:
            raise ApiError(404, "Nincs ilyen változás", "No such change")
        return detail

    @app.post("/api/v1/changes/{change_id}/acknowledge")
    def acknowledge(change_id: int) -> dict[str, bool]:
        if not acknowledge_change(conn, change_id):
            raise ApiError(404, "Nincs ilyen változás", "No such change")
        return {"ok": True}

    # ------------------------------------------------------------- import (M4)
    pending_imports = imports or bundles.ImportManager()

    async def _read_limited(request: Request) -> bytes:
        """A kérés törzse méretkorláttal: a korlát fölötti csomagot végig sem olvassuk."""
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > bundles.MAX_BUNDLE_BYTES:
            raise ApiError(413, "A csomag túl nagy", "The bundle is too large")
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > bundles.MAX_BUNDLE_BYTES:
                raise ApiError(413, "A csomag túl nagy", "The bundle is too large")
        return bytes(body)

    @app.post("/api/v1/imports/preview")
    async def import_preview(request: Request) -> dict[str, Any]:
        try:
            parsed = bundles.parse(await _read_limited(request))
        except bundles.BundleError as error:
            raise ApiError.from_error(400, error) from error
        return {"import_id": pending_imports.stage(parsed), **bundles.preview(conn, parsed)}

    @app.post("/api/v1/imports/tldr/preview")
    async def tldr_preview(request: Request, release: str = Query("", max_length=40)) -> dict[str, Any]:
        # A tldr-kiadás zipje a törzsben; csak olvassuk, semmit nem bontunk ki lemezre.
        try:
            loaded = tldr.load_bytes(await _read_limited(request), release or None)
        except tldr.TldrError as error:
            raise ApiError.from_error(400, error) from error
        return {"import_id": pending_imports.stage(loaded), **tldr.preview(conn, loaded)}

    @app.post("/api/v1/imports/{import_id}/commit")
    def import_commit(import_id: str) -> dict[str, Any]:
        parsed = pending_imports.take(import_id)
        if isinstance(parsed, tldr.TldrRelease):
            return tldr.commit(conn, parsed)
        if isinstance(parsed, userdata.PendingImport):
            return userdata.commit(conn, parsed.data)
        if parsed is None:
            raise ApiError(404, "Az előnézet lejárt vagy már véglegesítve lett; töltsd fel újra",
                           "The preview has expired or was already committed; upload it again")
        return bundles.commit(conn, parsed)

    @app.get("/api/v1/datasets")
    def datasets() -> list[dict[str, Any]]:
        return bundles.list_datasets(conn)

    @app.delete("/api/v1/datasets/{dataset_id}")
    def delete_dataset(dataset_id: str) -> dict[str, bool]:
        if not bundles.delete_imported(conn, dataset_id):
            raise ApiError(404, "Nincs ilyen importált adathalmaz (csak importált törölhető)",
                           "No such imported dataset (only imported ones can be deleted)")
        return {"ok": True}

    # ---------------------------------------------------------- saját tartalom (M7)
    # A törzs szabad JSON-objektum; a teljes ellenőrzés a userdata modulban van (az API és a
    # CLI ugyanazt a szabályt használja). Hiba esetén semmi nem változik.

    def _user(action: Callable[[], Any]) -> Any:
        try:
            return action()
        except userdata.UserDataError as error:
            raise ApiError.from_error(400, error) from error

    @app.get("/api/v1/favorites")
    def favorites(platform: str | None = Query(None, pattern=_platform_pattern()),
                  forensic: str | None = Query(None, pattern=_FORENSIC_PATTERN)) -> dict[str, Any]:
        return {"items": queries.favorites(conn, platform, forensic)}

    @app.put("/api/v1/favorites/{tool_id}")
    def set_favorite(tool_id: str, on: bool = Body(..., embed=True)) -> dict[str, bool]:
        _user(lambda: userdata.set_favorite(conn, tool_id, on))
        return {"ok": True, "favorite": on}

    @app.post("/api/v1/tools/{tool_id}/notes")
    def add_note(tool_id: str, text: str = Body(..., embed=True, max_length=userdata.LIMITS["note"])) -> dict[str, Any]:
        return {"uuid": _user(lambda: userdata.add_note(conn, tool_id, text))}

    @app.put("/api/v1/notes/{note_id}")
    def update_note(note_id: str, text: str = Body(..., embed=True, max_length=userdata.LIMITS["note"])) -> dict[str, bool]:
        _user(lambda: userdata.update_note(conn, note_id, text))
        return {"ok": True}

    @app.delete("/api/v1/notes/{note_id}")
    def delete_note(note_id: str) -> dict[str, bool]:
        _user(lambda: userdata.delete_note(conn, note_id))
        return {"ok": True}

    @app.post("/api/v1/user/categories")
    def create_category(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        return {"id": _user(lambda: userdata.create_category(conn, payload))}

    @app.put("/api/v1/user/categories/{category_id}")
    def update_category(category_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, bool]:
        _user(lambda: userdata.update_category(conn, category_id, payload))
        return {"ok": True}

    @app.delete("/api/v1/user/categories/{category_id}")
    def delete_category(category_id: str) -> dict[str, bool]:
        _user(lambda: userdata.delete_category(conn, category_id))
        return {"ok": True}

    @app.put("/api/v1/user/categories/{category_id}/tools/{tool_id}")
    def link_tool(category_id: str, tool_id: str, on: bool = Body(..., embed=True)) -> dict[str, bool]:
        _user(lambda: userdata.set_category_link(conn, tool_id, category_id, on))
        return {"ok": True}

    @app.get("/api/v1/user/tools/{tool_id}")
    def tool_form(tool_id: str) -> dict[str, Any]:
        return _user(lambda: userdata.tool_form(conn, tool_id))

    @app.post("/api/v1/user/tools")
    def create_tool(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        tool_id = _user(lambda: userdata.create_tool(conn, payload))
        return {"id": tool_id, "variant_id": _first_variant(tool_id)}

    @app.put("/api/v1/user/tools/{tool_id}")
    def update_tool(tool_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        _user(lambda: userdata.update_tool(conn, tool_id, payload))
        return {"id": tool_id, "variant_id": _first_variant(tool_id)}

    @app.delete("/api/v1/user/tools/{tool_id}")
    def delete_tool(tool_id: str) -> dict[str, bool]:
        _user(lambda: userdata.delete_tool(conn, tool_id))
        return {"ok": True}

    def _first_variant(tool_id: str) -> str | None:
        row = conn.execute("SELECT id FROM variants WHERE tool_id = ? ORDER BY os, id", (tool_id,)).fetchone()
        return row[0] if row else None

    @app.post("/api/v1/variants/{variant_id}/examples")
    def add_example(variant_id: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        return {"id": _user(lambda: userdata.add_example(conn, variant_id, payload))}

    @app.put("/api/v1/examples/{example_id}")
    def update_example(example_id: int, payload: dict[str, Any] = Body(...)) -> dict[str, bool]:
        _user(lambda: userdata.update_example(conn, example_id, payload))
        return {"ok": True}

    @app.delete("/api/v1/examples/{example_id}")
    def delete_example(example_id: int) -> dict[str, bool]:
        _user(lambda: userdata.delete_example(conn, example_id))
        return {"ok": True}

    @app.get("/api/v1/user/export")
    def user_export() -> JSONResponse:
        # Letöltésként: a böngésző fájlba menti; a szerver nem ír lemezre.
        stamp = db.utc_now().replace(":", "").replace("-", "")[:15]
        return JSONResponse(userdata.export(conn), headers={
            "Content-Disposition": f'attachment; filename="cmddeck-sajat-{stamp}.json"'})

    @app.post("/api/v1/user/import/preview")
    async def user_import_preview(request: Request) -> dict[str, Any]:
        try:
            data = userdata.parse_export(await _read_limited(request))
        except userdata.UserDataError as error:
            raise ApiError.from_error(400, error) from error
        return {"import_id": pending_imports.stage(userdata.PendingImport(data)), **userdata.preview(conn, data)}

    # A lefordított felület (frontend/dist). Ha nincs buildelve, érthető hibát adunk.
    if (frontend_dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
    else:
        @app.get("/")
        def missing_frontend() -> PlainTextResponse:
            return PlainTextResponse("A felület nincs lefordítva: cd frontend && npm run build", status_code=503)

    return app


_FORENSIC_PATTERN = "^(no_modify|may_modify)$"


def _platform_pattern() -> str:
    return "^(" + "|".join(queries.PLATFORMS) + ")$"
