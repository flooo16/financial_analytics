"""Misst, wie aktuell die kostenlosen Kurse von Yahoo Finance (yfinance) und Kraken sind.

Gedacht für einen Lauf während der Handelszeit (z. B. Mo–Fr 16:00 Uhr, dann haben
Xetra, London und New York gleichzeitig offen). Es werden nur Ticker-Symbole abgefragt,
keine Depotdaten.

Aufruf:
    .venv/bin/python tools/live_check.py                 # 3 Runden im Abstand von 60 s
    .venv/bin/python tools/live_check.py --rounds 5 --interval 30 --out reports/live.md
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FX = ["EURUSD=X", "GBPEUR=X"]
REPLACE = {"WEBJ.DE": "WEBG.DE"}  # WEBJ.DE liefert bei Yahoo keine Intraday-Kurse mehr


def tickers() -> list[str]:
    try:
        from backend.loader import load_wertpapiere
        ts = [w["ticker"] for w in load_wertpapiere()]
    except FileNotFoundError:
        ts = ["SXR8.DE", "IS3N.DE", "EQQB.DE", "XSX7.DE", "WEBG.DE", "EUNL.DE", "ABEA.DE", "MSF.DE",
              "CCC3.DE", "MBG.DE", "DTG.DE", "HY9H.F", "IMB.L", "NU", "ALAB", "SOL-EUR"]
    ts = [REPLACE.get(t, t) for t in ts] + FX
    return list(dict.fromkeys(ts))


def group(t: str) -> str:
    if t.endswith((".DE", ".F")):
        return "Deutschland"
    if t.endswith(".L"):
        return "London"
    if t.endswith("=X"):
        return "Devisen"
    if "-" in t:
        return "Krypto"
    return "USA"


def yahoo_round(ts: list[str]) -> tuple[dict, float]:
    import yfinance as yf

    t0 = time.time()
    df = yf.download(ts, period="1d", interval="1m", progress=False, threads=False, auto_adjust=False)
    took = time.time() - t0
    now = datetime.now(timezone.utc)
    out = {}
    for t in ts:
        try:
            col = df["Close"][t].dropna()
        except KeyError:
            col = None
        if col is None or col.empty:
            out[t] = None
            continue
        ts_last = col.index[-1].to_pydatetime().astimezone(timezone.utc)
        out[t] = {"price": float(col.iloc[-1]), "bar": ts_last, "age_min": (now - ts_last).total_seconds() / 60}
    return out, took


def fast_info(ts: list[str]) -> dict:
    import yfinance as yf

    res = {}
    for t in ts:
        try:
            res[t] = float(yf.Ticker(t).fast_info["last_price"])
        except Exception:  # noqa: BLE001 – Messskript: Fehler nur vermerken
            res[t] = None
    return res


def kraken_sol() -> dict | None:
    try:
        t0 = time.time()
        with urllib.request.urlopen("https://api.kraken.com/0/public/Ticker?pair=SOLEUR", timeout=10) as r:
            body = json.load(r)
        took = time.time() - t0
        pair = next(iter(body["result"].values()))
        return {"price": float(pair["c"][0]), "took": took}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--interval", type=int, default=60, help="Sekunden zwischen den Runden")
    ap.add_argument("--out", type=Path, help="Bericht zusätzlich als Markdown-Datei speichern")
    args = ap.parse_args()

    ts = tickers()
    rounds, durations = [], []
    for i in range(args.rounds):
        r, took = yahoo_round(ts)
        rounds.append(r)
        durations.append(took)
        if i < args.rounds - 1:
            time.sleep(args.interval)
    fi = fast_info(ts)
    kr = kraken_sol()

    start = datetime.now().astimezone()
    lines = [
        f"# Live-Kurs-Test {start:%d.%m.%Y %H:%M %Z}",
        "",
        f"{args.rounds} Runden im Abstand von {args.interval} s, je ein Sammelabruf aller {len(ts)} Ticker "
        f"(1-Minuten-Bars). Abrufdauer je Runde: {', '.join(f'{d:.1f} s' for d in durations)}.",
        "",
        "Alter = Minuten zwischen Abruf und letztem 1-Minuten-Bar. „Neu“ = wie oft sich der letzte Bar "
        "zwischen den Runden geändert hat.",
        "",
        "| Ticker | Markt | Kurs | Alter je Runde (min) | Neu | fast_info | Δ fast_info |",
        "|---|---|---|---|---|---|---|",
    ]
    ages: dict[str, list[float]] = {}
    for t in ts:
        vals = [r.get(t) for r in rounds]
        last = vals[-1]
        if last is None:
            lines.append(f"| {t} | {group(t)} | keine Daten | – | – | {fi.get(t) or '–'} | – |")
            continue
        age = " / ".join("–" if v is None else f"{v['age_min']:.1f}" for v in vals)
        bars = [v["bar"] for v in vals if v]
        changed = sum(1 for a, b in zip(bars, bars[1:]) if b != a)
        f = fi.get(t)
        delta = f"{(f / last['price'] - 1) * 100:+.2f} %" if f else "–"
        lines.append(f"| {t} | {group(t)} | {last['price']:.4g} | {age} | {changed}/{len(bars) - 1} | "
                     f"{f:.4g} | {delta} |" if f else
                     f"| {t} | {group(t)} | {last['price']:.4g} | {age} | {changed}/{len(bars) - 1} | – | – |")
        ages.setdefault(group(t), []).append(last["age_min"])

    lines += ["", "## Median-Alter je Markt (letzte Runde)", ""]
    for g, a in sorted(ages.items()):
        lines.append(f"- {g}: {statistics.median(a):.1f} min ({len(a)} Ticker)")
    lines += ["", "## Kraken (SOL/EUR)", ""]
    if kr and "price" in kr:
        y = rounds[-1].get("SOL-EUR")
        cmp = f", Yahoo SOL-EUR {y['price']:.4g} ({(kr['price'] / y['price'] - 1) * 100:+.2f} %)" if y else ""
        lines.append(f"- Kurs {kr['price']:.4g} €, Abruf {kr['took']:.2f} s{cmp}")
    else:
        lines.append(f"- Fehler: {kr.get('error') if kr else 'keine Antwort'}")

    report = "\n".join(lines) + "\n"
    print(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report, encoding="utf-8")
        print(f"Gespeichert: {args.out}")


if __name__ == "__main__":
    main()
