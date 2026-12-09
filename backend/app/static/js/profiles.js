// Birth profiles: who the questions are about. Kept in memory; written to this browser's localStorage only when the
// user switches "Remember on this device" on, and wiped from it the moment they switch it off. Nothing here is sent
// anywhere: chat.js turns the active profile into the request's birth details, one question at a time.

const STORE_KEY = "jyotish.profiles.v1";
const NOON = "12:00"; // stands in for an unknown birth time; the profile is marked "unknown" so tools treat it so

/**
 * @typedef {{ label: string | null, latitude: number, longitude: number }} Place
 * @typedef {{ id: string, name: string, date: string, time: string, precision: "exact" | "approximate" | "unknown",
 *             place: Place, timezone: string, fold: 0 | 1 | null }} Profile
 */

const state = {
  /** @type {Profile[]} */ profiles: [],
  /** @type {string | null} */ activeId: null, // null: general questions, no chart
  /** @type {string | null} */ partnerId: null,
  /** @type {"" | "groom" | "bride"} */ role: "",
  remember: false,
};
const listeners = new Set();

function snapshot() {
  return { profiles: state.profiles, activeId: state.activeId, partnerId: state.partnerId, role: state.role };
}

function persist() {
  if (!state.remember) return;
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify(snapshot()));
  } catch (err) {
    // Storage full or blocked (private mode): the profiles still work for this visit; say so instead of failing.
    notify({ storageError: err.message });
    return;
  }
}

function notify(extra = {}) {
  for (const fn of listeners) fn({ ...snapshot(), remember: state.remember, ...extra });
}

function changed() {
  if (state.partnerId === state.activeId || !state.profiles.some(p => p.id === state.partnerId)) state.partnerId = null;
  if (!state.profiles.some(p => p.id === state.activeId)) state.activeId = null;
  persist();
  notify();
}

function isProfile(p) {
  return p && typeof p.id === "string" && typeof p.name === "string" && /^\d{4}-\d{2}-\d{2}$/.test(p.date)
    && /^\d{2}:\d{2}$/.test(p.time) && ["exact", "approximate", "unknown"].includes(p.precision)
    && p.place && Number.isFinite(p.place.latitude) && Number.isFinite(p.place.longitude)
    && typeof p.timezone === "string" && [0, 1, null].includes(p.fold ?? null);
}

/** Load what the user chose to remember on an earlier visit. Anything malformed is dropped, not guessed at. */
export function load() {
  let saved = null;
  try {
    saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
  } catch {
    saved = null; // unreadable data from an older version: start clean
  }
  if (!saved || !Array.isArray(saved.profiles)) return;
  state.remember = true;
  state.profiles = saved.profiles.filter(isProfile);
  state.activeId = saved.activeId ?? null;
  state.partnerId = saved.partnerId ?? null;
  state.role = ["groom", "bride"].includes(saved.role) ? saved.role : "";
  changed();
}

/** @param {(s: object) => void} fn called now and after every change */
export function subscribe(fn) {
  listeners.add(fn);
  fn({ ...snapshot(), remember: state.remember });
  return () => listeners.delete(fn);
}

export const profiles = () => state.profiles;
export const byId = id => state.profiles.find(p => p.id === id) || null;
export const active = () => byId(state.activeId);
export const partner = () => byId(state.partnerId);
export const role = () => state.role;
export const remembering = () => state.remember;

/** Add or replace a profile; a new one becomes the active one unless another is already active. */
export function save(profile) {
  const existing = state.profiles.findIndex(p => p.id === profile.id);
  state.profiles = existing >= 0
    ? state.profiles.map(p => (p.id === profile.id ? profile : p))
    : [...state.profiles, profile];
  if (!state.activeId) state.activeId = profile.id;
  changed();
}

export function remove(id) {
  state.profiles = state.profiles.filter(p => p.id !== id);
  changed();
}

export function setActive(id) { state.activeId = id; changed(); }
export function setPartner(id) { state.partnerId = id; changed(); }
export function setRole(value) { state.role = value; changed(); }

export function setRemember(on) {
  state.remember = on;
  if (on) persist();
  else localStorage.removeItem(STORE_KEY);
  notify();
}

export function newId() {
  return crypto.randomUUID ? crypto.randomUUID() : `p${Date.now()}${Math.random().toString(16).slice(2)}`;
}

/** The request's BirthDetails for a profile. An unknown time is sent as noon, marked "unknown". */
export function toBirthDetails(p) {
  const details = {
    local_datetime: `${p.date}T${p.precision === "unknown" ? NOON : p.time}:00`,
    timezone: p.timezone,
    latitude: p.place.latitude,
    longitude: p.place.longitude,
    place_name: p.place.label || null,
    time_precision: p.precision,
  };
  if (p.fold !== null && p.fold !== undefined) details.fold = p.fold;
  return details;
}

/** "8 Mar 1967 · 17:40" (or "time unknown"), formatted without any time-zone conversion. */
export function whenText(p) {
  const [y, m, d] = p.date.split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d)).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  if (p.precision === "unknown") return `${date} · time unknown`;
  return `${date} · ${p.precision === "approximate" ? "about " : ""}${p.time}`;
}

/** The first part of a place label ("Jodhpur, Rajasthan, India" -> "Jodhpur"), or the coordinates. */
export function placeShort(p) {
  if (p.place.label) return p.place.label.split(",")[0].trim();
  return `${p.place.latitude.toFixed(2)}, ${p.place.longitude.toFixed(2)}`;
}

export const BOOK_EXAMPLE = Object.freeze({
  name: "Book example 118", date: "1967-03-08", time: "17:40", precision: "exact",
  place: { label: "Rajasthan (book example 118)", latitude: 26.3, longitude: 73.0667 }, timezone: "Asia/Kolkata", fold: null,
});
