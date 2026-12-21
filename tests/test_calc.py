"""Rechenschritte gegen von Hand nachgerechnete Werte prüfen."""

from __future__ import annotations

import pytest

from backend.calc.common import irr, num

approx = pytest.approx


def by(rows, key, value):
    return next(r for r in rows if r[key] == value)


def test_num_wie_javascript():
    assert num("") == 0 and num(None) == 0 and num("abc") == 0
    assert num("-1.50") == -1.5


def test_kurse_in_euro(data):
    first, last = data["kurse_eur"][0], data["kurse_eur"][-1]
    assert first["AAA"] == 100
    assert first["BBB"] == approx(40)      # 50 USD / 1,25
    assert last["BBB"] == approx(50)       # 75 USD / 1,5


def test_positionen_durchschnittskosten_und_realisiert(data):
    aaa = by(data["positionen"], "isin", "AAA")
    assert aaa["status"] == "offen"
    assert aaa["shares"] == 2 and aaa["cost"] == approx(201)       # inkl. 1 € Gebühr
    assert aaa["value"] == approx(242) and aaa["gain"] == approx(41)
    assert aaa["dividends"] == approx(3)                             # 4 € minus 1 € Steuer

    bbb = by(data["positionen"], "isin", "BBB")
    assert bbb["shares"] == 5
    assert bbb["cost"] == approx(200.5)                              # halber Einstand von 401 €
    assert bbb["realized"] == approx(198.5 - 200.5)                  # Erlös nach Gebühr/Steuer
    assert bbb["value"] == approx(250) and bbb["gain"] == approx(49.5)
    assert sum(p["weight"] for p in data["positionen"]) == approx(1)


def test_kennzahlen(data):
    k = data["kennzahlen"][0]
    assert k["cash"] == approx(1000 - 201 - 401 + 3 + 198.5 + 2.25)
    assert k["positions"] == 2
    assert k["since"] == "2025-01-06" and k["asof"] == "2025-01-27"
    assert k["value"] == approx(242 + 250)


def test_verlauf_investiert_und_twror(data):
    v = data["verlauf"]
    assert v[0]["invested"] == approx(602) and v[0]["value"] == approx(600)
    assert v[-1]["invested"] == approx(602 - 198.5)
    assert v[-1]["dividends"] == approx(3)
    # Woche 2: keine Käufe, Wert 700 plus 3 € Dividende auf Vorwochenwert 600
    assert 1 + v[1]["twr"] == approx(600 / 602 * 703 / 600)
    # Vergleich: dieselben 602 € in den Vergleichs-ETF zum Kurs der ersten Woche
    assert v[0]["sim_AAA"] == approx(602)
    assert v[-1]["sim_AAA"] == approx(602 / 100 * 121 - 198.5)


def test_zeitraeume_seit_start(data):
    mx = by(data["zeitraeume"], "period", "Max")
    v = data["verlauf"][-1]
    assert mx["twr"] == approx(v["twr"])
    assert mx["kursgewinn"] == approx(v["value"] - v["invested"])


def test_klassen_summieren_sich(data):
    rows = [r for r in data["klassen"] if r["period"] == "Max"]
    assert sum(r["value"] for r in rows) == approx(data["kennzahlen"][0]["value"])
    assert sum(r["share"] for r in rows) == approx(1)


def test_erträge_und_jahre(data):
    m = {r["month"]: r for r in data["ertraege"]}
    assert m["2025-01"]["dividends"] == approx(3) and m["2025-02"]["interest"] == approx(2.25)
    y = data["jahre"][0]
    assert y["year"] == "2025"
    assert y["taxes"] == approx(1 + 0.5 + 0.75)
    assert y["fees"] == approx(3)


def test_performer_und_aufteilung(data):
    top = data["performer"][0]
    assert top["isin"] == "BBB" and top["change"] == approx(0.25)
    klasse = [r for r in data["aufteilung"] if r["dim"] == "Klasse"]
    assert [r["group"] for r in klasse] == ["Aktien", "ETFs"]


