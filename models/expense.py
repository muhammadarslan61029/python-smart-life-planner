"""Expense record with validated, encapsulated attributes."""
from __future__ import annotations

from utils.calculations import money
from utils.errors import DataError, ValidationError
from utils.time_utils import timestamp_iso
from utils.validators import (
    parse_expense_amount, validate_category_name, validate_date, validate_expense_id, validate_text,
)


class Expense:
    """A single spending record. Attributes are private; setters validate every change."""

    def __init__(self, expense_id: str, category: str, amount, description: str, date: str,
                 created_at: str | None = None):
        self._expense_id = validate_expense_id(expense_id)
        self._category = validate_category_name(category)
        self._amount = parse_expense_amount(amount)
        self._description = validate_text(description, "Description", required=False, max_length=120)
        self._date = validate_date(date)
        self._created_at = created_at or timestamp_iso()

    # ---- read-only identity --------------------------------------------------------------
    @property
    def expense_id(self) -> str:
        return self._expense_id

    @property
    def created_at(self) -> str:
        return self._created_at

    # ---- validated, editable attributes ----------------------------------------------------
    @property
    def category(self) -> str:
        return self._category

    @category.setter
    def category(self, value: str) -> None:
        self._category = validate_category_name(value)

    @property
    def amount(self):
        return self._amount

    @amount.setter
    def amount(self, value) -> None:
        self._amount = parse_expense_amount(value)

    @property
    def description(self) -> str:
        return self._description

    @description.setter
    def description(self, value: str) -> None:
        self._description = validate_text(value, "Description", required=False, max_length=120)

    @property
    def date(self) -> str:
        return self._date

    @date.setter
    def date(self, value: str) -> None:
        self._date = validate_date(value)

    # ---- serialisation ----------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {"expense_id": self._expense_id, "category": self._category, "amount": money(self._amount),
                "description": self._description, "date": self._date, "created_at": self._created_at}

    @classmethod
    def from_dict(cls, raw) -> "Expense":
        if not isinstance(raw, dict):
            raise DataError("Saved expense must be an object.")
        try:
            return cls(raw["expense_id"], raw["category"], raw["amount"], raw.get("description", ""),
                       raw["date"], raw.get("created_at"))
        except KeyError as exc:
            raise DataError(f"Saved expense is missing {exc}.") from None
        except ValidationError as exc:
            raise DataError(f"Saved expense is invalid: {exc}") from exc

    def __repr__(self) -> str:
        return f"Expense({self._expense_id!r}, {self._category!r}, {self._amount})"
