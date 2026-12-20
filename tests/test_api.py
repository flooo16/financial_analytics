"""API-Endpunkte mit dem ausgedachten Depot prüfen."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend import api, loader


@pytest.fixture
def client(data_dir, monkeypatch):
    monkeypatch.setattr(loader, "DATA_DIR", data_dir)
    api._cache.update(stamp=None, data=None)
    return TestClient(api.app)


def test_alle_datensaetze(client):
    r = client.get("/api/data")
    assert r.status_code == 200
    body = r.json()
    for name in ("verlauf", "zeitraeume", "positionen", "kpi_periode", "ertraege", "jahre", "wertpapiere"):
        assert name in body
    assert r.headers["cache-control"] == "no-cache"


def test_ein_datensatz(client):
    r = client.get("/api/data/kennzahlen")
    assert r.status_code == 200 and r.json()[0]["positions"] == 2
    assert client.get("/api/data/gibtsnicht").status_code == 404


def test_fehlende_datei(client, data_dir):
    (data_dir / "transaktionen.csv").unlink()
    r = client.get("/api/data")
    assert r.status_code == 503 and "transaktionen.csv" in r.json()["detail"]


def test_seite(client):
    r = client.get("/")
    assert r.status_code == 200 and "financial analytics" in r.text
    assert client.get("/app.js").status_code == 200
