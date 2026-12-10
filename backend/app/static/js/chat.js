// The conversation: sends each question to /api/chat, reads the NDJSON event stream, and renders one answer card per
// question (a one-line progress summary, the answer, lesson chips, an Evidence button and follow-up suggestions).
import { esc, markdown } from "./markdown.js";
import { collectLessons, lessonLink } from "./evidence.js";
import { topicResult } from "./reading-model.js";
import { readingHtml } from "./reading.js";

const MAX_EARLIER_ANSWER = 3000;  // the server keeps no more of an earlier answer than this
const MAX_HISTORY = 30;            // the server accepts at most 30 messages
const MAX_FOLLOWUPS = 3;
const NEAR_BOTTOM_PX = 120;

// Keep the opening and the closing of a long earlier answer (same rule as the server), so a follow-up stays small.
function clipEarlier(text) {
  if (text.length <= MAX_EARLIER_ANSWER) return text;
  const head = Math.floor(MAX_EARLIER_ANSWER * 0.6), tail = MAX_EARLIER_ANSWER - head - 5;
  return `${text.slice(0, head)}\n[…]\n${text.slice(-tail)}`;
}

const FOLLOWUPS = {
  calculate_kundli: ["Which planets are strongest in my chart?", "What yogas are in my chart?"],
  get_vimshottari_dasha: ["What does my next Mahadasha bring?", "What does the current Antardasha add?"],
  detect_yogas: ["Which of these yogas is strongest, and why?"],
  get_divisional_chart: ["What does my Navamsha show about marriage?"],
  get_transits: ["How is Saturn's transit working with my chart?"],
  match_compatibility: ["Which kutas scored lowest, and what do they mean?"],
  get_kuja_dosha: ["What does the lecture say about cancelling Mangal Dosh?"],
  get_planetary_strengths: ["How do these strengths affect my career?"],
  search_knowledge: ["Which lessons explain this in more depth?", "Are there exceptions to this rule?"],
  analyze_chart_topic: ["What does my current dasha period mean for this?", "How strong are the planets involved?"],
  find_chart_knowledge: ["Are there exceptions to these rules for my chart?"],
};

/**
 * @typedef {{ provider: string, birth?: object, partner?: object, user_role?: string, about: string, precision?: string }} AskContext
 * @param {{ log: HTMLElement, welcome: HTMLElement, getContext: () => AskContext, openEvidence: (turn: object, button: HTMLElement) => void,
 *           onFinished: () => void }} deps
 */
