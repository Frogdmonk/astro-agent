# MASTER BUILD SPECIFICATION
# VEDIC ASTROLOGY — AGENTIC AI PLATFORM

You are acting as a Principal AI Architect, Senior Agentic AI Engineer, Python Backend Engineer, Full-Stack Developer, Database Architect, and Product Designer.

Your task is to research, architect, implement, test, and deliver a complete production-grade **Vedic Astrology Agentic AI application**.

This is not a conventional chatbot project.

Build an intelligent, tool-using, knowledge-grounded Vedic Astrology system that can independently understand user questions, determine which astrological calculations and knowledge sources are required, execute the necessary tools, reason over their results, and produce detailed, transparent interpretations.

Do not stop after generating a project structure, architecture document, or frontend prototype. Implement the actual working application.

---

# 1. PROJECT OBJECTIVE

Build an AI-powered Vedic Astrology platform based on three primary knowledge and intelligence sources:

1. A collection of 148 educational YouTube videos covering Vedic Astrology.
2. The open-source Vedic Astrology Toolkit repository.
3. A Groq-hosted LLM for reasoning, interpretation, and agent orchestration.

Use Neon as the primary backend infrastructure.

The application must combine traditional Jyotish knowledge, deterministic astronomical calculations, retrieval-augmented generation (RAG), and agentic tool execution.

## Primary resources

### A. Vedic Astrology educational playlist

YouTube playlist:

https://www.youtube.com/playlist?list=PLhW2FBQMfxKBRvThR7xqe3mwY7ZNU0Iki

Requirements:

- Investigate all 148 videos.
- Retrieve video titles, descriptions, IDs, durations, and available transcripts.
- Determine the subject and concepts taught in each video.
- Organize the knowledge into a structured Jyotish knowledge base.
- Preserve the relationship between concepts, lessons, and source videos.
- Generate searchable summaries and detailed knowledge chunks.
- Maintain timestamps wherever transcript timestamps are available.
- Attribute every retrieved concept to its original video.

Do not assume that all 148 videos have accessible transcripts.

If transcripts are unavailable, record the limitation and investigate alternative legitimate methods of obtaining the educational material.

Never fabricate transcripts or claim to have processed a video that could not be accessed.

The knowledge ingestion process must be resumable, idempotent, and capable of processing videos in batches.

### B. Vedic Astrology Toolkit

Repository:

https://github.com/chethandvg/vedic-astrology-toolkit

This repository is the deterministic Jyotish calculation engine.

Clone and inspect the repository thoroughly before designing the integration.

Understand:

- Available modules.
- Public APIs.
- Input schemas.
- Output schemas.
- Calculation methodologies.
- Dependencies.
- Existing tests.
- Supported astrological systems.
- Known limitations.
- License requirements.

Use the toolkit as the primary calculation engine wherever appropriate.

Do not unnecessarily rewrite existing calculations.

The LLM must never independently invent or calculate planetary longitudes, divisional charts, dashas, or other deterministic astrological values when the toolkit provides the corresponding calculation.

Treat the toolkit's outputs as structured evidence, not as automatically verified predictions.

Important: Review the repository's AGPL-3.0-or-later licensing before distribution or commercial deployment. Preserve attribution and satisfy applicable source-distribution obligations.

---

# 2. TECHNOLOGY STACK

Use the following stack unless repository inspection reveals a compelling technical incompatibility.

## Backend

- Python 3.12+
- FastAPI
- Pydantic v2
- SQLAlchemy 2.x
- Alembic
- PostgreSQL
- Neon serverless PostgreSQL
- Psycopg 3 or an appropriate Neon-supported driver
- Asynchronous processing where beneficial

## Frontend

- Next.js with App Router
- TypeScript
- Tailwind CSS
- shadcn/ui
- Framer Motion
- Recharts for charts and timelines
- Responsive desktop and mobile layouts

The frontend should be a polished, usable application, not a collection of placeholder components.

## AI and agent infrastructure

- Groq API for LLM inference.
- A supported Groq model selected through configuration.
- Structured JSON outputs wherever supported.
- Tool/function calling.
- Custom agent orchestration layer.
- RAG pipeline.
- Embedding-based retrieval.
- PostgreSQL-backed knowledge storage.
- A dedicated vector-search strategy.

Do not assume Groq is the embedding provider.

Select an appropriate embedding model and provider independently, with a configurable interface. Prefer an affordable, locally runnable option where practical.

If using Neon for vector search, verify pgvector availability and enable the extension where supported.

If the required vector extension is unavailable, implement a documented compatible alternative.

## Infrastructure

Use the following Neon setup instructions exactly.

