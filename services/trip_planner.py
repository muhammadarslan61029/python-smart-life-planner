"""TripPlanner: orchestrates evaluation, modification and the confirm / cancel lifecycle.

State model (this is what guarantees a cancelled change never overwrites a plan):

    confirmed plan  --modify()-->  draft plan  --confirm()-->  new confirmed plan (saved)
                                        |
                                        +--cancel() / discard_unconfirmed()--> draft thrown away,
                                                                              confirmed plan untouched
"""
from __future__ import annotations

from collections import namedtuple
from dataclasses import dataclass, field

from models.destination import DestinationCatalog
from models.trip import REQUEST_FIELDS, TripPlan, TripRequest
from services.activity_log import ActivityLog
from services.feasibility_checker import TripFeasibilityChecker
from services.itinerary import ItineraryGenerator
from services.trip_calculator import TripCostCalculator
from services.trip_optimizer import OptimizationReport, TripOptimizer
from utils.errors import DataError, NotFoundError, ValidationError
from utils.time_utils import generate_report_id, timestamp_iso

FieldChange = namedtuple("FieldChange", "field old new")


@dataclass
class ChangeReview:
    """What a pending modification would change (shown before the user confirms)."""

    is_new_plan: bool
    changes: list
    old_total: int | None
    new_total: int
    difference: int | None
    old_status: str | None
    new_status: str
    old_remaining: float | None = None
    new_remaining: float = 0
    cost_lines: list = field(default_factory=list)   # (label, old, new)

    def to_dict(self) -> dict:
        return {
            "is_new_plan": self.is_new_plan,
            "changes": [c._asdict() for c in self.changes],
            "old_total": self.old_total, "new_total": self.new_total, "difference": self.difference,
            "old_status": self.old_status, "new_status": self.new_status,
            "old_remaining": self.old_remaining, "new_remaining": self.new_remaining,
            "cost_lines": [{"label": l, "old": o, "new": n} for l, o, n in self.cost_lines],
        }


