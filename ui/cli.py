"""Menu-driven console interface (the application's required main menu).

All input/output goes through ``input_fn`` / ``output_fn`` so the whole menu can be
driven by automated tests. The UI contains no business rules: it validates through
the services and prints what they return.
"""
from __future__ import annotations

from services.smart_life_planner import SmartLifePlanner
from services.trip_optimizer import OptimizationReport
from utils.calculations import format_pkr
from utils.errors import SmartPlannerError, ValidationError
from utils.time_utils import now_local, timezone_name, today_str
from utils.validators import (
    BUDGET_TYPES, DESTINATION_TYPES, TRAVEL_CATEGORIES, parse_budget, parse_days, parse_expense_amount,
    parse_integer, parse_menu_choice, parse_nights, parse_planned_amount, parse_travellers, validate_month,
)

WIDTH = 74


class CancelFlow(Exception):
    """Raised when the user types 'cancel' to abandon the current form."""


class ConsoleUI:
    def __init__(self, app: SmartLifePlanner, input_fn=input, output_fn=print):
        self.app = app
        self.input_fn = input_fn
        self.output_fn = output_fn
        self.current_budget_id: str | None = None

    # ---- primitives ----------------------------------------------------------------------------
    def out(self, text: str = "") -> None:
        self.output_fn(text)

    def heading(self, title: str) -> None:
        self.out("")
        self.out("=" * WIDTH)
        self.out(title.center(WIDTH))
        self.out("=" * WIDTH)

    def ask(self, prompt: str, parser=None, default=None):
        """Prompt until the parser accepts the answer. Type 'cancel' to abandon the form."""
        suffix = f" [{default}]" if default not in (None, "") else ""
        while True:
            raw = self.input_fn(f"{prompt}{suffix}: ").strip()
            if raw.lower() == "cancel":
                raise CancelFlow()
            if raw == "" and default is not None:
                raw = str(default)
            try:
                return parser(raw) if parser else raw
            except SmartPlannerError as exc:
                self.out(f"  ! {exc}")

    def menu(self, title: str, options: list[str], back_label: str | None = "Back") -> int:
        """Show a numbered menu; returns the chosen number (0 = back/exit when back_label is set)."""
        self.heading(title)
        for number, label in enumerate(options, start=1):
            self.out(f"  {number}. {label}")
        valid = list(range(1, len(options) + 1))
        if back_label:
            self.out(f"  0. {back_label}")
            valid.append(0)
        return self.ask(f"Choose an option ({min(valid)}-{max(valid)})", lambda v: parse_menu_choice(v, valid))

    def pick_from(self, label: str, options: list[str], default=None) -> str:
        """Choose an item by number or by (case-insensitive) name."""
        for number, option in enumerate(options, start=1):
            self.out(f"  {number}. {option}")

        def parse(value: str) -> str:
            if value.isdigit() and 1 <= int(value) <= len(options):
                return options[int(value) - 1]
            for option in options:
                if option.lower() == value.lower():
                    return option
            raise ValidationError(f"Please choose a number from 1 to {len(options)} or type a valid name.")
        return self.ask(label, parse, default)

    def table(self, headers: list[str], rows: list[list], right: tuple = ()) -> None:
        widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) if rows else len(str(h))
                  for i, h in enumerate(headers)]

        def fmt(cells):
            return "  ".join(str(c).rjust(widths[i]) if i in right else str(c).ljust(widths[i])
                             for i, c in enumerate(cells))
        self.out("  " + fmt(headers))
        self.out("  " + "  ".join("-" * w for w in widths))
        for row in rows:
            self.out("  " + fmt(row))

    # ---- main loop -----------------------------------------------------------------------------------
    def run(self) -> None:
        """Run until the user chooses Exit (or input ends)."""
        self.heading("SMART LIFE PLANNER")
        self.out(f"Pakistan Trip Planner & Monthly Budget Manager".center(WIDTH))
        now = now_local()
        self.out(f"{today_str(now)}  {now:%H:%M}  ({timezone_name(now)})".center(WIDTH))
        for warning in self.app.warnings:
            self.out(f"  [!] {warning}")
        try:
            while True:
                choice = self.menu("MAIN MENU", [
                    "Pakistan Trip Planner", "Monthly Budget Manager", "View Previous Reports",
                    "Developer Information", "Exit"], back_label=None)
                try:
                    if choice == 1:
                        self.trip_menu()
                    elif choice == 2:
                        self.budget_menu()
                    elif choice == 3:
                        self.show_reports()
                    elif choice == 4:
                        self.show_developer()
                    else:
                        self.out("\nThank you for using Smart Life Planner. Goodbye!")
                        return
                except CancelFlow:
                    self.out("  Cancelled. Returning to the menu.")
        except (EOFError, KeyboardInterrupt):
            self.out("\nInput closed. Exiting Smart Life Planner. Unconfirmed trip changes were not saved.")
        finally:
            self.app.planner.discard_unconfirmed()

    # =================================================================================================
    #  Trip planner
    # =================================================================================================
    def trip_menu(self) -> None:
        while True:
            choice = self.menu("PAKISTAN TRIP PLANNER", [
                "Plan a new trip", "Find affordable destinations", "View current plan and itinerary",
                "Modify current trip (review / confirm / cancel)", "Saved trips",
                "Generate PDF for the confirmed trip"], back_label="Back to main menu")
            try:
                if choice == 0:
                    if not self.leave_trip_menu():
                        continue
                    return
                if choice == 1:
                    self.plan_trip()
                elif choice == 2:
                    self.find_destinations()
                elif choice == 3:
                    self.view_current_plan()
                elif choice == 4:
                    self.modify_trip()
                elif choice == 5:
                    self.saved_trips()
                elif choice == 6:
                    self.trip_pdf()
            except CancelFlow:
                self.out("  Cancelled.")
            except SmartPlannerError as exc:
                self.out(f"  ! {exc}")

    def leave_trip_menu(self) -> bool:
        """Never silently drop (or save) unconfirmed changes."""
        if not self.app.planner.has_pending_changes:
            return True
        self.out("\nYou have an unconfirmed trip plan / changes.")
        answer = self.pick_from("What would you like to do?", ["Confirm and save", "Discard changes", "Stay here"])
        if answer == "Confirm and save":
            self.app.planner.confirm()
            self.out("  Plan confirmed and saved.")
            return True
        if answer == "Discard changes":
            self.app.planner.discard_unconfirmed()
            self.out("  Unconfirmed changes were discarded. Your previous confirmed plan is unchanged.")
            return True
        return False

    def _destination_parser(self):
        return lambda value: self.app.catalog.get(value).name

    def collect_trip_inputs(self) -> dict:
        catalog = self.app.catalog
        if not catalog.destinations:
            raise ValidationError("No destination data is available, so trips cannot be planned.")
        self.out("\nType 'cancel' at any prompt to abandon this form.")
        values = {"budget": self.ask("Available budget in PKR", parse_budget)}
        values["travellers"] = self.ask("Number of travellers", parse_travellers)
        self.out("Destination type:")
        values["destination_type"] = self.pick_from("Choose destination type", list(DESTINATION_TYPES), "Any")
        self.out("Destinations: " + ", ".join(catalog.destinations))
        values["destination"] = self.ask("Destination (press Enter for affordable suggestions)", None, "")
        self.out("Departure cities: " + ", ".join(catalog.departure_cities()))
        values["departure_city"] = self.ask("Departure city", catalog.resolve_departure_city, "Lahore")
        values["days"] = self.ask("Number of days", parse_days)
        days = values["days"]
        values["nights"] = self.ask(f"Number of nights (0-{days})", lambda v: parse_nights(v, days))
        self.out("Travel category:")
        values["travel_category"] = self.pick_from("Choose travel category", list(TRAVEL_CATEGORIES), "Standard")
        values["transport_preference"] = self.ask("Transportation preference (Auto, Bus, Private Car, Flight)", None, "Auto")
        values["accommodation_preference"] = self.ask(
            "Accommodation preference (Auto, Guest House, Standard Hotel, Premium Hotel)", None, "Auto")
        return values

    def plan_trip(self) -> None:
        while True:
            values = self.collect_trip_inputs()
            if not values["destination"]:
                if not self.choose_suggested_destination(values):
                    return
            try:
                plan = self.app.planner.start_plan(**values)
            except SmartPlannerError as exc:
                self.out(f"  ! {exc}")
                self.out("  Please re-enter the trip details.")
                continue
            break
        self.show_plan(plan)
        self.plan_decision()

    def choose_suggested_destination(self, values: dict) -> bool:
        options = self.app.planner.recommend_destinations(**{k: v for k, v in values.items() if k != "destination"})
        if not options:
            self.out("\n  No destination is affordable with these details. Try a bigger budget, fewer "
                     "travellers or fewer days.")
            return False
        self.out(f"\nAffordable destinations ({values['destination_type']}):")
        self.table(["#", "Destination", "Type", "Total", "Left over"],
                   [[i, o.name, o.category, format_pkr(o.breakdown.total), format_pkr(o.breakdown.remaining)]
                    for i, o in enumerate(options, start=1)], right=(3, 4))
        names = [o.name for o in options]
        values["destination"] = self.pick_from("Pick a destination", names, names[0])
        return True

    def find_destinations(self) -> None:
        values = self.collect_trip_inputs()
        values.pop("destination")
        options = self.app.planner.recommend_destinations(**values)
        if not options:
            self.out("\n  No destination is affordable with these details.")
            return
        self.out("\nAffordable destinations (preferred type first):")
        self.table(["Destination", "Type", "Total", "Per person", "Left over"],
                   [[o.name, o.category, format_pkr(o.breakdown.total), format_pkr(o.breakdown.cost_per_person),
                     format_pkr(o.breakdown.remaining)] for o in options], right=(2, 3, 4))

    def show_plan(self, plan, with_itinerary: bool = True) -> None:
        b, r = plan.breakdown, plan.request
        self.heading(f"TRIP PLAN: {b.destination.upper()}")
        state = "CONFIRMED" if plan.confirmed else "DRAFT (not confirmed)"
        self.out(f"  Plan ID: {plan.plan_id}   Status: {state}   Revision: {plan.revision}")
        self.out(f"  From {r.departure_city} | {b.travellers} traveller(s) | {b.days} day(s) / {b.nights} night(s)"
                 f" | {r.travel_category} | {b.transport_mode} | {b.accommodation_type}")
        self.out("")
        self.table(["Cost item", "Amount"], [
            ["Transportation", format_pkr(b.transportation)],
            [f"Accommodation ({b.rooms} room(s) x {b.nights} night(s))", format_pkr(b.accommodation)],
            ["Food", format_pkr(b.food)], ["Activities", format_pkr(b.activities)],
            ["Miscellaneous", format_pkr(b.miscellaneous)], ["Subtotal", format_pkr(b.subtotal)],
            [f"Emergency allowance ({b.emergency_percent:g}%)", format_pkr(b.emergency_allowance)],
            ["TOTAL ESTIMATED COST", format_pkr(b.total)],
            ["Cost per person", format_pkr(b.cost_per_person)],
            ["Available budget", format_pkr(b.budget)],
            ["Shortage" if b.shortage > 0 else "Remaining balance",
             format_pkr(b.shortage if b.shortage > 0 else b.remaining)],
        ], right=(1,))
        for note in b.notes:
            self.out(f"  Note: {note}")
        self.out(f"\n  FEASIBILITY: {b.status.upper()}")
        self.out("  " + self.app.checker.explain(b))
        self.out(f"  ({self.app.catalog.disclaimer})")
        if b.status == "Over Budget":
            self.show_optimization(self.app.planner.recommend(r))
        if with_itinerary:
            self.show_itinerary(plan)

    def show_itinerary(self, plan) -> None:
        self.out("\n  DAY-WISE ITINERARY")
        for day in plan.itinerary:
            self.out(f"  Day {day.day}: {day.title}")
            for item in day.activities:
                self.out(f"      - {item}")
            self.out(f"      Stay: {day.accommodation}")

    def show_optimization(self, report: OptimizationReport) -> None:
        self.heading("HOW TO MAKE THIS TRIP AFFORDABLE")
        info = report.increase_budget
        self.out(f"1. INCREASE BUDGET: you need at least {format_pkr(info['minimum_required_budget'])} "
                 f"(an extra {format_pkr(info['additional_required'])}).")
        if report.max_travellers:
            a = report.max_travellers
            self.out(f"2. REDUCE TRAVELLERS: up to {a.request.travellers} traveller(s) can go "
                     f"(total {format_pkr(a.breakdown.total)}, {format_pkr(a.breakdown.remaining)} left).")
        else:
            self.out("2. REDUCE TRAVELLERS: not enough even for one traveller." if
                     report.flags["cannot_afford_one_traveller"] else "2. REDUCE TRAVELLERS: not applicable.")
        if report.reduce_duration:
            a = report.reduce_duration
            self.out(f"3. REDUCE DURATION: {a.request.days} day(s)/{a.request.nights} night(s) fits "
                     f"(total {format_pkr(a.breakdown.total)}, {format_pkr(a.breakdown.remaining)} left).")
        else:
            self.out("3. REDUCE DURATION: even the shortest practical trip (1 day, 0 nights) is unaffordable."
                     if report.flags["minimum_duration_unaffordable"] else "3. REDUCE DURATION: not applicable.")
        if report.destination_options:
            self.out("4. CHANGE DESTINATION (same travellers and duration):")
            self.table(["Destination", "Total", "Left over"],
                       [[a.request.destination, format_pkr(a.breakdown.total), format_pkr(a.breakdown.remaining)]
                        for a in report.destination_options[:6]], right=(1, 2))
        else:
            self.out("4. CHANGE DESTINATION: no destination fits this budget with the same group and duration.")
        self.out(f"5. ADJUST PREFERENCES: {len(report.preference_options)} cheaper combination(s) of travel "
                 "category, transport and stay fit the budget.")
        if report.ranked:
            self.out("\n6. TOP RANKED AFFORDABLE ALTERNATIVES")
            self.table(["#", "Option", "Total", "Left over", "Score"],
                       [[a.rank, a.description[:44], format_pkr(a.breakdown.total),
                         format_pkr(a.breakdown.remaining), f"{a.score:.2f}"] for a in report.ranked[:5]],
                       right=(2, 3, 4))
        else:
            self.out("\n6. No affordable alternative exists. Increase the budget as shown in option 1.")

    def plan_decision(self) -> None:
        while True:
            choice = self.menu("WHAT NEXT?", ["Confirm and save this plan", "Modify this plan",
                                              "Show itinerary again", "Cancel (discard this plan)"],
                               back_label=None)
            if choice == 1:
                plan = self.app.planner.confirm()
                self.out(f"\n  Plan confirmed and saved ({plan.plan_id}). You can now generate its PDF.")
                if self.ask("Generate the PDF report now? (y/n)", _yes_no, "n"):
                    self.trip_pdf()
                return
            if choice == 2:
                self.modify_trip()
                if not self.app.planner.has_pending_changes:
                    return
            elif choice == 3 and self.app.planner.current_plan:
                self.show_itinerary(self.app.planner.current_plan)
            elif choice == 4:
                self.app.planner.cancel()
                self.out("  Plan discarded. Nothing was saved.")
                return

    def view_current_plan(self) -> None:
        plan = self.app.planner.current_plan
        if plan is None:
            raise ValidationError("There is no current plan. Plan a trip or load a saved one first.")
        self.show_plan(plan)

    FIELD_MENU = [("budget", "Budget"), ("travellers", "Number of travellers"), ("destination", "Destination"),
                  ("days", "Days"), ("nights", "Nights"), ("transport_preference", "Transportation"),
                  ("accommodation_preference", "Accommodation"), ("travel_category", "Travel category")]

    def modify_trip(self) -> None:
        planner = self.app.planner
        base = planner.current_plan
        if base is None:
            raise ValidationError("There is no trip to modify. Plan a trip or load a saved one first.")
        while True:
            req = planner.current_plan.request
            self.out("\nWhich details do you want to change? Enter numbers separated by commas (e.g. 2,4,5).")
            for i, (key, label) in enumerate(self.FIELD_MENU, start=1):
                self.out(f"  {i}. {label} (now: {getattr(req, key)})")
            picks = self.ask("Fields to change (or 'cancel')", _field_numbers(len(self.FIELD_MENU)))
            changes = {}
            for index in picks:
                key, label = self.FIELD_MENU[index - 1]
                current = getattr(req, key)
                if key == "budget":
                    changes[key] = self.ask(f"New {label}", parse_budget, current)
                elif key == "travellers":
                    changes[key] = self.ask(f"New {label}", parse_travellers, current)
                elif key == "days":
                    changes[key] = self.ask(f"New {label}", parse_days, current)
                elif key == "nights":
                    changes[key] = self.ask(f"New {label}", lambda v: parse_integer(v, "Number of nights", 0, 30), current)
                elif key == "destination":
                    changes[key] = self.ask(f"New {label}", self._destination_parser(), current)
                elif key == "travel_category":
                    changes[key] = self.pick_from("New travel category", list(TRAVEL_CATEGORIES), current)
                else:
                    changes[key] = self.ask(f"New {label} preference", None, current)
            try:
                planner.modify(**changes)
            except SmartPlannerError as exc:
                self.out(f"  ! {exc}")
                self.out("  The change was not applied. Your plan is unchanged.")
                continue
            if not self.review_loop():
                return

    def review_loop(self) -> bool:
        """Review / Confirm / Cancel. Returns True when the user wants to keep changing things."""
        planner = self.app.planner
        self.show_review()
        while True:
            choice = self.menu("REVIEW CHANGES", ["Review changes", "Confirm changes", "Cancel changes",
                                                  "Make more changes"], back_label=None)
            if choice == 1:
                self.show_review()
            elif choice == 2:
                plan = planner.confirm()
                self.out(f"\n  Changes confirmed and saved ({plan.plan_id}, revision {plan.revision}).")
                return False
            elif choice == 3:
                planner.cancel()
                self.out("  Changes cancelled. Your previous confirmed plan was not modified.")
                return False
            else:
                return True

    def show_review(self) -> None:
        review = self.app.planner.review_changes()
        plan = self.app.planner.draft_plan
        if review.is_new_plan:
            self.out("\n  This is a new plan that has not been confirmed yet.")
        else:
            self.out("\n  Changes compared with your confirmed plan:")
            self.table(["Field", "Old", "New"], [[c.field, c.old, c.new] for c in review.changes])
            self.table(["Cost", "Old", "New"], [[l, format_pkr(o), format_pkr(n)] for l, o, n in review.cost_lines],
                       right=(1, 2))
            sign = "+" if review.difference >= 0 else "-"
            self.out(f"  Total change: {sign}{format_pkr(abs(review.difference))}   "
                     f"Status: {review.old_status} -> {review.new_status}")
        self.show_plan(plan, with_itinerary=False)

    def saved_trips(self) -> None:
        plans = self.app.planner.saved_plans()
        if not plans:
            self.out("\n  No confirmed trips have been saved yet.")
            return
        self.table(["#", "Destination", "Travellers", "Duration", "Total", "Status", "Plan ID"],
                   [[i, p.request.destination, p.request.travellers, f"{p.request.days}D/{p.request.nights}N",
                     format_pkr(p.breakdown.total), p.breakdown.status, p.plan_id]
                    for i, p in enumerate(plans, start=1)], right=(2, 4))
        number = self.ask("Enter a trip number to load it (0 to go back)",
                          lambda v: parse_integer(v, "Trip number", 0, len(plans)), 0)
        if number:
            plan = self.app.planner.select_saved(plans[number - 1].plan_id)
            self.show_plan(plan)

    def trip_pdf(self) -> None:
        if self.app.planner.has_pending_changes:
            raise ValidationError("Please confirm or cancel your pending changes before generating a PDF.")
        record = self.app.generate_trip_report()
        self.out(f"\n  PDF report created: {record.path}")

    # =================================================================================================
    #  Monthly budget manager
    # =================================================================================================
    def budget_menu(self) -> None:
        while True:
            current = self.current_budget_id or "none selected"
            choice = self.menu(f"MONTHLY BUDGET MANAGER  (current: {current})", [
                "Create a monthly budget", "Select a budget", "Manage categories and planned amounts",
                "Add an expense", "Update an expense", "Delete an expense", "View expenses",
                "Financial analysis, savings and overspending", "Confirm budget and generate PDF",
                "View all budgets"], back_label="Back to main menu")
            if choice == 0:
                return
            try:
                {1: self.create_budget, 2: self.select_budget, 3: self.manage_categories,
                 4: self.add_expense, 5: self.update_expense, 6: self.delete_expense,
                 7: self.view_expenses, 8: self.analysis, 9: self.confirm_and_pdf,
                 10: self.list_budgets}[choice]()
            except CancelFlow:
                self.out("  Cancelled.")
            except SmartPlannerError as exc:
                self.out(f"  ! {exc}")

    def _budget(self):
        if not self.current_budget_id:
            raise ValidationError("Please create or select a budget first (options 1 or 2).")
        return self.app.budgets.get_budget(self.current_budget_id)

    def create_budget(self) -> None:
        self.out("\nType 'cancel' at any prompt to abandon this form.")
        month = self.ask("Budget month (YYYY-MM)", validate_month, now_local().strftime("%Y-%m"))
        self.out("Budget type:")
        budget_type = self.pick_from("Choose budget type", list(BUDGET_TYPES))
        total = self.ask("Total monthly available amount (PKR)",
                         lambda v: parse_budget(v))
        budget = self.app.budgets.create_budget(month, budget_type, total)
        self.current_budget_id = budget.budget_id
        self.out(f"\n  Created {budget.budget_type} budget for {budget.month} with {len(budget.categories)} categories.")
        if self.ask("Set planned amounts now? (y/n)", _yes_no, "y"):
            for name in budget.categories:
                amount = self.ask(f"  Planned amount for {name}", parse_planned_amount, 0)
                self.app.budgets.set_planned(budget.budget_id, name, amount)
            self.out("  Planned amounts saved.")
            if budget.is_over_allocated:
                self.out(f"  Warning: planned expenses ({format_pkr(budget.total_planned)}) exceed the "
                         f"available amount ({format_pkr(budget.total_available)}).")

    def list_budgets(self) -> list:
        budgets = self.app.budgets.list_budgets()
        if not budgets:
            self.out("\n  No budgets yet. Create one with option 1.")
            return []
        self.table(["#", "Month", "Type", "Available", "Spent", "Confirmed"],
                   [[i, b.month, b.budget_type, format_pkr(b.total_available), format_pkr(b.total_actual),
                     "yes" if b.confirmed else "no"] for i, b in enumerate(budgets, start=1)], right=(3, 4))
        return budgets

    def select_budget(self) -> None:
        budgets = self.list_budgets()
        if not budgets:
            return
        number = self.ask("Enter a budget number", lambda v: parse_integer(v, "Budget number", 1, len(budgets)))
        self.current_budget_id = budgets[number - 1].budget_id
        self.out(f"  Selected {self.current_budget_id}.")

    def manage_categories(self) -> None:
        budget = self._budget()
        while True:
            choice = self.menu("CATEGORIES", ["View categories", "Add a custom category", "Set planned amount",
                                              "Rename a category", "Remove a category"], back_label="Back")
            if choice == 0:
                return
            try:
                budget = self._budget()
                if choice == 1:
                    self.table(["Category", "Planned", "Actual"],
                               [[r.category, format_pkr(r.planned), format_pkr(r.actual)] for r in budget.category_rows()],
                               right=(1, 2))
                elif choice == 2:
                    name = self.ask("New category name")
                    amount = self.ask("Planned amount", parse_planned_amount, 0)
                    self.app.budgets.add_category(budget.budget_id, name, amount)
                    self.out("  Category added.")
                elif choice == 3:
                    name = self.pick_from("Category", budget.categories)
                    amount = self.ask("Planned amount", parse_planned_amount)
                    self.app.budgets.set_planned(budget.budget_id, name, amount)
                    self.out("  Planned amount updated.")
                elif choice == 4:
                    name = self.pick_from("Category to rename", budget.categories)
                    self.app.budgets.rename_category(budget.budget_id, name, self.ask("New name"))
                    self.out("  Category renamed.")
                elif choice == 5:
                    name = self.pick_from("Category to remove", budget.categories)
                    reassign = None
                    if any(e.category == name for e in budget.expenses):
                        self.out("  This category has expenses. Choose where to move them.")
                        reassign = self.pick_from("Move expenses to", [c for c in budget.categories if c != name])
                    self.app.budgets.remove_category(budget.budget_id, name, reassign)
                    self.out("  Category removed.")
            except CancelFlow:
                self.out("  Cancelled.")
            except SmartPlannerError as exc:
                self.out(f"  ! {exc}")

    def _pick_expense_id(self, budget) -> str:
        if not budget.expenses:
            raise ValidationError("This budget has no expenses yet.")
        self.show_expenses(budget.expenses)
        return self.ask("Expense ID (for example EXP-0001)")

    def add_expense(self) -> None:
        budget = self._budget()
        self.out("\nType 'cancel' at any prompt to abandon this form.")
        amount = self.ask("Expense amount (PKR)", parse_expense_amount)
        category = self.pick_from("Category", budget.categories)
        description = self.ask("Description", None, "")
        default_date = today_str() if today_str().startswith(budget.month) else f"{budget.month}-01"
        date = self.ask("Date (YYYY-MM-DD)", None, default_date)
        expense = self.app.budgets.add_expense(budget.budget_id, amount, category, description, date)
        self.out(f"  Recorded {expense.expense_id}: {format_pkr(expense.amount)} in {expense.category}.")
        self._warn_overspend(budget.budget_id, expense.category)

    def _warn_overspend(self, budget_id: str, category: str) -> None:
        budget = self.app.budgets.get_budget(budget_id)
        for row in budget.overspent_categories():
            if row.category == category:
                self.out(f"  Warning: '{category}' is over its planned amount by {format_pkr(-row.difference)}.")
        if budget.overall_overspend > 0:
            self.out(f"  Warning: total spending exceeds the available amount by {format_pkr(budget.overall_overspend)}.")

    def update_expense(self) -> None:
        budget = self._budget()
        expense_id = self._pick_expense_id(budget)
        expense = budget.get_expense(expense_id)
        self.out("Press Enter to keep the current value.")
        changes = {
            "amount": self.ask("Amount", parse_expense_amount, expense.amount),
            "category": self.pick_from("Category", budget.categories, expense.category),
            "description": self.ask("Description", None, expense.description),
            "date": self.ask("Date", None, expense.date),
        }
        self.app.budgets.update_expense(budget.budget_id, expense_id, **changes)
        self.out("  Expense updated.")

    def delete_expense(self) -> None:
        budget = self._budget()
        expense_id = self._pick_expense_id(budget)
        if self.ask(f"Delete {expense_id}? (y/n)", _yes_no, "n"):
            self.app.budgets.delete_expense(budget.budget_id, expense_id)
            self.out("  Expense deleted.")

    def show_expenses(self, expenses) -> None:
        if not expenses:
            self.out("\n  No expense records.")
            return
        self.table(["ID", "Date", "Category", "Description", "Amount"],
                   [[e.expense_id, e.date, e.category, e.description[:28], format_pkr(e.amount)]
                    for e in sorted(expenses, key=lambda e: (e.date, e.expense_id))], right=(4,))

    def view_expenses(self) -> None:
        budget = self._budget()
        choice = self.pick_from("View", ["All expenses", "One category"], "All expenses")
        if choice == "All expenses":
            self.show_expenses(budget.expenses)
        else:
            name = self.pick_from("Category", budget.categories)
            items = budget.expenses_by_category().get(name, [])
            self.show_expenses(items)
            self.out(f"  Category total: {format_pkr(sum(e.amount for e in items))}")

    def analysis(self) -> None:
        budget = self._budget()
        s = budget.summary()
        self.heading(f"{s['budget_type'].upper()} - {s['month']}")
        self.table(["Category", "Planned", "Actual", "Difference", "Status"],
                   [[r.category, format_pkr(r.planned), format_pkr(r.actual), format_pkr(r.difference), r.status]
                    for r in budget.category_rows()], right=(1, 2, 3))
        self.out("")
        for label, key in (("Total available", "total_available"), ("Total planned", "total_planned"),
                           ("Total actual", "total_actual"), ("Remaining balance", "remaining_balance"),
                           ("Unallocated", "unallocated"), ("Savings", "savings")):
            self.out(f"  {label:<18} {format_pkr(s[key]):>16}")
        self.out(f"  {'Savings percentage':<18} {s['savings_percentage']:>15.2f}%")
        if s["over_allocated"]:
            self.out("  Warning: planned expenses exceed the available amount.")
        if s["overspent_categories"]:
            self.out("  Overspent categories: " + ", ".join(
                f"{c['category']} (+{format_pkr(c['over_by'])})" for c in s["overspent_categories"]))
        else:
            self.out("  No category is overspent.")
        if s["overall_overspent"]:
            self.out(f"  OVERALL OVERSPENDING by {format_pkr(s['overall_overspend'])}.")

    def confirm_and_pdf(self) -> None:
        budget = self._budget()
        self.analysis()
        if not self.ask("Confirm this budget as final and generate the PDF? (y/n)", _yes_no, "n"):
            self.out("  Not confirmed. No PDF was generated.")
            return
        self.app.budgets.confirm_budget(budget.budget_id)
        record = self.app.generate_budget_report(budget.budget_id)
        self.out(f"\n  PDF report created: {record.path}")

    # =================================================================================================
    #  Reports / developer information
    # =================================================================================================
    def show_reports(self) -> None:
        reports = self.app.reports.list_reports()
        self.heading("PREVIOUS REPORTS")
        if not reports:
            self.out("  No reports have been generated yet.")
            return
        self.table(["Created", "Type", "Subject", "File", "Found"],
                   [[r.get("created_at", "")[:16].replace("T", " "), r.get("kind", ""), r.get("subject", ""),
                     r.get("filename", ""), "yes" if r["exists"] else "missing"] for r in reports])

    def show_developer(self) -> None:
        self.heading("DEVELOPER INFORMATION")
        info = self.app.developer_info()
        if not info["available"]:
            self.out("  Developer information is not available. Check config/developer.json.")
            return
        self.out(f"  Name:    {info['developer_name']}")
        self.out(f"  GitHub:  {info['github_username']}")
        self.out(f"  Email:   {info['email']}")
        if info["placeholder"]:
            self.out("  (GitHub username is still a template placeholder - edit config/developer.json.)")


def _yes_no(value: str) -> bool:
    text = value.strip().lower()
    if text in ("y", "yes"):
        return True
    if text in ("n", "no"):
        return False
    raise ValidationError("Please answer y or n.")


def _field_numbers(maximum: int):
    def parse(value: str) -> list:
        try:
            numbers = [int(part) for part in value.replace(" ", "").split(",") if part]
        except ValueError:
            raise ValidationError("Enter field numbers separated by commas, for example 2,4,5.") from None
        if not numbers or any(n < 1 or n > maximum for n in numbers):
            raise ValidationError(f"Field numbers must be between 1 and {maximum}.")
        return sorted(set(numbers))
    return parse
