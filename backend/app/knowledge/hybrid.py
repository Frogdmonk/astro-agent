"""Hybrid retrieval over extracted teachings and raw transcript passages.

BM25 over the full text, optional embedding similarity, rank fusion, then boosts for the planets, houses and themes
the query names and a weight for how well each teaching was aligned with its transcript. Near-duplicates collapse.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from .passages import Passage, load_passages
from .ranking import BM25, Entities, query_entities, tokenize
from .retrieval import GROUNDING_WEIGHT, TEACHING_TYPES, Evidence, KnowledgeIndex
from .semantic import Embedder, cosine, embed_cached
from .teaching import load_teaching

PASSAGE = "transcript_passage"
SEARCH_TYPES = (*TEACHING_TYPES, PASSAGE)
MIN_COSINE = 0.3  # below this an embedding "match" is noise
ENTITY_BOOST = 0.25  # per named planet, house or theme the document is tagged with, capped at 2x
MAX_BOOST = 2.0
BOTH_BONUS = 0.5  # a page tagged with the planet AND the house the query names is the placement asked about
ANALYSED_PASSAGE_WEIGHT, ONLY_SOURCE_PASSAGE_WEIGHT = 0.7, 0.85  # raw captions rank below extracted rules
UNSCORED_WEIGHT = 0.6
ALIGNMENT_FLOOR = 0.6  # a weakly aligned rule is down-weighted, not buried: weight = floor + (1 - floor) * alignment
KEYWORD_SHARE = 0.5  # of the fused score when embeddings are available; all of it otherwise
TITLE_REPEATS, SUMMARY_REPEATS = 3, 2  # a title or summary match says more than one word inside a long body
MAX_PASSAGE_CHARS = 700


@dataclass(frozen=True)
class _Doc:
    kind: str
    text: str
    planets: frozenset[str]
    houses: frozenset[int]
    themes: frozenset[str]
    weight: float
    dedupe: tuple[str | int, ...]
    entry: dict | None = None
    passage: Passage | None = None
    tokens: tuple[str, ...] = ()  # what BM25 scores: title and summary repeated, then the body


def _teaching_text(kb: KnowledgeIndex, entry: dict) -> tuple[str, tuple[str, ...]]:
    """The text to embed, and the weighted tokens to score by keywords."""
    t = load_teaching(kb.kb_dir, entry)
    summary = entry.get("summary") or ""
    body = " ".join([t.statement, t.interpretation, *t.conditions, *t.exceptions])
    tokens = (*tokenize(t.title) * TITLE_REPEATS, *tokenize(summary) * SUMMARY_REPEATS, *tokenize(body))
    return " ".join([t.title, summary, body]), tokens


class HybridSearch:
    def __init__(self, kb: KnowledgeIndex, docs: list[_Doc], embedder: Embedder | None,
                 vectors: list[list[float]] | None) -> None:  # fmt: skip
        self.kb, self.docs, self.embedder, self.vectors = kb, docs, embedder, vectors
        self.bm25 = BM25([list(d.tokens) for d in docs])

    @classmethod
    def build(cls, kb: KnowledgeIndex, embedder: Embedder | None = None, cache_dir: Path | None = None) -> HybridSearch:
        docs = []
        for e in (e for e in kb.entries if e["type"] in TEACHING_TYPES):
            text, tokens = _teaching_text(kb, e)
            docs.append(
                _Doc(
                    e["type"],
                    text,
                    frozenset(e["planets"]),
                    frozenset(e["houses"]),
                    frozenset(e["themes"]),
                    GROUNDING_WEIGHT.get(e.get("grounding") or "", UNSCORED_WEIGHT),
                    (e["title"].lower(), (e["sources"] or [{}])[0].get("lesson_seq", 0)),
                    e,
                    None,
                    tokens,
                )
            )
        for p in load_passages(kb.kb_dir):
            weight = ANALYSED_PASSAGE_WEIGHT if p.analysed else ONLY_SOURCE_PASSAGE_WEIGHT
            docs.append(
                _Doc(
                    PASSAGE,
                    p.text,
                    p.planets,
                    p.houses,
                    p.themes,
                    weight,
                    (p.lesson_seq, p.timestamp),
                    None,
                    p,
                    tuple(tokenize(p.text)),
                )
            )
        vectors = embed_cached(embedder, [d.text for d in docs], cache_dir) if embedder and docs else None
        return cls(kb, docs, embedder, vectors)

    def _boost(self, doc: _Doc, ents: Entities) -> tuple[float, list[str]]:
        named = [f"names {p}" for p in sorted(doc.planets & ents.planets)]
        named += [f"names house {h}" for h in sorted(doc.houses & ents.houses)]
        named += [f"on theme {t}" for t in sorted(doc.themes & ents.themes)]
        both = BOTH_BONUS if doc.planets & ents.planets and doc.houses & ents.houses else 0.0
        return min(MAX_BOOST, 1 + ENTITY_BOOST * len(named) + both), named

    def _fused(self, query: str) -> tuple[dict[int, float], set[int], dict[int, float]]:
        """Score per document: keyword (BM25, scaled to its best) and similarity, mixed. Also which documents matched
        by keyword and each one's cosine, for the reasons."""
        raw = self.bm25.scores(tokenize(query))
        top = max(raw, default=0.0)
        keyword = {i: s / top for i, s in enumerate(raw) if s > 0}
        cosines: dict[int, float] = {}
        if self.embedder and self.vectors:
            (q,) = self.embedder.embed([query])
            cosines = {i: c for i, v in enumerate(self.vectors) if (c := cosine(q, v)) >= MIN_COSINE}
        share = KEYWORD_SHARE if cosines else 1.0
        fused = {
            i: share * keyword.get(i, 0.0) + (1 - share) * cosines.get(i, 0.0) for i in keyword.keys() | cosines.keys()
        }
        return fused, set(keyword), cosines

    def search(self, query: str, limit: int = 8, types: tuple[str, ...] = SEARCH_TYPES) -> list[Evidence]:
        fused, keyword_hits, cosines = self._fused(query)
        ents = query_entities(query)
        scored: list[tuple[float, int, list[str]]] = []
        for i, base in fused.items():
            doc = self.docs[i]
            if doc.kind not in types:
                continue
            boost, named = self._boost(doc, ents)
            why = (["keyword match"] if i in keyword_hits else []) + (
                [f"semantic match ({cosines[i]:.2f})"] if i in cosines else []) + named  # fmt: skip
            scored.append((base * boost * doc.weight, i, why))
        scored.sort(key=lambda s: (-s[0], s[1]))
        seen: set[tuple[str | int, ...]] = set()
        out: list[Evidence] = []
        for score, i, why in scored:
            doc = self.docs[i]
            if doc.dedupe in seen:
                continue
            seen.add(doc.dedupe)
            out.append(self._evidence(doc, why, score))
            if len(out) == limit:
                break
        return out

    def _evidence(self, doc: _Doc, reasons: list[str], score: float) -> Evidence:
        if doc.entry is not None:
            return replace(self.kb._evidence(doc.entry, reasons, score), score=round(score, 4))
        p = doc.passage
        source = {"video_id": p.video_id, "lesson_seq": p.lesson_seq, "timestamp": p.timestamp, "url": p.url}
        note = "raw auto-caption passage (unedited, may contain caption errors)"
        return Evidence(f"lessons#{p.lesson_seq}@{p.timestamp}", PASSAGE, f"{p.title} ({p.timestamp})",
                        (note, *reasons), None, (source,), p.text[:MAX_PASSAGE_CHARS], round(score, 4))  # fmt: skip
