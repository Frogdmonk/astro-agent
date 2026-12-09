// The three-step "birth details" sheet: when, where, check. Resolves with a saved-ready profile, or null if cancelled.
// Nothing is guessed: the time zone comes from the pin (looked up on this machine) or the user, the UTC offset on the
// birth date comes from the server's tz database, and a clock time that a DST change skipped or repeated is surfaced.
import * as store from "./profiles.js";

const $ = id => document.getElementById(id);
const TITLES = ["When were they born?", "Where were they born?", "Check and save"];
const COORD_DECIMALS = 4;
const MIN_YEAR = 1800;
const MAX_YEAR = 2100;

/** @type {{ draft: object, step: number, resolve: Function, check: object | null, searchRun: number, zoneRun: number } | null} */
let ctx = null;
const ui = {};

async function postJSON(url, body) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  let data = null;
  try { data = await res.json(); } catch { data = null; } // an empty or non-JSON body: reported by status below
  return { ok: res.ok, status: res.status, data };
}

function detailText(data, fallback) {
  if (data && typeof data.detail === "string") return data.detail;
  if (data && Array.isArray(data.detail)) return data.detail.map(d => d.msg).join("; ");
  return fallback;
}

const hemi = (v, pos, neg) => `${Math.abs(v).toFixed(COORD_DECIMALS)}° ${v >= 0 ? pos : neg}`;
const precision = () => document.querySelector('input[name="prec"]:checked').value;

// ---------- reading the fields ----------

function readPlaceFields() {
  const lat = Number(ui.lat.value.trim()), lon = Number(ui.lon.value.trim());
  const valid = ui.lat.value.trim() !== "" && ui.lon.value.trim() !== "" && Number.isFinite(lat) && Number.isFinite(lon)
    && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
  return { valid, latitude: lat, longitude: lon, label: ui.label.value.trim() || null, zone: ui.zone.value.trim() };
}

function renderPlaceCard() {
  const p = readPlaceFields();
  ui.card.hidden = !p.valid;
  ui.mapBtn.textContent = p.valid ? "Adjust the spot on a map" : "Pick the spot on a map";
  if (!p.valid) return;
  ui.cardLabel.textContent = p.label || "Unnamed spot";
  ui.cardCoords.textContent = `${hemi(p.latitude, "N", "S")}, ${hemi(p.longitude, "E", "W")}`;
  ui.cardZone.textContent = p.zone ? `Time zone ${p.zone}` : "Time zone not set yet";
}

function setNote(text, bad = false) {
  ui.placeNote.textContent = text;
  ui.placeNote.classList.toggle("bad", bad);
}

// ---------- choosing a place ----------

function labelSentence(before, after) {
  if (after && before && before !== after) return `Place name changed from “${before}” to “${after}”.`;
  if (!after && before) return `The spot moved but the place name “${before}” was kept: change it by hand below if this is somewhere else.`;
  return "";
}

function zoneSentence(before, found) {
  if (!found) return before ? `No time zone was found at this spot, so ${before} was kept: check it.` : "No time zone was found at this spot (open water?): enter one by hand below.";
  const changed = before && before.toLowerCase() !== found.toLowerCase();
  return `${changed ? `Time zone changed from ${before} to ${found}.` : `Time zone ${found}.`} It comes from today's boundaries; the next step checks the offset on the birth date.`;
}

async function zoneAt(latitude, longitude) {
  const res = await postJSON("/api/timezone", { latitude, longitude });
  if (!res.ok) throw new Error(detailText(res.data, `HTTP ${res.status}`));
  return res.data.timezone ?? null;
}

