"""Dividendendaten von Yahoo Finance (über yfinance), kostenlos.

Je Wertpapier im Depot die bisherigen Dividenden pro Stück (Ex-Tag, Betrag in der Währung des
Tickers) und, falls schon angekündigt, den nächsten Ex-Tag. Gespeichert in data/dividenden.csv:

    ticker, ex_date, amount, quelle, pay_date

quelle = historie (bezahlt) oder angekuendigt (künftiger Ex-Tag aus dem Yahoo-Kalender; Betrag
leer, weil Yahoo ihn dort nicht nennt). pay_date nur, wenn Yahoo den Zahltag kennt.

Aufruf:
    .venv/bin/python -m backend.dividenden            # Datei aktualisieren
    .venv/bin/python -m backend.dividenden --dry-run  # nur anzeigen
(update_kurse ruft das am Ende selbst auf.)
"""

from __future__ import annotations

import argparse
import csv
import logging
from datetime import date, datetime
from pathlib import Path

from .loader import DATA_DIR, DIVIDENDEN, load_wertpapiere

FIELDS = ["ticker", "ex_date", "amount", "quelle", "pay_date"]
SINCE = "2019-01-01"  # genug Historie für den Rhythmus


def _day(x) -> str | None:
    if isinstance(x, datetime):
        return x.date().isoformat()
    if isinstance(x, date):
        return x.isoformat()
    return None


def fetch_ticker(ticker: str, today: date | None = None) -> list[dict]:
    """Historie und angekündigter Ex-Tag eines Tickers."""
    import yfinance as yf

    logging.getLogger("yfinance").setLevel(logging.CRITICAL)  # 404 bei ETFs ohne Kalender
    today = today or date.today()
    t = yf.Ticker(ticker)
    rows = [{"ticker": ticker, "ex_date": i.date().isoformat(), "amount": f"{float(v):.6g}",
             "quelle": "historie", "pay_date": ""}
            for i, v in t.dividends.items() if i.date().isoformat() >= SINCE and float(v) > 0]
    try:
        cal = t.calendar or {}
    except Exception:  # ETFs: kein Kalender
        cal = {}
    ex, pay = _day(cal.get("Ex-Dividend Date")), _day(cal.get("Dividend Date"))
    if ex and ex > today.isoformat() and ex not in {r["ex_date"] for r in rows}:
        rows.append({"ticker": ticker, "ex_date": ex, "amount": "", "quelle": "angekuendigt",
                     "pay_date": pay if pay and pay >= ex else ""})
    return rows


def tickers(wertpapiere: list[dict]) -> list[str]:
    """Aktien und ETFs im Depot (Krypto und Derivate zahlen keine Dividende)."""
    return list(dict.fromkeys(w["ticker"] for w in wertpapiere
                              if w.get("role") == "depot" and w.get("ticker") and w["kind"] in ("Aktie", "ETF")))


def update(data_dir: Path = DATA_DIR, dry_run: bool = False, fetch=None) -> None:
    fetch = fetch or fetch_ticker
    rows, fehler = [], []
    for t in tickers(load_wertpapiere(data_dir)):
        try:
            rows += fetch(t)
        except Exception as e:  # ein Ticker stoppt die anderen nicht
            fehler.append(f"{t} ({e})")
    zahler = sorted({r["ticker"] for r in rows})
    neu = [f"{r['ticker']} {r['ex_date']}" for r in rows if r["quelle"] == "angekuendigt"]
    print(f"Dividenden: {len(rows)} Einträge für {len(zahler)} Wertpapiere"
          + (f"; angekündigt: {', '.join(neu)}" if neu else "") + ".")
    if fehler:
        print("Nicht geholt:", ", ".join(fehler))
    if dry_run:
        print("Probelauf: nichts geschrieben.")
        return
    if not rows and fehler:
        print("Keine Daten, Datei bleibt unverändert.")
        return
    path = data_dir / DIVIDENDEN
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["ticker"], r["ex_date"])))
    tmp.replace(path)
    print(f"Geschrieben: {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = ap.parse_args()
    update(args.data_dir, args.dry_run)


if __name__ == "__main__":
    main()
