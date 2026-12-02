"""Monthly Budget Manager: CRUD, calculations, overspending and persistence."""
import json
from collections import Counter

import pytest

from models.budget import Budget, HomeKitchenBudget, PersonalFinanceBudget
from services.smart_life_planner import SmartLifePlanner
from utils.errors import DuplicateError, NotFoundError, ValidationError


# ---- creation ---------------------------------------------------------------------------------------------------
def test_create_home_budget_with_default_categories(app):
    budget = app.budgets.create_budget("2026-11", "Home & Kitchen", 100_000)
    assert isinstance(budget, HomeKitchenBudget)
    assert budget.categories == ["Grocery", "Electricity", "Gas", "Water", "Internet", "Rent", "Kitchen supplies",
                                 "Medical expenses", "Transportation", "Emergency savings", "Other expenses"]


def test_create_personal_budget_with_default_categories(app):
    budget = app.budgets.create_budget("2026-11", "Personal Finance", 80_000)
    assert isinstance(budget, PersonalFinanceBudget) and isinstance(budget, Budget)
    assert budget.categories == ["Cosmetics and personal care", "Fitness and gym", "Health and medical", "Shopping",
                                 "Clothing", "Food and restaurants", "Transportation", "Education", "Entertainment",
                                 "Investments and savings", "Other expenses"]


@pytest.mark.parametrize("amount", ["", "abc", 0, -1, "-50000", None])
def test_invalid_budget_amounts_are_rejected(app, amount):
    with pytest.raises(ValidationError):
        app.budgets.create_budget("2026-11", "Home & Kitchen", amount)
    assert app.budgets.list_budgets() == []


@pytest.mark.parametrize("month", ["2026-13", "Nov", "", "2026/11"])
def test_invalid_month_is_rejected(app, month):
    with pytest.raises(ValidationError):
        app.budgets.create_budget(month, "Home & Kitchen", 1000)


def test_invalid_budget_type_is_rejected(app):
    with pytest.raises(ValidationError):
        app.budgets.create_budget("2026-11", "Business", 1000)


def test_duplicate_budget_for_same_month_and_type_is_rejected(app, home_budget):
    with pytest.raises(DuplicateError):
        app.budgets.create_budget("2026-11", "Home & Kitchen", 5_000)
    assert len(app.budgets.list_budgets()) == 1


def test_same_month_different_type_is_allowed(app, home_budget):
    app.budgets.create_budget("2026-11", "Personal Finance", 5_000)
    assert len(app.budgets.list_budgets()) == 2


def test_negative_planned_amount_is_rejected_at_creation(app):
    with pytest.raises(ValidationError):
        app.budgets.create_budget("2026-11", "Home & Kitchen", 1000, {"Grocery": -5})


def test_get_unknown_budget(app):
    with pytest.raises(NotFoundError):
        app.budgets.get_budget("nope")


def test_update_total_and_delete_budget(app, home_budget):
    app.budgets.update_total(home_budget.budget_id, 150_000)
    assert app.budgets.get_budget(home_budget.budget_id).total_available == 150_000
    with pytest.raises(ValidationError):
        app.budgets.update_total(home_budget.budget_id, 0)
    app.budgets.delete_budget(home_budget.budget_id)
    assert app.budgets.list_budgets() == []


# ---- categories ---------------------------------------------------------------------------------------------------
def test_add_custom_category(app, home_budget):
    name = app.budgets.add_category(home_budget.budget_id, "  Pet   care ", 2_500)
    assert name == "Pet care"
    assert home_budget.planned_amount("Pet care") == 2_500


@pytest.mark.parametrize("name", ["grocery", "GROCERY", " Grocery "])
def test_duplicate_category_is_rejected_case_insensitively(app, home_budget, name):
    with pytest.raises(DuplicateError):
        app.budgets.add_category(home_budget.budget_id, name)


@pytest.mark.parametrize("name", ["", "   ", "12345", "@@@", "x" * 31])
def test_invalid_custom_categories_are_rejected(app, home_budget, name):
    with pytest.raises(ValidationError):
        app.budgets.add_category(home_budget.budget_id, name)


