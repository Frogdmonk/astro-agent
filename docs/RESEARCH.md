# Phase 1 Research Findings

Date of research: 2026-12-07. Every figure below was observed directly unless marked **unverified**.

## 1. Vedic Astrology Toolkit (calculation engine)

| Item | Finding |
|---|---|
| Repo | `chethandvg/vedic-astrology-toolkit`, cloned (shallow) to `third_party/vedic-astrology-toolkit` |
| Version | 0.4.0 |
| License | **AGPL-3.0-or-later** plus section-7 additional terms (see `NOTICE`) |
| Python | `>=3.10`; tested here on 3.12.16 |
| Runtime deps | `pyswisseph==2.10.3.2` (AGPL), `tzdata>=2024.1` only |
| Tests | 225 tests, **all pass** here (`python -m unittest discover -s tests -t .`, 6.2 s) |
| Ephemeris | Swiss Ephemeris, Moshier engine, sidereal; Lahiri / Raman / KP ayanamsa |
| House system | Whole-sign only |
| Packaging | Not on PyPI (roadmap item). `pyproject.toml` exists, so a pinned path or git install works |

### Public Python API (verified by reading source and executing `chart()`)

`vedic_toolkit.analysis`: `chart(spec)`, `sensitivity(spec, minutes, step_seconds)`, `transits(spec, at, varga)`, `solar_return(spec, completed_years, month, submonth)`, `load_birth(spec)`.
`vedic_toolkit.dashas`: `vimsottari`, `ashtottari`, `kalachakra`, `rasi_dasa` (narayana, kendradi, sudasa, drig, shoola, niryana shoola), `sudarsana`, `divisional_narayana`; `moola.calculate`.
`vedic_toolkit.electional`: `search`, `comprehensive` (muhurta screening and review).
`vedic_toolkit.validation`: `rectify` (event-based rectification), `evaluate_predictions`.
`vedic_toolkit.decision_rules.resolve`: evidence/exception resolution.

The CLI (`__main__.py`) shows the intended composition: `strengths` and `yogas` are slices of `chart()` output; `dasha` combines `load_birth` + `eph.positions` + a dasha function + `astronomy.dated`.

### `chart()` output (top-level keys, verified)

`schema_version, input, input_sha256, local_datetime, julian_day_ut1, calculation_settings, positions (Sun..Ketu, Asc), panchanga, sunrise_context, derived_points, timed_upagraha_events, divisional_charts (D1,2,3,4,5,6,7,8,9,10,11,12,16,20,24,27,30,40,45,60), houses_from_references`, and further keys for arudhas, karakas, aspects, argala, Ashtakavarga, dignities, avasthas, Shadbala, Vimsopaka, sahams, `yogas`, `yoga_review` (listed in the toolkit README; exact key names to be confirmed when the adapter schema is written).

Every result carries `input_sha256` and `calculation_settings` (engine and library versions), which satisfies the "reproducible, traceable" requirement directly.

### Coverage vs. the spec's required tools

| Spec tool | Toolkit support | Notes |
|---|---|---|
| `calculate_kundli` | Yes | `analysis.chart` |
| `get_divisional_chart` | Yes, 20 vargas incl. all 13 the spec names | D1,2,3,4,7,9,10,12,16,20,24,30,60 all present |
| `get_vimshottari_dasha` | Yes | MD/AD/PD via `depth`; 360-day year default, 365.2425 optional (**must be surfaced to users**) |
| `get_planetary_strengths` | Yes | Shadbala (Raman/Sripati profile), Vimsopaka, dignity, Ashtakavarga |
| `detect_yogas` | Yes | 170 rules with conditions and a review row each |
| `get_current_transits` | Yes | `analysis.transits(spec, at, varga)` returns, per transiting planet: its position, house from the natal (varga) ascendant **and from the natal Moon** (gochara), natal planets and houses it aspects, and its Sarvashtakavarga points. *Correction (2026-12-08): an earlier version of this row said natal comparison was JS-only; inspecting the Python output showed otherwise.* A named Sade Sati verdict is not computed by the toolkit and is not offered |
| `calculate_panchanga` | Yes | inside `chart()` |
| `check_birth_time_sensitivity` | Yes | `analysis.sensitivity` |
| Tajaka / muhurta / rectification | Yes | `solar_return`, `electional.*`, `validation.rectify` |

