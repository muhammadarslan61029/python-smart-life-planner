"""Monthly budget models.

``Budget`` holds all shared logic. ``HomeKitchenBudget`` and ``PersonalFinanceBudget``
inherit from it and only supply their budget type and default categories.

Definitions used everywhere (UI, reports, PDFs, tests):
  total_planned     = sum of planned amounts of all categories
  total_actual      = sum of all recorded expenses
  remaining_balance = total_available - total_actual   (negative means overspent)
  savings           = max(0, remaining_balance)         (money not spent this month)
  savings_percent   = savings / total_available * 100
  unallocated       = total_available - total_planned   (negative = over-allocated plan)
  overspent category: actual > planned      overall overspending: total_actual > total_available
"""
from __future__ import annotations

from collections import Counter, defaultdict, namedtuple

from models.expense import Expense
from utils.calculations import money, percentage
from utils.errors import DataError, DuplicateError, NotFoundError, ValidationError
from utils.time_utils import timestamp_iso, today_str
from utils.validators import (
    parse_money, parse_planned_amount, validate_budget_type, validate_category_name,
    validate_date, validate_expense_id, validate_month,
)

CategoryRow = namedtuple("CategoryRow", "category planned actual difference status")

HOME_KITCHEN = "Home & Kitchen"
PERSONAL_FINANCE = "Personal Finance"
SAVINGS_CATEGORIES = ("Emergency savings", "Investments and savings")


