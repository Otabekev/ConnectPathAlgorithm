"""
ConnectPath: FastAPI entry point.

Plumbing only. It wires HTTP requests to the hand-written engine in ../engine.

Run locally (from the project root):
    .venv/Scripts/python -m uvicorn app.main:app --reload
Then open http://127.0.0.1:8000 (API docs at http://127.0.0.1:8000/docs).
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from app.api import router
from app.network import NetworkService, PersonNotFound, load_network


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
        version="0.3.0",
        description="Find the best introduction route to a professional through "
                    "mutual contacts. Every algorithm behind these endpoints is hand-written.",
        lifespan=lifespan,
    )
    if network is not None:
        app.state.network = network
    app.include_router(router)

    @app.exception_handler(PersonNotFound)
    async def person_not_found(request: Request, exc: PersonNotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.get("/health", tags=["meta"])
    def health(request: Request):
        net = request.app.state.network
        return {"status": "ok", "people": len(net.graph), "connections": net.graph.edge_count}

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index():
        return INDEX_HTML

    return app


# Temporary front door until the real UI arrives in Phase 4.
INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ConnectPath</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 3rem auto; max-width: 42rem;
           padding: 0 1rem; line-height: 1.6; color: #1a1a1a; background: #fafafa; }
    code { background: #eee; padding: .1rem .35rem; border-radius: 4px; }
    .ok { color: #137333; font-weight: 600; }
    li { margin: .25rem 0; }
  </style>
</head>
<body>
  <h1>ConnectPath</h1>
  <p class="ok">&#10003; API is running (Phase 3). The search UI and graph come in Phase 4.</p>
  <p>Try the endpoints interactively at <a href="/docs"><code>/docs</code></a>, or directly:</p>
  <ul>
    <li><a href="/api/routes?source=1&amp;target=3"><code>/api/routes?source=1&amp;target=3</code></a> &mdash; You to Tim Park</li>
    <li><a href="/api/search?source=1&amp;q=AI%20Engineer"><code>/api/search?source=1&amp;q=AI Engineer</code></a></li>
    <li><a href="/api/people?q=t"><code>/api/people?q=t</code></a> &mdash; name search</li>
    <li><a href="/api/graph"><code>/api/graph</code></a> &mdash; the whole network</li>
  </ul>
</body>
</html>"""


app = create_app()
