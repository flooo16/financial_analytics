"""Spielt einen Transaktionsexport von Trade Republic in data/transaktionen.csv ein.

Aufruf:
    .venv/bin/python -m backend.import_transaktionen ~/Downloads/Transaktionsexport.csv
    .venv/bin/python -m backend.import_transaktionen EXPORT.csv --dry-run   # nur prüfen

Was passiert:
- Der Export (vollständiges Format mit 23 Spalten oder schon das Dashboard-Format) wird ins
  Dashboard-Format mit 12 Spalten übertragen; `symbol` wird zu `isin`.
- Kontobewegungen ohne Wertpapier (Kartenzahlungen, Überweisungen) verlieren ihren Namen.
  IBANs, Gegenparteien, Verwendungszwecke und Beschreibungen werden nie übernommen.
- Der Export muss alle bisherigen Buchungen enthalten (Trade Republic exportiert die ganze
  Historie). Fehlen welche, bricht der Import ab, außer mit --force.
- Die bisherige Datei wird vorher als transaktionen.vor-import-<Zeitstempel>.csv gesichert.
- Neue Wertpapiere werden automatisch erkannt: Ticker und Stammdaten kommen aus der
  Yahoo-Suche und OpenFIGI (nur die ISIN wird abgefragt), der Eintrag landet in
  wertpapiere.json (vorher gesichert), danach holt update_kurse die Kurse ab dem ersten
  Kauf. Mit --no-lookup bleibt es bei einer Meldung.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from .loader import DATA_DIR, TRANSAKTIONEN, WERTPAPIERE

COLUMNS = ["date", "category", "type", "asset_class", "name", "isin",
           "shares", "price", "amount", "fee", "tax", "currency"]
# Felder, an denen eine Buchung wiedererkannt wird (ohne Namen: die ändert Trade Republic gern)
KEY = ["date", "category", "type", "isin", "shares", "price", "amount", "fee", "tax", "currency"]


class ImportError_(Exception):
    """Export passt nicht; die Meldung ist für Menschen gedacht."""


def read_csv(path: Path) -> tuple[list[dict], list[str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = [{k: (v or "") for k, v in r.items() if k is not None} for r in reader]
        return rows, list(reader.fieldnames or [])


def convert(rows: list[dict], fields: list[str]) -> list[dict]:
    """Export-Zeilen ins Dashboard-Format bringen."""
    id_col = "isin" if "isin" in fields else "symbol" if "symbol" in fields else None
    missing = [c for c in COLUMNS if c != "isin" and c not in fields]
    if id_col is None or missing:
        raise ImportError_(
            "Das sieht nicht nach einem Trade-Republic-Transaktionsexport aus. "
            f"Es fehlen die Spalten: {', '.join(missing + ([] if id_col else ['symbol']))}"
        )
    out = []
    for r in rows:
        row = {c: r.get(c, "").strip() for c in COLUMNS if c != "isin"}
        row["isin"] = r.get(id_col, "").strip()
        if not row["isin"]:
            row["name"] = ""  # Kontobewegung: keine Gegenpartei speichern
        out.append({c: row[c] for c in COLUMNS})
    out.sort(key=lambda r: r["date"])  # stabil: Reihenfolge am selben Tag bleibt
    return out


def key(r: dict) -> tuple:
    return tuple(r.get(k, "") for k in KEY)


def compare(old: list[dict], new: list[dict]) -> tuple[list[dict], list[dict]]:
    """(neue Buchungen, bisherige Buchungen, die im Export fehlen)."""
    o, n = Counter(map(key, old)), Counter(map(key, new))
    return _pick(new, n - o), _pick(old, o - n)


def _pick(rows: list[dict], wanted: Counter) -> list[dict]:
    """Die Zeilen aus `rows`, die `wanted` zählt (bei Duplikaten so oft wie gezählt)."""
    left, out = Counter(wanted), []
    for r in rows:
        if left[key(r)] > 0:
            left[key(r)] -= 1
            out.append(r)
    return out


def describe(r: dict) -> str:
    """Eine Buchung kurz beschreiben, ohne Gegenparteien."""
    what = r["name"] or "Kontobewegung"
    amount = r["amount"] or "—"
    return f"{r['date']}  {r['type']:<32} {what[:30]:<30} {amount:>12}"


def run(export: Path, data_dir: Path, dry_run: bool = False, force: bool = False, out=sys.stdout,
        lookup: bool = True, resolver=None, kurs_update=None) -> dict:
    rows, fields = read_csv(export)
    new = convert(rows, fields)
    target = data_dir / TRANSAKTIONEN
    old = read_csv(target)[0] if target.exists() else []
    added, gone = compare(old, new)

    print(f"Export: {len(new)} Buchungen von {new[0]['date'] if new else '—'} bis {new[-1]['date'] if new else '—'}.", file=out)
    print(f"Bisher: {len(old)} Buchungen. Neu: {len(added)}.", file=out)
    for r in added:
        print("  +", describe(r), file=out)
    if gone:
        print(f"\nAchtung: {len(gone)} bisherige Buchungen fehlen im Export:", file=out)
        for r in gone[:20]:
            print("  -", describe(r), file=out)
        if len(gone) > 20:
            print(f"  … und {len(gone) - 20} weitere", file=out)
        if not force:
            raise ImportError_("Abgebrochen, nichts geschrieben. Ist es der vollständige Export? "
                               "Mit --force trotzdem übernehmen.")

    wp_path = data_dir / WERTPAPIERE
    wertpapiere = json.loads(wp_path.read_text(encoding="utf-8"))
    known = {w["isin"] for w in wertpapiere}
    unknown = sorted({(r["isin"], r["name"]) for r in new if r["isin"] and r["isin"] not in known})
    entries: list[dict] = []
    if unknown and lookup:
        from .wertpapier_suche import resolve
        resolver = resolver or resolve
        klasse = {r["isin"]: r["asset_class"] for r in new if r["isin"]}
        print("\nNeue Wertpapiere, automatisch gesucht:", file=out)
        for isin, name in unknown:
            e = resolver(isin, name, klasse.get(isin, ""))
            entries.append(e)
            if e.get("ticker"):
                print(f"  {isin}  {e['short']:<24} → {e['ticker']} ({e['ccy']}), {e['kind']}, "
                      f"{e['region']}, {e['sector']}", file=out)
            else:
                print(f"  {isin}  {e['short']:<24} → ohne Kurse: {e.get('hinweis', '')}", file=out)
        print("  Region und Schwerpunkt lassen sich in wertpapiere.json jederzeit ändern.", file=out)
    elif unknown:
        print("\nDiese Wertpapiere fehlen in wertpapiere.json (ohne Eintrag keine Kurse und kein Wert):", file=out)
        for isin, name in unknown:
            print(f"  {isin}  {name}", file=out)

    result = {"added": added, "gone": gone, "unknown": unknown, "entries": entries, "written": False, "backup": None}
    if dry_run:
        print("\nProbelauf: nichts geschrieben.", file=out)
        return result
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    if not added and not gone and len(old) == len(new):
        print("\nNichts Neues, Datei bleibt unverändert.", file=out)
        if entries:
            _add_entries(data_dir, wertpapiere, entries, stamp, out, kurs_update)
        return result

    if target.exists():
        backup = data_dir / f"transaktionen.vor-import-{stamp}.csv"
        shutil.copy2(target, backup)
        result["backup"] = backup
        print(f"\nSicherung: {backup}", file=out)
    tmp = target.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(new)
    tmp.replace(target)  # erst vollständig schreiben, dann austauschen
    result["written"] = True
    print(f"Geschrieben: {target}", file=out)
    if entries:
        _add_entries(data_dir, wertpapiere, entries, stamp, out, kurs_update)
    return result


def _add_entries(data_dir: Path, wertpapiere: list[dict], entries: list[dict], stamp: str, out, kurs_update) -> None:
    """Neue Einträge in wertpapiere.json schreiben (vorher sichern), dann Kurse holen."""
    path = data_dir / WERTPAPIERE
    shutil.copy2(path, data_dir / f"wertpapiere.vor-import-{stamp}.json")
    clean = [{k: v for k, v in e.items() if k != "hinweis"} for e in entries]
    # vor den Vergleichs-ETFs einfügen, damit die Datei geordnet bleibt
    pos = next((i for i, w in enumerate(wertpapiere) if w.get("role") == "benchmark"), len(wertpapiere))
    merged = wertpapiere[:pos] + clean + wertpapiere[pos:]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(merged, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)
    print(f"Eingetragen in {path.name}: {', '.join(e['short'] for e in entries)}", file=out)
    if any(e.get("ticker") for e in entries):
        print("\nKurse holen …", file=out)
        if kurs_update is None:
            from .update_kurse import update as kurs_update
        kurs_update(data_dir)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export", type=Path, help="CSV-Export von Trade Republic")
    ap.add_argument("--dry-run", action="store_true", help="nur prüfen und anzeigen, nichts schreiben")
    ap.add_argument("--force", action="store_true", help="auch übernehmen, wenn bisherige Buchungen fehlen")
    ap.add_argument("--no-lookup", action="store_true", help="neue Wertpapiere nicht automatisch suchen")
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = ap.parse_args()
    try:
        run(args.export.expanduser(), args.data_dir, args.dry_run, args.force, lookup=not args.no_lookup)
    except (ImportError_, FileNotFoundError) as e:
        sys.exit(f"Fehler: {e}")


if __name__ == "__main__":
    main()