def test_set_planned_amount_and_reject_negative(app, home_budget):
    app.budgets.set_planned(home_budget.budget_id, "Gas", 4_000)
    assert home_budget.planned_amount("Gas") == 4_000
    with pytest.raises(ValidationError):
        app.budgets.set_planned(home_budget.budget_id, "Gas", -1)
    with pytest.raises(NotFoundError):
        app.budgets.set_planned(home_budget.budget_id, "Unknown", 1)


def test_rename_category_moves_its_expenses(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 500, "Grocery", "milk", "2026-11-02")
    app.budgets.rename_category(home_budget.budget_id, "Grocery", "Food at home")
    assert "Grocery" not in home_budget.categories
    assert home_budget.expenses[0].category == "Food at home"
    assert home_budget.planned_amount("Food at home") == 30_000


def test_rename_to_existing_category_is_rejected(app, home_budget):
    with pytest.raises(DuplicateError):
        app.budgets.rename_category(home_budget.budget_id, "Grocery", "Rent")


def test_remove_unused_category(app, home_budget):
    app.budgets.remove_category(home_budget.budget_id, "Gas")
    assert "Gas" not in home_budget.categories


def test_remove_category_with_expenses_needs_reassignment(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 500, "Grocery", "milk", "2026-11-02")
    with pytest.raises(ValidationError, match="Reassign"):
        app.budgets.remove_category(home_budget.budget_id, "Grocery")
    assert "Grocery" in home_budget.categories
    app.budgets.remove_category(home_budget.budget_id, "Grocery", reassign_to="Other expenses")
    assert home_budget.expenses[0].category == "Other expenses"


def test_cannot_reassign_into_the_removed_category(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 500, "Grocery", "milk", "2026-11-02")
    with pytest.raises(ValidationError):
        app.budgets.remove_category(home_budget.budget_id, "Grocery", reassign_to="Grocery")


# ---- expenses -------------------------------------------------------------------------------------------------------
def test_add_expense_generates_sequential_ids(app, home_budget):
    a = app.budgets.add_expense(home_budget.budget_id, 100, "Gas", "bill", "2026-11-03")
    b = app.budgets.add_expense(home_budget.budget_id, 200, "Gas", "bill", "2026-11-04")
    assert (a.expense_id, b.expense_id) == ("EXP-0001", "EXP-0002")


def test_add_expense_with_custom_id_and_duplicate_id(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 100, "Gas", "bill", "2026-11-03", expense_id="BILL-1")
    with pytest.raises(DuplicateError):
        app.budgets.add_expense(home_budget.budget_id, 100, "Gas", "again", "2026-11-03", expense_id="BILL-1")
    assert len(home_budget.expenses) == 1


@pytest.mark.parametrize("amount", ["", "abc", 0, -50, None])
def test_invalid_expense_amount_is_rejected(app, home_budget, amount):
    with pytest.raises(ValidationError):
        app.budgets.add_expense(home_budget.budget_id, amount, "Gas", "x", "2026-11-03")
    assert home_budget.expenses == []


def test_expense_for_unknown_category_is_rejected(app, home_budget):
    with pytest.raises(NotFoundError):
        app.budgets.add_expense(home_budget.budget_id, 10, "Yachts", "x", "2026-11-03")


@pytest.mark.parametrize("date", ["2026-10-31", "2026-12-01", "2026-02-30", "bad"])
def test_expense_date_must_be_a_real_date_in_the_budget_month(app, home_budget, date):
    with pytest.raises(ValidationError):
        app.budgets.add_expense(home_budget.budget_id, 10, "Gas", "x", date)


def test_update_expense_changes_values_together(app, home_budget):
    exp = app.budgets.add_expense(home_budget.budget_id, 100, "Gas", "bill", "2026-11-03")
    app.budgets.update_expense(home_budget.budget_id, exp.expense_id, amount=750, category="Water", description="water bill", date="2026-11-09")
    updated = home_budget.get_expense(exp.expense_id)
    assert (updated.amount, updated.category, updated.description, updated.date) == (750, "Water", "water bill", "2026-11-09")


def test_failed_update_changes_nothing(app, home_budget):
    exp = app.budgets.add_expense(home_budget.budget_id, 100, "Gas", "bill", "2026-11-03")
    with pytest.raises(ValidationError):
        app.budgets.update_expense(home_budget.budget_id, exp.expense_id, amount=-5, category="Water")
    unchanged = home_budget.get_expense(exp.expense_id)
    assert unchanged.amount == 100 and unchanged.category == "Gas"