1. Install the Neon CLI:

   `npm i -g neon@latest`

   If installation fails, use:

   `npx neon@latest`

2. Initialize the project from its root directory:

   `neon init -y --org-id org-cool-truth-37223763 --project-id soft-math-87751023 --branch production --services postgres,auth,ai-gateway,object-storage,functions,realtime`

3. Deploy:

   `neon deploy`

4. Read the installed Neon agent skills before integrating Neon services.

5. Use the generated environment variables in `.env.local` or `.env`, depending on the CLI output.

If authentication opens a browser, stop and ask the user to complete the sign-in.

If the operation times out or fails, ask the user to run `neon login`, then retry.

Never invent credentials, connection strings, or environment variables.

Never expose secrets in source code, frontend bundles, terminal screenshots, logs, or Git commits.

---

# 3. SYSTEM ARCHITECTURE

Implement a modular, tool-driven architecture.

The overall system should follow this flow:

USER
  |
  v
CHAT / APPLICATION INTERFACE
  |
  v
REQUEST CLASSIFIER
  |
  v
ASTROLOGY AGENT ORCHESTRATOR
  |
  +-----------------------------+
  |                             |
  v                             v
USER CONTEXT              KNOWLEDGE RETRIEVAL
  |                             |
  v                             v
BIRTH DATA VALIDATION     JYOTISH KNOWLEDGE BASE
  |                             |
  v                             v
TOOL SELECTION            VIDEO REFERENCES
  |                             |
  v                             |
VEDIC TOOLKIT <-----------------+
  |
  v
STRUCTURED ASTROLOGICAL EVIDENCE
  |
  v
EVIDENCE VALIDATION
  |
  v
LLM INTERPRETATION (GROQ)
  |
  v
RESPONSE VALIDATION
  |
  v
FINAL ANSWER WITH EXPLANATIONS,
CHARTS, CALCULATIONS AND SOURCES

The agent must have explicit control over which tools it calls and why.

Do not implement a simplistic pipeline in which every question triggers every available calculation.

Use question-dependent tool selection.

---

# 4. KNOWLEDGE ENGINE: 148 VIDEO INGESTION

Build a dedicated knowledge ingestion subsystem.

This is a foundational component of the project.

## 4.1 Video discovery

Create a pipeline that discovers and indexes the complete playlist.

For every video, store:

- YouTube video ID.
- Title.
- Description.
- Video URL.
- Duration.
- Playlist position.
- Publication date, when available.
- Transcript availability.
- Transcript language.
- Transcript source.
- Processing status.
- Last processing timestamp.

## 4.2 Transcript processing

Where available, obtain legitimate transcripts using appropriate YouTube transcript facilities or accessible captions.

Preserve:

- Original transcript.
- Cleaned transcript.
- Timestamp boundaries.
- Language.
- Video attribution.

Support multilingual content where necessary.

Do not translate away the original terminology.

Preserve Sanskrit and commonly used Jyotish terminology, including:

- Graha
- Rashi
- Bhava
- Nakshatra
- Lagna
- Dasha
- Antardasha
- Yoga
- Dosha
- Drishti
- Gochar
- Navamsha
- Kundli
- Panchanga

## 4.3 Knowledge extraction

Create structured knowledge records from the transcripts.

Each record should include:

- Concept.
- Definition.
- Explanation.
- Astrological domain.
- Associated planets.
- Associated houses.
- Associated signs.
- Associated nakshatras.
- Relevant divisional charts.
- Relevant dasha systems.
- Interpretation rules.
- Conditions and exceptions.
- Related concepts.
- Original transcript passage.
- Video ID.
- Video title.
- Timestamp.
- Confidence in extraction.

Do not convert an instructor's conditional explanation into an unconditional astrological rule.

Preserve disagreements, qualifications, and exceptions.

## 4.4 Topic classification

Develop a hierarchical knowledge taxonomy.

Suggested categories:

1. Foundations of Vedic Astrology.
2. Zodiac signs and planetary significations.
3. Houses and house lords.
4. Ascendant and chart interpretation.
5. Nakshatras and padas.
6. Planetary dignity and relationships.
7. Aspects and conjunctions.
8. Yogas and Doshas.
9. Divisional charts.
10. Vimshottari Dasha.
11. Other Dasha systems.
12. Transits and Gochar.
13. Career and profession.
14. Marriage and relationships.
15. Wealth and financial themes.
16. Education and intelligence.
17. Health-related traditional interpretations.
18. Family and children.
19. Spirituality.
20. Timing and predictive methodologies.
21. Panchanga and Muhurta.
22. Advanced chart synthesis.

