# Evaluation: reasoning engine before and after

How to reproduce, what was measured, and what the numbers do and do not show.

## Harness

| Piece | Where | What it does |
|---|---|---|
| Charts | `backend/evals/charts.py` | Three fixed birth charts (Bengaluru 1990, Mumbai 1984, New York 1978), so every run uses identical inputs |
| Cases | `backend/evals/dataset.py` | Questions with the tool or tools each should select, topic, and whether timing is expected |
| Metrics | `backend/evals/metrics.py` | Pure functions, unit-tested in `tests/test_eval_metrics.py` |
| Offline comparison | `backend/evals/offline.py` | Old chart-knowledge lookup against the new topic matrix, no model, no network |
| Live comparison | `backend/evals/live.py` | Real model, `--variant new` or `--variant old`, `--provider groq`/`gemini` |

```
cd backend
PYTHONPATH=. uv run python -m evals.offline
PYTHONPATH=. uv run python -m evals.live --variant new --provider groq --chart bengaluru1990 \
    --cases generic-house,career,career-job-change,marriage,wealth
```

Live results are written to `backend/evals/results/`.

Metrics: factual accuracy (checkable chart claims that match the calculation), hallucination rate (contradicted
claims per checkable claim), personalization (chart-specific placements named), synthesis (distinct chart factors
combined), temporal accuracy (dasha and year claims that match), contradiction handling, gap compliance (no teaching
asserted for a factor the lectures do not cover), traceability (teachings cited with an id and lesson), tool
selection, tokens.

## Offline retrieval (deterministic, reproducible)

Relevance of an item is decided from its own knowledge-base tags: it names the topic's theme or one of the topic's
houses. 3 charts × 8 topics = 24 comparisons.

| | Items shown to the model | Relevant | Share |
|---|---|---|---|
| Before: `find_chart_knowledge(themes=[topic])`, first 10 | 320 | 163 | **51%** |
| After: topic matrix teachings | 194 | 130 | **67%** |

After the review fixes the matrix surfaces exact-placement teachings ahead of merely topical ones, so it shows more
items (194, up from 152) at a lower share (67%, down from 72%). More exact placements are now visible; fewer of the
extra items carry the topic's own tags.

The matrix also reports explicit gaps per topic (typically 5 to 12) and how many factors have an exact placement
teaching. Caveat: the relevance rule uses the same tags the new retriever filters on, so it favours the new
retriever somewhat. Treat it as evidence that irrelevant items fell, not as a measure of answer quality.

## Live run, new pipeline (Groq, Bengaluru 1990 chart)

| Case | Tools called | Factual accuracy | Personalization | Synthesis | Temporal | Hallucination rate | Tokens |
|---|---|---|---|---|---|---|---|
| generic-house | search_knowledge | n/a (no chart claims) | n/a | n/a | n/a | n/a | n/a |
| career | analyze_chart_topic | 1.00 | 0.60 | 0.86 | 1.00 | 0.00 | 10,154 |
| career-job-change | analyze_chart_topic | 1.00 | 1.00 | 0.86 | 1.00 | 0.00 | 9,897 |
| marriage | analyze_chart_topic | 0.91 | 0.80 | 0.86 | n/a | 0.07 | 9,044 |
| wealth | analyze_chart_topic | 0.92 | 1.00 | 0.86 | n/a | 0.07 | 9,822 |

Tool selection was 1.0 on all five: a general question about a house used only knowledge search and asked for no
birth details; each personal question used one tool call.

The validator flagged two claims (an independent review afterwards found more false-positive patterns, all fixed and
regression-tested; see "Review fixes" below):

* marriage: "Jupiter in the 7th house" while the chart has Jupiter in house 10. A real model error, caught and
  shown to the user as a mismatch.
* wealth: a lordship "match" that spanned two markdown table cells and attributed Venus's lordship to the Sun. That
  was a validator false positive. The lordship pattern no longer crosses `|`, a newline or another planet's name
  (`tests/test_claim_validator.py`).

## Live before/after, same model (GLM `zai-org/glm-5.3-flash`, Bengaluru 1990 chart, 4 personal questions)

Groq's free tier ran out before the old variant could run, so this comparison uses GLM, which has no token cap here.
Same chart, same questions (career, job change, marriage, wealth), same model, one run each. Fixture chart only, no
real birth data was sent. Results: `backend/evals/results/*-glm-*.json`.

| Metric (mean of the 4 answers) | Old pipeline | New pipeline |
|---|---|---|
| Factual accuracy (checkable claims that match) | 1.00 | 1.00 |
| Hallucination rate | 0.00 | 0.00 |
| Personalization | 0.90 | 0.95 |
| Synthesis (distinct chart factors combined) | **0.64** | **0.96** |
| Temporal accuracy | 1.00 | 1.00 |
| Contradiction handling, gap compliance | not measurable (the old tools return no contradictions or gaps) | 1.00, 1.00 |
| Tool calls per question | 5, 8, 5, 3 | 1, 1, 1, 1 |
| Tokens per answer | 40,452 | 13,603 |

What this shows: with a capable model the old pipeline was already factually accurate here, so accuracy and
hallucination did not separate them. The new pipeline's measurable gains are in synthesis (more distinct chart
factors combined per answer), far fewer tool calls and about a third of the tokens, and it is the only one that
reports contradictions and knowledge gaps. The earlier Groq run (above) showed the validator catching real model
errors with a smaller model, which this GLM run did not produce.

## Limits of this evaluation

* Five live cases on one chart (four scored in the before/after), one model per comparison, one run each. The Groq
  new-pipeline run and the GLM before/after used different models, so they are not mixed in one table. Model output varies between runs.
* Offline relevance is tag-based and favours the new retriever.
* Metrics check claims the validator can parse. It is precision-first and skips lecture-style and divisional
  sentences, so factual accuracy is an upper bound on correctness.
* Nothing here evaluates whether an interpretation is right astrologically, which cannot be tested objectively. The
  harness checks that stated chart facts are correct, that teachings are real and cited, and that gaps are admitted.
* Semantic embeddings (`BAAI/bge-small-en-v1.5` via fastembed, local) are now installed and active, but the
  offline comparison above was not changed by them; it exercises the topic matrix, which does not use search ranking.

## Review fixes (2026-12-09)

An independent code review of the new modules found 12 issues, each reproduced with a probe. Fixed with tests:
a failing calculation lost the whole answer (claim check re-called the failing toolkit); partner statements, current-sky
and future phrasing ("Saturn is currently in Aries"), "Saturn aspects Mars in Capricorn", "Mars aspects exalted
Jupiter", "Raja Yoga" family names, past-tense dasha mentions, forecast windows inside a dasha and "rules the 3rd house
from the Moon" were all flagged as contradictions without being so; an exact placement teaching could rank below a
topical one; out-of-range topic dates raised or returned empty answers; a corrupt embedding cache crashed startup.
The claim check now also runs when the model only searched the lectures. Tool results for every topic on all three
evaluation charts, with transits, fit under the 14,000-character tool limit (largest 13.7k).
Not changed: manifest paths are read without a containment check (the manifest is generated locally, so this is
hardening only), and a few mypy-style typing nits (mypy is not installed here).
