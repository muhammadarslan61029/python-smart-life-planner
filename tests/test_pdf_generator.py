"""PDF reports: only after confirmation, correct numbers, developer footer on EVERY page, no overwriting."""
import json
import re

import pytest
from pypdf import PdfReader

from models.developer import DeveloperConfig
from pdf.pdf_generator import PDFReportGenerator
from services.report_generator import ReportGenerator
from tests.conftest import DEVELOPER, REFERENCE_TOTAL
from utils.errors import ConfigError, NotConfirmedError, ReportGenerationError, DataError


def pages_text(path):
    return [page.extract_text() for page in PdfReader(str(path)).pages]


def full_text(path):
    return "\n".join(pages_text(path))


# ---- trip PDF -------------------------------------------------------------------------------------------------------------
def test_trip_pdf_is_created_for_a_confirmed_plan(app, confirmed_trip):
    record = app.generate_trip_report()
    assert record.kind == "trip" and record.filename.endswith(".pdf")
    assert (app.repository.reports_dir / record.filename).read_bytes().startswith(b"%PDF")


def test_trip_pdf_requires_confirmation(app, trip_values):
    with pytest.raises(NotConfirmedError):
        app.generate_trip_report()                       # nothing planned
    app.planner.start_plan(**trip_values())
    with pytest.raises(NotConfirmedError):
        app.generate_trip_report()                       # a draft is not a confirmed plan
    assert list(app.repository.reports_dir.glob("*.pdf")) == [] if app.repository.reports_dir.exists() else True


def test_report_generator_refuses_unconfirmed_plan_directly(app, trip_values):
    draft = app.planner.start_plan(**trip_values())
    with pytest.raises(NotConfirmedError):
        app.reports.generate_trip_pdf(draft)
    with pytest.raises(NotConfirmedError):
        app.reports.trip_report_data(draft)


def test_cancelled_changes_never_reach_the_pdf(app, confirmed_trip):
    app.planner.modify(destination="Hunza", travellers=9)
    app.planner.cancel()
    text = full_text(app.generate_trip_report().path)
    assert "Murree" in text and "Hunza" not in text.split("Day-wise Itinerary")[0]


def test_trip_pdf_contains_all_required_sections_and_correct_figures(app, confirmed_trip):
    text = full_text(app.generate_trip_report().path)
    for required in ["Smart Life Planner", "Pakistan Trip Plan", "Report ID", "Generated", "Murree", "Lahore",
                     "3 day(s) / 2 night(s)", "Private Car", "Standard Hotel",
                     "PKR 22,000", "PKR 36,000", "PKR 12,000", "PKR 4,800", "PKR 96,800", "PKR 9,680",
                     "PKR 106,480", "PKR 26,620", "PKR 200,000", "PKR 93,520", "Within Budget", "Day-wise Itinerary",
                     "Day 1:", "Day 2:", "Day 3:", "estimates"]:
        assert required in text, f"{required!r} missing from the trip PDF"


def test_trip_pdf_figures_match_the_application_calculation(app, confirmed_trip):
    text = full_text(app.generate_trip_report().path)
    b = confirmed_trip.breakdown
    for value in (b.transportation, b.accommodation, b.food, b.activities, b.miscellaneous, b.subtotal,
                  b.emergency_allowance, b.total, b.budget, b.remaining):
        assert f"PKR {value:,}" in text
    assert b.total == REFERENCE_TOTAL


@pytest.mark.parametrize("budget, label, amount", [(REFERENCE_TOTAL - 1, "Shortage", "PKR 1"),
                                                   (REFERENCE_TOTAL, "Exactly Within Budget", "PKR 0")])
def test_trip_pdf_shows_shortage_or_exact_status(app, trip_values, budget, label, amount):
    app.planner.start_plan(**trip_values(budget=budget))
    app.planner.confirm()
    text = full_text(app.generate_trip_report().path)
    assert label in text and amount in text


def test_zero_night_trip_pdf_states_no_accommodation(app, trip_values):
    app.planner.start_plan(**trip_values(days=1, nights=0))
    app.planner.confirm()
    text = full_text(app.generate_trip_report().path)
    assert "Zero-night trip" in text and "1 day(s) / 0 night(s)" in text


def test_pdf_of_a_selected_saved_trip(app, trip_values):
    app.planner.start_plan(**trip_values())
    first = app.planner.confirm()
    app.planner.start_plan(**trip_values(destination="Swat"))
    app.planner.confirm()
    text = full_text(app.generate_trip_report(first.plan_id).path)
    assert "Murree" in text.split("Day-wise Itinerary")[0]


