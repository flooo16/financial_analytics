"""FastAPI-App: liefert die berechneten Datensätze als JSON und das Frontend als statische Seite.

Start:  .venv/bin/uvicorn backend.api:app --reload
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import inflation, live, loader
from .calc import compute_all

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI(title="financial analytics", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def no_cache(request, call_next):
    """Der Browser fragt immer nach: neue Daten und geänderte Dateien zeigen sich sofort."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


_cache: dict = {"key": None, "data": None}
_lock = Lock()


def _live_tickers(wertpapiere: list[dict]) -> list[str]:
    return list(dict.fromkeys(w["ticker"] for w in wertpapiere if w.get("ticker")))  # Derivate ohne Ticker


def datasets(with_live: bool = True) -> dict:
    """Alle Datensätze. Neu gerechnet, sobald sich eine Datei in data/ ändert oder neue
    Live-Kurse da sind (höchstens einmal pro Minute)."""
    try:
        stamp = loader.stamp()
        raw = loader.load_all()
    except FileNotFoundError as e:
        raise HTTPException(503, f"Datei fehlt: {Path(e.filename).name}. Lege sie in data/ ab.") from e
    if live.enabled():  # Netz erlaubt (in Tests aus)
        inflation.refresh_if_due(loader.DATA_DIR, raw["inflation"])
    quotes = live.get(_live_tickers(raw["wertpapiere"])) if with_live else None
    key = (stamp, quotes["abruf"] if quotes else None, date.today())  # Kalender: neuer Tag
    with _lock:
        if _cache["key"] != key:
            kurse, merged = live.merge_into_kurse(raw["kurse"], quotes)
            stand = quotes["boerse_stand"][:10] if merged and quotes.get("boerse_stand") else None
            data = compute_all(raw["transaktionen"], kurse, raw["wertpapiere"], stand, raw["inflation"], raw["dividenden"])
            if merged:
                data["verlauf"][-1]["live"] = True
                data["kurse_eur"][-1]["live"] = True
            data["live"] = {
                "aktiv": merged,
                "abruf": quotes and quotes["abruf"],
                "boerse_stand": quotes and quotes["boerse_stand"],
                "fehler": quotes["fehler"] if quotes else (None if not with_live or not live.enabled() else "keine Kurse"),
                "veraltet": bool(quotes and quotes.get("veraltet")),
            }
            _cache.update(key=key, data=data)
        return _cache["data"]


@app.get("/api/data")
def all_data(live: bool = True) -> dict:
    """Alle Datensätze auf einmal – das Frontend lädt diesen Endpunkt.
    `?live=false` rechnet nur mit den Wochenkursen aus der CSV."""
    return datasets(with_live=live)


@app.get("/api/live")
def live_quotes() -> dict:
    """Die aktuellen Kurse je Ticker mit Zeitstempel und Quelle."""
    raw = loader.load_wertpapiere()
    return live.get(_live_tickers(raw)) or {"kurse": {}, "fehler": "Live-Kurse ausgeschaltet"}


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
