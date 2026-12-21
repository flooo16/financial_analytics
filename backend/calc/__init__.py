"""Die Rechenschritte des Dashboards, aus dem ursprünglichen Artefakt übernommen."""

from __future__ import annotations

import math

from ..inflation import Index
from .dividenden import dividenden as dividenden_kalender
from .ertraege import ertraege, jahre
from .positionen import aufteilung, buchungen, kennzahlen, kpi_periode, performer, positionen
from .verlauf import klassen, kurse_eur, verlauf, zeitraeume


def compute_all(transaktionen: list[dict], kurse: list[dict], wertpapiere: list[dict],
                stand: str | None = None, inflation: list[dict] | None = None,
                dividenden: list[dict] | None = None, heute: str | None = None) -> dict:
    """Alle Datensätze in Abhängigkeitsreihenfolge berechnen. `stand`: Datum der aktuellen
    Börsenkurse (bei Live-Kursen), sonst das Datum der letzten Kurszeile."""
    d: dict = {"wertpapiere": wertpapiere}
    d["kurse_eur"] = kurse_eur(kurse, wertpapiere)
    d["verlauf"] = verlauf(transaktionen, wertpapiere, kurse)
    d["zeitraeume"] = zeitraeume(d["verlauf"])
    d["klassen"] = klassen(d["verlauf"], d["zeitraeume"])
    d["positionen"] = positionen(transaktionen, wertpapiere, kurse)
    d["kennzahlen"] = kennzahlen(d["verlauf"], d["positionen"], transaktionen)
    d["kpi_periode"] = kpi_periode(transaktionen, d["verlauf"], d["zeitraeume"], Index(inflation or []))
    d["performer"] = performer(d["positionen"], d["kurse_eur"], stand)
    d["aufteilung"] = aufteilung(d["positionen"])
    d["buchungen"] = buchungen(transaktionen)
    d["ertraege"] = ertraege(transaktionen)
    d["jahre"] = jahre(transaktionen)
    d.update(dividenden_kalender(transaktionen, wertpapiere, d["positionen"], kurse, dividenden or [], heute))
    return clean(d)


def clean(x):
    """NaN und Unendlich gibt es in JSON nicht: sie werden zu None."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean(v) for v in x]
    return x


__all__ = [
    "compute_all", "kurse_eur", "verlauf", "zeitraeume", "klassen", "positionen", "kennzahlen",
    "kpi_periode", "performer", "aufteilung", "buchungen", "ertraege", "jahre", "dividenden_kalender",
]