def test_buchungen_neueste_zuerst(data):
    b = data["buchungen"]
    assert [x["date"] for x in b] == sorted((x["date"] for x in b), reverse=True)
    assert by(b, "type", "SELL")["amount"] == approx(199.5)  # Betrag plus Steuer, ohne Gebühr


def test_izf():
    assert irr([("2025-01-01", -100), ("2026-01-01", 110)], 45) == approx(0.1, abs=1e-3)
    assert irr([("2025-01-01", -100), ("2025-01-20", 110)], 45) is None   # zu kurz
    assert irr([("2025-01-01", 100), ("2026-01-01", 110)], 45) is None    # keine Einzahlung


def test_gesamtvermoegen_mit_verrechnungskonto(data):
    last = data["verlauf"][-1]
    assert last["cash"] == approx(data["kennzahlen"][0]["cash"])
    assert last["total"] == approx(last["value"] + last["cash"])
    assert all(r["total"] == approx(r["value"] + r["cash"]) for r in data["verlauf"])


def test_wochenrueckblick_in_euro(data):
    a, b = data["kurse_eur"][-1], data["kurse_eur"][-2]
    pos = {p["isin"]: p for p in data["positionen"]}
    assert data["performer"]
    for r in data["performer"]:
        assert r["since"] == b["week"]
        assert r["change_eur"] == approx(pos[r["isin"]]["shares"] * (a[r["isin"]] - b[r["isin"]]))
        assert r["change"] == approx(a[r["isin"]] / b[r["isin"]] - 1)


def test_wochenlabel_kurs_am_sonntag():
    import pandas as pd
    from datetime import date
    from backend.update_kurse import weekly_rows

    idx = pd.to_datetime(["2026-12-14", "2026-12-18", "2026-12-20"])
    close = pd.DataFrame({"AAA": [1.0, 2.0, None], "SOL": [10.0, 11.0, 12.0]}, index=idx)
    # Woche ist abgeschlossen (heute Montag danach): Montag als Datum
    assert [r["week"] for r in weekly_rows(close, ["AAA", "SOL"], today=date(2026, 12, 21))] == ["2026-12-14"]
    # Woche läuft noch: letzter Kurstag als Datum
    rows = weekly_rows(close, ["AAA", "SOL"], today=date(2026, 12, 20))
    assert rows == [{"week": "2026-12-20", "AAA": 2.0, "SOL": 12.0}]


def test_wochenrueckblick_basis():
    from backend.calc.positionen import performer

    pos = [{"isin": "A", "name": "A", "kind": "ETF", "status": "offen", "shares": 2.0}]
    k = [{"week": "2026-12-07", "A": 100.0}, {"week": "2026-12-14", "A": 110.0}, {"week": "2026-12-21", "A": 110.0}]
    # Live-Kurse vom Freitag, laufende Woche noch ohne Handel: abgeschlossene Woche gegen Vorwoche
    r = performer(pos, k, stand="2026-12-18")[0]
    assert r["since"] == "2026-12-07" and r["change"] == approx(0.10) and r["change_eur"] == approx(20.0)
    # Börse handelt wieder: laufende Woche gegen den letzten Wochenschluss
    k[-1]["A"] = 121.0
    r = performer(pos, k, stand="2026-12-21")[0]
    assert r["since"] == "2026-12-14" and r["change"] == approx(0.10)


def test_historie_fuer_neuen_ticker():
    import pandas as pd
    from datetime import date
    from backend.update_kurse import backfill

    rows = [{"week": w, "AAA": "1"} for w in ("2025-01-06", "2025-01-13", "2025-01-20", "2025-01-27")]
    idx = pd.to_datetime(["2025-01-10", "2025-01-24"])  # Woche ab 13.01. ohne Kurs
    close = pd.DataFrame({"NEU": [5.0, 7.0]}, index=idx)
    seen = {}

    def fake_fetch(tickers, start):
        seen["start"] = start
        return close

    done = backfill(rows, ["NEU"], {"NEU": date(2025, 1, 15)}, fetch=fake_fetch)
    assert done == ["NEU"] and seen["start"] == date(2025, 1, 6)  # eine Woche Vorlauf
    assert [r["NEU"] for r in rows] == ["5", "5", "7", "7"]  # Lücken mit letztem Kurs
    assert all(r["AAA"] == "1" for r in rows)  # andere Spalten unberührt


