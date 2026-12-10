// Page wiring: the "who is this about" chip and menu, settings, server health, the context line above the composer,
// suggestions, and the evidence drawer. Birth details leave the browser only inside a chat request, and only to a
// model the server says may receive them.
import * as store from "./profiles.js";
import { initSheet, openSheet } from "./profile-sheet.js";
import { createChat } from "./chat.js";
import { renderEvidence } from "./evidence.js";
import { esc } from "./markdown.js";

const $ = id => document.getElementById(id);
const MAX_INPUT_PX = 160;
const SUGGEST = {
  general: ["What does the fifth house signify?", "How is Navamsha used in interpretation?", "What is Vimshottari Dasha?", "Which yogas indicate wealth?"],
  chart: ["What is my ascendant?", "What does my current Mahadasha indicate?", "Analyse my career", "Do I have Mangal Dosh?"],
  partner: ["How compatible are we?"],
};
const state = { provider: "groq", personal: { groq: true, gemini: false, glm: false, huggingface: false }, configured: ["groq"], lastKey: null, evButton: null };

const mayGetBirth = () => Boolean(state.personal[state.provider]);

// ---------- context sent with each question ----------

function getContext() {
  const p = store.active(), partner = store.partner();
  if (!p || !mayGetBirth()) {
    return { provider: state.provider, about: p ? `General question (no birth details sent to ${PROVIDER_LABEL[state.provider]})` : "" };
  }
  const ctx = { provider: state.provider, birth: store.toBirthDetails(p), precision: p.precision, about: `About ${p.name}` };
  if (partner) {
    ctx.partner = store.toBirthDetails(partner);
    ctx.about += ` & ${partner.name}`;
    if (store.role()) ctx.user_role = store.role();
  }
  return ctx;
}

function renderContext() {
  const box = $("context"), p = store.active(), partner = store.partner();
  if (p && !mayGetBirth()) {
    box.innerHTML = `<span class="warn">${PROVIDER_LABEL[state.provider]} answers general questions only here: ${esc(p.name)}'s birth details are not sent. Switch to Groq in Settings for chart questions.</span>`;
  } else if (p) {
    box.innerHTML = `Asking about <b>${esc(p.name)}</b>${partner ? ` and <b>${esc(partner.name)}</b>` : ""} · ${esc(store.whenText(p))} · ${esc(store.placeShort(p))}`;
  } else {
    box.textContent = "General question · no birth details are sent";
  }
}

// ---------- header chip and suggestions ----------

function renderWho() {
  const chip = $("whoChip"), p = store.active(), partner = store.partner();
  chip.classList.toggle("empty", !p);
  chip.querySelector(".avatar").textContent = p ? p.name.trim().charAt(0).toUpperCase() || "•" : "+";
  chip.querySelector(".name").textContent = p ? (partner ? `${p.name} & ${partner.name}` : p.name) : store.profiles().length ? "General questions" : "Add birth details";
  chip.querySelector(".detail").textContent = p ? `${store.whenText(p)} · ${store.placeShort(p)}` : "for chart questions";
  chip.setAttribute("aria-label", `Asking about: ${chip.querySelector(".name").textContent}. Change`);
}

// Held once: the welcome section leaves the document after the first question (and returns on "new conversation"),
// so looking these up by id later would find nothing.
const welcomeParts = { cta: $("welcomeCta"), title: $("suggestTitle"), list: $("suggest") };

function renderSuggest() {
  const p = store.active() && mayGetBirth();
  welcomeParts.cta.hidden = Boolean(store.active());
  welcomeParts.title.textContent = p ? "Ask about this chart" : "Try a general question";
  const list = p ? [...(store.partner() ? SUGGEST.partner : []), ...SUGGEST.chart, SUGGEST.general[0]] : SUGGEST.general;
  welcomeParts.list.replaceChildren(...list.map(text => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "chip"; b.textContent = text;
    b.addEventListener("click", () => chat.ask(text));
    return b;
  }));
}

// ---------- profile menu ----------

function menuButton(cls, lines, onClick, pressed) {
  const b = document.createElement("button");
  b.type = "button"; b.className = cls;
  if (pressed !== undefined) b.setAttribute("aria-pressed", String(pressed));
  b.innerHTML = `<span class="tick" aria-hidden="true">${pressed ? "✓" : ""}</span><span class="lines"><b>${esc(lines[0])}</b>${lines[1] ? `<small>${esc(lines[1])}</small>` : ""}</span>`;
  b.addEventListener("click", onClick);
  return b;
}

function miniButton(text, label, onClick) {
  const b = document.createElement("button");
  b.type = "button"; b.className = "menu-mini"; b.textContent = text; b.setAttribute("aria-label", label);
  b.addEventListener("click", onClick);
  return b;
}

function heading(text) { const h = document.createElement("h2"); h.textContent = text; return h; }

