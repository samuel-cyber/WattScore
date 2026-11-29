"""Portfolio impact: fuel, money and CO2 identified across businesses."""

from __future__ import annotations

from typing import TypedDict

from app.schemas import BusinessSummary, Flag

from engine.constants import CO2_KG_PER_LITRE


class PortfolioResult(TypedDict):
    businesses: list[BusinessSummary]
    litres_identified: float
    naira_identified: float
    co2_kg_identified: float


def portfolio(businesses: list[tuple[BusinessSummary, list[Flag]]]) -> PortfolioResult:
    """Sum unaccounted litres, naira and CO2 (2.68 kg/L) over flags not explained by load."""
    litres = naira = 0.0
    for _, flags in businesses:
        for f in flags:
            if not f.load_check.explained_by_load:
                litres += f.litres
                naira += f.naira
    return {
        "businesses": [b for b, _ in businesses],
        "litres_identified": litres,
        "naira_identified": naira,
        "co2_kg_identified": litres * CO2_KG_PER_LITRE,
    }
