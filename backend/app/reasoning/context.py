"""The chart read as relationships, not placements.

`build_context` takes calculated `ChartFacts` and derives only what follows from them by rule: which houses a
planet rules, who aspects whom (from the toolkit's calculated aspect signs), who shares a sign, the dispositor
chain and exchanges, and whether strength and the navamsa support the placement. No interpretation lives here,
so every value is checkable against the toolkit output.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.astrology.adapter import SIGN_LORDS
from app.astrology.models import GRAHAS, SIGN_NAMES, ChartFacts

ChainEnd = Literal["own_sign", "terminal_in_own_sign", "mutual_exchange", "cycle"]
Strength = Literal["meets_requirement", "below_requirement"]
MEETS_REQUIREMENT = 1.0  # Shadbala total at or above the required virupas


@dataclass(frozen=True)
class ChainLink:
    planet: str
    sign: str
    house: int
    dignity: str | None
    strength: Strength | None


@dataclass(frozen=True)
class PlanetContext:
    name: str
    sign: str
    house: int
    degree: str
    nakshatra: str | None
    dignity: str | None
    retrograde: bool | None
    combust: bool | None
    rules: tuple[int, ...]  # houses it is lord of
    functional: str | None  # benefic | malefic | neutral | yogakaraka for this ascendant
    strength: Strength | None  # Shadbala against its requirement; none for the nodes
    aspects_houses: tuple[int, ...]  # houses it aspects
    aspected_by: tuple[str, ...]  # planets whose aspect falls on its sign
    conjunct: tuple[str, ...]  # planets in the same sign
    dispositor_chain: tuple[ChainLink, ...]
    chain_end: ChainEnd
    exchange_with: str | None
    d9_sign: str | None
    d9_dignity: str | None
    vargottama: bool  # same sign in D1 and D9


@dataclass(frozen=True)
class HouseContext:
    number: int
    sign: str
    lord: str
    lord_house: int
    occupants: tuple[str, ...]
    aspected_by: tuple[str, ...]


@dataclass(frozen=True)
class ChartContext:
    ascendant_sign: str
    planets: dict[str, PlanetContext]
    houses: dict[int, HouseContext]
    exchanges: tuple[tuple[str, str], ...]

    def planet(self, name: str) -> PlanetContext:
        return self.planets[name]

    def house(self, number: int) -> HouseContext:
        return self.houses[number]


def _house_of(sign: str, asc_index: int) -> int:
    return (SIGN_NAMES.index(sign) - asc_index) % 12 + 1


def _strength(ratio: float | None) -> Strength | None:
    if ratio is None:
        return None
    return "meets_requirement" if ratio >= MEETS_REQUIREMENT else "below_requirement"


def _functional(name: str, nature: dict[str, tuple[str, ...]]) -> str | None:
    for label, key in (("yogakaraka", "yogakarakas"), ("benefic", "benefics"), ("malefic", "malefics"),
                       ("neutral", "neutrals")):  # fmt: skip
        if name in nature.get(key, ()):
            return label
    return None


def _chain(start: str, facts: ChartFacts) -> tuple[tuple[ChainLink, ...], ChainEnd]:
    """Dispositors of `start`, each the lord of the previous planet's sign, until the chain ends or repeats."""

    def link(planet: str) -> ChainLink:
        p = facts.planets[planet]
        return ChainLink(planet, p.sign, p.house, p.dignity, _strength(facts.shadbala_ratio.get(planet)))

    chain: list[ChainLink] = []
    current = start
    while True:
        dispositor = SIGN_LORDS[facts.planets[current].sign]
        if dispositor == current:
            return tuple(chain), "own_sign" if current == start else "terminal_in_own_sign"
        if dispositor == start and len(chain) == 1:
            return tuple(chain), "mutual_exchange"
        chain.append(link(dispositor))
        if dispositor == start or dispositor in {c.planet for c in chain[:-1]}:
            return tuple(chain), "cycle"
        current = dispositor


def _exchanges(facts: ChartFacts) -> tuple[tuple[str, str], ...]:
    pairs = set()
    for a in GRAHAS:
        b = SIGN_LORDS.get(facts.planets[a].sign)
        if b and b != a and SIGN_LORDS.get(facts.planets[b].sign) == a:
            pairs.add(tuple(sorted((a, b))))
    return tuple(sorted(pairs))


def build_context(facts: ChartFacts) -> ChartContext:
    asc = SIGN_NAMES.index(facts.ascendant_sign)
    rules: dict[str, list[int]] = {}
    for house, (lord, _placed) in sorted(facts.house_lords.items()):
        rules.setdefault(lord, []).append(house)
    exchanges = _exchanges(facts)
    partner = {p: q for pair in exchanges for p, q in (pair, pair[::-1])}

    def aspecting(sign: str, exclude: str | None = None) -> tuple[str, ...]:
        return tuple(p for p in GRAHAS if p != exclude and sign in facts.aspects_cast.get(p, ()))

    planets = {}
    for name in GRAHAS:
        f = facts.planets[name]
        chain, end = _chain(name, facts)
        d9 = facts.navamsa_signs.get(name)
        planets[name] = PlanetContext(
            name=name, sign=f.sign, house=f.house, degree=f.degree, nakshatra=f.nakshatra, dignity=f.dignity,
            retrograde=f.retrograde, combust=f.combust, rules=tuple(rules.get(name, ())),
            functional=_functional(name, facts.functional_nature),
            strength=_strength(facts.shadbala_ratio.get(name)),
            aspects_houses=tuple(_house_of(s, asc) for s in facts.aspects_cast.get(name, ())),
            aspected_by=aspecting(f.sign, exclude=name),
            conjunct=tuple(p for p in GRAHAS if p != name and facts.planets[p].sign == f.sign),
            dispositor_chain=chain, chain_end="mutual_exchange" if name in partner else end,
            exchange_with=partner.get(name), d9_sign=d9, d9_dignity=facts.navamsa_dignity.get(name),
            vargottama=d9 == f.sign,
        )  # fmt: skip
    houses = {}
    for number in range(1, 13):
        sign = SIGN_NAMES[(asc + number - 1) % 12]
        lord, lord_house = facts.house_lords[number]
        occupants = tuple(p for p in GRAHAS if facts.planets[p].house == number)
        houses[number] = HouseContext(number, sign, lord, lord_house, occupants, aspecting(sign))
    return ChartContext(facts.ascendant_sign, planets, houses, exchanges)
