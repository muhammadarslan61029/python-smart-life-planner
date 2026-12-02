"""Local web dashboard for Smart Life Planner (standard library only).

``python main.py --gui`` starts this server on 127.0.0.1 and opens the browser.
The server is a thin JSON layer over :class:`SmartLifePlanner`: every rule,
calculation and validation still lives in the services, so the web screens, the
console menu and the tests all share exactly the same logic.
"""
from __future__ import annotations

import json
import mimetypes
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from services.smart_life_planner import SmartLifePlanner
from utils.errors import NotFoundError, SmartPlannerError, ValidationError
from utils.validators import BUDGET_TYPES, DESTINATION_TYPES, MAX_DAYS, MAX_TRAVELLERS, TRAVEL_CATEGORIES
from models.budget import BUDGET_CLASSES

STATIC_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY = 1_000_000


# ---------------------------------------------------------------------------------------------
# Serialisation helpers (pure functions, easy to test)
# ---------------------------------------------------------------------------------------------
def plan_payload(app: SmartLifePlanner, plan) -> dict | None:
    if plan is None:
        return None
    data = plan.to_dict()
    data["status"] = plan.status
    data["explanation"] = app.checker.explain(plan.breakdown)
    data["is_draft"] = app.planner.draft_plan is plan
    return data


def trip_state(app: SmartLifePlanner) -> dict:
    planner = app.planner
    return {"plan": plan_payload(app, planner.current_plan),
            "confirmed_plan": plan_payload(app, planner.confirmed_plan),
            "has_pending_changes": planner.has_pending_changes}


def budget_payload(app: SmartLifePlanner, budget_id: str) -> dict:
    budget = app.budgets.get_budget(budget_id)
    analysis = app.budgets.analysis(budget_id).to_dict()
    analysis["expenses"] = sorted((e.to_dict() for e in budget.expenses),
                                  key=lambda e: (e["date"], e["expense_id"]), reverse=True)
    analysis["categories"] = budget.categories
    analysis["details"] = {"created_at": budget.created_at, "confirmed": budget.confirmed,
                           "confirmed_at": budget.confirmed_at}
    return analysis


def bootstrap(app: SmartLifePlanner) -> dict:
    catalog = app.catalog
    return {
        "destinations": [d.to_dict() for d in catalog.destinations.values()],
        "departure_cities": catalog.departure_cities(),
        "travel_categories": list(TRAVEL_CATEGORIES),
        "destination_types": list(DESTINATION_TYPES),
        "budget_types": list(BUDGET_TYPES),
        "default_categories": {name: list(cls.DEFAULT_CATEGORIES) for name, cls in BUDGET_CLASSES.items()},
        "limits": {"max_travellers": MAX_TRAVELLERS, "max_days": MAX_DAYS},
        "disclaimer": catalog.disclaimer,
        "emergency_percent": catalog.emergency_percent,
        "developer": app.developer_info(),
        "summary": app.dashboard_summary(),
    }


def _report_dicts(app: SmartLifePlanner) -> list:
    return app.reports.list_reports()


# ---------------------------------------------------------------------------------------------
# Router: (method, regex) -> handler(app, match, body, query) -> JSON-serialisable result
# ---------------------------------------------------------------------------------------------
class Router:
    def __init__(self):
        self.routes: list = []

    def add(self, method: str, pattern: str):
        compiled = re.compile("^" + pattern + "$")

        def decorator(func):
            self.routes.append((method, compiled, func))
            return func
        return decorator

    def dispatch(self, app, method: str, path: str, body: dict, query: dict):
        path_matched = False
        for route_method, regex, func in self.routes:
            match = regex.match(path)
            if match:
                path_matched = True
                if route_method == method:
                    return func(app, match, body, query)
        if path_matched:
            raise ValidationError("That action is not supported for this address.")
        raise NotFoundError("Unknown address.")


router = Router()
TRIP_FIELDS = ("budget", "travellers", "destination", "departure_city", "days", "nights",
               "travel_category", "transport_preference", "accommodation_preference", "destination_type")


def _trip_values(body: dict) -> dict:
    return {key: body[key] for key in TRIP_FIELDS if key in body}


@router.add("GET", r"/api/bootstrap")
def _bootstrap(app, m, body, q):
    return bootstrap(app)


@router.add("GET", r"/api/summary")
def _summary(app, m, body, q):
    return app.dashboard_summary()


# ---- trips ------------------------------------------------------------------------------------
@router.add("GET", r"/api/trip")
def _trip(app, m, body, q):
    return trip_state(app)


@router.add("POST", r"/api/trip/compare")
def _compare(app, m, body, q):
    """Price every destination with the user's other inputs (destination field optional)."""
    values = _trip_values(body)
    values["destination"] = values.get("destination") or next(iter(app.catalog.destinations))
    request = app.planner.build_request(**values)
    options = app.optimizer.compare_destinations(request)
    options.sort(key=lambda o: (not o.affordable, not o.matches_type, o.breakdown.total))
    return {"options": [o.to_dict() for o in options]}


