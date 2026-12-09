# Knowledge Ingestion Design (148-video playlist)

Status counters are always computed from the database, never hand-written. At the end of Phase 1 the only verified numbers are: **148 discovered, 131 with an auto-caption track listed, 17 with transcripts disabled, 0 processed.**

## Pipeline stages (each idempotent, resumable, per-video)

```
discover -> fetch_transcript -> normalize -> chunk -> extract_concepts -> embed -> index
```

Each stage writes a row in `ingestion_jobs` keyed by `(video_id, stage, input_hash)`. A stage is skipped when a `done` row exists with the same input hash, so changing one video re-runs only that video, and changing the chunker version re-runs chunk onward. Failures go to `ingestion_failures` with the exception class and a retry count; retries use backoff and a cap.

The processing manifest is the database itself. `data/manifest/playlist_snapshot.json` is the initial seed (discovery output) and a human-readable audit artifact.

## Stage details

1. **discover**: `yt-dlp --flat-playlist` for ids/titles/duration; per-video detail pass for description and upload date only when needed. Upsert by `video_id`; record playlist position; detect removed or private videos rather than deleting them.
2. **fetch_transcript**: `youtube-transcript-api`, preferring manual over auto-generated, otherwise any available track. Rate limited (one request about every 1.5 s worked for the probe); stop on repeated blocking errors instead of hammering. Store the *raw* segments (`start`, `duration`, `text`), language code, `is_generated`, and source = `youtube_captions`. Videos with no track are marked `transcript_unavailable` with the reason (`TranscriptsDisabled`) and are never given synthetic text.
3. **normalize**: produces `cleaned` text beside the untouched original.
   - Whitespace, caption artefacts (music tags), sentence reassembly with timestamps retained per sentence.
   - **Script handling:** the sampled `hi` track is English transliterated into Devanagari. Strategy: detect script ratio per segment; keep the original; add a normalized Latin-script rendering produced by a *deterministic* transliteration (no LLM), flagged `normalization=transliterated`. Embeddings and keyword index use the Latin rendering; display uses the original. If transliteration quality proves too poor, the fallback is local Whisper re-transcription (needs user approval; also covers the 17 missing videos).
   - **Jyotish term repair:** glossary of graha, rashi, bhava, nakshatra, yoga, dasha, etc. (seeded from the toolkit's own name tables plus common spellings) used for fuzzy matching of mangled terms. Corrected spans are recorded as edits (`original -> corrected`) so nothing is silently rewritten. Terms are never translated away.
4. **chunk**: segment boundaries come first from sentence timestamps, then topic shifts (embedding similarity drop between adjacent windows, plus cue phrases like "now let's talk about"). Target size is a range (roughly 120-350 words) rather than a fixed size, with a short overlap, and a rule never to split inside a worked example or a conditional ("if ... then ... except ..."). Each chunk stores `video_id`, `start_s`, `end_s`, segment ids, chunker version.
5. **extract_concepts**: Groq LLM, structured JSON validated by Pydantic, per chunk, not per transcript. Fields follow spec §4.3 (concept, definition, explanation, domain, planets, houses, signs, nakshatras, vargas, dashas, interpretation rules, conditions and exceptions, related concepts, source passage, timestamps, confidence). Safeguards:
   - The prompt requires **verbatim quoted passage**; a validator checks the quote exists in the chunk (fuzzy match tolerance for caption noise). Records that fail are dropped, not repaired.
   - Conditions and exceptions are separate fields; unconditional phrasing is rejected if the passage contains conditional markers.
   - `confidence` is a rule-based score (quote match ratio, normalization edits, caption kind), not the model's self-reported confidence.
   - Free-tier budget: extraction is the main Groq consumer. Plan: ~one call per chunk, batched, daily budget tracked, job pauses and resumes when the daily limit is hit (graceful failure, no paid fallback). Chunks are small enough that the 131 transcripts should fit across a few days of free-tier use; **unverified until measured**, so the ingestion command prints projected token use first.
6. **embed**: local `sentence-transformers`, model name and dimension from config; the model id and version are stored per embedding row so a model change re-embeds only when configured to. Batched CPU encoding, resumable.
7. **index**: pgvector HNSW index (cosine) plus `tsvector` GIN for keyword search; taxonomy labels assigned per concept.

## Taxonomy

Seeded with the 22 suggested categories in the spec, then adjusted from what the transcripts show (a clustering report is generated for human review after the first batch; categories are data, not code).

## Retrieval (RAG_DESIGN.md will detail)

Hybrid: vector top-k + Postgres FTS top-k, merged with reciprocal rank fusion, metadata filters (planet, house, sign, domain, video), optional local reranker (off by default), and diversification so one video does not dominate. Every result carries video id/title/URL/timestamp (`https://youtu.be/<id>?t=<start>`) from stored fields only.

## Admin interface

Backend endpoints (admin role) plus a frontend page: sync playlist, per-video status table, retry failed, process N videos, extraction and embedding progress, duplicate detection (hash and near-duplicate chunks), index health, stats. Admin actions are audit-logged.

## Reporting rule

The UI and API report four numbers separately: discovered, transcripts accessible, processed through *each* stage, incomplete (with reasons). A playlist is never described as fully ingested unless all 148 pass every stage.

## Risks

| Risk | Mitigation |
|---|---|
| YouTube blocks or rate limits transcript fetching from this IP | slow pace, stop-on-block, resumable; user can retry later |
| Auto-caption errors in Sanskrit terms | glossary repair with recorded edits, confidence penalty, quote validator |
| Devanagari-transliterated captions | deterministic transliteration or approved Whisper fallback |
| Groq free-tier daily token cap | budget projection, pause/resume, no silent paid fallback |
| Copyright of transcripts | store for private retrieval and cite with timestamps; do not republish full transcripts in the UI beyond short excerpts. Only the user's own deployment of this app serves them |