function profileRows(activeId) {
  return store.profiles().map(p => {
    const row = document.createElement("div");
    row.className = "menu-row";
    row.append(
      menuButton("menu-item", [p.name, `${store.whenText(p)} · ${store.placeShort(p)}`], () => { store.setActive(p.id); closeMenu(true); }, p.id === activeId),
      miniButton("Edit", `Edit ${p.name}`, () => editProfile(p.id)),
      miniButton("✕", `Delete ${p.name}`, () => deleteProfile(p)),
    );
    return row;
  });
}

function partnerSection(active) {
  const others = store.profiles().filter(p => p.id !== active.id);
  if (!others.length) return [];
  const partnerId = store.partner()?.id || null;
  const nodes = [heading("Compatibility partner"),
    menuButton("menu-item", ["No partner"], () => store.setPartner(null), partnerId === null),
    ...others.map(p => menuButton("menu-item", [p.name, store.whenText(p)], () => store.setPartner(p.id), p.id === partnerId))];
  if (partnerId) {
    const role = document.createElement("div");
    role.className = "role";
    role.innerHTML = `<span>${esc(active.name)} is the</span>`;
    for (const value of ["groom", "bride"]) {
      const label = document.createElement("label"), input = document.createElement("input");
      input.type = "radio"; input.name = "menuRole"; input.value = value; input.checked = store.role() === value;
      input.addEventListener("change", () => store.setRole(value));
      label.append(input, value);
      role.append(label);
    }
    nodes.push(role);
  }
  return nodes;
}

function renderMenu() {
  const menu = $("profileMenu"), active = store.active();
  const nodes = [heading("Asking about"), ...profileRows(active?.id),
    menuButton("menu-item", ["General questions only", "No birth details are sent"], () => { store.setActive(null); closeMenu(true); }, !active),
    menuButton("menu-item", ["+ Add someone", "Date, time and place of birth"], addProfile)];
  const partnerNodes = active ? partnerSection(active) : [];
  if (partnerNodes.length) nodes.push(document.createElement("hr"), ...partnerNodes);
  nodes.push(document.createElement("hr"), menuButton("menu-item", ["Try the book example", "Example 118: 8 Mar 1967, 17:40, Rajasthan"], useExample));
  menu.replaceChildren(...nodes);
}

function openMenu() {
  renderMenu();
  $("profileMenu").hidden = false;
  $("whoChip").setAttribute("aria-expanded", "true");
  $("profileMenu").querySelector("button")?.focus();
}

function closeMenu(returnFocus = false) {
  if ($("profileMenu").hidden) return;
  $("profileMenu").hidden = true;
  $("whoChip").setAttribute("aria-expanded", "false");
  if (returnFocus) $("whoChip").focus();
}

async function addProfile() {
  closeMenu();
  const p = await openSheet();
  if (p) { store.save(p); store.setActive(p.id); }
  $("input").focus();
}

async function editProfile(id) {
  closeMenu();
  const p = await openSheet(store.byId(id));
  if (p) store.save(p);
}

function deleteProfile(p) {
  if (!window.confirm(`Delete ${p.name}'s birth details from this page${store.remembering() ? " and this device" : ""}?`)) return;
  store.remove(p.id);
  renderMenu();
}

function useExample() {
  const ex = store.BOOK_EXAMPLE;
  const existing = store.profiles().find(p => p.name === ex.name && p.date === ex.date);
  const id = existing ? existing.id : store.newId();
  if (!existing) store.save({ ...ex, place: { ...ex.place }, id });
  store.setActive(id);
  closeMenu(true);
}

// ---------- settings and health ----------

const PROVIDER_LABEL = { groq: "Groq", gemini: "Gemini", glm: "GLM", huggingface: "Hugging Face" };
const PERSONAL_FLAG = { gemini: "GEMINI_RECEIVES_PERSONAL_DATA", glm: "GLM_RECEIVES_PERSONAL_DATA", huggingface: "HF_RECEIVES_PERSONAL_DATA" };
const PERSONAL_RISK = {
  gemini: "Google's free tier may use prompts to improve its products.",
  glm: "This provider's data policy is not known to this project.",
  huggingface: "Hugging Face forwards requests to third-party providers whose data policies differ.",
};

function providerNote(provider) {
  if (provider === "groq") return "Groq answers every question. Birth details go to Groq only with chart questions.";
  const name = PROVIDER_LABEL[provider];
  if (state.personal[provider]) return `${name} can use the selected birth details. ${PERSONAL_RISK[provider]}`;
  return `${name} answers general questions only here: birth details are never sent to it. To allow it, set ${PERSONAL_FLAG[provider]}=true in backend/.env and restart the server.`;
}

function renderSettings() {
  $("providerNote").textContent = providerNote(state.provider);
  for (const provider of ["gemini", "glm", "huggingface"]) {
    const radio = document.querySelector(`input[name="provider"][value="${provider}"]`);
    radio.disabled = !state.configured.includes(provider);
    $(`${provider}Small`).textContent = radio.disabled ? "Not configured on the server" : state.personal[provider] ? "Every question, including your chart" : "General questions only";
  }
  $("setRemember").checked = store.remembering();
}

