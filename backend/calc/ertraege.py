"""Erträge je Monat und Erträge, Steuern und Gebühren je Kalenderjahr."""

from __future__ import annotations

from .common import num


def ertraege(transaktionen: list[dict]) -> list[dict]:
    """Dividenden und Zinsen je Monat, nach Steuern."""
    m: dict[str, dict] = {}
    for t in transaktionen:
        key = {"DIVIDEND": "dividends", "INTEREST_PAYMENT": "interest"}.get(t["type"])
        if not key:
            continue
        month = t["date"][:7]
        r = m.setdefault(month, {"month": month, "dividends": 0.0, "interest": 0.0})
        r[key] += num(t["amount"]) + num(t["tax"])
    return [{**r, "total": r["dividends"] + r["interest"]} for _, r in sorted(m.items())]


def jahre(transaktionen: list[dict]) -> list[dict]:
    """Dividenden und Zinsen netto sowie Steuern und Ordergebühren je Kalenderjahr."""
    y: dict[str, dict] = {}
    for t in transaktionen:
        year = t["date"][:4]
        a = y.setdefault(year, {"year": year, "dividends": 0.0, "interest": 0.0, "taxes": 0.0, "fees": 0.0})
        if t["type"] == "DIVIDEND":
            a["dividends"] += num(t["amount"]) + num(t["tax"])
        if t["type"] == "INTEREST_PAYMENT":
            a["interest"] += num(t["amount"]) + num(t["tax"])
        if t["category"] == "TRADING":
            a["fees"] -= num(t["fee"])
        a["taxes"] -= num(t["tax"])
    return [r for _, r in sorted(y.items())]