/** Fill the fields from a search result or a map pin, and say what changed. */
async function applyPlace(pick, knownZone) {
  const run = ++ctx.zoneRun;
  const beforeLabel = ui.label.value.trim(), beforeZone = ui.zone.value.trim();
  ui.lat.value = pick.latitude.toFixed(COORD_DECIMALS);
  ui.lon.value = pick.longitude.toFixed(COORD_DECIMALS);
  if (pick.label) ui.label.value = pick.label;
  renderPlaceCard();
  const labelNote = labelSentence(beforeLabel, pick.label);
  let zone = knownZone;
  if (zone === undefined) {
    setNote(`${labelNote} Looking up the time zone…`.trim());
    try { zone = await zoneAt(pick.latitude, pick.longitude); } catch (err) {
      if (run === ctx.zoneRun) setNote(`${labelNote} The time zone could not be looked up (${err.message}): enter it by hand below.`.trim(), true);
      ui.adv.open = true;
      return;
    }
  }
  if (run !== ctx.zoneRun) return; // a newer pick has replaced this one
  if (zone) ui.zone.value = zone;
  else ui.adv.open = true;
  renderPlaceCard();
  setNote(`${labelNote} ${zoneSentence(beforeZone, zone)}`.trim(), !zone);
}

function showResults(places) {
  ui.results.replaceChildren(...places.map(place => {
    const li = document.createElement("li"), button = document.createElement("button");
    button.type = "button";
    button.textContent = place.label; // third-party text: never parsed as HTML
    button.addEventListener("click", () => {
      ui.results.replaceChildren();
      ui.status.textContent = "";
      applyPlace(place).then(() => ui.next.focus());
    });
    li.append(button);
    return li;
  }));
}

async function search() {
  const query = ui.query.value.trim();
  if (!query) { ui.status.textContent = "Type a town or city first."; return; }
  const run = ++ctx.searchRun;
  ui.searchBtn.disabled = true;
  ui.status.textContent = "Searching OpenStreetMap…";
  ui.results.replaceChildren();
  try {
    const places = await MapPicker.findPlaces(query);
    if (!ctx || run !== ctx.searchRun) return;
    if (places === null) ui.status.textContent = "The search service is busy. Wait a few seconds and try again.";
    else if (!places.length) ui.status.textContent = "No place found. Try the nearest larger town, or pick the spot on the map.";
    else { ui.status.textContent = `${places.length} found: choose one.`; showResults(places); }
  } catch (err) {
    if (ctx && run === ctx.searchRun) ui.status.textContent = `Search failed (${err.message}). Pick the spot on the map instead.`;
  } finally {
    if (ctx && run === ctx.searchRun) ui.searchBtn.disabled = false;
  }
}

async function pickOnMap() {
  const p = readPlaceFields();
  let pick;
  try {
    pick = await MapPicker.open({ title: ui.name.value.trim() || "Birthplace", latitude: p.latitude, longitude: p.longitude });
  } catch (err) {
    setNote(`The map could not be opened (${err.message}). Search above, or enter the coordinates by hand.`, true);
    return;
  }
  if (pick && ctx) await applyPlace(pick, pick.timezone ?? null);
}

// ---------- steps ----------

function show(step) {
  ctx.step = step;
  for (const section of ui.dialog.querySelectorAll("[data-step]")) section.hidden = Number(section.dataset.step) !== step;
  ui.stepNo.textContent = `Step ${step} of 3`;
  ui.title.textContent = TITLES[step - 1];
  ui.dialog.querySelectorAll(".dots span").forEach((dot, i) => dot.classList.toggle("on", i < step));
  ui.back.hidden = step === 1;
  ui.next.textContent = step === 3 ? "Save profile" : "Next";
  ui.next.disabled = false;
  ui.title.focus();
}

function checkWhen() {
  const date = ui.date.value, prec = precision();
  const year = Number(date.slice(0, 4));
  if (!date || year < MIN_YEAR || year > MAX_YEAR) return `Enter the date of birth (${MIN_YEAR}–${MAX_YEAR}).`;
  if (prec !== "unknown" && !/^\d{2}:\d{2}$/.test(ui.time.value)) return "Enter the time of birth, or choose “I don't know the time”.";
  return "";
}

