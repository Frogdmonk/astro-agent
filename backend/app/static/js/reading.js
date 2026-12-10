// Renders a topic reading (see reading-model.js) as: the interpretation first, then the chart factors behind it, the
// indicators that point the other way, timing and sources, with the technical calculation last. Every dynamic string goes
// through esc(); sections are native <details>, so they work from the keyboard and with a screen reader without scripting.
import { esc, markdown } from "./markdown.js";
import { lessonLink } from "./evidence.js";
import { GRADE_LABELS, buildReading, splitAnswer } from "./reading-model.js";

const HEADING_SHIFT = 2;       // the reading's own h2/h3 sit above the answer: its "##" becomes h4, "###" h5
const SOURCE_SAYS_CHARS = 110;
const GRADE_MARK = { strong: "◆", moderate: "◇", limited: "▫", unsupported: "–" }; // a shape as well as a word: never colour alone

const clip = (text, n) => { const t = String(text || "").replace(/\s+/g, " ").trim(); return t.length > n ? `${t.slice(0, n - 1)}…` : t; };
const items = (rows, cls = "") => (rows.length ? `<ul class="r-list ${cls}">${rows.map(r => `<li>${r}</li>`).join("")}</ul>` : "");
const section = (title, summary, body, open = false) => `<details class="r-row"${open ? " open" : ""}><summary><span class="r-sum"><b>${esc(title)}</b>${summary ? `<small>${esc(summary)}</small>` : ""}</span></summary><div class="r-body">${body}</div></details>`;

function gradeChip(k) {
  if (!k) return "";
  return `<span class="grade grade-${esc(k.quality)}"><span aria-hidden="true">${GRADE_MARK[k.quality] || ""}</span> ${esc(GRADE_LABELS[k.quality] || k.quality)}</span>`;
}

function teachingLine(k) {
  const t = k && k.teachings && k.teachings[0];
  if (!t || t.repeat_of_above) return "";
  return `<p class="r-says">${esc(clip(t.says, 160))} <span class="r-cite">Lesson ${esc(t.lesson_seq)}${t.at ? ` · ${esc(t.at)}` : ""}</span></p>`;
}

function factorList(rows) {
  return rows.map(r => `<div class="r-factor"><h4>${esc(r.title)} ${gradeChip(r.knowledge)}</h4><p class="r-line">${r.facts.map(esc).join(" · ")}</p>${teachingLine(r.knowledge)}</div>`).join("");
}

function evidenceRows(m) {
  const rows = [
    section("House lordship", m.houses[0] ? m.houses[0].facts[1] : "", factorList(m.houses), true),
    section("Planetary strength", m.strengthSummary, factorList(m.planets)),
  ];
  const chains = m.planets.filter(p => p.dispositors);
  if (chains.length) rows.push(section("Dispositor relationships", `${chains[0].title}: ${chains[0].dispositors}`,
    items(chains.map(p => `<b>${esc(p.title)}</b>: ${esc(p.dispositors)}`)) + `<p class="r-note">Each planet's dispositor is the lord of the sign it sits in.</p>`));
  if (m.links.length) rows.push(section("Links between the topic's houses", `${m.links.length} found`, items(m.links.map(esc))));
  if (m.divisional) rows.push(section(`${m.divisional.varga} confirmation`, m.divisional.summary, items(m.divisional.facts.map(esc))));
  if (m.running.length) rows.push(section("Dasha activation", `${m.running[0].lord} ${m.running[0].level}${m.running[1] ? `, ${m.running[1].lord} ${m.running[1].level}` : ""}`, runningHtml(m)));
  if (m.transits.length) rows.push(section("Transit influences", `${m.transits.length} slow-planet indicator${m.transits.length > 1 ? "s" : ""}`,
    items(m.transits.map(esc)) + `<p class="r-note">Transits are a supporting indicator, not proof on their own.</p>`));
  return rows.join("");
}

function runningHtml(m) {
  const run = items(m.running.map(p => `<b>${esc(p.lord)} ${esc(p.level)}</b>, ${esc(p.period)}<br><span class="r-muted">${esc(p.link)}</span>`));
  const win = m.windows.length ? `<h4>Periods in the range asked about</h4>${items(m.windows.map(w => `${esc(w.period)}: ${esc(w.text)}`))}` : "";
  return `${run}${win}${m.timingNote ? `<p class="r-note">${esc(m.timingNote)}</p>` : ""}`;
}

function conflictsHtml(c) {
  if (!c.mixed.length && !c.alone.length) return "";
  const mixed = c.mixed.map(x => `<div class="r-conflict"><h4>${esc(x.planet)}</h4>
    ${items([...x.supports.map(t => `<span class="dir up">▲ Supports</span> ${esc(t)}`), ...x.weakens.map(t => `<span class="dir down">▼ Weakens</span> ${esc(t)}`)], "plain")}</div>`);
  const alone = c.alone.length ? `<div class="r-conflict"><h4>Other weakening factors</h4>${items(c.alone.map(x => `<span class="dir down">▼ Weakens</span> ${esc(x.text)}`), "plain")}</div>` : "";
  return `<section class="r-card r-conflicts" aria-labelledby="rConflicts"><h3 id="rConflicts">Conflicting indicators</h3>
    <p class="r-note">Where chart factors point both ways, both are shown and neither is averaged away. These cues are general conventions applied by this app, not rules taught in the lessons.</p>${mixed.join("")}${alone}</section>`;
}

