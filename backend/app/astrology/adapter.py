"""The only module that imports vedic_toolkit. Everything else uses the typed results produced here.

All numbers come from the toolkit. This module only selects, renames and trims; the one derived value is
house lordship, computed from the toolkit's own sign-lord table and whole-sign houses.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime
from functools import lru_cache
from typing import Any

from vedic_toolkit import analysis, astronomy, core, dashas

from .models import GRAHAS, SIGN_NAMES, BirthDetails, ChartFacts, PlanetFact, YogaFact

SUPPORTED_VARGAS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 16, 20, 24, 27, 30, 40, 45, 60)
DASHA_YEAR_MODELS = ("savana360", "365.2425")
CALCULATION_TIMEOUT_S = 30
_ABBR_TO_SIGN = dict(zip(core.SIGNS, SIGN_NAMES, strict=True))
_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="toolkit")


class CalculationError(RuntimeError):
    """The toolkit could not complete a calculation. Never replaced by guessed values."""


def _run(fn: Any, *args: Any) -> Any:
    try:
        return _POOL.submit(fn, *args).result(timeout=CALCULATION_TIMEOUT_S)
    except FutureTimeout as exc:
        raise CalculationError(f"{fn.__name__} exceeded {CALCULATION_TIMEOUT_S}s") from exc
    except (ValueError, KeyError, RuntimeError, ArithmeticError) as exc:
        raise CalculationError(f"{fn.__name__} failed: {exc}") from exc


@lru_cache(maxsize=64)
def _chart_cached(spec_json: str) -> dict[str, Any]:
    return analysis.clean(analysis.chart(json.loads(spec_json), False))


NAKSHATRA_NAMES: tuple[str, ...] = tuple(core.NAKSHATRAS)
SIGN_LORDS: dict[str, str] = dict(zip(SIGN_NAMES, core.LORDS, strict=True))
_COMPOUND_TO_SIMPLE = {"own": "own", "great_friend": "friend", "friend": "friend", "neutral": "neutral",
                       "enemy": "enemy", "great_enemy": "enemy"}  # fmt: skip


def sign_name(abbr: str) -> str:
    return _ABBR_TO_SIGN[abbr]


def natural_relation(planet: str, other: str) -> str:
    """Natural (permanent) relationship from the toolkit's table: 'same', 'friend', 'neutral' or 'enemy'."""
    if planet == other:
        return "same"
    return "friend" if other in core.FRIENDS[planet] else "enemy" if other in core.ENEMIES[planet] else "neutral"


def compound_relation(planet: str, other: str, sign_names: dict[str, str]) -> str:
    """Natural + temporal relationship (toolkit), collapsed to 'own', 'friend', 'neutral' or 'enemy'."""
    signs = {p: SIGN_NAMES.index(s) for p, s in sign_names.items()}
    return _COMPOUND_TO_SIMPLE[core.compound_relation(planet, other, signs)]


def _dms(pos: dict[str, Any]) -> str:
    return f"{pos['degrees']}°{pos['minutes']:02d}'"


def _dignity(d: dict[str, Any]) -> str | None:
    for key, label in (("exalted_sign", "exalted"), ("debilitated_sign", "debilitated"),
                       ("moolatrikona_sign", "moolatrikona"), ("own_sign", "own")):  # fmt: skip
        if d.get(key):
            return label
    return None


def sign_dignity(planet: str, sign: str) -> str | None:
    """Dignity of `planet` in `sign` by the toolkit's own tables (used for the navamsa sign)."""
    index = SIGN_NAMES.index(sign)
    for table, label in ((core.EXALT, "exalted"), (core.DEBIL, "debilitated"), (core.MOOLA, "moolatrikona")):
        if table.get(planet) == index:
            return label
    return "own" if core.LORDS[index] == planet else None


def _relationships(c: dict[str, Any]) -> dict[str, dict[str, str]]:
    return {p: {q: _COMPOUND_TO_SIMPLE[r] for q, r in row.items()} for p, row in c["compound_relationships"].items()}


