"""Capture genuine screenshots of the running Smart Life Planner web dashboard.

Starts the real server (python main.py --gui) against a TEMPORARY copy of the data, drives it through its HTTP API
and the real UI with Playwright, and saves PNGs to docs/screenshots/ plus sample PDFs to docs/sample_reports/.
Your real data/ folder is never touched.   Usage:  python scripts/capture_screenshots.py
"""
import json, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "docs" / "screenshots"
SAMPLES = ROOT / "docs" / "sample_reports"
PORT = 8791
BASE = f"http://127.0.0.1:{PORT}"


def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def seed_budget():
    b = call("POST", "/api/budgets", {"month": "2026-11", "budget_type": "Home & Kitchen", "total_available": 120000,
             "planned": {"Grocery": 35000, "Electricity": 12000, "Gas": 3000, "Water": 1500, "Internet": 3500,
                         "Rent": 40000, "Kitchen Supplies": 4000, "Medical Expenses": 6000, "Transportation": 8000,
                         "Emergency Savings": 5000, "Other Expenses": 2000}})
    bid = b["budget"]["budget_id"] if "budget" in b else b["summary"]["budget_id"]
    for amount, cat, desc, date in [(38500, "Grocery", "Monthly ration + fruit", "2026-11-03"), (40000, "Rent", "November rent", "2026-11-01"),
                                    (14200, "Electricity", "WAPDA bill (heater use)", "2026-11-12"), (2800, "Gas", "SNGPL bill", "2026-11-14"),
                                    (3500, "Internet", "Fibre package", "2026-11-05"), (9300, "Transportation", "Fuel and rickshaw", "2026-11-18"),
                                    (2500, "Medical Expenses", "Pharmacy", "2026-11-20")]:
        call("POST", f"/api/budgets/{bid}/expenses", {"amount": amount, "category": cat, "description": desc, "date": date})
    return bid


def main():
    SHOTS.mkdir(parents=True, exist_ok=True); SAMPLES.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="slp-demo-"))
    (tmp / "data").mkdir(); (tmp / "config").mkdir()
    shutil.copy(ROOT / "data/destinations.json", tmp / "data/destinations.json")
    shutil.copy(ROOT / "config/developer.json", tmp / "config/developer.json")
    (tmp / "data/trips.json").write_text('{"trips": []}'); (tmp / "data/budgets.json").write_text('{"budgets": []}')
    srv = subprocess.Popen([sys.executable, str(ROOT / "main.py"), "--gui", "--no-browser", "--port", str(PORT),
                            "--data-dir", str(tmp / "data"), "--reports-dir", str(tmp / "reports"), "--config-dir", str(tmp / "config")],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try: call("GET", "/api/summary"); break
            except Exception: time.sleep(0.2)
        # Trip 1: affordable, confirmed -> PDF.   Trip 2: over budget -> alternatives (kept as the current draft).
        base = dict(budget=250000, travellers=4, destination="Murree", departure_city="Lahore", days=3, nights=2,
                    travel_category="Standard", transport_preference="Auto", accommodation_preference="Auto", destination_type="Any")
        call("POST", "/api/trip/plan", base); call("POST", "/api/trip/confirm"); call("POST", "/api/trip/pdf")
        over = dict(base, budget=320000, destination="Hunza", travellers=5, days=5, nights=4, departure_city="Lahore")
        call("POST", "/api/trip/plan", over)
        bid = seed_budget()
        call("POST", f"/api/budgets/{bid}/confirm"); call("POST", f"/api/budgets/{bid}/pdf")

        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            page.goto(BASE); page.wait_for_selector(".nav-item")

            def shot(view, name, full=True, before=None):
                page.click(f'.nav-item[data-view="{view}"]'); page.wait_for_timeout(500)
                if before: before(); page.wait_for_timeout(400)
                height = max(900, page.evaluate("document.documentElement.scrollHeight"))
                page.set_viewport_size({"width": 1440, "height": height})     # sidebar spans the whole capture
                page.screenshot(path=str(SHOTS / f"{name}.png"))
                page.set_viewport_size({"width": 1440, "height": 900})
                print("captured", name)

            shot("dashboard", "dashboard")
            shot("trip-dash", "trip_dashboard")
            shot("trip-create", "trip_planner")
            shot("trip-dest", "destination_selection")
            shot("trip-cost", "trip_cost_breakdown")
            shot("trip-feas", "trip_results")
            shot("trip-alts", "recommendations")
            shot("trip-itin", "itinerary")
            # dynamic modification: re-open the saved (confirmed) Murree plan, change several parameters, review - do NOT confirm
            call("POST", "/api/trip/cancel")
            saved = call("GET", "/api/trips")["trips"][0]
            call("POST", f"/api/trips/{saved['plan_id']}/select")
            call("POST", "/api/trip/modify", dict(travellers=6, budget=300000, days=4, nights=3))
            shot("trip-modify", "trip_modification")
            call("POST", "/api/trip/cancel")
            shot("trip-saved", "previous_trips")
            shot("trip-pdf", "trip_pdf_reports")
            shot("bud-dash", "budget_manager")
            shot("bud-type", "budget_type")
            shot("bud-cats", "manage_categories")
            shot("bud-add", "add_expense")
            shot("bud-hist", "expense_management")
            shot("bud-analysis", "expense_analysis")
            shot("bud-savings", "savings_overview")
            shot("bud-over", "overspending_analysis")
            shot("bud-pdf", "budget_pdf_reports")
            shot("reports", "previous_reports")
            shot("developer", "developer_info")
            browser.close()
        for pdf in (tmp / "reports").glob("*.pdf"):
            kind = "trip" if pdf.name.lower().startswith("trip") else "budget"
            shutil.copy(pdf, SAMPLES / f"sample_{kind}_report.pdf"); print("sample pdf", pdf.name)
    finally:
        srv.terminate(); srv.wait(5)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
