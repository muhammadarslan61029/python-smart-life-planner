"""Trip data models: the user's request, the cost breakdown and the saved plan."""
from __future__ import annotations

from dataclasses import dataclass, field

from utils.errors import DataError, ValidationError
from utils.validators import (
    parse_budget, parse_days, parse_nights, parse_travellers,
    validate_destination_type, validate_text, validate_travel_category,
)

WITHIN_BUDGET = "Within Budget"
EXACT_BUDGET = "Exactly Within Budget"
OVER_BUDGET = "Over Budget"
STATUSES = (WITHIN_BUDGET, EXACT_BUDGET, OVER_BUDGET)

REQUEST_FIELDS = (
    "budget", "travellers", "destination", "departure_city", "days", "nights",
    "travel_category", "transport_preference", "accommodation_preference", "destination_type",
)
_REQUIRED = ("budget", "travellers", "destination", "departure_city", "days", "nights")


@dataclass(frozen=True)
class TripRequest:
    """Immutable, validated description of a trip the user wants to plan."""

    budget: float
    travellers: int
    destination: str
    departure_city: str
    days: int
    nights: int
    travel_category: str = "Standard"
    transport_preference: str = "Auto"
    accommodation_preference: str = "Auto"
    destination_type: str = "Any"

    @classmethod
    def create(cls, **raw) -> "TripRequest":
        """Validate raw (possibly string) values and build a request."""
        unknown = [key for key in raw if key not in REQUEST_FIELDS]
        if unknown:
            raise ValidationError(f"Unknown trip field(s): {', '.join(unknown)}.")
        missing = [key for key in _REQUIRED if key not in raw]
        if missing:
            raise ValidationError(f"Missing required trip field(s): {', '.join(missing)}.")
        days = parse_days(raw["days"])
        return cls(
            budget=parse_budget(raw["budget"]),
            travellers=parse_travellers(raw["travellers"]),
            destination=validate_text(raw["destination"], "Destination", max_length=40),
            departure_city=validate_text(raw["departure_city"], "Departure city", max_length=40),
            days=days,
            nights=parse_nights(raw["nights"], days),
            travel_category=validate_travel_category(raw.get("travel_category", "Standard")),
            transport_preference=validate_text(raw.get("transport_preference") or "Auto",
                                               "Transportation preference", max_length=30),
            accommodation_preference=validate_text(raw.get("accommodation_preference") or "Auto",
                                                   "Accommodation preference", max_length=30),
            destination_type=validate_destination_type(raw.get("destination_type", "Any")),
        )

    def with_changes(self, **changes) -> "TripRequest":
        """Return a new, fully re-validated request with ``changes`` applied together."""
        unknown = [key for key in changes if key not in REQUEST_FIELDS]
        if unknown:
            raise ValidationError(f"Cannot change unknown field(s): {', '.join(unknown)}.")
        merged = self.to_dict()
        merged.update(changes)
        return TripRequest.create(**merged)

    def to_dict(self) -> dict:
        return {name: getattr(self, name) for name in REQUEST_FIELDS}

    @classmethod
    def from_dict(cls, raw) -> "TripRequest":
        if not isinstance(raw, dict):
            raise DataError("Saved trip request must be an object.")
        try:
            return cls.create(**raw)
        except ValidationError as exc:
            raise DataError(f"Saved trip request is invalid: {exc}") from exc