class ToolkitAdapter:
    """Typed facade over vedic_toolkit. Stateless apart from a small cache keyed by the full input."""

    def chart(self, birth: BirthDetails) -> dict[str, Any]:
        spec_json = json.dumps(birth.toolkit_spec(), sort_keys=True)
        return _run(_chart_cached, spec_json)

    def facts(self, birth: BirthDetails) -> ChartFacts:
        c = self.chart(birth)
        houses = c["houses_from_references"]["Asc"]
        asc_index = c["positions"]["Asc"]["sign_index"]
        planets = {p: self._planet(p, c, houses[p]) for p in GRAHAS}
        lords = {}
        for house in range(1, 13):
            lord = core.LORDS[(asc_index + house - 1) % 12]
            lords[house] = (lord, houses[lord])
        met = tuple(
            YogaFact(
                r["name"],
                r.get("category", ""),
                tuple(map(str, r.get("participants") or [])),
                r.get("pdf_page"),
            )
            for r in c["yogas"]["rules"]
            if r["status"] == "conditions_met"
        )
        fn = c.get("yoga_review", {}).get("functional_nature", {})
        asc_nak = core.nakshatra(c["positions"]["Asc"]["longitude"])
        navamsa = {p: sign_name(s) for p, s in c["divisional_charts"]["D9"]["signs"].items()}
        return ChartFacts(
            ascendant_sign=sign_name(c["positions"]["Asc"]["sign"]),
            ascendant_degree=_dms(c["positions"]["Asc"]),
            ascendant_nakshatra=asc_nak.get("name") if isinstance(asc_nak, dict) else None,
            planets=planets,
            house_lords=lords,
            yogas_met=met,
            functional_nature={k: tuple(fn.get(k, ())) for k in ("benefics", "malefics", "neutrals", "yogakarakas")},
            navamsa_signs=navamsa,
            input_sha256=c["input_sha256"],
            settings={k: c["calculation_settings"].get(k) for k in ("ayanamsa", "node", "engine", "houses")},
            aspects_cast={p: tuple(sign_name(s) for s in signs) for p, signs in c["graha_aspects"].items()},
            relationships=_relationships(c),
            shadbala_ratio={p: v.get("ratio_to_requirement") for p, v in c["shadbala"]["planets"].items()},
            navamsa_dignity={p: sign_dignity(p, s) for p, s in navamsa.items()},
        )

    @staticmethod
    def _planet(name: str, c: dict[str, Any], house: int) -> PlanetFact:
        pos = c["positions"][name]
        nak = pos.get("nakshatra") or {}
        comb = c.get("combustion", {}).get(name, {})
        return PlanetFact(
            name=name, sign=sign_name(pos["sign"]), house=house, degree=_dms(pos),
            nakshatra=nak.get("name"), pada=nak.get("pada"), nakshatra_lord=nak.get("lord"),
            retrograde=pos.get("retrograde"), dignity=_dignity(c.get("dignities", {}).get(name, {})),
            combust=comb.get("combust") if comb.get("applicable") else None,
        )  # fmt: skip

    def divisional_chart(self, birth: BirthDetails, varga: int) -> dict[str, Any]:
        if varga not in SUPPORTED_VARGAS:
            raise CalculationError(f"D{varga} is not computed by the toolkit; supported: {SUPPORTED_VARGAS}")
        d = self.chart(birth)["divisional_charts"][f"D{varga}"]
        return {
            "varga": f"D{varga}",
            "signs": {p: sign_name(s) for p, s in d["signs"].items()},
            "houses_from_asc": d.get("houses_from_asc", {}),
        }

    def vimshottari(self, birth: BirthDetails, depth: int, year_model: str, as_of: datetime) -> dict[str, Any]:
        if year_model not in DASHA_YEAR_MODELS:
            raise CalculationError(f"year_model must be one of {DASHA_YEAR_MODELS}")
        born = birth.aware()
        periods = _with_ages(_run(self._dated_vimshottari, json.dumps(birth.toolkit_spec()), depth, year_model), born)
        return {"system": "vimshottari", "year_model": year_model, "age_now": _age(as_of, born),
                "periods": periods, "running": _running(periods, as_of)}  # fmt: skip

    @staticmethod
    def _dated_vimshottari(spec_json: str, depth: int, year_model: str) -> list[dict[str, Any]]:
        dt, jd, lat, lon, eph = analysis.load_birth(json.loads(spec_json))
        moon = eph.positions(jd, lat, lon)["Moon"]["longitude"]
        return analysis.clean(astronomy.dated(dashas.vimsottari(moon, 1, depth=depth), jd, eph, year_model, dt.tzinfo))

    def strengths(self, birth: BirthDetails) -> dict[str, Any]:
        c = self.chart(birth)
        shad = c["shadbala"]
        fields = ("total_virupas", "required_virupas", "ratio_to_requirement")
        return {
            "shadbala": {"profile": shad.get("profile"), "units": shad.get("units"),
                         "planets": {p: {k: v.get(k) for k in fields} for p, v in shad["planets"].items()}},
            "vimsopaka": {g: {p: v.get("total") for p, v in d.get("planets", {}).items()}
                          for g, d in c["vimsopaka"].items() if isinstance(d, dict)},
            "dignities": {p: _dignity(d) for p, d in c["dignities"].items()},
            "combustion": {p: d.get("combust") for p, d in c["combustion"].items() if d.get("applicable")},
            "note": "Shadbala, Vimsopaka and dignity are separate systems; they are not comparable or summed.",
        }  # fmt: skip

    def yogas(self, birth: BirthDetails) -> dict[str, Any]:
        c = self.chart(birth)
        rules = c["yogas"]["rules"]
        met = [r for r in rules if r["status"] == "conditions_met"]
        note = "A met condition is a structural detection, not a judgement of its practical effect."
        return {"rules_checked": len(rules), "conditions_met": met, "note": note}

    def transits(self, birth: BirthDetails, at: datetime) -> dict[str, Any]:
        if at.tzinfo is None:
            raise CalculationError("transit time must include a UTC offset")
        t = _run(analysis.transits, birth.toolkit_spec(), at.isoformat(), 1)
        planets = {}
        for p, v in t["planets"].items():
            pos = v["transit_position"]
            planets[p] = {"sign": sign_name(pos["sign"]), "degree": _dms(pos),
                          "house_from_natal_asc": v.get("house_from_natal_varga_asc"),
                          "house_from_natal_moon": v.get("house_from_natal_varga_moon"),
                          "aspects_natal_planets": v.get("aspected_natal_planets"),
                          "aspects_natal_houses": v.get("aspected_natal_houses"),
                          "sav_points": v.get("SAV_points")}  # fmt: skip
        return {"at": at.isoformat(), "planets": planets}


