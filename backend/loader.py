"""Liest die drei Datendateien aus data/.

Die Zellen bleiben Text (wie im Artefakt); die Rechenschritte wandeln mit `num()` um.
Ergebnisse werden zwischengespeichert, bis sich eine Datei ändert.
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("FINANCIAL_ANALYTICS_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))

TRANSAKTIONEN = "transaktionen.csv"
KURSE = "kurse_woechentlich.csv"
WERTPAPIERE = "wertpapiere.json"
INFLATION = "inflation.csv"  # optional: ohne Datei keine realen Renditen
DIVIDENDEN = "dividenden.csv"  # optional: ohne Datei kein Dividendenkalender
OPTIONAL = (INFLATION, DIVIDENDEN)

Row = dict[str, str]


def _read_csv(path: Path) -> list[Row]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return [{k: (v or "") for k, v in row.items()} for row in csv.DictReader(f)]


def load_transaktionen(data_dir: Path | None = None) -> list[Row]:
    return _read_csv((data_dir or DATA_DIR) / TRANSAKTIONEN)


def load_kurse(data_dir: Path | None = None) -> list[Row]:
    return _read_csv((data_dir or DATA_DIR) / KURSE)


def load_wertpapiere(data_dir: Path | None = None) -> list[dict]:
    with ((data_dir or DATA_DIR) / WERTPAPIERE).open(encoding="utf-8") as f:
        return json.load(f)


def load_inflation(data_dir: Path | None = None) -> list[Row]:
    path = (data_dir or DATA_DIR) / INFLATION
    return _read_csv(path) if path.exists() else []


def load_dividenden(data_dir: Path | None = None) -> list[Row]:
    path = (data_dir or DATA_DIR) / DIVIDENDEN
    return _read_csv(path) if path.exists() else []


def load_all(data_dir: Path | None = None) -> dict:
    return {
        "transaktionen": load_transaktionen(data_dir),
        "kurse": load_kurse(data_dir),
        "wertpapiere": load_wertpapiere(data_dir),
        "inflation": load_inflation(data_dir),
        "dividenden": load_dividenden(data_dir),
    }


def stamp(data_dir: Path | None = None) -> tuple:
    """Änderungszeitpunkte der Dateien – ändert sich einer, wird neu gerechnet."""
    d = data_dir or DATA_DIR
    files = tuple((d / n).stat().st_mtime_ns for n in (TRANSAKTIONEN, KURSE, WERTPAPIERE))
    return files + tuple((d / n).stat().st_mtime_ns if (d / n).exists() else 0 for n in OPTIONAL)
