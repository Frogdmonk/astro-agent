# Reasoning engine

How the agent turns calculated chart facts and lecture teachings into a reading that belongs to one chart.
Audit and motivation: [REASONING_AUDIT.md](REASONING_AUDIT.md). Measured results: [EVALUATION.md](EVALUATION.md).

## Principle

The toolkit is the source of truth for chart facts. The knowledge base is the source of truth for what the
instructor taught. The reasoning layer (`backend/app/reasoning/`) connects the two **deterministically**; the model
only writes prose from its output, and its chart statements are checked afterwards.

```
birth details ──► ToolkitAdapter ──► ChartFacts ──► ChartContext ──┐
                                                                    ├─► evidence matrix ──► model ──► claim check
lecture pages ──► KnowledgeIndex ──► Teaching + grade per factor ───┘        ▲
                                         dasha / transits ──► timing ────────┘
```

## Layers

| Layer | Module | What it does |
|---|---|---|
| 1. Chart context | `context.py` | Per planet: rules, house, sign, dignity, strength verdict, aspects cast and received, conjunctions, dispositor chain, exchange, D9 sign/dignity, vargottama. Per house: lord, where the lord sits, occupants, aspects. All from calculated values (the toolkit's own aspect signs, relationships and Shadbala). |
| 2. Lordship | `context.py`, `matrix.py` | A house row names its lord *and* where the lord sits; a planet row names the houses it rules *and* the house it occupies. |
| 3. Dispositors | `context.py` | Chain of sign lords until it ends in an own-sign planet, a mutual exchange, or repeats (`chain_end`). |
| 4. Synthesis | `matrix.py`, `topics.py` | Per topic (career, marriage, wealth, education, family, personality, spirituality, health): the houses, significators and divisional chart to examine; `links` between the topic's houses through their lords; convention cues (supporting/weakening) and the planets that have both (`contradictions`). |
| Timing | `timing.py` | Running mahadasha/antardasha/pratyantardasha lords tied to the topic's houses (rules, occupies, aspects, significator), dated windows (antardasha for ≤8 years, mahadasha beyond), slow-planet transit triggers. A link means a period touches the topic; it is never an event date. |
| Knowledge | `knowledge/factors.py`, `knowledge/teaching.py` | Each factor gets teachings graded strong / moderate / limited / unsupported, with rule id, lesson, timestamp, alignment, conditions, exceptions, excerpt. |
| Validation | `validator.py` | After the answer: placement, sign, lordship, dignity, running dasha, dasha years and claimed yogas are compared with the calculations. |

## Evidence grades

* **strong** – an exact placement/yoga taught by a rule whose alignment with the transcript is *strong*.
* **moderate** – exact but only partly aligned, or a worked example (its alignment is not measured, so it is not
  promoted to strong); or a teaching on the factor's house/planet that is about this topic.
* **limited** – only weakly aligned teachings, or a house/planet teaching that is not about this topic.
* **unsupported** – nothing taught. Reported in `knowledge_gaps`, never filled in.

A teaching with weak alignment alone is flagged `weak_only` and cannot raise the grade. The `basis` field says
whether the best match was `exact`, `topical` (house/planet on this topic) or `general`. A lordship factor
(e.g. "lord of 10 in house 6") is `topical` at best: the lectures tag only three lordship placements.

## Tools

`analyze_chart_topic(topic, from_date?, to_date?, include_transits?)` is the entry point for personal questions
about one life area; it replaces separate calls to the chart, divisional, dasha, strength and knowledge tools. All
earlier tools remain. Output is about 3k tokens after compaction (`excerpt` and `link` are kept for the evidence
panel and dropped from the model's copy).

The system prompt (`agent/orchestrator.py`) routes general questions to `search_knowledge`, personal topic
questions to `analyze_chart_topic` once, and tells the model how to treat grades, gaps, conventions, contradictions
and timing.

## Claim validation

`check_claims` flags only contradictions (precision first); an unflagged statement is not thereby verified. It skips
sentences about the lectures or tradition, transits and divisional charts, and houses counted from another point.
Flags reach the user as a warning line on the answer. Known limits: it reads English sentence patterns, so unusual
phrasing is not seen; it does not judge interpretation, only chart facts.

## Extending

* New topic: add a `TopicProfile` in `topics.py` (houses with roles, significators, varga) and a test chart row.
* New factor kind: add a `FactorQuery` field and a rule in `factors._match`, then a test in
  `tests/test_teaching_and_factors.py`.
* New check: add a pattern and `_x` function in `validator.py`, with a passing and a failing sentence in
  `tests/test_claim_validator.py`.

## Limits

* The lectures tag only 3 of 144 lordship placements and miss 30 of 108 planet-in-house combinations; most
  factors of a real chart are therefore graded `limited`/`unsupported`. That is the knowledge base, not the engine.
* Cues such as "lord in a kendra" or "exalted" are general conventions, labelled as such.
* No birth-time rectification, Panchanga, Tajaka or muhurta tools exist; none is simulated.

## `find_chart_knowledge` factors

Besides the placement and yoga matches it always returned, the tool now returns `factors`: the running mahadasha,
antardasha and pratyantardasha lords, and the final dispositor of the ascendant lord, each looked up with the same
graded matcher as the topic matrix (`app/reasoning/chart_factors.py`). A factor the lectures do not teach comes back
with `quality: unsupported` and a sentence in `gaps`, never with a borrowed teaching. Divisional placements and
lordship-by-sign teachings are covered by `analyze_chart_topic` and `get_divisional_chart`, not here.
