"""TripPlanner: validation, draft/confirm/cancel lifecycle, dynamic modification and persistence."""
import json

import pytest

from models.trip import EXACT_BUDGET, OVER_BUDGET, WITHIN_BUDGET
from services.smart_life_planner import SmartLifePlanner
from tests.conftest import REFERENCE_TOTAL
from utils.errors import NotFoundError, ValidationError


# ---- validation ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("field, value", [
    ("budget", ""), ("budget", "abc"), ("budget", 0), ("budget", -100),
    ("travellers", 0), ("travellers", -2), ("travellers", "many"), ("travellers", 51),
    ("days", 0), ("days", -1), ("days", "x"), ("days", 31),
    ("nights", -1), ("nights", "x"), ("nights", 4),            # 4 nights > 3 days
    ("travel_category", "Luxury"), ("destination_type", "Beach"),
    ("departure_city", ""), ("departure_city", "Atlantis"),
])
def test_invalid_trip_inputs_are_rejected(planner, trip_values, field, value):
    with pytest.raises(ValidationError):
        planner.build_request(**trip_values(**{field: value}))


def test_unknown_destination_is_rejected_with_helpful_message(planner, trip_values):
    with pytest.raises(NotFoundError, match="Available destinations"):
        planner.build_request(**trip_values(destination="Atlantis"))


def test_unavailable_transport_preference_is_rejected(planner, trip_values):
    with pytest.raises(ValidationError, match="not available"):
        planner.build_request(**trip_values(transport_preference="Submarine"))


def test_missing_required_field_is_rejected(planner):
    with pytest.raises(ValidationError, match="Missing required"):
        planner.build_request(budget=1000, travellers=1)


def test_destination_and_city_names_are_case_insensitive(planner, trip_values):
    request = planner.build_request(**trip_values(destination="  murree ", departure_city="lahore"))
    assert request.destination == "Murree" and request.departure_city == "Lahore"


@pytest.mark.parametrize("travellers", [1, 50])
def test_traveller_limits_are_accepted(planner, trip_values, travellers):
    plan = planner.start_plan(**trip_values(travellers=travellers))
    assert plan.breakdown.travellers == travellers


def test_maximum_trip_duration_is_supported(planner, trip_values):
    plan = planner.start_plan(**trip_values(days=30, nights=29))
    assert len(plan.itinerary) == 30


# ---- feasibility through the planner ----------------------------------------------------------------------
@pytest.mark.parametrize("budget, status", [(REFERENCE_TOTAL - 1, OVER_BUDGET), (REFERENCE_TOTAL, EXACT_BUDGET), (REFERENCE_TOTAL + 1, WITHIN_BUDGET)])
def test_plan_status_at_the_one_rupee_boundaries(planner, trip_values, budget, status):
    assert planner.start_plan(**trip_values(budget=budget)).status == status


def test_zero_night_trip_plan(planner, trip_values):
    plan = planner.start_plan(**trip_values(days=1, nights=0))
    assert plan.breakdown.accommodation == 0 and plan.breakdown.nights == 0
    assert len(plan.itinerary) == 1 and plan.itinerary[0].accommodation == "No overnight stay"


def test_recommend_destinations_returns_only_affordable_ones(planner, trip_values):
    options = planner.recommend_destinations(**trip_values(budget=120_000))
    assert options and all(o.breakdown.total <= 120_000 for o in options)


def test_recommend_destinations_no_match(planner, trip_values):
    assert planner.recommend_destinations(**trip_values(budget=1_500)) == []


# ---- draft / confirm / cancel ---------------------------------------------------------------------------------
def test_new_plan_is_a_draft_and_not_saved_until_confirmed(planner, trip_values, dirs):
    planner.start_plan(**trip_values())
    assert planner.has_pending_changes and planner.confirmed_plan is None
    assert json.loads((dirs["data"] / "trips.json").read_text())["trips"] == []


def test_confirm_saves_the_plan_to_disk(planner, trip_values, dirs):
    planner.start_plan(**trip_values())
    plan = planner.confirm()
    saved = json.loads((dirs["data"] / "trips.json").read_text())["trips"]
    assert plan.confirmed and plan.confirmed_at
    assert [t["plan_id"] for t in saved] == [plan.plan_id]
    assert saved[0]["breakdown"]["total"] == REFERENCE_TOTAL
    assert not planner.has_pending_changes


def test_confirm_without_a_draft_is_rejected(planner):
    with pytest.raises(ValidationError):
        planner.confirm()


def test_cancelled_change_keeps_the_previous_confirmed_plan(planner, trip_values, dirs):
    planner.start_plan(**trip_values())
    original = planner.confirm()
    planner.modify(travellers=9, destination="Hunza")
    assert planner.draft_plan.request.destination == "Hunza"
    planner.cancel()
    assert planner.draft_plan is None
    assert planner.confirmed_plan is original
    assert planner.confirmed_plan.request.destination == "Murree"
    assert planner.confirmed_plan.breakdown.total == REFERENCE_TOTAL
    saved = json.loads((dirs["data"] / "trips.json").read_text())["trips"]
    assert saved[0]["request"]["destination"] == "Murree"


