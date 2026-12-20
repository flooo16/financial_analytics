# financial analytics

Web-Dashboard für das Trade-Republic-Depot: Vermögensverlauf, Rendite (TWROR und IZF) im Vergleich zu einem ETF, Positionen, verkaufte Positionen, Dividenden, Zinsen, Steuern und Gebühren.

Übernommen aus einem Claude-Artefakt (dort „Mein Copilot“). Die Rechenschritte sind 1:1 von JavaScript nach Python portiert und liefern auf denselben Daten dieselben Werte.

## Start

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn backend.api:app --reload --port 8765
```

Dann <http://localhost:8765> öffnen. Die Diagramm-Bibliothek d3 wird von jsDelivr geladen, die Seite braucht dafür Internet.

## Daten

Die Daten liegen in `data/` und sind per `.gitignore` vom Repository ausgeschlossen:

| Datei | Inhalt |
| --- | --- |
| `transaktionen.csv` | Transaktionsexport von Trade Republic (Käufe, Verkäufe, Sparpläne, Dividenden, Zinsen, Ein- und Auszahlungen) |
| `kurse_woechentlich.csv` | Wochenschlusskurse von Yahoo Finance, je Ticker eine Spalte, dazu `EURUSD=X` und `GBPEUR=X` |
| `wertpapiere.json` | Stammdaten: ISIN → Ticker, Währung, Typ, Region, Schwerpunkt; `role: "benchmark"` sind die Vergleichs-ETFs |

Das Backend rechnet neu, sobald sich eine der Dateien ändert. Ein Neuladen der Seite genügt.

**Neue Transaktionen:** Den neuen Export als `data/transaktionen.csv` ablegen. Er braucht dieselben Spalten. Ein neues Wertpapier braucht außerdem einen Eintrag in `wertpapiere.json`.

**Neue Kurse:**

```bash
.venv/bin/python -m backend.update_kurse --dry-run   # zeigt nur, was sich ändern würde
.venv/bin/python -m backend.update_kurse             # schreibt kurse_woechentlich.csv
```

Das Skript holt die Kurse ab der Vorwoche der letzten Zeile neu und ersetzt diese Wochen. Wochen ohne Handel übernehmen den letzten Kurs. Fehlt für Prime All-World (WEBJ.DE) ein Kurs, nimmt das Skript die Euro-Notierung WEBG.DE und rechnet sie in USD um.

## Aufbau

```
backend/
  loader.py         Dateien aus data/ einlesen
  calc/             Rechenschritte: Kurse in Euro, Verlauf, Zeiträume, Klassen,
                    Positionen, Kennzahlen, Top/Flop, Aufteilung, Buchungen, Erträge
  api.py            FastAPI: /api/data (alles), /api/data/{name}, statisches Frontend
  update_kurse.py   neue Wochenkurse von Yahoo Finance
frontend/
  index.html        drei Tabs: Übersicht, Investments, Erträge & Kosten
  dash.js           lädt /api/data, hält die Filter in der URL (#tab=…&zeitraum=…)
  app.js            Diagramme (d3), Kacheln und Tabellen
  style.css, tokens.css
tests/              pytest mit einem ausgedachten Mini-Depot, ohne echte Daten
```

API-Dokumentation: <http://localhost:8765/api/docs>

## Tests

```bash
.venv/bin/python -m pytest
```

## Begriffe

- **TWROR** (zeitgewichtete Rendite): verkettet die Wochenrenditen. Käufe und Verkäufe ändern sie nicht, deshalb eignet sie sich für den Vergleich mit einem Index.
- **IZF** (interner Zinsfuß): die jährliche Verzinsung des tatsächlich eingesetzten Geldes, mit dem Zeitpunkt jeder Buchung. Bei sehr kurzen Zeiträumen wird er nicht angezeigt.
- **Kursgewinn**: die Wertänderung abzüglich Ein- und Auszahlungen im Zeitraum, ohne Dividenden.
- **Vergleich**: dieselben Beträge in denselben Wochen in den gewählten ETF investiert.
