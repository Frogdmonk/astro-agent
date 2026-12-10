"""Hybrid retrieval: passages from raw transcripts, BM25 over full text, optional embeddings, boosts, dedupe."""

import math
from pathlib import Path

from app.knowledge.hybrid import HybridSearch
from app.knowledge.passages import load_passages
from app.knowledge.ranking import BM25, query_entities, tokenize

from .kbfixture import build, entry

LESSON_TEMPLATE = """---
type: "lesson"
lesson_seq: 63
video_id: "WVBT3N_TbPI"
title: "Vedic Astrology Classes - 62 Sixth House"
url: "{url}"
status: "transcript_only"
houses: [6]
---

# Lesson 63

## Transcript (YouTube auto-captions, unedited)

**[00:00:09]({url}&t=9s)** the sixth house is about service and enemies and daily work

**[00:00:58]({url}&t=58s)** rahu is comfortable in the sixth house and defeats enemies
"""

LESSON = LESSON_TEMPLATE.format(url="https://www.youtube.com/watch?v=WVBT3N_TbPI")
CONCEPTS = {"profession": "career", "job": "career", "career": "career", "marriage": "marriage", "spouse": "marriage"}


class FakeEmbedder:
    """Maps words to a concept axis, so 'profession' and 'career' land together without sharing a word."""

    name = "fake"

    def embed(self, texts):
        axes = sorted(set(CONCEPTS.values()))
        out = []
        for t in texts:
            v = [0.0] * len(axes)
            for w in tokenize(t):
                if w in CONCEPTS:
                    v[axes.index(CONCEPTS[w])] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out


def test_passages_are_the_timestamped_paragraphs_of_a_transcript(tmp_path):
    (tmp_path / "lessons").mkdir()
    (tmp_path / "lessons" / "063-WVBT3N_TbPI.md").write_text(LESSON, encoding="utf-8")
    first, second = load_passages(tmp_path)
    assert (first.lesson_seq, first.timestamp, first.analysed) == (63, "00:00:09", False)
    assert first.url.endswith("&t=9s") and "daily work" in first.text and second.timestamp == "00:00:58"


def test_bm25_prefers_the_rarer_matching_term():
    docs = [tokenize(t) for t in ("saturn in the tenth house", "the house of marriage", "the house of the house")]
    scores = BM25(docs).scores(tokenize("saturn house"))
    assert scores[0] > scores[1] and scores[0] > scores[2]


def test_query_entities_reads_planets_houses_and_themes():
    e = query_entities("What does Saturn in the seventh house mean for my marriage and 10th house career?")
    assert e.planets == {"Saturn"} and e.houses == {7, 10} and {"marriage", "career"} <= e.themes


def hybrid(tmp_path, entries, embedder=None):
    kb = build(tmp_path, entries)
    return HybridSearch.build(kb, embedder), kb


def test_keyword_only_search_ranks_by_full_text_not_just_the_title(tmp_path):
    h, _ = hybrid(
        tmp_path,
        [
            entry("rule", "R-1", "Saturn in 10", "strong", [10], ["Saturn"]),
            entry("rule", "R-2", "Venus in 4", "strong", [4], ["Venus"]),
        ],
    )
    assert h.search("Saturn", 3)[0].doc_type == "rule" and h.search("Saturn", 3)[0].title == "Saturn in 10"


def test_embeddings_find_a_teaching_that_shares_no_word_with_the_query(tmp_path):
    entries = [
        entry("rule", "R-1", "Profession and status", "strong", [10], [], []),
        entry("rule", "R-2", "Gemstones", "strong", [], [], []),
    ]
    keyword, _ = hybrid(tmp_path / "a", entries)
    semantic, _ = hybrid(tmp_path / "b", entries, FakeEmbedder())
    assert [e.title for e in keyword.search("career prospects", 3)] == []
    assert semantic.search("career prospects", 3)[0].title == "Profession and status"


def test_metadata_named_in_the_query_boosts_matching_teachings(tmp_path):
    entries = [
        entry("rule", "R-1", "General teaching", "strong", [3], ["Mars"]),
        entry("rule", "R-2", "General teaching", "strong", [7], ["Saturn"], ["marriage"]),
    ]
    h, _ = hybrid(tmp_path, entries)
    assert h.search("general teaching about Saturn in the seventh house", 2)[0].path.endswith("R-2.md")