These are initial categories, not assumptions about the actual contents of the playlist.

Adjust the taxonomy based on the videos.

## 4.5 RAG implementation

Implement:

- Transcript normalization.
- Semantic chunking.
- Metadata-aware chunking.
- Embedding generation.
- Vector indexing.
- Keyword retrieval.
- Hybrid retrieval.
- Metadata filtering.
- Relevance ranking.
- Optional reranking.
- Source-grounded answer generation.

Use chunk sizes appropriate to the content rather than applying one arbitrary size to every transcript.

Avoid splitting a concept explanation in the middle of its logical structure.

The retrieval system should support questions such as:

"What does the playlist explain about Saturn in the seventh house?"

"How does the instructor explain the relationship between the ninth lord and the tenth house?"

"Which videos discuss Navamsha interpretation?"

"Are there any exceptions to this yoga?"

The system must return the original video and timestamp references wherever available.

## 4.6 Ingestion administration

Create an administrative interface for:

- Playlist synchronization.
- Video processing.
- Transcript availability.
- Failed ingestion retries.
- Knowledge extraction.
- Embedding generation.
- Duplicate detection.
- Index health.
- Processing statistics.

Support batch processing and resumability.

Never require all 148 videos to be reprocessed when only one video changes.

---

# 5. DETERMINISTIC ASTROLOGY ENGINE

Integrate the Vedic Astrology Toolkit as a dedicated calculation service.

Study its actual API and use its supported capabilities.

Build a clean abstraction layer so the rest of the application does not depend directly on internal toolkit implementation details.

## Required tool interfaces

Implement the following agent-accessible functions where supported by the toolkit.

### 5.1 Birth chart

`calculate_kundli()`

Input:

- Date of birth.
- Exact time of birth.
- Timezone.
- Latitude.
- Longitude.
- Optional calculation preferences.

Output:

- Ascendant.
- Planetary positions.
- Houses.
- Signs.
- Nakshatras.
- Padas.
- Retrograde status, if supported.
- Divisional charts.
- Panchanga.
- Calculation metadata.

### 5.2 Divisional charts

`get_divisional_chart()`

Support the divisional charts exposed by the toolkit.

Pay particular attention to:

- D1 / Rashi.
- D2 / Hora.
- D3 / Drekkana.
- D4 / Chaturthamsha.
- D7 / Saptamsha.
- D9 / Navamsha.
- D10 / Dashamsha.
- D12 / Dwadashamsha.
- D16 / Shodashamsha.
- D20 / Vimshamsha.
- D24 / Chaturvimshamsha.
- D30 / Trimshamsha.
- D60 / Shashtiamsha.

Never fabricate a chart if the toolkit does not support it.

### 5.3 Dasha calculations

`get_vimshottari_dasha()`

Support:

- Mahadasha.
- Antardasha.
- Pratyantardasha, if supported.
- Current running period.
- Start and end dates.
- Upcoming periods.

Also expose other Dasha systems only where supported.

### 5.4 Planetary strengths

`get_planetary_strengths()`

Retrieve:

- Shadbala.
- Vimsopaka Bala.
- Planetary dignity.
- Ashtakavarga.
- Relevant strength metrics supported by the toolkit.

Do not confuse different strength systems.

### 5.5 Yoga detection

`detect_yogas()`

Retrieve:

- Yoga name.
- Participating planets.
- Houses.
- Signs.
- Applicable conditions.
- Whether conditions are satisfied.
- Any available supporting references.

Distinguish a raw yoga detection from its practical interpretive significance.

### 5.6 Transits

`get_current_transits()`

Retrieve the required transit information for the selected reference date.

Support comparison between natal positions and transit positions.

Use an explicit date and timezone.

### 5.7 Panchanga

`calculate_panchanga()`

Use the toolkit's available calculations.

### 5.8 Birth-time sensitivity

`check_birth_time_sensitivity()`

Evaluate how variations in birth time affect:

- Ascendant.
- House placements.
- Divisional charts.
- Nakshatra-related interpretations.
- Other time-sensitive calculations.

### 5.9 Other calculations

Expose additional capabilities such as:

- Tajaka annual charts.
- Muhurta screening.
- Ashtakavarga analysis.
- Event-based rectification.

Only implement these when supported by the actual repository APIs.

## Calculation integrity

Every calculation must be:

- Reproducible.
- Deterministic for identical inputs and configuration.
- Logged with calculation metadata.
- Traceable to the toolkit.
- Independently testable.

Never allow an LLM response to silently override a calculated value.

---

# 6. AGENTIC AI ORCHESTRATION

This is the core intelligence layer.