async function checkWhere() {
  const p = readPlaceFields();
  if (!p.valid) return "Choose the birthplace: search for it, pick it on the map, or enter latitude and longitude by hand.";
  if (!p.zone) return "Enter the time zone of the birthplace (for example Asia/Kolkata).";
  const local = `${ui.date.value}T${precision() === "unknown" ? "12:00" : ui.time.value}:00`;
  const res = await postJSON("/api/local-time", { local_datetime: local, timezone: p.zone });
  if (res.status === 422) return `“${p.zone}” is not a time zone the server knows: use a name such as Asia/Kolkata.`;
  if (!res.ok) return `The time could not be checked (${detailText(res.data, `HTTP ${res.status}`)}). Try again.`;
  ctx.check = res.data;
  return "";
}

function summaryRow(term, value, note = "") {
  const dt = document.createElement("dt"), dd = document.createElement("dd");
  dt.textContent = term;
  dd.textContent = value;
  if (note) { const small = document.createElement("small"); small.textContent = note; dd.append(small); }
  return [dt, dd];
}

const PRECISION_NOTES = {
  exact: "",
  approximate: "Approximate: the rising sign, houses and divisional charts may be different.",
  unknown: "Unknown: noon is used, so the rising sign, houses and timing are not relied on.",
};

function foldChoice(value, offset, text) {
  const label = document.createElement("label"), input = document.createElement("input"), span = document.createElement("span");
  label.className = "choice";
  input.type = "radio"; input.name = "fold"; input.value = String(value);
  input.checked = ctx.draft.fold === value;
  input.addEventListener("change", () => { ui.next.disabled = false; });
  span.textContent = `UTC${offset}`;
  const small = document.createElement("small"); small.textContent = text; span.append(small);
  label.append(input, span);
  return label;
}

function renderOffset(p, time) {
  const { status, offsets } = ctx.check;
  ui.offsetBox.className = "callout";
  ui.foldBox.hidden = status !== "repeated";
  if (status === "ok") { ui.offsetBox.textContent = `On that date, ${time} in ${p.zone} was UTC${offsets[0]}.`; return; }
  if (status === "gap") {
    ui.offsetBox.classList.add("bad");
    ui.offsetBox.textContent = `In ${p.zone} the clocks jumped forward on that date, so ${time} never happened there. Go back and check the time or the time zone.`;
    ui.next.disabled = true;
    return;
  }
  ui.offsetBox.classList.add("warn");
  ui.offsetBox.textContent = `In ${p.zone} the clocks went back on that date, so ${time} happened twice. Which one was it?`;
  ui.foldChoices.replaceChildren(foldChoice(0, offsets[0], "The first time, before the clocks went back"),
                                 foldChoice(1, offsets[1], "The second time, after the clocks went back"));
  ui.next.disabled = ![0, 1].includes(ctx.draft.fold);
}

function renderCheck() {
  const p = readPlaceFields(), prec = precision();
  const time = prec === "unknown" ? "12:00 (time unknown)" : ui.time.value;
  const draft = { name: ui.name.value.trim() || "Me", date: ui.date.value, time: ui.time.value || "12:00", precision: prec };
  ui.summary.replaceChildren(
    ...summaryRow("Name", draft.name),
    ...summaryRow("Born", store.whenText(draft), PRECISION_NOTES[prec]),
    ...summaryRow("Place", p.label || "Unnamed spot", `${hemi(p.latitude, "N", "S")}, ${hemi(p.longitude, "E", "W")}`),
    ...summaryRow("Time zone", p.zone),
  );
  renderOffset(p, time);
  ui.remember.checked = store.remembering();
}

function buildProfile() {
  const p = readPlaceFields(), prec = precision();
  const fold = ctx.check.status === "repeated" ? Number(document.querySelector('input[name="fold"]:checked')?.value) : null;
  return {
    id: ctx.draft.id || store.newId(),
    name: ui.name.value.trim() || "Me",
    date: ui.date.value,
    time: prec === "unknown" ? "12:00" : ui.time.value,
    precision: prec,
    place: { label: p.label, latitude: Number(p.latitude.toFixed(COORD_DECIMALS)), longitude: Number(p.longitude.toFixed(COORD_DECIMALS)) },
    timezone: p.zone,
    fold: Number.isInteger(fold) ? fold : null,
  };
}

