"""Does a local civil time exist in its zone, and which UTC offset(s) applied on that date?

Used by the birth-details form to show the offset in force on the birth date and to catch the two DST traps before a
profile is saved: a time skipped by the clocks going forward (a gap), and an hour that happened twice (repeated).
BirthDetails uses the same check, so the form and the calculation can never disagree.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

Status = Literal["ok", "gap", "repeated"]
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60


@dataclass(frozen=True)
class LocalTimeCheck:
    status: Status
    offsets: tuple[str, ...]  # "+05:30"; two for a repeated hour (first, then second occurrence); none for a gap


def zone_of(zone_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"unknown IANA time zone: {zone_name!r}") from exc


def _format_offset(offset: timedelta) -> str:
    minutes = round(offset.total_seconds() / SECONDS_PER_MINUTE)
    sign = "+" if minutes >= 0 else "-"
    hours, rest = divmod(abs(minutes), MINUTES_PER_HOUR)
    return f"{sign}{hours:02d}:{rest:02d}"


def check_local_time(local: datetime, zone_name: str) -> LocalTimeCheck:
    """Classify a naive local time in an IANA zone, using the zone's rules for that date (not today's)."""
    if local.tzinfo is not None:
        raise ValueError("give the local time without an offset; the zone supplies it")
    zone = zone_of(zone_name)
    early = local.replace(tzinfo=zone, fold=0)
    late = local.replace(tzinfo=zone, fold=1)
    round_trip = early.astimezone(ZoneInfo("UTC")).astimezone(zone).replace(tzinfo=None)
    if round_trip != local:
        return LocalTimeCheck("gap", ())
    first, second = early.utcoffset(), late.utcoffset()
    if first is None or second is None:  # a ZoneInfo always gives an offset; this satisfies the type checker
        raise ValueError(f"no UTC offset for {local} in {zone_name}")
    if first != second:
        return LocalTimeCheck("repeated", (_format_offset(first), _format_offset(second)))
    return LocalTimeCheck("ok", (_format_offset(first),))
