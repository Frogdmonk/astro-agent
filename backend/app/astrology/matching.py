"""Kuta marriage compatibility between two charts, ported from VedAstro (MIT).

Source: VedAstro/VedAstro@4d14da8, Library/Logic/Factory/MatchReportFactory.cs (its comments quote B.V. Raman).
Deviations, the Yoni table's provenance and the licence are in ``VEDASTRO_PORT.md``.

Results state the structural finding (which group, which count) and its classification only. The source's
outcome predictions are deliberately not reproduced; interpretation comes from the cited knowledge base.
The rules are directional, defined for a groom and a bride; the caller assigns the roles.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .adapter import NAKSHATRA_NAMES, SIGN_LORDS, natural_relation
from .kuja import CONVENTIONS as KUJA_CONVENTIONS
from .kuja import kuja_dosha
from .models import SIGN_NAMES, ChartFacts

Nature = Literal["good", "bad", "neutral", "absent"]

POINTS = {"Dina": 3, "Gana": 6, "Nadi": 8, "Rasi": 7, "Graha Maitram": 5, "Vasya": 2, "Varna": 1, "Yoni": 4}
MAX_POINTS = sum(POINTS.values())
KUJA_CLOSE_UNITS = 5  # dosha units within this difference count as equal
KUJA_GROOM_EXCESS = 0.25  # the groom's units may exceed the bride's by less than this share of hers

# Indexed by nakshatra, Aswini (0) to Revati (26).
NADI = "VPSSPVVPSSPVVPSSPVVPSSPVVPS"
NADI_NAMES = {"V": "Vata", "P": "Pitta", "S": "Sleshma"}
GANA = "DMRMDMDDRRMMDRDRDRRMMDRRMMD"
GANA_NAMES = {"D": "Deva", "M": "Manusha", "R": "Rakshasa"}
RAJJU = ("Pada", "Kati", "Udara", "Kanta", "Sira", "Kanta", "Udara", "Kati", "Pada", "Pada", "Kati", "Udara",
         "Kanta", "Sira", "Kanta", "Udara", "Kati", "Pada", "Pada", "Kati", "Udara", "Kanta", "Sira", "Kanta",
         "Udara", "Kati", "Pada")  # fmt: skip
VEDHA_PAIRS = frozenset(frozenset(p) for p in ((0, 17), (1, 16), (2, 15), (3, 14), (5, 21), (6, 20), (7, 19),
                                               (8, 18), (9, 26), (10, 25), (11, 24), (12, 23), (4, 22)))  # fmt: skip
MAHENDRA_COUNTS = frozenset({4, 7, 10, 13, 16, 19, 22, 25})
# From VedAstro's YoniKutaAnimalFromConstellation, fetched 2026-12-08 (see VEDASTRO_PORT.md).
YONI = (("Horse", "Male"), ("Elephant", "Male"), ("Sheep", "Female"), ("Serpent", "Male"), ("Serpent", "Female"),
        ("Dog", "Female"), ("Cat", "Female"), ("Sheep", "Male"), ("Cat", "Male"), ("Rat", "Male"),
        ("Rat", "Female"), ("Cow", "Male"), ("Buffalo", "Female"), ("Tiger", "Female"), ("Buffalo", "Male"),
        ("Tiger", "Male"), ("Hare", "Female"), ("Hare", "Male"), ("Dog", "Male"), ("Monkey", "Male"),
        ("Mongoose", "Male"), ("Monkey", "Female"), ("Lion", "Female"), ("Horse", "Female"), ("Lion", "Male"),
        ("Cow", "Female"), ("Elephant", "Female"))  # fmt: skip
ANIMALS = ("Horse", "Elephant", "Sheep", "Serpent", "Dog", "Cat", "Rat", "Cow", "Buffalo", "Tiger", "Hare",
           "Monkey", "Mongoose", "Lion")  # fmt: skip
# Compatibility grade 0-4 between animals, rows and columns in ANIMALS order (VedAstro getAnimalCompatible).
YONI_GRADE = ((4, 2, 2, 3, 2, 2, 2, 1, 0, 1, 3, 3, 2, 1), (2, 4, 3, 3, 2, 2, 2, 2, 3, 1, 2, 3, 2, 0),
              (2, 3, 4, 2, 1, 2, 1, 3, 3, 1, 2, 0, 3, 1), (3, 3, 2, 4, 2, 1, 1, 1, 1, 2, 2, 2, 0, 2),
              (2, 2, 1, 2, 4, 2, 1, 2, 2, 1, 0, 2, 1, 1), (2, 2, 2, 1, 2, 4, 0, 2, 2, 1, 3, 3, 2, 1),
              (2, 2, 1, 1, 1, 0, 4, 2, 2, 2, 2, 2, 1, 2), (1, 2, 3, 1, 2, 2, 2, 4, 3, 0, 3, 2, 2, 1),
              (0, 3, 3, 1, 2, 2, 2, 3, 4, 1, 2, 2, 2, 1), (1, 1, 1, 2, 1, 1, 2, 0, 1, 4, 1, 1, 2, 1),
              (1, 2, 2, 2, 0, 3, 2, 3, 2, 1, 4, 2, 2, 1), (3, 3, 0, 2, 2, 3, 2, 2, 2, 1, 2, 4, 3, 2),
              (2, 2, 3, 0, 1, 2, 1, 2, 2, 2, 2, 3, 4, 2), (1, 0, 1, 2, 1, 1, 2, 1, 2, 1, 1, 2, 2, 4))  # fmt: skip
YONI_HOSTILE_MAX_GRADE = 2
VARNA = {"Pisces": 4, "Scorpio": 4, "Cancer": 4, "Leo": 3, "Sagittarius": 3, "Libra": 3, "Aries": 2,
         "Gemini": 2, "Aquarius": 2, "Taurus": 1, "Virgo": 1, "Capricorn": 1}  # fmt: skip
VARNA_NAMES = {4: "Brahmin", 3: "Kshatriya", 2: "Vaisya", 1: "Sudra"}
VASYA = {"Aries": {"Leo", "Scorpio"}, "Taurus": {"Cancer", "Libra"}, "Gemini": {"Virgo"},
         "Cancer": {"Scorpio", "Sagittarius"}, "Leo": {"Libra"}, "Virgo": {"Pisces", "Gemini"},
         "Libra": {"Capricorn", "Virgo"}, "Scorpio": {"Cancer"}, "Sagittarius": {"Pisces"},
         "Capricorn": {"Aries", "Aquarius"}, "Aquarius": {"Aries"}, "Pisces": {"Capricorn"}}  # fmt: skip
ABOUT = {"Graha Maitram": "friendship of the Moon-sign lords", "Rajju": "duration of married life",
         "Nadi": "constitution (nadi)", "Vasya": "mutual amenability", "Dina": "day-to-day compatibility",
         "Gana": "temperament", "Mahendra": "well-being", "Stree Deergha": "the groom's well-being",
         "Rasi": "relative Moon-sign positions", "Vedha": "mutually afflicting nakshatras",
         "Varna": "spiritual grade", "Yoni": "physical compatibility",
         "Lagna and 7th": "special combination of ascendants and 7th lords",
         "Kuja Dosha": "Mangal (Kuja) dosha units compared between the charts"}  # fmt: skip
CONVENTIONS = (
    "VedAstro scores each of the eight scored kutas all or nothing, so this total is not comparable with graded "
    "Ashtakoota (guna milan) scores from other software.",
    "The rules are directional (bride and groom) as in the source; roles are as assigned by the user.",
    "The Moon's sign and nakshatra come from the toolkit (Lahiri ayanamsa); an error in birth time can change the "
    "Moon's nakshatra and therefore most kutas.",
    *KUJA_CONVENTIONS,
)


@dataclass(frozen=True)
class Kuta:
    name: str
    nature: Nature
    groom: str
    bride: str
    basis: str
    about: str = ""
    points: int = 0
    max_points: int = 0


@dataclass(frozen=True)
class MatchReport:
    kutas: tuple[Kuta, ...]
    points: int
    max_points: int
    percent_rounded_5: int
    groom_kuja_units: float
    bride_kuja_units: float
    conventions: tuple[str, ...] = CONVENTIONS


@dataclass(frozen=True)
class _Person:
    nak: int
    sign: str
    lord: str
    asc: str
    seventh_lord_sign: str
    kuja_units: float


def _person(facts: ChartFacts) -> _Person:
    moon = facts.planets["Moon"]
    seventh_lord = facts.house_lords[7][0]
    return _Person(NAKSHATRA_NAMES.index(moon.nakshatra), moon.sign, SIGN_LORDS[moon.sign], facts.ascendant_sign,
                   facts.planets[seventh_lord].sign, kuja_dosha(facts).total_units)  # fmt: skip


def _count(start: int, end: int, size: int) -> int:
    """Inclusive count from start to end, as Jyotish counts (same position = 1)."""
    return (end - start) % size + 1


def _sign_count(start: str, end: str) -> int:
    return _count(SIGN_NAMES.index(start), SIGN_NAMES.index(end), 12)


def _lords_agree(g: _Person, b: _Person) -> bool:
    """Exception used by Nadi and Rasi: same Moon-sign lord, or the groom's lord is a natural friend of the bride's."""
    return g.lord == b.lord or natural_relation(g.lord, b.lord) == "friend"


def _k(name: str, nature: Nature, g: str, b: str, basis: str) -> Kuta:
    return Kuta(name, nature, g, b, basis, ABOUT[name])


def _mahendra(g: _Person, b: _Person) -> Kuta:
    c = _count(b.nak, g.nak, 27)
    nature: Nature = "good" if c in MAHENDRA_COUNTS else "bad"
    return _k("Mahendra", nature, NAKSHATRA_NAMES[g.nak], NAKSHATRA_NAMES[b.nak],
              f"groom's nakshatra is {c} counted from the bride's")  # fmt: skip


def _nadi(g: _Person, b: _Person) -> Kuta:
    gn, bn = NADI_NAMES[NADI[g.nak]], NADI_NAMES[NADI[b.nak]]
    if gn != bn:
        return _k("Nadi", "good", gn, bn, "different nadis")
    if _lords_agree(g, b):
        return _k("Nadi", "neutral", gn, bn, "same nadi; exception: Moon-sign lords are the same or friends")
    return _k("Nadi", "bad", gn, bn, "same nadi")


def _gana(g: _Person, b: _Person) -> Kuta:
    gg, bg = GANA_NAMES[GANA[g.nak]], GANA_NAMES[GANA[b.nak]]
    if gg == bg:
        return _k("Gana", "good", gg, bg, "same gana")
    if bg == "Rakshasa":
        basis = "Deva/Manusha groom with a Rakshasa bride"
    elif gg == "Rakshasa":
        basis = "Rakshasa groom with a Deva/Manusha bride (the source calls this passable)"
    else:
        basis = "Deva and Manusha ganas differ"
    if _count(g.nak, b.nak, 27) > 14:
        return _k(
            "Gana", "neutral", gg, bg, f"{basis}; exception: bride's nakshatra is beyond the 14th from the groom's"
        )
    return _k("Gana", "bad", gg, bg, basis)


def _varna(g: _Person, b: _Person) -> Kuta:
    gv, bv = VARNA[g.sign], VARNA[b.sign]
    nature: Nature = "bad" if bv > gv else "good"
    basis = "bride's varna is higher than the groom's" if bv > gv else "groom's varna is equal or higher"
    return _k("Varna", nature, VARNA_NAMES[gv], VARNA_NAMES[bv], basis)


def _yoni(g: _Person, b: _Person) -> Kuta:
    (ga, gs), (ba, bs) = YONI[g.nak], YONI[b.nak]
    grade = YONI_GRADE[ANIMALS.index(ga)][ANIMALS.index(ba)]
    gi, bi = f"{ga} ({gs.lower()})", f"{ba} ({bs.lower()})"
    if grade <= YONI_HOSTILE_MAX_GRADE:
        return _k("Yoni", "bad", gi, bi, f"hostile animals (grade {grade} of 4)")
    if gs == bs == "Male":
        return _k("Yoni", "bad", gi, bi, f"both male nakshatras (grade {grade} of 4)")
    kind = "same animal" if ga == ba else "friendly animals"
    return _k("Yoni", "good", gi, bi, f"{kind} (grade {grade} of 4)")


def _vedha(g: _Person, b: _Person) -> Kuta:
    pair = frozenset((g.nak, b.nak)) in VEDHA_PAIRS
    return _k("Vedha", "bad" if pair else "good", NAKSHATRA_NAMES[g.nak], NAKSHATRA_NAMES[b.nak],
              "nakshatras form a vedha pair" if pair else "no vedha pair")  # fmt: skip


def _rajju(g: _Person, b: _Person) -> Kuta:
    gr, br = RAJJU[g.nak], RAJJU[b.nak]
    same = gr == br
    return _k("Rajju", "bad" if same else "good", gr, br,
              f"both nakshatras in {gr} rajju" if same else "different rajju groups")  # fmt: skip


def _vasya(g: _Person, b: _Person) -> Kuta:
    if b.sign in VASYA[g.sign]:
        return _k("Vasya", "good", g.sign, b.sign, "bride's Moon sign is vasya to the groom's")
    if g.sign in VASYA[b.sign]:
        return _k("Vasya", "good", g.sign, b.sign, "groom's Moon sign is vasya to the bride's")
    return _k("Vasya", "bad", g.sign, b.sign, "neither Moon sign is vasya to the other")


def _graha_maitram(g: _Person, b: _Person) -> Kuta:
    if g.lord == b.lord:
        return _k("Graha Maitram", "good", g.lord, b.lord, "same Moon-sign lord (full)")
    gb, bg = natural_relation(g.lord, b.lord), natural_relation(b.lord, g.lord)
    pair = {gb, bg}
    if pair == {"friend"}:
        return _k("Graha Maitram", "good", g.lord, b.lord, "lords are mutual friends")
    if pair == {"friend", "neutral"}:
        return _k("Graha Maitram", "good", g.lord, b.lord, "one lord friendly, the other neutral (passable)")
    return _k("Graha Maitram", "bad", g.lord, b.lord, f"lords are {gb} and {bg} to each other")


def rasi_base(groom_sign: int, bride_sign: int) -> Nature | None:
    """Rasi Kuta before its exception; None when both Moons share a sign.

    VedAstro checks 11 conditions on the groom-from-bride count and its complement. Each count matches exactly
    one condition, which reduces to: groom's sign 2nd-6th from the bride's is unfavourable, 7th-12th favourable.
    ``test_rasi_simplification_equals_vedastro_chain_for_all_144_pairs`` proves the equivalence.
    """
    c = _count(bride_sign, groom_sign, 12)
    if c == 1:
        return None
    return "bad" if c <= 6 else "good"


def _rasi(g: _Person, b: _Person) -> Kuta:
    c = _sign_count(b.sign, g.sign)
    nature = rasi_base(SIGN_NAMES.index(g.sign), SIGN_NAMES.index(b.sign))
    basis = f"groom's Moon sign is {c} counted from the bride's"
    if nature is None:
        if g.nak < b.nak:
            nature, basis = "good", "same Moon sign; groom's nakshatra precedes the bride's"
        else:
            nature = "bad"
            basis = "same Moon sign and nakshatra" if g.nak == b.nak else "same Moon sign; bride's nakshatra precedes"
    if nature == "bad" and _lords_agree(g, b):
        return _k("Rasi", "neutral", g.sign, b.sign, f"{basis}; exception: Moon-sign lords are the same or friends")
    return _k("Rasi", nature, g.sign, b.sign, basis)


def _stree_deergha(g: _Person, b: _Person) -> Kuta:
    c = _count(b.nak, g.nak, 27)
    return _k("Stree Deergha", "good" if c >= 9 else "bad", NAKSHATRA_NAMES[g.nak], NAKSHATRA_NAMES[b.nak],
              f"groom's nakshatra is {c} counted from the bride's (9 or more is favourable)")  # fmt: skip


def _dina(g: _Person, b: _Person) -> Kuta:
    c = _count(b.nak, g.nak, 27)
    good = c % 9 in (0, 2, 4, 6, 8)
    return _k("Dina", "good" if good else "bad", NAKSHATRA_NAMES[g.nak], NAKSHATRA_NAMES[b.nak],
              f"nakshatra count {c}, remainder {c % 9} after dividing by 9")  # fmt: skip


def _lagna_and_seventh(g: _Person, b: _Person) -> Kuta:
    moon_on_lagna = b.sign == g.asc or g.sign == b.asc
    lagna_7th_from_lord = _sign_count(g.seventh_lord_sign, b.asc) == 7 or _sign_count(b.seventh_lord_sign, g.asc) == 7
    present = moon_on_lagna or lagna_7th_from_lord
    if moon_on_lagna:
        basis = "one partner's Moon sign is the other's ascendant"
    elif present:
        basis = "one ascendant is 7th from the other's 7th lord"
    else:
        basis = "combination not present"
    return _k("Lagna and 7th", "good" if present else "absent", g.asc, b.asc, basis)


def compare_kuja(groom_units: float, bride_units: float) -> Kuta:
    g, b = f"{groom_units:g} units", f"{bride_units:g} units"
    if abs(groom_units - bride_units) <= KUJA_CLOSE_UNITS:
        return _k("Kuja Dosha", "good", g, b, "dosha units are equal or close")
    if bride_units > groom_units:
        return _k("Kuja Dosha", "bad", g, b, "bride's chart has more dosha units")
    if groom_units - bride_units < KUJA_GROOM_EXCESS * bride_units:
        return _k("Kuja Dosha", "good", g, b, "groom's units exceed the bride's by less than 25% (passable)")
    return _k("Kuja Dosha", "bad", g, b, "groom's units exceed the bride's by 25% or more")


def _neutralise(kutas: dict[str, Kuta], name: str, needs_good: tuple[str, ...]) -> dict[str, Kuta]:
    """VedAstro HandleExceptions: a bad kuta becomes neutral when the listed kutas are all good."""
    k = kutas[name]
    if k.nature != "bad" or not all(kutas[n].nature == "good" for n in needs_good):
        return kutas
    basis = f"{k.basis}; exception: {', '.join(needs_good)} agree"
    return {**kutas, name: Kuta(k.name, "neutral", k.groom, k.bride, basis, k.about)}


def match(groom_facts: ChartFacts, bride_facts: ChartFacts) -> MatchReport:
    g, b = _person(groom_facts), _person(bride_facts)
    order = (_graha_maitram, _rajju, _nadi, _vasya, _dina, _gana, _mahendra, _stree_deergha, _rasi, _vedha,
             _varna, _yoni, _lagna_and_seventh)  # fmt: skip
    kutas = {k.name: k for k in (fn(g, b) for fn in order)} | {"Kuja Dosha": compare_kuja(g.kuja_units, b.kuja_units)}
    kutas = _neutralise(kutas, "Stree Deergha", ("Rasi", "Graha Maitram"))
    kutas = _neutralise(kutas, "Rajju", ("Graha Maitram", "Rasi", "Dina", "Mahendra"))
    kutas = _neutralise(kutas, "Nadi", ("Rasi", "Rajju"))
    scored = tuple(
        Kuta(
            k.name,
            k.nature,
            k.groom,
            k.bride,
            k.basis,
            k.about,
            POINTS[k.name] if k.nature == "good" else 0,
            POINTS[k.name],
        )  # fmt: skip
        if k.name in POINTS
        else k
        for k in kutas.values()
    )
    points = sum(k.points for k in scored)
    return MatchReport(scored, points, MAX_POINTS, round(points / MAX_POINTS * 100 / 5) * 5, g.kuja_units,
                       b.kuja_units)  # fmt: skip
