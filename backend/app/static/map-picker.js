"use strict";
/*
 * Birthplace picker: a dialog with an OpenStreetMap map. Click the map or drag the pin, press Enter to drop the pin at the
 * centre, or search for a place by name. open() resolves with { latitude, longitude, timezone, label }, or with null if
 * the user cancels. timezone is null when none could be determined; label is set only for a pin chosen from a search.
 *
 * What leaves this machine, and only once the dialog is opened: the map tiles in view are requested from
 * tile.openstreetmap.org, so OpenStreetMap can see which area is on screen (a birthplace already in the form included),
 * and a search sends just the typed text to nominatim.openstreetmap.org. The time zone is looked up by our own server
 * (POST /api/timezone) from local data, so no third party is sent the coordinates themselves.
 */
const MapPicker = (() => {
  const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
  const SEARCH_URL = "https://nominatim.openstreetmap.org/search";
  const ATTRIBUTION =
    '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';
  const START_VIEW = { center: [22.5, 79], zoom: 4 }; // India, the home of Vedic astrology, until there is a pin
  const MIN_ZOOM = 2;
  const MAX_ZOOM = 19;
  const PIN_ZOOM = 10;
  const WORLD_BOUNDS = [[-85.06, -180], [85.06, 180]]; // Web Mercator ends near 85 degrees
  const COORD_DECIMALS = 4; // about 11 m, far finer than a birthplace needs
  const MAX_RESULTS = 5;
  const PLACE_NAME_MAX = 200; // BirthDetails.place_name allows 200 characters
  const SEARCH_TIMEOUT_MS = 10000;
  const LOOKUP_TIMEOUT_MS = 5000;
  const HINT = "Click the map to place the pin.";
  // Static markup only: nothing from the page or the network is ever interpolated into it.
  const MARKUP = `
    <h2 id="mapTitle" tabindex="-1">Pick the birthplace</h2>
    <div class="mapsearchbox">
      <form class="mapsearch" role="search">
        <label for="mapQuery">Search for a place</label>
        <div class="mapsearch-row">
          <input id="mapQuery" type="text" inputmode="search" enterkeyhint="search" autocomplete="off" spellcheck="false"
                 placeholder="Town or city, e.g. Jodhpur">
          <button type="submit" class="ghost">Search</button>
        </div>
      </form>
      <ul class="mapresults" aria-label="Search results" hidden></ul>
    </div>
    <div class="mapcanvas" tabindex="0" role="group" aria-label="Map" aria-describedby="mapHelp"></div>
    <p class="maphelp" id="mapHelp">Click the map to place the pin, or drag the pin to adjust it. Keyboard: arrow keys move
      the map, + and &minus; zoom, Enter places the pin at the centre.</p>
    <p class="mapfine">Map and place search by OpenStreetMap contributors. Opening the map requests the tiles for the area
      shown from openstreetmap.org, so OpenStreetMap can see roughly where you are looking, including a birthplace already
      in the form. Searching sends the text you typed to nominatim.openstreetmap.org. Your birth date and time are never
      sent to either, and the time zone is looked up on this machine.</p>
    <div class="mapfooter">
      <p class="mapreadout" role="status"></p>
      <p class="mapnote" role="status" hidden></p>
      <div class="mapactions">
        <button type="button" class="ghost" data-act="cancel">Cancel</button>
        <button type="button" class="primary" data-act="use" disabled>Use this location</button>
      </div>
    </div>`;

  let dialog = null;
  let map = null;
  let marker = null;
  let ui = null;
  let current = null; // the pin: { latitude, longitude, label, timezone }
  let lookupId = 0; // lets a newer pin ignore a late time zone answer for an older one
  let searching = false;
  let searchToken = 0; // lets the answer to a search abandoned by closing the dialog be ignored
  let finish = null; // settles the promise returned by open()

  const isCoordinate = (lat, lon) =>
    Number.isFinite(lat) && Number.isFinite(lon) && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
  const roundCoord = value => Number(value.toFixed(COORD_DECIMALS));
  const hemisphere = (value, positive, negative) =>
    `${Math.abs(value).toFixed(COORD_DECIMALS)}° ${value >= 0 ? positive : negative}`;

  function build() {
    dialog = document.createElement("dialog");
    dialog.className = "mapdlg";
    dialog.setAttribute("aria-labelledby", "mapTitle");
    dialog.innerHTML = MARKUP;
    document.body.append(dialog);
    const find = selector => dialog.querySelector(selector);
    ui = {
      title: find("#mapTitle"), form: find(".mapsearch"), query: find("#mapQuery"), searchButton: find(".mapsearch button"),
      results: find(".mapresults"), canvas: find(".mapcanvas"), readout: find(".mapreadout"), note: find(".mapnote"),
      use: find('[data-act="use"]'), cancel: find('[data-act="cancel"]'),
    };
    ui.form.addEventListener("submit", ev => { ev.preventDefault(); search(ui.query.value); });
    ui.cancel.addEventListener("click", () => dialog.close("cancel"));
    ui.use.addEventListener("click", () => dialog.close("use"));
    dialog.addEventListener("close", settle);
  }

  function ensureMap() {
    if (map) { map.invalidateSize(); return; } // the dialog was hidden, so Leaflet's idea of its size may be stale
    // Leaflet's own credit links to leafletjs.com without opening a new tab, which would navigate away from the chat
    // and lose it; Leaflet is credited in the page's About text instead, and the OpenStreetMap credit stays on the map.
    map = L.map(ui.canvas, { minZoom: MIN_ZOOM, maxBounds: WORLD_BOUNDS, maxBoundsViscosity: 1, attributionControl: false });
    L.control.attribution({ prefix: false }).addTo(map);
    map.setView(START_VIEW.center, START_VIEW.zoom);
    const tiles = L.tileLayer(TILE_URL, { maxZoom: MAX_ZOOM, noWrap: true, attribution: ATTRIBUTION }).addTo(map);
    tiles.once("tileerror", () =>
      note("The map tiles could not be loaded: check the connection. You can still type the coordinates in the form."));
    map.on("click", ev => place(ev.latlng));
    ui.canvas.addEventListener("keydown", ev => {
      // Not when the key was pressed on the pin itself: Leaflet already treats that as a click on the pin.
      if (ev.key === "Enter" && ev.target === ui.canvas) { ev.preventDefault(); place(map.getCenter()); }
    });
  }

  function note(text) {
    ui.note.textContent = text;
    ui.note.hidden = !text;
  }

  function describe(point, zoneText) {
    const where = `${hemisphere(point.latitude, "N", "S")}, ${hemisphere(point.longitude, "E", "W")}`;
    ui.readout.textContent = `${point.label ? `${point.label} · ` : ""}${where} · ${zoneText}`;
  }

  function place(latlng, label = null, focusUse = false) {
    const point = latlng.wrap(); // never a longitude outside -180..180, whichever world copy was clicked
    current = { latitude: roundCoord(point.lat), longitude: roundCoord(point.lng), label, timezone: null };
    if (marker) {
      marker.setLatLng(point);
    } else {
      marker = L.marker(point, { draggable: true, title: "Birthplace pin: drag to adjust", alt: "Birthplace pin" }).addTo(map);
      marker.on("dragend", () => place(marker.getLatLng())); // a moved pin no longer matches a searched label
    }
    ui.use.disabled = true; // until the time zone answer is in, so "Use" never returns a half-known pin
    describe(current, "looking up the time zone…");
    lookupZone(current, focusUse);
  }

  async function lookupZone(point, focusUse) {
    const id = ++lookupId;
    let text;
    try {
      const res = await fetch("/api/timezone", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ latitude: point.latitude, longitude: point.longitude }),
        signal: AbortSignal.timeout(LOOKUP_TIMEOUT_MS),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      point.timezone = (await res.json()).timezone ?? null;
      text = point.timezone ? `time zone ${point.timezone}` : "no time zone here (open water?): enter one by hand";
    } catch (err) {
      text = `time zone lookup unavailable (${err.message}): enter it by hand`;
    }
    if (id !== lookupId) return; // a newer pin has taken over
    describe(point, text);
    ui.use.disabled = false;
    if (focusUse) ui.use.focus(); // the next step after picking a search result, whose button is gone by now
  }

  // Third-party data is never trusted blindly. Number() would turn null, "" or "0x10" into a coordinate, so only plain
  // decimal text is accepted.
  const DECIMAL = /^-?\d{1,3}(\.\d+)?$/;
  const parseDegrees = value => (typeof value === "string" && DECIMAL.test(value.trim()) ? Number(value) : NaN);
  // Cut by characters, not UTF-16 units, so an emoji or other astral character is never split in half.
  const clip = (text, max) => Array.from(String(text).toWellFormed ? String(text).toWellFormed() : String(text)).slice(0, max).join("");

  function toPlace(item) {
    if (!item || typeof item !== "object") return null;
    const latitude = parseDegrees(item.lat);
    const longitude = parseDegrees(item.lon);
    if (!isCoordinate(latitude, longitude)) return null;
    return { latitude, longitude, label: clip(item.display_name || "", PLACE_NAME_MAX) };
  }

  /** Asks Nominatim. Resolves with the usable places, or null when it says it is busy (HTTP 429); throws on any other failure. */
  async function fetchPlaces(query) {
    const params = new URLSearchParams({ q: query, format: "jsonv2", limit: String(MAX_RESULTS), "accept-language": "en" });
    const res = await fetch(`${SEARCH_URL}?${params}`, { signal: AbortSignal.timeout(SEARCH_TIMEOUT_MS) });
    if (res.status === 429) return null;
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (!Array.isArray(data)) throw new Error("unexpected answer");
    return data.slice(0, MAX_RESULTS).map(toPlace).filter(Boolean);
  }

  async function search(text) {
    const query = text.trim();
    if (!query || searching) return;
    const token = ++searchToken;
    searching = true;
    ui.searchButton.disabled = true;
    clearResults();
    note(`Searching for “${query}”…`);
    try {
      const places = await fetchPlaces(query);
      if (token !== searchToken) return; // the dialog was closed meanwhile: nobody is waiting for this answer
      if (places) showResults(query, places);
      else note("The place search is busy: wait a few seconds, or click the map.");
    } catch (err) {
      if (token === searchToken) note(`The place search is unavailable (${err.message}). Click the map instead.`);
    } finally {
      if (token === searchToken) { searching = false; ui.searchButton.disabled = false; }
    }
  }

  function showResults(query, places) {
    const items = places.map(found => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = found.label || `${found.latitude}, ${found.longitude}`; // textContent: the label is third-party text
      button.addEventListener("click", () => choose(found));
      item.append(button);
      return item;
    });
    ui.results.replaceChildren(...items);
    ui.results.hidden = items.length === 0;
    note(items.length
      ? `${items.length} place${items.length > 1 ? "s" : ""} found: choose one, or click the map.`
      : `No place found for “${query}”. Try a larger town nearby, or click the map.`);
  }

  function choose(found) {
    clearResults();
    note("");
    map.setView([found.latitude, found.longitude], PIN_ZOOM);
    place(L.latLng(found.latitude, found.longitude), found.label || null, true);
  }

  function clearResults() {
    ui.results.replaceChildren();
    ui.results.hidden = true;
  }

  function reset() {
    lookupId += 1; // answers still on their way belong to the previous opening
    searchToken += 1;
    searching = false;
    ui.searchButton.disabled = false;
    current = null;
    if (marker) { marker.remove(); marker = null; }
    dialog.returnValue = ""; // Escape closes without setting it, so a stale "use" must not survive
    ui.query.value = "";
    clearResults();
    note("");
    ui.readout.textContent = HINT;
    ui.use.disabled = true;
  }

  function settle() {
    const picked = dialog.returnValue === "use" ? current : null;
    dialog.returnValue = "";
    const resolve = finish;
    finish = null;
    if (resolve) resolve(picked ? { ...picked } : null);
  }

  /**
   * @param {{ title?: string, latitude?: number, longitude?: number }} [start] the profile name for the heading, and the
   *   coordinates to show as the starting pin when they are valid
   * @returns {Promise<{ latitude: number, longitude: number, timezone: string | null, label: string | null } | null>}
   *   the chosen place, or null when the dialog is cancelled
   */
  function open({ title = "", latitude = NaN, longitude = NaN } = {}) {
    if (!dialog) build();
    if (dialog.open) return Promise.resolve(null);
    ui.title.textContent = title ? `Pick the birthplace · ${title}` : "Pick the birthplace";
    reset();
    dialog.showModal();
    try {
      ensureMap();
    } catch (err) {
      dialog.close(); // never leave a modal dialog with a dead map on screen
      throw err;
    }
    // showModal() starts on the heading (the first focusable element). A touch keyboard would cover the map, so a touch
    // device stays there; everyone else starts in the search box.
    (matchMedia("(pointer: coarse)").matches ? ui.title : ui.query).focus();
    if (isCoordinate(latitude, longitude)) {
      map.setView([latitude, longitude], PIN_ZOOM);
      place(L.latLng(latitude, longitude));
    } else {
      map.setView(START_VIEW.center, START_VIEW.zoom);
    }
    return new Promise(resolve => { finish = resolve; });
  }

  return {
    open,
    /**
     * Place search without the map, for the birth-details form. Sends only the typed text to Nominatim.
     * @param {string} query
     * @returns {Promise<Array<{ latitude: number, longitude: number, label: string }> | null>} null when the service
     *   is busy (HTTP 429); rejects when it cannot be reached or answers nonsense
     */
    findPlaces: query => fetchPlaces(String(query).trim()),
  };
})();