# ---- developer information in the footer ----------------------------------------------------------------------
def test_footer_with_github_and_email_is_on_every_page_of_a_multi_page_trip_pdf(app, trip_values):
    app.planner.start_plan(**trip_values(days=30, nights=29, travellers=2))
    app.planner.confirm()
    pages = pages_text(app.generate_trip_report().path)
    assert len(pages) >= 3
    for number, page in enumerate(pages, start=1):
        assert DEVELOPER["github_username"] in page and DEVELOPER["email"] in page and DEVELOPER["developer_name"] in page
        assert f"Page {number} of {len(pages)}" in page


def test_footer_is_on_every_page_of_a_long_budget_pdf(app, home_budget):
    for i in range(120):
        app.budgets.add_expense(home_budget.budget_id, 10 + i, "Grocery", f"item {i}", "2026-11-05")
    app.budgets.confirm_budget(home_budget.budget_id)
    pages = pages_text(app.generate_budget_report(home_budget.budget_id).path)
    assert len(pages) >= 3
    for number, page in enumerate(pages, start=1):
        assert "test-dev" in page and "test.dev@example.com" in page and f"Page {number} of {len(pages)}" in page


def test_every_pdf_page_carries_the_same_report_id(app, trip_values):
    app.planner.start_plan(**trip_values(days=30, nights=29))
    app.planner.confirm()
    record = app.generate_trip_report()
    assert all(record.report_id in page for page in pages_text(record.path))


# ---- budget PDF -------------------------------------------------------------------------------------------------------------
def test_budget_pdf_requires_confirmation(app, home_budget):
    with pytest.raises(NotConfirmedError):
        app.generate_budget_report(home_budget.budget_id)


def test_budget_pdf_contains_all_required_figures(app, home_budget):
    bid = home_budget.budget_id
    app.budgets.add_expense(bid, 35_000, "Grocery", "month shop", "2026-11-05")
    app.budgets.add_expense(bid, 40_000, "Rent", "rent", "2026-11-01")
    app.budgets.confirm_budget(bid)
    text = full_text(app.generate_budget_report(bid).path)
    for required in ["Monthly Financial Report", "2026-11", "Home & Kitchen", "PKR 100,000",   # available
                     "PKR 70,000", "PKR 75,000", "PKR 25,000", "25.00% of available",              # planned / actual / remaining / savings %
                     "PKR 30,000",                                                              # unallocated
                     "Grocery", "Over budget", "PKR 5,000", "Overspending", "Rent"]:
        assert required in text, f"{required!r} missing from the budget PDF"


def test_budget_pdf_numbers_match_the_summary(app, home_budget):
    app.budgets.add_expense(home_budget.budget_id, 12_345, "Gas", "x", "2026-11-05")
    app.budgets.confirm_budget(home_budget.budget_id)
    summary = app.budgets.analysis(home_budget.budget_id).summary
    text = full_text(app.generate_budget_report(home_budget.budget_id).path)
    for key in ("total_available", "total_planned", "total_actual", "remaining_balance", "unallocated"):
        assert f"PKR {summary[key]:,}" in text


def test_budget_pdf_with_no_expenses_and_overall_overspending(app, home_budget):
    app.budgets.confirm_budget(home_budget.budget_id)
    assert "PKR 100,000" in full_text(app.generate_budget_report(home_budget.budget_id).path)
    app.budgets.add_expense(home_budget.budget_id, 120_000, "Rent", "big", "2026-11-05")
    with pytest.raises(NotConfirmedError):            # editing a budget withdraws its confirmation
        app.generate_budget_report(home_budget.budget_id)
    app.budgets.confirm_budget(home_budget.budget_id)
    text = full_text(app.generate_budget_report(home_budget.budget_id).path)
    assert "PKR 20,000" in text and "Rent" in text


def test_personal_finance_budget_pdf(app):
    budget = app.budgets.create_budget("2026-11", "Personal Finance", 50_000, {"Shopping": 10_000})
    app.budgets.confirm_budget(budget.budget_id)
    text = full_text(app.generate_budget_report(budget.budget_id).path)
    assert "Personal Finance" in text and "Shopping" in text


# ---- file handling ------------------------------------------------------------------------------------------------------------
def test_missing_reports_directory_is_created(app, confirmed_trip, dirs):
    assert not dirs["reports"].exists()
    record = app.generate_trip_report()
    assert dirs["reports"].is_dir() and (dirs["reports"] / record.filename).exists()


def test_report_filenames_and_ids_are_unique(app, confirmed_trip):
    records = [app.generate_trip_report() for _ in range(5)]
    assert len({r.filename for r in records}) == 5 and len({r.report_id for r in records}) == 5
    assert len(list(app.repository.reports_dir.glob("*.pdf"))) == 5


