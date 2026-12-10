"""Tool registry shared by every LLM provider (Groq, Gemini).

The model chooses tools; this module decides whether a call is valid and runs it. Birth details are taken from
the session context, never from model-supplied arguments, so a model cannot invent or alter them.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.astrology.adapter import SUPPORTED_VARGAS, CalculationError, ToolkitAdapter
from app.astrology.kuja import kuja_dosha
from app.astrology.matching import match
from app.astrology.models import BirthDetails
from app.knowledge.retrieval import Evidence, KnowledgeIndex
from app.reasoning.analysis import analyze_topic
from app.reasoning.chart_factors import chart_factor_knowledge
from app.reasoning.topics import TopicName

MAX_CALLS_PER_REQUEST = 12
MIN_DATE, MAX_DATE = date(1900, 1, 1), date(2200, 12, 31)  # the dasha table and ephemeris cover this span
MANGAL_DOSH_QUERY = "Mangal Dosh Manglik Mars"
BIRTH_FIELDS = ["date of birth", "time of birth", "birthplace"]
Theme = Literal["marriage", "career", "wealth", "health", "education", "family", "spirituality", "personality",
                "dasha", "transit"]  # fmt: skip


class NoArgs(BaseModel):
    pass


class DivisionalArgs(BaseModel):
    varga: int = Field(description=f"Divisional chart number. Supported: {', '.join(map(str, SUPPORTED_VARGAS))}")


class DashaArgs(BaseModel):
    depth: int = Field(1, ge=0, le=2, description="0 = mahadasha, 1 = + antardasha, 2 = + pratyantardasha")
    year_model: Literal["savana360", "365.2425"] = Field(
        "365.2425",
        description="Year length. 365.2425 matches most software; savana360 is the toolkit book's choice",
    )


class TransitArgs(BaseModel):
    at: datetime | None = Field(None, description="ISO datetime with offset. Omit for now, in the birth time zone")


class ChartKnowledgeArgs(BaseModel):
    themes: list[Theme] = Field(default_factory=list, description="Life areas the question is about")


class TopicArgs(BaseModel):
    topic: TopicName = Field(description="The life area the question is about")
    from_date: date | None = Field(None, ge=MIN_DATE, le=MAX_DATE, description="Start of the period (default: today)")
    to_date: date | None = Field(None, ge=MIN_DATE, le=MAX_DATE, description="End of the period (default: 2 years on)")
    include_transits: bool = Field(False, description="Add slow-planet transits (Saturn, Jupiter, Rahu, Ketu) today")

    @model_validator(mode="after")
    def _ordered(self) -> TopicArgs:
        if self.from_date and self.to_date and self.to_date <= self.from_date:
            raise ValueError("to_date must be after from_date")
        return self


class SearchArgs(BaseModel):
    query: str = Field(min_length=2, max_length=300, description="Keywords, e.g. 'fifth house meaning'")
    limit: int = Field(6, ge=1, le=12)


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    reason: str
    ok: bool
    duration_ms: int
    cached: bool
    error: str | None = None


def _utc_now() -> datetime:
    return datetime.now(ZoneInfo("UTC"))


@dataclass
class ToolContext:
    """Per-request state, set by the orchestrator from the user's selected profiles, never by the model.

    `partner` and `user_role` are only needed for compatibility matching; the classical rules are directional.
    """

    adapter: ToolkitAdapter
    knowledge: KnowledgeIndex
    birth: BirthDetails | None = None
    partner: BirthDetails | None = None
    user_role: Literal["groom", "bride"] | None = None
    now: Callable[[], datetime] = _utc_now
    log: list[ToolCall] = field(default_factory=list)
    cache: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    needs_birth: bool
    handler: Callable[[ToolContext, Any], dict[str, Any]]
    needs_partner: bool = False

    def schema(self) -> dict[str, Any]:
        """OpenAI-style function schema (accepted by Groq; Gemini takes the same parameters object)."""
        params = self.args.model_json_schema()
        params.pop("title", None)
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                  "parameters": params}}  # fmt: skip


def _evidence_json(items: list[Evidence]) -> list[dict[str, Any]]:
    return [asdict(e) | {"citation": e.citation()} for e in items]


def _kundli(ctx: ToolContext, _: NoArgs) -> dict[str, Any]:
    return ctx.adapter.facts(ctx.birth).summary()


def _divisional(ctx: ToolContext, a: DivisionalArgs) -> dict[str, Any]:
    return ctx.adapter.divisional_chart(ctx.birth, a.varga)


def _dasha(ctx: ToolContext, a: DashaArgs) -> dict[str, Any]:
    return ctx.adapter.vimshottari(ctx.birth, a.depth, a.year_model, ctx.now())


def _strengths(ctx: ToolContext, _: NoArgs) -> dict[str, Any]:
    return ctx.adapter.strengths(ctx.birth)


def _yogas(ctx: ToolContext, _: NoArgs) -> dict[str, Any]:
    return ctx.adapter.yogas(ctx.birth)


def _transits(ctx: ToolContext, a: TransitArgs) -> dict[str, Any]:
    at = a.at or ctx.now().astimezone(ZoneInfo(ctx.birth.timezone))
    return ctx.adapter.transits(ctx.birth, at)


def _chart_knowledge(ctx: ToolContext, a: ChartKnowledgeArgs) -> dict[str, Any]:
    result = ctx.knowledge.for_chart(ctx.adapter.facts(ctx.birth), tuple(a.themes))
    extra = chart_factor_knowledge(ctx.adapter, ctx.knowledge, ctx.birth, ctx.now(), tuple(a.themes))
    return {"evidence": _evidence_json(result.evidence), "matched_placements": result.matched_keys,
            "gaps": [*result.gaps, *extra["factor_gaps"]], "factors": extra["factors"]}  # fmt: skip


def _topic(ctx: ToolContext, a: TopicArgs) -> dict[str, Any]:
    return analyze_topic(ctx.adapter, ctx.knowledge, ctx.birth, a.topic, ctx.now(), a.from_date, a.to_date,
                         a.include_transits)  # fmt: skip


def _search(ctx: ToolContext, a: SearchArgs) -> dict[str, Any]:
    return {"evidence": _evidence_json(ctx.knowledge.search(a.query, a.limit))}


def _mangal_teachings(ctx: ToolContext) -> list[dict[str, Any]]:
    """Lecture teachings on Mangal Dosh, so the calculation and the lecturer's definition are seen side by side."""
    return _evidence_json(ctx.knowledge.search(MANGAL_DOSH_QUERY, limit=4))


