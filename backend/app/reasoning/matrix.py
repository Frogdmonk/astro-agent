"""The topic evidence matrix: everything the chart and the lectures say about one life area, side by side.

Chart facts come from `ChartContext` (calculated), teachings from the knowledge base (graded by how directly they
support each factor). Cues such as "exalted" or "lord in a dusthana" are conventions that point at what to weigh,
labelled as such; they are not conclusions, and a planet with cues both ways is reported as a contradiction.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.astrology.adapter import SIGN_LORDS, sign_dignity
from app.astrology.models import SIGN_NAMES
from app.knowledge.factors import FactorKnowledge, FactorQuery, find_for_factor
from app.knowledge.retrieval import KnowledgeIndex
from app.knowledge.teaching import Teaching

from .context import ChartContext, PlanetContext
from .topics import TopicProfile

TEACHINGS_EXACT, TEACHINGS_INDIRECT = 1, 1  # a house or planet teaching repeats across factors, so one is enough
SAYS_CHARS, QUALIFIER_CHARS, EXCERPT_CHARS, MAX_QUALIFIERS = 130, 90, 160, 1
STRONG_DIGNITIES = ("exalted", "own", "moolatrikona")
DUSTHANAS, KENDRA_TRIKONA = (6, 8, 12), (1, 4, 5, 7, 9, 10)


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def lean(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if v not in (None, [], (), "")}


def _teaching_json(t: Teaching, seen: set[str]) -> dict[str, Any]:
    ref = {"id": t.id, "lesson_seq": t.lesson, "at": t.timestamp}
    if t.id in seen:
        return ref | {"repeat_of_above": True}
    seen.add(t.id)
    says = " ".join(s for s in (t.statement, t.interpretation) if s)
    return lean(ref | {"kind": t.kind, "alignment": t.alignment, "says": _clip(says, SAYS_CHARS),
                        "conditions": [_clip(c, QUALIFIER_CHARS) for c in t.conditions[:MAX_QUALIFIERS]],
                        "exceptions": [_clip(c, QUALIFIER_CHARS) for c in t.exceptions[:MAX_QUALIFIERS]],
                        "excerpt": _clip(t.excerpt, EXCERPT_CHARS), "link": t.url})  # fmt: skip


def knowledge_view(found: FactorKnowledge, seen: set[str], show_indirect: bool = True) -> dict[str, Any]:
    """Grade and basis always; teachings only when exact, or indirect ones the caller wants shown once."""
    if found.basis == "exact":
        shown = found.teachings[:TEACHINGS_EXACT]
    else:
        shown = found.teachings[:TEACHINGS_INDIRECT] if show_indirect else ()
    return lean({"quality": found.quality, "basis": found.basis, "weak_only": found.weak_only or None,
                  "teachings": [_teaching_json(t, seen) for t in shown]})  # fmt: skip


def _chain_text(p: PlanetContext) -> str:
    """'Jupiter (h12, exalted) → Moon (h6, below requirement) [cycle]': strength is named only when it falls short."""

    def one(c: Any) -> str:
        notes = [
            f"h{c.house}",
            *([c.dignity] if c.dignity else []),
            *(["below requirement"] if c.strength == "below_requirement" else []),
        ]
        return f"{c.planet} ({', '.join(notes)})"

    return f"{' → '.join(map(one, p.dispositor_chain)) or 'in own sign'} [{p.chain_end}]"


def _planet_row(
    ctx: ChartContext, kb: KnowledgeIndex, topic: TopicProfile, name: str, seen: set[str]
) -> dict[str, Any]:
    p = ctx.planet(name)
    found = find_for_factor(kb, FactorQuery(f"{name}@{p.house}", p.house, name, themes=(topic.name,)))
    return lean({
        "planet": name, "rules_houses": list(p.rules), "house": p.house, "sign": p.sign, "degree": p.degree,
        "nakshatra": p.nakshatra, "dignity": p.dignity, "strength": p.strength, "retrograde": p.retrograde or None,
        "combust": p.combust or None, "functional_nature": p.functional, "aspected_by": list(p.aspected_by),
        "aspects_houses": list(p.aspects_houses), "conjunct": list(p.conjunct), "dispositors": _chain_text(p),
        "exchange_with": p.exchange_with, "significator_of_topic": name in topic.significators or None,
        "d9": lean({"sign": p.d9_sign, "dignity": p.d9_dignity, "vargottama": p.vargottama or None}),
        "knowledge": knowledge_view(found, seen, show_indirect=False),
    })  # fmt: skip


def _house_row(
    ctx: ChartContext, kb: KnowledgeIndex, topic: TopicProfile, number: int, role: str, seen: set[str]
) -> dict[str, Any]:
    h = ctx.house(number)
    lord = ctx.planet(h.lord)
    found = find_for_factor(kb, FactorQuery(f"L{number}@{h.lord_house}", number, themes=(topic.name,)))
    return lean({
        "house": number, "role": role, "sign": h.sign, "occupants": list(h.occupants),
        "aspected_by": list(h.aspected_by),
        "lord": lean({"planet": h.lord, "house": h.lord_house, "sign": lord.sign, "dignity": lord.dignity,
                       "strength": lord.strength}),  # its dispositors are in the planet's own row
        "knowledge": knowledge_view(found, seen, show_indirect=number == topic.house_numbers[0]),
    })  # fmt: skip


def _links(ctx: ChartContext, topic: TopicProfile) -> list[dict[str, str]]:
    houses, links = topic.house_numbers, []
    lords = {n: ctx.house(n).lord for n in houses}

    def add(kind: str, text: str) -> None:
        links.append({"kind": kind, "text": text})

    for n in houses:
        lord = ctx.planet(lords[n])
        others = [m for m in lord.rules if m in houses and m > n]
        for m in others:
            add("shared_lord", f"{lord.name} rules both house {n} and house {m}")
        if lord.house in houses and lord.house != n:
            add("lord_in_topic_house", f"lord of house {n} ({lord.name}) is in house {lord.house}")
        for aspecting in ctx.house(n).aspected_by:
            ruled = [m for m in ctx.planet(aspecting).rules if m in houses and m != n]
            if ruled:
                add("lord_aspect", f"{aspecting}, lord of house {ruled[0]}, aspects house {n}")
    for a, b in ctx.exchanges:
        if {a, b} <= set(lords.values()):
            add("exchange", f"{a} and {b} (lords of topic houses) are in each other's signs")
    return links


def _cues(ctx: ChartContext, topic: TopicProfile, names: list[str]) -> tuple[list[dict], list[dict]]:
    good, bad = [], []
    ruled: dict[str, list[int]] = {}
    for m in topic.house_numbers:
        ruled.setdefault(ctx.house(m).lord, []).append(m)

    def cue(bucket: list[dict], planet: str, text: str) -> None:
        bucket.append({"planet": planet, "text": text, "basis": "convention"})

    for name in names:
        p = ctx.planet(name)
        if p.dignity in STRONG_DIGNITIES:
            cue(good, name, f"{name} is {p.dignity} in {p.sign}")
        if p.dignity == "debilitated":
            cue(bad, name, f"{name} is debilitated in {p.sign}")
        if p.strength == "meets_requirement":
            cue(good, name, f"{name}'s Shadbala meets its requirement")
        if p.strength == "below_requirement":
            cue(bad, name, f"{name}'s Shadbala is below its requirement")
        if p.vargottama:
            cue(good, name, f"{name} is vargottama (same sign in D1 and D9)")
        if p.d9_dignity in STRONG_DIGNITIES:
            cue(good, name, f"{name} is {p.d9_dignity} in D9 ({p.d9_sign})")
        if p.d9_dignity == "debilitated":
            cue(bad, name, f"{name} is debilitated in D9 ({p.d9_sign})")
        if p.combust:
            cue(bad, name, f"{name} is combust")
        for house in (h for h in ruled.get(name, ()) if h not in DUSTHANAS):
            if p.house in KENDRA_TRIKONA:
                cue(good, name, f"{name}, lord of house {house}, is in house {p.house} (kendra or trikona)")
            if p.house in DUSTHANAS:
                cue(bad, name, f"{name}, lord of house {house}, is in house {p.house} (a dusthana)")
        first = p.dispositor_chain[0] if p.dispositor_chain else None
        if first and (first.dignity == "debilitated" or first.strength == "below_requirement"):
            cue(bad, name, f"{name}'s dispositor {first.planet} is {first.dignity or first.strength}")
    return good, bad


def _contradictions(good: list[dict], bad: list[dict]) -> list[str]:
    """Planets with cues in both lists (their texts are in `supporting` and `weakening`): these must be reconciled."""
    return [p for p in dict.fromkeys(c["planet"] for c in good) if any(b["planet"] == p for b in bad)]


def _divisional(ctx: ChartContext, topic: TopicProfile, d: dict[str, Any] | None) -> dict[str, Any] | None:
    if d is None:
        return None
    primary = topic.house_numbers[0]
    asc = SIGN_NAMES.index(d["signs"]["Asc"])
    sign = SIGN_NAMES[(asc + primary - 1) % 12]
    lord, houses = SIGN_LORDS[sign], d["houses_from_asc"]

    def place(planet: str) -> dict[str, Any]:
        s = d["signs"].get(planet)
        return {"sign": s, "house": houses.get(planet), "dignity": sign_dignity(planet, s) if s else None}

    return {"varga": d["varga"], "primary_house": primary, "house_sign": sign, "house_lord": lord,
            "lord_in_varga": place(lord), "occupants": [p for p, h in houses.items() if h == primary],
            "rashi_lord_of_primary_house": ctx.house(primary).lord,
            "significators": {p: place(p) for p in topic.significators}}  # fmt: skip


def _time_sensitivity(precision: str) -> list[str]:
    if precision == "exact":
        return []
    return [
        f"Birth time is {precision}: the ascendant and every house placement may change.",
        "Divisional chart signs (D9, D10 and others) can shift within minutes of birth time.",
        "The Moon's nakshatra and pada, the dasha balance at birth and antardasha dates depend on it.",
    ]


def _planet_names(ctx: ChartContext, topic: TopicProfile) -> list[str]:
    names = [ctx.house(n).lord for n in topic.house_numbers]
    names += [o for n in topic.house_numbers for o in ctx.house(n).occupants]
    return list(dict.fromkeys([*names, *topic.significators]))


def _gaps(rows: list[dict[str, Any]], label: Callable[[dict[str, Any]], str]) -> list[str]:
    """Factors the lectures do not teach exactly: nothing at all, or only the house or planet in general."""
    said = {"unsupported": "the lectures do not teach this",
            "topical": "no lecture teaches this exact placement; only the house or planet on this topic",
            "general": "no lecture teaches this exact placement; only the house or planet in general"}  # fmt: skip
    return [
        f"{label(r)}: {said[basis]}"
        for r in rows
        if (basis := "unsupported" if r["knowledge"]["quality"] == "unsupported" else r["knowledge"]["basis"]) in said
    ]


def build_matrix(ctx: ChartContext, topic: TopicProfile, kb: KnowledgeIndex,
                 divisional: dict[str, Any] | None, time_precision: str = "exact") -> dict[str, Any]:  # fmt: skip
    seen: set[str] = set()
    names = _planet_names(ctx, topic)
    houses = [_house_row(ctx, kb, topic, n, role, seen) for n, role in topic.houses]
    planets = [_planet_row(ctx, kb, topic, n, seen) for n in names]
    good, bad = _cues(ctx, topic, names)
    missing = [f"D{topic.varga} was not calculated for this reading"] if topic.varga and divisional is None else []
    gaps = _gaps(houses, lambda r: f"lord of house {r['house']} in house {r['lord']['house']}")
    gaps += _gaps(planets, lambda r: f"{r['planet']} in house {r['house']}")
    return {
        "topic": topic.name, "ascendant": ctx.ascendant_sign, "houses": houses, "planets": planets,
        "links": _links(ctx, topic), "supporting": good, "weakening": bad,
        "contradictions": _contradictions(good, bad), "divisional": _divisional(ctx, topic, divisional),
        "divisional_note": topic.varga_note or None, "knowledge_gaps": gaps, "missing": missing,
        "time_sensitivity": _time_sensitivity(time_precision),
        "evidence_grades": "strong = exact placement taught by a strongly aligned rule; moderate = exact but partly "
        "aligned or a worked example, or a teaching on the house/planet about this topic; limited = weak alignment "
        "or not about this topic; unsupported = not taught",
    }  # fmt: skip
