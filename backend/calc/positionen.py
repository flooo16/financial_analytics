"""Positionen, Kennzahlen, Kennzahlen je Zeitraum, Top/Flop, Aufteilung und Buchungen."""

from __future__ import annotations

from datetime import date, timedelta

from ..inflation import deflate
from .common import by_date, eur_price, irr, num, shift
from .verlauf import KLASSEN_LABEL

KIND_LABEL = {"ETF": "ETF", "Aktie": "Aktie", "Krypto": "Krypto"}
BUCHUNG_LABEL = {"BUY": "Kauf", "SELL": "Verkauf", "DIVIDEND": "Dividende", "EARNINGS": "Steuer auf Erträge"}


def _cash(t: dict) -> float:
    return num(t["amount"]) + num(t["fee"]) + num(t["tax"])


def positionen(transaktionen: list[dict], wertpapiere: list[dict], kurse: list[dict]) -> list[dict]:
    """Bestand, Einstand (Durchschnittskosten inkl. Gebühren), Wert, realisierte Gewinne,
    Dividenden und IZF je Wertpapier."""
    k = kurse[-1]
    pos: dict[str, dict] = {}
    flows: dict[str, list] = {}
    for t in by_date([t for t in transaktionen
                      if t["isin"] and (t["category"] == "TRADING" or t["type"] == "DIVIDEND")]):
        p = pos.setdefault(t["isin"], {"shares": 0.0, "cost": 0.0, "realized": 0.0,
                                       "dividends": 0.0, "first": t["date"], "last": t["date"]})
        p["last"] = t["date"]
        cash = _cash(t)
        flows.setdefault(t["isin"], []).append((t["date"], cash))
        sh = num(t["shares"])
        if t["type"] == "DIVIDEND":
            p["dividends"] += cash
        elif sh > 0:
            p["shares"] += sh
            p["cost"] -= cash
        elif sh < 0:
            part = p["cost"] * (-sh / p["shares"])
            p["realized"] += cash - part
            p["cost"] -= part
            p["shares"] += sh
            if abs(p["shares"]) < 1e-9:
                p["shares"] = 0.0
                p["cost"] = 0.0

    rows = []
    for w in wertpapiere:
        if w["role"] != "depot" or w["isin"] not in pos:
            continue
        p = pos[w["isin"]]
        is_open = p["shares"] > 0
        price = eur_price(k, w)
        value = p["shares"] * price if is_open else 0.0
        fl = list(flows[w["isin"]])
        if is_open:
            fl.append((k["week"], value))
        gain = value - p["cost"] if is_open else 0.0
        rows.append({
            "isin": w["isin"], "name": w["short"], "kind": w["kind"],
            "kindlabel": KIND_LABEL.get(w["kind"], w["kind"]),
            "region": w["region"], "sector": w["sector"],
            "status": "offen" if is_open else "geschlossen",
            "shares": p["shares"],
            "avg_price": p["cost"] / p["shares"] if is_open else None,
            "price": price, "value": value, "cost": p["cost"],
            "gain": gain, "gain_pct": value / p["cost"] - 1 if is_open else None,
            "realized": p["realized"], "dividends": p["dividends"],
            "total": gain + p["realized"] + p["dividends"],
            "first": p["first"], "last": p["last"],
            "irr": irr(fl, 60),
        })
    total = sum(r["value"] for r in rows)
    for r in rows:
        r["weight"] = r["value"] / total if total else 0
    rows.sort(key=lambda r: (-r["value"], -r["total"]))
    return rows


def kennzahlen(verlauf_rows: list[dict], positionen_rows: list[dict], transaktionen: list[dict]) -> list[dict]:
    last = verlauf_rows[-1]
    return [{
        "value": last["value"],
        "cash": sum(_cash(t) for t in transaktionen),
        "positions": sum(1 for p in positionen_rows if p["status"] == "offen"),
        "since": verlauf_rows[0]["week"],
        "asof": last["week"],
    }]


