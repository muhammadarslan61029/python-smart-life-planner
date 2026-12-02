"""Recent-activity history built on ``collections.deque`` and ``namedtuple``."""
from __future__ import annotations

from collections import deque, namedtuple

from utils.time_utils import now_local

ActivityRecord = namedtuple("ActivityRecord", "timestamp area action details")


class ActivityLog:
    """Keeps only the most recent ``max_items`` actions (older ones fall off automatically)."""

    def __init__(self, max_items: int = 50):
        self._items: deque = deque(maxlen=max_items)

    def record(self, area: str, action: str, details: str = "") -> ActivityRecord:
        entry = ActivityRecord(now_local().isoformat(timespec="seconds"), area, action, details)
        self._items.append(entry)
        return entry

    def recent(self, count: int = 10) -> list:
        """Newest first."""
        return list(self._items)[::-1][:max(0, count)]

    def __len__(self) -> int:
        return len(self._items)
