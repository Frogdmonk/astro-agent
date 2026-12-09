"""Kuja (Mangal) Dosha units for one chart, ported from VedAstro (MIT).

Source: VedAstro/VedAstro@4d14da8, Library/Logic/Factory/MatchReportFactory.cs, ``KujaDosa`` (lines 1646-1975).
Deviations from that code are listed in ``VEDASTRO_PORT.md``. Every input comes from the toolkit's chart facts;
nothing here touches an ephemeris.

Scheme (VedAstro's, quoting B.V. Raman): Mars, Saturn, Rahu, Ketu and the Sun cause dosha from houses 7 and 8
(full units) and 2, 4 and 12 (half units), counted from the ascendant only. Units depend on the planet and on
its relationship with the sign it occupies.
"""

from __future__ import annotations

from dataclasses import dataclass

from .adapter import SIGN_LORDS, compound_relation
from .models import ChartFacts

DOSHA_PLANETS = ("Mars", "Saturn", "Rahu", "Ketu", "Sun")
# VedAstro's unit tables are exactly condition units x planet factor x house factor (checked for all 90 cells).
CONDITION_UNITS = {"debilitated": 100, "enemy": 90, "neutral": 80, "friend": 70, "own": 60}
PLANET_FACTOR = {"Mars": 1.0, "Saturn": 0.75, "Rahu": 0.75, "Ketu": 0.75, "Sun": 0.5}
HOUSE_FACTOR = {7: 1.0, 8: 1.0, 2: 0.5, 4: 0.5, 12: 0.5}
# Mars in these house/sign pairs produces no dosha (VedAstro rules 2.1-2.5); in Aquarius or Leo never (2.6).
MARS_EXEMPT = {2: {"Gemini", "Virgo"}, 12: {"Taurus", "Libra"}, 4: {"Aries", "Scorpio"},
               7: {"Capricorn", "Cancer"}, 8: {"Sagittarius", "Pisces"}}  # fmt: skip
MARS_NEVER_SIGNS = {"Aquarius", "Leo"}
CONVENTIONS = (
    "Houses are whole-sign houses from the ascendant (toolkit). VedAstro counts longitude-based bhavas, so a "
    "planet near a bhava boundary can differ.",
    "Counted from the ascendant only; many traditions also check from the Moon and Venus.",
    "Rahu and Ketu are judged through the lord of the sign they occupy (VedAstro's stated, unverified convention).",
    "Conjunction means the same sign.",
)


@dataclass(frozen=True)
class PlanetDosha:
    planet: str
    house: int
    sign: str
    units: float
    reason: str


@dataclass(frozen=True)
class KujaDosha:
    total_units: float
    planets: tuple[PlanetDosha, ...]
    conventions: tuple[str, ...] = CONVENTIONS


def _cancellation(facts: ChartFacts) -> str | None:
    """Chart-wide cancellations (VedAstro rules 2.7 and 2.8)."""
    p = facts.planets
    if p["Mars"].sign in (p["Jupiter"].sign, p["Moon"].sign):
        return "Mars is conjunct Jupiter or the Moon"
    if 1 in (p["Jupiter"].house, p["Venus"].house):
        return "Jupiter or Venus is in the ascendant"
    return None


def _condition(facts: ChartFacts, planet: str) -> str:
    """The planet's condition in its sign: debilitation first, then its relationship with the sign's lord."""
    if facts.planets[planet].dignity == "debilitated":
        return "debilitated"
    judged = SIGN_LORDS[facts.planets[planet].sign] if planet in ("Rahu", "Ketu") else planet
    lord = SIGN_LORDS[facts.planets[judged].sign]
    if lord == judged:
        return "own"
    seven = {n: f.sign for n, f in facts.planets.items() if n not in ("Rahu", "Ketu")}
    return compound_relation(judged, lord, seven)


def _planet_dosha(facts: ChartFacts, planet: str, cancelled: str | None) -> PlanetDosha | None:
    fact = facts.planets[planet]
    if fact.house not in HOUSE_FACTOR:
        return None
    if planet == "Mars" and (fact.sign in MARS_NEVER_SIGNS or fact.sign in MARS_EXEMPT.get(fact.house, ())):
        return PlanetDosha(planet, fact.house, fact.sign, 0.0, f"Mars in {fact.sign} in house {fact.house} is exempt")
    if cancelled:
        return PlanetDosha(planet, fact.house, fact.sign, 0.0, f"cancelled: {cancelled}")
    condition = _condition(facts, planet)
    units = CONDITION_UNITS[condition] * PLANET_FACTOR[planet] * HOUSE_FACTOR[fact.house]
    return PlanetDosha(planet, fact.house, fact.sign, units, f"house {fact.house}, {condition} in {fact.sign}")


def kuja_dosha(facts: ChartFacts) -> KujaDosha:
    cancelled = _cancellation(facts)
    found = [d for p in DOSHA_PLANETS if (d := _planet_dosha(facts, p, cancelled)) is not None]
    return KujaDosha(sum(d.units for d in found), tuple(found))
