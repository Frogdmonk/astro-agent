# ASTROLOGY_KNOWLEDGE_BASE Audit

Audited 2026-12-07. 596 files, 6.8 MB, produced by an earlier extraction pipeline (not by this project). Numbers below come from a deterministic audit script plus manual spot checks against the raw transcripts.

> **Pruned 2026-12-08 (user-approved).** The table below describes the original layout. The folder now holds only the 7 folders the builder reads: `00_EXTRACTED_RAW`, `00_RAW_TRANSCRIPTS`, `00_SOURCE_CATALOG`, `11_ASTROLOGICAL_RULES`, `12_CASE_STUDIES`, `14_AI_AGENT_GUIDANCE` and `15_GLOSSARY` (396 files). Removed (46 entries, 200 files): `01_FOUNDATIONS`, `02_PLANETARY_ANALYSIS`, 39 `09_EMERGENT_*` folders, `13_KNOWLEDGE_GRAPH`, `16_VALIDATION`, `17_VIDEO_DOCUMENTATION`, `18_VECTOR_INGESTION` and `README.md`. Each was empty or a re-rendering of kept data: `concepts.jsonl` (224 records) and the graph (192 nodes, 210 edges) trace back to `00_EXTRACTED_RAW`, `rules.jsonl` equals `all_rules.json`, and the video docs and topic pages repeat the extracted concepts. A rebuild of `knowledge_base/` from the pruned folder is byte-identical to the one built from the full folder (676 of 676 files).

## 1. What is in it

| Layer | Path | Contents | Usable as |
|---|---|---|---|
| Raw transcripts | `00_RAW_TRANSCRIPTS/` | 131 videos x (`.json` with timed segments, `.txt`) | **Ground truth for citations** |
| Catalog | `00_SOURCE_CATALOG/` | `video_index.json` (148 videos, titles, durations, status), CSVs, status table | Video metadata |
| Per-video extraction | `00_EXTRACTED_RAW/` | 111 JSON files: topic, concepts, rules, teaching methodology, examples, KG fragment, conflicts | Richest structured layer |
| Rules | `11_ASTROLOGICAL_RULES/` | `all_rules.json` (82 rules) + per-domain subsets (same rules) | Rule store |
| Concepts | `18_VECTOR_INGESTION/concepts.jsonl` | 224 concept records with source timestamps | Concept store |
| Graph | `13_KNOWLEDGE_GRAPH/` | 192 nodes, 210 edges (+ triples copy in `18_VECTOR_INGESTION/`) | Only after filtering (see 3.4) |
| Case studies | `12_CASE_STUDIES/` | 54 instructor examples with steps and rules applied | Methodology examples |
| Video docs | `17_VIDEO_DOCUMENTATION/` | 148 markdown summaries; 37 say "Manual review required. No content fabricated." | Library UI |
| Agent guidance | `14_AI_AGENT_GUIDANCE/` | 41 conflict/exception notes; a 4-step reasoning framework | Exception index |
| Glossary | `15_GLOSSARY/terminology.md` | Term, Sanskrit/Devanagari, definition | Term normalization |
| Topic folders | `02_`, `09_EMERGENT_*` (43 dirs) | Markdown rendering of concepts by auto-generated topic | Redundant with concepts.jsonl |
| Foundations | `01_FOUNDATIONS/` | 4 files, **all with empty `rules: []`** | Nothing |

## 2. Coverage (verified)

| Count | Value |
|---|---|
| Videos in playlist | 148 |
| Raw transcripts present | 131 (103 Latin script, **28 Devanagari-script English**) |
| Extracted (analyzed) | 111 (91 Latin, 20 Devanagari) |
| Transcript present but **not extracted** | 20: playlist positions 63, 73, 80, 95, 101, 110, 111, 126, 127, 128, 132, 134, 136, 138, 139, 142, 144, 146, 147, 148 |
| No transcript at all | 17 (`manual_review_required`) |

The late, unextracted positions (126-148) include yoga and dasha lessons (e.g. 145 "Vimshottari Mahadasha ... Event Timing"). **Dasha/timing knowledge is therefore thin** even though the toolkit computes dashas fully.

