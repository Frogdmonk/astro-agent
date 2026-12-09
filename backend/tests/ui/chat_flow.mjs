// The chat page end to end: the three-step profile sheet (search, zone, offset, repeated hour), a stubbed chat answer
// (citations, unverified warning, follow-ups, evidence drawer), what the request carries, and the phone layout.
// Stubs OpenStreetMap and /api/chat inside the browser, so nothing leaves the machine and no model quota is used.
const SHOTS = process.env.UI_SHOTS ? process.env.UI_SHOTS.replace(/[\/]?$/, "/") : null;
const shot = (page, name) => (SHOTS ? page.screenshot({ path: SHOTS + name }) : null);
const ANSWER = [
  { type: "stage", id: "plan", label: "Planning which tools to use", status: "active" },
  { type: "stage", id: "plan", label: "Planning which tools to use", status: "done" },
  { type: "tool", name: "calculate_kundli", arguments: {}, reason: "The ascendant needs the birth chart.", ok: true, duration_ms: 41, cached: false,
    result: { ascendant: "Taurus" } },
  { type: "tool", name: "search_knowledge", arguments: { query: "ascendant" }, reason: "Find the lesson on the lagna.", ok: true, duration_ms: 12, cached: false,
    result: { evidence: [{ title: "Lagna basics", doc_type: "concept", grounding: "transcript", reasons: ["matches ascendant"],
      sources: [{ lesson_seq: 12, url: "https://www.youtube.com/watch?v=abc123", timestamp: "12:34" }] }] } },
  { type: "answer", text: "## Your ascendant\nYour ascendant is **Taurus** (Lesson 12, 12:34).\n\n| Factor | Value |\n|---|---|\n| Lagna | Taurus |\n\nSee Lesson 99.",
    citations: { verified: [12], unverified: [99] }, model: "test-model", usage: { total_tokens: 321 } },
];

