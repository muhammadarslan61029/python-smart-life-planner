"""Destination model and the catalog built from ``data/destinations.json``."""
from __future__ import annotations

from dataclasses import dataclass, field

from utils.errors import DataError, NotFoundError, ValidationError
from utils.validators import TRAVEL_CATEGORIES

DESTINATION_CATEGORIES = ("Mountains", "Historical Places", "Lakes & Nature")
AUTO = "Auto"

# When the user chooses "Auto", the travel category decides which option is tried first.
TRANSPORT_PRIORITY = {
    "Budget": ("Bus", "Private Car", "Flight"),
    "Standard": ("Private Car", "Bus", "Flight"),
    "Premium": ("Flight", "Private Car", "Bus"),
}
ACCOMMODATION_PRIORITY = {
    "Budget": ("Guest House", "Standard Hotel", "Premium Hotel"),
    "Standard": ("Standard Hotel", "Guest House", "Premium Hotel"),
    "Premium": ("Premium Hotel", "Standard Hotel", "Guest House"),
}


def _positive_int_map(raw, name: str, label: str, *, keys=None) -> dict[str, int]:
    if not isinstance(raw, dict) or not raw:
        raise DataError(f"Destination '{name}': '{label}' must be a non-empty object.")
    result = {}
    for key, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise DataError(f"Destination '{name}': '{label}.{key}' must be a positive whole number.")
        result[str(key)] = value
    if keys is not None:
        missing = [k for k in keys if k not in result]
        if missing:
            raise DataError(f"Destination '{name}': '{label}' is missing {', '.join(missing)}.")
    return result


def _non_negative_int(raw, name: str, label: str) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        raise DataError(f"Destination '{name}': '{label}' must be a whole number of 0 or more.")
    return raw


@dataclass(frozen=True)
class Destination:
    """One travel destination with its (estimated) cost data."""

    name: str
    region: str
    category: str
    room_capacity: int
    transport_options: dict          # mode -> round-trip cost per person from the base city
    accommodation_options: dict      # type -> cost per room per night
    food_cost_per_person_day: dict   # travel category -> PKR
    activities_cost_per_person: dict  # travel category -> PKR
    misc_cost_per_person_day: int
    local_transport_cost: int
    highlights: tuple = field(default_factory=tuple)
    activities: tuple = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, raw) -> "Destination":
        """Build a destination, raising :class:`DataError` on missing/invalid cost data."""
        if not isinstance(raw, dict):
            raise DataError("Destination entry must be an object.")
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            raise DataError("Destination entry has no name.")
        name = name.strip()
        region = raw.get("region")
        if not isinstance(region, str) or not region.strip():
            raise DataError(f"Destination '{name}': region is missing.")
        category = raw.get("category")
        if category not in DESTINATION_CATEGORIES:
            raise DataError(f"Destination '{name}': category must be one of {', '.join(DESTINATION_CATEGORIES)}.")
        capacity = raw.get("room_capacity")
        if isinstance(capacity, bool) or not isinstance(capacity, int) or not 1 <= capacity <= 10:
            raise DataError(f"Destination '{name}': room_capacity must be a whole number from 1 to 10.")
        highlights = raw.get("highlights") or []
        activities = raw.get("activities") or []
        if not isinstance(highlights, list) or not isinstance(activities, list):
            raise DataError(f"Destination '{name}': highlights and activities must be lists.")
        return cls(
            name=name,
            region=region.strip(),
            category=category,
            room_capacity=capacity,
            transport_options=_positive_int_map(raw.get("transport_options"), name, "transport_options"),
            accommodation_options=_positive_int_map(raw.get("accommodation_options"), name, "accommodation_options"),
            food_cost_per_person_day=_positive_int_map(
                raw.get("food_cost_per_person_day"), name, "food_cost_per_person_day", keys=TRAVEL_CATEGORIES),
            activities_cost_per_person=_positive_int_map(
                raw.get("activities_cost_per_person"), name, "activities_cost_per_person", keys=TRAVEL_CATEGORIES),
            misc_cost_per_person_day=_non_negative_int(raw.get("misc_cost_per_person_day"), name, "misc_cost_per_person_day"),
            local_transport_cost=_non_negative_int(raw.get("local_transport_cost"), name, "local_transport_cost"),
            highlights=tuple(str(h) for h in highlights),
            activities=tuple(str(a) for a in activities),
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name, "region": self.region, "category": self.category,
            "room_capacity": self.room_capacity,
            "transport_options": dict(self.transport_options),
            "accommodation_options": dict(self.accommodation_options),
            "food_cost_per_person_day": dict(self.food_cost_per_person_day),
            "activities_cost_per_person": dict(self.activities_cost_per_person),
            "misc_cost_per_person_day": self.misc_cost_per_person_day,
            "local_transport_cost": self.local_transport_cost,
            "highlights": list(self.highlights), "activities": list(self.activities),
        }

    # ---- option resolution -------------------------------------------------------------
    @staticmethod
    def _resolve(preference, options: dict, priority: tuple, kind: str, place: str, strict: bool):
        """Return ``(chosen, fell_back)``. ``Auto`` picks the first available option by priority."""
        if preference and str(preference).strip().lower() not in ("", AUTO.lower()):
            wanted = str(preference).strip().lower()
            for option in options:
                if option.lower() == wanted:
                    return option, False
            if strict:
                raise ValidationError(
                    f"{kind} '{preference}' is not available for {place}. Available: {', '.join(options)}.")
        for option in priority:
            if option in options:
                return option, bool(preference and str(preference).strip().lower() not in ("", AUTO.lower()))
        first = next(iter(options))
        return first, bool(preference and str(preference).strip().lower() not in ("", AUTO.lower()))

    def resolve_transport(self, preference, travel_category: str, strict: bool = True):
        return self._resolve(preference, self.transport_options, TRANSPORT_PRIORITY[travel_category],
                             "Transportation", self.name, strict)

    def resolve_accommodation(self, preference, travel_category: str, strict: bool = True):
        return self._resolve(preference, self.accommodation_options, ACCOMMODATION_PRIORITY[travel_category],
                             "Accommodation", self.name, strict)

    def matches_type(self, destination_type: str) -> bool:
        return destination_type == "Any" or self.category == destination_type