### Known limitations that the product must repeat to users

- Calculations are **not validated predictions**; no outcome dataset exists.
- Shadbala agrees with PyJHora on only 4/21 totals (differences are documented term by term).
- 170 yoga rules are not independently validated; 5 can never be satisfied under the chosen conventions (`profile_conflicts.json`).
- Moola dasha sub-periods are experimental.
- Whole-sign houses only; amanta calendar only.
- Interpretation rules come from P.V.R. Narasimha Rao's book, so the *toolkit tradition* and the *video-instructor tradition* may differ. The agent must report disagreements, not merge them.

### License consequences (not legal advice)

- The AGPL network clause applies if modified or combined versions are offered to users over a network: the corresponding source of the combined work must be offered to those users. Importing the toolkit into the backend likely makes the backend a combined work. Plan: publish this project under AGPL-3.0-or-later too (running the toolkit as a separate process would still need legal review).
- `NOTICE` terms: keep the attribution *"Originally created by Chethan (https://github.com/chethandvg)"* in source distributions and in an About screen of any UI; mark modifications; do not use the names "Jyotish Daily" or "Vedic Astrology Toolkit" for the product. **Product name must be different.**
- pyswisseph / Swiss Ephemeris is AGPL as well (Astrodienst also sells a commercial licence, a potential cost that is not needed while we comply with AGPL).
- GeoNames data is CC BY 4.0 (attribution required).

## 2. YouTube playlist (148 videos)

Playlist `PLhW2FBQMfxKBRvThR7xqe3mwY7ZNU0Iki`, titled "Astrology Classes". Discovery: `yt-dlp --flat-playlist`. Snapshot in `data/manifest/playlist_snapshot.json`.

| Metric | Value |
|---|---|
| Videos discovered | **148** |
| Total duration | 19.36 hours |
| Titles | **Correction (2026-12-07):** the first sample looked generic, but 77/148 titles are descriptive (e.g. "Moon in Ninth House"); 71 are generic ("Vedic Astrology Classes - N"). Playlist position and class number differ (position 145 = "Classes -137") |
| Transcript tracks listed | **131 / 148** |
| Transcripts disabled | **17 / 148** (2.89 h): playlist positions 43, 45, 49, 50, 57, 62, 106-109, 112-116, 118, 119 |
| Caption kind | **All 131 are auto-generated.** No manually authored captions exist |
| Track language tag | 99 `en`, 27 `hi`, 4 `de` (pos 11, 64, 83, 86), 1 `pt` (pos 53) |

Findings that change the design:

1. **The `hi` tracks look like English speech transliterated into Devanagari.** Sampled: video 2 (position 2), "वेलकम टू वैदिक एस्ट्रोलॉजी क्लासेस सेशन". Only one `hi` track was inspected, so whether all 27 behave this way is **unverified**. Devanagari-script English will embed poorly with English-centric models and will not match English keyword queries. A normalization step is needed (see KNOWLEDGE_INGESTION.md).
2. The `de` and `pt` tags are probably YouTube language mis-detection of the same English speech; **unverified until the text is fetched and inspected**.
3. Auto-captions can mangle Sanskrit names (graha, nakshatra). A glossary-based term-correction pass is planned, and extraction confidence must be lowered for corrected passages.
4. For the 17 videos without transcripts, a legitimate alternative is local speech-to-text on the audio (e.g. faster-whisper, free, CPU-heavy), which needs audio downloaded via yt-dlp. Decision deferred to Phase 4 and flagged to the user; until then they are reported as **not processed**.
5. Availability was checked via track listing only; transcript text has been fetched for two videos (to inspect format), not in bulk.

## 3. Neon

Source: Neon FAQ "free plan limits and quotas" (updated 2026-12-03) and pgvector docs, via web search summary (not yet confirmed in the Neon console).

| Item | Free plan |
|---|---|
| Compute | 100 CU-hours / project / month; autosuspend after 5 min idle |
| Storage | 1 GB / project |
| Public network transfer | 5 GB / project / month |
| Branches | 10 / project |
| On exhaustion | Compute suspended until next period; no overage billing on Free |
| pgvector | Available on all plans, v0.8.7; HNSW up to 2000 dims, `halfvec` up to 4000 |

