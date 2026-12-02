"""JSON persistence, kept completely separate from business logic.

Responsibilities:
* safe reading (missing / empty / corrupted files never crash the app),
* atomic writing (write to a temp file, then replace),
* backing up unreadable files so corrupted data is never silently destroyed,
* loading the destination catalog and developer configuration.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from models.destination import DestinationCatalog
from models.developer import DeveloperConfig
from utils.errors import ConfigError, DataError
from utils.time_utils import now_local


class DataManager:
    def __init__(self, data_dir, reports_dir, config_dir):
        self.data_dir = Path(data_dir)
        self.reports_dir = Path(reports_dir)
        self.config_dir = Path(config_dir)
        self.warnings: list[str] = []

    # ---- paths -------------------------------------------------------------------------
    @property
    def destinations_path(self) -> Path:
        return self.data_dir / "destinations.json"

    @property
    def trips_path(self) -> Path:
        return self.data_dir / "trips.json"

    @property
    def budgets_path(self) -> Path:
        return self.data_dir / "budgets.json"

    @property
    def reports_index_path(self) -> Path:
        return self.data_dir / "reports.json"

    @property
    def developer_path(self) -> Path:
        return self.config_dir / "developer.json"

    # ---- low level ---------------------------------------------------------------------
    def _warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def backup_file(self, path: Path) -> Path | None:
        """Copy an unreadable file to ``<name>.corrupt-<timestamp>.json`` so it is never lost."""
        path = Path(path)
        if not path.exists():
            return None
        stamp = now_local().strftime("%Y%m%d-%H%M%S")
        target = path.with_name(f"{path.stem}.corrupt-{stamp}{path.suffix}")
        counter = 1
        while target.exists():
            target = path.with_name(f"{path.stem}.corrupt-{stamp}-{counter}{path.suffix}")
            counter += 1
        try:
            shutil.copy2(path, target)
        except OSError:
            return None
        return target

    def read_json(self, path, default):
        """Return parsed JSON, or ``default`` when the file is missing, empty or corrupted."""
        path = Path(path)
        if not path.exists():
            return default
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            self._warn(f"Could not read {path.name}: {exc}. Starting with empty data.")
            return default
        if not text.strip():
            return default
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            backup = self.backup_file(path)
            note = f" A copy was saved as {backup.name}." if backup else ""
            self._warn(f"{path.name} is corrupted (invalid JSON). Starting with empty data.{note}")
            return default

    def write_json(self, path, data) -> None:
        """Atomically write JSON; raises :class:`DataError` if the disk write fails."""
        path = Path(path)
        temp = path.with_name(path.name + ".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with temp.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            os.replace(temp, path)
        except (OSError, TypeError, ValueError) as exc:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            raise DataError(f"Could not save {path.name}: {exc}") from exc

    def _read_records(self, path: Path, key: str) -> list[dict]:
        data = self.read_json(path, {key: []})
        if isinstance(data, dict):
            records = data.get(key, [])
        else:
            records = data
        if not isinstance(records, list):
            self.backup_file(path)
            self._warn(f"{Path(path).name} has an unexpected structure. Starting with empty data.")
            return []
        valid = [r for r in records if isinstance(r, dict)]
        if len(valid) != len(records):
            self.backup_file(path)
            self._warn(f"{Path(path).name}: {len(records) - len(valid)} invalid record(s) were ignored.")
        return valid

    # ---- destinations ------------------------------------------------------------------
    def load_catalog(self) -> DestinationCatalog:
        raw = self.read_json(self.destinations_path, None)
        if raw is None:
            catalog = DestinationCatalog()
            catalog.disclaimer = "All costs are estimates, not guaranteed market prices."
            catalog.departure_factors = {"Lahore": 1.0}
            catalog.warnings.append(
                f"{self.destinations_path.name} is missing or empty. No destinations are available.")
        else:
            catalog = DestinationCatalog.from_dict(raw)
        for message in catalog.warnings:
            self._warn(message)
        return catalog

    # ---- trips / budgets / reports -----------------------------------------------------
    def load_trips(self) -> list[dict]:
        return self._read_records(self.trips_path, "trips")

    def save_trips(self, trips: list[dict]) -> None:
        self.write_json(self.trips_path, {"trips": trips})

    def load_budgets(self) -> list[dict]:
        return self._read_records(self.budgets_path, "budgets")

    def save_budgets(self, budgets: list[dict]) -> None:
        self.write_json(self.budgets_path, {"budgets": budgets})

    def load_report_index(self) -> list[dict]:
        return self._read_records(self.reports_index_path, "reports")

    def add_report_reference(self, reference: dict) -> None:
        reports = self.load_report_index()
        reports.append(reference)
        self.write_json(self.reports_index_path, {"reports": reports})

    def ensure_reports_dir(self) -> Path:
        try:
            self.reports_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise DataError(f"Could not create the reports folder: {exc}") from exc
        return self.reports_dir

    # ---- developer configuration -------------------------------------------------------
    def load_developer_config(self) -> DeveloperConfig:
        """Strict loader: raises :class:`ConfigError` if missing or invalid."""
        if not self.developer_path.exists():
            raise ConfigError(f"Developer configuration not found: {self.developer_path}")
        try:
            raw = json.loads(self.developer_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"Developer configuration is unreadable: {exc}") from exc
        return DeveloperConfig.from_dict(raw)
