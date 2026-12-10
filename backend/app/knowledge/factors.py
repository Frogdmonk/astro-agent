"""Knowledge for one chart factor, graded by how directly the lectures support it.

Strong:      an exact placement or yoga taught by a rule whose alignment with the transcript is strong.
Moderate:    exact but only partly aligned or a worked example (its alignment is not measured), or a teaching on
             the factor's house/planet that is about the topic asked.
Limited:     only weakly aligned teachings, or a house/planet teaching that is not about the topic.
Unsupported: nothing taught. A weak teaching alone is flagged `weak_only` and never raises the grade.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from .retrieval import GROUNDING_WEIGHT, TEACHING_TYPES, KnowledgeIndex, match_key
from .teaching import Teaching, load_teaching

Quality = Literal["strong", "moderate", "limited", "unsupported"]
GRADE = {"strong": 3, "moderate": 2, "limited": 1}
MAX_TEACHINGS = 3


@dataclass(frozen=True)
class FactorQuery:
    placement: str | None = None  # knowledge-base key: 'Saturn@10', 'L9@10'
    house: int | None = None
    planet: str | None = None
    yoga: str | None = None
    themes: tuple[str, ...] = ()


@dataclass(frozen=True)
class FactorKnowledge:
    quality: Quality
    teachings: tuple[Teaching, ...]
    weak_only: bool
    basis: Literal["exact", "topical", "general", "none"] = "none"  # how directly the best teaching matches


def _grade(entry: dict[str, Any], match: str) -> Quality:
    grounding = entry.get("grounding")
    if match == "exact":
        if grounding == "strong":
            return "strong"
        return "limited" if grounding == "weak" else "moderate"
    if match == "topical" and grounding in ("strong", "partial"):
        return "moderate"
    return "limited"


def _match(entry: dict[str, Any], q: FactorQuery) -> str | None:
    if q.placement and q.placement in entry["placements"]:
        return "exact"
    if q.yoga and match_key(q.yoga) in {match_key(y) for y in entry["yogas"]}:
        return "exact"
    on_topic = bool(set(q.themes) & set(entry["themes"]))
    if q.planet and q.planet in entry["planets"] and on_topic:
        return "topical"
    if q.house is None or q.house not in entry["houses"]:
        return None
    if q.planet and entry["planets"] and q.planet not in entry["planets"]:
        return None  # a teaching about another planet in this house says nothing about this planet
    return "topical" if on_topic else "general"


def find_for_factor(index: KnowledgeIndex, q: FactorQuery) -> FactorKnowledge:
    hits = []
    for e in index.entries:
        if e["type"] not in TEACHING_TYPES or (match := _match(e, q)) is None:
            continue
        hits.append((GRADE[_grade(e, match)], GROUNDING_WEIGHT.get(e.get("grounding") or "", 0.6), match, e))
    if not hits:
        return FactorKnowledge("unsupported", (), False)
    hits.sort(key=lambda h: (-h[0], h[2] != "exact", -h[1], h[3]["path"]))  # exact beats topical at a tie
    quality = next(k for k, v in GRADE.items() if v == hits[0][0])
    teachings = tuple(load_teaching(index.kb_dir, h[3]) for h in hits[:MAX_TEACHINGS])
    return FactorKnowledge(quality, teachings, all(h[3].get("grounding") == "weak" for h in hits), hits[0][2])
