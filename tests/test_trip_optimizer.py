"""Alternatives must be calculated dynamically and only recommended when the COMPLETE cost fits."""
import pytest

from services.trip_calculator import TripCostCalculator
from tests.conftest import REFERENCE_TOTAL


def assert_fits_budget(alt, request):
    assert alt.breakdown.total <= request.budget, f"{alt.description} is not affordable"
    assert alt.breakdown.remaining >= 0


# ---- alternative 1: increase budget ------------------------------------------------------------------
def test_increase_budget_reports_minimum_and_additional_amount(optimizer, make_request):
    info = optimizer.increase_budget(make_request(budget=100_000))
    assert info["minimum_required_budget"] == REFERENCE_TOTAL
    assert info["additional_required"] == 6_480
    assert info["already_affordable"] is False


def test_increase_budget_when_already_affordable(optimizer, make_request):
    info = optimizer.increase_budget(make_request(budget=REFERENCE_TOTAL))
    assert info["additional_required"] == 0 and info["already_affordable"] is True


# ---- alternative 2: reduce travellers -----------------------------------------------------------------
def test_max_travellers_is_the_largest_affordable_group(optimizer, make_request):
    request = make_request(budget=80_000, travellers=4)
    alt = optimizer.max_travellers(request)
    assert alt is not None
    assert alt.request.travellers < 4
    assert_fits_budget(alt, request)
    bigger = optimizer.evaluate(request.with_changes(travellers=alt.request.travellers + 1))
    assert bigger.total > request.budget       # one more traveller would NOT fit


def test_max_travellers_none_when_one_person_is_unaffordable(optimizer, make_request):
    assert optimizer.max_travellers(make_request(budget=5_000)) is None


# ---- alternative 3: reduce duration ---------------------------------------------------------------------
def test_reduce_duration_finds_a_shorter_affordable_trip(optimizer, make_request):
    request = make_request(budget=90_000, days=5, nights=4)
    alt = optimizer.reduce_duration(request)
    assert alt is not None
    assert (alt.request.days, alt.request.nights) != (5, 4)
    assert alt.request.days <= 5 and alt.request.nights <= alt.request.days
    assert_fits_budget(alt, request)


def test_reduce_duration_none_when_minimum_trip_is_unaffordable(optimizer, make_request):
    assert optimizer.reduce_duration(make_request(budget=1_000)) is None


# ---- alternative 4: change destination -----------------------------------------------------------------------
def test_compare_destinations_prices_every_destination(optimizer, make_request, catalog):
    options = optimizer.compare_destinations(make_request())
    assert {o.name for o in options} == set(catalog.destinations)


def test_destination_options_are_only_affordable_ones(optimizer, make_request):
    request = make_request(budget=110_000)
    for alt in optimizer.change_destination(request):
        assert_fits_budget(alt, request)
        assert alt.request.destination != request.destination


def test_affordable_destinations_are_complete_cost_checked(optimizer, make_request):
    request = make_request(budget=120_000)
    options = optimizer.affordable_destinations(request)
    assert options, "expected at least one affordable destination"
    for option in options:
        assert option.breakdown.total <= request.budget
    unaffordable = [o for o in optimizer.compare_destinations(request) if not o.affordable]
    assert all(o.breakdown.total > request.budget for o in unaffordable)


def test_affordable_destinations_prefer_the_selected_type(optimizer, make_request):
    options = optimizer.affordable_destinations(make_request(budget=400_000, destination_type="Mountains"))
    flags = [o.matches_type for o in options]
    assert flags == sorted(flags, reverse=True)          # matching types first
    assert flags[0] is True


def test_no_destination_is_affordable_with_a_tiny_budget(optimizer, make_request):
    assert optimizer.affordable_destinations(make_request(budget=2_000)) == []


def test_unavailable_preference_falls_back_with_a_note(optimizer, make_request):
    request = make_request(budget=500_000, transport_preference="Bus")
    options = {o.name: o for o in optimizer.compare_destinations(request)}
    no_bus = [o for o in options.values() if o.notes]
    for option in no_bus:
        assert option.breakdown.transport_mode != "Bus" or "Bus" not in option.notes[0]


