"""Input validation. Every function either returns a clean, typed value or
raises :class:`utils.errors.ValidationError` with a user-friendly message."""
from __future__ import annotations

import math
import re
from datetime import datetime

from utils.errors import ValidationError

MAX_TRAVELLERS = 50
MAX_DAYS = 30
MAX_BUDGET = 1_000_000_000  # PKR 1 billion sanity limit

TRAVEL_CATEGORIES = ("Budget", "Standard", "Premium")
DESTINATION_TYPES = ("Mountains", "Historical Places", "Lakes & Nature", "Any")
BUDGET_TYPES = ("Home & Kitchen", "Personal Finance")

_BUDGET_TYPE_ALIASES = {
    "homekitchen": "Home & Kitchen",
    "homeandkitchen": "Home & Kitchen",
    "home": "Home & Kitchen",
    "household": "Home & Kitchen",
    "personalfinance": "Personal Finance",
    "personal": "Personal Finance",
}

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
_GITHUB_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_CATEGORY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 &'\-/.,()]*$")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")


def parse_number(value, field: str = "Value") -> float:
    """Convert user input to a finite float. Rejects empty, boolean and non-numeric text."""
    if value is None or isinstance(value, bool):
        raise ValidationError(f"{field} is required and must be a number.")
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace(",", "")
        if text.lower().startswith("pkr"):
            text = text[3:].strip()
        if not text:
            raise ValidationError(f"{field} cannot be empty.")
        try:
            number = float(text)
        except ValueError:
            raise ValidationError(f"{field} must be a number (got '{value}').") from None
    if math.isnan(number) or math.isinf(number):
        raise ValidationError(f"{field} must be a finite number.")
    return number


def parse_money(value, field: str = "Amount", *, allow_zero: bool = False,
                maximum: float = MAX_BUDGET):
    """Validated PKR amount: int for whole rupees, otherwise float with 2 decimals."""
    number = parse_number(value, field)
    if number < 0:
        raise ValidationError(f"{field} cannot be negative.")
    if number == 0 and not allow_zero:
        raise ValidationError(f"{field} must be greater than zero.")
    if number > maximum:
        raise ValidationError(f"{field} cannot exceed PKR {maximum:,.0f}.")
    rounded = round(number, 2)
    return int(rounded) if rounded == int(rounded) else rounded


def parse_integer(value, field: str, minimum: int, maximum: int) -> int:
    number = parse_number(value, field)
    if number != int(number):
        raise ValidationError(f"{field} must be a whole number.")
    number = int(number)
    if number < minimum:
        raise ValidationError(f"{field} must be at least {minimum}.")
    if number > maximum:
        raise ValidationError(f"{field} cannot be more than {maximum}.")
    return number


def parse_budget(value):
    return parse_money(value, "Budget")


def parse_travellers(value) -> int:
    return parse_integer(value, "Number of travellers", 1, MAX_TRAVELLERS)


def parse_days(value) -> int:
    return parse_integer(value, "Number of days", 1, MAX_DAYS)


def parse_nights(value, days: int | None = None) -> int:
    nights = parse_integer(value, "Number of nights", 0, MAX_DAYS)
    if days is not None and nights > days:
        raise ValidationError(f"Nights ({nights}) cannot be greater than days ({days}).")
    return nights


def validate_days_nights(days: int, nights: int) -> tuple[int, int]:
    days = parse_days(days)
    return days, parse_nights(nights, days)


def parse_expense_amount(value):
    return parse_money(value, "Expense amount")


def parse_planned_amount(value):
    return parse_money(value, "Planned amount", allow_zero=True)


def normalize_choice(value, options, field: str) -> str:
    """Case-insensitive match against ``options``; returns the canonical spelling."""
    if value is None or not str(value).strip():
        raise ValidationError(f"{field} is required.")
    wanted = str(value).strip().lower()
    for option in options:
        if option.lower() == wanted:
            return option
    raise ValidationError(f"Invalid {field.lower()} '{value}'. Choose one of: {', '.join(options)}.")


def validate_travel_category(value) -> str:
    return normalize_choice(value, TRAVEL_CATEGORIES, "Travel category")


def validate_destination_type(value) -> str:
    return normalize_choice(value, DESTINATION_TYPES, "Destination type")


def validate_budget_type(value) -> str:
    if value is None or not str(value).strip():
        raise ValidationError("Budget type is required.")
    key = re.sub(r"[^a-z]", "", str(value).lower())
    if key in _BUDGET_TYPE_ALIASES:
        return _BUDGET_TYPE_ALIASES[key]
    raise ValidationError(f"Invalid budget type '{value}'. Choose one of: {', '.join(BUDGET_TYPES)}.")


def validate_month(value) -> str:
    text = str(value).strip() if value is not None else ""
    if not _MONTH_RE.match(text):
        raise ValidationError("Budget month must use the format YYYY-MM (for example 2026-11).")
    return text


def validate_date(value) -> str:
    text = str(value).strip() if value is not None else ""
    try:
        return datetime.strptime(text, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValidationError("Date must be a real calendar date in the format YYYY-MM-DD.") from None


def validate_email(value) -> str:
    text = str(value).strip() if value is not None else ""
    if not text or not _EMAIL_RE.match(text):
        raise ValidationError(f"'{text}' is not a valid email address.")
    return text


def validate_github_username(value) -> str:
    text = str(value).strip() if value is not None else ""
    if not _GITHUB_RE.match(text):
        raise ValidationError(f"'{text}' is not a valid GitHub username.")
    return text


def validate_category_name(value) -> str:
    """Normalise whitespace and reject empty, numeric-only or oddly-formed names."""
    if value is None:
        raise ValidationError("Category name is required.")
    name = " ".join(str(value).split())
    if not name:
        raise ValidationError("Category name cannot be empty.")
    if len(name) > 30:
        raise ValidationError("Category name cannot be longer than 30 characters.")
    if not _CATEGORY_RE.match(name) or name.replace(" ", "").isdigit():
        raise ValidationError(
            "Category name must start with a letter or digit, contain letters, "
            "and use only letters, digits, spaces and & ' - / . , ( )."
        )
    return name


def validate_expense_id(value) -> str:
    text = str(value).strip() if value is not None else ""
    if not text:
        raise ValidationError("Expense ID is required.")
    if not _ID_RE.match(text):
        raise ValidationError("Expense ID may use letters, digits, '-' and '_' (max 20 characters).")
    return text


def validate_text(value, field: str, *, required: bool = True, max_length: int = 120) -> str:
    text = " ".join(str(value).split()) if value is not None else ""
    if required and not text:
        raise ValidationError(f"{field} is required.")
    if len(text) > max_length:
        raise ValidationError(f"{field} cannot be longer than {max_length} characters.")
    return text


def parse_menu_choice(value, valid: range | list | tuple) -> int:
    """Parse a numbered menu choice; invalid input raises ValidationError."""
    try:
        choice = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError("Please enter a number from the menu.") from None
    if choice not in valid:
        low, high = min(valid), max(valid)
        raise ValidationError(f"Invalid option {choice}. Choose a number from {low} to {high}.")
    return choice