def test_exiting_without_confirming_discards_the_draft(planner, trip_values, dirs):
    planner.start_plan(**trip_values())
    original = planner.confirm()
    planner.modify(budget=999_999)
    assert planner.discard_unconfirmed() is True
    assert planner.confirmed_plan is original and planner.confirmed_plan.request.budget == 200_000
    assert planner.discard_unconfirmed() is False


def test_unconfirmed_changes_are_not_persisted_across_restart(planner, trip_values, dirs):
    planner.start_plan(**trip_values())
    planner.confirm()
    planner.modify(travellers=2)                      # never confirmed
    reloaded = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"]).planner
    assert [p.request.travellers for p in reloaded.saved_plans()] == [4]


def test_confirmed_change_replaces_plan_and_bumps_revision(planner, trip_values):
    planner.start_plan(**trip_values())
    first = planner.confirm()
    planner.modify(travellers=2)
    second = planner.confirm()
    assert second.plan_id == first.plan_id and second.revision == 2
    assert second.request.travellers == 2 and len(planner.saved_plans()) == 1


# ---- dynamic modification ------------------------------------------------------------------------------------------
@pytest.fixture
def confirmed(planner, trip_values):
    planner.start_plan(**trip_values())
    return planner.confirm()


def test_changing_travellers_recalculates_transport_rooms_food_and_total(planner, confirmed):
    plan = planner.modify(travellers=5)
    b = plan.breakdown
    assert b.transportation == 27_500 and b.rooms == 2 and b.accommodation == 44_000
    assert b.food == 45_000 and b.total == 151_250


def test_changing_days_changes_food_and_misc_not_transport(planner, confirmed):
    b = planner.modify(days=4, nights=2).breakdown
    assert b.food == 48_000 and b.miscellaneous == 6_400 and b.transportation == 22_000


def test_changing_nights_changes_only_accommodation(planner, confirmed):
    b = planner.modify(nights=1).breakdown
    assert b.accommodation == 11_000 and b.food == 36_000


def test_changing_to_zero_nights(planner, confirmed):
    assert planner.modify(nights=0).breakdown.accommodation == 0


def test_changing_budget_updates_status_and_remaining(planner, confirmed):
    plan = planner.modify(budget=REFERENCE_TOTAL)
    assert plan.status == EXACT_BUDGET and plan.breakdown.remaining == 0
    assert planner.modify(budget=REFERENCE_TOTAL - 1).status == OVER_BUDGET


def test_repeated_budget_changes_always_use_latest_value(planner, confirmed):
    for budget in (50_000, 500_000, REFERENCE_TOTAL, 10):
        plan = planner.modify(budget=budget)
        assert plan.breakdown.budget == budget
        assert plan.breakdown.total == REFERENCE_TOTAL


def test_changing_destination_reprices_everything(planner, confirmed):
    b = planner.modify(destination="Hunza").breakdown
    assert b.destination == "Hunza" and b.total != REFERENCE_TOTAL
    assert planner.draft_plan.itinerary[0].title.endswith("Hunza")


def test_destination_change_after_recommendations(planner, confirmed):
    report = planner.recommend(confirmed.request.with_changes(budget=100_000))
    pick = report.ranked[0]
    plan = planner.modify(**pick.request.to_dict())
    assert plan.breakdown.total == pick.breakdown.total <= 100_000


def test_changing_category_transport_and_stay(planner, confirmed):
    b = planner.modify(travel_category="Premium", transport_preference="Private Car", accommodation_preference="Premium Hotel").breakdown
    assert b.transport_mode == "Private Car" and b.accommodation_type == "Premium Hotel"
    assert b.accommodation == 52_000                 # 26000 x 1 room x 2 nights


def test_multiple_parameters_change_together(planner, confirmed):
    plan = planner.modify(travellers=6, days=2, nights=1, budget=80_000, travel_category="Budget")
    r, b = plan.request, plan.breakdown
    assert (r.travellers, r.days, r.nights, r.budget, r.travel_category) == (6, 2, 1, 80_000, "Budget")
    assert b.rooms == 2 and len(plan.itinerary) == 2
    assert b.total == b.subtotal + b.emergency_allowance


def test_invalid_modification_is_rejected_and_leaves_state_unchanged(planner, confirmed):
    with pytest.raises(ValidationError):
        planner.modify(nights=10)                    # more nights than the 3 days
    assert planner.draft_plan is None and planner.confirmed_plan is confirmed


def test_modify_without_plan_or_changes_is_rejected(planner):
    with pytest.raises(ValidationError, match="no trip to modify"):
        planner.modify(budget=5)