class TripPlanner:
    def __init__(self, catalog: DestinationCatalog, calculator: TripCostCalculator,
                 checker: TripFeasibilityChecker, optimizer: TripOptimizer,
                 itinerary_generator: ItineraryGenerator, repository=None,
                 activity_log: ActivityLog | None = None):
        self.catalog = catalog
        self.calculator = calculator
        self.checker = checker
        self.optimizer = optimizer
        self.itinerary_generator = itinerary_generator
        self.repository = repository
        self.activity_log = activity_log if activity_log is not None else ActivityLog()
        self._plans: dict[str, TripPlan] = {}
        self._confirmed: TripPlan | None = None
        self._draft: TripPlan | None = None
        self.load_warnings: list[str] = []
        if repository is not None:
            self.load_saved()

    # ---- read-only state ---------------------------------------------------------------
    @property
    def confirmed_plan(self) -> TripPlan | None:
        return self._confirmed

    @property
    def draft_plan(self) -> TripPlan | None:
        return self._draft

    @property
    def current_plan(self) -> TripPlan | None:
        return self._draft or self._confirmed

    @property
    def has_pending_changes(self) -> bool:
        return self._draft is not None

    def destination_names(self) -> list:
        return list(self.catalog.destinations)

    def saved_plans(self) -> list:
        return list(self._plans.values())

    # ---- building and evaluating --------------------------------------------------------
    def build_request(self, **raw) -> TripRequest:
        """Validate raw values and canonicalise destination / city names."""
        if not self.catalog.destinations:
            raise ValidationError("No destination data is available, so trips cannot be planned.")
        values = dict(raw)
        if "destination" in values:
            values["destination"] = self.catalog.get(values["destination"]).name
        if "departure_city" in values:
            values["departure_city"] = self.catalog.resolve_departure_city(values["departure_city"])
        request = TripRequest.create(**values)
        destination = self.catalog.get(request.destination)
        destination.resolve_transport(request.transport_preference, request.travel_category)
        destination.resolve_accommodation(request.accommodation_preference, request.travel_category)
        return request

    def evaluate(self, request: TripRequest, plan_id: str | None = None, revision: int = 1) -> TripPlan:
        """Calculate costs, feasibility and itinerary for a request (not yet confirmed)."""
        breakdown = self.optimizer.evaluate(request)
        destination = self.catalog.get(request.destination)
        itinerary = self.itinerary_generator.generate(
            destination, request, breakdown.transport_mode, breakdown.accommodation_type)
        return TripPlan(plan_id=plan_id or generate_report_id("TRIP"), request=request,
                        breakdown=breakdown, itinerary=itinerary, created_at=timestamp_iso(),
                        revision=revision)

    def recommend(self, request: TripRequest) -> OptimizationReport:
        return self.optimizer.recommend(request)

    def recommend_destinations(self, **raw) -> list:
        """Affordable destinations for a request given without (or ignoring) a destination."""
        values = dict(raw)
        values["destination"] = values.get("destination") or next(iter(self.catalog.destinations))
        request = self.build_request(**values)
        return self.optimizer.affordable_destinations(request)

    # ---- lifecycle ---------------------------------------------------------------------
    def start_plan(self, **raw) -> TripPlan:
        """Create a new draft plan. A previously confirmed plan is never touched."""
        request = self.build_request(**raw)
        self._draft = self.evaluate(request)
        self.activity_log.record("Trip", "Draft created",
                                 f"{request.destination}, {request.travellers} traveller(s)")
        return self._draft

    def modify(self, **changes) -> TripPlan:
        """Apply one or several changes at once; everything affected is recalculated."""
        base = self._draft or self._confirmed
        if base is None:
            raise ValidationError("There is no trip to modify yet. Plan a trip first.")
        if not changes:
            raise ValidationError("No changes were provided.")
        merged = base.request.to_dict()
        merged.update(changes)
        request = self.build_request(**merged)
        if self._draft is not None:
            plan_id, revision = self._draft.plan_id, self._draft.revision
        else:
            plan_id, revision = self._confirmed.plan_id, self._confirmed.revision + 1
        self._draft = self.evaluate(request, plan_id=plan_id, revision=revision)
        self.activity_log.record("Trip", "Modification drafted", ", ".join(sorted(changes)))
        return self._draft

    def review_changes(self) -> ChangeReview:
        if self._draft is None:
            raise ValidationError("There are no pending changes to review.")
        new = self._draft
        old = self._confirmed if (self._confirmed and self._confirmed.plan_id == new.plan_id) else None
        lines = [("Transportation", "transportation"), ("Accommodation", "accommodation"),
                 ("Food", "food"), ("Activities", "activities"), ("Miscellaneous", "miscellaneous"),
                 ("Emergency allowance", "emergency_allowance"), ("Total", "total")]
        if old is None:
            return ChangeReview(True, [], None, new.breakdown.total, None, None, new.status,
                                None, new.breakdown.remaining,
                                [(label, None, getattr(new.breakdown, attr)) for label, attr in lines])
        old_values, new_values = old.request.to_dict(), new.request.to_dict()
        changes = [FieldChange(name, old_values[name], new_values[name])
                   for name in REQUEST_FIELDS if old_values[name] != new_values[name]]
        return ChangeReview(
            False, changes, old.breakdown.total, new.breakdown.total,
            new.breakdown.total - old.breakdown.total, old.status, new.status,
            old.breakdown.remaining, new.breakdown.remaining,
            [(label, getattr(old.breakdown, attr), getattr(new.breakdown, attr)) for label, attr in lines])

    def confirm(self) -> TripPlan:
        """Make the draft the confirmed plan and save it."""
        if self._draft is None:
            raise ValidationError("There is no pending plan to confirm.")
        plan = self._draft
        plan.confirmed = True
        plan.confirmed_at = timestamp_iso()
        self._plans[plan.plan_id] = plan
        try:
            self._persist()
        except DataError:
            # Saving failed: roll the in-memory state back so memory and disk stay consistent.
            plan.confirmed, plan.confirmed_at = False, None
            self._plans.pop(plan.plan_id, None)
            raise
        self._confirmed, self._draft = plan, None
        self.activity_log.record("Trip", "Plan confirmed",
                                 f"{plan.request.destination} ({plan.plan_id}), revision {plan.revision}")
        return plan

    def cancel(self) -> TripPlan | None:
        """Throw away the draft. The previously confirmed plan stays exactly as it was."""
        if self._draft is not None:
            self.activity_log.record("Trip", "Changes cancelled", self._draft.request.destination)
        self._draft = None
        return self._confirmed

    def discard_unconfirmed(self) -> bool:
        """Used when the user leaves without confirming; returns True if a draft was dropped."""
        had_draft = self._draft is not None
        self.cancel()
        return had_draft

    # ---- saved trips --------------------------------------------------------------------
    def select_saved(self, plan_id: str) -> TripPlan:
        plan = self._plans.get(plan_id)
        if plan is None:
            raise NotFoundError(f"No saved trip with ID '{plan_id}'.")
        self._confirmed, self._draft = plan, None
        return plan

    def delete_saved(self, plan_id: str) -> None:
        if plan_id not in self._plans:
            raise NotFoundError(f"No saved trip with ID '{plan_id}'.")
        removed = self._plans.pop(plan_id)
        try:
            self._persist()
        except DataError:
            self._plans[plan_id] = removed
            raise
        if self._confirmed is removed:
            self._confirmed = None
        if self._draft is not None and self._draft.plan_id == plan_id:
            self._draft = None
        self.activity_log.record("Trip", "Saved trip deleted", plan_id)

    def _persist(self) -> None:
        if self.repository is not None:
            self.repository.save_trips([p.to_dict() for p in self._plans.values()])

    def load_saved(self) -> None:
        """Load confirmed trips; corrupted records are skipped with a warning, never a crash."""
        self._plans.clear()
        for index, raw in enumerate(self.repository.load_trips(), start=1):
            try:
                plan = TripPlan.from_dict(raw)
                if plan.request.destination.lower() not in {n.lower() for n in self.catalog.destinations}:
                    raise DataError(f"destination '{plan.request.destination}' is no longer available")
            except (DataError, ValidationError) as exc:
                self.load_warnings.append(f"Saved trip #{index} was skipped: {exc}")
                continue
            if plan.plan_id in self._plans:
                self.load_warnings.append(f"Saved trip #{index} skipped: duplicate ID {plan.plan_id}.")
                continue
            self._plans[plan.plan_id] = plan
        if self.load_warnings:
            self.repository.backup_file(self.repository.trips_path)
