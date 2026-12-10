"""Teachings for chart factors beyond planet-in-house: running dasha lords and dispositor chains.

Each factor is looked up with the same graded matcher the topic matrix uses, so a factor the lectures do not
teach is reported as a gap with `quality: unsupported`; nothing is filled in from outside the knowledge base.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.astrology.adapter import ToolkitAdapter
from app.astrology.models import BirthDetails
from app.knowledge.factors import FactorQuery, find_for_factor
from app.knowledge.retrieval import KnowledgeIndex

from .context import ChartContext, build_context
from .matrix import knowledge_view, lean

DASHA_LEVELS = ("mahadasha", "antardasha", "pratyantardasha")
DASHA_YEAR_MODEL = "365.2425"
DASHA_DEPTH = 2


def _factor(kb: KnowledgeIndex, ctx: ChartContext, kind: str, label: str, planet: str,
            themes: tuple[str, ...]) -> dict[str, Any]:  # fmt: skip
    house = ctx.planet(planet).house
    found = find_for_factor(kb, FactorQuery(f"{planet}@{house}", house, planet, themes=themes))
    row = {"kind": kind, "factor": label, "planet": planet, "house": house,
           "knowledge": knowledge_view(found, set())}  # fmt: skip
    if found.quality == "unsupported":
        row["gap"] = f"The source material does not establish a principle for {planet} in house {house}."
    return lean(row)


def _dispositor_factors(kb: KnowledgeIndex, ctx: ChartContext, themes: tuple[str, ...]) -> list[dict[str, Any]]:
    lagna_lord = ctx.house(1).lord
    chain = ctx.planet(lagna_lord).dispositor_chain
    ends = [link.planet for link in chain[-1:]] or [lagna_lord]
    rows = []
    for end in ends:
        row = _factor(kb, ctx, "dispositor", f"final dispositor of the ascendant lord {lagna_lord}", end, themes)
        row["chain_end"] = ctx.planet(lagna_lord).chain_end
        rows.append(row)
    return rows


def _dasha_factors(adapter: ToolkitAdapter, kb: KnowledgeIndex, birth: BirthDetails, ctx: ChartContext,
                   now: datetime, themes: tuple[str, ...]) -> list[dict[str, Any]]:  # fmt: skip
    local_now = now.astimezone(ZoneInfo(birth.timezone))
    running = adapter.vimshottari(birth, DASHA_DEPTH, DASHA_YEAR_MODEL, local_now)["running"]
    return [_factor(kb, ctx, "dasha_lord", f"running {level} lord", period["lord"], themes)
            | {"period": f"{period['start'][:10]} to {period['end'][:10]}"}
            for level, period in zip(DASHA_LEVELS, running, strict=False)]  # fmt: skip


def chart_factor_knowledge(adapter: ToolkitAdapter, kb: KnowledgeIndex, birth: BirthDetails, now: datetime,
                           themes: tuple[str, ...]) -> dict[str, Any]:  # fmt: skip
    """Factors the placement-based lookup cannot reach, each graded; ungraded ones come back as explicit gaps."""
    ctx = build_context(adapter.facts(birth))
    factors = [*_dasha_factors(adapter, kb, birth, ctx, now, themes), *_dispositor_factors(kb, ctx, themes)]
    return {"factors": factors, "factor_gaps": [f["gap"] for f in factors if "gap" in f]}
