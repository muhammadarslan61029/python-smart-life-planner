"""TripFeasibilityChecker: classifies a cost breakdown against the budget."""
from __future__ import annotations

from models.trip import EXACT_BUDGET, OVER_BUDGET, WITHIN_BUDGET, TripCostBreakdown
from utils.calculations import format_pkr, percentage


class TripFeasibilityChecker:
    @staticmethod
    def classify(total: float, budget: float) -> str:
        """Within Budget (<), Exactly Within Budget (==) or Over Budget (>)."""
        if total < budget:
            return WITHIN_BUDGET
        if total == budget:
            return EXACT_BUDGET
        return OVER_BUDGET

    def assess(self, breakdown: TripCostBreakdown) -> TripCostBreakdown:
        """Set ``status`` on the breakdown and return it."""
        breakdown.status = self.classify(breakdown.total, breakdown.budget)
        return breakdown

    def is_affordable(self, breakdown: TripCostBreakdown) -> bool:
        """A plan is affordable only when its COMPLETE cost (incl. emergency allowance) fits."""
        return breakdown.total <= breakdown.budget

    @staticmethod
    def emergency_tips_over(breakdown: TripCostBreakdown) -> bool:
        """True when the trip fits without the emergency allowance but not with it."""
        return breakdown.subtotal <= breakdown.budget < breakdown.total

    def explain(self, breakdown: TripCostBreakdown) -> str:
        """Plain-language explanation of the feasibility result."""
        status = breakdown.status or self.classify(breakdown.total, breakdown.budget)
        if status == WITHIN_BUDGET:
            return (f"The estimated cost {format_pkr(breakdown.total)} is below your budget of "
                    f"{format_pkr(breakdown.budget)}. You keep {format_pkr(breakdown.remaining)} spare.")
        if status == EXACT_BUDGET:
            return (f"The estimated cost {format_pkr(breakdown.total)} equals your budget exactly. "
                    "Nothing is left over, so any price increase would put the trip over budget.")
        shortage = breakdown.total - breakdown.budget
        lines = {
            "Transportation": breakdown.transportation, "Accommodation": breakdown.accommodation,
            "Food": breakdown.food, "Activities": breakdown.activities,
            "Miscellaneous": breakdown.miscellaneous,
            "Emergency allowance": breakdown.emergency_allowance,
        }
        biggest = sorted(lines.items(), key=lambda item: item[1], reverse=True)[:2]
        drivers = " and ".join(f"{name} ({format_pkr(value)}, {percentage(value, breakdown.total, 1)}%)"
                               for name, value in biggest)
        text = (f"The estimated cost {format_pkr(breakdown.total)} is {format_pkr(shortage)} more than your "
                f"budget of {format_pkr(breakdown.budget)}. The biggest cost drivers are {drivers}.")
        if self.emergency_tips_over(breakdown):
            text += (f" Without the {breakdown.emergency_percent:g}% emergency allowance "
                     f"({format_pkr(breakdown.emergency_allowance)}) the trip would cost "
                     f"{format_pkr(breakdown.subtotal)} and fit your budget.")
        return text
