"""
ConnectPath — FastAPI entry point (Phase 0 skeleton).

This file is PLUMBING only. It wires HTTP requests to the hand-written
engine in ../engine. No algorithms live here.

Run locally:
    .venv/Scripts/python -m uvicorn app.main:app --reload
Then open http://127.0.0.1:8000
"""
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="ConnectPath", version="0.0.1")


@app.get("/health")
def health():
    """Liveness check used during setup and integration testing."""
    return {"status": "ok", "service": "connectpath", "phase": 0}


@app.get("/", response_class=HTMLResponse)
def index():
    """Temporary front door — proves the server runs before we build the real UI."""
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ConnectPath</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 3rem auto; max-width: 40rem;
           line-height: 1.6; color: #1a1a1a; background: #fafafa; }
    code { background: #eee; padding: .1rem .35rem; border-radius: 4px; }
    .ok { color: #137333; font-weight: 600; }
  </style>
</head>
<body>
  <h1>ConnectPath</h1>
  <p class="ok">&#10003; Server is running (Phase 0 skeleton).</p>
  <p>Find the best introduction route to a professional through mutual contacts.</p>
  <p>Health check: <code>/health</code>. The real search UI and graph come in Phase 4.</p>
</body>
</html>"""
