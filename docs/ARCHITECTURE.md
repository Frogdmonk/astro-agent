# Architecture (Phase 1 baseline)

Simplest architecture that meets the spec: **one FastAPI backend (modular monolith), one Next.js frontend, one Neon Postgres database**. No queue broker, no separate vector DB, no extra Neon services.

## Components

```
Next.js (App Router, TS)  --HTTPS/SSE-->  FastAPI backend  --psycopg3-->  Neon Postgres (+pgvector)
                                              |-- Groq API (direct, free tier)
                                              |-- vedic_toolkit (in-process, behind adapter)
                                              |-- sentence-transformers (local, CPU)
```

## Backend module layout (`backend/app/`)

| Module | Responsibility | Depends on |
|---|---|---|
| `api/` | thin FastAPI routers, request/response schemas, auth dependencies | services |
| `core/` | settings (validated at startup), logging, errors, rate limiting | |
| `db/` | SQLAlchemy models, Alembic migrations, repositories | |
| `astrology/` | `AstrologyEngine` protocol + toolkit adapter + typed result models | toolkit |
| `geo/` | shared latitude/longitude types and the offline coordinates-to-IANA-zone lookup (`timezonefinder`) behind `POST /api/timezone`. Birth-place search is not here yet: the test page's map picker uses the public Nominatim from the browser (D8), and a local GeoNames gazetteer (D5) is the planned production source. Timezone and DST validation live in `astrology/` (`BirthDetails`) | |
| `knowledge/` | ingestion stages, chunking, embeddings, hybrid retrieval | db |
| `llm/` | `LLMProvider` protocol, Groq implementation, usage/rate-limit tracking | |
| `agent/` | classifier, orchestrator, tool registry, specialists, evidence validator, response validator | astrology, knowledge, llm |
| `conversations/` | sessions, messages, birth profiles, summaries | db |
| `usage/` | Groq and Neon quota monitor, graceful-degradation signals | llm, db |

Rules: routes contain no business logic; the `llm/` layer never imports `db/` models; the toolkit is imported in exactly one package (`astrology/`); retrieval is testable with a fake embedder.

## Agent design (decision)

One **orchestrator** with a typed tool registry and a small set of **specialist modules** (not separate LLM agents by default):

- Classifier (cheap, rule-first with LLM fallback) outputs `{domain, needs_birth_data, needs_calculation[], needs_knowledge, missing_fields}`.
- Orchestrator runs a bounded loop: plan -> call approved tools -> inspect -> maybe retrieve more -> synthesize. Hard caps: max tool calls per request, max loop iterations, per-tool timeout, duplicate-call detection, argument validation by Pydantic, and a tool allow-list per classified domain. The orchestrator, not the model, enforces permissions.
- Specialists (chart, dasha, divisional, yoga, transit, knowledge research, evidence validation) are **plain Python modules** that build the evidence bundle for their domain and the domain-specific prompt fragment. They become separate LLM calls only if evaluation shows a measurable benefit (spec: no multi-agent complexity without benefit). The evidence validator is mostly deterministic: citations must reference retrieved chunk ids, quoted numbers must match tool output, hedging language is required when birth time is approximate.
- The LLM interprets; it never computes. Calculation values in the final answer come from tool results and are checked against them.

## Prompt separation and injection defence

Messages are built from separate blocks: fixed system rules; role and domain instructions; user question; **retrieved knowledge and tool evidence inside delimited, explicitly-untrusted data blocks**. Retrieved transcript text is never placed in the system role. Tool-call arguments are schema validated; tool outputs are data. The response validator rejects citations that do not map to retrieved evidence ids.

## Streaming

Tool loop is non-streaming. The final answer streams over SSE. Structured output (when needed, e.g. concept extraction, classification) is non-streaming and Pydantic-validated, because Groq does not support streaming or tools together with Structured Outputs.

## Data and privacy

User-scoped queries through a repository layer that requires `user_id`; tests assert cross-user isolation. Birth data is encrypted-at-rest by Neon but we also avoid logging raw birth data (log hashes and ids). Export and delete endpoints cascade. Logs are structured JSON with redaction.

## Auth

Self-hosted: argon2id password hashing, short-lived access JWT + rotating refresh token in an httpOnly cookie, CSRF protection for cookie flows. Free, no third-party identity service. Revisit Neon Auth only if free and clearly simpler.

## Deployment (undecided, per policy)

Local development first. Candidates for the Python backend are evaluated in `docs/DEPLOYMENT.md` in Phase 8, including runtime limits (bundle size with torch is a known issue for serverless; the embedding model may need to run in a process that is not serverless, or query embeddings use a smaller model). Vercel is **not assumed** to host the backend.

## Decisions log

| # | Decision | Reason |
|---|---|---|
| D1 | Python 3.12 via uv | wheels for pyswisseph and torch verified/likely; 3.14 untested |
| D2 | Neon `postgres` only | zero-cost policy items 8, 9 |
| D3 | Specialists as modules, one orchestrator | measurable-benefit rule |
| D4 | Groq model via env, validated at startup | docs stale; no hard-coded model |
| D5 | Local GeoNames gazetteer for geocoding | no rate limits, no paid API, includes timezone |
| D6 | Hybrid retrieval in Postgres | no extra vector DB |
| D7 | AGPL-3.0-or-later for this project | toolkit and pyswisseph are AGPL |
| D8 | Birthplace picker on the test page: vendored Leaflet, OpenStreetMap tiles and public Nominatim called from the browser; time zone from coordinates by offline `timezonefinder` on our server | user asked for free maps instead of typing coordinates; nothing is requested from OSM until the dialog opens; birth date and time never leave the machine, and the coordinates go to no third party for the zone lookup. Light-use policies of OSM and Nominatim: replace both before any deployment (D5 stays the production plan). See `docs/COSTS.md` |
