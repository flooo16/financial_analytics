"""Kleines, ausgedachtes Depot für die Tests – keine echten Daten."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

WERTPAPIERE = [
    {"isin": "AAA", "name": "Welt-ETF", "short": "Welt", "kind": "ETF", "region": "Welt",
     "sector": "Breit gestreut", "ticker": "AAA.DE", "ccy": "EUR", "role": "depot"},
    {"isin": "BBB", "name": "Tech-Aktie", "short": "Tech", "kind": "Aktie", "region": "USA",
     "sector": "Technologie", "ticker": "BBB", "ccy": "USD", "role": "depot"},
    {"isin": "BM_AAA", "name": "Vergleich", "short": "Vergleich", "kind": "Benchmark", "region": "",
     "sector": "", "ticker": "AAA.DE", "ccy": "EUR", "role": "benchmark"},
]

KURSE = """week,AAA.DE,BBB,EURUSD=X,GBPEUR=X
2025-01-06,100,50,1.25,1.2
2025-01-13,110,60,1.25,1.2
2025-01-20,121,50,1.25,1.2
2025-01-27,121,75,1.5,1.2
"""

TRANSAKTIONEN = """date,category,type,asset_class,name,isin,shares,price,amount,fee,tax,currency
2025-01-02,CASH,CUSTOMER_INBOUND,,,,,,1000,,,EUR
2025-01-08,TRADING,BUY,FUND,Welt-ETF,AAA,2,100,-200,-1,,EUR
2025-01-08,TRADING,BUY,STOCK,Tech-Aktie,BBB,10,40,-400,-1,,EUR
2025-01-15,CASH,DIVIDEND,FUND,Welt-ETF,AAA,2,,4,,-1,EUR
2025-01-22,TRADING,SELL,STOCK,Tech-Aktie,BBB,-5,40,200,-1,-0.5,EUR
2025-02-01,CASH,INTEREST_PAYMENT,,,,,,3,,-0.75,EUR
"""


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests rufen nie echte Kursquellen ab: Live-Kurse aus, Cache leer."""
    from backend import live

    monkeypatch.setenv("FINANCIAL_ANALYTICS_LIVE", "0")
    live._cache.update(at=0.0, data=None, running=None)

    def blocked(*_a, **_k):
        raise AssertionError("Test darf keine echte Kursquelle abfragen")

    monkeypatch.setattr(live, "fetch_yahoo", blocked)
    monkeypatch.setattr(live, "fetch_kraken", blocked)

    from backend import update_kurse, wertpapier_suche
    for name in ("yahoo_candidates", "openfigi_candidates", "probe"):
        monkeypatch.setattr(wertpapier_suche, name, blocked)
    monkeypatch.setattr(update_kurse, "fetch_daily", blocked)
    monkeypatch.setattr(update_kurse, "fetch_intraday", blocked)
    from backend import inflation
    monkeypatch.setattr(inflation, "fetch", blocked)
    from backend import dividenden
    monkeypatch.setattr(dividenden, "fetch_ticker", blocked)


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    (tmp_path / "wertpapiere.json").write_text(json.dumps(WERTPAPIERE), encoding="utf-8")
    (tmp_path / "kurse_woechentlich.csv").write_text(KURSE, encoding="utf-8")
    (tmp_path / "transaktionen.csv").write_text(TRANSAKTIONEN, encoding="utf-8")
    return tmp_path


@pytest.fixture
def data(data_dir: Path) -> dict:
    from backend.calc import compute_all
    from backend.loader import load_all

    return compute_all(**load_all(data_dir))
