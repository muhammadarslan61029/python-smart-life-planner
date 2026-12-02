"""The application must follow the computer's configured time zone and date (nothing hardcoded)."""
import os
import re
import time
from datetime import datetime

import pytest

from utils import time_utils


def test_now_is_timezone_aware():
    assert time_utils.now_local().tzinfo is not None


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="tzset is not available on this platform")
@pytest.mark.parametrize("zone, offset_hours", [("Asia/Tokyo", 9), ("Asia/Karachi", 5), ("UTC", 0)])
def test_follows_the_system_time_zone(monkeypatch, zone, offset_hours):
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        assert time_utils.now_local().utcoffset().total_seconds() == offset_hours * 3600
    finally:
        monkeypatch.undo()
        time.tzset()


def test_today_matches_the_system_date():
    assert time_utils.today_str() == datetime.now().strftime("%Y-%m-%d")
    assert re.fullmatch(r"\d{4}-\d{2}", time_utils.current_month())


def test_timestamp_includes_utc_offset():
    assert re.search(r"[+-]\d{2}:\d{2}$", time_utils.timestamp_iso())


def test_report_ids_are_unique_and_prefixed():
    ids = {time_utils.generate_report_id("TRIPRPT") for _ in range(200)}
    assert len(ids) == 200 and all(i.startswith("TRIPRPT-") for i in ids)


def test_no_hardcoded_timezone_or_date_in_source():
    from tests.conftest import PROJECT_ROOT
    forbidden = ("UTC+5", "timedelta(hours=5)", "Asia/Karachi", "pytz", "timezone(timedelta")
    for folder in ("models", "services", "utils", "pdf", "ui"):
        for path in (PROJECT_ROOT / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            for token in forbidden:
                assert token not in text, f"{token!r} found in {path}"
