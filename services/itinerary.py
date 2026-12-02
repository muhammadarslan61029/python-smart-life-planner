"""ItineraryGenerator: builds a day-wise plan that matches the exact days and nights."""
from __future__ import annotations

from itertools import cycle

from models.destination import Destination
from models.trip import ItineraryDay, TripRequest


class ItineraryGenerator:
    """Creates exactly ``request.days`` itinerary days (never more, never fewer)."""

    def generate(self, destination: Destination, request: TripRequest,
                 transport_mode: str, accommodation_type: str) -> list:
        days, nights = request.days, request.nights
        city = request.departure_city
        highlights = cycle(destination.highlights or ("Local sightseeing",))
        activities = cycle(destination.activities or ("Free time and local food",))
        plan = []
        for day in range(1, days + 1):
            slept = day <= nights   # night N is spent at the end of day N
            stay = f"Night {day}: {accommodation_type}" if slept else "No overnight stay"
            if days == 1:
                title = f"Day trip to {destination.name}"
                items = [
                    f"Morning: depart from {city} by {transport_mode}",
                    f"Travel to {destination.name} ({destination.region})",
                    f"Sightseeing: {next(highlights)}",
                    f"Activity: {next(activities)}",
                    f"Evening: return journey to {city} by {transport_mode}",
                ]
            elif day == 1:
                title = f"Departure and arrival in {destination.name}"
                items = [f"Morning: depart from {city} by {transport_mode}",
                         f"Travel to {destination.name} ({destination.region})"]
                if nights >= 1:
                    items.append(f"Check in at {accommodation_type}")
                items += [f"Afternoon sightseeing: {next(highlights)}"]
            elif day == days:
                title = f"Final day and return to {city}"
                items = []
                if nights >= days - 1 and nights >= 1:
                    items.append(f"Check out from {accommodation_type}")
                items += [f"Morning sightseeing: {next(highlights)}",
                          f"Activity: {next(activities)}",
                          f"Return journey to {city} by {transport_mode}"]
            else:
                title = f"Sightseeing in {destination.name}"
                items = [f"Sightseeing: {next(highlights)}",
                         f"Activity: {next(activities)}",
                         f"Sightseeing: {next(highlights)}"]
            plan.append(ItineraryDay(day=day, title=title, activities=items, accommodation=stay))
        return plan