def test_delete_expense(app, home_budget):
    exp = app.budgets.add_expense(home_budget.budget_id, 100, "Gas", "bill", "2026-11-03")
    app.budgets.delete_expense(home_budget.budget_id, exp.expense_id)
    assert home_budget.expenses == []


@pytest.mark.parametrize("action", ["update", "delete"])
def test_updating_or_deleting_a_nonexistent_expense(app, home_budget, action):
    with pytest.raises(NotFoundError):
        if action == "update":
            app.budgets.update_expense(home_budget.budget_id, "EXP-9999", amount=5)
        else:
            app.budgets.delete_expense(home_budget.budget_id, "EXP-9999")


@pytest.mark.parametrize("missing", ["", None])
def test_missing_expense_id_is_rejected(app, home_budget, missing):
    with pytest.raises(ValidationError, match="Expense ID"):
        app.budgets.update_expense(home_budget.budget_id, missing, amount=5)
    with pytest.raises(ValidationError, match="Expense ID"):
        app.budgets.delete_expense(home_budget.budget_id, missing)


# ---- calculations --------------------------------------------------------------------------------------------------------
def test_empty_budget_has_all_money_saved(app, home_budget):
    s = app.budgets.analysis(home_budget.budget_id).summary
    assert (s["total_planned"], s["total_actual"], s["remaining_balance"]) == (70_000, 0, 100_000)
    assert (s["savings"], s["savings_percentage"], s["unallocated"], s["expense_count"]) == (100_000, 100.0, 30_000, 0)
    assert s["overspent_categories"] == [] and s["overall_overspent"] is False


def test_totals_remaining_savings_and_percentage(app, home_budget):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 25_000, "Grocery", "month shop", "2026-11-05")
    app.budgets.add_expense(bid, 40_000, "Rent", "rent", "2026-11-01")
    app.budgets.add_expense(bid, 10_000, "Gas", "unplanned", "2026-11-10")
    s = app.budgets.analysis(bid).summary
    assert s["total_actual"] == 75_000 and s["remaining_balance"] == 25_000
    assert s["savings"] == 25_000 and s["savings_percentage"] == 25.0


def test_category_rows_show_planned_actual_and_difference(app, home_budget):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 35_000, "Grocery", "big shop", "2026-11-05")
    rows = {r.category: r for r in app.budgets.analysis(bid).rows}
    assert (rows["Grocery"].planned, rows["Grocery"].actual, rows["Grocery"].difference, rows["Grocery"].status) == (30_000, 35_000, -5_000, "Over budget")
    assert rows["Rent"].difference == 40_000 and rows["Rent"].status == "Under budget"
    assert rows["Gas"].status == "Not used"


def test_category_overspending_is_detected(app, home_budget):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 30_001, "Grocery", "x", "2026-11-05")
    s = app.budgets.analysis(bid).summary
    assert s["overspent_categories"] == [{"category": "Grocery", "planned": 30_000, "actual": 30_001, "over_by": 1}]
    assert s["overall_overspent"] is False


def test_spending_exactly_the_planned_amount_is_not_overspending(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 30_000, "Grocery", "x", "2026-11-05")
    assert app.budgets.analysis(home_budget.budget_id).summary["overspent_categories"] == []


def test_overall_overspending_gives_zero_savings(app, home_budget):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 120_000, "Rent", "x", "2026-11-05")
    s = app.budgets.analysis(bid).summary
    assert s["overall_overspent"] is True and s["overall_overspend"] == 20_000
    assert s["remaining_balance"] == -20_000
    assert s["savings"] == 0 and s["savings_percentage"] == 0.0


def test_zero_savings_when_all_money_is_spent_exactly(app, home_budget):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 100_000, "Rent", "x", "2026-11-05")
    s = app.budgets.analysis(bid).summary
    assert s["remaining_balance"] == 0 and s["savings"] == 0 and s["overall_overspent"] is False


def test_planned_amounts_exceeding_budget_are_flagged_not_hidden(app):
    budget = app.budgets.create_budget("2026-12", "Home & Kitchen", 50_000, {"Rent": 40_000, "Grocery": 30_000})
    s = budget.summary()
    assert s["total_planned"] == 70_000 and s["unallocated"] == -20_000 and s["over_allocated"] is True


