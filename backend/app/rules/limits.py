"""Daily limits, so that one visitor cannot use up the LLM quota for everyone.

The counts live in memory: they start again when the server restarts, and they
are right only while a single server process runs.
"""

from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone

# Turkey has no daylight saving time, so "tomorrow" starts at a fixed UTC offset.
TURKEY = timezone(timedelta(hours=3))


def today_in_turkey() -> date:
    return datetime.now(UTC).astimezone(TURKEY).date()


class DailyLimit:
    """Counts uses per key and allows a fixed number of them each day."""

    def __init__(self, limit: int, today: Callable[[], date] = today_in_turkey) -> None:
        self._limit = limit
        self._today = today
        self._day = today()
        self._used: Counter[str] = Counter()

    def take(self, key: str = "") -> bool:
        """Use one of today's rights. Returns False if none is left."""
        day = self._today()
        if day != self._day:
            self._day = day
            self._used.clear()  # yesterday's visitors are forgotten
        if self._used[key] >= self._limit:
            return False
        self._used[key] += 1
        return True
