"""ReportGenerator: turns confirmed plans/budgets into report data and PDF files.

It is the guard that enforces "no PDF before confirmation", and it builds the
report data straight from the application's own objects so PDF numbers always
match what the application calculated.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from models.budget import Budget
from models.developer import DeveloperConfig
from models.trip import TripPlan
from pdf.pdf_generator import PDFReportGenerator
from utils.calculations import format_pkr, money
from utils.errors import ConfigError, DataError, NotConfirmedError, ReportGenerationError
from utils.time_utils import generate_report_id, now_local, time_str, timestamp_iso, timezone_name

TRIP_DISCLAIMER = ("All costs are rough planning estimates, not guaranteed market prices. Real prices change "
                   "with season, availability and fuel costs. Please confirm current prices before booking.")


@dataclass
class ReportRecord:
    report_id: str
    kind: str            # "trip" or "budget"
    title: str
    subject: str
    source_id: str
    filename: str
    path: str
    created_at: str

    def to_dict(self) -> dict:
        return {"report_id": self.report_id, "kind": self.kind, "title": self.title,
                "subject": self.subject, "source_id": self.source_id, "filename": self.filename,
                "path": self.path, "created_at": self.created_at}


class ReportGenerator:
    def __init__(self, developer: DeveloperConfig | None, repository=None, reports_dir=None):
        self.developer = developer
        self.repository = repository
        self.reports_dir = Path(reports_dir) if reports_dir else (
            repository.reports_dir if repository is not None else Path("reports"))
        self.pdf = PDFReportGenerator(developer)

    # ---- report data -------------------------------------------------------------------------
    @staticmethod
    def _stamp(now) -> dict:
        now = now or now_local()
        return {"generated_at": timestamp_iso(now), "generated_date": now.strftime("%Y-%m-%d"),
                "generated_time": time_str(now), "timezone": timezone_name(now), "_now": now}

    def trip_report_data(self, plan: TripPlan, now=None) -> dict:
        if not isinstance(plan, TripPlan):
            raise ReportGenerationError("Invalid trip data: there is no trip plan to report on.")
        if not plan.confirmed:
            raise NotConfirmedError("Please review and confirm the trip plan before generating its PDF.")
        try:
            plan.breakdown.verify()
        except DataError as exc:
            raise ReportGenerationError(f"Invalid trip data: {exc}") from exc
        b, r = plan.breakdown, plan.request
        stamp = self._stamp(now)
        report_id = generate_report_id("TRIPRPT", stamp.pop("_now"))
        per = lambda total, count: money(total / count) if count else 0  # noqa: E731
        costs = [
            ("Transportation", f"{b.travellers} traveller(s) x {format_pkr(per(b.transportation, b.travellers))} "
                               f"({b.transport_mode})", b.transportation),
            ("Accommodation",
             (f"{b.rooms} room(s) x {b.nights} night(s) x "
              f"{format_pkr(per(b.accommodation, b.rooms * b.nights))} ({b.accommodation_type})")
             if b.nights > 0 else "Zero-night trip: no accommodation needed", b.accommodation),
            ("Food", f"{b.travellers} traveller(s) x {b.days} day(s) x "
                     f"{format_pkr(per(b.food, b.travellers * b.days))}", b.food),
            ("Activities", f"{b.travellers} traveller(s) x {format_pkr(per(b.activities, b.travellers))}",
             b.activities),
            ("Miscellaneous", f"{b.travellers} traveller(s) x {b.days} day(s) x "
                              f"{format_pkr(per(b.miscellaneous, b.travellers * b.days))}", b.miscellaneous),
        ]
        explanation = {
            "Within Budget": f"The estimated cost is below the available budget with {format_pkr(b.remaining)} to spare.",
            "Exactly Within Budget": "The estimated cost equals the available budget exactly.",
            "Over Budget": f"The estimated cost exceeds the available budget by {format_pkr(b.shortage)}.",
        }.get(b.status, "")
        return {
            "kind": "trip", "title": "Pakistan Trip Plan", "report_id": report_id, **stamp,
            "plan_id": plan.plan_id, "revision": plan.revision,
            "details": [
                ("Destination", b.destination), ("Departure city", r.departure_city),
                ("Number of travellers", str(b.travellers)),
                ("Duration", f"{b.days} day(s) / {b.nights} night(s)"),
                ("Travel category", r.travel_category),
                ("Transportation preference", f"{b.transport_mode} (requested: {r.transport_preference})"),
                ("Accommodation preference", f"{b.accommodation_type} (requested: {r.accommodation_preference})"
                 + (f", {b.rooms} room(s)" if b.nights > 0 else ", none needed")),
                ("Trip plan ID", plan.plan_id), ("Confirmed at", plan.confirmed_at or "-"),
            ],
            "costs": costs, "subtotal": b.subtotal, "emergency_percent": b.emergency_percent,
            "emergency_allowance": b.emergency_allowance, "total": b.total,
            "cost_per_person": b.cost_per_person, "budget": b.budget, "remaining": b.remaining,
            "shortage": b.shortage, "status": b.status, "status_message": explanation,
            "itinerary": [d.to_dict() for d in plan.itinerary], "disclaimer": TRIP_DISCLAIMER,
        }

    def budget_report_data(self, budget: Budget, now=None) -> dict:
        if not isinstance(budget, Budget):
            raise ReportGenerationError("Invalid budget data: there is no budget to report on.")
        if not budget.confirmed:
            raise NotConfirmedError("Please review and confirm the monthly budget before generating its PDF.")
        stamp = self._stamp(now)
        report_id = generate_report_id("BUDRPT", stamp.pop("_now"))
        summary = budget.summary()
        rows = [r._asdict() for r in budget.category_rows()]
        expenses = sorted((e.to_dict() for e in budget.expenses), key=lambda e: (e["date"], e["expense_id"]))
        return {
            "kind": "budget", "title": "Monthly Financial Report", "report_id": report_id, **stamp,
            "budget_id": budget.budget_id, "month": budget.month, "budget_type": budget.budget_type,
            "total_available": summary["total_available"], "total_planned": summary["total_planned"],
            "total_actual": summary["total_actual"],
            "total_difference": money(summary["total_planned"] - summary["total_actual"]),
            "remaining_balance": summary["remaining_balance"], "savings": summary["savings"],
            "savings_percentage": summary["savings_percentage"], "unallocated": summary["unallocated"],
            "over_allocated": summary["over_allocated"], "overspent": summary["overspent_categories"],
            "overall_overspend": summary["overall_overspend"], "rows": rows, "expenses": expenses,
        }

    # ---- PDF generation ---------------------------------------------------------------------------
    def _require_developer(self) -> None:
        if self.developer is None:
            raise ConfigError("Developer information is missing, so a PDF cannot be generated.")

    def _finish(self, data: dict, kind: str, subject: str, source_id: str, content: bytes) -> ReportRecord:
        prefix = "trip_report" if kind == "trip" else "budget_report"
        path = self.pdf.write_unique(self.reports_dir, f"{prefix}_{data['report_id']}", content)
        record = ReportRecord(report_id=data["report_id"], kind=kind, title=data["title"], subject=subject,
                              source_id=source_id, filename=path.name, path=str(path),
                              created_at=data["generated_at"])
        if self.repository is not None:
            try:
                self.repository.add_report_reference(record.to_dict())
            except DataError:
                pass  # the PDF exists; failing to index it must not lose the report
        return record

    def generate_trip_pdf(self, plan: TripPlan) -> ReportRecord:
        self._require_developer()
        data = self.trip_report_data(plan)
        content = self.pdf.build_trip_pdf(data)
        return self._finish(data, "trip", f"{plan.breakdown.destination} ({plan.breakdown.days}D/"
                                          f"{plan.breakdown.nights}N)", plan.plan_id, content)

    def generate_budget_pdf(self, budget: Budget) -> ReportRecord:
        self._require_developer()
        data = self.budget_report_data(budget)
        content = self.pdf.build_budget_pdf(data)
        return self._finish(data, "budget", f"{budget.budget_type} {budget.month}", budget.budget_id, content)

    # ---- listing --------------------------------------------------------------------------------------
    def list_reports(self) -> list:
        """Previously generated reports (newest first) with a flag showing if the file still exists."""
        if self.repository is None:
            return []
        reports = []
        for raw in self.repository.load_report_index():
            path = Path(str(raw.get("path", "")))
            reports.append({**raw, "exists": path.exists()})
        return list(reversed(reports))