export default async function run(page) {
  const out = { checks: {}, errors: [] };
  const ok = (name, cond) => { out.checks[name] = Boolean(cond); };
  let chatBody = null;
  await page.route("https://*.tile.openstreetmap.org/**", r => r.abort());
  await page.route("https://nominatim.openstreetmap.org/**", r => r.fulfill({ contentType: "application/json",
    body: JSON.stringify([{ lat: "26.2389", lon: "73.0243", display_name: "Jodhpur, Rajasthan, India" }]) }));
  await page.route("**/api/chat", r => { chatBody = JSON.parse(r.request().postData());
    r.fulfill({ contentType: "application/x-ndjson", body: ANSWER.map(e => JSON.stringify(e)).join("\n") + "\n" }); });
  page.on("pageerror", e => out.errors.push(String(e)));
  page.on("console", m => { if (m.type() === "error") out.errors.push(m.text()); });

  await page.setViewportSize({ width: 1366, height: 860 });
  await page.reload();
  await page.waitForSelector("#suggest .chip");
  await shot(page, "new_desktop_empty.png");
  ok("welcome cta visible with no profile", await page.isVisible("#welcomeCta"));
  ok("general context line", (await page.textContent("#context")).includes("General question"));

  // Step 1
  await page.click("#addFirst");
  await page.waitForSelector("#sheet[open]");
  ok("step 1 title focused", await page.evaluate(() => document.activeElement.id) === "sheetTitle");
  await page.click("#sheetNext");
  ok("empty date is refused", (await page.textContent("#err1")).includes("date of birth"));
  await page.fill("#pName", "Asha");
  await page.fill("#pDate", "1990-05-15");
  await page.fill("#pTime", "06:30");
  await page.click("#sheetNext");
  // Step 2
  await page.waitForSelector('[data-step="2"]:not([hidden])');
  await page.fill("#placeQuery", "Jodhpur");
  await page.press("#placeQuery", "Enter");
  await page.waitForSelector("#placeResults button");
  await page.click("#placeResults button");
  await page.waitForFunction(() => document.getElementById("placeZone").textContent.includes("Asia/Kolkata"));
  ok("place card label", (await page.textContent("#placeLabel")).includes("Jodhpur"));
  ok("focus moves to Next after choosing", await page.evaluate(() => document.activeElement.id) === "sheetNext");
  await shot(page, "new_sheet_step2.png");
  await page.click("#sheetNext");
  // Step 3
  await page.waitForSelector('[data-step="3"]:not([hidden])');
  await page.waitForFunction(() => document.getElementById("offsetBox").textContent.length > 0);
  ok("offset shown", (await page.textContent("#offsetBox")).includes("UTC+05:30"));
  ok("remember off by default", !(await page.isChecked("#pRemember")));
  await shot(page, "new_sheet_step3.png");
  await page.click("#sheetNext");
  await page.waitForFunction(() => !document.getElementById("sheet").open);
  ok("chip shows Asha", (await page.textContent("#whoChip .name")) === "Asha");
  ok("nothing in localStorage", await page.evaluate(() => localStorage.length) === 0);
  ok("chart suggestions", (await page.textContent("#suggest")).includes("What is my ascendant?"));

  // Chat
  await page.click("#suggest .chip >> text=What is my ascendant?");
  await page.waitForSelector(".answer h3");
  ok("request carries birth", chatBody && chatBody.birth && chatBody.birth.local_datetime === "1990-05-15T06:30:00"
    && chatBody.birth.timezone === "Asia/Kolkata" && chatBody.birth.time_precision === "exact");
  ok("name is not sent", !JSON.stringify(chatBody).includes("Asha"));
  ok("cite links to timestamp", (await page.getAttribute("a.cite", "href")) === "https://www.youtube.com/watch?v=abc123&t=754s");
  ok("unverified warned", (await page.textContent(".warn-line")).includes("99"));
  ok("followups", (await page.$$(".followups .chip")).length > 0);
  ok("progress settled", (await page.textContent(".progress .label")).startsWith("Done"));
  ok("progress counts tools", (await page.textContent(".progress .label")).includes("2 tools"));
  await page.click(".ev-btn");
  await page.waitForSelector("#drawer:not([hidden])");
  ok("drawer lists tools", (await page.$$("#drawerBody .tool")).length === 2);
  await shot(page, "new_desktop_answer.png");
  await page.keyboard.press("Escape");
  ok("escape closes drawer", await page.isHidden("#drawer"));

  // Phone
  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, "new_phone_answer.png");
  ok("no sideways overflow on a phone", await page.evaluate(() => { const l = document.getElementById("log"); return l.scrollWidth <= l.clientWidth && document.querySelector(".card").getBoundingClientRect().right <= innerWidth; }));
  await page.click("#whoChip");
  await page.waitForSelector("#profileMenu:not([hidden])");
  await shot(page, "new_phone_menu.png");

  // Repeated hour via manual entry
  await page.click("#profileMenu >> text=+ Add someone");
  await page.waitForSelector("#sheet[open]");
  await page.fill("#pName", "Sam");
  await page.fill("#pDate", "2021-11-07");
  await page.fill("#pTime", "01:30");
  await page.click("#sheetNext");
  await page.click("#adv summary");
  await page.fill("#pLat", "40.7128"); await page.fill("#pLon", "-74.006"); await page.fill("#pZone", "America/New_York");
  await page.click("#sheetNext");
  await page.waitForSelector("#foldBox:not([hidden])");
  ok("save blocked until fold chosen", await page.isDisabled("#sheetNext"));
  await shot(page, "new_phone_fold.png");
  await page.click('input[name="fold"][value="1"]');
  ok("save enabled after choice", await page.isEnabled("#sheetNext"));
  await page.click("#sheetNext");
  await page.waitForFunction(() => !document.getElementById("sheet").open);
  ok("conversation reset marker", (await page.textContent("#log")).includes("Earlier answers are not reused"));
  out.passed = Object.entries(out.checks).filter(([, v]) => v).map(([k]) => k);
  out.failed = Object.entries(out.checks).filter(([, v]) => !v).map(([k]) => k);
  return out;
}