function sideHtml(m) {
  const period = m.running.length
    ? `<section class="r-card r-side-card"><h3>Current period</h3>${m.running.map(p => `<div class="r-period"><b>${esc(p.lord)} ${esc(p.level)}</b><span>${esc(p.period)}</span></div>`).join("")}</section>` : "";
  const src = m.sources.length
    ? `<section class="r-card r-side-card"><h3>Sources from the lessons</h3><ul class="r-sources">${m.sources.map(t => {
      const href = t.link ? lessonLink({ url: t.link, timestamp: t.at }) : null;
      const head = `Lesson ${esc(t.lesson_seq)}${t.at ? ` · ${esc(t.at)}` : ""}`;
      return `<li><span class="r-src-head">${href ? `<a href="${esc(href)}" target="_blank" rel="noopener">${head} <span aria-hidden="true">↗</span><span class="sr-only"> (opens the video)</span></a>` : head}</span>
        <span class="r-src-text">${esc(clip(t.says, SOURCE_SAYS_CHARS))}</span><span class="r-muted">Used for: ${esc(t.factors.join("; "))}</span></li>`;
    }).join("")}</ul></section>` : `<section class="r-card r-side-card"><h3>Sources from the lessons</h3><p class="r-muted">No lesson teaches these exact factors, so nothing here rests on a lecture.</p></section>`;
  return `${period}${src}`;
}

function badges(claims) {
  const n = (claims && claims.mismatches ? claims.mismatches.length : 0);
  const check = n ? `<span class="badge warn"><span aria-hidden="true">!</span> ${n} statement${n > 1 ? "s" : ""} contradict the calculation</span>`
    : `<span class="badge ok"><span aria-hidden="true">✓</span> No contradictions found in the checkable statements</span>`;
  return `<div class="r-badges"><span class="badge ok"><span aria-hidden="true">✓</span> Chart facts calculated by the toolkit</span>${check}</div>`;
}

/** The summary section first, the rest of the model's answer folded under it; the whole answer when it has no summary. */
function interpretationHtml(answer) {
  const { leadTitle, lead, rest } = splitAnswer(answer);
  if (!lead) return `<div class="r-answer">${markdown(rest, HEADING_SHIFT)}</div>`;
  const full = rest ? `<details class="r-row r-full"><summary><span class="r-sum"><b>Full interpretation</b><small>The model's complete reading: placements, lordship, timing and cautions</small></span></summary>
    <div class="r-body r-answer">${markdown(rest, HEADING_SHIFT)}</div></details>` : "";
  return `<div class="r-answer r-lead"><h4>${esc(leadTitle)}</h4>${markdown(lead, HEADING_SHIFT)}</div>${full}`;
}

/**
 * The reading's HTML for one answer.
 * @param {object} result the analyze_chart_topic result
 * @param {string} answer the model's markdown answer
 * @param {{ mismatches?: object[] } | undefined} claims
 */
export function readingHtml(result, answer, claims) {
  const m = buildReading(result);
  const facts = m.facts.length ? `<ul class="r-facts">${m.facts.map(f => `<li><span>${esc(f.label)}</span><b>${esc(f.value)}</b>${f.note ? `<small>${esc(f.note)}</small>` : ""}</li>`).join("")}</ul>` : "";
  const gaps = m.gaps.length ? section(`Not covered by the lessons (${m.gaps.length})`, "Nothing is filled in for these", items(m.gaps.map(esc))) : "";
  const missing = m.missing.length ? `<p class="r-callout">${m.missing.map(esc).join(" ")}</p>` : "";
  return `<article class="reading" aria-label="${esc(m.title)}">
    <header class="r-head"><p class="kicker">${esc(m.ascendant)} ascendant</p><h2>${esc(m.title)}</h2><p class="r-sub">${m.subtitle.map(esc).join(" · ")}</p></header>
    <div class="r-grid"><div class="r-main">
      <section class="r-card r-interp" aria-labelledby="rInterp"><h3 id="rInterp" class="sr-only">Interpretation</h3>${badges(claims)}${facts}
        ${interpretationHtml(answer)}</section>
      ${conflictsHtml(m.conflicts)}${missing}
      <section class="r-card" aria-labelledby="rShapes"><h3 id="rShapes">What shapes this reading</h3>${evidenceRows(m)}${gaps}
        ${m.legend ? `<p class="r-note r-legend">${esc(m.legend)}</p>` : ""}</section>
      <details class="r-row r-tech"><summary><span class="r-sum"><b>Technical details</b><small>The raw calculation this reading was built from</small></span></summary>
        <div class="r-body"><pre class="raw">${esc(JSON.stringify(result, null, 2))}</pre></div></details>
    </div><aside class="r-side" aria-label="Period and sources">${sideHtml(m)}</aside></div></article>`;
}
