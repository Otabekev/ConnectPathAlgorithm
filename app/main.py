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

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import router
from app.network import NetworkService, PersonNotFound, load_network

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(network: NetworkService | None = None) -> FastAPI:
    """Build the app. Tests pass a ready NetworkService; the real server
    leaves it out and the graph is loaded from the database at startup."""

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
    app.include_router(router)
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.exception_handler(PersonNotFound)
    async def person_not_found(request: Request, exc: PersonNotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.get("/health", tags=["meta"])
    def health(request: Request):
        net = request.app.state.network
        return {"status": "ok", "people": len(net.graph), "connections": net.graph.edge_count}

    @app.get("/", include_in_schema=False)
    def index():
        # no-cache: the browser must re-check the page on every load. The page
        # links its CSS/JS with ?v=..., so a fresh page always pulls fresh
        # assets; a cached page would keep pointing at the old ones.
        return FileResponse(FRONTEND_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