class Budget:
    BUDGET_TYPE = "Generic"
    DEFAULT_CATEGORIES: tuple = ()

    def __init__(self, month: str, total_available, budget_id: str | None = None,
                 planned: dict | None = None, created_at: str | None = None):
        self._month = validate_month(month)
        self._total_available = parse_money(total_available, "Total monthly available amount")
        self._budget_id = budget_id or self.make_id(self._month, self.BUDGET_TYPE)
        self._planned: dict = {name: 0 for name in self.DEFAULT_CATEGORIES}
        self._expenses: list = []
        self._created_at = created_at or timestamp_iso()
        self._confirmed = False
        self._confirmed_at: str | None = None
        for name, amount in (planned or {}).items():
            if self._find(name, missing_ok=True) is None:
                self.add_category(name, amount)
            else:
                self.set_planned(name, amount)

    # ---- identity ------------------------------------------------------------------------
    @staticmethod
    def make_id(month: str, budget_type: str) -> str:
        slug = "".join(c if c.isalnum() else "-" for c in budget_type.lower()).strip("-")
        while "--" in slug:
            slug = slug.replace("--", "-")
        return f"{month}-{slug}"

    @property
    def budget_id(self) -> str:
        return self._budget_id

    @property
    def month(self) -> str:
        return self._month

    @property
    def budget_type(self) -> str:
        return self.BUDGET_TYPE

    @property
    def created_at(self) -> str:
        return self._created_at

    @property
    def confirmed(self) -> bool:
        return self._confirmed

    @property
    def confirmed_at(self) -> str | None:
        return self._confirmed_at

    @property
    def total_available(self):
        return self._total_available

    @total_available.setter
    def total_available(self, value) -> None:
        self._total_available = parse_money(value, "Total monthly available amount")
        self._touch()

    # ---- confirmation ----------------------------------------------------------------------
    def _touch(self) -> None:
        """Any change after confirmation requires the user to confirm again."""
        self._confirmed, self._confirmed_at = False, None

    def confirm(self) -> None:
        self._confirmed, self._confirmed_at = True, timestamp_iso()

    # ---- categories ----------------------------------------------------------------------------
    @property
    def categories(self) -> list:
        return list(self._planned)

    def planned_amount(self, category: str):
        return self._planned[self._find(category)]

    def _find(self, name, missing_ok: bool = False):
        wanted = " ".join(str(name).split()).lower() if name is not None else ""
        for existing in self._planned:
            if existing.lower() == wanted:
                return existing
        if missing_ok:
            return None
        raise NotFoundError(f"Category '{name}' does not exist in this budget.")

    def add_category(self, name: str, planned=0) -> str:
        clean = validate_category_name(name)
        amount = parse_planned_amount(planned)
        if self._find(clean, missing_ok=True) is not None:
            raise DuplicateError(f"Category '{clean}' already exists.")
        self._planned[clean] = amount
        self._touch()
        return clean

    def set_planned(self, category: str, amount) -> None:
        key = self._find(category)
        self._planned[key] = parse_planned_amount(amount)
        self._touch()

    def rename_category(self, old: str, new: str) -> str:
        key = self._find(old)
        clean = validate_category_name(new)
        clash = self._find(clean, missing_ok=True)
        if clash is not None and clash != key:
            raise DuplicateError(f"Category '{clean}' already exists.")
        self._planned = {(clean if name == key else name): amount for name, amount in self._planned.items()}
        for expense in self._expenses:
            if expense.category == key:
                expense.category = clean
        self._touch()
        return clean

    def remove_category(self, name: str, reassign_to: str | None = None) -> None:
        """Delete a category safely: refuses if it has expenses unless they are reassigned."""
        key = self._find(name)
        affected = [e for e in self._expenses if e.category == key]
        if affected:
            if not reassign_to:
                raise ValidationError(
                    f"Category '{key}' has {len(affected)} expense(s). Reassign them to another category "
                    "or delete them first.")
            target = self._find(reassign_to)
            if target == key:
                raise ValidationError("Cannot reassign expenses to the category being removed.")
            for expense in affected:
                expense.category = target
        del self._planned[key]
        self._touch()

    # ---- expenses --------------------------------------------------------------------------------
    @property
    def expenses(self) -> list:
        return list(self._expenses)

    def get_expense(self, expense_id: str) -> Expense:
        clean = validate_expense_id(expense_id)
        for expense in self._expenses:
            if expense.expense_id == clean:
                return expense
        raise NotFoundError(f"Expense '{clean}' does not exist.")

    def next_expense_id(self) -> str:
        highest = 0
        for expense in self._expenses:
            tail = expense.expense_id.rsplit("-", 1)[-1]
            if expense.expense_id.startswith("EXP-") and tail.isdigit():
                highest = max(highest, int(tail))
        return f"EXP-{highest + 1:04d}"

    def _check_date_in_month(self, date: str) -> str:
        date = validate_date(date)
        if not date.startswith(self._month):
            raise ValidationError(f"Expense date {date} is outside the budget month {self._month}.")
        return date

    def add_expense(self, amount, category: str, description: str = "", date: str | None = None,
                    expense_id: str | None = None) -> Expense:
        key = self._find(category)
        if date is None:
            today = today_str()
            if not today.startswith(self._month):
                raise ValidationError(f"Please provide a date within {self._month} for this expense.")
            date = today
        date = self._check_date_in_month(date)
        new_id = validate_expense_id(expense_id) if expense_id else self.next_expense_id()
        if any(e.expense_id == new_id for e in self._expenses):
            raise DuplicateError(f"Expense ID '{new_id}' already exists.")
        expense = Expense(new_id, key, amount, description, date)
        self._expenses.append(expense)
        self._touch()
        return expense

    def update_expense(self, expense_id: str, *, amount=None, category=None,
                       description=None, date=None) -> Expense:
        """Validate every new value first, then apply them together (all-or-nothing)."""
        expense = self.get_expense(expense_id)
        new_category = self._find(category) if category is not None else None
        new_date = self._check_date_in_month(date) if date is not None else None
        trial = Expense(expense.expense_id, new_category or expense.category,
                        amount if amount is not None else expense.amount,
                        description if description is not None else expense.description,
                        new_date or expense.date, expense.created_at)
        expense.category, expense.amount = trial.category, trial.amount
        expense.description, expense.date = trial.description, trial.date
        self._touch()
        return expense

    def delete_expense(self, expense_id: str) -> Expense:
        expense = self.get_expense(expense_id)
        self._expenses.remove(expense)
        self._touch()
        return expense

    # ---- groupings (collections) ---------------------------------------------------------------------
    def expenses_by_category(self) -> dict:
        """``defaultdict(list)`` grouping of expenses per category."""
        grouped = defaultdict(list)
        for expense in self._expenses:
            grouped[expense.category].append(expense)
        return grouped

    def actual_by_category(self) -> Counter:
        """``Counter`` of actual spending per category."""
        totals = Counter()
        for expense in self._expenses:
            totals[expense.category] += expense.amount
        return totals

    # ---- calculations ------------------------------------------------------------------------------------
    @property
    def total_planned(self):
        return money(sum(self._planned.values()))

    @property
    def total_actual(self):
        return money(sum(e.amount for e in self._expenses))

    @property
    def remaining_balance(self):
        return money(self._total_available - self.total_actual)

    @property
    def unallocated(self):
        return money(self._total_available - self.total_planned)

    @property
    def savings(self):
        return money(max(0, self._total_available - self.total_actual))

    @property
    def savings_percentage(self) -> float:
        return percentage(self.savings, self._total_available)

    @property
    def overall_overspend(self):
        return money(max(0, self.total_actual - self._total_available))

    @property
    def is_over_allocated(self) -> bool:
        return self.total_planned > self._total_available

    def category_rows(self) -> list:
        actual = self.actual_by_category()
        rows = []
        for name, planned in self._planned.items():
            spent = money(actual.get(name, 0))
            difference = money(planned - spent)
            if spent > planned:
                status = "Over budget"
            elif spent == planned:
                status = "Not used" if spent == 0 else "On budget"
            else:
                status = "Under budget"
            rows.append(CategoryRow(name, money(planned), spent, difference, status))
        return rows

    def overspent_categories(self) -> list:
        return [row for row in self.category_rows() if row.actual > row.planned]

    def summary(self) -> dict:
        savings_set = {name.lower() for name in SAVINGS_CATEGORIES}
        saved_in_categories = money(sum(
            amount for name, amount in self.actual_by_category().items() if name.lower() in savings_set))
        return {
            "budget_id": self._budget_id, "month": self._month, "budget_type": self.BUDGET_TYPE,
            "total_available": money(self._total_available), "total_planned": self.total_planned,
            "total_actual": self.total_actual, "remaining_balance": self.remaining_balance,
            "unallocated": self.unallocated, "savings": self.savings,
            "savings_percentage": self.savings_percentage,
            "overall_overspend": self.overall_overspend,
            "overall_overspent": self.total_actual > self._total_available,
            "over_allocated": self.is_over_allocated,
            "overspent_categories": [
                {"category": r.category, "planned": r.planned, "actual": r.actual,
                 "over_by": money(r.actual - r.planned)} for r in self.overspent_categories()],
            "savings_category_total": saved_in_categories,
            "expense_count": len(self._expenses), "confirmed": self._confirmed,
        }

    # ---- persistence -------------------------------------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "budget_id": self._budget_id, "budget_type": self.BUDGET_TYPE, "month": self._month,
            "total_available": money(self._total_available),
            "categories": [{"name": n, "planned": money(a)} for n, a in self._planned.items()],
            "expenses": [e.to_dict() for e in self._expenses],
            "created_at": self._created_at, "confirmed": self._confirmed,
            "confirmed_at": self._confirmed_at,
        }

    @classmethod
    def from_dict(cls, raw) -> "Budget":
        """Rebuild any budget type from saved data; invalid data raises :class:`DataError`."""
        if not isinstance(raw, dict):
            raise DataError("Saved budget must be an object.")
        try:
            budget_type = validate_budget_type(raw["budget_type"])
            budget_cls = BUDGET_CLASSES[budget_type]
            budget = budget_cls(raw["month"], raw["total_available"], raw.get("budget_id"),
                                created_at=raw.get("created_at"))
            budget._planned = {}
            for item in raw.get("categories", []):
                name = validate_category_name(item["name"])
                if budget._find(name, missing_ok=True) is not None:
                    raise DataError(f"Duplicate category '{name}' in saved budget.")
                budget._planned[name] = parse_planned_amount(item["planned"])
            seen = set()
            for item in raw.get("expenses", []):
                expense = Expense.from_dict(item)
                if expense.expense_id in seen:
                    raise DataError(f"Duplicate expense ID '{expense.expense_id}' in saved budget.")
                if budget._find(expense.category, missing_ok=True) is None:
                    raise DataError(f"Expense '{expense.expense_id}' uses unknown category '{expense.category}'.")
                if not expense.date.startswith(budget.month):
                    raise DataError(f"Expense '{expense.expense_id}' is dated outside {budget.month}.")
                seen.add(expense.expense_id)
                budget._expenses.append(expense)
            if raw.get("confirmed"):
                budget._confirmed = True
                budget._confirmed_at = raw.get("confirmed_at")
        except KeyError as exc:
            raise DataError(f"Saved budget is missing {exc}.") from None
        except ValidationError as exc:
            raise DataError(f"Saved budget is invalid: {exc}") from exc
        return budget

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._budget_id!r})"


class HomeKitchenBudget(Budget):
    BUDGET_TYPE = HOME_KITCHEN
    DEFAULT_CATEGORIES = (
        "Grocery", "Electricity", "Gas", "Water", "Internet", "Rent", "Kitchen supplies",
        "Medical expenses", "Transportation", "Emergency savings", "Other expenses",
    )


class PersonalFinanceBudget(Budget):
    BUDGET_TYPE = PERSONAL_FINANCE
    DEFAULT_CATEGORIES = (
        "Cosmetics and personal care", "Fitness and gym", "Health and medical", "Shopping",
        "Clothing", "Food and restaurants", "Transportation", "Education", "Entertainment",
        "Investments and savings", "Other expenses",
    )


BUDGET_CLASSES = {HOME_KITCHEN: HomeKitchenBudget, PERSONAL_FINANCE: PersonalFinanceBudget}


def create_budget(budget_type: str, month: str, total_available, planned: dict | None = None) -> Budget:
    """Factory: build the right Budget subclass for a (validated) budget type."""
    return BUDGET_CLASSES[validate_budget_type(budget_type)](month, total_available, planned=planned)
