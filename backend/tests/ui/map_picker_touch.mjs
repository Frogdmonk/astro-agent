// A touch device (coarse pointer) must not get the keyboard popped up over the map the moment the dialog opens.
// The coarse pointer is emulated by overriding matchMedia before the page scripts run; OSM is stubbed.
const PNG_1X1 = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', 'base64')

export default async function run(page) {
  const results = []
  const check = (name, ok, detail = '') => results.push({ name, ok: !!ok, detail: ok ? '' : String(detail) })
  await page.route('https://tile.openstreetmap.org/**', route => route.fulfill({ status: 200, contentType: 'image/png', body: PNG_1X1 }))
  await page.addInitScript(() => {
    const real = window.matchMedia.bind(window)
    window.matchMedia = query => (/pointer:\s*coarse/.test(query)
      ? { matches: true, media: query, onchange: null, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, dispatchEvent: () => false }
      : real(query))
  })
  await page.reload()
  await page.waitForFunction(() => /knowledge items/.test(document.querySelector('#health').textContent))
  // The fourth argument (isolatedContext = false) runs it in the page's own world: patchright's default isolated world
  // has its own, real matchMedia.
  const coarse = await page.evaluate(() => matchMedia('(pointer: coarse)').matches, undefined, undefined, false)
  check('the coarse-pointer emulation is in effect', coarse === true, coarse)

  const active = () => page.evaluate(() => { const a = document.activeElement; return a ? `${a.tagName.toLowerCase()}${a.id ? '#' + a.id : ''}` : 'none' })
  await page.locator('#birthFields [data-act="map"]').click()
  await page.locator('dialog.mapdlg[open]').waitFor()
  check('a touch device starts on the dialog heading, so no keyboard pops up', (await active()) === 'h2#mapTitle', await active())
  await page.locator('#mapQuery').click()
  check('the search box can still be tapped and then has focus', (await active()) === 'input#mapQuery', await active())
  await page.locator('[data-act="cancel"]').click()
  await page.waitForFunction(() => !document.querySelector('dialog.mapdlg').open)
  await page.locator('#birthFields [data-act="map"]').click()
  await page.locator('dialog.mapdlg[open]').waitFor()
  check('reopening starts on the heading again', (await active()) === 'h2#mapTitle', await active())
  return { passed: results.filter(r => r.ok).length, failed: results.filter(r => !r.ok) }
}
