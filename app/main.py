"""
ConnectPath: FastAPI entry point.

Plumbing only. It serves the web page (frontend/) and wires the /api requests
to the hand-written engine in ../engine.

Run locally (from the project root):
    .venv/Scripts/python -m uvicorn app.main:app --reload
Then open http://127.0.0.1:8000 (API docs at http://127.0.0.1:8000/docs).
"""
from contextlib import asynccontextmanager
from pathlib import Path
import secrets
import sqlite3

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app.account_api import router as account_router
from app.accounts import Accounts, COOKIE
from app.api import router
from app.fork_api import router as fork_router
from app.forks import sync
from app.network import NetworkService, PersonNotFound, load_network
from app.personal import PERSONAL_DB
from app.personal_api import router as personal_router

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
RESULTS_PATH = PROJECT_ROOT / "perf" / "results.json"
NO_CACHE = {"Cache-Control": "no-cache"}


def create_app(network: NetworkService | None = None, results_path: Path | None = None,
               personal_path: Path | None = None) -> FastAPI:
    """Build the app. Tests pass a ready NetworkService (and may point at
    their own benchmark results); the real server leaves both out, and the
    graph is loaded from the database at startup."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "network", None) is None:
            app.state.network = load_network()
        yield

    app = FastAPI(
        title="ConnectPath",
        version="0.4.0",
        description="Find the best introduction route to a professional through "
                    "mutual contacts. Every algorithm behind these endpoints is hand-written.",
        lifespan=lifespan,
    )
    if network is not None:
        app.state.network = network
    app.state.results_path = Path(results_path) if results_path else RESULTS_PATH
    legacy_path = personal_path or PERSONAL_DB
    app.state.accounts = Accounts(legacy_path)
    app.include_router(account_router)
    app.include_router(fork_router)
    app.state.import_secret = secrets.token_bytes(32)
    app.include_router(router)
    app.include_router(router, prefix="/personal")
    app.include_router(personal_router)
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.middleware("http")
    async def private_requests(request: Request, call_next):
        if request.url.path == "/personal" or request.url.path.startswith("/personal/"):
            allowed = {"127.0.0.1", "localhost", "::1"}
            if personal_path is not None:
                allowed.update({"testserver", "testclient"})
            origin = request.headers.get("origin")
            expected = f"{request.url.scheme}://{request.url.netloc}"
            if (request.url.hostname not in allowed
                    or not request.client or request.client.host not in allowed
                    or (origin is not None and origin != expected)
                    or request.headers.get("sec-fetch-site") == "cross-site"):
                return JSONResponse(status_code=403, content={"detail": "Personal mode requires local, same-origin access"})
            request.state.account = await run_in_threadpool(app.state.accounts.authenticate, request.cookies.get(COOKIE))
            public = request.url.path in {
                '/personal/sign-in', '/personal/api/account/register',
                '/personal/api/account/login', '/personal/api/account/logout',
            }
            if not request.state.account and not public:
                if request.url.path.startswith("/personal/api/"):
                    return JSONResponse(status_code=401, content={"detail": "Log in to access your network"},
                                        headers={"Cache-Control": "no-store"})
                return RedirectResponse("/personal/sign-in", status_code=303)
            if request.state.account:
                account_id = request.state.account["id"]
                request.state.personal = app.state.accounts.store(account_id)
                if request.url.path.startswith((
                    "/personal/api/graph", "/personal/api/people", "/personal/api/manage",
                    "/personal/api/routes", "/personal/api/search",
                    "/personal/api/revision", "/personal/api/membership", "/personal/api/profiles",
                    "/personal/api/import", "/personal/api/relationships", "/personal/api/manual-contributors",
                )) or request.url.path == "/personal/api/contributors":
                    await run_in_threadpool(sync, app.state.accounts, account_id)
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        if not request.url.path.startswith("/personal/api/"):
            return await request_validation_exception_handler(request, exc)
        errors = [{"loc": error["loc"], "msg": error["msg"]} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": errors})

    @app.exception_handler(ValueError)
    async def invalid_value(request: Request, exc: ValueError):
        if not request.url.path.startswith("/personal/api/"):
            raise exc
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity_error(request: Request, exc: sqlite3.IntegrityError):
        if not request.url.path.startswith("/personal/api/"):
            raise exc
        return JSONResponse(status_code=409, content={"detail": "Conflicting profile or relationship"})

    @app.exception_handler(PersonNotFound)
    async def person_not_found(request: Request, exc: PersonNotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.get("/health", tags=["meta"])
    def health(request: Request):
        net = request.app.state.network
        return {"status": "ok", "people": len(net.graph), "connections": net.graph.edge_count}

    @app.get("/", include_in_schema=False)
    @app.get("/personal", include_in_schema=False)
    def index():
        # no-cache: the browser must re-check the page on every load. The page
        # links its CSS/JS with ?v=..., so a fresh page always pulls fresh
        # assets; a cached page would keep pointing at the old ones.
        return FileResponse(FRONTEND_DIR / "index.html", headers=NO_CACHE)

    @app.get('/personal/sign-in', include_in_schema=False)
    def sign_in():
        return FileResponse(FRONTEND_DIR / 'sign-in.html', headers=NO_CACHE)

    @app.get("/performance", include_in_schema=False)
    def performance_page():
        return FileResponse(FRONTEND_DIR / "performance.html", headers=NO_CACHE)

    return app


app = create_app()
