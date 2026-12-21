# financial analytics

Web-Dashboard für das Trade-Republic-Depot: Vermögensverlauf, Rendite (TWROR und IZF) im Vergleich zu einem ETF, Positionen, verkaufte Positionen, Dividenden, Zinsen, Steuern und Gebühren.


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

**Neue Transaktionen:** Den Transaktionsexport aus der Trade-Republic-App (immer die ganze Historie) mit dem Import-Skript einspielen:

```bash
.venv/bin/python -m backend.import_transaktionen ~/Downloads/Transaktionsexport.csv --dry-run   # erst prüfen
.venv/bin/python -m backend.import_transaktionen ~/Downloads/Transaktionsexport.csv             # dann einspielen
```

Das Skript bringt den Export ins Dashboard-Format, zeigt die neuen Buchungen und sichert die bisherige Datei als `transaktionen.vor-import-<Zeitstempel>.csv`. IBANs, Gegenparteien und Verwendungszwecke übernimmt es nicht; Kontobewegungen ohne Wertpapier bleiben ohne Namen. Fehlen im Export bisherige Buchungen, bricht es ab (`--force` übernimmt trotzdem).

**Neue Wertpapiere** erkennt der Import automatisch: Er sucht zur ISIN einen Ticker (Yahoo-Suche und OpenFIGI, beide kostenlos; abgefragt wird nur die ISIN), bevorzugt die Euro-Notierung auf Xetra, prüft, dass Yahoo Kurse liefert, und trägt Ticker, Währung, Typ, Region und Schwerpunkt in `wertpapiere.json` ein (vorher gesichert). Danach holt `update_kurse` die Wochenkurse ab dem ersten Kauf; ab dann laufen auch die Live-Kurse mit. Region und Schwerpunkt kommen bei Aktien von Yahoo, bei ETFs aus dem Namen – beides lässt sich in `wertpapiere.json` ändern. Derivate (z. B. Knock-outs) haben keine kostenlosen Kurse und bleiben ohne Ticker. Findet die Suche nichts, meldet der Import das; dann den Eintrag von Hand ergänzen. `--no-lookup` schaltet die Suche ab.

**Neue Kurse:**

```bash
.venv/bin/python -m backend.update_kurse --dry-run   # zeigt nur, was sich ändern würde
.venv/bin/python -m backend.update_kurse             # schreibt kurse_woechentlich.csv
```

Das Skript holt die Kurse ab der Vorwoche der letzten Zeile neu und ersetzt diese Wochen. Wochen ohne Handel übernehmen den letzten Kurs. Fehlt für Prime All-World (WEBJ.DE) ein Kurs, nimmt das Skript die Euro-Notierung WEBG.DE und rechnet sie in USD um.

Am Ende holt es auch die Inflationsdaten nach `data/inflation.csv`: den Harmonisierten Verbraucherpreisindex (HVPI) für Österreich von Eurostat, kostenlos und ohne Anmeldung. Das passiert außerdem **automatisch**: Eurostat veröffentlicht einen Monat etwa Mitte des Folgemonats (meist am 16.–19.). Ab dem 15. erwartet der Server deshalb den Vormonat; fehlt er, holt er die Daten beim nächsten Seitenaufruf im Hintergrund, höchstens einmal am Tag, bis sie da sind. Von Hand geht das mit `.venv/bin/python -m backend.inflation`. Fehlt die Datei, zeigt das Dashboard keine realen Renditen, alles andere funktioniert.

Ebenso holt es die Dividenden pro Stück und angekündigte Ex-Tage von Yahoo nach `data/dividenden.csv` (einzeln: `.venv/bin/python -m backend.dividenden`). Daraus rechnet der Tab **Dividenden** den Kalender der nächsten 12 Monate.

## Live-Kurse

Der aktuelle Depotwert, die Positionen und Top/Flop rechnen mit Live-Kursen, beide Quellen sind kostenlos:

- **Aktien, ETFs, Devisen:** Yahoo Finance über yfinance (1-Minuten-Kurse, ein Sammelabruf für alle Ticker, ohne API-Key). WEBJ.DE hat dort keine Intraday-Kurse, ersatzweise kommt WEBG.DE, in USD umgerechnet.
- **Solana:** Kraken Public API (rund um die Uhr, ohne Key).

