"""Wochenverlauf des Depots, Rendite je Zeitraum und je Anlageklasse."""

from __future__ import annotations

from .common import div, eur_price, num, shift

KLASSEN_LABEL = {"ETF": "ETFs", "Aktie": "Aktien", "Krypto": "Krypto"}


def kurse_eur(kurse: list[dict], wertpapiere: list[dict]) -> list[dict]:
    """Wochenschlusskurse aller Depot-Wertpapiere in Euro; None, wo es keinen Kurs gibt."""
    depot = [w for w in wertpapiere if w["role"] == "depot"]
    out = []
    for k in kurse:
        r: dict = {"week": k["week"]}
        for w in depot:
            r[w["isin"]] = eur_price(k, w) if num(k.get(w["ticker"])) else None
        out.append(r)
    return out


def verlauf(transaktionen: list[dict], wertpapiere: list[dict], kurse: list[dict]) -> list[dict]:
    """Depotwert, Stand des Verrechnungskontos, netto investiertes Kapital, TWROR und
    Vergleichs-Simulation je Woche, gesamt und je Anlageklasse."""
    depot = [w for w in wertpapiere if w["role"] == "depot"]
    bms = [w for w in wertpapiere if w["role"] == "benchmark"]
    kind = {w["isin"]: w["kind"] for w in depot}
    kinds = list(dict.fromkeys(w["kind"] for w in depot))
    tx = sorted(
        (t for t in transaktionen if t["category"] == "TRADING" or t["type"] == "DIVIDEND"),
        key=lambda t: t["date"],
    )

    held: dict[str, float] = {}
    units: dict[str, float] = {}
    start: dict[str, float] = {}
    pk = {c: 0.0 for c in kinds}   # Wert der Klasse in der Vorwoche
    ik = {c: 1.0 for c in kinds}   # Index der zeitgewichteten Rendite je Klasse
    ivk = {c: 0.0 for c in kinds}  # netto investiert je Klasse
    dk = {c: 0.0 for c in kinds}   # Dividenden je Klasse
    alle = sorted(transaktionen, key=lambda t: t["date"])  # für den Kontostand
    i = ci = 0
    cash = 0.0
    invested = divs = prev = 0.0
    idx = 1.0
    started = False
    out = []

    for j, k in enumerate(kurse):
        end = k["week"] if j == len(kurse) - 1 else shift(k["week"], 6)
        flow = dv = 0.0
        fk = {c: 0.0 for c in kinds}
        dvk = {c: 0.0 for c in kinds}
        while i < len(tx) and tx[i]["date"] <= end:
            t = tx[i]
            i += 1
            c = kind.get(t["isin"])
            if t["category"] == "TRADING":
                held[t["isin"]] = held.get(t["isin"], 0.0) + num(t["shares"])
                f = -(num(t["amount"]) + num(t["fee"]) + num(t["tax"]))
                flow += f
                if c:
                    fk[c] += f
            else:
                d = num(t["amount"]) + num(t["tax"])
                dv += d
                if c:
                    dvk[c] += d
        # Verrechnungskonto: alle Buchungen bis Wochenende, in der letzten Zeile alle
        while ci < len(alle) and (j == len(kurse) - 1 or alle[ci]["date"] <= end):
            t = alle[ci]
            ci += 1
            cash += num(t["amount"]) + num(t["fee"]) + num(t["tax"])
        if not started and flow == 0:
            continue
        if not started:
            started = True
            k0 = kurse[max(0, j - 1)]
            for b in bms:
                start[b["isin"]] = eur_price(k0, b)
                units[b["isin"]] = 0.0

        vk = {c: 0.0 for c in kinds}
        for w in depot:
            h = held.get(w["isin"], 0.0)
            if abs(h) > 1e-9:
                vk[w["kind"]] += h * eur_price(k, w)
        value = sum(vk[c] for c in kinds)
        if prev + flow > 0:
            idx *= div(value + dv, prev + flow)
        invested += flow
        divs += dv
        prev = value

        row = {"week": k["week"], "value": value, "cash": cash, "total": value + cash,
               "invested": invested, "flow": flow,
               "dividends": divs, "twr": idx - 1}
        for c in kinds:
            if pk[c] + fk[c] > 0:
                ik[c] *= div(vk[c] + dvk[c], pk[c] + fk[c])
            ivk[c] += fk[c]
            dk[c] += dvk[c]
            pk[c] = vk[c]
            row["value_" + c] = vk[c]
            row["invested_" + c] = ivk[c]
            row["div_" + c] = dk[c]
            row["twr_" + c] = ik[c] - 1
        for b in bms:
            bid = b["isin"].replace("BM_", "")
            p = eur_price(k, b)
            units[b["isin"]] += div(flow, p)
            row["sim_" + bid] = units[b["isin"]] * p
            row["ret_" + bid] = div(p, start[b["isin"]]) - 1
        out.append(row)
    return out


def zeitraeume(verlauf_rows: list[dict]) -> list[dict]:
    """TWROR, Kursgewinn, Dividenden und Vergleichsrendite für 1M, 3M, YTD, 1J und seit Start."""
    last = verlauf_rows[-1]
    lw = last["week"]
    defs = [
        ("1M", shift(lw, -28)),
        ("3M", shift(lw, -91)),
        ("YTD", f"{int(lw[:4]) - 1}-12-31"),
        ("1J", shift(lw, -364)),
        ("Max", ""),
    ]
    bm_ids = [c[4:] for c in last if c.startswith("ret_")]
    out = []
    for period, cut in defs:
        before = [r for r in verlauf_rows if r["week"] <= cut]
        s = before[-1] if before else None
        row = {
            "period": period,
            "from": s["week"] if s else verlauf_rows[0]["week"],
            "base": s["week"] if s else "",
            "twr": div(1 + last["twr"], 1 + (s["twr"] if s else 0)) - 1,
            "kursgewinn": last["value"] - (s["value"] if s else 0)
            - (last["invested"] - (s["invested"] if s else 0)),
            "dividends": last["dividends"] - (s["dividends"] if s else 0),
        }
        for bid in bm_ids:
            row["bm_" + bid] = div(1 + last["ret_" + bid], 1 + (s["ret_" + bid] if s else 0)) - 1
        out.append(row)
    return out


def klassen(verlauf_rows: list[dict], zeitraeume_rows: list[dict]) -> list[dict]:
    """Wert, Anteil, TWROR und Kursgewinn je Anlageklasse und Zeitraum."""
    last = verlauf_rows[-1]
    kinds = [c[6:] for c in last if c.startswith("value_")]
    by_week = {r["week"]: r for r in verlauf_rows}
    out = []
    for z in zeitraeume_rows:
        s = by_week.get(z["base"]) if z["base"] else None
        for c in kinds:
            out.append({
                "id": f"{z['period']}-{c}",
                "period": z["period"],
                "kind": c,
                "label": KLASSEN_LABEL.get(c, c),
                "value": last["value_" + c],
                "share": last["value_" + c] / last["value"] if last["value"] else 0,
                "twr": div(1 + last["twr_" + c], 1 + (s["twr_" + c] if s else 0)) - 1,
                "kursgewinn": last["value_" + c] - (s["value_" + c] if s else 0)
                - (last["invested_" + c] - (s["invested_" + c] if s else 0)),
            })
    return out
