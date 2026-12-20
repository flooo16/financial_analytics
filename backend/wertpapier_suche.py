"""Findet zu einer ISIN automatisch Ticker und Stammdaten für wertpapiere.json.

Quellen (kostenlos, ohne Schlüssel):
- Yahoo Finance-Suche mit der ISIN (inoffiziell, über yfinance)
- OpenFIGI (Bloomberg) für Xetra-/Frankfurt-Ticker von Aktien

Bevorzugt wird eine Euro-Notierung auf Xetra (.DE), dann Frankfurt (.F), dann andere
Börsen in EUR, USD oder britischen Pence. Jeder Kandidat wird vorher geprüft: Yahoo muss
Kurse dafür liefern. An die Dienste geht nur die ISIN.
"""

from __future__ import annotations

import json
import re
import urllib.request

SUPPORTED_CCY = {"EUR", "USD", "GBp"}

REGION = {
    "United States": "USA",
    **{c: "Europa" for c in (
        "Germany", "France", "Netherlands", "Switzerland", "United Kingdom", "Ireland", "Italy", "Spain",
        "Sweden", "Denmark", "Norway", "Finland", "Belgium", "Austria", "Portugal", "Luxembourg", "Poland",
        "Jersey", "Guernsey", "Isle of Man")},
    **{c: "Lateinamerika" for c in ("Brazil", "Mexico", "Argentina", "Chile", "Colombia", "Peru", "Uruguay")},
    **{c: "Asien" for c in (
        "China", "Japan", "South Korea", "Taiwan", "India", "Hong Kong", "Singapore", "Indonesia", "Thailand",
        "Vietnam", "Malaysia", "Philippines")},
    "Canada": "Kanada", "Australia": "Australien", "Israel": "Israel",
}

SECTOR = {
    "Technology": "Technologie", "Communication Services": "Kommunikation",
    "Consumer Defensive": "Basiskonsum", "Consumer Cyclical": "Zyklischer Konsum",
    "Financial Services": "Finanzen", "Industrials": "Industrie", "Healthcare": "Gesundheit",
    "Energy": "Energie", "Utilities": "Versorger", "Real Estate": "Immobilien",
    "Basic Materials": "Rohstoffe",
}
INDUSTRY = {"Auto Manufacturers": "Automobil", "Auto Parts": "Automobil"}

# ETFs: Region und Schwerpunkt aus dem Namen (Yahoo liefert sie für Fonds nicht)
ETF_REGION = [
    (r"all[- ]?world|all country|acwi|world|global", "Welt"),
    (r"emerging|\bem\b|schwellen", "Schwellenländer"),
    (r"s&p ?500|nasdaq|\busa?\b|america|dow jones|russell", "USA"),
    (r"europe|euro ?stoxx|stoxx|\bdax\b|mdax|germany|deutschland|\bftse 100\b|\buk\b", "Europa"),
    (r"japan|asia|china|india|pacific|korea|taiwan", "Asien"),
]
ETF_SECTOR = [
    (r"nasdaq|tech|semiconductor|information technology|\bai\b|robotics|cyber", "Technologie"),
    (r"health|healthcare|biotech", "Gesundheit"),
    (r"energy|clean|solar|hydrogen|oil", "Energie"),
    (r"financ|bank", "Finanzen"),
    (r"real estate|reit|property", "Immobilien"),
    (r"gold|silver|commodit|rohstoff|mining", "Rohstoffe"),
    (r"defen[cs]e|aerospace", "Industrie"),
]

KIND = {"STOCK": "Aktie", "FUND": "ETF", "CRYPTO": "Krypto", "DERIVATIVE": "Derivat"}


# ---------- reine Hilfsfunktionen (ohne Netz) ----------

def clean_name(name: str) -> str:
    """Exportnamen kürzen: „Core S&P 500 USD (Acc)“ → „S&P 500“."""
    s = re.sub(r"\((acc|dist|a|c|d)\)", "", name, flags=re.I)
    s = re.sub(r"\b(?:USD|EUR|GBP|Acc|Dist|UCITS|ETF|Core|Inc|Corp|AG|SE|plc|N\.V|Ltd)\.?(?=[\s,]|$)", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" -,")
    return s or name.strip()


def match(table: list[tuple[str, str]], text: str, default: str) -> str:
    for pattern, value in table:
        if re.search(pattern, text, re.I):
            return value
    return default


def region_for(country: str | None) -> str:
    return REGION.get(country or "", country or "Unbekannt")


def sector_for(sector: str | None, industry: str | None) -> str:
    return INDUSTRY.get(industry or "") or SECTOR.get(sector or "", sector or "Unbekannt")


