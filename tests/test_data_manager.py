"""JSON persistence, developer configuration and activity history."""
import json

import pytest

from models.developer import DeveloperConfig
from services.activity_log import ActivityLog
from services.smart_life_planner import SmartLifePlanner
from utils.data_manager import DataManager
from utils.errors import ConfigError, DataError


# ---- reading --------------------------------------------------------------------------------------------------------
def test_missing_file_returns_default_without_warning(repo, tmp_path):
    assert repo.read_json(tmp_path / "nope.json", {"x": 1}) == {"x": 1}
    assert repo.warnings == []


def test_empty_file_returns_default(repo, tmp_path):
    path = tmp_path / "empty.json"
    path.write_text("   \n")
    assert repo.read_json(path, []) == []


def test_corrupted_json_returns_default_warns_and_keeps_a_backup(repo, tmp_path):
    path = tmp_path / "broken.json"
    path.write_text('{"trips": [')
    assert repo.read_json(path, {}) == {}
    assert any("corrupted" in w for w in repo.warnings)
    backups = list(tmp_path.glob("broken.corrupt-*.json"))
    assert len(backups) == 1 and backups[0].read_text() == '{"trips": ['


def test_binary_garbage_file_is_handled(repo, tmp_path):
    path = tmp_path / "bin.json"
    path.write_bytes(b"\xff\xfe\x00\x01garbage")
    assert repo.read_json(path, "fallback") == "fallback"


@pytest.mark.parametrize("filename, loader", [("trips.json", "load_trips"), ("budgets.json", "load_budgets")])
@pytest.mark.parametrize("content", ["", "not json", "[]", "{}", '{"x": 5}', "42", "null"])
def test_record_files_never_crash_on_bad_content(dirs, filename, loader, content):
    (dirs["data"] / filename).write_text(content)
    repo = DataManager(dirs["data"], dirs["reports"], dirs["config"])
    assert getattr(repo, loader)() == []


def test_non_object_records_are_ignored_with_a_warning(repo, dirs):
    (dirs["data"] / "trips.json").write_text('{"trips": [1, "x", {"plan_id": "A"}]}')
    assert repo.load_trips() == [{"plan_id": "A"}]
    assert any("invalid record" in w for w in repo.warnings)


def test_missing_data_directory_gives_empty_records(tmp_path):
    repo = DataManager(tmp_path / "none", tmp_path / "r", tmp_path / "c")
    assert repo.load_trips() == [] and repo.load_budgets() == [] and repo.load_report_index() == []


# ---- writing ----------------------------------------------------------------------------------------------------------
def test_save_and_load_trips_roundtrip(repo):
    repo.save_trips([{"plan_id": "T1", "x": 1}])
    assert repo.load_trips() == [{"plan_id": "T1", "x": 1}]


def test_save_and_load_budgets_roundtrip(repo):
    repo.save_budgets([{"budget_id": "B1"}])
    assert repo.load_budgets() == [{"budget_id": "B1"}]


def test_write_creates_missing_directories(tmp_path):
    repo = DataManager(tmp_path / "a" / "b", tmp_path / "r", tmp_path / "c")
    repo.save_budgets([])
    assert (tmp_path / "a" / "b" / "budgets.json").exists()


def test_write_leaves_no_temp_file_and_unicode_survives(repo, dirs):
    repo.save_trips([{"note": "Naran – Lake Saif-ul-Malook"}])
    assert [p.name for p in dirs["data"].glob("*.tmp")] == []
    assert repo.load_trips()[0]["note"].startswith("Naran")


def test_write_failure_raises_data_error_and_keeps_old_file(repo, dirs):
    repo.save_trips([{"plan_id": "OLD"}])
    with pytest.raises(DataError):
        repo.write_json(dirs["data"] / "trips.json", {"bad": {1, 2, 3}})     # sets are not JSON serialisable
    assert repo.load_trips() == [{"plan_id": "OLD"}]
    assert list(dirs["data"].glob("*.tmp")) == []


