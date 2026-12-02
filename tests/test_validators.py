"""Input validation: empty, alphabetic, zero, negative and boundary values."""
import pytest

from utils import validators as v
from utils.errors import ValidationError


@pytest.mark.parametrize("value", ["", "   ", None, "abc", "12abc", "-5000", "0", 0, -1, float("nan"),
                                   float("inf"), True, "1e999999"])
def test_invalid_budget_is_rejected(value):
    with pytest.raises(ValidationError):
        v.parse_budget(value)


@pytest.mark.parametrize("value, expected", [("50000", 50000), (50000, 50000), ("50,000", 50000),
                                             ("PKR 1,500", 1500), ("1234.5", 1234.5), (" 10 ", 10), ("0.01", 0.01)])
def test_valid_budget_is_parsed(value, expected):
    assert v.parse_budget(value) == expected


def test_budget_above_sanity_limit_is_rejected():
    with pytest.raises(ValidationError, match="cannot exceed"):
        v.parse_budget(v.MAX_BUDGET + 1)
    assert v.parse_budget(v.MAX_BUDGET) == v.MAX_BUDGET


@pytest.mark.parametrize("value", ["", None, "two", "0", "-3", "2.5", v.MAX_TRAVELLERS + 1, 1000])
def test_invalid_traveller_counts_are_rejected(value):
    with pytest.raises(ValidationError):
        v.parse_travellers(value)


@pytest.mark.parametrize("value", [1, "1", v.MAX_TRAVELLERS, "50"])
def test_traveller_limits_are_inclusive(value):
    assert v.parse_travellers(value) == int(value)


@pytest.mark.parametrize("value", ["", "x", "0", "-1", "1.5", v.MAX_DAYS + 1])
def test_invalid_days_are_rejected(value):
    with pytest.raises(ValidationError):
        v.parse_days(value)


@pytest.mark.parametrize("days, nights, ok", [(3, 2, True), (3, 3, True), (1, 0, True), (3, 0, True),
                                              (3, 4, False), (1, 2, False), (3, -1, False)])
def test_days_and_nights_combinations(days, nights, ok):
    if ok:
        assert v.validate_days_nights(days, nights) == (days, nights)
    else:
        with pytest.raises(ValidationError):
            v.validate_days_nights(days, nights)


def test_nights_greater_than_days_message_is_clear():
    with pytest.raises(ValidationError, match="cannot be greater than days"):
        v.parse_nights(5, days=3)


@pytest.mark.parametrize("value", ["-1", "abc", "", "0", None])
def test_invalid_expense_amounts_are_rejected(value):
    with pytest.raises(ValidationError):
        v.parse_expense_amount(value)


def test_planned_amount_allows_zero_but_not_negative():
    assert v.parse_planned_amount(0) == 0
    with pytest.raises(ValidationError):
        v.parse_planned_amount(-1)


@pytest.mark.parametrize("value, expected", [("Budget", "Budget"), ("premium", "Premium"), (" STANDARD ", "Standard")])
def test_travel_category_is_case_insensitive(value, expected):
    assert v.validate_travel_category(value) == expected


@pytest.mark.parametrize("value", ["Luxury", "", None, "1"])
def test_invalid_travel_category_is_rejected(value):
    with pytest.raises(ValidationError):
        v.validate_travel_category(value)


def test_destination_type_validation():
    assert v.validate_destination_type("lakes & nature") == "Lakes & Nature"
    with pytest.raises(ValidationError):
        v.validate_destination_type("Beaches")


@pytest.mark.parametrize("value, expected", [("Home & Kitchen", "Home & Kitchen"), ("home", "Home & Kitchen"),
                                             ("personal finance", "Personal Finance"), ("PERSONAL", "Personal Finance")])
def test_budget_type_aliases(value, expected):
    assert v.validate_budget_type(value) == expected


@pytest.mark.parametrize("value", ["", "business", None])
def test_invalid_budget_type(value):
    with pytest.raises(ValidationError):
        v.validate_budget_type(value)


@pytest.mark.parametrize("value", ["2026-13", "2026-1", "26-11", "November", "", None, "2026-00"])
def test_invalid_month_is_rejected(value):
    with pytest.raises(ValidationError):
        v.validate_month(value)


def test_valid_month():
    assert v.validate_month("2026-11") == "2026-11"


@pytest.mark.parametrize("value", ["2026-02-30", "2026-13-01", "11/05/2026", "", "yesterday"])
def test_invalid_dates_are_rejected(value):
    with pytest.raises(ValidationError):
        v.validate_date(value)


@pytest.mark.parametrize("email", ["a@b.com", "muhammad.arslan+test@mail.example.pk", "x_y@sub.domain.org"])
def test_valid_emails(email):
    assert v.validate_email(email) == email


@pytest.mark.parametrize("email", ["", "plain", "a@b", "@b.com", "a@.com", "a b@c.com", None, "a@b..com"])
def test_invalid_emails(email):
    with pytest.raises(ValidationError):
        v.validate_email(email)


@pytest.mark.parametrize("name", ["octocat", "a", "my-user-1"])
def test_valid_github_usernames(name):
    assert v.validate_github_username(name) == name


@pytest.mark.parametrize("name", ["", "-bad", "bad-", "has space", "x" * 40, "under_score", None])
def test_invalid_github_usernames(name):
    with pytest.raises(ValidationError):
        v.validate_github_username(name)


@pytest.mark.parametrize("name, expected", [("  Pet   care ", "Pet care"), ("Gym & Fitness", "Gym & Fitness"), ("Kids (school)", "Kids (school)")])
def test_valid_category_names_are_normalised(name, expected):
    assert v.validate_category_name(name) == expected


@pytest.mark.parametrize("name", ["", "   ", None, "12345", "x" * 31, "@bad", "-start", "<script>"])
def test_invalid_category_names(name):
    with pytest.raises(ValidationError):
        v.validate_category_name(name)


@pytest.mark.parametrize("value", ["", None, "bad id", "x" * 21, "a/b"])
def test_invalid_expense_ids(value):
    with pytest.raises(ValidationError):
        v.validate_expense_id(value)


def test_valid_expense_id():
    assert v.validate_expense_id(" EXP-0001 ") == "EXP-0001"


@pytest.mark.parametrize("value, ok", [("1", True), ("5", True), ("0", False), ("6", False), ("abc", False), ("", False), ("-1", False), (None, False)])
def test_menu_choice_validation(value, ok):
    if ok:
        assert v.parse_menu_choice(value, range(1, 6)) == int(value)
    else:
        with pytest.raises(ValidationError):
            v.parse_menu_choice(value, range(1, 6))
