"""Trip cost formulas. Expected values are worked out by hand from data/destinations.json."""
import pytest

from tests.conftest import REFERENCE_TOTAL
from utils import calculations as calc
from utils.errors import ValidationError


# ---- pure formulas -----------------------------------------------------------------------------
def test_transportation_is_cost_per_person_times_travellers():
    assert calc.calculate_transportation(5500, 4) == 22_000


@pytest.mark.parametrize("travellers, capacity, rooms", [(1, 4, 1), (4, 4, 1), (5, 4, 2), (8, 4, 2), (9, 4, 3),
                                                         (7, 3, 3), (50, 2, 25), (1, 1, 1)])
def test_required_rooms_uses_ceiling(travellers, capacity, rooms):
    assert calc.calculate_required_rooms(travellers, capacity) == rooms


@pytest.mark.parametrize("travellers, capacity", [(0, 4), (4, 0), (-1, 4)])
def test_required_rooms_rejects_invalid_numbers(travellers, capacity):
    with pytest.raises(ValueError):
        calc.calculate_required_rooms(travellers, capacity)


def test_accommodation_formula():
    assert calc.calculate_accommodation(11_000, 2, 3) == 66_000


def test_zero_nights_always_means_zero_accommodation():
    assert calc.calculate_accommodation(11_000, 5, 0) == 0


def test_food_formula():
    assert calc.calculate_food(3000, 4, 3) == 36_000


@pytest.mark.parametrize("subtotal, percent, expected", [(96_800, 10, 9_680), (100, 10, 10), (101, 10, 11),
                                                         (1, 10, 1), (0, 10, 0), (1000, 0, 0), (999, 7.5, 75)])
def test_emergency_allowance_is_rounded_up(subtotal, percent, expected):
    assert calc.calculate_emergency_allowance(subtotal, percent) == expected


def test_cost_per_person_and_guards():
    assert calc.calculate_cost_per_person(106_480, 4) == 26_620
    assert calc.calculate_cost_per_person(100, 3) == 33.33
    with pytest.raises(ValueError):
        calc.calculate_cost_per_person(100, 0)


@pytest.mark.parametrize("amount, text", [(12500, "PKR 12,500"), (0, "PKR 0"), (1234.5, "PKR 1,234.50"), (-500, "-PKR 500")])
def test_pkr_formatting(amount, text):
    assert calc.format_pkr(amount) == text


def test_percentage_handles_zero_whole():
    assert calc.percentage(50, 200) == 25.0
    assert calc.percentage(5, 0) == 0.0


# ---- complete breakdowns ------------------------------------------------------------------------------
def test_reference_trip_breakdown(make_request, catalog, calculator):
    b = calculator.calculate(make_request(), catalog.get("Murree"))
    assert (b.transportation, b.accommodation, b.food, b.activities, b.miscellaneous) == (22_000, 22_000, 36_000, 12_000, 4_800)
    assert b.rooms == 1
    assert b.subtotal == 96_800
    assert b.emergency_allowance == 9_680
    assert b.total == REFERENCE_TOTAL
    assert b.cost_per_person == 26_620


def test_multiple_rooms_are_required_when_capacity_is_exceeded(make_request, catalog, calculator):
    b = calculator.calculate(make_request(travellers=5), catalog.get("Murree"))
    assert b.rooms == 2
    assert b.accommodation == 44_000          # 11000 x 2 rooms x 2 nights
    assert b.total == 151_250
    assert any("2 rooms" in note for note in b.notes)


def test_zero_night_trip_has_no_accommodation(make_request, catalog, calculator):
    b = calculator.calculate(make_request(days=1, nights=0), catalog.get("Murree"))
    assert b.accommodation == 0 and b.rooms == 0
    assert b.total == 52_360                  # 22000 + 0 + 12000 + 12000 + 1600 = 47600, +10%
    assert any("Zero-night" in note for note in b.notes)


def test_days_and_nights_are_charged_separately(make_request, catalog, calculator):
    # same days, different nights: only accommodation changes
    two = calculator.calculate(make_request(days=4, nights=2), catalog.get("Murree"))
    three = calculator.calculate(make_request(days=4, nights=3), catalog.get("Murree"))
    assert three.accommodation - two.accommodation == 11_000
    assert three.food == two.food


@pytest.mark.parametrize("category, expected_total", [("Budget", None), ("Standard", REFERENCE_TOTAL), ("Premium", None)])
def test_travel_category_changes_cost_in_order(make_request, catalog, calculator, category, expected_total):
    total = calculator.calculate(make_request(travel_category=category), catalog.get("Murree")).total
    if expected_total:
        assert total == expected_total
    budget = calculator.calculate(make_request(travel_category="Budget"), catalog.get("Murree")).total
    premium = calculator.calculate(make_request(travel_category="Premium"), catalog.get("Murree")).total
    assert budget < REFERENCE_TOTAL < premium


def test_chosen_transport_and_stay_override_auto(make_request, catalog, calculator):
    b = calculator.calculate(make_request(transport_preference="Bus", accommodation_preference="Guest House"), catalog.get("Murree"))
    assert b.transport_mode == "Bus" and b.accommodation_type == "Guest House"
    assert b.transportation == 12_000         # 4 x 3000
    assert b.accommodation == 12_000          # 6000 x 1 x 2


def test_departure_city_factor_scales_transport(make_request, catalog, calculator):
    lahore = calculator.calculate(make_request(), catalog.get("Murree")).transportation
    islamabad = calculator.calculate(make_request(departure_city="Islamabad"), catalog.get("Murree")).transportation
    assert lahore == 22_000
    assert islamabad == 15_400                # 5500 x 0.7 x 4


def test_departure_equal_to_destination_uses_local_transport(make_request, catalog, calculator):
    b = calculator.calculate(make_request(destination="Lahore", departure_city="Lahore"), catalog.get("Lahore"))
    assert b.transportation == catalog.get("Lahore").local_transport_cost * 4
    assert any("local transport" in n for n in b.notes)


def test_unsupported_departure_city_is_rejected(planner, trip_values):
    with pytest.raises(ValidationError, match="Unsupported departure city"):
        planner.build_request(**trip_values(departure_city="Atlantis"))


def test_remaining_and_shortage_are_consistent(make_request, catalog, calculator):
    rich = calculator.calculate(make_request(budget=REFERENCE_TOTAL + 500), catalog.get("Murree"))
    poor = calculator.calculate(make_request(budget=REFERENCE_TOTAL - 500), catalog.get("Murree"))
    assert (rich.remaining, rich.shortage) == (500, 0)
    assert (poor.remaining, poor.shortage) == (-500, 500)


def test_breakdown_lines_always_add_up(make_request, catalog, calculator):
    for name in catalog.destinations:
        b = calculator.calculate(make_request(destination=name), catalog.get(name))
        assert b.transportation + b.accommodation + b.food + b.activities + b.miscellaneous == b.subtotal
        assert b.subtotal + b.emergency_allowance == b.total
        b.verify()


def test_calculation_is_deterministic(make_request, catalog, calculator):
    first = calculator.calculate(make_request(), catalog.get("Murree"))
    second = calculator.calculate(make_request(), catalog.get("Murree"))
    assert first == second