def rank(symbol: str, ccy: str) -> tuple:
    """Kleiner ist besser: Xetra vor Frankfurt vor anderen Euro-Börsen vor USD vor GBp."""
    return (
        0 if symbol.endswith(".DE") else 1 if symbol.endswith(".F") else 2,
        {"EUR": 0, "USD": 1, "GBp": 2}.get(ccy, 9),
        len(symbol),
    )


# ---------- Netzzugriffe ----------

def yahoo_candidates(isin: str) -> list[str]:
    import yfinance as yf

    try:
        quotes = yf.Search(isin, max_results=10, news_count=0).quotes
    except Exception:
        return []
    return [q["symbol"] for q in quotes if q.get("symbol") and q.get("quoteType") in ("EQUITY", "ETF", "MUTUALFUND")]


def openfigi_candidates(isin: str) -> list[str]:
    """Xetra- und Frankfurt-Ticker aus OpenFIGI (ohne Schlüssel: 25 Abfragen je Minute)."""
    body = json.dumps([{"idType": "ID_ISIN", "idValue": isin, "exchCode": ex} for ex in ("GY", "GF")]).encode()
    req = urllib.request.Request("https://api.openfigi.com/v3/mapping", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.load(r)
    except Exception:
        return []
    out = []
    for suffix, part in zip((".DE", ".F"), res):
        for d in part.get("data", [])[:1]:
            if d.get("ticker"):
                out.append(d["ticker"].replace("/", "-") + suffix)
    return out


def default_candidates(isin: str) -> list[str]:
    """Alle Kandidaten; zu jedem Frankfurter Ticker auch derselbe auf Xetra (oft gleich)."""
    found = openfigi_candidates(isin) + yahoo_candidates(isin)
    xetra = [s[:-2] + ".DE" for s in found if s.endswith(".F")]
    return list(dict.fromkeys(xetra + found))


def probe(symbol: str) -> dict | None:
    """Prüfen, ob Yahoo für den Ticker Kurse hat; dann Währung und Stammdaten."""
    import yfinance as yf

    try:
        t = yf.Ticker(symbol)
        hist = t.history(period="1mo", auto_adjust=False)
        if hist is None or hist.empty or hist["Close"].dropna().empty:
            return None
        info = t.info or {}
    except Exception:
        return None
    return {
        "currency": info.get("currency") or getattr(t.fast_info, "currency", None),
        "country": info.get("country"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "name": info.get("shortName") or info.get("longName"),
    }


# ---------- Hauptfunktion ----------

def resolve(isin: str, name: str, asset_class: str, *, candidates=None, probe=None) -> dict:
    """Eintrag für wertpapiere.json. Gibt immer einen Eintrag zurück; `ticker` ist leer,
    wenn keine Kurse gefunden wurden (dann `hinweis`)."""
    probe = probe or globals()["probe"]
    kind = KIND.get(asset_class, "Aktie")
    entry = {"isin": isin, "name": name, "short": clean_name(name), "kind": kind,
             "region": "Unbekannt", "sector": "Unbekannt", "ticker": "", "ccy": "EUR", "role": "depot"}

    if kind == "Derivat":
        entry["hinweis"] = "Derivat: keine kostenlosen Kurse, Wert wird mit 0 angesetzt"
        return entry
    if kind == "Krypto":
        sym = f"{isin}-EUR"  # Trade Republic schreibt bei Krypto das Kürzel statt einer ISIN
        if probe(sym):
            entry.update(ticker=sym, region="Krypto", sector="Krypto")
        else:
            entry["hinweis"] = f"Yahoo hat keine Kurse für {sym}"
        return entry

    candidates = candidates or globals()["default_candidates"]
    found = []
    meta = {}
    for sym in candidates(isin):
        p = probe(sym)
        if not p:
            continue
        for k in ("country", "sector", "industry"):  # Stammdaten von irgendeiner Notierung
            if p.get(k) and k not in meta:
                meta[k] = p[k]
        if p["currency"] in SUPPORTED_CCY:
            found.append((rank(sym, p["currency"]), sym, p["currency"]))
    if not found:
        entry["hinweis"] = "kein Ticker mit Kursen in EUR, USD oder GBp gefunden"
        return entry

    _, sym, ccy = min(found)
    entry.update(ticker=sym, ccy=ccy)
    if kind == "ETF":
        entry["region"] = match(ETF_REGION, name, "Unbekannt")
        entry["sector"] = match(ETF_SECTOR, name, "Breit gestreut")
    else:
        entry["region"] = region_for(meta.get("country"))
        entry["sector"] = sector_for(meta.get("sector"), meta.get("industry"))
    return entry
