# Toolkit Integration Design

## Principle

The toolkit is the only source of astrological numbers. The rest of the app talks to a narrow adapter, never to `vedic_toolkit` internals.

```
agent tools (typed Pydantic)  ->  AstrologyEngine (Protocol)  ->  ToolkitAdapter  ->  vedic_toolkit
```

## Packaging decision

- `third_party/vedic-astrology-toolkit` is a **pruned, modified copy** (14.0 MB reduced to 243 KB; upstream commit pinned in `third_party/TOOLKIT_COMMIT`; changes listed in its `MODIFICATIONS.md`). It is installed into the backend venv as an editable path dependency under the distribution name `jyotish-engine-vendored` (import name stays `vedic_toolkit`).
- What is kept and why: the 17 calculation modules (every module reachable from `analysis`, `dashas`, `moola`, `electional`, `validation`, `decision_rules`; the package reads no data files), `LICENSE.txt` and `NOTICE` (AGPL obligations), `pyproject.toml`, `requirements.txt`, `INPUT_FORMATS.md` and `CALCULATION_PROFILE.md` (adapter reference), `examples/book_example_118.json` (golden input).
- What was removed: CLI, `cohort_validation`, the JS/WASM web app, upstream tests and audits, reports, screenshots, the clone's `.git`. Upstream's 225 tests are therefore not in this tree; to re-run them, clone upstream at the pinned commit. Our own golden tests cover the adapter.
- Pruning was verified: `chart`, `sensitivity`, `transits`, `solar_return`, Vimsottari depth 2, `moola.calculate` and `electional.comprehensive` output hashes are identical before and after, from a fresh Python 3.12 install.
- Do not edit toolkit calculation code. Behavioral fixes go in the adapter; bug reports go upstream. Any further change to this directory must be added to `MODIFICATIONS.md` (NOTICE clause c).
- AGPL: the repo ships `LICENSE` (AGPL-3.0-or-later), a `NOTICE` preserving the toolkit attribution, and an About screen in the UI that shows "Originally created by Chethan (https://github.com/chethandvg)" (NOTICE clause b). Product name must differ from the toolkit's trade names.

## Adapter contract (`backend/app/astrology/`)

| Agent tool | Adapter call | Notes |
|---|---|---|
| `calculate_kundli` | `analysis.chart(spec)` | returns a *trimmed* `KundliResult` (positions, houses, signs, nakshatra/pada, retrograde, panchanga, metadata). Raw JSON is not persisted whole |
| `get_divisional_chart` | slice of `chart()["divisional_charts"][f"D{n}"]` | reject unsupported `n` with `UnsupportedVargaError`; never synthesize |
| `get_vimshottari_dasha` | `dashas.vimsottari` + `astronomy.dated` (same composition as the CLI) | `depth` 0/1/2; expose `year_model` explicitly in output and in the user-facing text |
| `get_planetary_strengths` | `chart()["shadbala" / "vimsopaka" / "dignities" / "ashtakavarga"]` | keep each system in its own field; never sum or compare across systems |
| `detect_yogas` | `chart()["yogas"]` and `["yoga_review"]` | surface `met` / `not met` / `pending` separately; raw detection is not significance |
| `get_current_transits` | `analysis.transits(spec, at, varga)` | explicit `at` datetime with a UTC offset required (adapter rejects naive times). The toolkit itself returns the natal comparison: `house_from_natal_varga_asc`, `house_from_natal_varga_moon` (gochara from Moon), `aspected_natal_planets`, `aspected_natal_houses`, `SAV_points`. The adapter only renames and passes these through; it derives nothing. A named Sade Sati verdict is not computed by the toolkit and is not offered |
| `calculate_panchanga` | `chart()["panchanga"]` | |
| `check_birth_time_sensitivity` | `analysis.sensitivity` | |
| `get_tajaka_chart`, `screen_muhurta`, `rectify_birth_time` | `solar_return`, `electional.comprehensive`, `validation.rectify` | later phase, only after core flow works |
| `get_kuja_dosha` | `kuja.kuja_dosha(adapter.facts(...))` | ported from VedAstro (MIT); inputs are toolkit facts only. See `backend/app/astrology/VEDASTRO_PORT.md` |
| `match_compatibility` | `matching.match(groom_facts, bride_facts)` | ported from VedAstro (MIT); partner and roles come from the session. Same document |

## Calculations ported from VedAstro

The toolkit has no Kuja Dosha and no kuta matching. VedAstro's PyPI package is only an HTTP client for its server,
so it is not used. Its public C# source (MIT) was ported for those two gaps; see
[`backend/app/astrology/VEDASTRO_PORT.md`](../backend/app/astrology/VEDASTRO_PORT.md) for provenance, the deviations
from VedAstro's code, and its licence notice.

## Input mapping

`BirthDetails` (Pydantic) -> toolkit spec `{datetime, timezone, latitude, longitude, settings}`.

- Timezone is always an IANA name, never inferred silently. The test page's map picker fills it from the pin's coordinates through `POST /api/timezone` (offline `timezonefinder`); over open water, or for a zone `zoneinfo` does not know, the lookup answers `null` and the user must enter the zone by hand. The page tells the user when the pick changed the zone that was in the field.
- Local time validation uses `zoneinfo`: nonexistent local times (DST gap) are rejected; ambiguous times (DST fold) require the user to pick `fold=0|1` (the toolkit's `astronomy.local_time(value, time_zone, fold)` supports it).
- Historical zones are honored through `tzdata`; we never substitute today's offset.
- Time precision enum: `exact | approximate | unknown`. `unknown` blocks lagna/varga-dependent tools and permits Moon-sign-level or knowledge-only answers with a stated limitation.

## Determinism and audit

- Every call is wrapped in `CalculationRecord{tool, input_sha256 (from toolkit), settings, toolkit_version, commit, duration_ms}` and written to `calculation_metadata`.
- Results are cached by `(input_sha256, tool, args_hash)` in a small table (storage-conscious; TTL for transit results).
- Golden tests: the toolkit's Example 118 chart (1967-03-08 17:40 IST, 26.3N 73.0667E) is pinned. Expected values from the README (Lagna Leo 10°47', Moon Capricorn 24°10' Dhanishtha pada 1, etc.) become adapter tests, plus the adapter checks `input_sha256` stability across runs.
- CPU-bound calls run in a thread pool with a timeout; `chart()` takes a fraction of a second but `sensitivity` and `electional` can be long.

## Failure modes handled

| Case | Behavior |
|---|---|
| Toolkit raises `ValueError/KeyError/RuntimeError` | `CalculationError` with safe message; agent told the tool failed; no fabricated values |
| Varga not supported | `UnsupportedCalculation` |
| Missing optional key in output | Pydantic validation fails closed; reported as incomplete |
| Timeout | `CalculationTimeout`, no retry for deterministic errors |