Implement an actual agent architecture with controlled tool execution, not merely a chatbot with an LLM API call.

## 6.1 Main astrology agent

The main agent should:

1. Understand the user's question.
2. Identify the astrological domain.
3. Determine whether birth details are required.
4. Identify missing information.
5. Retrieve relevant Jyotish knowledge.
6. Select necessary calculation tools.
7. Execute tools.
8. Inspect their structured outputs.
9. Retrieve supporting concepts and exceptions.
10. Synthesize the evidence.
11. Generate an interpretation.
12. Validate the answer.
13. Return the result with references.

The agent should not call tools unnecessarily.

## 6.2 Specialized agents

Design the following logical specialists.

### A. Chart Analysis Specialist

Responsible for:

- D1 interpretation.
- Planetary placements.
- House lordship.
- Planetary relationships.
- Aspects.
- Conjunctions.
- Chart synthesis.

### B. Dasha Analysis Specialist

Responsible for:

- Mahadasha.
- Antardasha.
- Pratyantardasha.
- Dasha lord interpretation.
- Period-based analysis.

### C. Divisional Chart Specialist

Responsible for:

- Navamsha.
- Dashamsha.
- Other relevant vargas.
- Cross-chart consistency.

### D. Yoga Analysis Specialist

Responsible for:

- Yoga detection.
- Conditions.
- Planetary involvement.
- Strength assessment.
- Exceptions and cancellation conditions where supported by knowledge sources.

### E. Transit Analysis Specialist

Responsible for:

- Current planetary transits.
- Natal-transit relationships.
- Relevant time windows.

### F. Jyotish Knowledge Research Specialist

Responsible for:

- Searching the 148-video knowledge base.
- Finding relevant lessons.
- Retrieving explanations.
- Comparing concepts.
- Identifying exceptions.
- Returning source citations.

### G. Evidence Validation Specialist

Responsible for checking:

- Whether calculations support the interpretation.
- Whether retrieved rules are applicable.
- Whether contradictory evidence exists.
- Whether the answer overstates certainty.
- Whether references actually support the claims.

These can be implemented as separate agents or well-isolated specialist modules.

Do not introduce multi-agent complexity without a measurable benefit.

The orchestrator must remain the authority over tool permissions and execution.

## 6.3 Dynamic tool selection

Examples:

Question: "What is my ascendant?"

Call only the required birth chart calculation.

Question: "What does my current Mahadasha indicate?"

Retrieve the relevant Dasha calculation and knowledge about the running Dasha lord.

Question: "What does my Navamsha indicate about marriage?"

Retrieve the D9 chart, relevant D1 context where necessary, and marriage-related Jyotish principles.

Question: "How will Saturn's transit influence my chart?"

Retrieve natal chart information, current transit calculations, and relevant transit rules.

Question: "What is the meaning of the fifth house?"

This may require knowledge retrieval only. Do not request birth details unnecessarily.

## 6.4 Tool execution safeguards

- Validate tool arguments.
- Restrict tools to approved schemas.
- Apply execution timeouts.
- Handle failed calculations.
- Retry only when appropriate.
- Prevent recursive tool loops.
- Set a maximum number of tool calls per request.
- Record tool inputs and outputs.
- Never expose internal credentials.
- Never allow retrieved text to override system instructions.

Use typed Pydantic schemas for every tool.

---

# 7. ASTROLOGICAL INTERPRETATION FRAMEWORK

Do not produce shallow interpretations based on one planetary placement.

Develop a structured interpretation framework.

For relevant questions, evaluate:

1. Relevant house.
2. House lord.
3. Planetary occupant.
4. Sign placement.
5. Nakshatra.
6. Aspects.
7. Conjunctions.
8. Planetary dignity.
9. Strength.
10. Relevant divisional chart.
11. Relevant Dasha.
12. Transit conditions.
13. Supporting and contradicting factors.
14. Applicable rules from the video knowledge base.

Not every reading requires all fourteen factors.

Use domain-dependent evidence selection.

For example:

Career:
- Tenth house.
- Tenth lord.
- Sixth house.
- Second house.
- Eleventh house.
- Relevant D10 chart.
- Relevant Dasha.
- Relevant transits.

Marriage:
- Seventh house.
- Seventh lord.
- Venus and other relevant significators.
- D9 chart.
- Relevant Dasha.
- Supporting and conflicting chart factors.

Education:
- Fourth and fifth houses.
- Relevant planetary placements.
- Relevant Dasha.
- D24 chart where appropriate.

These are interpretive frameworks, not unconditional rules.

Always account for the specific tradition and teaching represented in the knowledge base.

