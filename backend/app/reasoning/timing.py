"""When the chart's indications can become active: dasha links to the topic's houses, windows and slow transits.

Everything here is structural (a lord rules, occupies or aspects a topic house) and read from calculated values.
A link says a period touches the topic; it does not say what happens, and it is never a date prediction.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .context import ChartContext
from .topics import TopicProfile

SLOW_TRANSITS = ("Saturn", "Jupiter", "Rahu", "Ketu")
MAX_ANTARDASHA_SPAN_YEARS = 8  # beyond this the range is summarised by mahadasha
MAX_WINDOWS = 14
DAYS_PER_YEAR = 365.2425
LEVELS = ("mahadasha", "antardasha", "pratyantardasha")


def topic_links(ctx: ChartContext, topic: TopicProfile, planet: str) -> dict[str, Any]:
    p, houses = ctx.planet(planet), topic.house_numbers
    return {"rules": [h for h in p.rules if h in houses],
            "occupies": p.house if p.house in houses else None,
            "aspects": [h for h in p.aspects_houses if h in houses],
            "significator": planet in topic.significators}  # fmt: skip


def _linked(links: dict[str, Any]) -> bool:
    return bool(links["rules"] or links["occupies"] or links["aspects"] or links["significator"])


def _natal(ctx: ChartContext, planet: str) -> dict[str, Any]:
    p = ctx.planet(planet)
    row = {"house": p.house, "sign": p.sign, "dignity": p.dignity, "strength": p.strength,
           "rules_houses": list(p.rules)}  # fmt: skip
    return {k: v for k, v in row.items() if v not in (None, [])}


def activation(ctx: ChartContext, topic: TopicProfile, dasha: dict[str, Any]) -> list[dict[str, Any]]:
    """The running mahadasha, antardasha and pratyantardasha, each tied to the topic through its lord."""
    rows = []
    for level, period in zip(LEVELS, dasha["running"], strict=False):
        links = topic_links(ctx, topic, period["lord"])
        rows.append({"level": level, "lord": period["lord"], "start": period["start"], "end": period["end"],
                     "age_at_start": period["age_at_start"], "age_at_end": period["age_at_end"], "links": links,
                     "direct_link": _linked(links), "natal": _natal(ctx, period["lord"])})  # fmt: skip
    return rows


def _overlaps(period: dict[str, Any], start: datetime, end: datetime) -> bool:
    return datetime.fromisoformat(period["start"]) < end and datetime.fromisoformat(period["end"]) > start


def _window(
    ctx: ChartContext, topic: TopicProfile, maha: dict[str, Any], antar: dict[str, Any] | None
) -> dict[str, Any]:
    unit = antar or maha
    row: dict[str, Any] = {"mahadasha": maha["lord"], "start": unit["start"], "end": unit["end"],
                           "age_at_start": unit["age_at_start"], "age_at_end": unit["age_at_end"]}  # fmt: skip
    maha_links = topic_links(ctx, topic, maha["lord"])
    row |= {"mahadasha_links": maha_links, "mahadasha_direct_link": _linked(maha_links)}
    if antar:
        antar_links = topic_links(ctx, topic, antar["lord"])
        row |= {"antardasha": antar["lord"], "antardasha_links": antar_links,
                "antardasha_direct_link": _linked(antar_links)}  # fmt: skip
    return row


def windows(ctx: ChartContext, topic: TopicProfile, dasha: dict[str, Any], start: datetime, end: datetime
            ) -> list[dict[str, Any]]:  # fmt: skip
    """Periods overlapping [start, end]: antardashas for a short range, mahadashas for a long one."""
    span_years = (end - start).days / DAYS_PER_YEAR
    rows = []
    for maha in (p for p in dasha["periods"] if _overlaps(p, start, end)):
        if span_years > MAX_ANTARDASHA_SPAN_YEARS or not maha.get("children"):
            rows.append(_window(ctx, topic, maha, None))
            continue
        rows += [_window(ctx, topic, maha, a) for a in maha["children"] if _overlaps(a, start, end)]
    return rows[:MAX_WINDOWS]


def transit_triggers(topic: TopicProfile, transits: dict[str, Any]) -> list[dict[str, Any]]:
    """Slow planets that sit in, or aspect, the topic's houses now. A supporting timing indicator, not proof."""
    houses, found = set(topic.house_numbers), []
    for planet in SLOW_TRANSITS:
        t = transits["planets"].get(planet)
        if t is None:
            continue
        aspects = [h for h in t.get("aspects_natal_houses") or [] if h in houses]
        inside = t.get("house_from_natal_asc")
        if aspects or inside in houses:
            row = {"planet": planet, "transit_sign": t["sign"], "house_from_ascendant": inside,
                   "aspects_topic_houses": aspects}  # fmt: skip
            found.append(row | ({"in_topic_house": inside} if inside in houses else {}))
    return found