Titles: 77/148 are descriptive (e.g. "Moon in Ninth House"), 71 generic. Playlist position differs from the class number in the title (position 145 is "Classes -137"); the system cites position + title, never the class number alone.

## 3. Defects found (not silently fixed)

1. **Status fields contradict the files.** `video_index.json` says `transcript_status: "error"` for all 148, yet 131 raw transcripts exist and `transcript_status.md` says `acquired`. The loader recomputes status from the files.
2. **Grounding is uneven.** Content-word overlap between each rule and the transcript within +/-90 s of its cited timestamp (Latin transcripts only; Devanagari ones cannot be scored lexically):
   - Rules (82): 30 strong (>=0.6), 28 partial, 24 weak (<0.35); 12 of the weak come from Devanagari videos and are unscored, not failed.
   - Concepts (224): 115 strong, 66 partial, 43 weak.
   - Every rule is labelled `confidence: source_verified` **and** `review_status: pending`; the label is not evidence.
3. **Extrapolated exceptions.** Spot check of video 131 (Devanagari transcript): Harsha Vipreet Rajyoga and its "6th lord in 6th does not form it" exception are stated by the instructor. The Vimal Vipreet Rajyoga **rule** adds "12th lord in 12th: not formed", which the transcript at the cited time does not say (it gives 12th lord in 6th or 8th, afflicted). The video doc for the same video has it right. Conclusion: the rules layer contains some pipeline-made analogies.
4. **Knowledge graph noise.** Edges like `Sun -rules-> Moon`, `Mars -modifies-> Sun`, `Mercury -depends_on-> Sun`; relationship vocabulary is uncontrolled (18 types incl. `is_debilitated_in` vs `debilitated_in`, `not_related_to`); node categories include the typo `Doa`. Planet-to-planet edges (26) are mostly unusable.
5. **Case studies only partly linked.** 29 of 59 `rules_applied` names do not match any `rule_name`.
6. **Empty or redundant layers.** `01_FOUNDATIONS` is empty; the 43 `09_EMERGENT_*` folders are fragmented renderings of the same concepts (`ASTROLOGICAL_YOGA` and `ASTROLOGICAL_YOGAS`, `PLANETARY_INFLUENCE` and `PLANETARY_INFLUENCES`, ...).
7. **Domain labels are coarse.** 47 of 82 rules have domain "Vedic Astrology".
8. **Rules contradicting the toolkit's conventions must be shown as tradition differences.** Example: the instructor's "Rahu and Ketu are always retrograde" (conflict list, seq 030) is a teaching convention; the toolkit reports node motion from the ephemeris (mean node: always retrograde; true node: occasionally direct). The agent reports both and labels the source of each.

## 4. How the system will use it

- **Ground truth = raw transcripts.** Every rule/concept shown to a user carries a link to the video and timestamp, plus the transcript excerpt. Excerpts from Devanagari transcripts are shown in their original script with a deterministic Latin transliteration.
- **Every record gets a computed `grounding` score** (lexical overlap for Latin; for Devanagari, overlap after transliteration). Weak records stay retrievable but are labelled "low source agreement" and cannot be the sole support for a claim.
- **Primary retrieval units:** rules (82), concepts (224), per-video extraction items (teaching methodology, examples, conflicts) and raw transcript chunks (for the long tail and for the 20 unextracted videos). The graph is used only for edges between typed entities whose type pattern makes sense (planet-house, planet-sign, yoga-condition), after normalizing relationship names.
- **Exceptions index:** `14_AI_AGENT_GUIDANCE/conflict_resolution.md` and each rule's `exceptions` are indexed separately so the validator can look up exceptions for any rule it applied.
- **Structured matching to chart data:** rules are tagged (deterministically where possible: planet, house, sign, lordship, yoga names via the glossary and the toolkit's own name tables) so the reasoning engine can select rules that *apply to the computed chart*, e.g. "Jupiter in 3rd" fires only if the chart has Jupiter in the 3rd.
- **Gaps are explicit:** if no rule matches a chart factor, the answer says the source material does not establish a principle for it.
- **Open work:** extract the 20 unextracted transcripts with the same schema (LLM, free tier); the 17 caption-less videos remain unprocessed unless local speech-to-text is approved.