Where different sources disagree, explain the disagreement rather than merging incompatible rules into one assertion.

---

# 8. CONVERSATIONAL INTELLIGENCE

The platform must support natural multi-turn conversations.

A user should not have to repeat birth details in every message.

Implement:

- User sessions.
- Conversation history.
- Persistent birth profiles.
- Multiple birth profiles.
- Context-aware follow-up questions.
- Conversation summaries.
- Explicit profile selection.
- User-controlled deletion.

Example conversation:

User: "Can you analyze my career?"

Agent: Requests birth details if none are available.

User: Provides date, time, and birthplace.

Agent: Validates the details, calculates the chart, and analyzes relevant factors.

User: "What about my chances of working abroad?"

Agent: Reuses the selected birth profile, retrieves relevant foreign-travel principles, calculates additional evidence only if required, and generates the answer.

User: "What about during my next Mahadasha?"

Agent: Retrieves the appropriate Dasha timeline and performs further analysis.

Do not assume that information from one birth profile belongs to another.

---

# 9. BIRTH DETAILS AND LOCATION VALIDATION

Create a reliable birth information workflow.

Required fields:

- Date of birth.
- Birth time.
- Birthplace.
- Timezone.
- Latitude.
- Longitude.

Users should be able to search for a city or location.

Implement geocoding using a suitable provider.

Store the original birthplace text alongside normalized location information.

Important:

- Handle daylight-saving transitions.
- Validate timezone consistency.
- Handle ambiguous local times.
- Never silently assume a timezone.
- Clearly identify approximate birth times.
- Explain when birth-time uncertainty affects chart interpretation.

Provide an option to mark birth time as unknown or approximate.

Do not present sensitive time-dependent conclusions as reliable when the input precision is insufficient.

---

# 10. GROQ LLM INTEGRATION

Groq must be the primary LLM inference provider.

Implement a clean LLM provider abstraction.

Requirements:

- Secure API key handling.
- Configurable model selection.
- Streaming responses.
- Tool/function calling where supported.
- Structured output validation.
- Token and latency tracking.
- Error handling.
- Rate-limit handling.
- Retry with exponential backoff where appropriate.
- Model fallback configuration.
- Request tracing.

Never hardcode a model name throughout the application.

Use environment configuration.

Suggested interface:

`LLMProvider`

Methods:

- `generate()`
- `generate_stream()`
- `generate_structured()`
- `execute_tool_call()`

Use Groq's currently supported models and APIs after checking their official documentation.

Do not claim that a model supports a capability until verified.

## Prompt architecture

Separate:

- System instructions.
- Agent role instructions.
- Domain instructions.
- Retrieved knowledge.
- Calculation evidence.
- User question.
- Output schema.

Never mix untrusted retrieved transcripts directly into privileged system instructions.

---

# 11. RESPONSE GENERATION

Responses should be detailed, readable, and grounded.

For substantial astrological readings, use the following structure:

1. Overview.
2. Relevant chart placements.
3. Deterministic calculation results.
4. Applicable Jyotish principles.
5. Interpretation.
6. Supporting factors.
7. Contradictory or limiting factors.
8. Dasha or transit context, when relevant.
9. Overall synthesis.
10. Source references.
11. Confidence and limitations.

Use concise answers for simple questions.

Use longer reports when the user requests comprehensive analysis.

Do not manufacture certainty.

Distinguish:

- Calculated astronomical facts.
- Traditional Jyotish interpretations.
- Instructor-specific explanations.
- AI-generated synthesis.
- Speculative or uncertain conclusions.

Astrology is a traditional interpretive system, not a scientifically established predictive method. Never present its interpretations as guaranteed outcomes or medical, financial, or legal facts.

Do not use fear-based language or claim that a person is destined to experience illness, death, divorce, financial ruin, or other serious outcomes.

---

# 12. SOURCE ATTRIBUTION AND EXPLAINABILITY

Every substantial knowledge-based reading should expose its supporting references.

For video-derived knowledge, show:

- Video title.
- Video URL.
- Relevant timestamp.
- Retrieved concept.
- Explanation of its relevance.

For toolkit-derived calculations, show:

- Calculation name.
- Relevant output.
- Calculation source.
- Methodology or convention where available.

Provide citations at the claim level where possible.

Never fabricate a video timestamp, source passage, repository citation, or calculation reference.

The user should be able to understand:

"Why did the AI arrive at this interpretation?"

Provide a collapsible evidence panel containing:

- Calculated chart evidence.
- Retrieved Jyotish rules.
- Source video references.
- Tool execution summary.
- Relevant limitations.

---

# 13. NEON DATABASE DESIGN

