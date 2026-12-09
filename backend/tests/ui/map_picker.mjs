// Drives the birthplace map picker end to end. OpenStreetMap tiles and Nominatim are stubbed inside the browser, so this
// run sends nothing to OpenStreetMap; /api/timezone is the real local endpoint except where a failure is simulated.
// Run: node <skill-dir>/browser.mjs http://127.0.0.1:8000/ --script tests/ui/map_picker.mjs
const SHOTS = process.env.UI_SHOTS // optional folder: when set, screenshots are written there
const shot = (page, name) => (SHOTS ? page.screenshot({ path: `${SHOTS}/${name}.png` }) : undefined)
const PNG_1X1 = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', 'base64')
const PLACES = [
  { lat: '27.7172453', lon: '85.3239605', display_name: 'Kathmandu, Bagmati Province, Nepal' },
  { lat: '99', lon: '0', display_name: 'Impossible latitude: must be ignored' },
  { lat: '12.9767936', lon: '77.590082', display_name: '<img src=x onerror=alert(1)>Bengaluru, India' },
]

export default async function run(page) {
  const checks = []
  const check = (name, ok, detail = '') => checks.push({ name, ok: !!ok, detail: String(detail) })
  const osm = []
  const problems = []
  const alerts = []
  const bad = []
  let zoneMode = 'real' // real | fail | slow
  let searchMode = 'ok' // ok | busy | empty | down
  let searched = null

  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') problems.push(`${m.type()}: ${m.text()}`) })
  page.on('pageerror', e => problems.push(`pageerror: ${e.message}`))
  page.on('dialog', d => { alerts.push(d.message()); d.dismiss() })
  page.on('response', r => {
    if (r.status() >= 400 && !/nominatim|\/api\/timezone/.test(r.url())) bad.push(`${r.status()} ${r.url()}`)
  })

  await page.route('https://tile.openstreetmap.org/**', route => {
    osm.push(route.request().url())
    return route.fulfill({ status: 200, contentType: 'image/png', body: PNG_1X1 })
  })
  await page.route('https://nominatim.openstreetmap.org/search**', route => {
    searched = new URL(route.request().url()).searchParams
    const cors = { 'access-control-allow-origin': '*' }
    if (searchMode === 'busy') return route.fulfill({ status: 429, headers: cors, body: 'slow down' })
    if (searchMode === 'down') return route.abort('failed')
    const body = searchMode === 'empty' ? [] : PLACES
    return route.fulfill({ status: 200, contentType: 'application/json', headers: cors, body: JSON.stringify(body) })
  })
  await page.route('**/api/timezone', async route => {
    if (zoneMode === 'fail') return route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"boom"}' })
    if (zoneMode === 'slow') await new Promise(r => setTimeout(r, 700))
    return route.continue()
  })

  const $ = sel => page.locator(sel)
  const readout = async () => (await $('.mapreadout').textContent()).trim()
  const noteText = async () => (await $('.mapnote').textContent()).trim()
  const val = (box, k) => $(`${box} [data-k="${k}"]`).inputValue()
  const status = async box => ({
    hidden: await $(`${box} [data-role="mapStatus"]`).isHidden(),
    text: (await $(`${box} [data-role="mapStatus"]`).textContent()).trim(),
  })
  const settled = () => page.waitForFunction(() => {
    const t = document.querySelector('.mapreadout')?.textContent || ''
    return /time zone|lookup unavailable/.test(t) && !/looking up/.test(t)
  })
  const closed = () => page.waitForFunction(() => !document.querySelector('dialog.mapdlg').open)
  // "Use this location" closes the dialog at once, but the page fills the form a moment later (after the close event),
  // and always rewrites the status note: wait for that, or the fields are read too early.
  const useAndWait = async box => {
    const note = `${box} [data-role="mapStatus"]`
    const previous = await $(note).textContent()
    await $('[data-act="use"]').click()
    await closed()
    await page.waitForFunction(([sel, prev]) => { const el = document.querySelector(sel); return !el.hidden && el.textContent !== prev }, [note, previous])
  }
  const openFor = async box => { await $(`${box} [data-act="map"]`).click(); await $('dialog.mapdlg[open]').waitFor() }
  const clickMap = async (fx, fy) => {
    const b = await $('.mapcanvas').boundingBox()
    await $('.mapcanvas').click({ position: { x: b.width * fx, y: b.height * fy } })
  }
  const snapshot = async box => ({ lat: await val(box, 'latitude'), lon: await val(box, 'longitude'), tz: await val(box, 'timezone'), place: await val(box, 'place_name') })

  await page.waitForFunction(() => /knowledge items/.test(document.querySelector('#health').textContent))
  check('no request to OpenStreetMap before the map is opened', osm.length === 0, osm.length)
  check('map button present in both forms', (await $('[data-act="map"]').count()) === 2)

  // 1. Click on the starting view (India) for the birth profile.
  await openFor('#birthFields')
  check('dialog is modal', await $('dialog.mapdlg').evaluate(d => d.matches(':modal')))
  check('heading names the profile', (await $('#mapTitle').textContent()) === 'Pick the birthplace · Birth profile', await $('#mapTitle').textContent())
  check('hint shown and Use disabled before any pin', (await readout()) === 'Click the map to place the pin.' && (await $('[data-act="use"]').isDisabled()))
  check('the search box has focus on open (mouse and keyboard users)', (await page.evaluate(() => document.activeElement && document.activeElement.id)) === 'mapQuery')
  await $('.leaflet-container').waitFor()
  await page.waitForFunction(() => document.querySelectorAll('.leaflet-tile-loaded').length > 0)
  const size = await $('.mapcanvas').boundingBox()
  check('map has a usable size', size.width > 300 && size.height > 200, JSON.stringify(size))
  check('tiles come from tile.openstreetmap.org once opened', osm.length > 0 && osm.every(u => /^https:\/\/tile\.openstreetmap\.org\/\d+\/\d+\/\d+\.png$/.test(u)), osm[0])
  check('attribution is visible', /OpenStreetMap/.test(await $('.leaflet-control-attribution').innerText()))
  await clickMap(0.5, 0.35)
  await settled()
  const first = await readout()
  check('pin readout has coordinates and the zone', /° N, .*° E · time zone Asia\/Kolkata$/.test(first), first)
  check('Use enabled once the zone is known', await $('[data-act="use"]').isEnabled())
  check('clicking the map does not move focus to Use', !(await $('[data-act="use"]').evaluate(b => document.activeElement === b)))
  await shot(page, 'map_dialog')
  await useAndWait('#birthFields')
  let birth = await snapshot('#birthFields')
  check('fields hold 4-decimal coordinates', /^\d+\.\d{4}$/.test(birth.lat) && /^\d+\.\d{4}$/.test(birth.lon), JSON.stringify(birth))
  check('time zone filled from the pin', birth.tz === 'Asia/Kolkata', birth.tz)
  let st = await status('#birthFields')
  check('status says what was set', !st.hidden && st.text.startsWith('Set from the map:') && st.text.endsWith('Time zone Asia/Kolkata.'), st.text)

  // 2. Reopen: the pin comes from the fields. Escape must change nothing.
  await openFor('#birthFields')
  await settled()
  check('reopening shows the pin from the fields', /time zone Asia\/Kolkata/.test(await readout()), await readout())
  await page.keyboard.press('Escape')
  await closed()
  await page.waitForTimeout(400) // long enough for a (wrong) late fill to show up
  check('Escape leaves the fields alone', JSON.stringify(await snapshot('#birthFields')) === JSON.stringify(birth))

  // 3. Search, choose a result, Use: coordinates, zone and the place name all follow, and the changes are announced.
  await openFor('#birthFields')
  const heightBeforeSearch = (await $('dialog.mapdlg').boundingBox()).height
  await $('#mapQuery').fill('Kathmandu')
  await $('#mapQuery').press('Enter')
  await page.waitForFunction(() => document.querySelectorAll('.mapresults li').length > 0)
  check('query sent as typed with the documented parameters', searched.get('q') === 'Kathmandu' && searched.get('format') === 'jsonv2' && searched.get('limit') === '5' && searched.get('accept-language') === 'en', searched.toString())
  const items = await $('.mapresults li button').allTextContents()
  check('impossible latitude from the service is ignored', items.length === 2, JSON.stringify(items))
  check('third-party label is shown as text, not markup', items[1].includes('<img src=x onerror=alert(1)>') && (await $('.mapresults img').count()) === 0, items[1])
  check('no script ran', alerts.length === 0, alerts.join('|'))
  await shot(page, 'map_dialog_results')
  const dlgBox = await $('dialog.mapdlg').boundingBox()
  const overlay = (await $('.mapresults').evaluate(el => getComputedStyle(el).position)) === 'absolute'
  check('results drop down over the map; the dialog grows by at most the one-line note', overlay && dlgBox.height - heightBeforeSearch < 40, `${heightBeforeSearch} -> ${dlgBox.height}, overlay=${overlay}`)
  const viewport = page.viewportSize()
  check('the dialog, with its buttons, fits in the window', dlgBox.y >= 0 && dlgBox.y + dlgBox.height <= viewport.height, JSON.stringify({ dlgBox, viewport }))
  await $('.mapresults li button').first().click()
  await settled()
  const chosen = await readout()
  check('chosen place is described with label, coordinates and zone', chosen === 'Kathmandu, Bagmati Province, Nepal · 27.7172° N, 85.3240° E · time zone Asia/Kathmandu', chosen)
  check('focus moves to Use once the chosen place is ready, not lost to <body>', await $('[data-act="use"]').evaluate(b => document.activeElement === b), await page.evaluate(() => document.activeElement && document.activeElement.tagName))
  await useAndWait('#birthFields')
  birth = await snapshot('#birthFields')
  check('coordinates, zone and place name filled', birth.lat === '27.7172' && birth.lon === '85.3240' && birth.tz === 'Asia/Kathmandu' && birth.place === 'Kathmandu, Bagmati Province, Nepal', JSON.stringify(birth))
  st = await status('#birthFields')
  check('status announces the changed time zone', st.text.includes('Time zone changed from Asia/Kolkata to Asia/Kathmandu'), st.text)

  // 4. Drag the pin of a searched place: the label no longer applies, so the place name must not be overwritten.
  await $('#birthFields [data-k="place_name"]').fill('')
  await openFor('#birthFields')
  await $('#mapQuery').fill('Kathmandu')
  await $('#mapQuery').press('Enter')
  await page.waitForFunction(() => document.querySelectorAll('.mapresults li').length > 0)
  await $('.mapresults li button').first().click()
  await settled()
  const pin = await $('.leaflet-marker-icon').boundingBox()
  await page.mouse.move(pin.x + pin.width / 2, pin.y + pin.height / 2)
  await page.mouse.down()
  await page.mouse.move(pin.x + pin.width / 2 + 60, pin.y + pin.height / 2 + 30, { steps: 8 })
  await page.mouse.up()
  await page.waitForFunction(() => !/Kathmandu, Bagmati/.test(document.querySelector('.mapreadout').textContent))
  await settled()
  check('dragging moves the pin and drops the search label', !(await readout()).includes('Kathmandu, Bagmati') && /° N/.test(await readout()), await readout())
  await useAndWait('#birthFields')
  check('place name left untouched after a dragged pin', (await val('#birthFields', 'place_name')) === '', await val('#birthFields', 'place_name'))

  // 5. Keyboard: pan with the arrow keys, Enter drops the pin at the centre.
  await openFor('#birthFields')
  await settled()
  const before = await readout()
  await $('.mapcanvas').focus()
  // Leaflet ignores arrow keys while a pan animation is running, so wait between presses like a real typist would.
  for (let i = 0; i < 3; i++) { await page.keyboard.press('ArrowRight'); await page.waitForTimeout(450) }
  await page.keyboard.press('Enter')
  await page.waitForTimeout(1000)
  await settled()
  const afterKeys = await readout()
  check('Enter on the focused map places the pin at the new centre', afterKeys !== before && /time zone/.test(afterKeys), `${before}  =>  ${afterKeys}`)
  await page.keyboard.press('Escape')
  await closed()

  // 6. Failure paths. The browser logs one console error per simulated failed request; everything before must be clean.
  check('no console errors or warnings during normal use', problems.length === 0, problems.join(' | '))
  const normalUseProblems = problems.length
  zoneMode = 'fail'
  await openFor('#birthFields')
  await clickMap(0.3, 0.3)
  await settled()
  check('zone lookup failure is shown and the pin is still usable', /lookup unavailable \(HTTP 500\)/.test(await readout()) && (await $('[data-act="use"]').isEnabled()), await readout())
  const tzBefore = await val('#birthFields', 'timezone')
  await useAndWait('#birthFields')
  st = await status('#birthFields')
  check('existing time zone kept and the user told to check it', (await val('#birthFields', 'timezone')) === tzBefore && st.text.includes('so the one in the field was kept'), st.text)

  zoneMode = 'slow'
  await openFor('#birthFields')
  await clickMap(0.3, 0.3)
  check('Use stays disabled while the zone is being looked up', await $('[data-act="use"]').isDisabled())
  await settled()
  check('Use enabled when the answer arrives', await $('[data-act="use"]').isEnabled())
  await page.keyboard.press('Escape')
  await closed()
  zoneMode = 'real'

  searchMode = 'busy'
  await openFor('#birthFields')
  await $('#mapQuery').fill('anywhere'); await $('#mapQuery').press('Enter')
  await page.waitForFunction(() => /busy/.test(document.querySelector('.mapnote').textContent))
  check('a rate-limited search says so', /busy/.test(await noteText()), await noteText())
  searchMode = 'empty'
  await $('#mapQuery').fill('zzzz'); await $('#mapQuery').press('Enter')
  await page.waitForFunction(() => /No place found/.test(document.querySelector('.mapnote').textContent))
  check('an empty search says so', (await noteText()).includes('No place found for “zzzz”'), await noteText())
  searchMode = 'down'
  await $('#mapQuery').fill('nowhere'); await $('#mapQuery').press('Enter')
  await page.waitForFunction(() => /unavailable/.test(document.querySelector('.mapnote').textContent))
  check('an unreachable search says so and points to the map', /unavailable.*Click the map instead/.test(await noteText()), await noteText())
  check('the search button is usable again afterwards', await $('.mapsearch button').isEnabled())
  searchMode = 'ok'
  await page.keyboard.press('Escape')
  await closed()

  // 7. The partner form is independent of the birth form.
  const birthKept = await snapshot('#birthFields')
  await $('details.box > summary').click()
  await openFor('#partnerFields')
  check('heading names the partner profile', (await $('#mapTitle').textContent()) === 'Pick the birthplace · Partner profile', await $('#mapTitle').textContent())
  await clickMap(0.5, 0.35)
  await settled()
  await useAndWait('#partnerFields')
  const partner = await snapshot('#partnerFields')
  check('partner fields filled', /^\d+\.\d{4}$/.test(partner.lat) && partner.tz === 'Asia/Kolkata', JSON.stringify(partner))
  check('birth fields untouched by the partner pick', JSON.stringify(await snapshot('#birthFields')) === JSON.stringify(birthKept))

  // 8. Typing in a coordinate makes the "set from the map" note stale, so it goes away.
  check('note visible before editing', !(await status('#partnerFields')).hidden)
  await $('#partnerFields [data-k="latitude"]').fill('28.6139')
  check('editing a coordinate hides the note', (await status('#partnerFields')).hidden)

  const simulated = problems.slice(normalUseProblems)
  check('only the four simulated failures were logged', simulated.length === 4 && simulated.every(p => /^error: Failed to load resource/.test(p)), simulated.join(' | '))
  check('no failed page assets', bad.length === 0, bad.join(' | '))
  check('no script ran from third-party text', alerts.length === 0, alerts.join('|'))

  const failed = checks.filter(c => !c.ok)
  return { passed: checks.length - failed.length, failed, osmTilesRequested: osm.length, firstReadout: first }
}
