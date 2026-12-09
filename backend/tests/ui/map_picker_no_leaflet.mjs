// If the vendored Leaflet cannot be loaded, the picker must fail visibly and leave the form usable: no dead, half-open dialog.
// The script is blocked before the page loads, so the page is reloaded after the route is installed. OSM is stubbed.
export default async function run(page) {
  const results = []
  const check = (name, ok, detail = '') => results.push({ name, ok: !!ok, detail: ok ? '' : String(detail) })
  await page.route('**/static/vendor/leaflet/leaflet.js', route => route.abort())
  await page.route('https://tile.openstreetmap.org/**', route => route.abort())
  await page.reload()
  await page.waitForFunction(() => /knowledge items/.test(document.querySelector('#health').textContent))
  const lib = await page.evaluate(() => typeof L, undefined, undefined, false)
  check('Leaflet really is missing in this run', lib === 'undefined', lib)

  await page.locator('#birthFields [data-act="map"]').click()
  await page.waitForTimeout(500)
  const open = await page.evaluate(() => Boolean(document.querySelector('dialog.mapdlg')?.open))
  check('no half-open dialog is left behind', open === false, 'the dialog is still open')
  const status = page.locator('#birthFields [data-role="mapStatus"]')
  check('the form says the map could not be opened', (await status.isVisible()) && /could not be opened/.test(await status.textContent()), await status.textContent())
  check('the form stays usable', await page.locator('#birthFields [data-k="latitude"]').isEditable())
  // And a second attempt behaves the same way instead of throwing or stacking dialogs.
  let second = 'clicked'
  try {
    await page.locator('#birthFields [data-act="map"]').click({ timeout: 3000 })
  } catch {
    second = 'blocked: the first, broken dialog is still modal over the page'
  }
  await page.waitForTimeout(300)
  check('a second attempt is possible and leaves no dialog either', second === 'clicked' && (await page.evaluate(() => document.querySelectorAll('dialog.mapdlg[open]').length)) === 0, second)
  return { passed: results.filter(r => r.ok).length, failed: results.filter(r => !r.ok) }
}
