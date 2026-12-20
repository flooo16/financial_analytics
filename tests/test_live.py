"""Live-Kurse: Abruf mit Ersatzquellen, Cache, Einbau in die Wochenkurse und API – ohne Netz."""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from backend import api, live, loader
from backend.calc.common import div

approx = pytest.approx
YAHOO = {
    "AAA.DE": {"preis": 130.0, "zeit": "2025-02-03T10:00:00Z", "quelle": "Yahoo"},
    "BBB": {"preis": 90.0, "zeit": "2025-02-03T10:00:00Z", "quelle": "Yahoo"},
    "WEBG.DE": {"preis": 10.0, "zeit": "2025-02-03T09:59:00Z", "quelle": "Yahoo"},
    "EURUSD=X": {"preis": 1.5, "zeit": "2025-02-03T10:00:00Z", "quelle": "Yahoo"},
}


@pytest.fixture
def fake_sources(monkeypatch):
    calls = {"yahoo": 0}

    def yahoo(tickers):
        calls["yahoo"] += 1
        return {t: v for t, v in YAHOO.items() if t in tickers}

    monkeypatch.setattr(live, "fetch_yahoo", yahoo)
    monkeypatch.setattr(live, "fetch_kraken", lambda pair: {"preis": 55.5, "zeit": "2025-02-03T10:00:30Z", "quelle": "Kraken"})
    monkeypatch.setenv("FINANCIAL_ANALYTICS_LIVE", "1")
    return calls


def test_div_wie_javascript():
    assert div(1, 0) == math.inf and div(-1, 0) == -math.inf and math.isnan(div(0, 0))
    assert div(6, 3) == 2


def test_fetch_mit_ersatzquellen(fake_sources):
    q = live.fetch(["AAA.DE", "WEBJ.DE", "SOL-EUR", "FEHLT"])
    assert q["kurse"]["WEBJ.DE"]["preis"] == approx(15.0)      # 10 € (WEBG.DE) × 1,5 USD
    assert q["kurse"]["SOL-EUR"]["quelle"] == "Kraken"
    assert "FEHLT" in q["fehler"] and "GBPEUR=X" in q["fehler"]
    assert q["boerse_stand"] == "2025-02-03T10:00:00Z"         # ohne Krypto und Devisen


def test_ausfall_einer_quelle(fake_sources, monkeypatch):
    def down(_):
        raise RuntimeError("429 Too Many Requests")

    monkeypatch.setattr(live, "fetch_yahoo", down)
    q = live.fetch(["AAA.DE", "SOL-EUR"])
    assert "Yahoo: 429" in q["fehler"] and q["kurse"]["SOL-EUR"]["preis"] == 55.5


def test_cache_und_komplettausfall(fake_sources, monkeypatch):
    first = live.get(["AAA.DE"])
    assert live.get(["AAA.DE"]) is first and fake_sources["yahoo"] == 1   # aus dem Cache
    monkeypatch.setattr(live, "fetch_yahoo", lambda _: {})
    monkeypatch.setattr(live, "fetch_kraken", lambda _: (_ for _ in ()).throw(RuntimeError("down")))
    again = live.get(["AAA.DE"], force=True)
    assert again["veraltet"] and again["kurse"] == first["kurse"]      # letzte Kurse bleiben


def test_ausgeschaltet(monkeypatch):
    monkeypatch.setenv("FINANCIAL_ANALYTICS_LIVE", "0")
    assert live.get(["AAA.DE"]) is None


def test_merge_haengt_zeile_an():
    kurse = [{"week": "2025-01-27", "AAA.DE": "121", "BBB": "75"}]
    q = {"abruf": "2025-02-03T10:00:00Z", "kurse": {"AAA.DE": {"preis": 130.0}, "NEU": {"preis": 1.0}}}
    out, merged = live.merge_into_kurse(kurse, q)
    assert merged and len(out) == 2 and kurse[-1]["AAA.DE"] == "121"   # Original unverändert
    assert out[-1] == {"week": "2025-02-03", "AAA.DE": "130.0", "BBB": "75"}  # fehlender Kurs bleibt


def test_merge_ersetzt_zeile_vom_selben_tag():
    kurse = [{"week": "2025-02-03", "AAA.DE": "121"}]
    out, merged = live.merge_into_kurse(kurse, {"abruf": "2025-02-03T10:00:00Z", "kurse": {"AAA.DE": {"preis": 130.0}}})
    assert merged and len(out) == 1 and out[0]["AAA.DE"] == "130.0"


def test_merge_ohne_kurse():
    kurse = [{"week": "2025-01-27", "AAA.DE": "121"}]
    assert live.merge_into_kurse(kurse, None) == (kurse, False)
    assert live.merge_into_kurse(kurse, {"abruf": "x", "kurse": {}}) == (kurse, False)


def test_api_mit_live_kursen(fake_sources, data_dir, monkeypatch):
    monkeypatch.setattr(loader, "DATA_DIR", data_dir)
    api._cache.update(key=None, data=None)
    client = TestClient(api.app)

    d = client.get("/api/data").json()
    assert d["live"]["aktiv"] and d["verlauf"][-1]["live"] and d["verlauf"][-1]["week"] > "2025-01-27"
    # Bewertung mit Live-Kursen: AAA 2 × 130 €, BBB 5 × 90 USD / 1,5
    assert d["kennzahlen"][0]["value"] == approx(2 * 130 + 5 * 90 / 1.5)

    csv = client.get("/api/data?live=false").json()
    assert not csv["live"]["aktiv"] and csv["kennzahlen"][0]["value"] == approx(242 + 250)

    q = client.get("/api/live").json()
    assert q["kurse"]["AAA.DE"]["preis"] == 130.0


def test_alte_kurse_sofort_neue_im_hintergrund(fake_sources):
    old = {"abruf": "2025-02-03T09:00:00Z", "boerse_stand": None, "kurse": {"AAA.DE": {"preis": 1.0}}, "fehler": None}
    live._cache.update(at=0.0, data=old)          # abgelaufen
    assert live.get(["AAA.DE"]) is old             # kommt sofort, ohne auf Yahoo zu warten
    live._cache["running"] and live._cache["running"].join(2)
    assert live._cache["data"]["kurse"]["AAA.DE"]["preis"] == 130.0