@dataclass
class DestinationCatalog:
    """All destinations plus the shared assumptions loaded from ``destinations.json``."""

    destinations: dict = field(default_factory=dict)
    departure_factors: dict = field(default_factory=dict)
    emergency_percent: float = 10
    disclaimer: str = ""
    assumptions: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw) -> "DestinationCatalog":
        """Tolerant loader: invalid destinations are skipped with a warning, never a crash."""
        catalog = cls()
        if not isinstance(raw, dict):
            catalog.warnings.append("Destination file has an invalid structure; no destinations loaded.")
            return catalog
        catalog.disclaimer = str(raw.get("disclaimer", "")) or (
            "All costs are estimates, not guaranteed market prices.")
        assumptions = raw.get("assumptions")
        catalog.assumptions = assumptions if isinstance(assumptions, dict) else {}
        percent = catalog.assumptions.get("emergency_allowance_percent", 10)
        if isinstance(percent, bool) or not isinstance(percent, (int, float)) or not 0 <= percent <= 50:
            catalog.warnings.append("Invalid emergency allowance percentage; using the default of 10%.")
            percent = 10
        catalog.emergency_percent = percent
        factors = raw.get("departure_city_factors")
        if isinstance(factors, dict):
            for city, factor in factors.items():
                if isinstance(factor, bool) or not isinstance(factor, (int, float)) or factor <= 0:
                    catalog.warnings.append(f"Departure city '{city}' skipped: factor must be a positive number.")
                else:
                    catalog.departure_factors[str(city)] = factor
        if not catalog.departure_factors:
            catalog.departure_factors = {"Lahore": 1.0}
            catalog.warnings.append("No valid departure cities found; defaulting to Lahore only.")
        entries = raw.get("destinations")
        if not isinstance(entries, list):
            catalog.warnings.append("Destination file has no 'destinations' list.")
            return catalog
        for entry in entries:
            try:
                destination = Destination.from_dict(entry)
            except DataError as exc:
                catalog.warnings.append(f"Skipped destination: {exc}")
                continue
            if destination.name.lower() in {n.lower() for n in catalog.destinations}:
                catalog.warnings.append(f"Skipped duplicate destination '{destination.name}'.")
                continue
            catalog.destinations[destination.name] = destination
        if not catalog.destinations:
            catalog.warnings.append("No valid destinations are available. Trip planning is disabled.")
        return catalog

    def get(self, name) -> Destination:
        wanted = str(name).strip().lower() if name is not None else ""
        for key, destination in self.destinations.items():
            if key.lower() == wanted:
                return destination
        known = ", ".join(self.destinations) or "none loaded"
        raise NotFoundError(f"Unknown destination '{name}'. Available destinations: {known}.")

    def departure_cities(self) -> list:
        return list(self.departure_factors)

    def resolve_departure_city(self, city) -> str:
        wanted = str(city).strip().lower() if city is not None else ""
        for known in self.departure_factors:
            if known.lower() == wanted:
                return known
        raise ValidationError(
            f"Unsupported departure city '{city}'. Supported: {', '.join(self.departure_factors)}.")
