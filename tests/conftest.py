"""Shared fixtures. Every test works on temporary copies, so real user data is never touched."""
import json
import shutil
from pathlib import Path

import pytest

from services.smart_life_planner import SmartLifePlanner
from services.trip_calculator import TripCostCalculator
from services.feasibility_checker import TripFeasibilityChecker
from services.trip_optimizer import TripOptimizer
from utils.data_manager import DataManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEVELOPER = {"developer_name": "Test Developer", "github_username": "test-dev", "email": "test.dev@example.com"}

# Reference scenario worked out by hand from data/destinations.json (Murree, Standard, from Lahore):
#   4 travellers, 3 days, 2 nights: transport 4x5500=22000, 1 room x 11000 x 2 nights=22000,
#   food 4x3000x3=36000, activities 4x3000=12000, misc 4x400x3=4800 -> subtotal 96800,
#   10% emergency=9680, total 106480.
REFERENCE_TOTAL = 106_480


@pytest.fixture
def dirs(tmp_path):
    """Temp data/reports/config folders seeded with the real destination data and empty records."""
    data, reports, config = tmp_path / "data", tmp_path / "reports", tmp_path / "config"
    data.mkdir(), config.mkdir()
    shutil.copy(PROJECT_ROOT / "data" / "destinations.json", data / "destinations.json")
    (data / "trips.json").write_text('{"trips": []}')
    (data / "budgets.json").write_text('{"budgets": []}')
    (config / "developer.json").write_text(json.dumps(DEVELOPER))
    return {"data": data, "reports": reports, "config": config}


@pytest.fixture
def repo(dirs):
    return DataManager(dirs["data"], dirs["reports"], dirs["config"])


@pytest.fixture
def app(dirs):
    return SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])


@pytest.fixture
def catalog(app):
    return app.catalog


@pytest.fixture
def calculator(app):
    return app.calculator


@pytest.fixture
def checker():
    return TripFeasibilityChecker()


@pytest.fixture
def optimizer(app):
    return app.optimizer


@pytest.fixture
def planner(app):
    return app.planner


@pytest.fixture
def trip_values():
    """Factory for raw trip inputs; override any field per test."""
    def make(**overrides):
        values = dict(budget=200_000, travellers=4, destination="Murree", departure_city="Lahore",
                      days=3, nights=2, travel_category="Standard", transport_preference="Auto",
                      accommodation_preference="Auto", destination_type="Any")
        values.update(overrides)
        return values
    return make


@pytest.fixture
def make_request(planner, trip_values):
    def make(**overrides):
        return planner.build_request(**trip_values(**overrides))
    return make


@pytest.fixture
def home_budget(app):
    return app.budgets.create_budget("2026-11", "Home & Kitchen", 100_000,
                                     {"Grocery": 30_000, "Rent": 40_000})


@pytest.fixture
def confirmed_trip(app, trip_values):
    app.planner.start_plan(**trip_values())
    return app.planner.confirm()
