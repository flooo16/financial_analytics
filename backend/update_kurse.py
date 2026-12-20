"""Holt neue Wochenschlusskurse von Yahoo Finance und ergänzt data/kurse_woechentlich.csv.

Aufruf:
    .venv/bin/python -m backend.update_kurse            # Datei aktualisieren
    .venv/bin/python -m backend.update_kurse --dry-run  # nur anzeigen, nichts schreiben

Regeln (wie bisher im Artefakt):
- Eine Zeile je Woche, beschriftet mit dem Montag der Woche. Die laufende Woche trägt
  das Datum des letzten Handelstags; beim nächsten Lauf wird sie ersetzt.
- Wochen ohne Kurs übernehmen den letzten bekannten Kurs.
- Prime All-World (WEBJ.DE) kommt, wenn dort kein Kurs vorliegt, aus der Euro-Notierung
  WEBG.DE und wird in USD umgerechnet.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
from pathlib import Path

from .loader import DATA_DIR, KURSE, load_wertpapiere

FX = ["EURUSD=X", "GBPEUR=X"]
FALLBACK_EUR = {"WEBJ.DE": "WEBG.DE"}  # Ticker → Euro-Notierung als Ersatz (Ziel in USD)


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def fmt(v: float) -> str:
    return f"{round(v, 6):g}" if abs(v) < 1e6 else f"{round(v, 2)}"


def fetch_daily(tickers: list[str], start: date):
    import yfinance as yf  # erst hier laden: nur dieses Skript braucht es

    df = yf.download(tickers, start=start.isoformat(), interval="1d",
                     auto_adjust=False, progress=False, group_by="column", threads=False)
    if df is None or df.empty:
        raise SystemExit("Yahoo Finance hat keine Kurse geliefert.")
    close = df["Close"]
    if hasattr(close, "to_frame") and close.ndim == 1:
        close = close.to_frame(tickers[0])
    return close


def weekly_rows(close, columns: list[str]) -> list[dict]:
    """Letzter Schlusskurs je Woche und Ticker."""
    close = close.dropna(how="all")
    if close.empty:
        return []
    last_day = close.index.max().date()
    weeks: dict[date, dict] = {}
    for ts, row in close.iterrows():
        wk = monday(ts.date())
        rec = weeks.setdefault(wk, {})
        for t in columns:
            v = row.get(t)
            if v is not None and v == v:  # nicht NaN
                rec[t] = float(v)
    out = []
    for wk in sorted(weeks):
        label = last_day if wk == monday(last_day) else wk
        out.append({"week": label.isoformat(), **weeks[wk]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = ap.parse_args()

    path = args.data_dir / KURSE
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = list(reader.fieldnames or ["week"])
        rows = list(reader)

    tickers = list(dict.fromkeys(w["ticker"] for w in load_wertpapiere(args.data_dir)))
    for t in tickers + FX:
        if t not in header:
            header.append(t)
    wanted = [c for c in header if c != "week"]

    # Ab dem Montag vor der letzten Zeile neu holen; diese Zeilen werden ersetzt.
    last = date.fromisoformat(rows[-1]["week"]) if rows else date(2024, 9, 2)
    start = monday(last) - timedelta(days=7)
    keep = [r for r in rows if date.fromisoformat(r["week"]) < start]

    close = fetch_daily(wanted + list(FALLBACK_EUR.values()), start)
    fresh = weekly_rows(close, wanted + list(FALLBACK_EUR.values()))

    prev = dict(keep[-1]) if keep else {}
    new_rows = []
    for rec in fresh:
        row = {"week": rec["week"]}
        for t in wanted:
            v = rec.get(t)
            if v is None and t in FALLBACK_EUR and rec.get(FALLBACK_EUR[t]) and rec.get("EURUSD=X"):
                v = rec[FALLBACK_EUR[t]] * rec["EURUSD=X"]
            if v is None:
                row[t] = prev.get(t, "")  # Woche ohne Handel: letzten Kurs fortschreiben
            else:
                row[t] = fmt(v)
        new_rows.append(row)
        prev = row

    print(f"Behalten: {len(keep)} Wochen, neu geholt: {len(new_rows)} Wochen ab {start}.")
    for r in new_rows:
        print("  ", r["week"], " ".join(f"{t}={r[t]}" for t in wanted[:4]), "…")
    if args.dry_run:
        print("Probelauf: nichts geschrieben.")
        return

    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\r\n")
        w.writeheader()
        for r in keep + new_rows:
            w.writerow({c: r.get(c, "") for c in header})
    print(f"Geschrieben: {path}")


if __name__ == "__main__":
    main()
