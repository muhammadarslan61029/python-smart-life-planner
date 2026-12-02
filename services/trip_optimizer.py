"""TripOptimizer: dynamically calculates and ranks alternatives for an over-budget trip.

Nothing here is hardcoded. Every alternative is produced by building a changed
:class:`TripRequest` and running it through the *same* calculator and checker
used for the original plan. An alternative is only kept when its COMPLETE
recalculated cost (including the emergency allowance) fits the budget.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from models.destination import Destination
from models.trip import TripCostBreakdown, TripRequest
from services.feasibility_checker import TripFeasibilityChecker
from services.trip_calculator import TripCostCalculator
from utils.calculations import format_pkr
from utils.errors import NotFoundError, ValidationError
from utils.validators import TRAVEL_CATEGORIES

KIND_TRAVELLERS = "Reduce Travellers"
KIND_DURATION = "Reduce Duration"
KIND_DESTINATION = "Change Destination"
KIND_PREFERENCES = "Adjust Preferences"


@dataclass
class DestinationOption:
    """One destination priced with the user's other constraints."""

    name: str
    region: str
    category: str
    request: TripRequest
    breakdown: TripCostBreakdown
    affordable: bool
    matches_type: bool
    notes: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"name": self.name, "region": self.region, "category": self.category,
                "total": self.breakdown.total, "cost_per_person": self.breakdown.cost_per_person,
                "remaining": self.breakdown.remaining, "shortage": self.breakdown.shortage,
                "status": self.breakdown.status, "affordable": self.affordable,
                "matches_type": self.matches_type, "notes": list(self.notes),
                "transport_mode": self.breakdown.transport_mode,
                "accommodation_type": self.breakdown.accommodation_type}


@dataclass
class Alternative:
    kind: str
    description: str
    request: TripRequest
    breakdown: TripCostBreakdown
    matches_type: bool
    saving: int                      # original total minus this plan's total
    notes: list = field(default_factory=list)
    score: float = 0.0
    score_parts: dict = field(default_factory=dict)
    rank: int = 0

    def to_dict(self) -> dict:
        return {
            "rank": self.rank, "kind": self.kind, "description": self.description,
            "destination": self.request.destination, "travellers": self.request.travellers,
            "days": self.request.days, "nights": self.request.nights,
            "travel_category": self.request.travel_category,
            "transport_mode": self.breakdown.transport_mode,
            "accommodation_type": self.breakdown.accommodation_type,
            "total": self.breakdown.total, "cost_per_person": self.breakdown.cost_per_person,
            "remaining": self.breakdown.remaining, "saving": self.saving,
            "score": self.score, "score_parts": dict(self.score_parts),
            "matches_type": self.matches_type, "notes": list(self.notes),
            "changes": self.request.to_dict(),
        }


@dataclass
class OptimizationReport:
    request: TripRequest
    breakdown: TripCostBreakdown
    explanation: str
    increase_budget: dict
    max_travellers: Alternative | None
    reduce_duration: Alternative | None
    destination_options: list
    preference_options: list
    ranked: list
    flags: dict

    def to_dict(self) -> dict:
        return {
            "explanation": self.explanation, "increase_budget": self.increase_budget,
            "max_travellers": self.max_travellers.to_dict() if self.max_travellers else None,
            "reduce_duration": self.reduce_duration.to_dict() if self.reduce_duration else None,
            "destination_options": [a.to_dict() for a in self.destination_options],
            "preference_options": [a.to_dict() for a in self.preference_options],
            "ranked": [a.to_dict() for a in self.ranked], "flags": dict(self.flags),
        }