export function createChat({ log, welcome, getContext, openEvidence, onFinished }) {
  let history = [];
  let busy = false;

  const nearBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < NEAR_BOTTOM_PX;
  const scroll = (force = false) => { if (force || nearBottom()) log.scrollTop = log.scrollHeight; };

  function addUser(text, about) {
    welcome.remove();
    const div = document.createElement("div");
    div.className = "msg user";
    div.innerHTML = `<div class="bubble">${esc(text)}${about ? `<span class="about">${esc(about)}</span>` : ""}</div>`;
    log.append(div);
    scroll(true);
  }

  function addCard() {
    const div = document.createElement("div");
    div.className = "msg bot";
    const id = `steps${Date.now()}${Math.random().toString(16).slice(2, 6)}`;
    div.innerHTML = `<div class="card">
      <button type="button" class="progress" aria-expanded="false" aria-controls="${id}"><span class="spin" aria-hidden="true"></span>
        <span class="label">Starting…</span><span class="more">Details</span></button>
      <ul class="steps" id="${id}" hidden></ul>
      <div class="answer"></div><div class="cites" hidden></div><div class="warn-line" hidden></div>
      <div class="error-box" role="alert" hidden></div>
      <div class="foot" hidden><span class="meta"></span><span class="spacer"></span>
        <button type="button" class="ev-btn">How this was reached</button></div>
      <div class="followups" hidden></div></div>`;
    log.append(div);
    const q = s => div.querySelector(s);
    const view = { root: div, progress: q(".progress"), label: q(".progress .label"), steps: q(".steps"), answer: q(".answer"),
      cites: q(".cites"), warn: q(".warn-line"), error: q(".error-box"), foot: q(".foot"), meta: q(".meta"), evBtn: q(".ev-btn"),
      followups: q(".followups"), stages: new Map(), turn: { tools: [], usage: null, model: null } };
    view.progress.addEventListener("click", () => {
      const open = view.progress.getAttribute("aria-expanded") !== "true";
      view.progress.setAttribute("aria-expanded", String(open));
      view.steps.hidden = !open;
    });
    view.evBtn.addEventListener("click", () => openEvidence(view.turn, view.evBtn));
    scroll(true);
    return view;
  }

  function onStage(view, e) {
    let li = view.stages.get(e.id);
    if (!li) { li = document.createElement("li"); view.stages.set(e.id, li); view.steps.append(li); }
    li.className = e.status;
    li.innerHTML = `${esc(e.label)}${e.detail ? ` <span class="dt">· ${esc(e.detail)}</span>` : ""}`;
    if (e.status === "active") view.label.textContent = `${e.label}…`;
  }

  function settleProgress(view, ok) {
    const tools = view.turn.tools.length;
    const mark = document.createElement("span");
    mark.className = "done-mark";
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = ok ? "✓" : "✗";
    view.progress.querySelector(".spin")?.replaceWith(mark);
    view.progress.classList.toggle("failed", !ok);
    view.label.textContent = ok
      ? `Done · ${view.stages.size} steps${tools ? ` · ${tools} tool${tools === 1 ? "" : "s"}` : ""}`
      : "Stopped";
  }

  function renderCitations(view, citations, claims, showChips = true) {
    const lessons = collectLessons(view.turn.tools);
    if (showChips && citations.verified.length) {
      const chips = citations.verified.map(n => {
        const src = lessons.get(n), href = src ? lessonLink(src) : null;
        const text = `Lesson ${esc(n)}${src && src.timestamp ? ` · ${esc(src.timestamp)}` : ""}`;
        return href ? `<a class="cite" href="${esc(href)}" target="_blank" rel="noopener"><span class="play" aria-hidden="true">▶</span>${text}</a>`
                    : `<span class="cite">${text}</span>`;
      });
      view.cites.innerHTML = `<span class="lbl">Sources</span>${chips.join("")}`;
      view.cites.hidden = false;
    }
    const notes = [];
    if (citations.unverified.length) {
      notes.push(`Lesson ${citations.unverified.join(", ")} ${citations.unverified.length === 1 ? "was" : "were"} cited but not found in the retrieved lessons: treat ${citations.unverified.length === 1 ? "that reference" : "those references"} with caution.`);
    }
    for (const m of claims.mismatches) notes.push(`"${m.claim}" contradicts the calculation (${m.expected}).`);
    if (notes.length) {
      view.warn.textContent = notes.join(" ");
      view.warn.hidden = false;
    }
  }

  function renderFollowups(view, asked) {
    const used = new Set(view.turn.tools.filter(t => t.ok).map(t => t.name));
    const picks = [...used].flatMap(name => FOLLOWUPS[name] || []).filter(q => q.toLowerCase() !== asked.toLowerCase());
    const unique = [...new Set(picks)].slice(0, MAX_FOLLOWUPS);
    if (!unique.length) return;
    view.followups.replaceChildren(...unique.map(text => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "chip"; b.textContent = text;
      b.addEventListener("click", () => ask(text));
      return b;
    }));
    view.followups.hidden = false;
  }

  function onAnswer(view, e, ctx, asked) {
    view.turn.usage = e.usage || null;
    view.turn.model = e.model || null;
    const reading = topicResult(view.turn.tools); // a life-area analysis gets the structured reading; its sources sit beside it
    if (reading) { view.root.classList.add("wide"); view.root.previousElementSibling?.classList.add("wide"); } // the question lines up with the wide reading
    view.answer.innerHTML = reading ? readingHtml(reading, e.text, e.claims) : markdown(e.text);
    renderCitations(view, e.citations || { verified: [], unverified: [] }, e.claims || { mismatches: [] }, !reading);
    const meta = [ctx.birth ? `Birth time: ${ctx.precision}` : "", e.model ? `Model: ${e.model}` : ""].filter(Boolean);
    view.meta.textContent = meta.join(" · ");
    view.foot.hidden = false;
    settleProgress(view, true);
    renderFollowups(view, asked);
    history.push({ role: "assistant", content: clipEarlier(e.text) });
  }

  function showError(view, message, retryText) {
    view.error.textContent = message;
    if (retryText) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "btn"; b.textContent = "Ask again";
      b.addEventListener("click", () => { view.root.remove(); ask(retryText, { repeat: true }); });
      view.error.append(document.createElement("br"), b);
    }
    view.error.hidden = false;
    settleProgress(view, false);
    if (view.turn.tools.length) view.foot.hidden = false;
  }

  function errorText(e) {
    if (e.kind !== "rate_limit") return e.message;
    const wait = e.retry_after_s ? `about ${Math.ceil(e.retry_after_s)} seconds` : "a minute";
    return `${e.message}. The free tier is busy: wait ${wait} and ask again. No paid service is used as a fallback.`;
  }

  function handle(view, e, ctx, asked) {
    if (e.type === "stage") onStage(view, e);
    else if (e.type === "tool") view.turn.tools.push(e); // the server already sent a stage for this tool
    else if (e.type === "answer") onAnswer(view, e, ctx, asked);
    else if (e.type === "error") return errorText(e);
    scroll();
    return null;
  }

  function httpError(status, body) {
    if (body && Array.isArray(body.detail)) return body.detail.map(d => `${(d.loc || []).slice(1).join(".") || "request"}: ${d.msg}`).join("\n");
    if (body && typeof body.detail === "string") return body.detail;
    return `The server answered HTTP ${status}.`;
  }

  async function stream(res, view, ctx, asked) {
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = "", failure = null;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, nl).trim();
        buf = buf.slice(nl + 1);
        if (line) failure = handle(view, JSON.parse(line), ctx, asked) || failure;
      }
    }
    return failure;
  }

  function request(text, ctx) {
    const messages = [...history, { role: "user", content: text }].slice(-MAX_HISTORY);
    if (messages[0].role !== "user") messages.shift();
    const req = { messages, provider: ctx.provider };
    for (const key of ["birth", "partner", "user_role"]) if (ctx[key]) req[key] = ctx[key];
    return req;
  }

  /** Ask a question. Returns false when nothing was sent (empty, busy, or the context said why not). */
  async function ask(text, { repeat = false } = {}) {
    text = text.trim();
    if (!text || busy) return false;
    const ctx = getContext();
    if (ctx.problem) { const view = addCard(); showError(view, ctx.problem); return false; }
    busy = true;
    if (!repeat) addUser(text, ctx.about);
    const view = addCard();
    const req = request(text, ctx);
    history.push({ role: "user", content: text });
    let failure = null;
    try {
      const res = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req) });
      if (!res.ok) {
        let body = null;
        try { body = await res.json(); } catch { body = null; } // a non-JSON error page: fall back to the status code
        failure = httpError(res.status, body);
      } else failure = await stream(res, view, ctx, text);
      if (!failure && !view.turn.model) failure = "The answer stopped before it was complete.";
    } catch (err) {
      failure = `Could not reach the server (${err.message}). Is it still running?`;
    }
    if (failure) { history.pop(); showError(view, failure, text); }
    busy = false;
    onFinished();
    return true;
  }

  /** Forget the conversation so far (the model will not see it again); optionally leave a visible marker. */
  function forget(marker) {
    if (!history.length) return;
    history = [];
    if (marker) {
      const p = document.createElement("p");
      p.className = "context";
      p.style.justifyContent = "center";
      p.textContent = marker;
      log.append(p);
      scroll(true);
    }
  }

  function clear() {
    history = [];
    log.replaceChildren(welcome);
  }

  return { ask, forget, clear, isBusy: () => busy, hasHistory: () => history.length > 0 };
}