async function refreshHealth() {
  try {
    const res = await fetch("/api/health");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const h = await res.json();
    state.configured = Object.keys(h.providers);
    state.personal = Object.fromEntries(Object.entries(h.providers).map(([p, v]) => [p, v.personal_data]));
    const usage = Object.entries(h.usage_since_start).map(([p, u]) => `${p}: ${u.answers} answers, ${u.total_tokens || 0} tokens${u.errors ? `, ${u.errors} errors` : ""}`);
    $("healthText").textContent = `Connected · ${state.configured.join(" + ") || "no model configured"} · ${h.knowledge_items} knowledge items · ${h.tools.length} tools. ${usage.join(" · ") || "No questions yet."}`;
  } catch (err) {
    $("healthText").textContent = `The server is not reachable (${err.message}).`;
  }
  renderAll();
}

function forgetEverything() {
  if (!window.confirm("Delete every saved profile and this conversation?")) return;
  chat.clear();
  closeEvidence();
  store.setRemember(false);
  for (const p of [...store.profiles()]) store.remove(p.id);
  $("forgetStatus").textContent = "Deleted. Nothing is saved on this device.";
}

// ---------- evidence drawer ----------

function openEvidence(turn, button) {
  if (state.evButton && state.evButton !== button) state.evButton.setAttribute("aria-expanded", "false");
  state.evButton = button;
  button.setAttribute("aria-expanded", "true");
  renderEvidence($("drawerBody"), turn);
  $("drawer").hidden = false;
  $("shell").classList.add("with-drawer");
  $("drawerTitle").focus();
}

function closeEvidence() {
  if ($("drawer").hidden) return;
  $("drawer").hidden = true;
  $("shell").classList.remove("with-drawer");
  if (state.evButton) { state.evButton.setAttribute("aria-expanded", "false"); state.evButton.focus(); }
}

// ---------- wiring ----------

const chat = createChat({ log: $("log"), welcome: $("welcome"), getContext, openEvidence, onFinished: refreshHealth });

function renderAll() {
  renderWho(); renderContext(); renderSuggest(); renderSettings();
  if (!$("profileMenu").hidden) renderMenu();
}

/** What the next question would send about the people involved. Earlier answers were written from the previous value. */
function subjectSignature() {
  const p = store.active(), partner = store.partner();
  return JSON.stringify([p && store.toBirthDetails(p), partner && store.toBirthDetails(partner), store.role()]);
}

function onProfilesChanged(s) {
  const key = subjectSignature();
  if (state.lastKey !== null && key !== state.lastKey && chat.hasHistory()) {
    const p = store.active();
    chat.forget(p ? `Now asking about ${p.name}'s current details. Earlier answers are not reused.` : "Now asking general questions. Earlier answers are not reused.");
  }
  state.lastKey = key;
  if (s.storageError) $("forgetStatus").textContent = `Could not save on this device (${s.storageError}); the profiles still work until you reload.`;
  renderAll();
}

function wireComposer() {
  const input = $("input");
  const submit = async () => {
    const text = input.value;
    if (!text.trim() || chat.isBusy()) return;
    input.value = ""; input.style.height = "auto";
    $("send").disabled = true;
    await chat.ask(text);
    $("send").disabled = false;
    input.focus();
  };
  $("composer").addEventListener("submit", ev => { ev.preventDefault(); submit(); });
  input.addEventListener("keydown", ev => { if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) { ev.preventDefault(); submit(); } });
  input.addEventListener("input", () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, MAX_INPUT_PX)}px`; });
}

function wireChrome() {
  $("whoChip").addEventListener("click", () => ($("profileMenu").hidden ? openMenu() : closeMenu()));
  $("addFirst").addEventListener("click", addProfile);
  // composedPath, not target.closest: a click inside the menu can re-render it, detaching the clicked button.
  document.addEventListener("click", ev => {
    if (!ev.composedPath().some(n => n.id === "profileMenu" || n.id === "whoChip")) closeMenu();
  });
  document.addEventListener("keydown", ev => {
    if (ev.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (!$("profileMenu").hidden) closeMenu(true); else closeEvidence();
  });
  $("drawerClose").addEventListener("click", closeEvidence);
  $("settingsBtn").addEventListener("click", () => { refreshHealth(); renderSettings(); $("forgetStatus").textContent = ""; $("settings").showModal(); });
  $("settingsDone").addEventListener("click", () => $("settings").close());
  for (const radio of document.querySelectorAll('input[name="provider"]')) {
    radio.addEventListener("change", () => { state.provider = radio.value; renderAll(); refreshHealth(); });
  }
  // The server's provider settings are read once at its start. A tab opened before a restart would otherwise keep
  // withholding the birth details until the next answer finished.
  window.addEventListener("focus", refreshHealth);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshHealth(); });
  $("setRemember").addEventListener("change", ev => store.setRemember(ev.target.checked));
  $("forgetAll").addEventListener("click", forgetEverything);
  $("clearChat").addEventListener("click", () => { chat.clear(); closeEvidence(); $("settings").close(); });
}

initSheet();
wireComposer();
wireChrome();
store.load();
store.subscribe(onProfilesChanged);
refreshHealth();
