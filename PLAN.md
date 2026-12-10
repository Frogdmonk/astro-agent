# PLAN

Source of truth for scope: `claude.md` (master spec) + ZERO-COST DEVELOPMENT POLICY (budget INR 0). Where they conflict, the zero-cost policy wins (see Decisions).

## Status

**Phase 1 complete. Toolkit, knowledge base, agent orchestrator and a local chat test console work end to end against live Groq and Gemini (2026-12-08).** No persistence yet: profiles and chats live only in the browser page. By the user's choice (2026-12-08) testing stays on localhost first and Neon comes later. The Next.js frontend (Phase 6) has not started; the console is a single test page served by the backend.

## Completed

- [x] Cloned toolkit to `third_party/vedic-astrology-toolkit`, pinned at `93dc5897e667e485a1cfb73c990cc86d481d7f61` (`third_party/TOOLKIT_COMMIT`).
- [x] Toolkit inspected: license, API, input/output schema, limits. 225/225 toolkit tests pass on Python 3.12.16. `chart()` executed on the book example.
- [x] Pruned the vendored toolkit to the modules we use (14.0 MB to 243 KB), documented in `third_party/vedic-astrology-toolkit/MODIFICATIONS.md`; behaviour verified identical on 7 entry points.
- [x] Audited `ASTROLOGY_KNOWLEDGE_BASE/` (596 files): 131 local transcripts, 111 extracted, 82 rules, 224 concepts; defects and usage plan in `docs/KNOWLEDGE_BASE_AUDIT.md`. Transcripts are already local, so YouTube fetching is only needed for re-sync.
- [x] **Source folder pruned (2026-12-08, user-approved).** `ASTROLOGY_KNOWLEDGE_BASE/` now holds only the 7 folders the builder reads (396 files, 4.7 MB). Removed: 46 entries, 200 files, 587 KB (`01_FOUNDATIONS`, `02_PLANETARY_ANALYSIS`, 39 `09_EMERGENT_*`, `13_KNOWLEDGE_GRAPH`, `16_VALIDATION`, `17_VIDEO_DOCUMENTATION`, `18_VECTOR_INGESTION`, `README.md`). Each was empty or a re-rendering of kept data (concepts 224/224, graph edges 210/210 and nodes 192/192 trace to `00_EXTRACTED_RAW`; `rules.jsonl` equals `all_rules.json`). A rebuild from the pruned folder is byte-identical to the live `knowledge_base/` (676/676 files), checked before and after the delete. The 7 kept folders still hold a few unread files (per-domain rule subsets, two CSVs, `transcript_status.md`, `reasoning_framework.md`, the `.txt` transcripts); they were left whole on purpose. Deleting the rest too would stop `knowledge_base/` from being rebuilt, and the 131 timestamped transcripts would then live only inside `knowledge_base/lessons/`.
- [x] Built the agent-facing markdown knowledge base `knowledge_base/` (676 files) from `ASTROLOGY_KNOWLEDGE_BASE/` with `cd backend && uv run python -m app.knowledge.build`: 148 lesson pages (full timestamped transcripts), 82 rules (with transcript excerpt + source-agreement level + audit notes), 198 concepts, 54 worked examples, topic pages (9 planets, 12 houses, 12 signs, 27 nakshatras, 14 yogas/doshas, 21 themes), 87 placement pages, exceptions page, glossary, status page, `manifest.json`. Deterministic, idempotent, never links lessons that have no transcript. 24 tests pass, ruff clean.
- [x] **Toolkit connected to the knowledge base (2026-12-08).** `backend/app/astrology/` (typed `BirthDetails` with DST-gap/ambiguity checks; `ToolkitAdapter` is the only toolkit importer, with timeout, caching and error mapping; `ChartFacts`), `backend/app/knowledge/retrieval.py` (structural chart-to-KB matching: placements like `Moon@6`/`L9@10`, toolkit-detected yogas, Moon nakshatra; every item carries its reason and lesson citation; uncovered placements and yogas are returned as explicit gaps), `backend/app/agent/tools.py` (8-tool registry with OpenAI-style schemas usable by Groq and Gemini; birth data only from session context; argument validation, call limit, cache, per-call log). Golden chart (Example 118) matches the book: Leo 10°47', Moon Capricorn 24°10' Dhanishtha pada 1.
- [x] **VedAstro gaps ported (2026-12-08).** The `vedastro` package is a remote-API client, so nothing was installed. From VedAstro's public C# source (MIT, commit `4d14da8`) we ported Kuja Dosha units (`backend/app/astrology/kuja.py`) and Kuta matching (`matching.py`): 14 kutas plus exceptions and scoring. Inputs come from our toolkit; provenance, the 8 deviations (3 are VedAstro bug fixes) and the licence are in `backend/app/astrology/VEDASTRO_PORT.md`. The Yoni table came from 27 public VedAstro lookups that contained only nakshatra names. New agent tools: `get_kuja_dosha` (attaches the lecture's Mangal Dosh teaching) and `match_compatibility` (partner profile and bride/groom roles come from the session, never the model).
- [x] **Agent + local chat console (2026-12-08).** Run from `backend/`: `uv run uvicorn app.api.main:create_app --factory --host 127.0.0.1 --port 8000`, then open http://127.0.0.1:8000.
  - `app/llm/provider.py`: a single OpenAI-compatible client for Groq and Gemini. It falls back to the next model only when one is unavailable, maps errors to typed kinds, and echoes back Gemini's thought signatures.
  - `app/agent/orchestrator.py`: the model picks the tools; the registry validates and runs them; tools outside the allowed set are refused; at most 6 rounds. It streams real stage, tool, answer and error events. Results sent to the model are compacted. Free-tier waits are visible and bounded. Every "Lesson N" in an answer is checked against the evidence actually retrieved.
  - `app/api/main.py`: FastAPI routes `/`, `/api/health` and `/api/chat` (NDJSON), plus a rate limit and a usage meter. Gemini requests carrying birth or partner data are rejected unless `GEMINI_RECEIVES_PERSONAL_DATA=true` (see Decisions).
  - `app/static/index.html`: the chat page (vanilla JS; the model's markdown is escaped before rendering), with birth and partner forms, the provider switch, live stages, an evidence panel and the citation check.
  - Live smoke test: Groq answered a general question (Lesson 20 citation verified) and a chart question (Leo ascendant, Mercury Mahadasha 2026–2043, both from tools); Gemini answered a general question. After the 2026-12-08 policy change Gemini also ran the chart and compatibility tools on a birth and partner profile (ascendant Leo 10°47' in Makha pada 4; 17/36 kuta points, matching the toolkit).
- [x] **Birthplace map picker (2026-12-08, user request).** A "Pick on map…" button beside the latitude/longitude fields of the birth and partner forms opens a dialog with a Leaflet map (`backend/app/static/map-picker.js`; Leaflet 1.9.4 is vendored in `backend/app/static/vendor/leaflet/`, BSD-2-Clause, provenance in its README). The user clicks the map, drags the pin, or searches a place name, and the page fills latitude, longitude and time zone, plus the place label only for a searched result. A note under the fields says what was set and whether the time zone changed; editing those fields by hand hides it. The time zone comes from the new `POST /api/timezone` (`backend/app/geo/`, offline `timezonefinder`), which answers `null` over open water, so a zone is never guessed. Keyboard: arrow keys pan, Enter drops the pin at the centre. Tiles and search go from the browser straight to OpenStreetMap (see Decisions).
- [x] **Answers anchored to the selected profile (2026-12-09, user report: the agent was not answering about the person shown at the top).** Checked with a stubbed `/api/chat`: adding, switching and the follow-up send the right person's details. Two defects fixed: (1) editing a profile's birth data kept the earlier answers, written from the old data, in the conversation; the page now resets the conversation when the active person's birth data, the partner or the role changes. (2) The prompt let the model lean on lecture worked examples (other people's charts) and still pointed to a sidebar that no longer exists; the model is now told that "my/me/this chart" means the selected profile, to start from `calculate_kundli`, and never to present a lecture example's planets as the user's. Live check as a test profile: "Analyse my career" computed the chart (Taurus 9°38') and built the answer from those placements. (3) User screenshot (born 2004-02-26): the tool data was right but the model wrote "your entire childhood and teenage years fall inside the Venus Mahadasha" (it ends at age 10) and mislabelled house lordships (it said Venus rules the 2nd and 9th; the chart gives the 4th and 9th). Fixed in the tools, not just the prompt: dasha periods and the running chain now carry `age_at_start`/`age_at_end` (negative = already running at birth, the balance at birth) and the result has `age_now`; the chart summary has `rules_houses` (planet to the houses it rules); the prompt says to read ages and lordship from those fields and that placement is not lordship. Re-run of the same question: ages 0-10.4 / 10.4-16.4 / 16.4-20 and every lordship and placement statement matched the toolkit. Tests: 182 passed. Remaining risk: the model can still misread tool output in other ways; claim-level validation (Pending) is the systematic fix.
- [x] Playlist discovered: 148 videos, 19.36 h. Transcript availability probed for all 148: 131 have auto-caption tracks, 17 disabled. Seed manifest in `data/manifest/playlist_snapshot.json`.
- [x] Neon free-plan limits and pgvector availability researched (web summary, unconfirmed in console).
- [x] Groq capabilities researched (docs stale; model must be validated live).
- [x] Docs: `docs/RESEARCH.md`, `docs/ARCHITECTURE.md`, `docs/KNOWLEDGE_INGESTION.md`, `docs/TOOLKIT_INTEGRATION.md`, `docs/COSTS.md`.

## Blocked (needs the user)

- [ ] `neon login` (browser) then approval to run `neon init` with `--services postgres` only. **Deferred by the user (2026-12-08): test on localhost first, Neon later. Do not prompt for it until they raise it.**
- [ ] Rotate the Groq and Gemini keys: they were pasted into chat on 2026-12-08. They are now in the gitignored `backend/.env`.
- [ ] Approve audio download + local Whisper for the 17 caption-less videos (Phase 4).
- [ ] Product name (cannot reuse the toolkit's trade names).

## Pending (next)

- [ ] Add `check_birth_time_sensitivity` (toolkit `analysis.sensitivity`) to the tool registry.
- [ ] Make `get_kuja_dosha` also return Mars's own house and sign and whether that house is a dosha house, so the model does not have to infer it from the contributing planets.
- [ ] Still not computed anywhere: Sade Sati phases with dates, Kala Sarpa yoga, Gochara vedha (VedAstro's code for these is server-only). Can be derived from toolkit ephemeris if wanted; would be our own implementation, labelled as such.
- [ ] Persistence for a second (partner) profile and the bride/groom role choice, feeding `ToolContext.partner`/`user_role`.
- [ ] Warn, without rejecting, when a birth form's time zone and its coordinates disagree (for example a hand-typed zone that does not match the pin). `TimezoneLookup` makes the check cheap, but a mismatch can be legitimate near borders or where a place's zone has changed, so it must not block the chart. Today the page only reports what the map changed.
- [ ] Claim-level evidence validation. Today only lesson numbers are checked against retrieved evidence; calculated values quoted in an answer are not yet cross-checked against tool output.
- [ ] Conversation summaries and token budgeting for long chats. History is currently capped at 30 messages and re-sent each turn.
- [ ] Local embeddings (sentence-transformers) for semantic KB search alongside the current keyword search.
- [ ] Phase 2: FastAPI app, settings validation, health checks, SQLAlchemy models + Alembic, `.env.example`, frontend skeleton. Can start against a **local Postgres** if Neon login is delayed, then switch `DATABASE_URL`.
- [ ] Phase 4-8 per spec.

## Decisions

See the decisions table in `docs/ARCHITECTURE.md` (D1-D8), plus:

- **Gemini and personal data (user decision 2026-12-07, revised 2026-12-08).** On 2026-12-07 the user kept Gemini to public data, because its free tier may use prompts to improve Google's products. On 2026-12-08 they said "it's okay to send it", so birth and partner details may now go to Gemini. This is an opt-in setting, `GEMINI_RECEIVES_PERSONAL_DATA`: `false` in code, `true` in the user's local `backend/.env`. When true, Gemini is offered all 10 tools (it accepts every schema; checked live) and the page sends birth and partner details to it. When false, Gemini only gets `search_knowledge`, the server answers a Gemini request carrying birth or partner details with 400, and the page says how to turn the setting on. `/api/health` reports `providers.<name>.personal_data` and the page follows it. The accepted trade-off is that Google may use those prompts. Groq always receives them. Public playlist text (extracting the 20 unanalysed lessons, Devanagari-to-English normalization) can go to Gemini in either mode.
- **Map and place search (D8; user request 2026-12-08).** Free services only: Leaflet vendored (no CDN script), OpenStreetMap tiles and the public Nominatim search, both called from the browser. Nothing is requested from OSM until the dialog is opened. What leaves the machine is the map area on screen (tile requests: when the dialog opens with a pin taken from the form, that area includes the birthplace) and the text typed into the search box; the dialog's fine print names both. Birth date and time are never sent. The time zone is looked up on our server from local data, so the coordinates themselves go to no third party. The OSM and Nominatim policies allow light interactive use only, so search runs on Enter or the button (no search-as-you-type), one request at a time, with a visible message on a 429. A deployed product needs its own tile source and a local GeoNames file or self-hosted Nominatim (`docs/COSTS.md`).
- **17 caption-less videos:** confirmed absent from `ASTROLOGY_KNOWLEDGE_BASE` too; reported as not ingested, nothing fabricated. Whisper not used.
- **Knowledge base is generated, not hand-edited.** Known extraction defects are shown as audit notes beside the original text (`AUDIT_NOTES` in `build.py`), never silently fixed.
- **Neon init deviation:** `postgres` only, no `neon deploy` yet (zero-cost items 8, 9, 10).
- **VedAstro Python (`vedastro` 1.23.34, MIT) evaluated 2026-12-08, not adopted.** The wheel is 85 kB and contains no calculation code. All 682 `Calculate.*` methods POST birth time + coordinates to `https://vedastro.zaishi.net/api/Calculate`. Free tier is 5 requests/min (one call per value, so a single chart question needs dozens), and premium is paid. Importing it runs `pip install --upgrade vedastro` automatically. It would send user birth data to a third party whose terms we have not reviewed, and claude.md §15 treats birth data as sensitive. The real engine is VedAstro's C# repo; porting specific calculations from it remains an option.
- Transcript status is reported as 4 separate counts; nothing is called "processed" until a stage finishes.

## Known issues / risks

- All 131 captions are auto-generated; 27 tagged `hi` (sampled one: English in Devanagari), 4 `de`, 1 `pt` (probably mis-tagged; unverified).
- Toolkit Python has no named Sade Sati verdict (natal-vs-transit houses, gochara from Moon and aspects *are* provided; earlier note saying otherwise was wrong).
- Of the golden chart's 8 toolkit-detected yogas, only Budha-Aaditya and Vipareeta Raja are taught in the lectures; the other 6 are reported as gaps. Many placements (e.g. Jupiter in 12, lord of 1 in 7) likewise have no lecture teaching. This is a coverage limit of the source, surfaced, not filled.
- AGPL obligations apply to the combined work; the attribution notice must appear in the UI About screen.
- Groq free tier on `gpt-oss-120b`: 8,000 tokens/min (measured). Multi-tool chart questions hit it and wait 2–25 s; see `docs/COSTS.md`.
- Gemini can answer a general question without citing any lesson (seen for "What is Navamsha used for?"). The page shows "no citations" rather than hiding it, but the answer may be the model's general knowledge. Claim-level validation (Pending) should catch this.
- `gemini-2.5-flash` is closed to new API users; the defaults moved to `gemini-3.5-flash`/`-lite`.
- Gemini's free tier ended one live run with a 429 after about six or seven requests in roughly a minute. The error body was not captured and a retry later succeeded, so the real limit is unknown. The agent waits only when the provider sends a `retry-after` of 30 s or less; otherwise it stops and says the limit was reached.
- `get_kuja_dosha` returns only the planets that contribute units (in the test chart Saturn in house 8 = 67.5 and Sun in house 7 = 40, total 107.5), not Mars's own house and sign, so a model has to infer where Mars sits. The two providers worded the Mangal Dosh answer differently: Gemini said "No" without mentioning the 107.5 units, while Groq cited Lesson 76 and called the units unrelated. A proposed fix is under Pending.
- The test page overflows the viewport by about 14 px (the header is taller than the layout assumes). Left alone because the Next.js frontend will replace this page.
- The map picker relies on public OpenStreetMap services, which allow light use only and need the internet. With the network down the dialog says the tiles or the search are unavailable, and the coordinates can still be typed. Their policies want an identifying Referer, which `http://127.0.0.1:8000/` is not: fine for local testing, to fix before deployment (`docs/COSTS.md`).

## Test results

| Date | Suite | Result |
|---|---|---|
| 2026-12-07 | Toolkit `unittest` (Python 3.12.16, pyswisseph 2.10.3.2) | 225 passed, 0 failed |
| 2026-12-07 | Transcript availability probe (148 videos) | 131 listed, 17 `TranscriptsDisabled` |
| 2026-12-08 | Backend `pytest` (KB builder, astrology adapter, tools, retrieval) | 44 passed; ruff check + format clean |
| 2026-12-08 | Backend `pytest` after VedAstro port (Kuja golden value 107.5 hand-checked; Rasi simplification proven over 144 sign pairs) | 68 passed; ruff check + format clean |
| 2026-12-08 | Backend `pytest` with orchestrator (fake model), provider (mock HTTP) and API (TestClient) tests | 107 passed; ruff check + format clean |
| 2026-12-08 | Backend `pytest` after pruning the source folder (integration tests rebuild from it) | 107 passed, no skips; ruff clean; rebuild byte-identical to live KB (676/676 files) |
| 2026-12-08 | Live smoke test via `/api/chat`: Groq general + chart, Gemini general | All 3 answered; Groq needed 3 visible free-tier waits on the chart question |
| 2026-12-08 | Backend `pytest` after the Gemini personal-data setting (new API tests for both settings and for `/api/health`) | 110 passed; ruff check + format clean |
| 2026-12-08 | Headless-browser check of the chat page with `/api/chat` stubbed, so no LLM quota used: Gemini allowed, Groq, and Gemini restricted (the health response was rewritten to simulate the setting off) | Request carried birth and partner details only where allowed; 0 console errors, 0 failed requests |
| 2026-12-08 | Live Gemini runs with birth and partner details (chart, Kuja dosha, compatibility) | Answered from tool output; chart and compatibility numbers matched the toolkit (Leo 10°47', Makha pada 4; 17/36 kuta points). One later run stopped on a free-tier 429 (see Known issues) |
| 2026-12-08 | Headless-browser check of the map picker with OSM tiles and Nominatim stubbed (44 checks: nothing requested before the dialog opens, modal dialog, field filling and the status note, Escape, drag, keyboard, partner form, results layout, a hostile place label rendered as text, and the failure paths: zone lookup 500, search 429, empty and unreachable) | 44 passed; the only console errors were the 4 simulated failures |
| 2026-12-08 | One live run against real OSM tiles and Nominatim (search "Jodhpur", choose the first result, Use) | 12 tile requests all HTTP 200, Nominatim 200 with CORS; the fields became 26.2968, 73.0351, Asia/Kolkata and the place name |
| 2026-12-08 | Backend `pytest` after the map picker (geo module, `/api/timezone`, static mount) | 136 passed; ruff check + format clean |

## Reasoning engine upgrade (2026-12-09)
- [x] Audit: `docs/REASONING_AUDIT.md`. Design and extension guide: `docs/REASONING_ENGINE.md`. Evaluation: `docs/EVALUATION.md`.
- [x] `app/reasoning/`: chart context (lordship, aspects, dispositor chains, dignity, strength, D9), topic evidence matrix (career, marriage, wealth, education, family, personality, spirituality, health), dasha activation and windows, slow-transit triggers, claim validator wired into the orchestrator and the UI.
- [x] `app/knowledge/`: graded teachings (strong / moderate / limited / unsupported, `weak_only`), hybrid retrieval (BM25 + local `BAAI/bge-small-en-v1.5` embeddings via fastembed, entity boosts, ordinal normalisation, passages, dedupe). Vectors cached in `knowledge_base/_meta/embeddings/` (gitignored, regenerable).
- [x] Tool `analyze_chart_topic` (11 tools total). `find_chart_knowledge` now also grades running dasha lords and the ascendant lord's final dispositor and reports gaps.
- [x] Evaluation harness `backend/evals/`. Offline retrieval relevance 51% to 72%. Live new-pipeline run on Groq: 0 to 1 contradicted claim per answer, all caught by the validator.
- [x] Live before/after on GLM (same model/chart/questions): synthesis 0.64 to 0.96, tool calls 5/8/5/3 to 1, tokens 40k to 13.6k; accuracy and hallucination equal (see `docs/EVALUATION.md`). GLM provider added (key in backend/.env, general questions only unless `GLM_RECEIVES_PERSONAL_DATA=true`).
- [x] Python review of the new modules: 12 findings fixed (see `docs/EVALUATION.md`). Security review of the HF provider path not run.
- [x] Hugging Face provider added (OpenAI-compatible router, `HF_TOKEN` in backend/.env; general questions only unless `HF_RECEIVES_PERSONAL_DATA=true`). Not yet tried with a real token.
- [ ]  `docs/AGENT_DESIGN.md` / `docs/RAG_DESIGN.md` updates; UI test `tests/ui/map_picker*.mjs` rewrite.
- [ ] Not pushed: many uncommitted changes since `e6c7d35`. Waiting for the user's yes before committing or pushing.
- Test status: 313 passed, ruff clean.

## UI transformation, Phases 1-2 (2026-12-09)

- [x] Audit (`docs/UI_AUDIT.md`), tokens, typography, fixed header, opaque composer, responsive containers.
- [x] Insight-first topic reading with evidence components and collapsed technical details.
- Tests: `reading_model.test.mjs` 10/10, `reading_flow.mjs` 44/0, `chat_flow.mjs` 24/0, pytest 314 passed.
- Fixed: open sections overflowed their grid column (explicit `minmax(0,1fr)` track on `.r-main/.r-side`).
- Not started by design: chart explorer (3), context-aware composer (4), dashboard/history (5), polish (6).
- Open: collapsible sidebar on small screens; rewrite `map_picker*.mjs`.