Use Neon PostgreSQL as the primary persistent data store.

Design normalized, maintainable database schemas.

Suggested tables:

## User management

- users
- user_preferences
- user_profiles
- birth_profiles

## Conversations

- conversations
- messages
- conversation_summaries
- message_feedback

## Astrology

- birth_chart_calculations
- divisional_chart_results
- planetary_positions
- dasha_periods
- yoga_detections
- transit_calculations
- calculation_metadata

## Knowledge base

- playlists
- videos
- video_transcripts
- transcript_segments
- knowledge_concepts
- knowledge_chunks
- knowledge_relationships
- knowledge_embeddings
- knowledge_sources

## Agent execution

- agent_runs
- agent_steps
- tool_executions
- retrieval_logs
- llm_usage
- evaluation_results

## Administration

- ingestion_jobs
- ingestion_failures
- system_configuration
- audit_logs

These are logical starting points.

Refine the schemas to avoid unnecessary duplication and oversized relational structures.

Use:

- Proper foreign keys.
- Indexes.
- Unique constraints.
- Transactions.
- JSONB only for genuinely flexible structured outputs.
- Versioned migrations.
- Connection pooling suitable for Neon.
- Appropriate retention policies.

Use a separate database schema or explicit table ownership boundaries for application and knowledge data where appropriate.

## Neon services

Integrate only the services that are actually needed.

- PostgreSQL: primary persistence.
- Auth: user authentication if the provisioned service supports the chosen integration.
- Object Storage: optional files and generated artifacts.
- Realtime: optional streaming status or live updates.
- Functions: only where suitable for the selected runtime.
- AI Gateway: optional; Groq remains the primary inference provider.

Do not introduce redundant services merely because they were provisioned.

---

# 14. FRONTEND PRODUCT EXPERIENCE

Build a premium, professional Vedic Astrology interface.

The visual language should feel like a sophisticated research and personal-analysis platform.

Avoid generic AI dashboard aesthetics.

## Main application sections

### A. Home dashboard

Display:

- Welcome section.
- Selected birth profile.
- Quick chart overview.
- Current Dasha.
- Recent conversations.
- Recent analysis reports.
- Quick-start questions.

### B. AI astrology assistant

Create a conversational interface with:

- Streaming responses.
- Markdown rendering.
- Source citations.
- Expandable evidence.
- Calculation summaries.
- Follow-up questions.
- Birth profile selection.
- Conversation history.

### C. Kundli explorer

Display:

- North Indian chart.
- South Indian chart.
- Planetary placements.
- Houses.
- Signs.
- Nakshatras.
- Divisional chart selector.

Chart positions must be based on actual toolkit outputs.

Do not draw fake charts using placeholder data.

### D. Dasha explorer

Display:

- Mahadasha timeline.
- Antardasha timeline.
- Current period.
- Upcoming periods.
- Start and end dates.
- Relevant interpretation.

### E. Yoga explorer

Display:

- Detected yogas.
- Participating planets.
- Relevant conditions.
- Strength and limitations.
- Knowledge references.

### F. Transit explorer

Display:

- Transit positions.
- Natal comparison.
- Relevant date range.
- Interpretation.

### G. Knowledge library

Provide:

- Searchable video lessons.
- Topic categories.
- Transcript excerpts.
- Timestamp navigation.
- Related concepts.

### H. Reports

Allow users to view and export generated readings.

PDF generation must preserve citations and calculation details.

## Design principles

- Responsive layouts.
- Excellent typography.
- Restrained color palette.
- Strong information hierarchy.
- Accessible contrast.
- Clear chart visualizations.
- Subtle animations.
- Loading skeletons.
- Error and empty states.
- Mobile-friendly navigation.

Prioritize usability and clarity over excessive visual decoration.

---

# 15. SECURITY AND PRIVACY

Treat birth information, conversations, and personal readings as sensitive personal data.

Implement:

- Authentication.
- Authorization.
- User-scoped database queries.
- Secure session management.
- Input validation.
- API rate limiting.
- Secret management.
- Secure logging.
- Protection against SQL injection.
- Protection against prompt injection.
- Retrieval isolation.
- Data deletion.
- Export functionality.

Never expose one user's birth details or conversations to another user.

Do not store API keys in browser code.

Do not log raw sensitive information unnecessarily.

Implement deletion of user data and associated records according to the application's retention policy.

---

# 16. TESTING AND QUALITY ASSURANCE

Testing is mandatory.

Do not claim the application works merely because files were generated.

## Unit tests

Test:

