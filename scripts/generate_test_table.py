"""Run real scenarios through the application and print the README test-case table (Markdown).

Each row executes the actual application code in a temporary folder and compares the OBSERVED result with the
expected value worked out by hand (see tests/conftest.py).  Nothing is typed in by hand: status = PASS only when the
observed result equals the expected one.   Usage:  python scripts/generate_test_table.py > docs/sample_outputs/test_case_table.md
"""
import json, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from services.smart_life_planner import SmartLifePlanner
from utils.errors import SmartPlannerError, NotConfirmedError

BASE = dict(budget=200_000, travellers=4, destination="Murree", departure_city="Lahore", days=3, nights=2,
            travel_category="Standard", transport_preference="Auto", accommodation_preference="Auto", destination_type="Any")


def fresh():
    tmp = Path(tempfile.mkdtemp(prefix="slp-table-"))
    (tmp / "data").mkdir(); (tmp / "config").mkdir()
    shutil.copy(ROOT / "data/destinations.json", tmp / "data/destinations.json")
    (tmp / "data/trips.json").write_text('{"trips": []}'); (tmp / "data/budgets.json").write_text('{"budgets": []}')
    (tmp / "config/developer.json").write_text(json.dumps({"developer_name": "Demo", "github_username": "demo-user", "email": "demo@example.com"}))
    return tmp, SmartLifePlanner(tmp / "data", tmp / "reports", tmp / "config")


def err(fn):
    try:
        fn(); return "no error raised"
    except SmartPlannerError as exc:
        return f"{type(exc).__name__}: {exc}"


def budget(app, total=100_000, planned=None):
    return app.budgets.create_budget("2026-11", "Home & Kitchen", total, planned or {"Grocery": 30_000, "Rent": 40_000})


def pdf_pages(path):
    from pypdf import PdfReader
    return [p.extract_text() for p in PdfReader(str(path)).pages]


CASES = []
def case(cid, desc, inp, expected):
    def deco(fn):
        CASES.append((cid, desc, inp, expected, fn)); return fn
    return deco


# ------------------------------------------------------------------ trip planner
@case("TP-01", "Normal trip total (hand-calculated)", "Murree, 4 travellers, 3 days/2 nights, Standard, from Lahore", "Total PKR 106,480; PKR 26,620 per person")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**BASE)).breakdown
    return f"Total PKR {b.total:,}; PKR {b.cost_per_person:,.0f} per person", b.total == 106_480 and b.cost_per_person == 26_620

@case("TP-02", "Transportation = cost x travellers", "Murree Private Car PKR 5,500 x 4", "PKR 22,000")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**BASE)).breakdown
    return f"PKR {b.transportation:,}", b.transportation == 22_000

@case("TP-03", "Rooms = ceiling(travellers / capacity)", "5 travellers, Murree room capacity 4", "2 rooms")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**{**BASE, "travellers": 5})).breakdown
    return f"{b.rooms} rooms", b.rooms == 2

@case("TP-04", "Zero-night trip has zero accommodation", "3 days / 0 nights", "Accommodation PKR 0")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**{**BASE, "nights": 0})).breakdown
    return f"Accommodation PKR {b.accommodation:,}", b.accommodation == 0

@case("TP-05", "Budget exactly equal to cost", "Budget PKR 106,480", "Exactly Within Budget, remaining PKR 0")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**{**BASE, "budget": 106_480})).breakdown
    return f"{b.status}, remaining PKR {b.remaining:,.0f}", b.status == "Exactly Within Budget" and b.remaining == 0

@case("TP-06", "Budget PKR 1 below cost", "Budget PKR 106,479", "Over Budget, shortage PKR 1")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**{**BASE, "budget": 106_479})).breakdown
    return f"{b.status}, shortage PKR {b.shortage:,.0f}", b.status == "Over Budget" and b.shortage == 1

@case("TP-07", "Budget PKR 1 above cost", "Budget PKR 106,481", "Within Budget, remaining PKR 1")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**{**BASE, "budget": 106_481})).breakdown
    return f"{b.status}, remaining PKR {b.remaining:,.0f}", b.status == "Within Budget" and b.remaining == 1

@case("TP-08", "Emergency allowance makes plan unaffordable", "Budget = subtotal PKR 96,800 (10% emergency not covered)", "Over Budget, shortage PKR 9,680")
def _(app):
    b = app.planner.evaluate(app.planner.build_request(**{**BASE, "budget": 96_800})).breakdown
    return f"{b.status}, shortage PKR {b.shortage:,.0f}", b.status == "Over Budget" and b.shortage == 9_680

def _invalid(field, values):
    def run(app):
        out = [err(lambda v=v: app.planner.build_request(**{**BASE, field: v})) for v in values]
        return "; ".join(o.split(":")[0] for o in out), all(o != "no error raised" for o in out)
    return run