async function next() {
  const errBox = $(`err${ctx.step}`);
  errBox.textContent = "";
  if (ctx.step === 3) {
    if (ui.remember.checked !== store.remembering()) store.setRemember(ui.remember.checked);
    finish(buildProfile());
    return;
  }
  ui.next.disabled = true;
  const problem = ctx.step === 1 ? checkWhen() : await checkWhere();
  ui.next.disabled = false;
  if (problem) { errBox.textContent = problem; return; }
  show(ctx.step + 1);
  if (ctx.step === 3) renderCheck();
}

function finish(result) {
  if (!ctx) return;
  const { resolve } = ctx;
  ctx = null;
  if (ui.dialog.open) ui.dialog.close();
  resolve(result);
}

// ---------- opening ----------

function fill(profile) {
  ui.name.value = profile?.name || "";
  ui.date.value = profile?.date || "";
  ui.time.value = profile && profile.precision !== "unknown" ? profile.time : "";
  document.querySelector(`input[name="prec"][value="${profile?.precision || "exact"}"]`).checked = true;
  ui.label.value = profile?.place.label || "";
  ui.lat.value = profile ? String(profile.place.latitude) : "";
  ui.lon.value = profile ? String(profile.place.longitude) : "";
  ui.zone.value = profile?.timezone || "";
  ui.query.value = "";
  ui.results.replaceChildren();
  for (const id of ["err1", "err2", "err3"]) $(id).textContent = "";
  ui.status.textContent = "";
  setNote("");
  ui.adv.open = false;
  syncTimeField();
  renderPlaceCard();
}

function syncTimeField() {
  ui.time.disabled = precision() === "unknown";
}

/**
 * Open the sheet to add a profile, or to edit one.
 * @param {object | null} existing the profile to edit
 * @returns {Promise<object | null>} the profile to save, or null when cancelled
 */
export function openSheet(existing = null) {
  if (ctx) return Promise.resolve(null);
  return new Promise(resolve => {
    ctx = { draft: existing ? { ...existing } : { fold: null }, step: 1, resolve, check: null, searchRun: 0, zoneRun: 0 };
    fill(existing);
    ui.dialog.showModal();
    show(1);
  });
}

/** Find the sheet's elements and wire its controls. Call once, after the page has loaded. */
export function initSheet() {
  Object.assign(ui, {
    dialog: $("sheet"), stepNo: $("sheetStepNo"), title: $("sheetTitle"), back: $("sheetBack"), next: $("sheetNext"),
    name: $("pName"), date: $("pDate"), time: $("pTime"), query: $("placeQuery"), searchBtn: $("placeSearch"),
    status: $("placeStatus"), results: $("placeResults"), card: $("placeCard"), cardLabel: $("placeLabel"),
    cardCoords: $("placeCoords"), cardZone: $("placeZone"), placeNote: $("placeNote"), mapBtn: $("mapBtn"), adv: $("adv"),
    label: $("pLabel"), lat: $("pLat"), lon: $("pLon"), zone: $("pZone"), summary: $("summary"), offsetBox: $("offsetBox"),
    foldBox: $("foldBox"), foldChoices: $("foldChoices"), remember: $("pRemember"),
  });
  ui.next.addEventListener("click", next);
  ui.back.addEventListener("click", () => show(ctx.step - 1));
  $("sheetCancel").addEventListener("click", () => finish(null));
  ui.dialog.addEventListener("close", () => finish(null)); // Escape, or closed any other way
  ui.searchBtn.addEventListener("click", search);
  ui.query.addEventListener("keydown", ev => { if (ev.key === "Enter") { ev.preventDefault(); search(); } });
  ui.mapBtn.addEventListener("click", pickOnMap);
  for (const field of [ui.label, ui.lat, ui.lon, ui.zone]) field.addEventListener("input", () => { setNote(""); renderPlaceCard(); });
  for (const radio of document.querySelectorAll('input[name="prec"]')) radio.addEventListener("change", syncTimeField);
  for (const field of [ui.name, ui.date, ui.time]) {
    field.addEventListener("keydown", ev => { if (ev.key === "Enter") { ev.preventDefault(); next(); } });
  }
}
