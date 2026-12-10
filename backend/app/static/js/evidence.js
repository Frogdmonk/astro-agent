// The evidence drawer: for one answer, which tools ran, why, what they returned, and which lessons they drew on.
import { esc } from "./markdown.js";

const TOOL_NAMES = {
  analyze_chart_topic: "Topic analysis of this chart",
  calculate_kundli: "Birth chart (kundli)",
  detect_yogas: "Yoga detection",
  find_chart_knowledge: "Lessons matching this chart",
  get_divisional_chart: "Divisional chart",
  get_kuja_dosha: "Kuja (Mangal) Dosha check",
  get_planetary_strengths: "Planetary strengths",
  get_transits: "Current transits",
  get_vimshottari_dasha: "Vimshottari Dasha periods",
  match_compatibility: "Compatibility (kuta) match",
  search_knowledge: "Lesson library search",
};

export const toolName = name => TOOL_NAMES[name] || name;

/** A YouTube link that starts at the timestamp ("1:02:03" or "12:34"); null for anything that is not https. */
export function lessonLink(source) {
  let url;
  try { url = new URL(source.url); } catch { return null; }
  if (url.protocol !== "https:") return null;
  const parts = String(source.timestamp || "").split(":").map(Number);
  if (parts.length >= 2 && parts.every(Number.isFinite) && /(^|\.)youtube\.com$|^youtu\.be$/.test(url.hostname)) {
    url.searchParams.set("t", `${parts.reduce((total, n) => total * 60 + n, 0)}s`);
  }
  return url.href;
}

/** Every { lesson_seq, url, timestamp } found anywhere in the tool results, first occurrence per lesson. */
export function collectLessons(tools) {
  const found = new Map();
  const walk = value => {
    if (Array.isArray(value)) { value.forEach(walk); return; }
    if (!value || typeof value !== "object") return;
    const url = value.url || value.link;
    if (Number.isInteger(value.lesson_seq) && typeof url === "string" && !found.has(value.lesson_seq)) {
      found.set(value.lesson_seq, { url, timestamp: value.timestamp || value.at || "" });
    }
    Object.values(value).forEach(walk);
  };
  tools.forEach(t => walk(t.result));
  return found;
}

function evidenceItem(item) {
  const src = (item.sources || [])[0];
  const href = src ? lessonLink(src) : null;
  const link = href ? ` · <a href="${esc(href)}" target="_blank" rel="noopener">Lesson ${esc(src.lesson_seq)} at ${esc(src.timestamp)}</a>` : "";
  const kind = [item.doc_type, item.grounding].filter(Boolean).map(esc).join(", ");
  return `<div class="ev"><span class="t">${esc(item.title)}</span>${kind ? ` <span class="r">(${kind})</span>` : ""}${link}
    ${item.reasons && item.reasons.length ? `<div class="r">${esc(item.reasons.join("; "))}</div>` : ""}</div>`;
}

/** The distinct lecture teachings inside a topic analysis, shaped like evidence items, with how each factor was graded. */
function topicItems(r) {
  const seen = new Map();
  const rows = [...(r.houses || []).map(h => [`lord of house ${h.house}`, h.knowledge]), ...(r.planets || []).map(p => [p.planet, p.knowledge])];
  for (const [factor, k] of rows) {
    for (const t of (k && k.teachings) || []) {
      if (t.repeat_of_above || seen.has(t.id)) continue;
      seen.set(t.id, {
        title: `${t.id}: ${t.says || ""}`, doc_type: t.kind, grounding: t.alignment,
        sources: [{ lesson_seq: t.lesson_seq, timestamp: t.at, url: t.link }],
        reasons: [`${factor}: ${k.quality} (${k.basis})${t.exceptions ? ` · exceptions: ${t.exceptions.join("; ")}` : ""}`],
      });
    }
  }
  return [...seen.values()];
}

function toolCard(t) {
  const r = t.result || {};
  const items = [...(r.evidence || []), ...(r.lecture_teachings || []), ...topicItems(r)];
  const gapList = [...(r.gaps || []), ...(r.knowledge_gaps || [])];
  const gaps = gapList.length ? `<div class="gaps"><b>Not covered by the lessons:</b> ${gapList.map(esc).join("; ")}</div>` : "";
  const needed = t.needed ? ` Needs: ${esc([].concat(t.needed).join(", "))}.` : "";
  return `<section class="tool${t.ok ? "" : " fail"}">
    <h3><span class="ok" aria-hidden="true">${t.ok ? "✓" : "✗"}</span>${esc(toolName(t.name))}
      <span class="sub">${esc(t.duration_ms)} ms${t.cached ? " · reused" : ""}</span></h3>
    ${t.reason ? `<p class="why">Why: ${esc(t.reason)}</p>` : ""}
    ${t.ok ? "" : `<p class="err">${esc(t.error || "failed")}${needed}</p>`}
    ${items.map(evidenceItem).join("")}${gaps}
    <details><summary>Technical details</summary><pre class="raw">${esc(JSON.stringify({ tool: t.name, arguments: t.arguments, result: t.result ?? null }, null, 2))}</pre></details>
  </section>`;
}

/**
 * Fill the drawer for one answer.
 * @param {HTMLElement} body the drawer's scrolling body
 * @param {{ tools: object[], usage: object | null, model: string | null }} turn
 */
export function renderEvidence(body, turn) {
  const usage = turn.usage || {};
  const intro = turn.tools.length
    ? `${turn.tools.length} tool call${turn.tools.length === 1 ? "" : "s"}. Calculations come from the toolkit; lesson items come from the recorded lectures.`
    : "No tools were needed: the answer comes from the model alone, without calculations or lessons.";
  const tokens = usage.total_tokens ? ` Model ${esc(turn.model || "?")}, ${esc(usage.total_tokens)} tokens.` : "";
  body.innerHTML = `<p class="intro">${esc(intro)}${tokens}</p>${turn.tools.map(toolCard).join("")}`;
}