def _kuja(ctx: ToolContext, _: NoArgs) -> dict[str, Any]:
    result = asdict(kuja_dosha(ctx.adapter.facts(ctx.birth)))
    return {**result, "source": "VedAstro scheme, ported (see VEDASTRO_PORT.md)",
            "lecture_teachings": _mangal_teachings(ctx)}  # fmt: skip


def _match(ctx: ToolContext, _: NoArgs) -> dict[str, Any]:
    user, partner = ctx.adapter.facts(ctx.birth), ctx.adapter.facts(ctx.partner)
    groom, bride = (user, partner) if ctx.user_role == "groom" else (partner, user)
    return {**asdict(match(groom, bride)), "user_role": ctx.user_role,
            "source": "VedAstro kuta rules, ported (see VEDASTRO_PORT.md)",
            "lecture_teachings": _mangal_teachings(ctx)}  # fmt: skip


REGISTRY: dict[str, ToolSpec] = {t.name: t for t in (
    ToolSpec("analyze_chart_topic", "Evidence matrix for ONE life area of THIS person's chart: the relevant houses "
             "with their lords, where each lord sits, occupants, aspects, dispositor chains, dignity, strength, "
             "navamsa, the confirming divisional chart, the running dasha lords tied to those houses, dated dasha "
             "windows, optional transits, and lecture teachings graded strong/moderate/limited/unsupported with "
             "explicit gaps. Use it first for any personal question about career, marriage, wealth, education, "
             "family, personality, spirituality or health, instead of calling the chart, divisional, dasha, "
             "strength and knowledge tools separately.", TopicArgs, True, _topic),
    ToolSpec("calculate_kundli", "Compute the birth chart: ascendant, each planet's sign, house, nakshatra, pada, "
             "dignity, retrograde and combustion, house lords and where they sit, detected yogas, navamsa signs. "
             "Call first for any question about the user's chart.", NoArgs, True, _kundli),
    ToolSpec("get_divisional_chart", "Signs and houses in one divisional chart (e.g. 9 = Navamsha for marriage, "
             "10 = Dashamsha for career).", DivisionalArgs, True, _divisional),
    ToolSpec("get_vimshottari_dasha", "Vimshottari dasha periods with dates and the currently running chain. "
             "Use for timing questions.", DashaArgs, True, _dasha),
    ToolSpec("get_planetary_strengths", "Shadbala, Vimsopaka, dignity and combustion per planet (separate systems).",
             NoArgs, True, _strengths),
    ToolSpec("detect_yogas", "All yogas whose conditions are met in the birth chart, with participants and the "
             "book page of each rule.", NoArgs, True, _yogas),
    ToolSpec("get_transits", "Current (or given) planetary transits relative to the natal chart: house from "
             "ascendant and Moon, aspects to natal planets, Ashtakavarga points.", TransitArgs, True, _transits),
    ToolSpec("find_chart_knowledge", "Teachings from the lecture knowledge base that apply to THIS chart's "
             "placements, yogas and Moon nakshatra, each with the reason it applies and its lesson citation. "
             "Also lists chart factors the lectures do not cover.", ChartKnowledgeArgs, True, _chart_knowledge),
    ToolSpec("search_knowledge", "Keyword search of the lecture knowledge base for general questions that need "
             "no birth chart.", SearchArgs, False, _search),
    ToolSpec("get_kuja_dosha", "Kuja (Mangal) Dosha units in the user's chart, per planet with the rule applied, "
             "plus the lecture's own teaching on Mangal Dosh for comparison.", NoArgs, True, _kuja),
    ToolSpec("match_compatibility", "Kuta compatibility between the user and the selected partner profile: each "
             "kuta with its basis, all-or-nothing points out of 36, and Kuja Dosha comparison.", NoArgs, True,
             _match, needs_partner=True),
)}  # fmt: skip


