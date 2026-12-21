"""Dividendenkalender: erwartete Zahlungen der nächsten 12 Monate.

Grundlage sind die bisherigen Dividenden pro Stück von Yahoo (data/dividenden.csv) und die
eigenen Zahlungen aus dem Export.

- Rhythmus: aus dem üblichen Abstand der letzten Ex-Tage (monatlich bis jährlich).
- Künftige Ex-Tage: die Ex-Tage des letzten Jahres, ein Jahr später. Hat Yahoo einen Ex-Tag
  schon angekündigt, ersetzt er den geschätzten.
- Betrag pro Stück: bei Aktien die letzte Dividende, bei ETFs (schwankende Ausschüttungen) die
  aus demselben Zeitraum des Vorjahres.
- Zahltag: Ex-Tag plus der übliche Abstand aus den eigenen Zahlungen (sonst 14 Tage).
- Erwarteter Betrag: aktuelle Stückzahl × Betrag pro Stück, in Euro zum letzten Kurs.
  Netto mit dem Steueranteil der eigenen bisherigen Zahlungen dieses Wertpapiers (sonst dem
  aller Dividenden, sonst 27,5 % KESt).
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import median

from .common import num, to_date

RHYTHMUS = {12: "monatlich", 4: "vierteljährlich", 2: "halbjährlich", 1: "jährlich"}
KEST = 0.275
LAG_DEFAULT = 14


def _plus_year(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29. Februar
        return d.replace(year=d.year + 1, day=28)


def _to_eur(amount: float, ccy: str, fx: dict) -> float:
    if ccy == "USD":
        r = num(fx.get("EURUSD=X"))
        return amount / r if r else 0.0
    if ccy == "GBp":
        return amount / 100 * num(fx.get("GBPEUR=X"))
    return amount


def frequenz(exs: list[date]) -> int:
    """Zahlungen pro Jahr aus den Abständen der letzten Ex-Tage."""
    if len(exs) < 2:
        return 1
    last = exs[-6:]
    gaps = [(b - a).days for a, b in zip(last, last[1:])]
    per_year = 365 / max(median(gaps), 1)
    return min(RHYTHMUS, key=lambda f: abs(f - per_year))


def _net_ratio(rows: list[dict]) -> float | None:
    gross = sum(num(t["amount"]) for t in rows)
    return (gross + sum(num(t["tax"]) for t in rows)) / gross if gross > 0 else None


def dividenden(transaktionen: list[dict], wertpapiere: list[dict], positionen_rows: list[dict],
               kurse: list[dict], div_rows: list[dict], heute: str | None = None) -> dict:
    today = to_date(heute) if heute else date.today()
    horizon = today + timedelta(days=365)
    fx = kurse[-1] if kurse else {}
    paid = [t for t in transaktionen if t["type"] == "DIVIDEND" and num(t["amount"]) > 0]
    ratio_all = _net_ratio(paid)
    ratio_all = ratio_all if ratio_all is not None else 1 - KEST

    hist: dict[str, list[tuple[date, float]]] = {}
    ann: dict[str, list[tuple[date, str]]] = {}
    for r in div_rows:
        if r["quelle"] == "angekuendigt":
            ann.setdefault(r["ticker"], []).append((to_date(r["ex_date"]), r.get("pay_date", "")))
        elif num(r["amount"]) > 0:
            hist.setdefault(r["ticker"], []).append((to_date(r["ex_date"]), num(r["amount"])))

    offen = {p["isin"]: p for p in positionen_rows if p["status"] == "offen" and p["shares"] > 0}
    events, papiere, ohne = [], [], []
    for w in wertpapiere:
        p = offen.get(w["isin"])
        if not p or w["kind"] not in ("Aktie", "ETF"):
            continue
        h = sorted(hist.get(w.get("ticker", ""), []))
        f = frequenz([d for d, _ in h])
        if not h or (today - h[-1][0]).days > 365 / f * 1.5 + 30:
            ohne.append(p["name"])  # thesauriert oder zahlt nicht mehr
            continue
        own = [t for t in paid if t["isin"] == w["isin"]]
        ratio = _net_ratio(own)
        ratio = ratio if ratio is not None else ratio_all
        lags = []
        for t in own:
            pd = to_date(t["date"])
            prev = [d for d, _ in h if d <= pd and (pd - d).days <= 75]
            if prev:
                lags.append((pd - max(prev)).days)
        lag = round(median(lags)) if lags else LAG_DEFAULT

        proj = [{"ex": _plus_year(d), "per_share": (h[-1][1] if w["kind"] == "Aktie" else a),
                 "status": "geschätzt", "pay": None} for d, a in h[-f:]]
        for ex, pay in ann.get(w["ticker"], []):
            near = [e for e in proj if abs((e["ex"] - ex).days) <= 365 / f / 2]
            e = min(near, key=lambda e: abs((e["ex"] - ex).days)) if near else None
            if e is None:
                e = {"per_share": h[-1][1]}
                proj.append(e)
            e.update(ex=ex, status="angekündigt", pay=to_date(pay) if pay else None)

        jahr_eur, own_events = 0.0, []
        for e in proj:
            pay = e["pay"] or e["ex"] + timedelta(days=lag)
            if pay < today or e["ex"] > horizon:
                continue
            ps_eur = _to_eur(e["per_share"], w["ccy"], fx)
            jahr_eur += ps_eur
            brutto = p["shares"] * ps_eur
            own_events.append({
                "isin": w["isin"], "name": p["name"], "kind": w["kind"],
                "ex_date": e["ex"].isoformat(), "pay_date": pay.isoformat(), "pay_geschaetzt": e["pay"] is None,
                "status": e["status"], "per_share": e["per_share"], "ccy": w["ccy"], "per_share_eur": ps_eur,
                "shares": p["shares"], "brutto": brutto, "netto": brutto * ratio,
            })
        events += own_events
        papiere.append({
            "isin": w["isin"], "name": p["name"], "kind": w["kind"], "rhythmus": RHYTHMUS[f],
            "letzte_ex": h[-1][0].isoformat(), "letzte": h[-1][1], "ccy": w["ccy"],
            "jahr_pro_stueck_eur": jahr_eur, "rendite": jahr_eur / p["price"] if p["price"] else None,
            "erwartet_netto": sum(e["netto"] for e in own_events),
            "erhalten_netto": sum(num(t["amount"]) + num(t["tax"]) for t in own),
            "steuer": 1 - ratio,
            "naechste_zahlung": min((e["pay_date"] for e in own_events), default=None),
        })
    events.sort(key=lambda e: (e["pay_date"], e["name"]))
    papiere.sort(key=lambda r: -r["erwartet_netto"])

    # Monate: 12 zurück (erhalten) und 12 voraus (erwartet)
    m0 = today.year * 12 + today.month - 1
    months = [f"{(m0 + i) // 12}-{(m0 + i) % 12 + 1:02d}" for i in range(-11, 13)]
    monate = {m: {"month": m, "erhalten": 0.0, "erwartet": 0.0} for m in months}
    for t in paid:
        if t["date"][:7] in monate:
            monate[t["date"][:7]]["erhalten"] += num(t["amount"]) + num(t["tax"])
    for e in events:
        if e["pay_date"][:7] in monate:
            monate[e["pay_date"][:7]]["erwartet"] += e["netto"]

    seit = (today - timedelta(days=365)).isoformat()
    summe = {
        "heute": today.isoformat(),
        "erwartet_netto": sum(e["netto"] for e in events),
        "erwartet_brutto": sum(e["brutto"] for e in events),
        "erhalten_12m": sum(num(t["amount"]) + num(t["tax"]) for t in paid if seit < t["date"] <= today.isoformat()),
        "naechste": events[0] if events else None,
        "anzahl": len(events),
        "ohne": ohne,
        "daten": bool(div_rows),
    }
    return {"div_kalender": events, "div_monate": list(monate.values()), "div_papiere": papiere, "div_summe": [summe]}