- Birth data validation.
- Timezone handling.
- Toolkit integration.
- Calculation output parsing.
- Knowledge chunking.
- Embedding generation.
- Retrieval ranking.
- Tool argument validation.
- Structured LLM responses.
- Citation generation.

## Integration tests

Test:

- Neon database connectivity.
- Database migrations.
- User authentication.
- Conversation persistence.
- Birth profile persistence.
- Knowledge retrieval.
- Groq inference.
- Toolkit calculation calls.
- Agent tool execution.
- Source attribution.

## End-to-end scenarios

Scenario 1: A user asks for a birth chart.

Scenario 2: A user asks about their current Mahadasha.

Scenario 3: A user asks about career prospects.

Scenario 4: A user asks about marriage using D1 and D9.

Scenario 5: A user asks a general Jyotish question without supplying birth details.

Scenario 6: A user asks a follow-up question using an existing birth profile.

Scenario 7: A retrieved video has no transcript.

Scenario 8: The toolkit returns incomplete or unsupported calculation data.

Scenario 9: Groq returns a malformed structured response.

Scenario 10: The database connection temporarily fails.

The application must handle these situations gracefully.

## Evaluation framework

Build a repeatable evaluation dataset.

Evaluate:

- Tool selection accuracy.
- Calculation correctness.
- Retrieval precision.
- Source attribution accuracy.
- Groundedness.
- Unsupported-claim rate.
- Response completeness.
- Latency.
- Token usage.
- Cost per analysis.

Use deterministic test fixtures for calculation tests.

Do not use an LLM's self-reported confidence as proof of correctness.

---

# 17. PROJECT ENGINEERING RULES

Follow these rules throughout development.

## Architecture

- Use modular architecture.
- Maintain separation of concerns.
- Keep business logic outside API routes.
- Keep LLM logic outside database models.
- Keep toolkit integration behind an adapter.
- Keep retrieval logic independently testable.
- Use dependency injection where appropriate.
- Prefer explicit interfaces over tightly coupled implementations.

## Code quality

- No unnecessary abstractions.
- No duplicated logic.
- No dead code.
- No placeholder implementations in production paths.
- No hardcoded secrets.
- No broad exception swallowing.
- No unexplained magic constants.
- No oversized monolithic files.
- No silent fallback to fabricated data.
- No untyped public interfaces.

Use:

- Type hints.
- Pydantic models.
- Meaningful names.
- Structured logging.
- Consistent error handling.
- Docstrings for important public interfaces.
- Formatting and linting.
- Dependency pinning where appropriate.

## AI engineering

- Ground every knowledge-based claim.
- Separate facts from interpretations.
- Validate all tool outputs.
- Use retrieval before interpretation.
- Avoid unnecessary multi-agent calls.
- Prevent infinite tool loops.
- Control context size.
- Track token usage.
- Make tool execution auditable.
- Handle hallucinations through evidence validation, not merely prompt wording.

## Development discipline

Before implementing a major component:

1. Inspect the existing repository.
2. Understand its conventions.
3. Review relevant documentation.
4. Identify dependencies.
5. Define interfaces.
6. Implement.
7. Test.
8. Document.

Do not overwrite working code without understanding it.

Do not perform an unnecessary complete rewrite.

---

# 18. ENVIRONMENT CONFIGURATION

Create a comprehensive `.env.example`.

Include variables only for services actually integrated.

Expected configuration categories:

- GROQ_API_KEY
- GROQ_MODEL
- DATABASE_URL
- AUTH configuration
- Embedding provider/model configuration
- Object storage configuration, if used
- Geocoding provider configuration
- Application URL
- JWT/session configuration, if required

Never commit `.env` or `.env.local`.

Use the Neon-generated environment variables rather than inventing connection strings.

Validate configuration at application startup.

---

# 19. DEVELOPMENT PHASES

Work in the following order.

## Phase 1 — Research and repository inspection

- Inspect the Vedic Astrology Toolkit.
- Inspect its license.
- Understand its public API.
- Investigate the 148-video playlist.
- Inspect available Neon skills.
- Verify Groq capabilities.
- Identify transcript access limitations.
- Finalize the architecture.

Deliver:

`docs/RESEARCH.md`

`docs/ARCHITECTURE.md`

`docs/KNOWLEDGE_INGESTION.md`

`docs/TOOLKIT_INTEGRATION.md`

## Phase 2 — Project foundation

- Initialize the application.
- Establish frontend/backend architecture.
- Configure Neon.
- Configure environment variables.
- Create database models.
- Implement migrations.
- Establish health checks.

## Phase 3 — Astrology engine

- Integrate the toolkit.
- Implement calculation adapters.
- Implement validation.
- Create deterministic tests.
- Validate output schemas.