def llm_tool_schemas(names: list[str] | None = None) -> list[dict[str, Any]]:
    return [REGISTRY[n].schema() for n in (names or REGISTRY)]


def _parse_arguments(arguments: dict[str, Any] | str | None) -> dict[str, Any] | None:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            return None
    arguments = arguments or {}
    return arguments if isinstance(arguments, dict) else None


def execute(ctx: ToolContext, name: str, arguments: dict[str, Any] | str | None, reason: str = "") -> dict[str, Any]:
    """Validate and run one tool call. Always returns a JSON-safe dict with 'ok'; never raises for bad calls."""
    started = time.perf_counter()
    raw = _parse_arguments(arguments)

    def done(result: dict[str, Any], cached: bool = False) -> dict[str, Any]:
        ms = int((time.perf_counter() - started) * 1000)
        ctx.log.append(ToolCall(name, raw or {}, reason, result["ok"], ms, cached, result.get("error")))
        return result

    if raw is None:
        return done({"ok": False, "error": "arguments must be a JSON object"})
    if len(ctx.log) >= MAX_CALLS_PER_REQUEST:
        return done({"ok": False, "error": f"tool call limit ({MAX_CALLS_PER_REQUEST}) reached"})
    spec = REGISTRY.get(name)
    if spec is None:
        return done({"ok": False, "error": f"unknown tool {name!r}; available: {sorted(REGISTRY)}"})
    try:
        args = spec.args.model_validate(raw)
    except ValidationError as exc:
        return done({"ok": False, "error": f"invalid arguments: {exc.errors(include_url=False)}"})
    if spec.needs_birth and ctx.birth is None:
        return done({"ok": False, "error": "missing_birth_details", "needed": BIRTH_FIELDS})
    if spec.needs_partner and ctx.partner is None:
        return done({"ok": False, "error": "missing_partner_birth_details", "needed": BIRTH_FIELDS})
    if spec.needs_partner and ctx.user_role is None:
        needed = "which partner is the bride and which the groom (the kuta rules are directional)"
        return done({"ok": False, "error": "missing_roles", "needed": [needed]})
    people = [p.model_dump(mode="json") if p else None for p in (ctx.birth, ctx.partner)]
    key = json.dumps([name, args.model_dump(mode="json"), people, ctx.user_role], sort_keys=True)
    if key in ctx.cache:
        return done(ctx.cache[key], cached=True)
    try:
        result = {"ok": True, "tool": name, "result": spec.handler(ctx, args)}
    except CalculationError as exc:
        return done({"ok": False, "error": f"calculation failed: {exc}"})
    ctx.cache[key] = result
    return done(result)
