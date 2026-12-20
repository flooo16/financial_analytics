"""Import eines Trade-Republic-Exports – mit ausgedachten Buchungen."""

from __future__ import annotations

import csv
import io

import pytest

from backend import import_transaktionen as imp

# Vollständiges Export-Format: alle bisherigen Buchungen aus conftest plus zwei neue,
# mit Gegenparteien und IBAN, die nicht übernommen werden dürfen.
HEAD = ('"datetime","date","account_type","category","type","asset_class","name","symbol","shares","price",'
        '"amount","fee","tax","currency","original_amount","original_currency","fx_rate","description",'
        '"transaction_id","counterparty_name","counterparty_iban","payment_reference","mcc_code"')
ROWS = [
    ("2025-01-02", "CASH", "CUSTOMER_INBOUND", "", "Max Muster", "", "", "", "1000", "", ""),
    ("2025-01-08", "TRADING", "BUY", "FUND", "Welt-ETF", "AAA", "2", "100", "-200", "-1", ""),
    ("2025-01-08", "TRADING", "BUY", "STOCK", "Tech-Aktie", "BBB", "10", "40", "-400", "-1", ""),
    ("2025-01-15", "CASH", "DIVIDEND", "FUND", "Welt-ETF", "AAA", "2", "", "4", "", "-1"),
    ("2025-01-22", "TRADING", "SELL", "STOCK", "Tech-Aktie neu benannt", "BBB", "-5", "40", "200", "-1", "-0.5"),
    ("2025-02-01", "CASH", "INTEREST_PAYMENT", "", "", "", "", "", "3", "", "-0.75"),
    ("2025-02-03", "CASH", "CARD_TRANSACTION", "", "Bäckerei Geheim", "", "", "", "-4.5", "", ""),
    ("2025-02-05", "TRADING", "BUY", "STOCK", "Neue Aktie", "CCC", "1", "10", "-10", "-1", ""),
]


def export(rows=ROWS) -> str:
    lines = [HEAD]
    for d, cat, typ, ac, name, isin, sh, pr, am, fee, tax in rows:
        lines.append(",".join(f'"{v}"' for v in [
            d + "T10:00:00Z", d, "DEFAULT", cat, typ, ac, name, isin, sh, pr, am, fee, tax, "EUR",
            "", "", "", "geheime Beschreibung", "tx-1", name, "AT611904300234573201", "Miete", ""]))
    return "\n".join(lines) + "\n"


@pytest.fixture
def exp(tmp_path):
    p = tmp_path / "Transaktionsexport.csv"
    p.write_text(export(), encoding="utf-8")
    return p


def read(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_import_schreibt_dashboard_format(exp, data_dir):
    out = io.StringIO()
    res = imp.run(exp, data_dir, out=out)
    assert res["written"] and res["backup"].exists()
    rows = read(data_dir / "transaktionen.csv")
    assert list(rows[0]) == imp.COLUMNS
    assert len(rows) == len(ROWS)
    assert [r["isin"] for r in rows][-1] == "CCC"
    # keine Gegenparteien, IBANs oder Beschreibungen
    raw = (data_dir / "transaktionen.csv").read_text(encoding="utf-8")
    for secret in ("Max Muster", "Bäckerei Geheim", "AT611904300234573201", "geheime Beschreibung", "Miete"):
        assert secret not in raw and secret not in out.getvalue()
    # Namen von Wertpapieren bleiben
    assert "Neue Aktie" in raw
    # Bericht: zwei neue Buchungen, ein unbekanntes Wertpapier
    assert len(res["added"]) == 2 and res["unknown"] == [("CCC", "Neue Aktie")]


def test_probelauf_schreibt_nichts(exp, data_dir):
    before = (data_dir / "transaktionen.csv").read_bytes()
    res = imp.run(exp, data_dir, dry_run=True, out=io.StringIO())
    assert not res["written"] and len(res["added"]) == 2
    assert (data_dir / "transaktionen.csv").read_bytes() == before
    assert not list(data_dir.glob("transaktionen.vor-import-*"))


def test_unvollstaendiger_export_bricht_ab(tmp_path, data_dir):
    p = tmp_path / "teil.csv"
    p.write_text(export(ROWS[3:]), encoding="utf-8")
    before = (data_dir / "transaktionen.csv").read_bytes()
    with pytest.raises(imp.ImportError_):
        imp.run(p, data_dir, out=io.StringIO())
    assert (data_dir / "transaktionen.csv").read_bytes() == before
    res = imp.run(p, data_dir, force=True, out=io.StringIO())
    assert res["written"] and len(res["gone"]) == 3


def test_falsche_datei(tmp_path, data_dir):
    p = tmp_path / "x.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(imp.ImportError_, match="Spalten"):
        imp.run(p, data_dir, out=io.StringIO())


def test_zweimal_importieren_aendert_nichts(exp, data_dir):
    imp.run(exp, data_dir, out=io.StringIO())
    before = (data_dir / "transaktionen.csv").read_bytes()
    res = imp.run(exp, data_dir, out=io.StringIO())
    assert not res["written"] and not res["added"]
    assert (data_dir / "transaktionen.csv").read_bytes() == before


def test_dashboard_rechnet_mit_import(exp, data_dir):
    from backend import loader
    from backend.calc import compute_all

    imp.run(exp, data_dir, out=io.StringIO())
    d = compute_all(**{k: v for k, v in loader.load_all(data_dir).items()})
    assert d["kennzahlen"][0]["cash"] == pytest.approx(1000 - 201 - 401 + 3 + 198.5 + 2.25 - 4.5 - 11)
