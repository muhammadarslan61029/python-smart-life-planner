"""SmartLifePlanner: the application facade that wires every service together.

User interfaces (console menu and web dashboard) talk to this one object, so
all business rules stay in the services and the UI layers stay thin.
"""
from __future__ import annotations

import os
from pathlib import Path

from services.activity_log import ActivityLog
from services.budget_manager import MonthlyBudgetManager
from services.feasibility_checker import TripFeasibilityChecker
from services.itinerary import ItineraryGenerator
from services.report_generator import ReportGenerator
from services.trip_calculator import TripCostCalculator
from services.trip_optimizer import TripOptimizer
from services.trip_planner import TripPlanner
from utils.data_manager import DataManager
from utils.errors import ConfigError
from utils.time_utils import now_local, timezone_name, today_str

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class SmartLifePlanner:
    def __init__(self, data_dir=None, reports_dir=None, config_dir=None):
        data_dir = data_dir or os.environ.get("SLP_DATA_DIR") or PROJECT_ROOT / "data"
        reports_dir = reports_dir or os.environ.get("SLP_REPORTS_DIR") or PROJECT_ROOT / "reports"
        config_dir = config_dir or os.environ.get("SLP_CONFIG_DIR") or PROJECT_ROOT / "config"

        self.repository = DataManager(data_dir, reports_dir, config_dir)
        self.activity_log = ActivityLog()
        self.catalog = self.repository.load_catalog()
        self.calculator = TripCostCalculator(self.catalog.emergency_percent, self.catalog.departure_factors)
        self.checker = TripFeasibilityChecker()
        self.optimizer = TripOptimizer(self.catalog.destinations, self.calculator, self.checker)
        self.planner = TripPlanner(self.catalog, self.calculator, self.checker, self.optimizer,
                                   ItineraryGenerator(), self.repository, self.activity_log)
        self.budgets = MonthlyBudgetManager(self.repository, self.activity_log)

        self.warnings: list[str] = []
        try:
            self.developer = self.repository.load_developer_config()
            if self.developer.is_placeholder:
                self.warnings.append(
                    "Developer information still contains template placeholders. Edit config/developer.json "
                    "with your real GitHub username before submitting.")
        except ConfigError as exc:
            self.developer = None
            self.warnings.append(f"{exc} PDF reports are disabled until this is fixed.")
        self.reports = ReportGenerator(self.developer, self.repository, self.repository.reports_dir)

        self.warnings = (self.repository.warnings + self.planner.load_warnings
                         + self.budgets.load_warnings + self.warnings)
        self.activity_log.record("System", "Application started", f"{today_str()} {timezone_name()}")

    # ---- convenience used by both UIs ------------------------------------------------------
    def developer_info(self) -> dict:
        if self.developer is None:
            return {"available": False}
        return {"available": True, "placeholder": self.developer.is_placeholder,
                **self.developer.to_dict()}

    def generate_trip_report(self, plan_id: str | None = None):
        """PDF for a CONFIRMED trip (the selected one when no ID is given)."""
        plan = self.planner.select_saved(plan_id) if plan_id else self.planner.confirmed_plan
        if plan is None:
            from utils.errors import NotConfirmedError
            raise NotConfirmedError("Please confirm a trip plan before generating its PDF.")
        record = self.reports.generate_trip_pdf(plan)
        self.activity_log.record("Report", "Trip PDF generated", record.filename)
        return record

    def generate_budget_report(self, budget_id: str):
        record = self.reports.generate_budget_pdf(self.budgets.get_budget(budget_id))
        self.activity_log.record("Report", "Budget PDF generated", record.filename)
        return record

    def dashboard_summary(self) -> dict:
        now = now_local()
        budgets = self.budgets.list_budgets()
        latest = budgets[0].summary() if budgets else None
        current = self.planner.current_plan
        trips = self.planner.saved_plans()
        return {
            "date": today_str(now), "time": now.strftime("%H:%M"), "timezone": timezone_name(now),
            "budget": latest, "budget_count": len(budgets), "trip_count": len(trips),
            "recent_transactions": [
                {"budget_id": bid, **expense.to_dict()} for bid, expense in self.budgets.recent_expenses(6)],
            "saved_trips": [{
                "plan_id": p.plan_id, "destination": p.request.destination, "travellers": p.request.travellers,
                "days": p.request.days, "nights": p.request.nights, "total": p.breakdown.total,
                "status": p.breakdown.status, "confirmed_at": p.confirmed_at} for p in trips[-5:]][::-1],
            "trip_summary": None if current is None else {
                "plan_id": current.plan_id, "destination": current.request.destination,
                "total": current.breakdown.total, "budget": current.breakdown.budget,
                "status": current.breakdown.status, "confirmed": current.confirmed,
                "has_pending_changes": self.planner.has_pending_changes},
            "recent_activity": [r._asdict() for r in self.activity_log.recent(8)],
            "warnings": list(self.warnings),
        }