DAYS_PER_YEAR = 365.2425
AGE_DIGITS = 1


def _age(moment: datetime | str, born: datetime) -> float:
    """Years from birth to `moment`; negative before birth (a dasha already running when the person was born)."""
    when = datetime.fromisoformat(moment) if isinstance(moment, str) else moment
    return round((when - born).total_seconds() / 86400 / DAYS_PER_YEAR, AGE_DIGITS)


def _with_ages(periods: list[dict[str, Any]], born: datetime) -> list[dict[str, Any]]:
    """Copies of the periods (and their sub-periods) with the age at start and end, so a model never has to subtract
    dates itself: it misjudged which life stage a mahadasha covered when it did."""
    return [
        {**p, "age_at_start": _age(p["start"], born), "age_at_end": _age(p["end"], born),
         **({"children": _with_ages(p["children"], born)} if p.get("children") else {})}
        for p in periods
    ]  # fmt: skip


def _running(periods: list[dict[str, Any]], as_of: datetime) -> list[dict[str, Any]]:
    """The chain of periods containing `as_of` (mahadasha, then antardasha, ...)."""
    chain, level = [], periods
    while level:
        hit = next((p for p in level if "start" in p and datetime.fromisoformat(p["start"]) <= as_of
                    < datetime.fromisoformat(p["end"])), None)  # fmt: skip
        if hit is None:
            break
        chain.append({k: hit[k] for k in ("lord", "start", "end", "age_at_start", "age_at_end") if k in hit})
        level = hit.get("children") or []
    return chain
