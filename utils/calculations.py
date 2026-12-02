"""Reusable, side-effect-free calculation functions.

All trip cost formulas live here so the calculator, optimizer, tests and PDF
layer all use exactly the same arithmetic. PKR amounts are whole rupees;
rounding is always "round half up" or "round up" (never banker's rounding).
"""
from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal


def calculate_transportation(cost_per_person: int, travellers: int) -> int:
    """Transportation = cost per person x travellers."""
    return cost_per_person * travellers


def calculate_required_rooms(travellers: int, room_capacity: int) -> int:
    """Required rooms = ceiling(travellers / room capacity)."""
    if travellers < 1 or room_capacity < 1:
        raise ValueError("travellers and room_capacity must be at least 1")
    return -(-travellers // room_capacity)


def calculate_accommodation(room_cost: int, rooms: int, nights: int) -> int:
    """Accommodation = room cost x rooms x nights (always 0 for a zero-night trip)."""
    if nights <= 0:
        return 0
    return room_cost * rooms * nights


def calculate_food(cost_per_person_day: int, travellers: int, days: int) -> int:
    """Food = food cost per person/day x travellers x days."""
    return cost_per_person_day * travellers * days


def calculate_activities(cost_per_person: int, travellers: int) -> int:
    return cost_per_person * travellers


def calculate_miscellaneous(cost_per_person_day: int, travellers: int, days: int) -> int:
    return cost_per_person_day * travellers * days


def calculate_emergency_allowance(subtotal: int, percent: float) -> int:
    """Emergency allowance = subtotal x percent / 100, rounded UP to a whole rupee."""
    if subtotal < 0 or percent < 0:
        raise ValueError("subtotal and percent must not be negative")
    amount = Decimal(subtotal) * Decimal(str(percent)) / Decimal(100)
    return int(amount.to_integral_value(rounding=ROUND_CEILING))


def calculate_cost_per_person(total: int, travellers: int) -> float:
    if travellers < 1:
        raise ValueError("travellers must be at least 1")
    return round(total / travellers, 2)


def scale_cost(base: int, factor: float) -> int:
    """Scale a base cost by a departure-city factor, rounding half up."""
    value = Decimal(base) * Decimal(str(factor))
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def money(value: float) -> int | float:
    """Round to 2 decimals and return an int when the amount is whole."""
    rounded = round(float(value), 2)
    return int(rounded) if rounded == int(rounded) else rounded


def percentage(part: float, whole: float, digits: int = 2) -> float:
    """``part`` as a percentage of ``whole`` (0.0 when ``whole`` is zero)."""
    if not whole:
        return 0.0
    return round(part / whole * 100, digits)


def format_pkr(amount: float) -> str:
    """Format money for display: ``PKR 12,500`` or ``PKR 1,234.50``; negatives as ``-PKR 500``."""
    value = money(amount)
    sign = "-" if value < 0 else ""
    value = abs(value)
    if isinstance(value, int):
        return f"{sign}PKR {value:,}"
    return f"{sign}PKR {value:,.2f}"