case("TP-09", "Invalid budgets rejected", "'', 'abc', 0, -5", "ValidationError for every value")(_invalid("budget", ["", "abc", 0, -5]))
case("TP-10", "Invalid traveller counts rejected", "0, -2, 'x', 51 (max 50)", "ValidationError for every value")(_invalid("travellers", [0, -2, "x", 51]))
case("TP-11", "Invalid days rejected", "0, -1, 'x', 31 (max 30)", "ValidationError for every value")(_invalid("days", [0, -1, "x", 31]))

@case("TP-12", "Nights greater than days / negative nights rejected", "3 days, 4 nights; 3 days, -1 nights", "ValidationError for both")
def _(app):
    out = [err(lambda: app.planner.build_request(**{**BASE, "nights": n})) for n in (4, -1)]
    return "; ".join(o.split(":")[0] for o in out), all(o != "no error raised" for o in out)

@case("TP-13", "Unknown destination rejected", "Destination 'Atlantis'", "Clear error message, no crash")
def _(app):
    o = err(lambda: app.planner.build_request(**{**BASE, "destination": "Atlantis"})); return o[:90], o.startswith(("NotFoundError", "ValidationError"))

@case("TP-14", "Alternatives are recalculated and all fit the budget", "Hunza, 5 travellers, 5d/4n, budget PKR 320,000", "Every ranked alternative total <= budget")
def _(app):
    rep = app.planner.recommend(app.planner.build_request(**{**BASE, "destination": "Hunza", "travellers": 5, "days": 5, "nights": 4, "budget": 320_000}))
    alts = [a.breakdown.total for a in rep.ranked]
    return f"{len(alts)} alternatives, max total PKR {max(alts):,}", bool(alts) and all(t <= 320_000 for t in alts)

@case("TP-15", "No affordable destination", "Budget PKR 1,000, 4 travellers", "No alternatives recommended, clear explanation")
def _(app):
    rep = app.planner.recommend(app.planner.build_request(**{**BASE, "budget": 1_000}))
    return f"{len(rep.ranked)} alternatives; destinations fitting: {len(rep.destination_options and [a for a in rep.destination_options])}", len(rep.ranked) == 0

@case("TP-16", "Multiple parameters changed together", "Travellers 4->6, days 3->4, nights 2->3, budget 300,000", "Draft total recalculated to PKR 218,460; confirmed plan untouched")
def _(app):
    app.planner.start_plan(**BASE); app.planner.confirm()
    draft = app.planner.modify(travellers=6, days=4, nights=3, budget=300_000)
    return f"Draft total PKR {draft.breakdown.total:,}; confirmed still PKR {app.planner.confirmed_plan.breakdown.total:,}", draft.breakdown.total == 218_460 and app.planner.confirmed_plan.breakdown.total == 106_480

@case("TP-17", "Cancelled change keeps previous plan", "Modify budget then cancel", "Confirmed plan unchanged, no pending changes")
def _(app):
    app.planner.start_plan(**BASE); app.planner.confirm(); app.planner.modify(travellers=9); app.planner.cancel()
    return f"travellers={app.planner.confirmed_plan.request.travellers}, pending={app.planner.has_pending_changes}", app.planner.confirmed_plan.request.travellers == 4 and not app.planner.has_pending_changes

@case("TP-18", "Confirmed change is saved to JSON", "Modify travellers to 6, confirm, reload app", "Saved plan has 6 travellers after restart")
def _(app):
    app.planner.start_plan(**BASE); app.planner.confirm(); app.planner.modify(travellers=6); app.planner.confirm()
    app2 = SmartLifePlanner(app.repository.data_dir, app.repository.reports_dir, app.repository.config_dir)
    n = [p.request.travellers for p in app2.planner.saved_plans()]
    return f"saved travellers: {n}", 6 in n

# ------------------------------------------------------------------ budget manager
@case("BM-01", "Create valid monthly budget", "2026-11, Home & Kitchen, PKR 100,000", "Budget created with default categories")
def _(app):
    b = budget(app); return f"{b.budget_type}, {len(b.categories)} categories", b.total_available == 100_000 and len(b.categories) == 11

@case("BM-02", "Invalid budget amounts rejected", "0, -500, 'abc', ''", "ValidationError for every value")
def _(app):
    out = [err(lambda v=v: app.budgets.create_budget("2026-11", "Home & Kitchen", v)) for v in (0, -500, "abc", "")]
    return "; ".join(o.split(":")[0] for o in out), all(o != "no error raised" for o in out)

@case("BM-03", "Duplicate category rejected", "Add 'Grocery' again", "DuplicateError")
def _(app):
    b = budget(app); o = err(lambda: app.budgets.add_category(b.budget_id, "grocery", 10)); return o.split(":")[0], o.startswith("DuplicateError")

