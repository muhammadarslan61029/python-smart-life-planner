"""System date / time-zone helpers.

The application never hardcodes a country, a UTC offset or a date. Everything
is derived from the operating system's configured local time zone through
``datetime.now().astimezone()`` (timezone-aware, DST-aware).
"""
from __future__ import annotations

import uuid
from datetime import datetime


def now_local() -> datetime:
    """Current timezone-aware datetime in the system's configured time zone."""
    return datetime.now().astimezone()


def today_str(now: datetime | None = None) -> str:
    return (now or now_local()).strftime("%Y-%m-%d")


def current_month(now: datetime | None = None) -> str:
    return (now or now_local()).strftime("%Y-%m")


def time_str(now: datetime | None = None) -> str:
    return (now or now_local()).strftime("%H:%M:%S")


def timestamp_iso(now: datetime | None = None) -> str:
    """ISO-8601 timestamp including the UTC offset, e.g. 2026-11-29T18:01:00+05:00."""
    return (now or now_local()).isoformat(timespec="seconds")


def timezone_name(now: datetime | None = None) -> str:
    moment = now or now_local()
    return moment.tzname() or str(moment.tzinfo)


def generate_report_id(prefix: str, now: datetime | None = None) -> str:
    """Unique ID such as ``TRIP-20261129-180100-3F9A2C`` (date/time + random suffix)."""
    moment = now or now_local()
    return f"{prefix}-{moment:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6].upper()}"
