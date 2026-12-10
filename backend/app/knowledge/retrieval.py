"""Connect computed chart facts to the generated knowledge base.

Matching is structural, not semantic: a rule is selected for a chart because the chart contains the exact
placement, yoga or nakshatra the rule is tagged with. Each piece of evidence says why it was selected, and
chart factors with no matching teaching are reported as gaps instead of being filled by the model.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.astrology.models import ChartFacts

from .build.entities import yoga_key

GROUNDING_WEIGHT = {"strong": 1.0, "partial": 0.8, "unscored_devanagari": 0.7, "weak": 0.4}
TEACHING_TYPES = ("rule", "concept", "case_study")
MAX_TEXT_CHARS = 1800


@dataclass(frozen=True)
class Evidence:
    path: str
    doc_type: str
    title: str
    reasons: tuple[str, ...]
    grounding: str | None
    sources: tuple[dict[str, Any], ...]
    text: str
    score: float

    def citation(self) -> str:
        s = self.sources[0] if self.sources else {}
        return f"Lesson {s.get('lesson_seq')} at {s.get('timestamp')} ({s.get('url')})" if s else self.path


@dataclass
class ChartKnowledge:
    evidence: list[Evidence]
    gaps: list[str]
    matched_keys: list[str] = field(default_factory=list)


_TOOLKIT_VARIANT = re.compile(r"(?i)[_\s-]+(?:base|\d+)$")


def match_key(yoga_name: str) -> str:
    """Looser yoga key for matching toolkit names ('Gaja-Kesari') to lecture names ('Gaj Kesari Yoga').

    Toolkit variant suffixes ('Vipareeta_Raaja_base', 'daridra_08') name one formulation of a yoga family, so
    they are dropped: the lecture teaching about the family is what applies.
    """
    name = _TOOLKIT_VARIANT.sub("", yoga_name)
    return yoga_key(name if re.search(r"(?i)yog|dosh", name) else f"{name} yoga").replace("a", "")


def _body(text: str) -> str:
    """Page text without front matter, trimmed for an LLM context."""
    if text.startswith("---\n"):
        text = text.split("\n---\n", 1)[-1]
    return text.strip()[:MAX_TEXT_CHARS]


class KnowledgeIndex:
    def __init__(self, kb_dir: Path, entries: list[dict[str, Any]]) -> None:
        self.hybrid: Any = None  # a HybridSearch once attached by `load`; search() falls back to keywords without it
        self.kb_dir = kb_dir
        self.entries = [e for e in entries if e["type"] in (*TEACHING_TYPES, "lesson")]
        self._df = Counter(w for e in self.entries for w in set(self._words(e)))

    @classmethod
    def load(cls, kb_dir: Path, embedding_model: str | None = None) -> KnowledgeIndex:
        """Load the manifest and attach hybrid search (full text, raw transcript passages and, when the local
        embedding model can be loaded, semantic similarity). Without a model it still ranks by full-text BM25."""
        from .hybrid import HybridSearch
        from .semantic import try_default_embedder

        manifest = kb_dir / "manifest.json"
        if not manifest.exists():
            raise FileNotFoundError(f"{manifest} missing: run `python -m app.knowledge.build` first")
        index = cls(kb_dir, json.loads(manifest.read_text(encoding="utf-8")))
        index.hybrid = HybridSearch.build(index, try_default_embedder(embedding_model), kb_dir / "_meta" / "embeddings")
        return index

    def _evidence(self, entry: dict[str, Any], reasons: list[str], score: float) -> Evidence:
        text = (self.kb_dir / entry["path"]).read_text(encoding="utf-8")
        body = entry["summary"] if entry["type"] == "lesson" else _body(text)
        weight = GROUNDING_WEIGHT.get(entry.get("grounding") or "", 0.6)
        return Evidence(entry["path"], entry["type"], entry["title"], tuple(reasons), entry.get("grounding"),
                        tuple(entry.get("sources") or ()), body, round(score * weight, 3))  # fmt: skip

    def for_chart(self, facts: ChartFacts, themes: tuple[str, ...] = (), limit: int = 25) -> ChartKnowledge:
        reasons: dict[str, list[str]] = {}
        scores: Counter[str] = Counter()
        by_path = {e["path"]: e for e in self.entries}

        def hit(entry: dict[str, Any], why: str, points: float) -> None:
            reasons.setdefault(entry["path"], []).append(why)
            scores[entry["path"]] += points

        keys, yoga_keys = facts.kb_keys(), {match_key(y.name): y.name for y in facts.yogas_met}
        moon_nak = facts.planets["Moon"].nakshatra
        taught_yogas: set[str] = set()
        for e in self.entries:
            for p in set(e["placements"]) & keys:
                hit(e, f"chart has {_describe(p)}", 3)
            for y in {match_key(y) for y in e["yogas"]} & yoga_keys.keys():
                taught_yogas.add(y)
                hit(e, f"toolkit detects {yoga_keys[y]} (conditions met)", 2.5)
            if moon_nak and moon_nak in e["nakshatras"]:
                hit(e, f"Moon is in {moon_nak} nakshatra", 1.5)
            for th in set(themes) & set(e["themes"]):
                if scores[e["path"]]:  # themes only re-rank chart-relevant items; they never select alone
                    hit(e, f"relevant to {th}", 0.5)
        ranked = sorted(scores, key=lambda p: (-scores[p], p))
        teaching = [p for p in ranked if by_path[p]["type"] in TEACHING_TYPES][:limit]
        lessons = [p for p in ranked if by_path[p]["type"] == "lesson"][: max(5, limit // 5)]
        evidence = [self._evidence(by_path[p], reasons[p], scores[p]) for p in teaching + lessons]
        covered = {p for e in self.entries if e["path"] in scores for p in e["placements"]}
        gaps = [f"The source material does not establish a principle for {_describe(k)}."
                for k in sorted(keys - covered, key=_sort_key)]  # fmt: skip
        gaps += [f"The toolkit detects {yoga_keys[y]} (conditions met), but the source material does not discuss it."
                 for y in sorted(yoga_keys.keys() - taught_yogas)]  # fmt: skip
        return ChartKnowledge(evidence, gaps, sorted(keys & covered, key=_sort_key))

    @staticmethod
    def _words(entry: dict[str, Any]) -> list[str]:
        text = " ".join([entry["title"], entry.get("summary") or "", *entry["planets"], *entry["signs"],
                         *entry["yogas"], *entry["themes"], *map(str, entry["houses"])])  # fmt: skip
        return re.findall(r"[a-z0-9]{2,}", text.lower())

    def search(self, query: str, limit: int = 8, types: tuple[str, ...] = TEACHING_TYPES) -> list[Evidence]:
        """Search for general questions that need no chart (e.g. 'meaning of the fifth house'): hybrid ranking over
        teachings and transcript passages when attached, otherwise keyword scoring of titles, summaries and tags."""
        if self.hybrid is not None:
            return self.hybrid.search(
                query, limit, (*types, "transcript_passage") if types == TEACHING_TYPES else types
            )
        terms = set(re.findall(r"[a-z0-9]{2,}", query.lower()))
        n = len(self.entries)
        scored = []
        for e in self.entries:
            if e["type"] not in types:
                continue
            words = Counter(self._words(e))
            s = sum(words[t] * (1 + n / (1 + self._df[t])) ** 0.5 for t in terms if t in words)
            if s:
                scored.append((s, e))
        scored.sort(key=lambda x: (-x[0], x[1]["path"]))
        return [self._evidence(e, [f"matches query terms: {', '.join(sorted(terms & set(self._words(e))))}"], s)
                for s, e in scored[:limit]]  # fmt: skip


def _describe(key: str) -> str:
    who, house = key.split("@")
    return f"the lord of house {who[1:]} in house {house}" if who.startswith("L") else f"{who} in house {house}"


def _sort_key(key: str) -> tuple[int, str, int]:
    who, house = key.split("@")
    return (1 if who.startswith("L") else 0, who, int(house))