@case("BM-04", "Custom category accepted, invalid rejected", "'Pets' vs '123'", "Pets added; '123' rejected")
def _(app):
    b = budget(app); app.budgets.add_category(b.budget_id, "Pets", 2_000); o = err(lambda: app.budgets.add_category(b.budget_id, "123", 1))
    return f"Pets in categories: {'Pets' in b.categories}; '123' -> {o.split(':')[0]}", "Pets" in b.categories and o.startswith("ValidationError")

@case("BM-05", "Totals, remaining balance, savings %", "Planned 70,000; actual 38,500 + 40,000", "Planned 70,000, actual 78,500, remaining 21,500, savings 21.5%")
def _(app):
    b = budget(app); app.budgets.add_expense(b.budget_id, 38_500, "Grocery", "x", "2026-11-03"); app.budgets.add_expense(b.budget_id, 40_000, "Rent", "y", "2026-11-01")
    s = app.budgets.analysis(b.budget_id).summary
    return f"planned {s['total_planned']:,}, actual {s['total_actual']:,}, remaining {s['remaining_balance']:,}, savings {s['savings_percentage']}%", (s['total_planned'], s['total_actual'], s['remaining_balance'], s['savings_percentage']) == (70_000, 78_500, 21_500, 21.5)

@case("BM-06", "Category overspending detected", "Grocery planned 30,000, spent 38,500", "Grocery flagged, over by 8,500")
def _(app):
    b = budget(app); app.budgets.add_expense(b.budget_id, 38_500, "Grocery", "x", "2026-11-03")
    rows = [r for r in b.category_rows() if r.category == "Grocery"][0]
    return f"{rows.status}, difference {rows.difference:,}", rows.status == "Over budget" and rows.difference == -8_500

@case("BM-07", "Overall overspending", "Total 10,000; spend 12,000", "Overall overspend 2,000, savings 0 or negative flagged")
def _(app):
    b = app.budgets.create_budget("2026-11", "Home & Kitchen", 10_000, {"Rent": 5_000}); app.budgets.add_expense(b.budget_id, 12_000, "Rent", "big", "2026-11-02")
    return f"overall overspend PKR {b.overall_overspend:,}", b.overall_overspend == 2_000

@case("BM-08", "Zero savings / all money allocated", "Planned = total 100,000, spent 100,000", "Savings 0, unallocated 0")
def _(app):
    b = app.budgets.create_budget("2026-11", "Home & Kitchen", 100_000, {"Rent": 100_000}); app.budgets.add_expense(b.budget_id, 100_000, "Rent", "all", "2026-11-02")
    return f"savings {b.savings:,}, unallocated {b.unallocated:,}", b.savings == 0 and b.unallocated == 0

@case("BM-09", "Planned amounts exceed budget", "Planned 120,000 on 100,000", "Flagged as over-allocated (no crash)")
def _(app):
    b = app.budgets.create_budget("2026-11", "Home & Kitchen", 100_000, {"Rent": 120_000}); return f"over-allocated={b.is_over_allocated}", b.is_over_allocated

@case("BM-10", "Update / delete nonexistent expense", "ID 'EXP-999'", "NotFoundError for both")
def _(app):
    b = budget(app); o = [err(lambda: app.budgets.update_expense(b.budget_id, "EXP-999", amount=5)), err(lambda: app.budgets.delete_expense(b.budget_id, "EXP-999"))]
    return "; ".join(x.split(":")[0] for x in o), all(x.startswith("NotFoundError") for x in o)

@case("BM-11", "Duplicate and negative/non-numeric expenses", "Same ID twice; -50; 'abc'", "DuplicateError; ValidationError; ValidationError")
def _(app):
    b = budget(app); app.budgets.add_expense(b.budget_id, 10, "Grocery", "a", "2026-11-02", "E1")
    o = [err(lambda: app.budgets.add_expense(b.budget_id, 10, "Grocery", "b", "2026-11-02", "E1")), err(lambda: app.budgets.add_expense(b.budget_id, -50, "Grocery", "c", "2026-11-02")), err(lambda: app.budgets.add_expense(b.budget_id, "abc", "Grocery", "d", "2026-11-02"))]
    return "; ".join(x.split(":")[0] for x in o), [x.split(":")[0] for x in o] == ["DuplicateError", "ValidationError", "ValidationError"]

@case("BM-12", "No expense records", "Budget with zero expenses", "Actual 0, savings = total available")
def _(app):
    b = budget(app); s = b.summary(); return f"actual {s['total_actual']}, savings {s['savings']:,}", s["total_actual"] == 0 and s["savings"] == 100_000