A conflicting older Neon blog post says 50 CU-h / 0.5 GB; it is marked superseded. Treat 100 / 1 GB as current but re-check in the Neon console.

**Storage budget matters.** 1 GB must hold users, conversations, calculations, transcripts and embeddings. Rough **estimate** (not measured): 19 h of speech is on the order of 2 MB of transcript text, and a few thousand 384-dim vectors are tens of MB. Comfortable, but the toolkit's large chart JSON must not be stored whole: store `input_sha256` and compute on demand, caching only what the UI needs.

**Neon CLI**: not installed. Login requires a browser: **user action needed**.

### Deviation from the pasted Neon init command

The master spec says to run `neon init ... --services postgres,auth,ai-gateway,object-storage,functions,realtime`. The later zero-cost policy says not to provision unnecessary services and not to route Groq through the AI Gateway. The zero-cost policy is stricter and more recent, so the plan is:

- Provision **`postgres` only** initially. Neon Auth is considered only if it is demonstrably free and needed; otherwise self-hosted JWT auth with argon2 in FastAPI (free).
- Do **not** run `neon deploy` until a deployment target is chosen (policy item 10).
- Wait for user approval before running `neon init`, since it touches an existing org and project.

## 4. Groq

- Docs pages returned by search are dated and inconsistent about model lists. **Model names are not hardcoded**; `GROQ_MODEL` and `GROQ_FALLBACK_MODEL` come from env and are validated at startup against Groq's models endpoint with the user's key.
- Capabilities per Groq docs (to be confirmed live): tool calling on GPT-OSS 20B/120B, Llama 3.3 70B Versatile, Llama 3.1 8B Instant and others; strict structured outputs only on GPT-OSS models; **streaming and tool use are not supported together with Structured Outputs**. Design consequence: the agent loop uses tool calling; the structured answer is a separate non-streaming call validated by Pydantic; streaming applies to prose answers.
- Free-tier numeric limits are not published on the docs page (they are per-account on the console limits page). The usage monitor reads `x-ratelimit-*` response headers and the `usage` object on each call rather than assuming numbers.
- An API key is required: **user action needed** (create at console.groq.com; confirm no payment method is attached).

## 5. Component choices under the zero-cost policy

| Concern | Choice | Cost | Licence / terms |
|---|---|---|---|
| LLM | Groq free tier, direct | 0 | Groq terms; no AI Gateway |
| DB | Neon Postgres free + pgvector | 0 | Quotas above |
| Embeddings | `sentence-transformers` + `intfloat/multilingual-e5-small` (384-d, Latin and Devanagari) | 0 | **unverified**, check model card before install |
| Keyword search | Postgres full-text + `pg_trgm` | 0 | built in |
| Reranking | Optional local cross-encoder; off by default | 0 | check at adoption |
| Transcripts | `youtube-transcript-api`, `yt-dlp` | 0 | **unverified**, check repos at install |
| STT fallback | `faster-whisper` local | 0 (CPU time) | **unverified** |
| Geocoding | Local GeoNames `cities15000` gazetteer incl. timezone ids, loaded into Postgres | 0 | CC BY 4.0 (stated in toolkit NOTICE; re-check at download) |
| Auth | Self-hosted JWT + argon2 | 0 | n/a |
| Backend | FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Pydantic v2 | 0 | permissive (**unverified** per package) |
| Frontend | Next.js, Tailwind, shadcn/ui, Framer Motion, Recharts | 0 | permissive (**unverified** per package) |
| Backend hosting | undecided; test locally first | 0 | Vercel Python runtime limits must be checked |

Backend Python: **3.12** via `uv`. The system default is 3.14.6; pyswisseph 2.10.3.2 installed and passed tests on 3.12, and ML wheels are most reliable there. Whether it also builds on 3.14 was not tested.

## 6. Open questions that need the user

1. Run `neon login` in a terminal (browser) and approve running `neon init` with `postgres` only.
2. Provide `GROQ_API_KEY` in `.env` (never paste it into chat).
3. Approve downloading audio for the 17 caption-less videos for local Whisper transcription (Phase 4, ~2.9 h of audio, CPU only).
4. Product name: must not reuse "Vedic Astrology Toolkit" or "Jyotish Daily".