def test_existing_report_is_never_overwritten(tmp_path):
    first = PDFReportGenerator.write_unique(tmp_path, "report", b"%PDF-first")
    second = PDFReportGenerator.write_unique(tmp_path, "report", b"%PDF-second")
    third = PDFReportGenerator.write_unique(tmp_path, "report", b"%PDF-third")
    assert (first.name, second.name, third.name) == ("report.pdf", "report_1.pdf", "report_2.pdf")
    assert first.read_bytes() == b"%PDF-first" and second.read_bytes() == b"%PDF-second"


def test_unwritable_reports_location_gives_a_friendly_error(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(ReportGenerationError, match="Could not save"):
        PDFReportGenerator.write_unique(blocker / "reports", "r", b"x")


def test_generated_reports_are_listed_for_the_previous_reports_screen(app, confirmed_trip, home_budget):
    trip = app.generate_trip_report()
    app.budgets.confirm_budget(home_budget.budget_id)
    budget = app.generate_budget_report(home_budget.budget_id)
    listed = app.reports.list_reports()
    assert [r["report_id"] for r in listed] == [budget.report_id, trip.report_id]      # newest first
    assert all(r["exists"] for r in listed)
    (app.repository.reports_dir / trip.filename).unlink()
    assert {r["report_id"]: r["exists"] for r in app.reports.list_reports()}[trip.report_id] is False


def test_pdf_still_created_when_indexing_the_reference_fails(app, confirmed_trip, monkeypatch):
    monkeypatch.setattr(app.repository, "add_report_reference", lambda ref: (_ for _ in ()).throw(DataError("x")))
    assert app.generate_trip_report().path.endswith(".pdf")


# ---- invalid input / configuration ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [None, {}, {"title": "x"}, "text", 5])
def test_invalid_report_data_is_rejected(bad):
    pdf = PDFReportGenerator(DeveloperConfig.from_dict(DEVELOPER))
    for build in (pdf.build_trip_pdf, pdf.build_budget_pdf):
        with pytest.raises(ReportGenerationError, match="Invalid report data"):
            build(bad)


def test_incomplete_report_data_gives_report_error_not_a_crash():
    pdf = PDFReportGenerator(DeveloperConfig.from_dict(DEVELOPER))
    with pytest.raises(ReportGenerationError, match="PDF generation failed"):
        pdf.build_trip_pdf({"report_id": "X"})            # has an ID but none of the content


@pytest.mark.parametrize("bad_plan", [None, "plan", {"a": 1}])
def test_invalid_plan_object_is_rejected(app, bad_plan):
    with pytest.raises(ReportGenerationError, match="Invalid trip data"):
        app.reports.generate_trip_pdf(bad_plan)


def test_invalid_budget_object_is_rejected(app):
    with pytest.raises(ReportGenerationError, match="Invalid budget data"):
        app.reports.generate_budget_pdf(None)


def test_tampered_breakdown_is_rejected_before_pdf(app, confirmed_trip):
    confirmed_trip.breakdown.total += 1                   # totals no longer add up
    with pytest.raises(ReportGenerationError, match="Invalid trip data"):
        app.generate_trip_report()


def test_pdf_requires_developer_information(dirs, trip_values):
    from services.smart_life_planner import SmartLifePlanner
    (dirs["config"] / "developer.json").unlink()
    app = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    app.planner.start_plan(**trip_values())
    app.planner.confirm()
    with pytest.raises(ConfigError):
        app.generate_trip_report()
    assert not dirs["reports"].exists() or list(dirs["reports"].glob("*.pdf")) == []


def test_special_characters_in_text_do_not_break_the_pdf(app):
    budget = app.budgets.create_budget("2026-11", "Home & Kitchen", 10_000, {"Tea & Snacks (R&D)": 100})
    app.budgets.add_expense(budget.budget_id, 50, "Tea & Snacks (R&D)", "café <b>bold</b> & more", "2026-11-05")
    app.budgets.confirm_budget(budget.budget_id)
    assert "Tea & Snacks (R&D)" in full_text(app.generate_budget_report(budget.budget_id).path)


def test_developer_name_with_markup_characters_is_escaped(dirs, trip_values):
    from services.smart_life_planner import SmartLifePlanner
    (dirs["config"] / "developer.json").write_text(json.dumps({**DEVELOPER, "developer_name": "A & B <Dev>"}))
    app = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    app.planner.start_plan(**trip_values())
    app.planner.confirm()
    assert "A & B <Dev>" in pages_text(app.generate_trip_report().path)[0]