@router.add("POST", r"/api/trip/plan")
def _plan(app, m, body, q):
    app.planner.start_plan(**_trip_values(body))
    return trip_state(app)


@router.add("GET", r"/api/trip/recommend")
def _recommend(app, m, body, q):
    plan = app.planner.current_plan
    if plan is None:
        raise ValidationError("Plan a trip first to see feasibility results and alternatives.")
    return {"report": app.planner.recommend(plan.request).to_dict(), "plan": plan_payload(app, plan)}


@router.add("POST", r"/api/trip/modify")
def _modify(app, m, body, q):
    changes = _trip_values(body)
    app.planner.modify(**changes)
    return {**trip_state(app), "review": app.planner.review_changes().to_dict()}


@router.add("GET", r"/api/trip/review")
def _review(app, m, body, q):
    return {**trip_state(app), "review": app.planner.review_changes().to_dict()}


@router.add("POST", r"/api/trip/confirm")
def _confirm(app, m, body, q):
    app.planner.confirm()
    return trip_state(app)


@router.add("POST", r"/api/trip/cancel")
def _cancel(app, m, body, q):
    app.planner.cancel()
    return trip_state(app)


@router.add("GET", r"/api/trips")
def _trips(app, m, body, q):
    return {"trips": [plan_payload(app, p) for p in reversed(app.planner.saved_plans())]}


@router.add("POST", r"/api/trips/([^/]+)/select")
def _select(app, m, body, q):
    app.planner.select_saved(m.group(1))
    return trip_state(app)


@router.add("DELETE", r"/api/trips/([^/]+)")
def _delete_trip(app, m, body, q):
    app.planner.delete_saved(m.group(1))
    return {"deleted": m.group(1)}


@router.add("POST", r"/api/trip/pdf")
def _trip_pdf(app, m, body, q):
    return {"report": app.generate_trip_report(body.get("plan_id")).to_dict()}


# ---- budgets ----------------------------------------------------------------------------------
@router.add("GET", r"/api/budgets")
def _budgets(app, m, body, q):
    return {"budgets": [b.summary() for b in app.budgets.list_budgets()]}


@router.add("POST", r"/api/budgets")
def _create_budget(app, m, body, q):
    planned = body.get("planned") or None
    if planned is not None and not isinstance(planned, dict):
        raise ValidationError("Planned amounts must be a list of category amounts.")
    budget = app.budgets.create_budget(body.get("month"), body.get("budget_type"),
                                       body.get("total_available"), planned)
    return budget_payload(app, budget.budget_id)


@router.add("GET", r"/api/budgets/([^/]+)")
def _get_budget(app, m, body, q):
    return budget_payload(app, m.group(1))


@router.add("DELETE", r"/api/budgets/([^/]+)")
def _delete_budget(app, m, body, q):
    app.budgets.delete_budget(m.group(1))
    return {"deleted": m.group(1)}


@router.add("POST", r"/api/budgets/([^/]+)/total")
def _total(app, m, body, q):
    app.budgets.update_total(m.group(1), body.get("total_available"))
    return budget_payload(app, m.group(1))


@router.add("POST", r"/api/budgets/([^/]+)/categories")
def _add_category(app, m, body, q):
    app.budgets.add_category(m.group(1), body.get("name"), body.get("planned") or 0)
    return budget_payload(app, m.group(1))


@router.add("PUT", r"/api/budgets/([^/]+)/categories/([^/]+)")
def _edit_category(app, m, body, q):
    budget_id, name = m.group(1), unquote(m.group(2))
    if body.get("new_name") not in (None, "", name):
        name = app.budgets.rename_category(budget_id, name, body["new_name"])
    if "planned" in body:
        app.budgets.set_planned(budget_id, name, body["planned"])
    return budget_payload(app, budget_id)


@router.add("DELETE", r"/api/budgets/([^/]+)/categories/([^/]+)")
def _remove_category(app, m, body, q):
    reassign = (q.get("reassign_to") or [None])[0]
    app.budgets.remove_category(m.group(1), unquote(m.group(2)), reassign or None)
    return budget_payload(app, m.group(1))


@router.add("POST", r"/api/budgets/([^/]+)/expenses")
def _add_expense(app, m, body, q):
    app.budgets.add_expense(m.group(1), body.get("amount"), body.get("category"),
                            body.get("description", ""), body.get("date") or None,
                            body.get("expense_id") or None)
    return budget_payload(app, m.group(1))


@router.add("PUT", r"/api/budgets/([^/]+)/expenses/([^/]+)")
def _update_expense(app, m, body, q):
    changes = {k: body[k] for k in ("amount", "category", "description", "date") if k in body}
    app.budgets.update_expense(m.group(1), unquote(m.group(2)), **changes)
    return budget_payload(app, m.group(1))