So läuft es ab:
- Der Server holt die Kurse höchstens einmal pro Minute. Die Seite lädt jede Minute neu, solange sie sichtbar ist.
- Im Verlauf erscheinen die Live-Kurse als zusätzlicher letzter Punkt „Aktuell“. Die Datei `kurse_woechentlich.csv` wird dabei nie verändert.
- Im Kopf der Seite steht, von wann der letzte Börsenkurs ist: „live“ bei frischen Kursen, „Börse geschlossen“ außerhalb der Handelszeit. Fällt eine Quelle aus, bleiben die letzten Kurse stehen, sonst gelten die Wochenkurse.

Einschränkungen:
- Yahoo ist eine inoffizielle Schnittstelle und nicht garantiert in Echtzeit.
- Der Kurs bei Trade Republic (Lang & Schwarz) kann abweichen, vor allem außerhalb der Xetra-Zeiten.

Wie aktuell die Kurse während der Handelszeit sind, misst:

```bash
.venv/bin/python tools/live_check.py            # 3 Runden im Abstand von 60 s
```

Ausschalten mit `FINANCIAL_ANALYTICS_LIVE=0`. Die Cache-Dauer in Sekunden stellt `FINANCIAL_ANALYTICS_LIVE_CACHE` ein. `/api/data?live=false` liefert nur die Werte aus den Wochenkursen, `/api/live` die Live-Kurse je Ticker.

## Aufbau

```
backend/
  loader.py         Dateien aus data/ einlesen
  calc/             Rechenschritte: Kurse in Euro, Verlauf, Zeiträume, Klassen,
                    Positionen, Kennzahlen, Top/Flop, Aufteilung, Buchungen, Erträge,
                    Dividendenkalender
  api.py            FastAPI: /api/data (alles), /api/data/{name}, /api/live, statisches Frontend
  live.py           Live-Kurse (Yahoo, Kraken) mit Cache und Ersatzquellen
  import_transaktionen.py  Trade-Republic-Export einspielen
  wertpapier_suche.py      ISIN → Ticker und Stammdaten (Yahoo, OpenFIGI)
  update_kurse.py   neue Wochenkurse von Yahoo Finance
  inflation.py      Inflation (HVPI Österreich, Eurostat)
  dividenden.py     Dividenden pro Stück und Ex-Tage (Yahoo)
frontend/
  index.html        drei Tabs: Übersicht, Investments, Erträge & Kosten
  dash.js           lädt /api/data jede Minute, hält die Filter in der URL (#tab=…&zeitraum=…)
  app.js            Diagramme (d3), Kacheln und Tabellen
  style.css, tokens.css
tests/              pytest mit einem ausgedachten Mini-Depot, ohne echte Daten und ohne Netz
tools/live_check.py misst, wie aktuell die kostenlosen Live-Kurse sind
```

API-Dokumentation: <http://localhost:8765/api/docs>

## Tests

```bash
.venv/bin/python -m pytest
```

## Begriffe

- **TWROR** (zeitgewichtete Rendite): verkettet die Wochenrenditen. Käufe und Verkäufe ändern sie nicht, deshalb eignet sie sich für den Vergleich mit einem Index.
- **IZF** (interner Zinsfuß): die jährliche Verzinsung des tatsächlich eingesetzten Geldes, mit dem Zeitpunkt jeder Buchung. Bei sehr kurzen Zeiträumen wird er nicht angezeigt.
- **Real** (inflationsbereinigt): TWROR real = (1 + TWROR) ÷ (1 + Inflation im Zeitraum) − 1. Für den IZF real wird jede Zahlung mit der Inflation ab ihrem Datum auf die Kaufkraft am Ende des Zeitraums umgerechnet. Eurostat veröffentlicht einen Monat etwa Mitte des Folgemonats; für die Zeit danach ist keine Inflation angesetzt.
- **Dividendenkalender**: Rhythmus aus den Abständen der letzten Ex-Tage; künftige Ex-Tage sind die des letzten Jahres plus ein Jahr, außer Yahoo kennt schon einen angekündigten. Zahltag = Ex-Tag plus der übliche Abstand bei den eigenen Zahlungen (sonst 14 Tage). Betrag = heutige Stückzahl × letzte Dividende (ETFs: die aus dem Vorjahreszeitraum), netto mit dem eigenen bisherigen Steueranteil. Alles Schätzungen, außer als „angekündigt“ markierte Ex-Tage.
- **Kursgewinn**: die Wertänderung abzüglich Ein- und Auszahlungen im Zeitraum, ohne Dividenden.
- **Vergleich**: dieselben Beträge in denselben Wochen in den gewählten ETF investiert.
