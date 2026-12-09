# Calculations ported from VedAstro

## Why a port and not the `vedastro` package

`vedastro` on PyPI (checked: 1.23.34) contains no calculation code. Each of its 682 `Calculate.*` methods POSTs the
birth time and coordinates to `https://vedastro.zaishi.net/api/Calculate`. Using it would send every user's birth
details to a third party, cap us at 5 requests per minute on the free tier (one request per value), make results
depend on a server we do not control, and run `pip install --upgrade vedastro` on every import. The vedic toolkit
already covers most of VedAstro's catalogue locally, so only the gaps were ported, as plain Python over the
toolkit's chart facts. (Decision recorded in `PLAN.md`, 2026-12-08.)

## Source

- Repository: https://github.com/VedAstro/VedAstro, commit `4d14da8ae07560d5a4d8ba95ea6f5f5cf997e298` (2026-10-05).
- File: `Library/Logic/Factory/MatchReportFactory.cs`, plus `Library/Logic/Calculate/Core.cs`
  (`BirthVarna`, `CountFromSignToSign`, `CountFromConstellationToConstellation`, `PlanetRelationshipWithSign`).
- Licence: MIT (full text below). The public repository does not contain most of the server-side `Calculate`
  methods (e.g. `KalaSarpaYoga`, `IsGocharaObstructed`), so those could not be ported.

| Our code | VedAstro source |
|---|---|
| `kuja.py` `kuja_dosha` | `KujaDosa` → `getTotalDosaScore`, `getDosaScoreForPlanet` |
| `matching.py` | `Mahendra`, `NadiKuta`, `GunaKuta`, `Varna`, `YoniKuta`, `VedhaKuta`, `Rajju`, `VasyaKuta`, `GrahaMaitram`, `RasiKuta`, `StreeDeergha`, `DinaKuta`, `LagnaAndHouse7Good`, `KujaDosa.interpretScore`, `HandleExceptions`, `CalculateTotalPoints` |

Inputs come from the vedic toolkit through `adapter.py`: Moon sign and nakshatra, whole-sign houses, sign lords
(`core.LORDS`), natural friendships (`core.FRIENDS`/`core.ENEMIES`) and compound relationships
(`core.compound_relation`).

### The Yoni table

`YoniKutaAnimalFromConstellation` (nakshatra → animal and gender) is not in the public repository, and published
tables disagree on several genders. The table in `matching.py` was obtained from VedAstro's own API on 2026-12-08
with 27 requests whose only content was a nakshatra name (no personal data).

## Deviations from the VedAstro code

1. **Graha Maitram, same lord.** VedAstro sets "full" when both Moon signs share a lord, then a following `if/else`
   chain overwrites it with Bad. Ported as Good, which is what its own comment states.
2. **Kuja Dosha cancellation 2.7.** The quoted rule cancels the dosha when Mars is conjunct Jupiter *or* the Moon;
   the code requires both (`&&`). Ported as *or*.
3. **Dina Kuta.** The quoted rule counts the groom's *nakshatra* from the bride's; the code counts *signs*. Ported
   as nakshatras.
4. **Kuja Dosha "exalted" branch dropped.** It sits after an exhaustive own/friend/neutral/enemy chain and can never
   run in VedAstro; it is omitted instead of carried as dead code.
5. **Houses.** VedAstro uses longitude-based bhavas; we use the toolkit's whole-sign houses, like the rest of the
   app. Results can differ for a planet near a bhava boundary.
6. **Conjunction** is taken as "same sign" (VedAstro's `IsPlanetConjunctWithPlanet` is not public).
7. **Node debilitation** uses the toolkit's dignity table (VedAstro's `IsPlanetDebilitated` is not public).
8. **Wording.** VedAstro's result text includes fear-based predictions (death of a spouse or in-law, poverty, loss
   of children). The product forbids presenting outcomes that way (`claude.md` §11), so results state only the
   structural finding (which group, which count, which rule) and its classification. Interpretation comes from the
   lecture knowledge base, cited.

## Not ported

- `BadConstellations`: its findings are fear-based in-law predictions and it does not contribute to the score.
- `SexEnergy`: depends on `CalculateHoroscope`, which is not public.
- Embeddings/ML, Prasna Marga chapters, earthquake, numerology, Pancha Pakshi, LLM/chat helpers: outside scope, or
  interpretive text rather than calculation.

## Scoring convention

VedAstro awards each of the eight scored kutas all or nothing (Dina 3, Gana 6, Nadi 8, Rasi 7, Graha Maitram 5,
Vasya 2, Varna 1, Yoni 4; total 36) and reports a percentage rounded to the nearest 5. Most Indian matching
software uses graded Ashtakoota points instead, so these totals are not comparable with a "guna milan" score from
elsewhere. The tool output says so.

## VedAstro licence

```
The MIT License

Copyright (c) 2014–2022 VedAstro @ VedAstro.org

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```