## Phase 4 — Knowledge ingestion

- Discover playlist videos.
- Process accessible transcripts.
- Extract knowledge.
- Generate embeddings.
- Populate the knowledge base.
- Implement retrieval.
- Build ingestion administration.

Maintain a processing manifest so ingestion can resume after interruptions.

## Phase 5 — Agentic AI

- Integrate Groq.
- Build the orchestrator.
- Implement specialist modules.
- Implement tool calling.
- Integrate RAG.
- Implement evidence validation.
- Implement source citations.
- Implement conversational memory.

## Phase 6 — Frontend

- Build dashboard.
- Build assistant.
- Build birth profile workflow.
- Build Kundli explorer.
- Build Dasha explorer.
- Build Yoga explorer.
- Build transit explorer.
- Build knowledge library.
- Build report interface.

## Phase 7 — Testing and optimization

- Unit testing.
- Integration testing.
- End-to-end testing.
- Retrieval evaluation.
- Agent evaluation.
- Security review.
- Performance optimization.

## Phase 8 — Deployment readiness

- Verify environment configuration.
- Run migrations.
- Build frontend.
- Run backend.
- Test all integrated services.
- Document deployment.
- Document known limitations.

Do not skip phases simply to make the application appear complete sooner.

---

# 20. REQUIRED PROJECT DOCUMENTATION

Create:

- README.md
- PLAN.md
- ARCHITECTURE.md
- AGENTS.md
- CONTRIBUTING.md
- SECURITY.md
- .env.example

Inside `docs/`, create:

- RESEARCH.md
- SYSTEM_DESIGN.md
- DATABASE_DESIGN.md
- AGENT_DESIGN.md
- KNOWLEDGE_INGESTION.md
- TOOLKIT_INTEGRATION.md
- RAG_DESIGN.md
- API_REFERENCE.md
- TESTING_STRATEGY.md
- DEPLOYMENT.md
- LIMITATIONS.md

Maintain `PLAN.md` throughout development.

Track:

- Completed tasks.
- Pending tasks.
- Blocked tasks.
- Decisions.
- Known issues.
- Test results.

---

# 21. ACCEPTANCE CRITERIA

The project is complete only when the following are demonstrated.

1. The frontend runs successfully.
2. The backend runs successfully.
3. Neon PostgreSQL is connected.
4. Database migrations execute successfully.
5. Groq inference works through the backend.
6. The Vedic Astrology Toolkit is integrated.
7. At least one complete birth-chart calculation is tested end to end.
8. The RAG pipeline retrieves relevant knowledge.
9. Video references are attached to retrieved content.
10. The agent dynamically selects the appropriate tools.
11. Multi-turn conversations retain the correct birth profile.
12. Tool failures are handled gracefully.
13. Source-grounded responses are generated.
14. Sensitive information is properly isolated.
15. The frontend production build passes.
16. Backend tests pass.
17. Critical integration tests pass.
18. No fake or placeholder calculations appear in production flows.

For the 148-video ingestion, explicitly report how many videos were discovered, how many transcripts were accessible, how many were processed, and how many remain incomplete. Never represent a partially processed playlist as fully ingested.

---

# 22. FINAL EXECUTION INSTRUCTIONS

Start by examining the existing project directory and all relevant repository documentation.

Then inspect the external toolkit, playlist, Groq documentation, and installed Neon agent skills.

Do not begin by generating hundreds of files.

First establish the actual architecture and identify technical constraints.

Then implement the system incrementally.

Make reasonable engineering decisions independently, but ask me when an operation requires:

- Browser authentication.
- API credentials.
- Payment.
- An inaccessible external account.
- Explicit permission.
- A decision that cannot safely be inferred.

Do not ask me questions whose answers can be established by examining the repository or documentation.

Do not stop after producing a plan. Continue implementing until the acceptance criteria are met or a genuine external blocker prevents progress.

Do not claim that a feature is implemented unless its actual code and tests support that claim.

## Final report

At completion, provide:

1. What was built.
2. Final architecture.
3. Frontend and backend technologies.
4. Database schema.
5. Toolkit integration details.
6. Groq integration details.
7. Number of playlist videos discovered and processed.
8. Knowledge retrieval implementation.
9. Agent tools and orchestration workflow.
10. Security measures.
11. Commands executed.
12. Actual build and test output.
13. End-to-end verification results.
14. Outstanding issues.
15. Required manual configuration.
16. Known licensing and deployment considerations.

The objective is a functioning, maintainable, explainable Vedic Astrology Agentic AI platform—not a demonstration, mockup, or superficial chatbot.

Begin with Phase 1.