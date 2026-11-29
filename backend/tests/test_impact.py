import pytest

from app.schemas import BusinessSummary
from engine.cusum import extract_flags, run_cusum
from engine.impact import portfolio


def summary(i):
    return BusinessSummary(
        id=i, name=i, city="Lagos", sector="retail", is_synthetic=True,
        generator_kva=40, headline="", state="clean",
    )


def test_portfolio_sums_unexplained_flags(supermarket_weeks):
    weeks = run_cusum(supermarket_weeks, 4.3, 0.215)
    flags = extract_flags(weeks, 4.3, 1750, [], [], "retail with cooling")
    explained = [
        f.model_copy(update={"load_check": f.load_check.model_copy(update={"explained_by_load": True})})
        for f in flags
    ]
    p = portfolio([(summary("a"), flags), (summary("b"), []), (summary("c"), explained)])
    assert len(p["businesses"]) == 3
    assert p["litres_identified"] == pytest.approx(flags[0].litres)
    assert p["naira_identified"] == pytest.approx(flags[0].naira)
    assert p["co2_kg_identified"] == pytest.approx(flags[0].litres * 2.68)
