"""Time zone of a point on land, from boundary data bundled with the timezonefinder package.

No network call is made, so a birthplace never leaves this machine. The answer is a suggestion for the user to check:
only the zone name matters, because the tz database then supplies the offsets that applied on the birth date.
"""

from __future__ import annotations

import logging
import threading
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from timezonefinder import TimezoneFinder

log = logging.getLogger("jyotish.geo")


class TimezoneLookup:
    def __init__(self, finder: TimezoneFinder | None = None) -> None:
        self._finder = finder  # built on first use: loading the boundary data takes a moment
        # TimezoneFinder fills lazy caches on first use and FastAPI runs routes in a thread pool,
        # so lookups are serialised.
        self._lock = threading.Lock()

    def zone_at(self, latitude: float, longitude: float) -> str | None:
        """IANA zone at a point on land; None over open water or when the installed tz database lacks that zone."""
        with self._lock:
            if self._finder is None:
                self._finder = TimezoneFinder()
            zone = self._finder.timezone_at_land(lng=longitude, lat=latitude)
        if zone is None:
            return None
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError):
            log.warning("boundary data names a zone the installed tz database lacks: %s", zone)
            return None
        return zone