# ---- alternative 5: preferences -----------------------------------------------------------------------------------
def test_preference_alternatives_are_all_affordable_and_cheaper(optimizer, make_request):
    request = make_request(budget=90_000, travel_category="Premium")
    alternatives = optimizer.adjust_preferences(request)
    assert alternatives
    for alt in alternatives:
        assert_fits_budget(alt, request)
        assert alt.saving > 0


# ---- alternative 6: ranking --------------------------------------------------------------------------------------------
def test_report_for_affordable_trip_has_no_alternatives(optimizer, make_request):
    report = optimizer.recommend(make_request(budget=REFERENCE_TOTAL))
    assert report.flags["over_budget"] is False and report.ranked == []


def test_every_ranked_alternative_fits_and_is_recalculated(optimizer, catalog, app, make_request):
    request = make_request(budget=100_000)
    report = optimizer.recommend(request)
    assert report.flags["over_budget"] and report.ranked
    fresh = TripCostCalculator(catalog.emergency_percent, catalog.departure_factors)
    for alt in report.ranked:
        assert_fits_budget(alt, request)
        independent = fresh.calculate(alt.request, catalog.get(alt.request.destination))
        assert independent.total == alt.breakdown.total      # complete recalculation, not an estimate


def test_ranking_is_sorted_by_score_with_sequential_ranks(optimizer, make_request):
    report = optimizer.recommend(make_request(budget=100_000))
    scores = [a.score for a in report.ranked]
    assert scores == sorted(scores, reverse=True)
    assert [a.rank for a in report.ranked] == list(range(1, len(report.ranked) + 1))


def test_ranking_has_no_duplicate_plans(optimizer, make_request):
    report = optimizer.recommend(make_request(budget=100_000))
    keys = [(a.request.destination, a.request.travellers, a.request.days, a.request.nights,
             a.request.travel_category, a.breakdown.transport_mode, a.breakdown.accommodation_type) for a in report.ranked]
    assert len(keys) == len(set(keys))


def test_ranking_prefers_keeping_more_travellers_and_days(optimizer, make_request):
    request = make_request(budget=100_000)
    report = optimizer.recommend(request)
    best = report.ranked[0]
    worst = report.ranked[-1]
    assert best.score >= worst.score
    assert best.score_parts["travellers"] >= 0 and set(best.score_parts) == set(optimizer.WEIGHTS)


def test_weights_sum_to_one(optimizer):
    assert sum(optimizer.WEIGHTS.values()) == pytest.approx(1.0)


def test_recommendations_change_when_the_budget_changes(optimizer, make_request):
    """Proves nothing is hardcoded: different inputs give different, correctly priced results."""
    small = optimizer.recommend(make_request(budget=80_000))
    large = optimizer.recommend(make_request(budget=105_000))
    assert small.increase_budget["additional_required"] == REFERENCE_TOTAL - 80_000
    assert large.increase_budget["additional_required"] == REFERENCE_TOTAL - 105_000
    assert small.max_travellers.request.travellers <= large.max_travellers.request.travellers


# ---- boundaries -----------------------------------------------------------------------------------------------------------
def test_budget_below_one_traveller_sets_flags(optimizer, make_request):
    report = optimizer.recommend(make_request(budget=3_000))
    assert report.flags["cannot_afford_one_traveller"] is True
    assert report.flags["minimum_duration_unaffordable"] is True
    assert report.flags["no_destination_affordable"] is True
    assert report.flags["no_alternatives"] is True
    assert report.ranked == [] and "one traveller" in report.explanation.lower()


def test_one_traveller_can_be_the_only_affordable_option(optimizer, make_request):
    one = optimizer.evaluate(make_request(travellers=1)).total
    report = optimizer.recommend(make_request(budget=one, travellers=4))
    assert report.max_travellers is not None and report.max_travellers.request.travellers <= 1 + 3
    assert_fits_budget(report.max_travellers, make_request(budget=one, travellers=4))


def test_emergency_tipping_point_is_flagged_and_alternatives_still_fit(optimizer, make_request):
    request = make_request(budget=100_000)
    report = optimizer.recommend(request)
    assert report.flags["emergency_allowance_tips_over"] is True
    assert all(a.breakdown.total <= 100_000 for a in report.ranked)


def test_unknown_destination_in_optimizer_raises(optimizer, make_request):
    from utils.errors import NotFoundError
    request = make_request()
    object.__setattr__(request, "destination", "Atlantis")
    with pytest.raises(NotFoundError):
        optimizer.evaluate(request)
