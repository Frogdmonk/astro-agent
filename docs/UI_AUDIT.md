# UI audit (2026-12-09)

Scope of this pass: Phase 1 (foundation) and Phase 2 (insight-first analysis). Later phases (chart explorer, dashboard,
saved readings) are deliberately not started.

## Current implementation

* A single page served by FastAPI from `backend/app/static/`: `index.html`, `app.css` (299 lines), vanilla ES modules in
  `js/` (`app.js` shell and settings, `chat.js` conversation, `evidence.js` drawer, `profiles.js` profile store,
  `profile-sheet.js` profile dialog, `markdown.js` safe markdown), plus `map-picker.js/.css` and vendored Leaflet. There is no
  build step and no framework, and the brief says to keep the stack, so everything below stays vanilla JS and CSS.
* Routing: none. One conversation page. The brief's Overview / Birth Chart / Readings / Saved Readings destinations do not
  exist yet, and the brief forbids navigation entries without working destinations, so the header gets no tabs in this pass.
* Data: the chat stream (`/api/chat`, NDJSON) delivers `stage`, `tool` (full tool result) and `answer` events. The
  `analyze_chart_topic` tool result already carries everything an insight-first view needs: houses with lords and
  knowledge grades, planets with dignity/strength/dispositors, links, supporting and weakening cues, contradictions,
  divisional confirmation, dasha windows, transits, knowledge gaps. The UI never needs to calculate astrology.

## Reusable and untouched

Kept as is: `profiles.js`, `profile-sheet.js`, `map-picker.*`, `markdown.js` (the safe renderer), the evidence drawer and
its technical JSON, the request/stream handling in `chat.js`, provider settings, all API contracts.

## Findings

| Area | Finding | Action |
|---|---|---|
| Analysis | The model's answer is one long markdown column; the calculated chart facts, the lecture grading, contradictions and dasha windows are only inside the "How this was reached" drawer | Phase 2: structured reading view built from the tool result (below) |
| Analysis | Contradicting chart factors are mentioned in prose only | Always-visible "Conflicting indicators" block |
| Analysis | Sources are a row of chips under the answer, with no title or what each lesson supports | Source list with lesson, timestamp, link and what it was used for |
| Layout | Content column fixed at 780px: no room for a contextual sidebar on wide screens | Wide reading layout with a secondary column, collapsing under 1100px |
| Layout | Header height is content-driven (profile chip changes it) | Fixed 64px header token |
| Tokens | Colours are hard-coded and the palette differs from the brief; no type scale or spacing tokens | One token set in `:root` (below) |
| Contrast | Secondary text `#645b4f` passes; the brief's `#817363` does not (4.30:1 on ivory, 3.88:1 on parchment). White on `#A96B27` is 4.36:1 | Secondary text `#6F6253` (5.5:1), button gold `#8F5A1F` (5.75:1), accent text `#8A5320`; `#A96B27` kept for borders, marks and large display only |
| Composer | Translucent gradient behind the composer lets scrolled content show through; context line wraps on phones | Opaque surface with a top rule; context line truncates cleanly |
| Composer | Retry exists only after an error ("Ask again") | Kept; suggested follow-ups stay below the reading |
| A11y | Details toggles are buttons with `aria-expanded` (good); the drawer takes focus (good); status is partly colour-only in the evidence list | Grade labels get text and a shape, not colour alone |
| Motion | `prefers-reduced-motion` already honoured | Kept; new expand/collapse respects it |
| Responsive | No horizontal overflow at 1366, 820 or 390 px (measured) | Re-measured after changes |

## Not in this pass

Birth chart explorer and divisional switching (Phase 3), context-aware composer and dynamic suggestions beyond what the
analysis data supports (Phase 4), overview dashboard, saved readings and history (Phase 5), nav tabs (when their pages exist).

## Results (Phase 1 and Phase 2)

Built: warm token set and type scale, fixed 64px header, opaque composer, and the insight-first topic reading
(`reading-model.js`, `reading.js`): key-fact tiles, summary before the full interpretation, conflicts shown up front,
"What shapes this reading" rows, sources with timestamps in a sidebar, technical details collapsed.
Every value on screen comes from the `analyze_chart_topic` tool result; nothing is drawn from placeholder data.

Verified: `reading_model.test.mjs` 10/10; `reading_flow.mjs` 44 passed / 0 failed at 1366, 820 and 390 px;
`chat_flow.mjs` 24 passed; Python suite 314 passed, ruff clean.

Bug found at the end and fixed: with "Full interpretation" opened, the implicit grid column of `.r-main` grew to its
content (1865px) and the text slid under the sidebar. The window-width overflow check could not see it, so
`reading_flow.mjs` now opens every section and checks nothing leaves its column (fails without the fix, passes with it).

Known limits: on tablet and phone the sidebar stacks under the main column and is not collapsible; `map_picker*.mjs`
scripts use stale selectors and need rewriting; no nav tabs, chart explorer or dashboard yet (later phases).
