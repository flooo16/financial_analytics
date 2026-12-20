"""Holt neue Wochenschlusskurse von Yahoo Finance und ergänzt data/kurse_woechentlich.csv.

Aufruf:
    .venv/bin/python -m backend.update_kurse            # Datei aktualisieren
    .venv/bin/python -m backend.update_kurse --dry-run  # nur anzeigen, nichts schreiben

Regeln (wie bisher im Artefakt):
- Eine Zeile je Woche, beschriftet mit dem Montag der Woche. Die laufende Woche trägt
  das Datum des letzten Handelstags; beim nächsten Lauf wird sie ersetzt.
- Wochen ohne Kurs übernehmen den letzten bekannten Kurs.
- Fehlt bei Yahoo für einen Handelstag der letzten Woche der Tagesschlusskurs (kommt bei
  Xetra-ETFs oft einen Tag zu spät), wird der letzte Minutenkurs dieses Tages genommen.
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


def fill_recent_gaps(close, tickers: list[str], today: date | None = None, days: int = 7):
    """Lücken der letzten Handelstage (Mo–Fr) mit dem letzten 5-Minuten-Kurs des Tages füllen."""
    import pandas as pd

    today = today or date.today()
    first = today - timedelta(days=days)
    wd = [d for d in pd.date_range(first, today) if d.weekday() < 5]
    close = close.reindex(close.index.union(pd.DatetimeIndex(wd))).sort_index()
    recent = close.loc[close.index.date >= first]
    gaps = {t: [ts for ts in recent.index if ts.weekday() < 5 and recent[t].isna().loc[ts]]
            for t in tickers if t in close.columns}
    gaps = {t: v for t, v in gaps.items() if v}
    if not gaps:
        return close, []
    intra = fetch_intraday(list(gaps))
    filled = []
    for t, days_ in gaps.items():
        if intra is None or t not in intra.columns:
            continue
        ser = intra[t].dropna()
        for ts in days_:
            day = ser[ser.index.date == ts.date()]
            if len(day):
                close.loc[ts, t] = float(day.iloc[-1])
                filled.append((ts.date().isoformat(), t))
    # Ohne eigenen Kurs (z. B. WEBJ.DE): aus der Euro-Notierung in USD umrechnen
    for t, eur in FALLBACK_EUR.items():
        for ts in gaps.get(t, []):
            if pd.isna(close.loc[ts, t]) and eur in close.columns and "EURUSD=X" in close.columns \
                    and pd.notna(close.loc[ts, eur]) and pd.notna(close.loc[ts, "EURUSD=X"]):
                close.loc[ts, t] = float(close.loc[ts, eur] * close.loc[ts, "EURUSD=X"])
                filled.append((ts.date().isoformat(), f"{t} (aus {eur})"))
    return close, filled


def fetch_intraday(tickers: list[str]):
    import yfinance as yf

    df = yf.download(tickers, period="8d", interval="5m", auto_adjust=False,
                     progress=False, group_by="column", threads=False)
    if df is None or df.empty:
        return None
    close = df["Close"]
    if close.ndim == 1:
        close = close.to_frame(tickers[0])
    return close


def weekly_rows(close, columns: list[str], today: date | None = None) -> list[dict]:
    """Letzter Schlusskurs je Woche und Ticker. Nur die heute laufende Woche trägt das
    Datum ihres letzten Kurstags; abgeschlossene Wochen immer ihren Montag (auch wenn
    Krypto am Sonntag noch einen Kurs hat)."""
    today = today or date.today()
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
        label = last_day if wk == monday(last_day) == monday(today) else wk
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

    cols = wanted + list(FALLBACK_EUR.values())
    close = fetch_daily(cols, start)
    close, filled = fill_recent_gaps(close, [c for c in cols if not c.endswith("-USD") and not c.endswith("-EUR")])
    if filled:
        print("Tagesschluss fehlte, letzter Minutenkurs genommen:", ", ".join(f"{t} {d}" for d, t in filled))
    fresh = weekly_rows(close, cols)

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
