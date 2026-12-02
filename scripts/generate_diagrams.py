"""Generate the eight SVG diagrams in docs/diagrams/ (plain SVG, no scripts - renders on GitHub).
Every box maps to a real module/class in this repository.   Usage:  python scripts/generate_diagrams.py [--png]"""
import sys
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "diagrams"
C = dict(ink="#14212b", muted="#5d6b78", line="#6b7c8a", teal="#0f766e", tealL="#d9f2ee", navy="#10263a", navyL="#e4ecf4",
         amber="#e8a317", amberL="#fff3d6", red="#c62f2f", redL="#fde8e8", green="#18794e", greenL="#dff5e9", white="#ffffff", bg="#f7f9fb")
FONT = "font-family=\"Segoe UI, Helvetica, Arial, sans-serif\""


class Svg:
    def __init__(self, w, h, title, desc):
        self.w, self.h, self.parts, self.title, self.desc = w, h, [], title, desc

    def add(self, s): self.parts.append(s)

    def text(self, x, y, s, size=13, weight="400", fill=None, anchor="start", family=None):
        fam = f' font-family="{family}"' if family else ""
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill or C["ink"]}" text-anchor="{anchor}"{fam}>{escape(str(s))}</text>')

    def rect(self, x, y, w, h, fill=C["white"], stroke=C["line"], r=8, sw=1.4, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def box(self, x, y, w, h, title, lines=(), fill=C["white"], stroke=C["teal"], head=C["teal"], size=12):
        self.rect(x, y, w, h, fill, stroke)
        self.add(f'<path d="M{x} {y+28} V{y+8} a8 8 0 0 1 8 -8 H{x+w-8} a8 8 0 0 1 8 8 V{y+28} Z" fill="{head}"/>')
        self.text(x + w / 2, y + 19, title, 13, "700", C["white"], "middle")
        for i, line in enumerate(lines):
            self.text(x + 10, y + 46 + i * (size + 5), line, size, fill=C["ink"])

    def pill(self, x, y, w, h, s, fill=C["tealL"], stroke=C["teal"], size=12, weight="600"):
        self.rect(x, y, w, h, fill, stroke, r=h / 2)
        self.text(x + w / 2, y + h / 2 + size / 3, s, size, weight, C["ink"], "middle")

    def line(self, pts, label=None, arrow=True, dash=None, color=C["line"], lx=None, ly=None, hollow=False, diamond=False):
        d = "M" + " L".join(f"{x} {y}" for x, y in pts)
        mark = ' marker-end="url(#hollow)"' if hollow else (' marker-end="url(#arrow)"' if arrow else "")
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{da}{mark}/>')
        if diamond:
            x, y = pts[0]; self.add(f'<path d="M{x} {y} l7 -5 l7 5 l-7 5 Z" fill="{C["white"]}" stroke="{color}" stroke-width="1.4" transform="translate({0},{0})"/>')
        if label:
            mx = lx if lx is not None else (pts[0][0] + pts[-1][0]) / 2
            my = ly if ly is not None else (pts[0][1] + pts[-1][1]) / 2 - 6
            self.text(mx, my, label, 11, fill=C["muted"], anchor="middle")

    def save(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" '
                f'aria-labelledby="t d" {FONT}><title id="t">{escape(self.title)}</title><desc id="d">{escape(self.desc)}</desc>'
                f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 Z" fill="{C["line"]}"/></marker>'
                f'<marker id="hollow" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="11" markerHeight="11" orient="auto"><path d="M1 1 L11 6 L1 11 Z" fill="#fff" stroke="{C["line"]}" stroke-width="1.4"/></marker></defs>'
                f'<rect width="{self.w}" height="{self.h}" fill="{C["bg"]}"/>')
        self.text(24, 34, self.title, 20, "700", C["navy"])
        (OUT / name).write_text(head + "".join(self.parts) + "</svg>\n", encoding="utf-8")
        print("wrote", name)


def flow_node(s, cx, y, w, h, label, kind="proc"):
    x = cx - w / 2
    if kind == "start":
        s.pill(x, y, w, h, label, C["navy"], C["navy"]); s.parts[-1] = s.parts[-1].replace(f'fill="{C["ink"]}"', f'fill="{C["white"]}"')
    elif kind == "dec":
        s.add(f'<path d="M{cx} {y} L{cx+w/2} {y+h/2} L{cx} {y+h} L{cx-w/2} {y+h/2} Z" fill="{C["amberL"]}" stroke="{C["amber"]}" stroke-width="1.5"/>')
        s.text(cx, y + h / 2 + 4, label, 12, "600", anchor="middle")
    elif kind == "io":
        s.add(f'<path d="M{x+14} {y} H{x+w} L{x+w-14} {y+h} H{x} Z" fill="{C["navyL"]}" stroke="{C["navy"]}" stroke-width="1.4"/>')
        s.text(cx, y + h / 2 + 4, label, 12, anchor="middle")
    elif kind == "store":
        s.rect(x, y, w, h, C["greenL"], C["green"], r=4); s.text(cx, y + h / 2 + 4, label, 12, anchor="middle")
    elif kind == "bad":
        s.rect(x, y, w, h, C["redL"], C["red"]); s.text(cx, y + h / 2 + 4, label, 12, anchor="middle")
    else:
        s.rect(x, y, w, h, C["tealL"], C["teal"]); s.text(cx, y + h / 2 + 4, label, 12, anchor="middle")


# --------------------------------------------------------------------------------------------------------- 1
def system_architecture():
    s = Svg(1100, 800, "System Architecture - Smart Life Planner", "Layered architecture: interfaces, facade, services, models, utilities and JSON/PDF storage.")
    def layer(y, h, label): s.rect(24, y, 1052, h, C["white"], "#cfd8e0", r=12, dash="5 4"); s.text(40, y + 20, label, 12, "700", C["muted"])
    layer(56, 124, "PRESENTATION  (ui/)"); layer(196, 96, "APPLICATION FACADE  (services/smart_life_planner.py)")
    layer(308, 250, "BUSINESS SERVICES  (services/)"); layer(574, 100, "DOMAIN MODELS  (models/)"); layer(690, 92, "INFRASTRUCTURE  (utils/, storage)")
    s.box(60, 96, 320, 70, "ConsoleUI   ui/cli.py", ["Menu-driven terminal app (python main.py)"], stroke=C["navy"], head=C["navy"])
    s.box(420, 96, 380, 70, "Web dashboard   ui/web_server.py + ui/web/", ["Local JSON API + single-page UI (python main.py --gui)"], stroke=C["navy"], head=C["navy"])
    s.box(840, 96, 200, 70, "main.py", ["argparse entry point"], stroke=C["navy"], head=C["navy"])
    s.box(300, 232, 500, 52, "SmartLifePlanner (facade)", ["Wires every service together; shared by both UIs"], head=C["amber"], stroke=C["amber"])
    xs = [40, 232, 424, 616, 808]
    s.box(xs[0], 332, 180, 96, "TripPlanner", ["start_plan / modify", "review_changes", "confirm / cancel"])
    s.box(xs[1], 332, 180, 96, "TripCostCalculator", ["calculate()", "rooms = ceil(n / cap)"])
    s.box(xs[2], 332, 180, 96, "TripFeasibilityChecker", ["classify / assess", "explain()"])
    s.box(xs[3], 332, 180, 96, "TripOptimizer", ["6 alternatives", "rank() weighted score"])
    s.box(xs[4], 332, 220, 96, "ItineraryGenerator", ["day-wise plan from days", "and nights"])
    s.box(40, 444, 300, 90, "MonthlyBudgetManager", ["budget + category + expense CRUD", "analysis(), confirm_budget()"])
    s.box(370, 444, 300, 90, "ReportGenerator", ["builds report data, checks confirmation", "unique IDs, writes PDFs"])
    s.box(700, 444, 150, 90, "ActivityLog", ["deque (recent", "activity history)"])
    s.box(870, 444, 190, 90, "pdf/pdf_generator", ["PDFReportGenerator", "ReportLab, footer+pages"], head=C["navy"], stroke=C["navy"])
    for n, x, w in [("Destination / Catalog", 40, 210), ("TripRequest / TripPlan", 270, 210), ("Budget (Home&Kitchen, Personal)", 500, 290), ("Expense", 810, 110)]:
        s.pill(x, 614, w, 36, n, C["navyL"], C["navy"])
    s.pill(940, 614, 100, 36, "Itinerary", C["navyL"], C["navy"])
    s.pill(40, 726, 220, 36, "validators.py", C["greenL"], C["green"]); s.pill(280, 726, 220, 36, "calculations.py", C["greenL"], C["green"])
    s.pill(520, 726, 220, 36, "time_utils.py (system tz)", C["greenL"], C["green"]); s.pill(760, 726, 140, 36, "DataManager", C["greenL"], C["green"])
    s.pill(920, 726, 140, 36, "data/*.json  reports/", C["amberL"], C["amber"], size=11)
    s.line([(220, 166), (220, 232 - 0), (300, 258)], arrow=False); s.line([(220, 200), (300, 258)], arrow=True) if False else None
    s.line([(220, 166), (220, 258), (300, 258)]); s.line([(610, 166), (610, 232)]); s.line([(940, 166), (940, 258), (800, 258)])
    s.line([(550, 284), (550, 308)], label="delegates", lx=602, ly=303)
    s.line([(550, 558), (550, 574)]); s.line([(550, 674), (550, 690)])
    s.save("system_architecture.svg")


# --------------------------------------------------------------------------------------------------------- 2
def use_case():
    s = Svg(1100, 860, "UML Use Case Diagram", "Actors User and Developer with the use cases of both modules.")
    s.rect(180, 56, 760, 360, C["white"], C["teal"], r=14); s.text(200, 80, "Module 1 - Pakistan Trip Planner", 14, "700", C["teal"])
    s.rect(180, 436, 760, 380, C["white"], C["navy"], r=14); s.text(200, 460, "Module 2 - Monthly Budget Manager", 14, "700", C["navy"])
    def uc(cx, cy, label, c=C["teal"], f=C["tealL"]):
        s.add(f'<ellipse cx="{cx}" cy="{cy}" rx="108" ry="24" fill="{f}" stroke="{c}" stroke-width="1.4"/>'); s.text(cx, cy + 4, label, 12, anchor="middle")
    trip = [("Enter trip inputs", 320, 120), ("Compare destinations", 320, 190), ("Check feasibility", 320, 260), ("View ranked alternatives", 320, 330),
            ("Modify trip (review)", 560, 120), ("Confirm / cancel changes", 560, 190), ("View day-wise itinerary", 560, 260), ("Generate trip PDF", 560, 330),
            ("Browse saved trips", 800, 190)]
    for l, x, y in trip: uc(x, y, l)
    bud = [("Create monthly budget", 320, 520), ("Manage categories", 320, 590), ("Set planned amounts", 320, 660), ("Record / update / delete expense", 320, 730),
           ("View expenses by category", 560, 520), ("See savings & overspending", 560, 590), ("Confirm budget", 560, 660), ("Generate monthly PDF", 560, 730),
           ("Save / load records", 800, 590)]
    for l, x, y in bud: uc(x, y, l, C["navy"], C["navyL"])
    uc(800, 330, "View previous reports", C["amber"], C["amberL"]); uc(800, 730, "Developer information", C["amber"], C["amberL"])
    def actor(x, y, name):
        s.add(f'<circle cx="{x}" cy="{y}" r="14" fill="#fff" stroke="{C["ink"]}" stroke-width="1.6"/><path d="M{x} {y+14} V{y+54} M{x-24} {y+30} H{x+24} M{x} {y+54} L{x-20} {y+84} M{x} {y+54} L{x+20} {y+84}" stroke="{C["ink"]}" stroke-width="1.6" fill="none"/>')
        s.text(x, y + 106, name, 13, "700", anchor="middle")
    actor(80, 330, "User"); actor(1010, 610, "Developer")
    for _, x, y in trip[:4]: s.line([(104, 360), (x - 108, y)], arrow=False, color="#9fb0bd")
    s.text(24, 470, "The User takes part in", 11, fill=C["muted"]); s.text(24, 485, "every use case of both", 11, fill=C["muted"]); s.text(24, 500, "modules (lines abbreviated).", 11, fill=C["muted"])
    for _, x, y in bud[:4]: s.line([(104, 380), (x - 108, y)], arrow=False, color="#9fb0bd")
    s.line([(1010, 610), (908, 730)], arrow=False, color="#9fb0bd", label="edits config/developer.json", lx=985, ly=775)
    s.line([(668, 330), (692, 330)], arrow=False)
    s.line([(560, 354), (560, 400)], arrow=False, dash="4 3"); s.text(570, 392, "<<include>> confirmation", 11, fill=C["muted"])
    s.line([(560, 754), (560, 800)], arrow=False, dash="4 3"); s.text(570, 794, "<<include>> confirmation", 11, fill=C["muted"])
    s.save("use_case_diagram.svg")


# --------------------------------------------------------------------------------------------------------- 3
def class_diagram():
    s = Svg(1500, 1040, "UML Class Diagram", "Main classes, attributes, methods and relationships.")
    s.box(30, 60, 330, 250, "SmartLifePlanner", ["+repository: DataManager", "+catalog: DestinationCatalog", "+planner: TripPlanner", "+budgets: MonthlyBudgetManager", "+reports: ReportGenerator", "+activity_log: ActivityLog", "+developer: DeveloperConfig", "+warnings: list", "+generate_trip_report()", "+generate_budget_report()", "+dashboard_summary()"], head=C["amber"], stroke=C["amber"])
    s.box(410, 60, 330, 270, "TripPlanner", ["-_plans: dict", "-_confirmed / _draft: TripPlan", "+optimizer, +itinerary_generator", "+build_request(**raw)", "+evaluate(request): TripPlan", "+start_plan(**raw)", "+modify(**changes)", "+review_changes(): ChangeReview", "+confirm() / +cancel()", "+recommend(request)", "+select_saved() / delete_saved()"])
    s.box(790, 60, 320, 120, "TripCostCalculator", ["+emergency_percent", "+calculate(request, destination)", "+transport_cost_per_person()"])
    s.box(790, 200, 320, 110, "TripFeasibilityChecker", ["+classify(total, budget): str", "+assess(breakdown)", "+explain(breakdown): str"])
    s.box(1150, 60, 320, 250, "TripOptimizer", ["+WEIGHTS: dict", "+increase_budget()", "+max_travellers()", "+reduce_duration()", "+change_destination()", "+adjust_preferences()", "+score() / +rank()", "+recommend(): OptimizationReport"])
    s.box(410, 370, 330, 190, "TripPlan", ["+plan_id, revision, confirmed", "+request: TripRequest", "+breakdown: TripCostBreakdown", "+itinerary: list[ItineraryDay]", "+status: str", "+to_dict() / from_dict()"])
    s.box(790, 370, 320, 190, "TripRequest / TripCostBreakdown", ["TripRequest: budget, travellers,", "  destination, days, nights ...", "  with_changes(**changes)", "TripCostBreakdown: transport,", "  accommodation, food, activities,", "  misc, emergency, total, verify()"])
    s.box(1150, 370, 320, 190, "Destination / DestinationCatalog", ["Destination: name, region, category,", "  room_capacity, cost tables", "  resolve_transport/accommodation()", "DestinationCatalog: destinations,", "  emergency_percent, get(name)"])
    s.box(30, 370, 330, 120, "ItineraryGenerator", ["+generate(destination, request,", "           breakdown): list[ItineraryDay]"])
    s.box(30, 610, 330, 250, "MonthlyBudgetManager", ["-_budgets: dict", "+create_budget()", "+add_category() / set_planned()", "+add_expense() / update_expense()", "+delete_expense()", "+confirm_budget()", "+analysis(): BudgetAnalysis", "+recent_expenses()", "+load() / +save()"])
    s.box(410, 610, 330, 340, "Budget  (base class)", ["-_budget_id, _month, _total_available", "-_categories: dict, _expenses: list", "-_confirmed: bool", "+add_category / rename / remove", "+add_expense / update / delete", "+total_planned / total_actual", "+remaining_balance / unallocated", "+savings / savings_percentage", "+overspent_categories()", "+category_rows(): list[CategoryRow]", "+actual_by_category(): Counter", "+expenses_by_category(): defaultdict"])
    s.box(790, 610, 320, 62, "HomeKitchenBudget", ["extends Budget (11 default categories)"], head=C["navy"], stroke=C["navy"])
    s.box(790, 690, 320, 62, "PersonalFinanceBudget", ["extends Budget (11 default categories)"], head=C["navy"], stroke=C["navy"])
    s.box(790, 780, 320, 170, "Expense", ["-_expense_id, _created_at", "-_category, _amount, _date", "+description", "(properties validate on set)", "+to_dict() / from_dict()"], head=C["navy"], stroke=C["navy"])
    s.box(1150, 610, 320, 160, "ReportGenerator", ["+trip_report_data(plan)", "+budget_report_data(budget)", "+generate_trip_pdf(plan)", "+generate_budget_pdf(budget)", "+list_reports()"])
    s.box(1150, 810, 320, 130, "PDFReportGenerator", ["+build_trip_pdf(data): bytes", "+build_budget_pdf(data): bytes", "+write_unique(dir, stem, bytes)"], head=C["navy"], stroke=C["navy"])
    s.box(790, 960 - 10, 0, 0, "", []) if False else None
    s.add(f'<text x="30" y="990" font-size="12" fill="{C["muted"]}">DataManager (utils/data_manager.py): read_json / write_json / load_* / save_* / backup_file - used by TripPlanner, MonthlyBudgetManager and ReportGenerator.</text>')
    s.add(f'<text x="30" y="1010" font-size="12" fill="{C["muted"]}">ActivityLog (services/activity_log.py): deque(maxlen) of ActivityRecord namedtuples. Collections: Counter, defaultdict, deque, namedtuple.</text>')
    # relationships
    s.line([(360, 150), (410, 150)], label="has", lx=385, ly=142)
    s.line([(740, 100), (790, 100)], label="uses"); s.line([(740, 150), (790, 250)], label="uses", lx=770, ly=190)
    s.line([(1150, 100), (1110, 100)], label="uses", lx=1130, ly=92)
    s.line([(575, 330), (575, 370)], label="creates", lx=610, ly=355)
    s.line([(740, 450), (790, 450)], label="has-a", arrow=False)
    s.line([(790, 641), (740, 641)], hollow=True, label="extends", lx=765, ly=633); s.line([(790, 721), (770, 721), (770, 641)], arrow=False)
    s.line([(960, 700), (960, 720), (575, 720)], arrow=False, dash="3 3") if False else None
    s.line([(740, 850), (790, 850)], label="1..*", arrow=False, lx=765, ly=842)
    s.line([(360, 730), (410, 730)], label="manages", lx=385, ly=722)
    s.line([(1310, 770), (1310, 810)], label="uses", lx=1335, ly=795)
    s.line([(360, 430), (410, 430)], label="used by", lx=385, ly=422)
    s.save("class_diagram.svg")


# --------------------------------------------------------------------------------------------------------- 4
def activity():
    s = Svg(1100, 1160, "UML Activity Diagram - Plan, Adjust and Confirm a Trip", "Activity flow with validation, feasibility, alternatives, review, confirm or cancel, and PDF generation.")
    cx = 400
    steps = [(60, "start", "Start", 160, 40), (126, "io", "Enter budget, travellers, destination, days, nights, category", 400, 44), (200, "proc", "Validate inputs (validators.py)", 400, 44),
             (270, "dec", "Valid?", 190, 70), (390, "proc", "Calculate costs (TripCostCalculator)", 400, 44), (464, "proc", "Classify status (TripFeasibilityChecker)", 400, 44),
             (540, "dec", "Over budget?", 200, 70), (660, "proc", "TripOptimizer re-prices alternatives and ranks them", 400, 44),
             (734, "io", "Show result, shortage and alternatives", 400, 44), (808, "dec", "Modify?", 190, 70), (920, "proc", "Review changes (draft only)", 400, 44),
             (994, "dec", "Confirm?", 190, 70)]
    for y, k, l, w, h in steps: flow_node(s, cx, y, w, h, l, k)
    for a, b in [(100, 126), (170, 200), (244, 270), (340, 390), (434, 464), (508, 540), (610, 660), (704, 734), (778, 808), (878, 920), (964, 994)]:
        s.line([(cx, a), (cx, b)])
    s.text(cx + 12, 372, "yes", 11, fill=C["green"]); s.text(cx + 12, 640, "yes", 11, fill=C["red"]); s.text(cx + 12, 902, "no", 11, fill=C["muted"])
    flow_node(s, 800, 283, 240, 44, "Show clear error, re-enter", "bad")
    s.line([(cx + 95, 305), (680, 305)], label="no", lx=540, ly=298)
    s.line([(800, 283), (800, 148), (cx + 200, 148)], dash="4 3")
    s.line([(cx + 100, 575), (cx + 330, 575), (cx + 330, 756), (cx + 200, 756)], label="no (within / exact)", lx=cx + 215, ly=568)
    s.line([(cx - 95, 843), (60, 843), (60, 486), (cx - 200, 486)], dash="4 3", label="yes: apply changes, recalculate", lx=160, ly=620)
    flow_node(s, 800, 1008, 240, 44, "Save to data/trips.json", "store"); s.line([(cx + 95, 1029), (680, 1029)], label="yes", lx=540, ly=1022)
    flow_node(s, 400, 1096, 300, 40, "Generate PDF (ReportLab) to reports/", "store"); s.line([(800, 1052), (800, 1116), (550, 1116)])
    flow_node(s, 800, 920, 240, 44, "Discard draft - confirmed plan kept", "bad"); s.line([(cx + 95, 1029), (cx + 95, 1060), (640, 1060), (640, 942), (680, 942)], arrow=True, dash="4 3")
    s.text(cx + 105, 1080, "no (cancel)", 11, fill=C["muted"])
    s.save("activity_diagram.svg")


# --------------------------------------------------------------------------------------------------------- 5
def sequence():
    s = Svg(1500, 860, "UML Sequence Diagram - Trip plan, alternatives, confirm and PDF", "Messages between the user, UI, facade, planner, calculator, checker, optimizer, data manager and report generators.")
    names = ["User", "UI", "TripPlanner", "TripCost\nCalculator", "Feasibility\nChecker", "TripOptimizer", "DataManager", "Report\nGenerator", "PDFReport\nGenerator"]
    xs = [90 + i * 165 for i in range(len(names))]
    for x, n in zip(xs, names):
        parts = n.split("\n"); s.rect(x - 62, 56, 124, 44 if len(parts) > 1 else 36, C["tealL"] if n != "User" else C["amberL"], C["teal"] if n != "User" else C["amber"])
        for i, p in enumerate(parts): s.text(x, 78 + i * 15, p, 12, "700", anchor="middle")
        s.add(f'<line x1="{x}" y1="104" x2="{x}" y2="830" stroke="#b8c4ce" stroke-width="1.2" stroke-dasharray="5 4"/>')
    def msg(i, j, y, label, ret=False):
        a, b = xs[i], xs[j]
        s.line([(a, y), (b, y)], dash="5 3" if ret else None, color=C["muted"] if ret else C["line"])
        s.text((a + b) / 2, y - 6, label, 11, fill=C["ink"], anchor="middle")
    y = 140
    seq = [(0, 1, "enter trip inputs", 0), (1, 2, "start_plan(**raw)", 0), (2, 2, "build_request() - validate", 0), (2, 3, "calculate(request, destination)", 0), (3, 2, "TripCostBreakdown", 1),
           (2, 4, "assess(breakdown)", 0), (4, 2, "status: Within / Exact / Over", 1), (2, 5, "recommend(request)  [if Over Budget]", 0), (5, 3, "recalculate every alternative", 0),
           (5, 2, "ranked Alternatives (all fit budget)", 1), (2, 1, "TripPlan (draft) + itinerary", 1), (1, 0, "show costs & alternatives", 1),
           (0, 1, "modify / review / confirm", 0), (1, 2, "confirm()", 0), (2, 6, "save_trips(trips.json)", 0), (6, 2, "ok", 1),
           (0, 1, "generate PDF", 0), (1, 7, "generate_trip_pdf(plan)", 0), (7, 7, "check confirmed, build report data", 0), (7, 8, "build_trip_pdf(data)", 0),
           (8, 7, "PDF bytes (footer on every page)", 1), (7, 6, "write_unique + add_report_reference", 0), (7, 1, "ReportRecord (path, report_id)", 1)]
    for i, j, label, ret in seq:
        if i == j:
            x = xs[i]; s.add(f'<path d="M{x} {y} h38 v20 h-38" fill="none" stroke="{C["line"]}" stroke-width="1.6" marker-end="url(#arrow)"/>'); s.text(x + 46, y + 8, label, 11); y += 36; continue
        msg(i, j, y + 12, label, bool(ret)); y += 31
    s.save("sequence_diagram.svg")


# --------------------------------------------------------------------------------------------------------- 6
def app_workflow():
    s = Svg(1100, 720, "Application Workflow - Main Menu Loop", "Main menu loops until Exit; each choice opens a module submenu or screen.")
    flow_node(s, 550, 60, 200, 40, "python main.py", "start")
    flow_node(s, 550, 130, 300, 44, "Load data (destinations, trips, budgets, developer)")
    flow_node(s, 550, 205, 300, 56, "Show MAIN MENU (1-5)", "io")
    flow_node(s, 550, 300, 220, 80, "Choice valid?", "dec")
    s.line([(550, 100), (550, 130)]); s.line([(550, 174), (550, 205)]); s.line([(550, 261), (550, 300)])
    flow_node(s, 900, 316, 220, 44, "Show error, re-prompt", "bad"); s.line([(660, 340), (790, 338)], label="no", lx=725, ly=330); s.line([(900, 316), (900, 233), (700, 233)], dash="4 3")
    opts = [(110, "1. Pakistan Trip Planner"), (330, "2. Monthly Budget Manager"), (550, "3. View Previous Reports"), (770, "4. Developer Information"), (990, "5. Exit")]
    for x, l in opts:
        flow_node(s, x, 460, 190, 56, l); s.line([(550, 380), (550, 410), (x, 410), (x, 460)])
    s.text(556, 398, "yes - route by choice", 11, fill=C["green"])
    flow_node(s, 110, 580, 190, 56, "Trip submenu (loop)", "io"); flow_node(s, 330, 580, 190, 56, "Budget submenu (loop)", "io")
    flow_node(s, 550, 580, 190, 56, "List PDF references", "io"); flow_node(s, 770, 580, 190, 56, "Show config/developer.json", "io")
    for x in (110, 330, 550, 770): s.line([(x, 516), (x, 580)])
    flow_node(s, 990, 580, 190, 56, "Save & exit (drafts dropped)", "bad"); s.line([(990, 516), (990, 580)])
    s.line([(110, 636), (110, 690), (40, 690), (40, 233), (400, 233)], dash="4 3"); s.line([(330, 636), (330, 690)], arrow=False); s.line([(550, 636), (550, 690)], arrow=False); s.line([(770, 636), (770, 690)], arrow=False)
    s.line([(110, 690), (770, 690)], arrow=False, dash="4 3"); s.text(430, 708, "return to main menu - loop continues until Exit", 11, fill=C["muted"], anchor="middle")
    s.line([(990, 636), (990, 680)]); flow_node(s, 990, 680, 100, 30, "End", "start")
    s.save("application_workflow.svg")


# --------------------------------------------------------------------------------------------------------- 7
def trip_workflow():
    s = Svg(1100, 880, "Trip Planner Workflow", "Inputs, calculation, feasibility, six alternatives, ranking, dynamic modification, confirmation and PDF.")
    cx = 330
    nodes = [(60, "io", "Budget, travellers, destination/type, city, days, nights, category, preferences"), (130, "proc", "Validate (limits: travellers, days; nights <= days; 0 nights ok)"),
             (200, "proc", "transport = cost x travellers"), (260, "proc", "rooms = ceil(travellers / capacity)"), (320, "proc", "accommodation = room cost x rooms x nights"),
             (380, "proc", "food = per-person-day x travellers x days"), (440, "proc", "activities + misc + emergency % -> total, per person"),
             (500, "dec", "total vs budget")]
    for y, k, l in nodes:
        flow_node(s, cx, y, 520 if k != "dec" else 230, 44 if k != "dec" else 74, l, k)
    for a, b in [(104, 130), (174, 200), (244, 260), (304, 320), (364, 380), (424, 440), (484, 500)]: s.line([(cx, a), (cx, b)])
    flow_node(s, 800, 500, 200, 44, "Within / Exactly Within", "store"); s.line([(cx + 115, 537), (700, 522)])
    flow_node(s, cx, 620, 520, 44, "OVER BUDGET: explain shortage (cost drivers)", "bad"); s.line([(cx, 574), (cx, 620)])
    alts = ["1 Increase budget", "2 Reduce travellers", "3 Reduce duration", "4 Change destination", "5 Adjust preferences", "6 Rank all (weights)"]
    for i, a in enumerate(alts): flow_node(s, 100 + i * 170, 710, 160, 44, a)
    s.line([(cx, 664), (cx, 685)], arrow=False); s.line([(100, 685), (950, 685)], arrow=False)
    for i in range(6): s.line([(100 + i * 170, 685), (100 + i * 170, 710)])
    s.text(40, 790, "Every alternative is re-priced with TripCostCalculator and kept ONLY if its complete cost fits the budget.", 12, "600", C["teal"])
    flow_node(s, 330, 830, 280, 40, "Draft -> Review -> Confirm / Cancel", "dec") if False else None
    s.text(40, 820, "Then: modify any field (draft) -> review before/after -> Confirm saves to trips.json, Cancel keeps the old plan -> PDF only after confirm.", 12, fill=C["ink"])
    s.save("trip_planner_workflow.svg")


# --------------------------------------------------------------------------------------------------------- 8
def budget_workflow():
    s = Svg(1100, 820, "Monthly Budget Manager Workflow", "Create a budget of a chosen type, manage categories, record expenses, analyse, confirm and export a PDF.")
    cx = 330
    nodes = [(60, "io", "Month, budget type (Home & Kitchen / Personal Finance), total amount"), (130, "proc", "Validate amount > 0, month format, no duplicate month+type"),
             (200, "proc", "Create Budget with default categories (+ custom categories)"), (270, "proc", "Set planned amounts (>= 0; warn if planned > available)"),
             (340, "io", "Add / update / delete expense (amount > 0, category exists, unique ID)"), (410, "proc", "Recalculate: planned, actual (Counter), remaining, savings %")]
    for y, k, l in nodes: flow_node(s, cx, y, 540, 44, l, k)
    for a, b in [(104, 130), (174, 200), (244, 270), (314, 340), (384, 410)]: s.line([(cx, a), (cx, b)])
    flow_node(s, cx, 490, 260, 74, "Category or total overspent?", "dec"); s.line([(cx, 454), (cx, 490)])
    flow_node(s, 740, 475, 260, 44, "Flag overspending categories", "bad"); s.line([(cx + 130, 527), (610, 500)], label="yes", lx=520, ly=508)
    flow_node(s, 740, 545, 260, 44, "Savings = available - actual", "store"); s.line([(cx + 130, 527), (610, 567)], label="no", lx=520, ly=560)
    s.line([(cx - 130, 527), (40, 527), (40, 362), (60, 362)], dash="4 3", label="more edits", lx=100, ly=520)
    flow_node(s, cx, 640, 540, 44, "Review analysis, savings, unallocated amount", "io"); s.line([(cx, 564), (cx, 640)])
    flow_node(s, cx, 710, 260, 70, "Confirm budget?", "dec"); s.line([(cx, 684), (cx, 710)])
    flow_node(s, 740, 727, 280, 44, "Generate PDF -> reports/ + reference", "store"); s.line([(cx + 130, 745), (600, 749)], label="yes", lx=520, ly=741)
    s.line([(cx - 130, 745), (40, 745), (40, 540)], dash="4 3", arrow=False); s.text(60, 738, "no - keep editing", 11, fill=C["muted"])
    s.text(40, 800, "Edits after confirmation withdraw the confirmation, so a PDF always matches the numbers shown. Budgets persist to data/budgets.json.", 12, fill=C["ink"])
    s.save("budget_manager_workflow.svg")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for f in (system_architecture, use_case, class_diagram, activity, sequence, app_workflow, trip_workflow, budget_workflow): f()
    if "--png" in sys.argv:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            for svg in sorted(OUT.glob("*.svg")):
                pg.goto(svg.resolve().as_uri()); box = pg.evaluate("[document.documentElement.width.baseVal.value, document.documentElement.height.baseVal.value]")
                pg.set_viewport_size({"width": int(box[0]), "height": int(box[1])}); pg.screenshot(path=str(svg.with_suffix(".png")))
            b.close()
