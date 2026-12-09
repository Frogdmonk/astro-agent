# Leaflet 1.9.4 (vendored)

Map library behind the birthplace picker (`../../map-picker.js`).

- **Source:** the npm package `leaflet@1.9.4`. The tarball's SHA-512 integrity matched the registry's:
  `sha512-nxS1ynzJOmOlHp+iL3FyWqK89GtNL8U8rvlMOsQdTTssxZwCXh8N2NB3GDQOL+YR3XnWyZAxwQixURb+FA74PA==`
- **Licence:** BSD 2-Clause (`LICENSE`), compatible with this project's AGPL-3.0-or-later. Keep `LICENSE` with the code.
- **Files:** `leaflet.css`, `images/*.png` and `LICENSE` are byte-identical to the package. `leaflet.js` is the package's
  `dist/leaflet.js` with one change: the last line, `//# sourceMappingURL=leaflet.js.map`, was removed. The map file is not
  shipped here and has no embedded sources, so browser developer tools would only report a 404 for it.
  - published `dist/leaflet.js`: sha256 `db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a`
  - this `leaflet.js`: sha256 `dc71f8a6880bc3ca1bd9fa8dc5f1af48c702dc510b0a78240a07c5feed7ce935`
  - `leaflet.css`: sha256 `a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6`
- **Not included:** map tiles. They are requested from OpenStreetMap only when the map dialog is opened.

To update: `npm pack leaflet@<version>`, check the integrity against `npm view leaflet@<version> dist.integrity`, replace
these files, and update this note.
