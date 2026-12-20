"""FastAPI-App: liefert die berechneten Datensätze als JSON und das Frontend als statische Seite.

Start:  .venv/bin/uvicorn backend.api:app --reload
"""

from __future__ import annotations

from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import loader
from .calc import compute_all

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="financial analytics", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def no_cache(request, call_next):
    """Der Browser fragt immer nach: neue Daten und geänderte Dateien zeigen sich sofort."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response

_cache: dict = {"stamp": None, "data": None}
_lock = Lock()


def datasets() -> dict:
    """Alle Datensätze; neu gerechnet, sobald sich eine Datei in data/ ändert."""
    try:
        stamp = loader.stamp()
    except FileNotFoundError as e:
        raise HTTPException(503, f"Datei fehlt: {Path(e.filename).name}. Lege sie in data/ ab.") from e
    with _lock:
        if _cache["stamp"] != stamp:
            _cache["data"] = compute_all(**loader.load_all())
            _cache["stamp"] = stamp
        return _cache["data"]


@app.get("/api/data")
def all_data() -> dict:
    """Alle Datensätze auf einmal – das Frontend lädt diesen Endpunkt."""
    return datasets()


@app.get("/api/data/{name}")
def one_dataset(name: str):
    """Ein einzelner Datensatz, z. B. /api/data/positionen."""
    d = datasets()
    if name not in d:
        raise HTTPException(404, f"Unbekannter Datensatz. Verfügbar: {', '.join(d)}")
    return d[name]


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=FRONTEND), name="frontend")
