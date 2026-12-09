// Phone-sized check of the map picker dialog. OSM tiles and Nominatim are stubbed (no third-party traffic); the time zone
// lookup goes to the real local server. Looks at layout only: does the dialog fit, can the buttons be reached, what has focus.
const SHOTS = process.env.UI_SHOTS // optional folder: when set, screenshots are written there
const shot = (page, name) => (SHOTS ? page.screenshot({ path: `${SHOTS}/${name}.png` }) : undefined)
const PNG_1X1 = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', 'base64')
const PLACES = [
  { lat: '26.2968', lon: '73.0351', display_name: 'Jodhpur, Jodhpur District, Rajasthan, 342001, India' },
  { lat: '23.0225', lon: '72.5714', display_name: 'Ahmedabad, Ahmedabad City Taluka, Ahmedabad District, Gujarat, 380001, India' },
]
const SIZES = [[375, 667], [320, 568], [667, 375]]

export default async function run(page) {
  await page.route('https://tile.openstreetmap.org/**', route => route.fulfill({ status: 200, contentType: 'image/png', body: PNG_1X1 }))
  await page.route('https://nominatim.openstreetmap.org/**', route => route.fulfill({
    status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(PLACES),
  }))
  const out = { sizes: {}, failed: [] }
  const measure = () => page.evaluate(() => {
    const d = document.querySelector('dialog.mapdlg')
    const box = el => (el ? (b => ({ x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height) }))(el.getBoundingClientRect()) : null)
    const a = document.activeElement
    return {
      vw: innerWidth, vh: innerHeight, dialog: box(d),
      scroll: { h: d.scrollHeight, ch: d.clientHeight, w: d.scrollWidth, cw: d.clientWidth },
      canvas: box(d.querySelector('.mapcanvas')), use: box(d.querySelector('[data-act="use"]')), cancel: box(d.querySelector('[data-act="cancel"]')),
      input: box(d.querySelector('#mapQuery')), results: box(d.querySelector('.mapresults:not([hidden])')),
      active: a ? `${a.tagName.toLowerCase()}${a.id ? '#' + a.id : ''}${a.className ? '.' + String(a.className).split(/\s+/)[0] : ''}` : 'none',
    }
  })
  const verdict = (name, ok, detail) => { if (!ok) out.failed.push(`${name}: ${detail}`) }

  await page.waitForFunction(() => /knowledge items/.test(document.querySelector('#health').textContent))
  for (const [w, h] of SIZES) {
    const key = `${w}x${h}`
    await page.setViewportSize({ width: w, height: h })
    await page.locator('#birthFields [data-act="map"]').scrollIntoViewIfNeeded()
    await page.locator('#birthFields [data-act="map"]').click()
    await page.locator('dialog.mapdlg[open]').waitFor()
    await page.waitForTimeout(300)
    const opened = await measure()
    await page.locator('#mapQuery').fill('Jodhpur')
    await page.locator('#mapQuery').press('Enter')
    await page.locator('.mapresults li').first().waitFor()
    const withResults = await measure()
    await shot(page, `phone_${key}_results`)
    await page.locator('.mapresults li button').first().click()
    await page.waitForFunction(() => /time zone/.test(document.querySelector('.mapreadout').textContent) && !/looking up/.test(document.querySelector('.mapreadout').textContent))
    const chosen = await measure()
    await shot(page, `phone_${key}_chosen`)
    out.sizes[key] = { opened, withResults, chosen }

    for (const [stage, m] of [['opened', opened], ['results', withResults], ['chosen', chosen]]) {
      verdict(`${key} ${stage}: dialog inside the width`, m.dialog.x >= 0 && m.dialog.x + m.dialog.w <= m.vw, JSON.stringify(m.dialog))
      verdict(`${key} ${stage}: dialog inside the height`, m.dialog.y >= 0 && m.dialog.y + m.dialog.h <= m.vh, JSON.stringify(m.dialog))
      verdict(`${key} ${stage}: no sideways scrolling inside the dialog`, m.scroll.w <= m.scroll.cw, JSON.stringify(m.scroll))
      verdict(`${key} ${stage}: map at least 150px tall`, m.canvas.h >= 150, JSON.stringify(m.canvas))
    }
    // The buttons must be on screen without scrolling the dialog first, in every state and at every size.
    for (const [stage, m] of [['opened', opened], ['results', withResults], ['chosen', chosen]]) {
      for (const name of ['use', 'cancel']) {
        const b = m[name]
        verdict(`${key} ${stage}: ${name} button on screen`, b && b.y >= 0 && b.y + b.h <= m.vh && b.x >= 0 && b.x + b.w <= m.vw, JSON.stringify({ b, vh: m.vh }))
      }
    }
    // After choosing a search result, keyboard focus must not be lost to <body>.
    verdict(`${key}: focus lands on "Use this location" after choosing a result`, chosen.active === 'button.primary', chosen.active)
    verdict(`${key}: results inside the dialog width`, withResults.results && withResults.results.x >= withResults.dialog.x && withResults.results.x + withResults.results.w <= withResults.dialog.x + withResults.dialog.w, JSON.stringify(withResults.results))
    await page.locator('[data-act="cancel"]').click()
    await page.waitForFunction(() => !document.querySelector('dialog.mapdlg').open)
  }
  const compact = Object.fromEntries(Object.entries(out.sizes).map(([key, s]) => [key, {
    dialogHeight: s.chosen.dialog.h, scrollsBy: s.chosen.scroll.h - s.chosen.scroll.ch, useBottom: s.chosen.use.y + s.chosen.use.h, viewportHeight: s.chosen.vh,
  }]))
  return { failed: out.failed, compact }
}
