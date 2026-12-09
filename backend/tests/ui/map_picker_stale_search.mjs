// A place search that is still in flight when the dialog is closed must not leak into the next opening, and must not
// leave the Search button locked. Nominatim is stubbed with a slow answer; tiles are stubbed; nothing leaves the machine.
const PNG_1X1 = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', 'base64')
const SLOW_MS = 1500

export default async function run(page) {
  const results = []
  const check = (name, ok, detail = '') => results.push({ name, ok: !!ok, detail: ok ? '' : String(detail) })
  let searches = 0
  await page.route('https://tile.openstreetmap.org/**', route => route.fulfill({ status: 200, contentType: 'image/png', body: PNG_1X1 }))
  await page.route('https://nominatim.openstreetmap.org/**', async route => {
    searches += 1
    await new Promise(resolve => setTimeout(resolve, SLOW_MS))
    await route.fulfill({
      status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' },
      body: JSON.stringify([{ lat: '27.7172', lon: '85.324', display_name: 'Kathmandu, Nepal' }]),
    })
  })
  await page.waitForFunction(() => /knowledge items/.test(document.querySelector('#health').textContent))

  await page.locator('#birthFields [data-act="map"]').click()
  await page.locator('dialog.mapdlg[open]').waitFor()
  await page.locator('#mapQuery').fill('Kathmandu')
  await page.locator('#mapQuery').press('Enter')
  await page.waitForFunction(() => /Searching/.test(document.querySelector('.mapnote').textContent))
  await page.locator('[data-act="cancel"]').click() // close while the answer is still on its way
  await page.waitForFunction(() => !document.querySelector('dialog.mapdlg').open)

  await page.locator('#birthFields [data-act="map"]').click()
  await page.locator('dialog.mapdlg[open]').waitFor()
  check('the reopened dialog starts clean (no note, no results)', (await page.locator('.mapnote').isHidden()) && (await page.locator('.mapresults li').count()) === 0)
  check('Search is usable straight after reopening', await page.locator('.mapsearch button').isEnabled())

  await page.waitForTimeout(SLOW_MS + 700) // the old answer arrives now
  check('the old answer does not show up in the reopened dialog', (await page.locator('.mapresults li').count()) === 0, await page.locator('.mapresults li').allTextContents())
  check('and does not write a note either', await page.locator('.mapnote').isHidden(), await page.locator('.mapnote').textContent())
  check('Search is still usable after the old answer arrived', await page.locator('.mapsearch button').isEnabled())

  // A search started in the new opening still works normally.
  await page.locator('#mapQuery').fill('Kathmandu')
  await page.locator('#mapQuery').press('Enter')
  await page.locator('.mapresults li').first().waitFor({ timeout: SLOW_MS + 3000 })
  check('a fresh search in the new opening returns its results', (await page.locator('.mapresults li').count()) === 1)
  check('exactly two searches were sent (the abandoned one and the fresh one)', searches === 2, searches)
  return { passed: results.filter(r => r.ok).length, failed: results.filter(r => !r.ok) }
}