# ------------------------------------------------------------------ persistence & files
@case("FP-01", "Budgets saved and reloaded", "Create budget + expense, restart app", "Same budget and expense after restart")
def _(app):
    b = budget(app); app.budgets.add_expense(b.budget_id, 500, "Grocery", "s", "2026-11-03")
    app2 = SmartLifePlanner(app.repository.data_dir, app.repository.reports_dir, app.repository.config_dir)
    r = app2.budgets.get_budget(b.budget_id); return f"{len(r.expenses)} expense(s), actual {r.total_actual}", len(r.expenses) == 1 and r.total_actual == 500

@case("FP-02", "Corrupted budgets.json handled", "budgets.json = '{not json'", "App starts with empty budgets and a warning")
def _(app):
    (app.repository.data_dir / "budgets.json").write_text("{not json")
    app2 = SmartLifePlanner(app.repository.data_dir, app.repository.reports_dir, app.repository.config_dir)
    return f"{len(app2.budgets.list_budgets())} budgets, {len(app2.warnings)} warning(s)", app2.budgets.list_budgets() == [] and bool(app2.warnings)

@case("FP-03", "Missing / empty data files", "Delete trips.json, empty budgets.json", "App starts normally with empty records")
def _(app):
    (app.repository.data_dir / "trips.json").unlink(); (app.repository.data_dir / "budgets.json").write_text("")
    app2 = SmartLifePlanner(app.repository.data_dir, app.repository.reports_dir, app.repository.config_dir)
    return f"{len(app2.planner.saved_plans())} trips, {len(app2.budgets.list_budgets())} budgets", app2.planner.saved_plans() == [] and app2.budgets.list_budgets() == []

# ------------------------------------------------------------------ PDF
@case("PDF-01", "PDF refused before confirmation", "Generate trip PDF for an unconfirmed draft", "NotConfirmedError, no file created")
def _(app):
    app.planner.start_plan(**BASE); o = err(app.generate_trip_report); return o.split(":")[0], o.startswith("NotConfirmedError")

@case("PDF-02", "Trip PDF contents, footer on every page", "Confirmed 30-day trip (multi-page)", "Every page shows GitHub, email, report ID and page number")
def _(app):
    app.planner.start_plan(**{**BASE, "days": 30, "nights": 29, "budget": 5_000_000}); app.planner.confirm(); rec = app.generate_trip_report()
    pages = pdf_pages(rec.path)
    ok = len(pages) >= 2 and all("demo-user" in t and "demo@example.com" in t and f"Page {i} of {len(pages)}" in t for i, t in enumerate(pages, 1))
    return f"{len(pages)} pages; footer on all: {ok}", ok

@case("PDF-03", "PDF figures match application calculation", "Murree reference trip", "PDF shows PKR 106,480 and PKR 26,620")
def _(app):
    app.planner.start_plan(**BASE); app.planner.confirm(); text = " ".join(pdf_pages(app.generate_trip_report().path))
    return "PKR 106,480 and PKR 26,620 present: " + str("PKR 106,480" in text and "PKR 26,620" in text), "PKR 106,480" in text and "PKR 26,620" in text

@case("PDF-04", "Missing reports folder is created; no overwrite", "Generate two PDFs in the same second", "Folder created, two distinct files")
def _(app):
    app.planner.start_plan(**BASE); app.planner.confirm(); a = app.generate_trip_report(); b = app.generate_trip_report()
    return f"{a.filename != b.filename and Path(a.path).exists() and Path(b.path).exists()} (2 distinct files)", a.filename != b.filename and Path(a.path).exists() and Path(b.path).exists()

@case("PDF-05", "Monthly budget PDF after confirmation", "Confirmed Home & Kitchen budget", "PDF contains report title, budget type and remaining balance")
def _(app):
    b = budget(app); app.budgets.add_expense(b.budget_id, 38_500, "Grocery", "x", "2026-11-03"); app.budgets.confirm_budget(b.budget_id)
    text = " ".join(pdf_pages(app.generate_budget_report(b.budget_id).path)); want = ["Monthly Financial Report", "Home & Kitchen", "PKR 61,500"]
    return "all present" if all(w in text for w in want) else "missing", all(w in text for w in want)


def main():
    rows, failures = [], 0
    for cid, desc, inp, expected, fn in CASES:
        tmp, app = fresh()
        try:
            actual, ok = fn(app)
        except Exception as exc:                       # a crash is a FAIL, reported honestly
            actual, ok = f"CRASH {type(exc).__name__}: {exc}", False
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        failures += not ok
        esc = lambda t: str(t).replace("|", "\\|").replace("\n", " ")
        rows.append(f"| {cid} | {esc(desc)} | {esc(inp)} | {esc(expected)} | {esc(actual)} | {'PASS' if ok else 'FAIL'} |")
    print("| Test Case ID | Description | Input | Expected Result | Actual Result | Status |\n|---|---|---|---|---|---|")
    print("\n".join(rows))
    print(f"\n<!-- {len(CASES) - failures}/{len(CASES)} scenario rows passed -->")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
