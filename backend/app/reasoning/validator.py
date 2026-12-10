"""Check an answer's statements about the chart against the calculated values.

Precision first: only a statement that contradicts a calculation is flagged (a wrong house, sign, lordship, running
dasha, dasha date or undetected yoga). A statement that is not flagged has not been verified. Sentences about what
the lectures or tradition say are about teachings, not about this chart, and are skipped.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from app.astrology.models import GRAHAS, SIGN_NAMES, ChartFacts
from app.knowledge.retrieval import match_key

ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth",
            "eleventh", "twelfth")  # fmt: skip
NUM = rf"(?:\d{{1,2}}(?:st|nd|rd|th)?|{'|'.join(ORDINALS)})"
PLANET = "|".join(GRAHAS)
SIGN = "|".join(SIGN_NAMES)
LEVELS = {"maha": "mahadasha", "antar": "antardasha", "pratyantar": "pratyantardasha"}
YOGA_NAME_SIMILARITY = 0.75
SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
CITATION = re.compile(r"\(?\bLessons?\s+\d+[^)\n]*\)?", re.I)
TEACHING_CUES = re.compile(
    r"\b(lectures?|lessons?|instructor|teacher|taught|teach(?:es|ing)?|examples?|traditional"
    r"(?:ly)?|generally|typically|classical|according to|usually|in general)\b",
    re.I,
)
FUTURE_OR_PAST = re.compile(r"\b(next|upcoming|follow(?:s|ing)?|after|will|later|begins?|starts?|previous|past|"
                            r"earlier|before|were|was|until|ended|preceded|prior|former|formerly)\b", re.I)  # fmt: skip
CURRENT = re.compile(r"\b(currently|current|now|running|presently|at present|today)\b", re.I)
NEGATION = re.compile(r"\b(not|no|never|absent|without|lacks?|isn't|doesn't|don't|n't)\b", re.I)
CHART_CLAIM = re.compile(
    r"\b(your|you|this chart|the chart|natal)\b|\b(has|have|shows?|contains?|forms?|present)\b", re.I
)

PLACEMENT = re.compile(
    rf"\b(?P<p>{PLANET})\b(?:,[^,.;]{{0,60}},)?\s+(?:(?:is|are|was)\s+)?(?:(?:placed|situated|located|positioned)\s+)?"
    rf"(?:in|sits\s+in|sitting\s+in|occupies|occupying|falls\s+in)\s+(?:the\s+)?(?P<n>{NUM})\s+house"
    r"(?!\s+(?:from|counted|reckoned))", re.I)  # fmt: skip
SIGN_LINK = r"(?:is|are|was|sits|sitting|placed|situated|posited|located|positioned|exalted|debilitated|retrograde)"
SIGN_CLAIM = re.compile(rf"\b(?P<p>{PLANET})\b\s+(?:{SIGN_LINK}\s+){{0,2}}in\s+(?P<s>{SIGN})\b")
SKY_CUE = re.compile(r"\b(currently|now|today|presently|at present|will|tomorrow|next|this year)\b", re.I)
PARTNER_CUE = re.compile(
    r"\b(?:his|her|hers)\b(?!\s+own\b)|\b(partner'?s?|spouse'?s?|husband|wife|bride|groom|boyfriend|girlfriend)\b", re.I
)
TRANSIT_CUE = re.compile(r"\b(transit(?:s|ing|ed)?|gochar)\b", re.I)
DIVISIONAL_CUE = re.compile(r"\b(D\d+|navamsha|navamsa|dashamsha|varga|divisional)\b", re.I)
NUM_LIST = rf"{NUM}(?:\s*(?:,|and|&)\s*(?:the\s+)?{NUM})*"
LORDSHIP = re.compile(
    rf"\b(?P<p>{PLANET})\b(?:(?!\b(?:{PLANET})\b)[^.;:|\n]){{0,40}}?"
    rf"\b(?:rules?|lord of|lords|lordship of|ruler of|owns)\s+(?:the\s+)?"
    rf"(?P<nums>{NUM_LIST})\b(?!\s+(?:houses?\s+)?(?:from|counted|reckoned))(?:\s+houses?)?", re.I)  # fmt: skip
LORD_IS = re.compile(rf"\blord of (?:the\s+)?(?P<n>{NUM})\s+house\s+(?:is|being)\s+(?P<p>{PLANET})\b", re.I)
DASHA_A = re.compile(rf"\b(?P<lord>{PLANET})\s+(?P<lvl>maha|antar|pratyantar)\s?dasha\b", re.I)
DASHA_B = re.compile(rf"\b(?P<lvl>maha|antar|pratyantar)\s?dasha\s+(?:of\s+)?(?P<lord>{PLANET})\b", re.I)
YEAR_RANGE = re.compile(
    r"(?<!\bduring\s)(?<!\bin\s)(?<!\bover\s)(?<!\bwithin\s)\b(?P<a>(?:19|20|21)\d{2})\s*(?:to|until|till|through|-|–|—)\s*(?P<b>(?:19|20|21)\d{2})\b",
    re.I,
)
YEAR_EDGE = re.compile(
    r"\b(?:until|till|ends?|ending|begins?|began|starting|starts?)\s+(?:in\s+)?(?P<y>(?:19|20|21)\d{2})\b", re.I
)
YOGA = re.compile(r"\b(?P<name>(?:[A-Z][\w'-]+\s){1,3}Yoga)\b")


@dataclass(frozen=True)
class ClaimIssue:
    kind: str  # placement | sign | lordship | running_dasha | dasha_dates | yoga
    claim: str
    expected: str
    sentence: str


@dataclass(frozen=True)
class DashaRecord:
    """What the dasha tools calculated: the running lord per level, and the boundary years of each period."""

    running: dict[str, str] = field(default_factory=dict)
    years: dict[tuple[str, str], frozenset[int]] = field(default_factory=dict)

    @classmethod
    def from_results(cls, results: Iterable[tuple[str, dict[str, Any]]]) -> DashaRecord:
        running: dict[str, str] = {}
        years: dict[tuple[str, str], set[int]] = {}

        def add(level: str, period: dict[str, Any]) -> None:
            bucket = years.setdefault((level, period["lord"]), set())
            bucket |= {int(period[k][:4]) for k in ("start", "end") if period.get(k)}

        def walk(periods: list[dict[str, Any]], depth: int) -> None:
            for p in periods:
                add(tuple(LEVELS.values())[min(depth, 2)], p)
                walk(p.get("children") or [], depth + 1)

        for name, result in results:
            timing = result.get("timing") if name == "analyze_chart_topic" else result
            if not timing:
                continue
            chain = timing.get("running") or []
            running |= {c.get("level") or tuple(LEVELS.values())[i]: c["lord"] for i, c in enumerate(chain)}
            walk(timing.get("periods") or [], 0)
            for w in timing.get("windows") or []:
                if w.get("antardasha"):
                    add("antardasha", {"lord": w["antardasha"], "start": w["start"], "end": w["end"]})
        return cls(running, {k: frozenset(v) for k, v in years.items()})


def _not_natal(s: str) -> bool:
    """Statements about another chart or about the sky now: a divisional chart has its own houses, a transit is where
    a planet is today, and a partner's planets are not the user's."""
    return bool(DIVISIONAL_CUE.search(s) or TRANSIT_CUE.search(s) or SKY_CUE.search(s) or PARTNER_CUE.search(s))


def _number(token: str) -> int:
    token = token.lower()
    return ORDINALS.index(token) + 1 if token in ORDINALS else int(re.sub(r"\D", "", token))


def _placement(s: str, facts: ChartFacts) -> list[ClaimIssue]:
    if _not_natal(s):
        return []
    found = []
    for m in PLACEMENT.finditer(s):
        planet = m["p"].capitalize()
        actual = facts.planets[planet].house
        if _number(m["n"]) != actual:
            found.append(ClaimIssue("placement", m[0], f"{planet} is in house {actual}", s))
    return found


def _sign(s: str, facts: ChartFacts) -> list[ClaimIssue]:
    if _not_natal(s):
        return []
    return [ClaimIssue("sign", m[0], f"{m['p']} is in {facts.planets[m['p']].sign}", s)
            for m in SIGN_CLAIM.finditer(s) if facts.planets[m["p"]].sign != m["s"]]  # fmt: skip


def _lordship(s: str, facts: ChartFacts) -> list[ClaimIssue]:
    if DIVISIONAL_CUE.search(s):
        return []
    ruled = {p: [h for h, (lord, _) in facts.house_lords.items() if lord == p] for p in GRAHAS}
    pairs = [
        (m["p"].capitalize(), [_number(n) for n in re.findall(NUM, m["nums"], re.I)], m[0])
        for m in LORDSHIP.finditer(s)
    ]
    pairs += [(m["p"].capitalize(), [_number(m["n"])], m[0]) for m in LORD_IS.finditer(s)]
    return [ClaimIssue("lordship", claim, f"{p} rules houses {ruled[p] or 'none'}", s)
            for p, houses, claim in pairs if p in ruled and ruled[p] and not set(houses) <= set(ruled[p])]  # fmt: skip


DIGNITY_WORDS = {"exalted": "exalted", "debilitated": "debilitated", "moolatrikona": "moolatrikona", "own": "own"}
DIGNITY = re.compile(
    rf"\b(?P<p>{PLANET})\b(?:,[^,.;]{{0,60}},)?(?:\s+in\s+(?:{SIGN})\b)?"
    r"(?:\s+(?:is|are|being|remains|stays|appears)|\s*[,:(–—-])?\s*(?:(?:also|strongly|very|well)\s+)?"
    r"\b(?P<d>exalted|debilitated|moolatrikona|(?:in\s+)?(?:his\s+|her\s+|its\s+)?own[- ]sign)", re.I)  # fmt: skip


def _dignity(s: str, facts: ChartFacts) -> list[ClaimIssue]:
    if NEGATION.search(s) or _not_natal(s):
        return []
    found = []
    for m in DIGNITY.finditer(s):
        planet, word = m["p"].capitalize(), m["d"].lower()
        claimed = "own" if "own" in word else word
        actual = facts.planets[planet].dignity
        agrees = actual == claimed or (claimed == "own" and actual == "moolatrikona")
        if not agrees:
            found.append(
                ClaimIssue(
                    "dignity", m[0], f"{planet} has dignity {actual or 'none'} in {facts.planets[planet].sign}", s
                )
            )
    return found


def _dasha_mentions(s: str) -> list[tuple[str, str, str]]:
    return [(LEVELS[m["lvl"].lower()], m["lord"].capitalize(), m[0]) for rx in (DASHA_A, DASHA_B)
            for m in rx.finditer(s)]  # fmt: skip


def _running_dasha(s: str, dasha: DashaRecord) -> list[ClaimIssue]:
    if not CURRENT.search(s) or FUTURE_OR_PAST.search(s):
        return []
    return [ClaimIssue("running_dasha", claim, f"the running {level} is {dasha.running[level]}", s)
            for level, lord, claim in _dasha_mentions(s)
            if level in dasha.running and dasha.running[level] != lord]  # fmt: skip


def _boundary_years(s: str) -> set[int]:
    return {int(y) for m in YEAR_RANGE.finditer(s) for y in (m["a"], m["b"])} | {
        int(m["y"]) for m in YEAR_EDGE.finditer(s)}  # fmt: skip


def _dasha_dates(s: str, dasha: DashaRecord) -> list[ClaimIssue]:
    mentions = _dasha_mentions(s)
    if len({(lvl, lord) for lvl, lord, _ in mentions}) != 1:
        return []  # with several periods in one sentence the years cannot be attributed
    level, lord, claim = mentions[0]
    known = dasha.years.get((level, lord))
    wrong = sorted(_boundary_years(s) - known) if known else []
    return [ClaimIssue("dasha_dates", claim, f"{lord} {level} boundaries fall in {sorted(known)}", s)] if wrong else []


def _yoga(s: str, facts: ChartFacts) -> list[ClaimIssue]:
    if NEGATION.search(s) or not CHART_CLAIM.search(s):
        return []
    detected = [match_key(y.name) for y in facts.yogas_met]
    found = []
    for m in YOGA.finditer(s):
        key = match_key(m["name"])
        family = key.removesuffix("yog")  # 'Raja Yoga' names a family the toolkit detects as several variants
        if not any(len(family) > 1 and family in d for d in detected) and not any(
            SequenceMatcher(None, key, d).ratio() >= YOGA_NAME_SIMILARITY for d in detected
        ):
            found.append(ClaimIssue("yoga", m["name"], "not detected in this chart by the toolkit", s))
    return found


def checkable_claims(answer: str) -> int:
    """How many statements the checks above can verify: the denominator for a factual-accuracy rate."""
    count = 0
    for raw in SENTENCES.split(answer):
        s = raw.strip(" *-|#>")
        if not s or TEACHING_CUES.search(CITATION.sub("", s)):
            continue
        if not _not_natal(s):
            count += sum(len(rx.findall(s)) for rx in (PLACEMENT, SIGN_CLAIM, LORDSHIP, LORD_IS, DIGNITY))
        count += len(_dasha_mentions(s)) if CURRENT.search(s) else 0
    return count


def check_claims(answer: str, facts: ChartFacts | None, dasha: DashaRecord | None) -> list[ClaimIssue]:
    """Contradictions between the answer and the calculated chart and dashas; empty when nothing is contradicted."""
    if facts is None:
        return []
    issues: list[ClaimIssue] = []
    for raw in SENTENCES.split(answer):
        s = raw.strip(" *-|#>")
        if not s or TEACHING_CUES.search(CITATION.sub("", s)):
            continue
        issues += _placement(s, facts) + _sign(s, facts) + _lordship(s, facts) + _dignity(s, facts) + _yoga(s, facts)
        if dasha:
            issues += _running_dasha(s, dasha) + _dasha_dates(s, dasha)
    return list(dict.fromkeys(issues))