def test_unwritable_location_raises_data_error(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    repo = DataManager(blocker / "sub", tmp_path / "r", tmp_path / "c")     # a file where a folder is needed
    with pytest.raises(DataError):
        repo.save_trips([])


def test_failed_save_rolls_back_created_budget(app, monkeypatch):
    def boom(_):
        raise DataError("disk full")
    monkeypatch.setattr(app.repository, "save_budgets", boom)
    with pytest.raises(DataError):
        app.budgets.create_budget("2026-11", "Home & Kitchen", 1000)
    assert app.budgets.list_budgets() == []


def test_failed_save_does_not_confirm_a_trip(app, trip_values, monkeypatch):
    app.planner.start_plan(**trip_values())
    monkeypatch.setattr(app.repository, "save_trips", lambda _: (_ for _ in ()).throw(DataError("disk full")))
    with pytest.raises(DataError):
        app.planner.confirm()
    assert app.planner.confirmed_plan is None and app.planner.saved_plans() == [] and app.planner.has_pending_changes


# ---- reports directory ---------------------------------------------------------------------------------------------------
def test_missing_reports_directory_is_created_when_required(repo, dirs):
    assert not dirs["reports"].exists()
    assert repo.ensure_reports_dir() == dirs["reports"] and dirs["reports"].is_dir()


def test_reports_directory_creation_failure_is_reported(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    repo = DataManager(tmp_path / "d", blocker / "reports", tmp_path / "c")
    with pytest.raises(DataError, match="reports folder"):
        repo.ensure_reports_dir()


def test_report_references_are_stored_and_loaded(repo):
    repo.add_report_reference({"report_id": "R1"})
    repo.add_report_reference({"report_id": "R2"})
    assert [r["report_id"] for r in repo.load_report_index()] == ["R1", "R2"]


# ---- destinations ---------------------------------------------------------------------------------------------------------
def test_destination_catalog_loads_all_required_destinations(repo):
    catalog = repo.load_catalog()
    required = {"Murree", "Nathiagali", "Swat", "Kalam", "Hunza", "Skardu", "Naran", "Lahore", "Islamabad"}
    assert required <= set(catalog.destinations)
    assert "estimate" in catalog.disclaimer.lower() and catalog.emergency_percent == 10


def test_every_destination_has_complete_cost_information(repo):
    for d in repo.load_catalog().destinations.values():
        assert d.room_capacity >= 1 and d.transport_options and d.accommodation_options
        assert set(d.food_cost_per_person_day) == {"Budget", "Standard", "Premium"}
        assert set(d.activities_cost_per_person) == {"Budget", "Standard", "Premium"}
        assert d.category in ("Mountains", "Historical Places", "Lakes & Nature") and d.region


def test_missing_destination_file_gives_empty_catalog_with_warning(dirs):
    (dirs["data"] / "destinations.json").unlink()
    repo = DataManager(dirs["data"], dirs["reports"], dirs["config"])
    catalog = repo.load_catalog()
    assert catalog.destinations == {} and repo.warnings


def test_invalid_destination_is_skipped_and_others_kept(dirs):
    path = dirs["data"] / "destinations.json"
    raw = json.loads(path.read_text())
    raw["destinations"][0]["room_capacity"] = 0                      # invalid
    del raw["destinations"][1]["transport_options"]                  # missing cost data
    raw["destinations"].append(dict(raw["destinations"][2]))         # duplicate name
    path.write_text(json.dumps(raw))
    repo = DataManager(dirs["data"], dirs["reports"], dirs["config"])
    catalog = repo.load_catalog()
    assert len(catalog.destinations) == len(raw["destinations"]) - 3
    assert len(catalog.warnings) == 3


@pytest.mark.parametrize("percent", [-5, 80, "ten", True])
def test_invalid_emergency_percent_falls_back_to_default(dirs, percent):
    path = dirs["data"] / "destinations.json"
    raw = json.loads(path.read_text())
    raw["assumptions"]["emergency_allowance_percent"] = percent
    path.write_text(json.dumps(raw))
    catalog = DataManager(dirs["data"], dirs["reports"], dirs["config"]).load_catalog()
    assert catalog.emergency_percent == 10 and any("emergency" in w.lower() for w in catalog.warnings)


# ---- developer configuration ------------------------------------------------------------------------------------------------
def test_valid_developer_config(repo):
    dev = repo.load_developer_config()
    assert (dev.developer_name, dev.github_username, dev.email) == ("Test Developer", "test-dev", "test.dev@example.com")
    assert not dev.is_placeholder
    assert "test-dev" in dev.footer_text() and "test.dev@example.com" in dev.footer_text()


def test_missing_developer_config(dirs):
    (dirs["config"] / "developer.json").unlink()
    with pytest.raises(ConfigError, match="not found"):
        DataManager(dirs["data"], dirs["reports"], dirs["config"]).load_developer_config()


def test_corrupted_developer_config(dirs):
    (dirs["config"] / "developer.json").write_text("{oops")
    with pytest.raises(ConfigError, match="unreadable"):
        DataManager(dirs["data"], dirs["reports"], dirs["config"]).load_developer_config()


@pytest.mark.parametrize("change", [
    {"email": "not-an-email"}, {"email": ""}, {"developer_name": ""}, {"github_username": ""},
    {"github_username": "bad name!"}, {"email": None}, {"github_username": 5},
])
def test_invalid_developer_fields_are_rejected(dirs, change):
    data = {"developer_name": "A B", "github_username": "ab", "email": "a@b.com", **change}
    (dirs["config"] / "developer.json").write_text(json.dumps(data))
    with pytest.raises(ConfigError):
        DataManager(dirs["data"], dirs["reports"], dirs["config"]).load_developer_config()


def test_missing_developer_key_is_rejected():
    with pytest.raises(ConfigError, match="missing 'email'"):
        DeveloperConfig.from_dict({"developer_name": "A", "github_username": "a"})


def test_non_object_developer_config_is_rejected():
    with pytest.raises(ConfigError):
        DeveloperConfig.from_dict(["not", "an", "object"])


def test_placeholder_developer_info_is_detected_but_allowed():
    dev = DeveloperConfig.from_dict({"developer_name": "Muhammad Arslan", "github_username": "YOUR_ACTUAL_GITHUB_USERNAME", "email": "a@b.com"})
    assert dev.is_placeholder


def test_app_warns_about_placeholder_and_disables_pdfs_when_config_missing(dirs):
    (dirs["config"] / "developer.json").write_text(json.dumps(
        {"developer_name": "X Y", "github_username": "YOUR_ACTUAL_GITHUB_USERNAME", "email": "x@y.com"}))
    assert any("placeholder" in w for w in SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"]).warnings)
    (dirs["config"] / "developer.json").unlink()
    app = SmartLifePlanner(dirs["data"], dirs["reports"], dirs["config"])
    assert app.developer is None and app.developer_info() == {"available": False}


def test_shipped_developer_config_is_valid_json_with_all_fields():
    from tests.conftest import PROJECT_ROOT
    raw = json.loads((PROJECT_ROOT / "config" / "developer.json").read_text())
    assert set(raw) == {"developer_name", "github_username", "email"}
    assert not any(secret in json.dumps(raw).lower() for secret in ("password", "api_key", "secret", "token"))


# ---- activity history (deque + namedtuple) ----------------------------------------------------------------------------
def test_activity_log_keeps_only_recent_items_newest_first():
    log = ActivityLog(max_items=3)
    for i in range(5):
        log.record("Test", f"action {i}")
    assert len(log) == 3
    assert [r.action for r in log.recent(10)] == ["action 4", "action 3", "action 2"]
    assert log.recent(1)[0].area == "Test" and log.recent(0) == []