# ---------- Inflation ----------

def _index(monthly: float, months: int = 36, start=(2024, 1)):
    """Preisindex mit konstanter monatlicher Inflation."""
    from backend.inflation import Index

    y, m = start
    rows = []
    for i in range(months):
        rows.append({"month": f"{y + (m - 1 + i) // 12}-{(m - 1 + i) % 12 + 1:02d}", "index": str(100 * (1 + monthly) ** i)})
    return Index(rows)


def test_preisindex_nachschlagen():
    from backend.inflation import Index

    ix = Index([{"month": "2025-01", "index": "100"}, {"month": "2025-02", "index": "102"}])
    assert ix.at("2025-01-31") == 100 and ix.at("2025-02-15") == 102
    assert ix.at("2026-06-01") == 102            # nach dem letzten Monat: letzter Wert
    assert ix.at("2024-05-01") == 100            # davor: erster Wert
    assert ix.change("2025-01-10", "2025-02-10") == approx(0.02)
    assert ix.last_month == "2025-02" and not Index([])


def test_izf_real_zwei_zahlungen():
    from backend.calc.common import irr
    from backend.inflation import deflate

    ix = _index(0.01)                               # 1 % pro Monat
    fl = [("2024-01-15", -100.0), ("2026-01-15", 150.0)]
    nominal, real = irr(fl, 45), irr(deflate(fl, ix), 45)
    pi = 1.01 ** 12 - 1                             # Inflation pro Jahr
    assert real == approx((1 + nominal) / (1 + pi) - 1, abs=2e-3)
    assert irr(deflate(fl, _index(0.0)), 45) == approx(nominal)   # ohne Inflation gleich


def test_kennzahlen_real(data, data_dir):
    from backend.calc.positionen import kpi_periode
    from backend.loader import load_transaktionen

    tx = load_transaktionen(data_dir)
    ix = _index(0.005, start=(2024, 6))
    rows = kpi_periode(tx, data["verlauf"], data["zeitraeume"], ix)
    for r in rows:
        assert r["infl"] is not None and r["infl_bis"] == ix.last_month
        assert r["twr_real"] == approx((1 + r["twr"]) / (1 + r["infl"]) - 1)
    # ohne Index: keine realen Werte
    assert all(r["infl"] is None and r["twr_real"] is None for r in kpi_periode(tx, data["verlauf"], data["zeitraeume"]))


# ---------- Dividendenkalender ----------

def _div_setup():
    wp = [{"isin": "AAA", "short": "A", "kind": "Aktie", "ticker": "A.DE", "ccy": "EUR", "role": "depot"},
          {"isin": "EEE", "short": "E", "kind": "ETF", "ticker": "E.DE", "ccy": "USD", "role": "depot"},
          {"isin": "THE", "short": "T", "kind": "ETF", "ticker": "T.DE", "ccy": "EUR", "role": "depot"}]
    pos = [{"isin": i, "name": n, "status": "offen", "shares": s, "price": pr}
           for i, n, s, pr in (("AAA", "Aktie A", 10.0, 50.0), ("EEE", "ETF E", 100.0, 20.0), ("THE", "Thesaurierer", 5.0, 100.0))]
    kurse = [{"week": "2026-12-14", "EURUSD=X": "1.25"}]
    div = ([{"ticker": "A.DE", "ex_date": d, "amount": a, "quelle": "historie", "pay_date": ""}
            for d, a in (("2025-12-01", "0.4"), ("2026-03-02", "0.5"), ("2026-06-01", "0.5"), ("2026-09-01", "0.5"), ("2026-12-01", "0.5"))]
           + [{"ticker": "E.DE", "ex_date": d, "amount": a, "quelle": "historie", "pay_date": ""}
              for d, a in (("2025-02-10", "0.2"), ("2026-02-10", "0.25"))]
           + [{"ticker": "A.DE", "ex_date": "2027-03-04", "amount": "", "quelle": "angekuendigt", "pay_date": "2027-03-20"}])
    tx = [{"date": "2026-12-11", "type": "DIVIDEND", "isin": "AAA", "amount": "5.0", "tax": "-1.0"}]  # 10 Tage nach Ex, 20 % Steuer
    return tx, wp, pos, kurse, div


