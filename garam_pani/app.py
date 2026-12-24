"""Thin FastAPI layer reusing garam_pani.api and serving web/."""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from .api import dispatch
from .sql_store import SqlStore

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="Garam Pani")
STORE = SqlStore(os.environ.get("DATABASE_URL"))


@app.api_route("/api/{path:path}", methods=["GET", "POST"])
async def api_proxy(path: str, request: Request) -> Response:
    raw = await request.body()
    if len(raw) > 100_000:
        return JSONResponse({"error": "Request too large"}, status_code=413)
    try:
        body = json.loads(raw) if raw else {}
    except (ValueError, UnicodeError):
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)
    headers = {k.lower(): v for k, v in request.headers.items()}
    status, payload = dispatch(request.method, "/" + path, body, headers, STORE)
    return JSONResponse(
        content=payload,
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEB_ROOT / "index.html")


@app.get("/{filename:path}")
async def static_files(filename: str) -> Response:
    target = (WEB_ROOT / filename).resolve()
    if not str(target).startswith(str(WEB_ROOT.resolve())) or not target.is_file():
        return Response(status_code=404)
    return FileResponse(target)