class TripOptimizer:
    # Ranking weights (sum to 1.0). Documented in the README.
    WEIGHTS = {"travellers": 0.25, "duration": 0.20, "destination": 0.20,
               "preferences": 0.15, "affordability": 0.10, "remaining": 0.10}
    COMFORT_MARGIN = 0.05   # "comfortable" = at least 5% of the budget left over

    def __init__(self, destinations: dict, calculator: TripCostCalculator,
                 checker: TripFeasibilityChecker):
        self.destinations: dict = destinations
        self.calculator = calculator
        self.checker = checker

    # ---- helpers ------------------------------------------------------------------------
    def _destination(self, name: str) -> Destination:
        wanted = name.strip().lower()
        for key, destination in self.destinations.items():
            if key.lower() == wanted:
                return destination
        raise NotFoundError(f"Unknown destination '{name}'.")

    def evaluate(self, request: TripRequest) -> TripCostBreakdown:
        """Full recalculation of one request using the shared calculator + checker."""
        breakdown = self.calculator.calculate(request, self._destination(request.destination))
        return self.checker.assess(breakdown)

    def _try(self, kind: str, description: str, request: TripRequest, original: TripCostBreakdown,
             notes: list | None = None) -> Alternative | None:
        """Build an alternative; return None unless its complete cost fits the budget."""
        try:
            breakdown = self.evaluate(request)
        except (ValidationError, NotFoundError):
            return None
        if not self.checker.is_affordable(breakdown):
            return None
        destination = self._destination(request.destination)
        return Alternative(kind=kind, description=description, request=request, breakdown=breakdown,
                           matches_type=destination.matches_type(request.destination_type),
                           saving=original.total - breakdown.total, notes=list(notes or []))

    # ---- alternative 1: increase budget -------------------------------------------------
    def increase_budget(self, request: TripRequest) -> dict:
        breakdown = self.evaluate(request)
        return {"current_budget": request.budget, "estimated_total": breakdown.total,
                "minimum_required_budget": breakdown.total,
                "additional_required": max(0, breakdown.total - request.budget),
                "already_affordable": breakdown.total <= request.budget}

    # ---- alternative 2: reduce travellers ------------------------------------------------
    def max_travellers(self, request: TripRequest) -> Alternative | None:
        original = self.evaluate(request)
        for count in range(request.travellers - 1, 0, -1):
            alt = self._try(KIND_TRAVELLERS,
                            f"Reduce travellers from {request.travellers} to {count}",
                            request.with_changes(travellers=count), original)
            if alt:
                return alt
        return None

    # ---- alternative 3: reduce duration --------------------------------------------------
    def reduce_duration(self, request: TripRequest) -> Alternative | None:
        """Largest number of days (then nights) that is strictly shorter and still affordable."""
        original = self.evaluate(request)
        for days in range(request.days, 0, -1):
            for nights in range(min(request.nights, days), -1, -1):
                if (days, nights) == (request.days, request.nights):
                    continue
                alt = self._try(
                    KIND_DURATION,
                    f"Shorten the trip from {request.days} days/{request.nights} nights "
                    f"to {days} days/{nights} nights",
                    request.with_changes(days=days, nights=nights), original)
                if alt:
                    return alt
        return None

    # ---- alternative 4: change destination ----------------------------------------------
    def compare_destinations(self, request: TripRequest) -> list:
        """Price every destination with the user's other constraints kept wherever possible."""
        original_type = request.destination_type
        options = []
        for name, destination in self.destinations.items():
            changes = {"destination": name}
            notes = []
            for field_name, pref, available, label in (
                    ("transport_preference", request.transport_preference,
                     destination.transport_options, "Transportation"),
                    ("accommodation_preference", request.accommodation_preference,
                     destination.accommodation_options, "Accommodation")):
                if pref.lower() != "auto" and pref.lower() not in {a.lower() for a in available}:
                    changes[field_name] = "Auto"
                    notes.append(f"{label} '{pref}' is not offered in {name}; the {request.travel_category} "
                                 "default was used instead.")
            try:
                candidate = request.with_changes(**changes)
                breakdown = self.evaluate(candidate)
            except (ValidationError, NotFoundError):
                continue
            options.append(DestinationOption(
                name=name, region=destination.region, category=destination.category,
                request=candidate, breakdown=breakdown,
                affordable=self.checker.is_affordable(breakdown),
                matches_type=destination.matches_type(original_type), notes=notes))
        return options

    def affordable_destinations(self, request: TripRequest) -> list:
        """Affordable destinations, preferred type first, then most money left over."""
        options = [o for o in self.compare_destinations(request) if o.affordable]
        return sorted(options, key=lambda o: (not o.matches_type, -o.breakdown.remaining, o.name))

    def change_destination(self, request: TripRequest) -> list:
        original = self.evaluate(request)
        result = []
        for option in self.compare_destinations(request):
            if option.name.lower() == request.destination.lower() or not option.affordable:
                continue
            alt = self._try(KIND_DESTINATION, f"Travel to {option.name} instead of {request.destination}",
                            option.request, original, option.notes)
            if alt:
                result.append(alt)
        return result

    # ---- alternative 5: adjust preferences ------------------------------------------------
    def adjust_preferences(self, request: TripRequest) -> list:
        original = self.evaluate(request)
        destination = self._destination(request.destination)
        result = []
        for category in TRAVEL_CATEGORIES:
            for mode in destination.transport_options:
                for lodging in destination.accommodation_options:
                    if (category == request.travel_category and mode == original.transport_mode
                            and lodging == original.accommodation_type):
                        continue
                    candidate = request.with_changes(travel_category=category,
                                                     transport_preference=mode,
                                                     accommodation_preference=lodging)
                    alt = self._try(
                        KIND_PREFERENCES,
                        f"{category} category, {mode} transport, {lodging} stay",
                        candidate, original)
                    if alt:
                        result.append(alt)
        return result

    # ---- alternative 6: compare and rank --------------------------------------------------
    def score(self, alt: Alternative, request: TripRequest, original: TripCostBreakdown) -> Alternative:
        budget = request.budget or 1
        remaining = alt.breakdown.remaining
        nights_ratio = 1.0 if request.nights == 0 else min(1.0, alt.request.nights / request.nights)
        if alt.request.destination.lower() == request.destination.lower():
            destination_part = 1.0
        else:
            destination_part = 0.6 if alt.matches_type else 0.2
        kept = sum([
            alt.request.travel_category == request.travel_category,
            alt.breakdown.transport_mode == original.transport_mode,
            alt.breakdown.accommodation_type == original.accommodation_type,
        ])
        parts = {
            "travellers": min(1.0, alt.request.travellers / request.travellers),
            "duration": 0.7 * min(1.0, alt.request.days / request.days) + 0.3 * nights_ratio,
            "destination": destination_part,
            "preferences": kept / 3,
            "affordability": min(1.0, max(0.0, remaining / (self.COMFORT_MARGIN * budget))),
            "remaining": min(1.0, max(0.0, remaining / budget)),
        }
        alt.score_parts = {k: round(v, 4) for k, v in parts.items()}
        alt.score = round(sum(self.WEIGHTS[k] * v for k, v in parts.items()), 4)
        return alt

    def rank(self, alternatives: list, request: TripRequest, original: TripCostBreakdown) -> list:
        seen, unique = set(), []
        for alt in alternatives:
            key = (alt.request.destination, alt.request.travellers, alt.request.days, alt.request.nights,
                   alt.request.travel_category, alt.breakdown.transport_mode,
                   alt.breakdown.accommodation_type)
            if key not in seen:
                seen.add(key)
                unique.append(self.score(alt, request, original))
        ordered = sorted(unique, key=lambda a: (-a.score, -a.breakdown.remaining, a.request.destination))
        for position, alt in enumerate(ordered, start=1):
            alt.rank = position
        return ordered

    # ---- orchestration ---------------------------------------------------------------------
    def recommend(self, request: TripRequest) -> OptimizationReport:
        breakdown = self.evaluate(request)
        budget_info = self.increase_budget(request)
        if self.checker.is_affordable(breakdown):
            return OptimizationReport(
                request=request, breakdown=breakdown, explanation=self.checker.explain(breakdown),
                increase_budget=budget_info, max_travellers=None, reduce_duration=None,
                destination_options=[], preference_options=[], ranked=[],
                flags={"over_budget": False, "cannot_afford_one_traveller": False,
                       "minimum_duration_unaffordable": False, "no_destination_affordable": False,
                       "no_alternatives": False,
                       "emergency_allowance_tips_over": False})

        max_travellers = self.max_travellers(request)
        reduce_duration = self.reduce_duration(request)
        destinations = self.change_destination(request)
        preferences = self.adjust_preferences(request)
        pool = [a for a in (max_travellers, reduce_duration) if a] + destinations + preferences
        ranked = self.rank(pool, request, breakdown)

        one_traveller = request.with_changes(travellers=1)
        one_fits = self.checker.is_affordable(self.evaluate(one_traveller))
        shortest = request.with_changes(days=1, nights=0)
        shortest_fits = self.checker.is_affordable(self.evaluate(shortest))
        explanation = self.checker.explain(breakdown)
        if not one_fits:
            explanation += (f" Even one traveller would cost "
                            f"{format_pkr(self.evaluate(one_traveller).total)}, so reducing the group alone cannot help.")
        flags = {
            "over_budget": True,
            "cannot_afford_one_traveller": not one_fits,
            "minimum_duration_unaffordable": not shortest_fits,
            "no_destination_affordable": not any(o.affordable for o in self.compare_destinations(request)),
            "no_alternatives": not ranked,
            "emergency_allowance_tips_over": self.checker.emergency_tips_over(breakdown),
        }
        return OptimizationReport(
            request=request, breakdown=breakdown, explanation=explanation,
            increase_budget=budget_info, max_travellers=max_travellers,
            reduce_duration=reduce_duration, destination_options=destinations,
            preference_options=preferences, ranked=ranked, flags=flags)
