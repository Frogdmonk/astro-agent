// One light LIVE check of the map picker against the real OpenStreetMap tile server and Nominatim: a page load, about
// twenty tiles and a single place search. Nothing is stubbed. Used to confirm CORS, the Referer being accepted and the
// response format, and to look at the real map. Not part of the automated suite, so OSM is not hit on every test run.
const SHOTS = process.env.UI_SHOTS // optional folder: when set, screenshots are written there
const shot = (page, name) => (SHOTS ? page.screenshot({ path: `${SHOTS}/${name}.png` }) : undefined)

export default async function run(page) {
  const out = { tileStatuses: {}, problems: [] }
  page.on('response', r => {
    if (r.url().startsWith('https://tile.openstreetmap.org/')) out.tileStatuses[r.status()] = (out.tileStatuses[r.status()] || 0) + 1
    if (r.url().startsWith('https://nominatim.openstreetmap.org/')) out.nominatim = { status: r.status(), cors: r.headers()['access-control-allow-origin'] }
  })
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') out.problems.push(`${m.type()}: ${m.text()}`) })
  page.on('pageerror', e => out.problems.push(`pageerror: ${e.message}`))

  const $ = sel => page.locator(sel)
  const readout = async () => (await $('.mapreadout').textContent()).trim()
  const settled = () => page.waitForFunction(() => {
    const t = document.querySelector('.mapreadout')?.textContent || ''
    return /time zone|lookup unavailable/.test(t) && !/looking up/.test(t)
  })

  await page.waitForFunction(() => /knowledge items/.test(document.querySelector('#health').textContent))
  await $('#loadExample').click()
  await $('#birthFields [data-act="map"]').click()
  await $('dialog.mapdlg[open]').waitFor()
  await page.waitForFunction(() => document.querySelectorAll('.leaflet-tile-loaded').length >= 4, null, { timeout: 20000 })
  await settled()
  out.openedWith = await readout()
  out.tileNoteAfterOpen = (await $('.mapnote').textContent()).trim()
  await shot(page, "live_1_open")

  await $('#mapQuery').fill('Jodhpur')
  await $('#mapQuery').press('Enter')
  await page.waitForFunction(() => document.querySelectorAll('.mapresults li').length > 0 || /unavailable|No place|busy/.test(document.querySelector('.mapnote').textContent), null, { timeout: 20000 })
  out.results = await $('.mapresults li button').allTextContents()
  out.noteAfterSearch = (await $('.mapnote').textContent()).trim()
  await shot(page, "live_2_results")

  if (out.results.length) {
    await $('.mapresults li button').first().click()
    await settled()
    await page.waitForFunction(() => document.querySelectorAll('.leaflet-tile-loaded').length >= 4, null, { timeout: 20000 })
    out.chosen = await readout()
    await shot(page, "live_3_chosen")
    await $('[data-act="use"]').click()
    await page.waitForFunction(() => /Set from the map/.test(document.querySelector('#birthFields [data-role="mapStatus"]').textContent) && document.querySelector('#birthFields [data-k="place_name"]').value !== 'Book example 118 (Rajasthan)')
    out.fields = {
      latitude: await $('#birthFields [data-k="latitude"]').inputValue(),
      longitude: await $('#birthFields [data-k="longitude"]').inputValue(),
      timezone: await $('#birthFields [data-k="timezone"]').inputValue(),
      place_name: await $('#birthFields [data-k="place_name"]').inputValue(),
    }
    out.status = (await $('#birthFields [data-role="mapStatus"]').textContent()).trim()
  }
  return out
}
