"""Gemeinsame Hilfsfunktionen der Rechenschritte."""

from __future__ import annotations

import math
from datetime import date, timedelta

DAY_MS = 864e5
# Jahreslänge wie im Artefakt (3,156·10¹⁰ ms ≈ 365,28 Tage), damit der IZF identisch bleibt.
YEAR_DAYS = 3156e7 / DAY_MS


def num(x) -> float:
    """Wie JavaScripts `Number(x) || 0`: leer, ungültig oder NaN ergibt 0."""
    if x is None or x == "":
        return 0.0
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(v) else v


def div(a: float, b: float) -> float:
    """Division wie in JavaScript: durch 0 ergibt ±Unendlich bzw. NaN statt eines Fehlers.
    (Die API gibt solche Werte als null aus, die Seite zeigt dann „–“.)"""
    if b == 0:
        if a == 0 or math.isnan(a):
            return math.nan
        return math.copysign(math.inf, a) * (math.copysign(1, b))
    return a / b


def to_date(s: str) -> date:
    return date.fromisoformat(s[:10])


def shift(s: str, days: int) -> str:
    """ISO-Datum um `days` Tage verschieben."""
    return (to_date(s) + timedelta(days=days)).isoformat()


def days_between(a: str, b: str) -> int:
    return (to_date(b) - to_date(a)).days


def eur_price(row: dict, w: dict) -> float:
    """Kurs eines Wertpapiers aus einer Kurszeile, in Euro umgerechnet."""
    p = num(row.get(w["ticker"]))
    if w["ccy"] == "USD":
        fx = num(row.get("EURUSD=X"))
        return p / fx if fx else (math.nan if p == 0 else math.inf)
    if w["ccy"] == "GBp":
        return p / 100 * num(row.get("GBPEUR=X"))
    return p


def irr(flows: list[tuple[str, float]], min_days: int) -> float | None:
    """Interner Zinsfuß p. a. per Bisektion.

    flows: (Datum, Betrag) – Auszahlungen aus dem Depot positiv, Einzahlungen negativ.
    Kein Ergebnis bei zu kurzer Spanne, ohne Einzahlung oder bei Werten am Rand.
    """
    if not flows:
        return None
    t0 = flows[0][0]
    if days_between(t0, flows[-1][0]) < min_days or not any(c < 0 for _, c in flows):
        return None
    times = [(days_between(t0, d) / YEAR_DAYS, c) for d, c in flows]

    def npv(r: float) -> float:
        return sum(c / (1 + r) ** t for t, c in times)

    lo, hi = -0.99, 10.0
    for _ in range(200):
        m = (lo + hi) / 2
        if npv(m) > 0:
            lo = m
        else:
            hi = m
    r = (lo + hi) / 2
    return None if r > 9.99 or r < -0.98 else r


def by_date(rows: list[dict]) -> list[dict]:
    """Stabil nach Datum sortiert (gleiche Daten behalten ihre Reihenfolge)."""
    return sorted(rows, key=lambda t: t["date"])