def test_all_money_allocated_means_zero_unallocated(app):
    s = app.budgets.create_budget("2026-12", "Home & Kitchen", 70_000, {"Rent": 40_000, "Grocery": 30_000}).summary()
    assert s["unallocated"] == 0 and s["over_allocated"] is False


def test_decimal_amounts_round_to_two_places(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, "100.456", "Gas", "x", "2026-11-05")
    assert home_budget.total_actual == 100.46


def test_savings_percentage_rounds_to_two_places(app):
    budget = app.budgets.create_budget("2026-12", "Personal Finance", 3)
    app.budgets.add_expense(budget.budget_id, 1, "Shopping", "x", "2026-12-01")
    assert budget.savings_percentage == 66.67


def test_money_in_savings_categories_is_reported_separately(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 8_000, "Emergency savings", "to fund", "2026-11-05")
    assert app.budgets.analysis(home_budget.budget_id).summary["savings_category_total"] == 8_000


# ---- collections ------------------------------------------------------------------------------------------------------------
def test_actual_totals_use_counter_and_group_by_category(app, home_budget):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 100, "Gas", "a", "2026-11-05")
    app.budgets.add_expense(bid, 250, "Gas", "b", "2026-11-06")
    app.budgets.add_expense(bid, 75, "Water", "c", "2026-11-07")
    totals = home_budget.actual_by_category()
    assert isinstance(totals, Counter) and totals["Gas"] == 350 and totals["Water"] == 75
    grouped = app.budgets.analysis(bid).grouped_expenses
    assert [e.amount for e in grouped["Gas"]] == [100, 250] and grouped["Water"][0].description == "c"
    assert "Rent" not in grouped                       # categories without expenses are not listed


def test_recent_expenses_are_newest_first_across_budgets(app, home_budget):
    other = app.budgets.create_budget("2026-11", "Personal Finance", 10_000)
    app.budgets.add_expense(home_budget.budget_id, 1, "Gas", "old", "2026-11-01")
    app.budgets.add_expense(other.budget_id, 2, "Shopping", "new", "2026-11-20")
    assert [e.description for _, e in app.budgets.recent_expenses(5)] == ["new", "old"]


# ---- persistence --------------------------------------------------------------------------------------------------------------
def test_budget_survives_restart(app, home_budget, dirs):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 5_000, "Grocery", "shop", "2026-11-05")
    app.budgets.confirm_budget(bid)
    reloaded = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"]).budgets
    budget = reloaded.get_budget(bid)
    assert budget.confirmed and budget.total_actual == 5_000 and budget.planned_amount("Rent") == 40_000
    assert isinstance(budget, HomeKitchenBudget)


def test_every_change_is_saved_immediately(app, home_budget, dirs):
    app.budgets.add_category(home_budget.budget_id, "Pets", 100)
    saved = json.loads((dirs["data"] / "budgets.json").read_text())["budgets"][0]
    assert {"name": "Pets", "planned": 100} in saved["categories"]


def test_corrupted_budget_record_is_skipped_but_others_load(app, home_budget, dirs):
    app.budgets.create_budget("2026-10", "Personal Finance", 1_000)
    path = dirs["data"] / "budgets.json"
    data = json.loads(path.read_text())
    data["budgets"][0]["total_available"] = "garbage"
    path.write_text(json.dumps(data))
    reloaded = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    assert len(reloaded.budgets.list_budgets()) == 1 and reloaded.budgets.load_warnings


def test_duplicate_expense_ids_in_saved_file_are_rejected_on_load(app, home_budget, dirs):
    app.budgets.add_expense(home_budget.budget_id, 5, "Gas", "a", "2026-11-02")
    app.budgets.add_expense(home_budget.budget_id, 6, "Gas", "b", "2026-11-03")
    path = dirs["data"] / "budgets.json"
    data = json.loads(path.read_text())
    data["budgets"][0]["expenses"][1]["expense_id"] = data["budgets"][0]["expenses"][0]["expense_id"]
    path.write_text(json.dumps(data))
    reloaded = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    assert reloaded.budgets.list_budgets() == [] and reloaded.budgets.load_warnings


def test_activity_log_records_budget_actions(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 5, "Gas", "a", "2026-11-02")
    actions = [r.action for r in app.activity_log.recent(10)]
    assert "Expense added" in actions and "Budget created" in actions
