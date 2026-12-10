"""Code-scored answer metrics. None of them uses a model's own confidence or judges fluency or length."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.agent.orchestrator import verify_citations
from app.astrology.models import ChartFacts
from app.reasoning.validator import ORDINALS, DashaRecord, check_claims, checkable_claims

FACTOR_PATTERNS = {
    "lordship": r"\b(lord of|rules|ruler|lordship)\b",
    "dignity": r"\b(exalted|debilitated|own[- ]sign|moolatrikona|dignity)\b",
    "strength": r"\b(shadbala|strength|strong|weak)\b",
    "aspect": r"\b(aspect|aspects|aspected|drishti)\b",
    "dispositor": r"\b(dispositor|disposited)\b",
    "divisional": r"\b(navamsa|navamsha|d9|d10|dasamsa|dashamsha|divisional|vargottama)\b",
    "dasha": r"\b(mahadasha|antardasha|pratyantardasha|dasha)\b",
}
CONTRAST = re.compile(
    r"\b(however|but|although|while|yet|conflict|weaken|tension|despite|mixed|on the other hand)\b", re.I
)
GAP_ACKNOWLEDGED = re.compile(
    r"(do(?:es)? not (?:cover|teach|discuss|address)|no lecture|not covered|knowledge gap|lectures? (?:do|does) not)",
    re.I,
)


@dataclass(frozen=True)
class Scores:
    factual_accuracy: float | None  # share of checkable chart statements that agree with the calculation
    personalization: float  # share of this chart's own anchors the answer names
    synthesis: float  # share of factor categories (lordship, dignity, strength, ...) the answer weighs
    temporal: float | None  # running dasha named and no dasha statement contradicted (time questions only)
    contradiction_handling: float | None  # contradictory planets named with a contrast (when any exist)
    gap_compliance: float | None  # a stated knowledge gap is acknowledged as a gap (when any exist)
    traceability: float | None  # share of cited lessons that a tool returned
    hallucination_rate: float  # contradicted chart statements + unretrieved citations per checked claim and citation
    tokens: int
    mismatches: int


def house_pattern(n: int) -> str:
    return rf"(?:\b{n}(?:st|nd|rd|th)\b|\bhouse {n}\b|\b{ORDINALS[n - 1]}\b)"


def chart_anchors(facts: ChartFacts, primary_house: int, running_mahadasha: str | None) -> dict[str, str]:
    """What an answer about THIS chart should mention: its ascendant, the primary house's lord and where it sits."""
    lord, lord_house = facts.house_lords[primary_house]
    anchors = {"ascendant": rf"\b{facts.ascendant_sign}\b", "primary house lord": rf"\b{lord}\b",
               "lord's house": house_pattern(lord_house),
               "lord's sign": rf"\b{facts.planets[lord].sign}\b"}  # fmt: skip
    if running_mahadasha:
        anchors["running mahadasha"] = (
            rf"\b{running_mahadasha}\b[^.\n]{{0,20}}(?:mahadasha|dasha)|(?:mahadasha|dasha)[^.\n]{{0,20}}\b{running_mahadasha}\b"
        )
    return anchors


def personalization(answer: str, anchors: dict[str, str]) -> float:
    return sum(bool(re.search(rx, answer, re.I)) for rx in anchors.values()) / len(anchors)


def synthesis(answer: str) -> float:
    return sum(bool(re.search(rx, answer, re.I)) for rx in FACTOR_PATTERNS.values()) / len(FACTOR_PATTERNS)


def contradiction_handling(answer: str, contradictory: list[str]) -> float | None:
    if not contradictory:
        return None
    named = [p for p in contradictory if re.search(rf"\b{p}\b", answer)]
    return 1.0 if named and CONTRAST.search(answer) else 0.0


def gap_compliance(answer: str, gaps: list[str]) -> float | None:
    return None if not gaps else float(bool(GAP_ACKNOWLEDGED.search(answer)))


def score_answer(answer: str, facts: ChartFacts, dasha: DashaRecord, lessons_seen: set[int], anchors: dict[str, str],
                 matrix: dict[str, Any] | None, usage: dict[str, int], time_question: bool) -> Scores:  # fmt: skip
    issues = check_claims(answer, facts, dasha)
    checked = checkable_claims(answer)
    cites = verify_citations(answer, lessons_seen)
    n_cites = len(cites["verified"]) + len(cites["unverified"])
    dasha_issues = [i for i in issues if i.kind in ("running_dasha", "dasha_dates")]
    running = dasha.running.get("mahadasha")
    temporal = None
    if time_question:
        named = bool(running and re.search(rf"\b{running}\b", answer))
        temporal = float(named and not dasha_issues)
    return Scores(
        factual_accuracy=None if checked == 0 else max(0.0, 1 - len(issues) / checked),
        personalization=personalization(answer, anchors), synthesis=synthesis(answer), temporal=temporal,
        contradiction_handling=contradiction_handling(answer, (matrix or {}).get("contradictions", [])),
        gap_compliance=gap_compliance(answer, (matrix or {}).get("knowledge_gaps", [])),
        traceability=None if n_cites == 0 else len(cites["verified"]) / n_cites,
        hallucination_rate=(len(issues) + len(cites["unverified"])) / max(1, checked + n_cites),
        tokens=usage.get("total_tokens", 0), mismatches=len(issues),
    )  # fmt: skip