def test_dividendenkalender():
    from backend.calc.dividenden import dividenden

    tx, wp, pos, kurse, div = _div_setup()
    d = dividenden(tx, wp, pos, kurse, div, heute="2026-12-21")
    ev = d["div_kalender"]
    a = [e for e in ev if e["isin"] == "AAA"]
    assert [e["ex_date"] for e in a] == ["2027-03-04", "2027-06-01", "2027-09-01", "2027-12-01"]
    assert a[0]["status"] == "angekündigt" and a[0]["pay_date"] == "2027-03-20" and not a[0]["pay_geschaetzt"]
    assert a[1]["pay_date"] == "2027-06-11" and a[1]["pay_geschaetzt"]          # Ex + 10 Tage aus eigener Zahlung
    assert a[1]["brutto"] == approx(5.0) and a[1]["netto"] == approx(4.0)        # letzte Dividende, 20 % Steuer
    e = [e for e in ev if e["isin"] == "EEE"]
    assert len(e) == 1 and e[0]["ex_date"] == "2027-02-10"                        # jährlich
    assert e[0]["per_share_eur"] == approx(0.2) and e[0]["netto"] == approx(16.0)  # 0,25 USD / 1,25; Steuer aller Dividenden
    pap = {p["isin"]: p for p in d["div_papiere"]}
    assert pap["AAA"]["rhythmus"] == "vierteljährlich" and pap["EEE"]["rhythmus"] == "jährlich"
    assert pap["AAA"]["rendite"] == approx(2.0 / 50)
    s = d["div_summe"][0]
    assert s["ohne"] == ["Thesaurierer"] and s["naechste"]["isin"] == "EEE"
    assert s["erhalten_12m"] == approx(4.0)
    m = {r["month"]: r for r in d["div_monate"]}
    assert len(m) == 24 and m["2026-12"]["erhalten"] == approx(4.0) and m["2027-02"]["erwartet"] == approx(16.0)


def test_dividenden_ohne_daten():
    from backend.calc.dividenden import dividenden

    tx, wp, pos, kurse, _ = _div_setup()
    d = dividenden(tx, wp, pos, kurse, [], heute="2026-12-21")
    assert d["div_kalender"] == [] and not d["div_summe"][0]["daten"]


def test_inflation_faelligkeit():
    from datetime import date
    from backend import inflation as inf

    assert inf.expected_month(date(2026, 12, 14)) == "2026-10"   # vor dem 15.: Vorvormonat
    assert inf.expected_month(date(2026, 12, 15)) == "2026-11"   # ab dem 15.: Vormonat
    assert inf.expected_month(date(2027, 1, 20)) == "2026-12"    # über den Jahreswechsel
    rows = [{"month": "2026-11", "index": "104"}]
    assert not inf.is_due(rows, date(2027, 1, 10)) and inf.is_due(rows, date(2027, 1, 16)) and inf.is_due([], date(2027, 1, 1))


def test_inflation_automatik(tmp_path, monkeypatch):
    from datetime import date
    from backend import inflation as inf

    calls = []
    monkeypatch.setattr(inf, "update", lambda d: calls.append(d))
    monkeypatch.setattr(inf, "_auto", {"versuch": 0.0, "job": None})
    run = lambda f: f()
    rows = [{"month": "2026-11", "index": "104"}]
    assert not inf.refresh_if_due(tmp_path, rows, date(2027, 1, 10), now=1e6, run=run)       # noch nicht fällig
    assert inf.refresh_if_due(tmp_path, rows, date(2027, 1, 16), now=1e6, run=run)           # fällig: holen
    assert not inf.refresh_if_due(tmp_path, rows, date(2027, 1, 16), now=1e6 + 3600, run=run)  # gleicher Tag: warten
    assert inf.refresh_if_due(tmp_path, rows, date(2027, 1, 17), now=1e6 + 86400, run=run)   # nächster Tag: erneut
    assert calls == [tmp_path, tmp_path]