def kpi_periode(transaktionen: list[dict], verlauf_rows: list[dict], zeitraeume_rows: list[dict],
                inflation=None) -> list[dict]:
    """Investiertes Kapital, Kursgewinn, realisierte Gewinne, Dividenden, Zinsen, Steuern,
    Gebühren, IZF und TWROR je Zeitraum, dazu die Inflation im Zeitraum und beide Renditen
    real (inflationsbereinigt), wenn ein Preisindex vorliegt.

    TWROR real = (1 + TWROR) / (1 + Inflation) − 1.
    IZF real: jede Zahlung wird mit der Inflation ab ihrem Datum auf die Kaufkraft am Ende
    des Zeitraums umgerechnet, dann der IZF dieser Zahlungen berechnet.
    """
    last = verlauf_rows[-1]
    by_week = {r["week"]: r for r in verlauf_rows}

    pos: dict[str, dict] = {}
    ev: list[tuple[str, float]] = []  # realisierte Gewinne (Datum, Betrag)
    for t in by_date([t for t in transaktionen if t["isin"] and t["category"] == "TRADING"]):
        p = pos.setdefault(t["isin"], {"shares": 0.0, "cost": 0.0})
        cash = _cash(t)
        sh = num(t["shares"])
        if sh > 0:
            p["shares"] += sh
            p["cost"] -= cash
        elif sh < 0:
            part = p["cost"] * (-sh / p["shares"])
            ev.append((t["date"], cash - part))
            p["cost"] -= part
            p["shares"] += sh
            if abs(p["shares"]) < 1e-9:
                p["shares"] = 0.0
                p["cost"] = 0.0

    trades = by_date([t for t in transaktionen if t["category"] == "TRADING" or t["type"] == "DIVIDEND"])
    out = []
    for z in zeitraeume_rows:
        s = by_week.get(z["base"]) if z["base"] else None
        cut = shift(z["base"], 6) if z["base"] else ""
        in_p = [t for t in transaktionen if t["date"] > cut]
        fl = [(t["date"], _cash(t)) for t in trades if t["date"] > cut]
        if s:
            fl.insert(0, (s["week"], -s["value"]))
        fl.append((last["week"], last["value"]))
        real = {"infl": None, "irr_real": None, "twr_real": None, "infl_bis": None}
        if inflation:
            start, end = fl[0][0], fl[-1][0]
            infl = inflation.change(start, end)
            real = {"infl": infl, "irr_real": irr(deflate(fl, inflation), 45),
                    "twr_real": (1 + z["twr"]) / (1 + infl) - 1 if z["twr"] is not None else None,
                    "infl_bis": inflation.last_month}
        fees = -sum(num(t["fee"]) for t in in_p if t["category"] == "TRADING")
        taxes = -sum(num(t["tax"]) for t in in_p)
        out.append({
            "period": z["period"],
            "invested": last["invested"],
            "kursgewinn": z["kursgewinn"],
            "realized": sum(v for d, v in ev if d > cut),
            "dividends": sum(num(t["amount"]) + num(t["tax"]) for t in in_p if t["type"] == "DIVIDEND"),
            "interest": sum(num(t["amount"]) + num(t["tax"]) for t in in_p if t["type"] == "INTEREST_PAYMENT"),
            "fees": fees, "taxes": taxes, "taxfees": fees + taxes,
            "irr": irr(fl, 45),
            "twr": z["twr"],
            **real,
        })
    return out


def performer(positionen_rows: list[dict], kurse_eur_rows: list[dict], stand: str | None = None) -> list[dict]:
    """Offene Positionen mit Kursveränderung in Prozent und in Euro (Stückzahl × Kursdifferenz),
    absteigend nach Prozent.

    Verglichen werden die aktuellen Kurse mit dem Schluss der Vorwoche: der letzten
    Wochenzeile, die vor der Woche der aktuellen Börsenkurse liegt. Gibt es in der laufenden
    Woche noch keinen Handel (Wochenende, Montag früh), ist das die abgeschlossene Woche.
    """
    a = kurse_eur_rows[-1]
    cur = date.fromisoformat((stand or a["week"])[:10])
    cur_monday = cur - timedelta(days=cur.weekday())
    basis = [r for r in kurse_eur_rows[:-1] if date.fromisoformat(r["week"]) < cur_monday]
    b = basis[-1] if basis else None
    rows = [
        {"isin": p["isin"], "name": p["name"], "kind": p["kind"], "price": a[p["isin"]],
         "prev_price": b[p["isin"]], "change": a[p["isin"]] / b[p["isin"]] - 1,
         "value": p["shares"] * a[p["isin"]],
         "change_eur": p["shares"] * (a[p["isin"]] - b[p["isin"]]),
         "since": b["week"]}
        for p in positionen_rows
        if p["status"] == "offen" and a.get(p["isin"]) and b and b.get(p["isin"])
    ]
    rows.sort(key=lambda r: -r["change"])
    return rows


def aufteilung(positionen_rows: list[dict]) -> list[dict]:
    """Anteil am Depotwert nach Anlageklasse, Region und Schwerpunkt."""
    open_ = [p for p in positionen_rows if p["status"] == "offen"]
    total = sum(p["value"] for p in open_)
    out = []
    for dim, field in (("Klasse", "kind"), ("Region", "region"), ("Schwerpunkt", "sector")):
        g: dict[str, float] = {}
        for p in open_:
            key = KLASSEN_LABEL.get(p["kind"], p["kind"]) if field == "kind" else p[field]
            g[key] = g.get(key, 0.0) + p["value"]
        for group, value in sorted(g.items(), key=lambda kv: -kv[1]):
            out.append({"id": f"{dim}|{group}", "dim": dim, "group": group, "value": value,
                        "share": value / total if total else 0})
    return out


def buchungen(transaktionen: list[dict]) -> list[dict]:
    """Käufe, Verkäufe, Dividenden und Steuern auf Erträge je Wertpapier, neueste zuerst."""
    rows = [t for t in transaktionen if t["isin"] and t["type"] in BUCHUNG_LABEL]
    rows = sorted(rows, key=lambda t: t["date"], reverse=True)
    return [{
        "id": str(i), "isin": t["isin"], "date": t["date"], "type": t["type"],
        "label": BUCHUNG_LABEL[t["type"]],
        "shares": None if t["shares"] == "" else num(t["shares"]),
        "price": None if t["price"] == "" else num(t["price"]),
        "amount": num(t["tax"]) if t["type"] == "EARNINGS" else num(t["amount"]) + num(t["tax"]),
    } for i, t in enumerate(rows)]
