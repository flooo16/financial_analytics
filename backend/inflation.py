"""Inflation: Harmonisierter Verbraucherpreisindex (HVPI) für Österreich von Eurostat.

Quelle: Eurostat-Datensatz prc_hicp_minr (seit 2026, COICOP 2018), Gesamtindex, 2025 = 100.
Kostenlos und ohne Anmeldung. Gespeichert in data/inflation.csv (Spalten: month, index).

Aufruf:
    .venv/bin/python -m backend.inflation            # Datei aktualisieren
    .venv/bin/python -m backend.inflation --dry-run  # nur anzeigen
(update_kurse ruft das am Ende selbst auf.)
"""

from __future__ import annotations

import argparse
import csv
import json
import urllib.request
from bisect import bisect_right
from pathlib import Path

from .loader import DATA_DIR, INFLATION

URL = ("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_minr"
       "?geo=AT&coicop18=TOTAL&unit=I25&sinceTimePeriod=2015-01")


class Index:
    """Monatswerte des Preisindex; Abfrage für ein Datum (JJJJ-MM-TT).

    Ein Datum bekommt den Wert seines Monats. Liegt es nach dem letzten veröffentlichten
    Monat, gilt der letzte Wert (Inflation seither unbekannt, mit 0 angesetzt); davor der erste.
    """

    def __init__(self, rows: list[dict]):
        pts = sorted((r["month"], float(r["index"])) for r in rows if r.get("month") and r.get("index"))
        self.months = [m for m, _ in pts]
        self.values = [v for _, v in pts]

    def __bool__(self) -> bool:
        return bool(self.months)

    @property
    def last_month(self) -> str | None:
        return self.months[-1] if self.months else None

    def at(self, day: str) -> float:
        i = bisect_right(self.months, day[:7]) - 1
        return self.values[max(i, 0)]

    def change(self, start: str, end: str) -> float:
        """Inflation zwischen zwei Daten, z. B. 0,05 für 5 %."""
        return self.at(end) / self.at(start) - 1


def deflate(flows: list[tuple[str, float]], index: Index) -> list[tuple[str, float]]:
    """Zahlungen auf die Kaufkraft am Datum der letzten Zahlung umrechnen."""
    end = index.at(flows[-1][0])
    return [(d, c * end / index.at(d)) for d, c in flows]


def fetch() -> list[dict]:
    with urllib.request.urlopen(URL, timeout=30) as r:
        d = json.load(r)
    idx = d["dimension"]["time"]["category"]["index"]
    vals = d.get("value", {})
    rows = [{"month": m, "index": vals[str(i)]} for m, i in sorted(idx.items(), key=lambda kv: kv[1])
            if str(i) in vals]
    if not rows:
        raise RuntimeError("Eurostat hat keine Inflationsdaten geliefert.")
    return rows


def update(data_dir: Path = DATA_DIR, dry_run: bool = False) -> None:
    rows = fetch()
    print(f"Inflation (HVPI Österreich): {len(rows)} Monate, {rows[0]['month']} bis {rows[-1]['month']}.")
    if dry_run:
        print("Probelauf: nichts geschrieben.")
        return
    path = data_dir / INFLATION
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["month", "index"], lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)
    print(f"Geschrieben: {path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = ap.parse_args()
    update(args.data_dir, args.dry_run)


if __name__ == "__main__":
    main()
