"""Aktuelle Kurse (kostenlos) für die Bewertung des Depots.

- Aktien, ETFs und Devisen: Yahoo Finance über yfinance, 1-Minuten-Bars, ein Sammelabruf.
- Solana: Kraken Public API (läuft rund um die Uhr, ohne Key); Yahoo als Ersatz.
- WEBJ.DE hat bei Yahoo keine Intraday-Kurse: Ersatz WEBG.DE (Euro), in USD umgerechnet.

Die Kurse werden CACHE_SECONDS lang zwischengespeichert. Schlägt ein Abruf fehl, bleiben die
letzten Kurse stehen; ohne Kurse rechnet das Dashboard mit den Wochenkursen aus der CSV.
Abgefragt werden nur Ticker-Symbole, keine Depotdaten.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from datetime import datetime, timezone
from threading import Lock

CACHE_SECONDS = int(os.environ.get("FINANCIAL_ANALYTICS_LIVE_CACHE", "60"))
FIRST_WAIT_SECONDS = 4.0  # beim allerersten Abruf höchstens so lange auf Kurse warten
FX = ["EURUSD=X", "GBPEUR=X"]
FALLBACK_EUR = {"WEBJ.DE": "WEBG.DE"}  # Ticker → Euro-Notierung (Ziel in USD)
KRAKEN = {"SOL-EUR": "SOLEUR"}

_cache: dict = {"at": 0.0, "data": None, "running": None}
_lock = Lock()


def enabled() -> bool:
    return os.environ.get("FINANCIAL_ANALYTICS_LIVE", "1") != "0"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def fetch_yahoo(tickers: list[str]) -> dict[str, dict]:
    """Letzter 1-Minuten-Schlusskurs je Ticker mit Zeitstempel."""
    import yfinance as yf

    df = yf.download(tickers, period="5d", interval="1m", progress=False, threads=False, auto_adjust=False)
    out: dict[str, dict] = {}
    if df is None or df.empty:
        return out
    close = df["Close"]
    for t in tickers:
        if t not in close:
            continue
        col = close[t].dropna()
        if col.empty:
            continue
        out[t] = {"preis": float(col.iloc[-1]), "zeit": _iso(col.index[-1].to_pydatetime()), "quelle": "Yahoo"}
    return out


def fetch_kraken(pair: str) -> dict | None:
    with urllib.request.urlopen(f"https://api.kraken.com/0/public/Ticker?pair={pair}", timeout=10) as r:
        body = json.load(r)
    if body.get("error"):
        raise RuntimeError(", ".join(body["error"]))
    res = next(iter(body["result"].values()))
    return {"preis": float(res["c"][0]), "zeit": _iso(datetime.now(timezone.utc)), "quelle": "Kraken"}


def fetch(tickers: list[str]) -> dict:
    """Alle Kurse holen. Fehler einzelner Quellen landen in `fehler`, nicht als Ausnahme."""
    wanted = list(dict.fromkeys(tickers + FX))
    query = list(dict.fromkeys(wanted + [FALLBACK_EUR[t] for t in wanted if t in FALLBACK_EUR]))
    fehler = []
    try:
        kurse = fetch_yahoo(query)
    except Exception as e:  # noqa: BLE001 – Quelle ausgefallen: weiter mit dem, was da ist
        kurse = {}
        fehler.append(f"Yahoo: {e}")

    for t, src in FALLBACK_EUR.items():
        if t in wanted and t not in kurse and src in kurse and "EURUSD=X" in kurse:
            kurse[t] = {"preis": kurse[src]["preis"] * kurse["EURUSD=X"]["preis"],
                        "zeit": kurse[src]["zeit"], "quelle": f"Yahoo ({src}, in USD)"}
    for t, pair in KRAKEN.items():
        if t in wanted:
            try:
                kurse[t] = fetch_kraken(pair)
            except Exception as e:  # noqa: BLE001
                fehler.append(f"Kraken: {e}")

    kurse = {t: kurse[t] for t in wanted if t in kurse}
    fehlend = [t for t in wanted if t not in kurse]
    if fehlend:
        fehler.append("ohne Kurs: " + ", ".join(fehlend))
    boerse = [k["zeit"] for t, k in kurse.items() if t not in KRAKEN and t not in FX]
    return {
        "abruf": _iso(datetime.now(timezone.utc)),
        "boerse_stand": max(boerse) if boerse else None,
        "kurse": kurse,
        "fehler": "; ".join(fehler) or None,
    }


def _refresh(tickers: list[str]) -> None:
    """Neue Kurse holen und in den Cache legen (läuft im Hintergrund-Thread)."""
    try:
        data = fetch(tickers)
        with _lock:
            if not data["kurse"] and _cache["data"]:
                # Komplettausfall: letzte Kurse behalten, Fehler melden
                data = {**_cache["data"], "fehler": data["fehler"], "veraltet": True}
            _cache.update(at=time.time(), data=data)
    finally:
        _cache["running"] = None


def get(tickers: list[str], force: bool = False, wait: float = FIRST_WAIT_SECONDS) -> dict | None:
    """Kurse aus dem Cache; sind sie älter als CACHE_SECONDS, wird im Hintergrund neu geholt.

    Vorhandene Kurse kommen sofort zurück (die Seite wartet nicht auf Yahoo). Nur wenn noch
    gar keine da sind, wird bis zu `wait` Sekunden auf den ersten Abruf gewartet; danach
    gelten bis zum nächsten Laden die Wochenkurse. None, wenn Live-Kurse ausgeschaltet sind.
    """
    if not enabled():
        return None
    with _lock:
        stale = force or time.time() - _cache["at"] >= CACHE_SECONDS
        job = _cache.get("running")
        if stale and job is None:
            job = threading.Thread(target=_refresh, args=(tickers,), daemon=True)
            _cache["running"] = job
            job.start()
        data = _cache["data"]
    if job is not None and (data is None or force):
        job.join(wait)
        data = _cache["data"]
    return data


def merge_into_kurse(kurse: list[dict], live: dict | None) -> tuple[list[dict], bool]:
    """Wochenkurse um eine Zeile mit den Live-Kursen ergänzen.

    Die neue Zeile startet als Kopie der letzten Wochenzeile (fehlende Live-Kurse bleiben so
    beim letzten bekannten Wert) und trägt das heutige Datum. Liegt die letzte Wochenzeile
    schon auf oder nach heute, werden nur ihre Kurse ersetzt. Die CSV bleibt unverändert.
    """
    if not live or not live.get("kurse") or not kurse:
        return kurse, False
    today = live["abruf"][:10]
    last = kurse[-1]
    row = {**last, **{t: repr(k["preis"]) for t, k in live["kurse"].items() if t in last}}
    if today > last["week"]:
        row["week"] = today
        return kurse + [row], True
    return kurse[:-1] + [row], True
