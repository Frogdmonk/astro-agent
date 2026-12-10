# Browser checks for the local test page

These scripts drive the test page (`backend/app/static/index.html`) in a real headless Chromium and check the birthplace
map picker. `pytest` does not collect them and nothing runs them automatically. `pytest` covers the server side
(`tests/test_geo.py`, `tests/test_api.py`); these cover what only a browser can show: layout, focus, the dialog's
lifecycle, and what is requested from which origin. The Next.js frontend (Phase 6) is meant to replace the page, and its
Playwright tests should then replace these.

## Running them

Each file default-exports `async function run(page)` where `page` is a Playwright `Page`, and returns
`{ passed, failed }` (or, for `map_picker_phone.mjs`, `{ failed, compact }`). A non-empty `failed` is a failure.
They were written for the `browser-automation` runner, which drives patchright (a Playwright fork):

```sh
# terminal 1, from backend/
uv run uvicorn app.api.main:create_app --factory --host 127.0.0.1 --port 8000

# terminal 2: the runner loads the URL, then hands the page to the script
node <runner>/browser.mjs http://127.0.0.1:8000/ --script tests/ui/map_picker.mjs
```

Set `UI_SHOTS=<folder>` to have the scripts write screenshots there. Any runner that opens the URL and passes the page
to a default export will do. Two scripts call `page.evaluate(fn, undefined, undefined, false)` to read the page's own
JavaScript world, which is a patchright feature: with stock Playwright, drop the two middle arguments and the `false`.

The scripts stub OpenStreetMap inside the browser (`page.route`), so a run sends nothing to OpenStreetMap. The time zone
lookup (`POST /api/timezone`) is the real local endpoint, except where a script simulates a failure.

| Script | What it checks |
|---|---|
| `reading_flow.mjs` | The topic reading (Phase 2), 44 checks at desktop, tablet and phone, on a recorded real stream (`fixtures/career_book118.ndjson`): selected profile sent, summary before the full text, conflicts visible, keyboard toggling, timestamped source links, no sideways overflow, open sections stay inside their column, nothing trapped behind the composer, XSS-safe, general answers keep the classic layout. |
| `reading_model.test.mjs` | Pure-logic tests (`node --test tests/ui/reading_model.test.mjs`, no browser): the reading model, date text without timezone shifts, summary/full split that loses no text. |
| `map_picker.mjs` | The main flow, 47 checks. Nothing is requested from OSM before the dialog opens; tiles come only from `tile.openstreetmap.org`; click, drag, search, keyboard and Escape; fields, the status note and the changed-zone warning; a hostile place label is shown as text and runs no script; results drop down without resizing the dialog; focus lands on "Use this location" after a search pick; failure paths (zone lookup 500, search 429, empty, unreachable); the partner form; a clean console. |
| `map_picker_phone.mjs` | At 375×667, 320×568 and 667×375: the dialog fits, nothing scrolls sideways, "Cancel" and "Use this location" stay on screen in every state. |
| `map_picker_touch.mjs` | On a coarse pointer (emulated) the dialog opens on its heading so no keyboard covers the map; the search box is still tappable. |
| `map_picker_no_leaflet.mjs` | With `leaflet.js` blocked, no dead modal dialog is left open, and the form says the map could not be opened. |
| `map_picker_stale_search.mjs` | A search in flight when the dialog closes neither locks the Search button nor shows its answer in the next opening. |
| `map_picker_live.mjs` | **Manual only; it contacts the real OpenStreetMap tile server and Nominatim** (about twenty tiles and one search). Confirms CORS, the Referer being accepted and the response format. Do not run it routinely: both services allow light use only. |