@router.add("DELETE", r"/api/budgets/([^/]+)/expenses/([^/]+)")
def _delete_expense(app, m, body, q):
    app.budgets.delete_expense(m.group(1), unquote(m.group(2)))
    return budget_payload(app, m.group(1))


@router.add("POST", r"/api/budgets/([^/]+)/confirm")
def _confirm_budget(app, m, body, q):
    app.budgets.confirm_budget(m.group(1))
    return budget_payload(app, m.group(1))


@router.add("POST", r"/api/budgets/([^/]+)/pdf")
def _budget_pdf(app, m, body, q):
    return {"report": app.generate_budget_report(m.group(1)).to_dict()}


# ---- reports / developer ----------------------------------------------------------------------
@router.add("GET", r"/api/reports")
def _reports(app, m, body, q):
    return {"reports": _report_dicts(app)}


@router.add("GET", r"/api/developer")
def _developer(app, m, body, q):
    return app.developer_info()


# ---------------------------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------------------------
def make_handler(app: SmartLifePlanner, shutdown_callback=None):
    lock = threading.Lock()   # the planner holds in-memory state, so serialise API calls

    class Handler(BaseHTTPRequestHandler):
        server_version = "SmartLifePlanner/1.0"

        def log_message(self, fmt, *args):   # keep the terminal quiet
            pass

        # ---- responses ----
        def _send(self, status: int, payload: bytes, content_type: str, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(payload)

        def _json(self, status: int, data) -> None:
            self._send(status, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

        def _error(self, status: int, message: str) -> None:
            self._json(status, {"error": message})

        # ---- static files and PDFs ----
        def _serve_static(self, path: str) -> None:
            relative = "index.html" if path in ("", "/") else path.lstrip("/")
            target = (STATIC_DIR / relative).resolve()
            if STATIC_DIR.resolve() not in target.parents and target != STATIC_DIR.resolve():
                return self._error(403, "Forbidden.")
            if not target.is_file():
                return self._error(404, "Page not found.")
            kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if kind.startswith("text/") or kind.endswith("javascript"):
                kind += "; charset=utf-8"
            self._send(200, target.read_bytes(), kind)

        def _serve_report(self, name: str) -> None:
            reports_dir = app.repository.reports_dir.resolve()
            target = (reports_dir / Path(unquote(name)).name).resolve()
            if target.parent != reports_dir or target.suffix.lower() != ".pdf" or not target.is_file():
                return self._error(404, "That report file no longer exists.")
            self._send(200, target.read_bytes(), "application/pdf",
                       {"Content-Disposition": f'inline; filename="{target.name}"'})

        # ---- dispatch ----
        def _handle(self, method: str) -> None:
            parsed = urlparse(self.path)
            path, query = parsed.path, parse_qs(parsed.query)
            if method == "GET" and path.startswith("/reports/"):
                return self._serve_report(path[len("/reports/"):])
            if method == "GET" and not path.startswith("/api/"):
                return self._serve_static(path)
            if method == "POST" and path == "/api/exit":
                with lock:
                    dropped = app.planner.discard_unconfirmed()
                self._json(200, {"ok": True, "discarded_unconfirmed_trip": dropped})
                if shutdown_callback:
                    threading.Thread(target=shutdown_callback, daemon=True).start()
                return
            body: dict = {}
            if method in ("POST", "PUT", "DELETE"):
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self._error(400, "Invalid request length.")
                if length > MAX_BODY:
                    return self._error(413, "Request too large.")
                if length:
                    try:
                        body = json.loads(self.rfile.read(length).decode("utf-8"))
                    except (ValueError, UnicodeDecodeError):
                        return self._error(400, "The request was not valid JSON.")
                    if not isinstance(body, dict):
                        return self._error(400, "The request body must be a JSON object.")
            try:
                with lock:
                    result = router.dispatch(app, method, path, body, query)
            except NotFoundError as exc:
                return self._error(404, str(exc))
            except SmartPlannerError as exc:
                return self._error(400, str(exc))
            except Exception:   # never leak a stack trace or crash the server on a bug
                return self._error(500, "Something went wrong while processing that request.")
            self._json(200, result)

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def do_PUT(self):
            self._handle("PUT")

        def do_DELETE(self):
            self._handle("DELETE")

    return Handler


def create_server(app: SmartLifePlanner, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), None)
    server.RequestHandlerClass = make_handler(app, shutdown_callback=server.shutdown)
    return server


def serve(app: SmartLifePlanner, port: int = 8765, open_browser: bool = True) -> None:
    try:
        server = create_server(app, port=port)
    except OSError as exc:
        raise SystemExit(f"Could not start the web dashboard on port {port}: {exc}. "
                         "Try another port with --port.")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Smart Life Planner dashboard running at {url}\nPress Ctrl+C (or use Exit in the app) to stop.")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.planner.discard_unconfirmed()
        server.server_close()
        print("Smart Life Planner stopped. Unconfirmed trip changes were discarded.")
