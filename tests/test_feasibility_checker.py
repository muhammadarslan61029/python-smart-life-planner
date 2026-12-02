"""Within / Exactly / Over budget classification, including the PKR 1 boundaries."""
import pytest

from models.trip import EXACT_BUDGET, OVER_BUDGET, WITHIN_BUDGET
from tests.conftest import REFERENCE_TOTAL


@pytest.mark.parametrize("budget, status", [
    (REFERENCE_TOTAL + 1, WITHIN_BUDGET),     # PKR 1 above the estimate
    (REFERENCE_TOTAL, EXACT_BUDGET),          # exactly equal
    (REFERENCE_TOTAL - 1, OVER_BUDGET),       # PKR 1 below the estimate
    (REFERENCE_TOTAL * 10, WITHIN_BUDGET),
    (1, OVER_BUDGET),
])
def test_trip_status_at_budget_boundaries(optimizer, make_request, budget, status):
    breakdown = optimizer.evaluate(make_request(budget=budget))
    assert breakdown.total == REFERENCE_TOTAL
    assert breakdown.status == status


@pytest.mark.parametrize("total, budget, status", [(10, 11, WITHIN_BUDGET), (10, 10, EXACT_BUDGET), (11, 10, OVER_BUDGET)])
def test_classify_directly(checker, total, budget, status):
    assert checker.classify(total, budget) == status


def test_exactly_on_budget_is_affordable_with_zero_left(optimizer, checker, make_request):
    b = optimizer.evaluate(make_request(budget=REFERENCE_TOTAL))
    assert checker.is_affordable(b)
    assert b.remaining == 0 and b.shortage == 0


def test_one_rupee_over_is_not_affordable_and_shortage_is_one(optimizer, checker, make_request):
    b = optimizer.evaluate(make_request(budget=REFERENCE_TOTAL - 1))
    assert not checker.is_affordable(b)
    assert b.shortage == 1 and b.remaining == -1


def test_emergency_allowance_can_make_an_affordable_trip_unaffordable(optimizer, checker, make_request):
    # subtotal is 96,800; with the 9,680 allowance the total is 106,480.
    b = optimizer.evaluate(make_request(budget=100_000))
    assert b.subtotal <= b.budget < b.total
    assert b.status == OVER_BUDGET
    assert checker.emergency_tips_over(b)
    assert "emergency allowance" in checker.explain(b).lower()


def test_emergency_does_not_tip_over_when_subtotal_alone_is_too_high(optimizer, checker, make_request):
    b = optimizer.evaluate(make_request(budget=50_000))
    assert not checker.emergency_tips_over(b)


def test_over_budget_explanation_names_shortage_and_cost_drivers(optimizer, checker, make_request):
    b = optimizer.evaluate(make_request(budget=60_000))
    text = checker.explain(b)
    assert "PKR 46,480" in text               # 106,480 - 60,000
    assert "biggest cost drivers" in text and "Food" in text


def test_within_and_exact_explanations(optimizer, checker, make_request):
    within = checker.explain(optimizer.evaluate(make_request(budget=REFERENCE_TOTAL + 1_000)))
    exact = checker.explain(optimizer.evaluate(make_request(budget=REFERENCE_TOTAL)))
    assert "PKR 1,000 spare" in within
    assert "equals your budget exactly" in exact


def test_assess_sets_status_on_breakdown(calculator, catalog, make_request, checker):
    b = calculator.calculate(make_request(budget=1), catalog.get("Murree"))
    assert b.status == ""
    assert checker.assess(b).status == OVER_BUDGET