def test_a_weakly_aligned_teaching_ranks_below_an_equal_strong_one(tmp_path):
    entries = [
        entry("rule", "R-1", "Venus teaching", "weak", [7], ["Venus"], lesson=1),
        entry("rule", "R-2", "Venus teaching two", "strong", [7], ["Venus"], lesson=2),
    ]
    h, _ = hybrid(tmp_path, entries)
    assert [e.grounding for e in h.search("Venus teaching", 2)] == ["strong", "weak"]


def test_transcript_passages_are_returned_with_their_own_citation_and_kind(tmp_path):
    kb = build(tmp_path, [entry("rule", "R-1", "Unrelated gemstone rule", "strong", [], [], [])])
    (tmp_path / "lessons").mkdir()
    (tmp_path / "lessons" / "063-WVBT3N_TbPI.md").write_text(LESSON, encoding="utf-8")
    top = HybridSearch.build(kb, None).search("rahu sixth house enemies", 3)[0]
    assert top.doc_type == "transcript_passage" and top.sources[0]["lesson_seq"] == 63
    assert top.sources[0]["timestamp"] == "00:00:58" and "Lesson 63 at 00:00:58" in top.citation()
    assert "auto-caption" in " ".join(top.reasons)


def test_near_duplicate_results_are_collapsed(tmp_path):
    entries = [
        entry("rule", "R-1", "Same title", "strong", [7], ["Venus"], lesson=1),
        entry("case_study", "C-1", "Same title", None, [7], ["Venus"], lesson=1),
    ]
    h, _ = hybrid(tmp_path, entries)
    assert len(h.search("same title", 5)) == 1


def test_nothing_matches_means_nothing_returned(tmp_path):
    h, _ = hybrid(tmp_path, [entry("rule", "R-1", "Saturn in 10", "strong", [10], ["Saturn"])])
    assert h.search("zzzz qqqq", 3) == []


def test_vectors_are_cached_so_the_model_is_not_run_twice(tmp_path):
    calls = []

    class Counting(FakeEmbedder):
        def embed(self, texts):
            calls.append(len(texts))
            return super().embed(texts)

    kb = build(tmp_path, [entry("rule", "R-1", "Profession", "strong", [10], [], ["career"])])
    HybridSearch.build(kb, Counting(), cache_dir=tmp_path / "cache")
    HybridSearch.build(kb, Counting(), cache_dir=tmp_path / "cache")
    assert len(calls) == 1 and Path(tmp_path / "cache").exists()


def test_an_exact_title_match_is_not_buried_by_a_weaker_alignment_weight(tmp_path):
    entries = [
        entry("rule", "R-1", "Mangal Dosh", "weak", [8], ["Mars"], ["marriage"], lesson=1),
        entry("rule", "R-2", "Mars general remarks", "strong", [8], ["Mars"], ["marriage"], lesson=2),
        entry("rule", "R-3", "Mars in houses", "strong", [3], ["Mars"], [], lesson=3),
    ]
    h, _ = hybrid(tmp_path, entries)
    assert h.search("Mangal Dosh Mars", 3)[0].title == "Mangal Dosh"


def test_ordinals_in_words_and_digits_are_the_same_token():
    assert tokenize("the seventh house") == tokenize("the 7th house") == ["h7", "house"]
    assert tokenize("10th") == tokenize("tenth") == ["h10"]


def test_a_teaching_matching_both_the_planet_and_house_named_beats_one_matching_only_the_house(tmp_path):
    entries = [
        entry("rule", "R-1", "Jupiter in the 7th house", "strong", [7], ["Jupiter"], lesson=1),
        entry("rule", "R-2", "Saturn in the 7th house", "strong", [7], ["Saturn"], lesson=2),
        entry("rule", "R-3", "Seventh house overview", "strong", [7], [], lesson=3),
    ]
    h, _ = hybrid(tmp_path, entries)
    assert h.search("Saturn in the seventh house", 3)[0].title == "Saturn in the 7th house"


def test_a_corrupt_embedding_cache_is_recomputed_not_fatal(tmp_path):
    from app.knowledge.semantic import embed_cached

    class Fixed:
        name = "fixed"

        def embed(self, texts):
            return [[1.0, 0.0] for _ in texts]

    vectors = embed_cached(Fixed(), ["a"], tmp_path)
    (cache,) = tmp_path.glob("*.json")
    cache.write_text("[[1.0", encoding="utf-8")  # a write killed half way
    assert embed_cached(Fixed(), ["a"], tmp_path) == vectors
    assert embed_cached(Fixed(), ["a"], tmp_path) == vectors  # and the file was repaired
