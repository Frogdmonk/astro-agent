# Modifications to the original work

This directory is a **modified, reduced copy** of the Vedic Astrology Toolkit.

Originally created by Chethan (https://github.com/chethandvg)
Original: https://github.com/chethandvg/vedic-astrology-toolkit, version 0.4.0, commit `93dc5897e667e485a1cfb73c990cc86d481d7f61`.
Licence: AGPL-3.0-or-later with additional terms (see `LICENSE.txt` and `NOTICE`, both unchanged).

This is not the original and is not endorsed by its author. Changes made (no calculation code was edited):

1. Removed files not needed at runtime: the CLI (`vedic_toolkit/__main__.py`), `vedic_toolkit/cohort_validation.py` (forecast-cohort statistics, used only by the CLI), the JavaScript/WASM web app, tests, audit and benchmark scripts, result/report files, screenshots, and all other examples and documents.
2. `pyproject.toml`: distribution renamed to `jyotish-engine-vendored` (version `0.4.0+subset`), removed the `readme` field and the `vedic-toolkit` console script (their targets were removed). The importable package name `vedic_toolkit` is unchanged.
3. Kept for reference: `INPUT_FORMATS.md`, `CALCULATION_PROFILE.md`, and `examples/book_example_118.json` (golden test input).

Verification: outputs of `chart`, `sensitivity`, `transits`, `solar_return`, Vimsottari depth 2, `moola.calculate` and `electional.comprehensive` for `book_example_118.json` hash identically before and after the removal.
