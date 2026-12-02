"""TripCostCalculator: turns a request + destination into a full cost breakdown."""
from __future__ import annotations

from models.destination import Destination
from models.trip import TripCostBreakdown, TripRequest
from utils import calculations as calc
from utils.errors import ValidationError


class TripCostCalculator:
    """Pure cost calculation. It never decides feasibility (that is the checker's job).

    Assumptions (also documented in the README):
      * transport costs are round-trip per person from Lahore and are scaled per departure city;
      * if the departure city *is* the destination, the destination's local transport cost applies;
      * food and activities depend on the travel category (Budget / Standard / Premium);
      * a trip with zero nights has zero accommodation cost and needs zero rooms booked;
      * the emergency allowance is a percentage of the subtotal, rounded up to a whole rupee.
    """

    def __init__(self, emergency_percent: float = 10, departure_factors: dict | None = None):
        if emergency_percent < 0:
            raise ValueError("emergency_percent must not be negative")
        self.emergency_percent = emergency_percent
        self.departure_factors = dict(departure_factors or {"Lahore": 1.0})

    # ---- individual pieces (reused by tests and the optimizer) -------------------------
    def transport_cost_per_person(self, destination: Destination, mode: str, departure_city: str) -> int:
        if destination.name.lower() == departure_city.strip().lower():
            return destination.local_transport_cost
        factor = self._factor(departure_city)
        return calc.scale_cost(destination.transport_options[mode], factor)

    def _factor(self, departure_city: str) -> float:
        wanted = departure_city.strip().lower()
        for city, factor in self.departure_factors.items():
            if city.lower() == wanted:
                return factor
        raise ValidationError(
            f"Unsupported departure city '{departure_city}'. Supported: {', '.join(self.departure_factors)}.")

    # ---- full calculation --------------------------------------------------------------
    def calculate(self, request: TripRequest, destination: Destination) -> TripCostBreakdown:
        category = request.travel_category
        mode, _ = destination.resolve_transport(request.transport_preference, category)
        lodging, _ = destination.resolve_accommodation(request.accommodation_preference, category)

        per_person_transport = self.transport_cost_per_person(destination, mode, request.departure_city)
        transportation = calc.calculate_transportation(per_person_transport, request.travellers)

        rooms = calc.calculate_required_rooms(request.travellers, destination.room_capacity)
        accommodation = calc.calculate_accommodation(
            destination.accommodation_options[lodging], rooms, request.nights)
        food = calc.calculate_food(destination.food_cost_per_person_day[category],
                                   request.travellers, request.days)
        activities = calc.calculate_activities(destination.activities_cost_per_person[category],
                                               request.travellers)
        miscellaneous = calc.calculate_miscellaneous(destination.misc_cost_per_person_day,
                                                     request.travellers, request.days)

        subtotal = transportation + accommodation + food + activities + miscellaneous
        emergency = calc.calculate_emergency_allowance(subtotal, self.emergency_percent)
        total = subtotal + emergency

        notes = []
        if request.nights == 0:
            notes.append("Zero-night trip: no accommodation is needed, so accommodation cost is PKR 0.")
            rooms = 0
        elif rooms > 1:
            notes.append(f"{rooms} rooms are needed because each room holds {destination.room_capacity} travellers.")
        if destination.name.lower() == request.departure_city.strip().lower():
            notes.append("Departure city is the destination, so only local transport costs are used.")

        return TripCostBreakdown(
            destination=destination.name, transport_mode=mode, accommodation_type=lodging,
            travellers=request.travellers, days=request.days, nights=request.nights, rooms=rooms,
            transportation=transportation, accommodation=accommodation, food=food,
            activities=activities, miscellaneous=miscellaneous, subtotal=subtotal,
            emergency_percent=self.emergency_percent, emergency_allowance=emergency, total=total,
            cost_per_person=calc.calculate_cost_per_person(total, request.travellers),
            budget=request.budget, remaining=request.budget - total,
            shortage=max(0, total - request.budget), notes=notes,
        )