def test_modify_with_no_changes_is_rejected(planner, confirmed):
    with pytest.raises(ValidationError, match="No changes"):
        planner.modify()


def test_modifying_a_draft_builds_on_the_draft(planner, confirmed):
    planner.modify(travellers=2)
    plan = planner.modify(days=2, nights=1)
    assert plan.request.travellers == 2 and plan.request.days == 2


def test_review_lists_changed_fields_and_cost_differences(planner, confirmed):
    planner.modify(travellers=5)
    review = planner.review_changes()
    assert [c.field for c in review.changes] == ["travellers"]
    assert (review.old_total, review.new_total, review.difference) == (REFERENCE_TOTAL, 151_250, 151_250 - REFERENCE_TOTAL)
    assert dict((l, n) for l, o, n in review.cost_lines)["Total"] == 151_250
    assert review.old_status == WITHIN_BUDGET


def test_review_without_pending_changes_is_rejected(planner):
    with pytest.raises(ValidationError):
        planner.review_changes()


# ---- itinerary ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("days, nights", [(1, 0), (2, 1), (3, 2), (5, 4), (7, 0), (10, 9)])
def test_itinerary_has_exactly_one_entry_per_day(planner, trip_values, days, nights):
    plan = planner.start_plan(**trip_values(days=days, nights=nights))
    assert [d.day for d in plan.itinerary] == list(range(1, days + 1))
    stays = sum(1 for d in plan.itinerary if d.accommodation.startswith("Night"))
    assert stays == nights


def test_itinerary_covers_departure_sightseeing_and_return(planner, trip_values):
    text = " ".join(a for d in planner.start_plan(**trip_values(days=3, nights=2)).itinerary for a in d.activities).lower()
    assert "depart" in text and "sightseeing" in text and "return journey" in text and "check in" in text


# ---- saved trips and corrupted data --------------------------------------------------------------------------
def test_saved_trips_load_on_start(planner, trip_values, dirs):
    planner.start_plan(**trip_values())
    plan = planner.confirm()
    reloaded = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"]).planner
    assert reloaded.saved_plans()[0].plan_id == plan.plan_id
    assert reloaded.saved_plans()[0].breakdown.total == REFERENCE_TOTAL


def test_select_and_delete_saved_trip(planner, confirmed):
    assert planner.select_saved(confirmed.plan_id) is confirmed
    planner.delete_saved(confirmed.plan_id)
    assert planner.saved_plans() == [] and planner.confirmed_plan is None
    with pytest.raises(NotFoundError):
        planner.select_saved("TRIP-NOPE")
    with pytest.raises(NotFoundError):
        planner.delete_saved("TRIP-NOPE")


@pytest.mark.parametrize("mutate", [
    lambda t: t["breakdown"].update(total=1),                    # totals no longer add up
    lambda t: t.pop("request"),
    lambda t: t["request"].update(destination="Atlantis"),
    lambda t: t["request"].update(travellers=-3),
    lambda t: t["itinerary"].pop(),                              # itinerary shorter than days
    lambda t: t.update(plan_id=""),
])
def test_corrupted_saved_trip_is_skipped_with_a_warning(planner, trip_values, dirs, mutate):
    planner.start_plan(**trip_values())
    planner.confirm()
    path = dirs["data"] / "trips.json"
    data = json.loads(path.read_text())
    mutate(data["trips"][0])
    path.write_text(json.dumps(data))
    reloaded = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    assert reloaded.planner.saved_plans() == []
    assert reloaded.planner.load_warnings and any("skipped" in w for w in reloaded.warnings)


def test_duplicate_saved_trip_ids_are_ignored(planner, trip_values, dirs):
    planner.start_plan(**trip_values())
    planner.confirm()
    path = dirs["data"] / "trips.json"
    data = json.loads(path.read_text())
    data["trips"].append(data["trips"][0])
    path.write_text(json.dumps(data))
    reloaded = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    assert len(reloaded.planner.saved_plans()) == 1 and any("duplicate" in w for w in reloaded.planner.load_warnings)


def test_missing_destination_data_disables_planning_safely(dirs):
    (dirs["data"] / "destinations.json").write_text("{ not json")
    app = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    assert app.catalog.destinations == {} and app.warnings
    with pytest.raises(ValidationError, match="No destination data"):
        app.planner.build_request(budget=1000, travellers=1, destination="Murree", departure_city="Lahore", days=1, nights=0)


def test_planner_and_budget_manager_share_one_activity_history(app, trip_values):
    """Regression: an empty ActivityLog is falsy (it defines __len__), which once gave each service its own log."""
    assert app.planner.activity_log is app.activity_log and app.budgets.activity_log is app.activity_log
    app.planner.start_plan(**trip_values())
    app.budgets.create_budget("2026-11", "Home & Kitchen", 1000)
    areas = {r.area for r in app.activity_log.recent(10)}
    assert {"Trip", "Budget", "System"} <= areas
