// The topic reading in a real browser: structure, keyboard use of the sections, no horizontal overflow, nothing hidden
// behind the composer, at desktop, tablet and phone widths. /api/chat is replaced by a recorded stream (public book
// example chart), so no model quota is used and nothing leaves the machine. Run from backend/:
//   node <runner>/browser.mjs http://127.0.0.1:8000/ --script tests/ui/reading_flow.mjs
// Set UI_SHOTS=<folder> to write screenshots.
import fs from "node:fs";
const SHOTS = process.env.UI_SHOTS ? process.env.UI_SHOTS.replace(/[\/]?$/, "/") : null;
const STREAM = fs.readFileSync(new URL("./fixtures/career_book118.ndjson", import.meta.url), "utf8");
const PROFILE = { profiles: [{ id: "p1", name: "Asha", date: "1967-03-08", time: "17:40", precision: "exact",
  place: { label: "Rajasthan (book example 118)", latitude: 26.3, longitude: 73.0667 }, timezone: "Asia/Kolkata", fold: null }], activeId: "p1", partnerId: null, role: "" };
const SIZES = [["desktop", 1366, 860], ["tablet", 820, 1100], ["phone", 390, 800]];

export default async function run(page) {
  const out = { checks: {}, errors: [] };
  const ok = (name, cond) => { out.checks[name] = Boolean(cond); };
  let sent = null;
  await page.route("**/api/chat", r => { sent = JSON.parse(r.request().postData()); r.fulfill({ contentType: "application/x-ndjson", body: STREAM }); });
  page.on("pageerror", e => out.errors.push(String(e)));
  page.on("console", m => { if (m.type() === "error") out.errors.push(m.text()); });
  await page.evaluate(s => localStorage.setItem("jyotish.profiles.v1", JSON.stringify(s)), PROFILE);

  for (const [label, w, h] of SIZES) {
    await page.setViewportSize({ width: w, height: h });
    await page.reload();
    await page.waitForSelector("#suggest .chip");
    await page.fill("#input", "Analyse my career");
    await page.keyboard.press("Enter");
    await page.waitForSelector(".reading");
    const k = `${label}: `;
    ok(k + "request carried the selected profile's birth details", sent && sent.birth && sent.birth.timezone === "Asia/Kolkata");
    ok(k + "title", (await page.textContent(".reading h2")) === "Career analysis");
    ok(k + "summary shown before the full interpretation", await page.isVisible(".r-lead") && !(await page.evaluate(() => document.querySelector(".r-full").open)));
    ok(k + "conflicting indicators visible without opening anything", await page.isVisible(".r-conflicts") && (await page.textContent(".r-conflicts")).includes("Weakens"));
    ok(k + "three key facts", (await page.locator(".r-facts li").count()) === 3);

    // sections open from the keyboard
    const summary = page.locator(".r-row > summary").nth(1); // "Planetary strength"
    await summary.focus();
    const before = await page.evaluate(() => document.activeElement.closest("details").open);
    await page.keyboard.press("Enter");
    const after = await page.evaluate(() => document.activeElement.closest("details").open);
    ok(k + "Enter toggles a section", before !== after);
    ok(k + "focus ring is visible on the section header", await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== "none"));

    // with every section open, nothing may outgrow its column (it once slid under the sidebar)
    await page.evaluate(() => document.querySelectorAll(".reading details").forEach(d => { d.open = true; }));
    const spill = await page.evaluate(() => {
      const col = document.querySelector(".r-main").getBoundingClientRect().right;
      return [...document.querySelectorAll(".r-main *")].filter(el => el.getBoundingClientRect().right > col + 1).length;
    });
    ok(k + "open sections stay inside their column", spill === 0);

    // sources are real, https, timestamped video links
    const links = await page.$$eval(".r-sources a", as => as.map(a => a.href));
    ok(k + "every source links to a timestamped video", links.length > 0 && links.every(u => u.startsWith("https://www.youtube.com/watch") && /[?&]t=\d+s/.test(u)));
    ok(k + "current period lists dated dasha lords", (await page.textContent(".r-side")).includes("Mahadasha") && /\d{4}/.test(await page.textContent(".r-side")));

    // layout
    const geo = await page.evaluate(() => {
      const r = s => document.querySelector(s).getBoundingClientRect();
      const wide = [...document.querySelectorAll("body *")].filter(el => el.getBoundingClientRect().right > innerWidth + 1).length;
      return { docW: document.documentElement.scrollWidth, winW: innerWidth, wide, side: r(".r-side"), main: r(".r-main"), head: r(".top"), composer: r("#composer") };
    });
    ok(k + "no horizontal overflow", geo.docW <= geo.winW && geo.wide === 0);
    ok(k + "header is the fixed height", Math.round(geo.head.height) === 64 || w <= 640);
    if (w >= 1100) ok(k + "sidebar sits beside the main column", geo.side.left >= geo.main.right - 1);
    else ok(k + "sidebar stacks under the main column", geo.side.top >= geo.main.bottom - 1 || geo.side.left < geo.main.right);

    // the last thing in the log can be scrolled clear of the composer
    await page.evaluate(() => { const l = document.querySelector("#log"); l.scrollTop = l.scrollHeight; });
    const gap = await page.evaluate(() => { const last = document.querySelector("#log").lastElementChild.getBoundingClientRect(), c = document.querySelector("#composer").getBoundingClientRect(); return c.top - last.bottom; });
    ok(k + "nothing is trapped behind the composer", gap >= -1);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}reading_${label}.png` });
  }

  // a general answer keeps the classic layout
  await page.route("**/api/chat", r => r.fulfill({ contentType: "application/x-ndjson", body: JSON.stringify({ type: "answer", text: "## The fifth house\nChildren and learning.", citations: { verified: [], unverified: [] }, model: "t", usage: {} }) + "\n" }), { times: 1 });
  await page.setViewportSize({ width: 1366, height: 860 });
  await page.reload();
  await page.waitForSelector("#suggest .chip");
  await page.fill("#input", "What is the fifth house?");
  await page.keyboard.press("Enter");
  await page.waitForSelector(".answer h3");
  ok("a non-topic answer is not turned into a reading", (await page.locator(".reading").count()) === 0);
  ok("page errors", out.errors.length === 0);
  out.failed = Object.entries(out.checks).filter(([, v]) => !v).map(([n]) => n);
  out.passed = Object.values(out.checks).filter(Boolean).length;
  return out;
}
