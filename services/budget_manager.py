"""MonthlyBudgetManager: CRUD over budgets with persistence and activity history."""
from __future__ import annotations

from dataclasses import dataclass

from models.budget import Budget, create_budget
from models.expense import Expense
from services.activity_log import ActivityLog
from utils.errors import DataError, DuplicateError, NotFoundError, ValidationError
from utils.validators import validate_budget_type, validate_month


@dataclass
class BudgetAnalysis:
    """Everything the UI and PDF need to describe one budget."""

    summary: dict
    rows: list
    grouped_expenses: dict

    def to_dict(self) -> dict:
        return {
            "summary": self.summary,
            "rows": [r._asdict() for r in self.rows],
            "expenses_by_category": {
                name: [e.to_dict() for e in items] for name, items in self.grouped_expenses.items()},
        }


class MonthlyBudgetManager:
    def __init__(self, repository=None, activity_log: ActivityLog | None = None):
        self.repository = repository
        self.activity_log = activity_log if activity_log is not None else ActivityLog()
        self._budgets: dict[str, Budget] = {}
        self.load_warnings: list[str] = []
        if repository is not None:
            self.load()

    # ---- persistence ------------------------------------------------------------------------
    def load(self) -> None:
        """Load saved budgets; invalid records are skipped (and a backup of the file is kept)."""
        self._budgets.clear()
        for index, raw in enumerate(self.repository.load_budgets(), start=1):
            try:
                budget = Budget.from_dict(raw)
            except DataError as exc:
                self.load_warnings.append(f"Saved budget #{index} was skipped: {exc}")
                continue
            if budget.budget_id in self._budgets:
                self.load_warnings.append(f"Saved budget #{index} skipped: duplicate ID {budget.budget_id}.")
                continue
            self._budgets[budget.budget_id] = budget
        if self.load_warnings:
            self.repository.backup_file(self.repository.budgets_path)

    def save(self) -> None:
        if self.repository is not None:
            self.repository.save_budgets([b.to_dict() for b in self._budgets.values()])

    def _apply(self, budget_id: str, action: str, details: str, operation):
        """Run ``operation(budget)``, log it and save; the single place every change goes through."""
        budget = self.get_budget(budget_id)
        result = operation(budget)
        self.activity_log.record("Budget", action, details)
        self.save()
        return result

    # ---- budgets ---------------------------------------------------------------------------------
    def create_budget(self, month, budget_type, total_available, planned: dict | None = None) -> Budget:
        budget = create_budget(budget_type, month, total_available, planned)
        if budget.budget_id in self._budgets:
            raise DuplicateError(f"A {budget.budget_type} budget for {budget.month} already exists.")
        self._budgets[budget.budget_id] = budget
        try:
            self.save()
        except DataError:
            del self._budgets[budget.budget_id]
            raise
        self.activity_log.record("Budget", "Budget created", f"{budget.budget_type} {budget.month}")
        return budget

    def list_budgets(self) -> list:
        return sorted(self._budgets.values(), key=lambda b: (b.month, b.budget_type), reverse=True)

    def get_budget(self, budget_id: str) -> Budget:
        budget = self._budgets.get(str(budget_id))
        if budget is None:
            raise NotFoundError(f"No budget with ID '{budget_id}'.")
        return budget

    def find(self, month: str, budget_type: str) -> Budget | None:
        return self._budgets.get(Budget.make_id(validate_month(month), validate_budget_type(budget_type)))

    def delete_budget(self, budget_id: str) -> None:
        budget = self.get_budget(budget_id)
        del self._budgets[budget.budget_id]
        self.activity_log.record("Budget", "Budget deleted", budget.budget_id)
        self.save()

    def update_total(self, budget_id: str, amount) -> Budget:
        def op(b):
            b.total_available = amount
            return b
        return self._apply(budget_id, "Total updated", budget_id, op)

    # ---- categories ------------------------------------------------------------------------------------
    def add_category(self, budget_id: str, name: str, planned=0) -> str:
        return self._apply(budget_id, "Category added", name, lambda b: b.add_category(name, planned))

    def set_planned(self, budget_id: str, category: str, amount) -> None:
        self._apply(budget_id, "Planned amount set", category, lambda b: b.set_planned(category, amount))

    def rename_category(self, budget_id: str, old: str, new: str) -> str:
        return self._apply(budget_id, "Category renamed", f"{old} -> {new}",
                           lambda b: b.rename_category(old, new))

    def remove_category(self, budget_id: str, name: str, reassign_to: str | None = None) -> None:
        self._apply(budget_id, "Category removed", name, lambda b: b.remove_category(name, reassign_to))

    # ---- expenses ----------------------------------------------------------------------------------------
    def add_expense(self, budget_id: str, amount, category: str, description: str = "",
                    date: str | None = None, expense_id: str | None = None) -> Expense:
        return self._apply(budget_id, "Expense added", f"{category}: {amount}",
                           lambda b: b.add_expense(amount, category, description, date, expense_id))

    def update_expense(self, budget_id: str, expense_id: str, **changes) -> Expense:
        if not expense_id:
            raise ValidationError("Expense ID is required.")
        return self._apply(budget_id, "Expense updated", str(expense_id),
                           lambda b: b.update_expense(expense_id, **changes))

    def delete_expense(self, budget_id: str, expense_id: str) -> Expense:
        if not expense_id:
            raise ValidationError("Expense ID is required.")
        return self._apply(budget_id, "Expense deleted", str(expense_id),
                           lambda b: b.delete_expense(expense_id))

    # ---- confirmation and analysis --------------------------------------------------------------------------
    def confirm_budget(self, budget_id: str) -> Budget:
        def op(b):
            b.confirm()
            return b
        return self._apply(budget_id, "Budget confirmed", budget_id, op)

    def analysis(self, budget_id: str) -> BudgetAnalysis:
        budget = self.get_budget(budget_id)
        return BudgetAnalysis(budget.summary(), budget.category_rows(), dict(budget.expenses_by_category()))

    def recent_expenses(self, count: int = 8) -> list:
        """Newest expenses across all budgets as ``(budget_id, Expense)`` pairs."""
        pairs = [(b.budget_id, e) for b in self._budgets.values() for e in b.expenses]
        pairs.sort(key=lambda p: (p[1].date, p[1].created_at), reverse=True)
        return pairs[:count]
