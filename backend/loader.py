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


def load_all(data_dir: Path | None = None) -> dict:
    return {
        "transaktionen": load_transaktionen(data_dir),
        "kurse": load_kurse(data_dir),
        "wertpapiere": load_wertpapiere(data_dir),
    }


def stamp(data_dir: Path | None = None) -> tuple:
    """Änderungszeitpunkte der Dateien – ändert sich einer, wird neu gerechnet."""
    d = data_dir or DATA_DIR
    return tuple((d / n).stat().st_mtime_ns for n in (TRANSAKTIONEN, KURSE, WERTPAPIERE))
