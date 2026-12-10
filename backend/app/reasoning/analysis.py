"""One call that assembles a topic reading's evidence: chart relationships, knowledge, divisional chart and timing."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.astrology.adapter import CalculationError, ToolkitAdapter
from app.astrology.models import BirthDetails
from app.knowledge.retrieval import KnowledgeIndex

from .context import build_context
from .matrix import build_matrix
from .timing import DAYS_PER_YEAR, activation, transit_triggers, windows
from .topics import TOPICS

DEFAULT_LOOKAHEAD_YEARS = 2
DASHA_DEPTH = 2  # down to pratyantardasha, so the running chain has all three levels
DASHA_YEAR_MODEL = "365.2425"


def _day_start(day: date, zone: str) -> datetime:
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(zone))


def analyze_topic(adapter: ToolkitAdapter, kb: KnowledgeIndex, birth: BirthDetails, topic_name: str, now: datetime,
                  start: date | None = None, end: date | None = None, include_transits: bool = False
                  ) -> dict[str, Any]:  # fmt: skip
    topic = TOPICS[topic_name]
    ctx = build_context(adapter.facts(birth))
    missing: list[str] = []
    divisional = None
    if topic.varga:
        try:
            divisional = adapter.divisional_chart(birth, topic.varga)
        except CalculationError as exc:
            missing.append(f"D{topic.varga} could not be calculated: {exc}")
    result = build_matrix(ctx, topic, kb, divisional, birth.time_precision)
    result["missing"] += missing

    local_now = now.astimezone(ZoneInfo(birth.timezone))
    first = _day_start(start, birth.timezone) if start else local_now
    last = _day_start(end, birth.timezone) if end else first + timedelta(days=DEFAULT_LOOKAHEAD_YEARS * DAYS_PER_YEAR)
    if last <= first:
        raise CalculationError("to_date must be after the start of the period (today unless from_date is given)")
    dasha = adapter.vimshottari(birth, DASHA_DEPTH, DASHA_YEAR_MODEL, local_now)
    result["timing"] = {"as_of": local_now.isoformat(), "age_now": dasha["age_now"],
                        "running": activation(ctx, topic, dasha),
                        "range": {"from": first.date().isoformat(), "to": last.date().isoformat()},
                        "windows": windows(ctx, topic, dasha, first, last),
                        "note": "A link means the period's lord rules, occupies or aspects a topic house. It does "
                                "not say what happens or when an event occurs."}  # fmt: skip
    if include_transits:
        triggers = transit_triggers(topic, adapter.transits(birth, local_now))
        result["transits"] = {"at": local_now.isoformat(), "triggers": triggers,
                              "note": "Slow-planet transits are a supporting indicator, not proof alone."}  # fmt: skip
    return result