@dataclass
class TripCostBreakdown:
    """Every cost line of a trip estimate plus the budget comparison."""

    destination: str
    transport_mode: str
    accommodation_type: str
    travellers: int
    days: int
    nights: int
    rooms: int
    transportation: int
    accommodation: int
    food: int
    activities: int
    miscellaneous: int
    subtotal: int
    emergency_percent: float
    emergency_allowance: int
    total: int
    cost_per_person: float
    budget: float
    remaining: float          # budget - total (negative when over budget)
    shortage: float           # max(0, total - budget)
    status: str = ""
    notes: list = field(default_factory=list)

    COST_LINES = ("transportation", "accommodation", "food", "activities", "miscellaneous",
                  "emergency_allowance")

    def verify(self) -> None:
        """Raise :class:`DataError` if the stored numbers do not add up."""
        parts = self.transportation + self.accommodation + self.food + self.activities + self.miscellaneous
        if parts != self.subtotal or self.subtotal + self.emergency_allowance != self.total:
            raise DataError("Saved cost breakdown is inconsistent (the totals do not add up).")
        if self.nights == 0 and self.accommodation != 0:
            raise DataError("Saved cost breakdown is inconsistent (zero nights but accommodation cost).")
        if self.status and self.status not in STATUSES:
            raise DataError(f"Saved cost breakdown has an unknown status '{self.status}'.")

    def to_dict(self) -> dict:
        return {
            "destination": self.destination, "transport_mode": self.transport_mode,
            "accommodation_type": self.accommodation_type, "travellers": self.travellers,
            "days": self.days, "nights": self.nights, "rooms": self.rooms,
            "transportation": self.transportation, "accommodation": self.accommodation,
            "food": self.food, "activities": self.activities, "miscellaneous": self.miscellaneous,
            "subtotal": self.subtotal, "emergency_percent": self.emergency_percent,
            "emergency_allowance": self.emergency_allowance, "total": self.total,
            "cost_per_person": self.cost_per_person, "budget": self.budget,
            "remaining": self.remaining, "shortage": self.shortage,
            "status": self.status, "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, raw) -> "TripCostBreakdown":
        if not isinstance(raw, dict):
            raise DataError("Saved cost breakdown must be an object.")
        try:
            breakdown = cls(
                destination=str(raw["destination"]), transport_mode=str(raw["transport_mode"]),
                accommodation_type=str(raw["accommodation_type"]),
                travellers=int(raw["travellers"]), days=int(raw["days"]), nights=int(raw["nights"]),
                rooms=int(raw["rooms"]), transportation=int(raw["transportation"]),
                accommodation=int(raw["accommodation"]), food=int(raw["food"]),
                activities=int(raw["activities"]), miscellaneous=int(raw["miscellaneous"]),
                subtotal=int(raw["subtotal"]), emergency_percent=float(raw["emergency_percent"]),
                emergency_allowance=int(raw["emergency_allowance"]), total=int(raw["total"]),
                cost_per_person=float(raw["cost_per_person"]), budget=float(raw["budget"]),
                remaining=float(raw["remaining"]), shortage=float(raw["shortage"]),
                status=str(raw.get("status", "")), notes=list(raw.get("notes", [])),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise DataError(f"Saved cost breakdown is incomplete or invalid ({exc}).") from exc
        breakdown.verify()
        return breakdown


@dataclass
class ItineraryDay:
    day: int
    title: str
    activities: list
    accommodation: str

    def to_dict(self) -> dict:
        return {"day": self.day, "title": self.title, "activities": list(self.activities),
                "accommodation": self.accommodation}

    @classmethod
    def from_dict(cls, raw) -> "ItineraryDay":
        try:
            return cls(day=int(raw["day"]), title=str(raw["title"]),
                       activities=[str(a) for a in raw["activities"]],
                       accommodation=str(raw["accommodation"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise DataError(f"Saved itinerary day is invalid ({exc}).") from exc


@dataclass
class TripPlan:
    """A request together with its calculated breakdown and itinerary."""

    plan_id: str
    request: TripRequest
    breakdown: TripCostBreakdown
    itinerary: list
    created_at: str
    confirmed: bool = False
    confirmed_at: str | None = None
    revision: int = 1

    @property
    def status(self) -> str:
        return self.breakdown.status

    def to_dict(self) -> dict:
        return {
            "plan_id": self.plan_id, "request": self.request.to_dict(),
            "breakdown": self.breakdown.to_dict(),
            "itinerary": [day.to_dict() for day in self.itinerary],
            "created_at": self.created_at, "confirmed": self.confirmed,
            "confirmed_at": self.confirmed_at, "revision": self.revision,
        }

    @classmethod
    def from_dict(cls, raw) -> "TripPlan":
        """Rebuild a saved plan; any problem raises :class:`DataError` (never a crash)."""
        if not isinstance(raw, dict):
            raise DataError("Saved trip must be an object.")
        try:
            plan_id = str(raw["plan_id"]).strip()
            if not plan_id:
                raise DataError("Saved trip has an empty ID.")
            request = TripRequest.from_dict(raw["request"])
            breakdown = TripCostBreakdown.from_dict(raw["breakdown"])
            itinerary = [ItineraryDay.from_dict(d) for d in raw["itinerary"]]
            if len(itinerary) != request.days:
                raise DataError("Saved itinerary length does not match the trip's days.")
            return cls(plan_id=plan_id, request=request, breakdown=breakdown, itinerary=itinerary,
                       created_at=str(raw["created_at"]), confirmed=bool(raw.get("confirmed", False)),
                       confirmed_at=raw.get("confirmed_at"), revision=int(raw.get("revision", 1)))
        except (KeyError, TypeError, ValueError) as exc:
            raise DataError(f"Saved trip is incomplete or invalid ({exc}).") from exc
