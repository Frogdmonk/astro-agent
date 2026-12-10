# Reasoning audit: why the agent's readings are generic

Date: 2026-12-09. Scope: tools, orchestrator, retrieval, knowledge base, prompts, tests. Every finding below was
checked against the code or the data, not assumed.

## 1. What the agent does today

1. The model receives a ~60-line system prompt, a context note, and the conversation.
2. It chooses tools. Each tool returns a flat JSON blob; `_compact` caps every list at 10 items and
   evidence text at 450 characters.
3. It writes prose. The only check afterwards is that every "Lesson N" it names was retrieved.

All interpretation (which factors matter, how they combine, what outranks what) happens inside the model, in one
pass, with no structure forcing it to look at more than the placement it was handed.

## 2. Causes of generic answers (ranked by impact)

| # | Finding | Evidence |
|---|---|---|
| 1 | **No synthesis layer.** Tools return facts per planet; nothing relates lordship, occupancy, aspects, dignity, strength, dispositor, D9/D10 and dasha for one question. The model gets 8 separate blobs and answers from the most quotable one. | `tools.py` handlers are one-to-one wrappers of the adapter; no function combines them. |
| 2 | **Aspects, conjunctions, dispositors and exchanges never reach the model.** The toolkit computes `graha_aspects`, `rasi_aspects`, `compound_relationships`, `structural_features.sign_exchanges`, `chara_karakas`, `argala_by_house`, but `ChartFacts` and `summary()` drop all of them. The prompt forbids inventing aspects while giving no source for real ones. | Probe of `adapter.chart()` keys vs `ChartFacts` fields. |
| 3 | **Strength is separate from the placement it qualifies.** `get_planetary_strengths` is a separate call the model must remember to make and then connect by itself. Shadbala is returned as raw virupas, with no judgement of whether it clears its requirement (`ratio_to_requirement` is passed but unused). | `_strengths`, prompt. |
| 4 | **Retrieval ignores the question.** `find_chart_knowledge` selects by chart placement only; "themes only re-rank, never select". A career question on a chart with Moon in 6 returns whatever teachings are tagged Moon@6 (e.g. diet/health), not career teachings. | `retrieval.py::for_chart`. |
| 5 | **Retrieval is keyword-only and the model sees a fraction.** `search_knowledge` is term-frequency over titles/summaries/tags, not text; the 25 chart teachings are cut to 10 by `_compact`, each at 450 chars. | `retrieval.py::search`, `orchestrator._compact`. |
| 6 | **The knowledge base is thin exactly where synthesis needs it.** Only 3 lordship keys exist (`L6@6`, `L8@8`, `L12@12`) of 144 possible; 30 of 108 planet-in-house combinations have no teaching at all; no entry teaches dispositors, exchanges, or aspects-as-rules in tagged form. When nothing matches, the model fills the gap from pretrained astrology. | Counts from `manifest.json`. |
| 7 | **Evidence quality is invisible to the answer.** Grounding (`strong/partial/weak/unscored`) only scales a score that is then dropped before the model sees it (`score` is in `MODEL_DROP_KEYS`); `grounding` is passed but no rule tells the model a weak rule cannot carry a conclusion. Case studies carry steps and conclusions but 54/54 are unscored (`grounding: null`). | `MODEL_DROP_KEYS`, manifest. |
| 8 | **Timing is not tied to the topic.** The dasha tool returns dates and ages, but nothing says which running lords own the houses the question is about, where they sit, or how strong they are. | `_dasha`, `_running`. |
| 9 | **Validation is citation-only.** Chart facts, dasha dates and yoga claims in the prose are never compared with tool output. Today's lordship and age slips were caught by reading, not by code. | `verify_citations` is the only check. |
| 10 | **No routing by topic.** The prompt says "call only what the question needs", so the model alternately under-calls (one placement, generic answer) or over-calls (hits the 8k token limit). | prompt, 413 history. |
| 11 | **Raw lecture transcripts are not searched.** 20 lessons exist only as transcripts and are invisible to `search_knowledge` (`types=TEACHING_TYPES`). | `search` default `types`. |

Things that are **not** causes: the toolkit numbers are correct and reproducible; lordship (`rules_houses`) is now
exact; the profile reaches the model unchanged; temperature is 0.2.

## 3. Knowledge base facts relevant to design

- 664 pages: 82 rules (30 strong, 28 partial, 12 weak, 12 unscored), 198 concepts, 54 case studies, 148 lessons
  (111 extracted, 20 transcript-only, 17 with no transcript).
- Theme tags with strong/partial support: career 59 teaching pages (31 strong), marriage 41 (15 strong),
  wealth 53, education 27.
- Rules carry conditions, exceptions and the original transcript excerpt; concepts carry per-lesson
  definitions, rules, exceptions, "common mistakes" and the transcript at the cited time.
- `exceptions_and_conflicts.md` lists 40 instructor caveats; they are not linked to the rules they qualify.
- Lordship, dispositor and aspect *calculation* needs no knowledge base. The *meaning* of such factors for a topic
  is only partly taught; the engine must label what the instructor taught and what is general convention.

## 4. Design that follows from the findings

A deterministic **reasoning layer** between the toolkit and the model, with the model writing prose from its output.

1. `ChartContext` (finding 2): every planet with lordship, occupancy, dignity, retrograde, combustion, shadbala
   verdict, aspects received and cast, conjunctions, dispositor chain, exchange, D9 sign and D9 dignity.
2. `Topic` profiles (findings 4, 10): career, marriage, wealth, education, family, personality, spirituality, health;
   each names its houses, natural significators, divisional chart, yoga categories and knowledge themes.
3. `analyze_topic` tool (findings 1, 3, 8): returns a typed **evidence matrix** for the topic: for each relevant
   house its lord, occupants, aspects, strengths, dispositor chain; D-chart confirmation; dasha activation (do the
   running lords own, occupy, or aspect the topic houses?); supporting/weakening/contradicting factors; missing data.
4. Topic-aware knowledge (findings 4, 5, 6, 11): retrieval keyed to the topic's factors, with local hybrid
   (BM25 + embedding) search, quality classes (strong/moderate/limited/unsupported) and explicit gaps.
5. Claim validator (finding 9): placement, lordship, dasha-date and yoga claims in the answer are checked against
   the tool results; mismatches are flagged to the user.
6. Prompt (finding 10): one routing rule per question type; the model is told to organise the answer by the matrix.
7. Evaluation set: fixed charts, generic vs personalised questions, scored by code on factual accuracy,
   personalisation, traceability, gap compliance and contradiction handling.

## 5. Constraints carried forward

- Zero cost: local embeddings only; no paid services.
- D2 (Hora): the brief says the toolkit does not support it. Checked: it does (`divisional_chart(birth, 2)` returns
  Cancer/Leo signs), so the finance workflow may report D2 placements as calculated facts. The lectures were not
  found to teach D2 interpretation, so any reading of it is labelled as outside the lecture material.
- The toolkit does not do birth-time rectification or Panchanga here; neither will be simulated.
