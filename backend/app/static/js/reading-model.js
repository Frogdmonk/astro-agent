// The structured reading for one topic analysis (career, marriage, ...), built only from the `analyze_chart_topic`
// tool result. Pure functions, no DOM: nothing here calculates astrology, it only selects, orders and words values the
// server already calculated, so the view can be tested with a fixture.

export const TOPIC_TITLES = {
  career: "Career", marriage: "Marriage", wealth: "Wealth", education: "Education", family: "Family",
  personality: "Personality", spirituality: "Spirituality", health: "Health",
};
export const GRADE_LABELS = {
  strong: "Strong lecture support", moderate: "Moderate lecture support", limited: "Limited lecture support", unsupported: "Not covered by the lessons",
};
const STRENGTH_LABELS = { meets_requirement: "Meets its requirement", below_requirement: "Below its requirement" };
const LEVELS = { mahadasha: "Mahadasha", antardasha: "Antardasha", pratyantardasha: "Pratyantardasha" };
const SUFFIX = ["th", "st", "nd", "rd"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const ordinal = n => { const v = n % 100; return `${n}${SUFFIX[(v - 20) % 10] || SUFFIX[v] || SUFFIX[0]}`; };
export const cap = s => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

/** "2026-09-28T12:42:01+05:30" -> "28 Sep 2026": the date as written in the birth time zone, no conversion. */
export function dateText(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}` : "";
}
const range = p => `${dateText(p.start)} to ${dateText(p.end)}`;
const list = items => (items.length <= 1 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`);

/** The last successful topic analysis among a turn's tool events, or null. */
export function topicResult(tools) {
  const hits = (tools || []).filter(t => t.ok && t.name === "analyze_chart_topic" && t.result && Array.isArray(t.result.houses));
  return hits.length ? hits.at(-1).result : null;
}

function houseRow(h) {
  const lord = h.lord || {};
  const facts = [
    `${h.sign} house`,
    lord.planet ? `lord ${lord.planet} sits in the ${ordinal(lord.house)} house (${lord.sign})${lord.dignity ? `, ${lord.dignity}` : ""}` : null,
    h.occupants && h.occupants.length ? `occupied by ${list(h.occupants)}` : "no planet in it",
    h.aspected_by && h.aspected_by.length ? `aspected by ${list(h.aspected_by)}` : null,
  ].filter(Boolean);
  return { title: `${ordinal(h.house)} house · ${h.role || ""}`.replace(/ · $/, ""), facts, knowledge: h.knowledge || null };
}

function planetRow(p) {
  const notes = [p.dignity, p.retrograde ? "retrograde" : null, p.combust ? "combust" : null,
    p.functional_nature ? `${p.functional_nature} for this ascendant` : null].filter(Boolean);
  return {
    title: p.planet,
    facts: [
      `${p.sign}${p.degree ? ` ${p.degree}` : ""}, ${ordinal(p.house)} house${p.nakshatra ? `, ${p.nakshatra}` : ""}`,
      p.rules_houses && p.rules_houses.length ? `rules the ${list(p.rules_houses.map(ordinal))} house${p.rules_houses.length > 1 ? "s" : ""}` : null,
      notes.length ? cap(list(notes)) : null,
      p.strength ? `Shadbala: ${STRENGTH_LABELS[p.strength] || p.strength}` : null,
    ].filter(Boolean),
    strength: p.strength || null, dispositors: p.dispositors || null, knowledge: p.knowledge || null,
  };
}

/** Planets with both supporting and weakening cues first, then the other weakening cues. Each cue says which way it points. */
function conflicts(r) {
  const weak = r.weakening || [], good = r.supporting || [], both = new Set(r.contradictions || []);
  const mixed = [...both].map(planet => ({
    planet, supports: good.filter(c => c.planet === planet).map(c => c.text), weakens: weak.filter(c => c.planet === planet).map(c => c.text),
  }));
  const alone = weak.filter(c => !both.has(c.planet)).map(c => ({ planet: c.planet, text: c.text }));
  return { mixed, alone };
}

function running(r) {
  const chain = (r.timing && r.timing.running) || [];
  return chain.map(p => {
    const l = p.links || {};
    const link = [l.rules && l.rules.length ? `rules ${list(l.rules.map(ordinal))} house${l.rules.length > 1 ? "s" : ""}` : null,
      l.occupies ? `sits in the ${ordinal(l.occupies)} house` : null,
      l.aspects && l.aspects.length ? `aspects the ${list(l.aspects.map(ordinal))} house${l.aspects.length > 1 ? "s" : ""}` : null].filter(Boolean);
    return { level: LEVELS[p.level] || p.level, lord: p.lord, period: range(p), link: link.length ? `Links to this topic: ${list(link)}` : "No direct link to this topic's houses", direct: Boolean(p.direct_link) };
  });
}

function windows(r) {
  return ((r.timing && r.timing.windows) || []).map(w => ({
    period: range(w), text: `${w.mahadasha} Mahadasha, ${w.antardasha} Antardasha${w.antardasha_direct_link ? " (direct link to this topic)" : ""}`,
  }));
}

function divisional(r) {
  const d = r.divisional;
  if (!d) return null;
  const sig = Object.entries(d.significators || {}).map(([planet, v]) => `${planet}: ${v.sign}, ${ordinal(v.house)} house${v.dignity ? `, ${v.dignity}` : ""}`);
  const lord = d.lord_in_varga;
  return {
    varga: d.varga,
    summary: `${d.varga} ${ordinal(d.primary_house)} house is ${d.house_sign}${lord ? `; its lord ${d.house_lord} sits in the ${ordinal(lord.house)} house (${lord.sign})` : ""}`,
    facts: [d.occupants && d.occupants.length ? `Occupied by ${list(d.occupants)}` : `No planet in the ${d.varga} ${ordinal(d.primary_house)} house`, ...sig],
  };
}

/** Each distinct lecture teaching once, with the chart factors it was matched to and how well it fits them. */
export function sources(r) {
  const seen = new Map();
  const rows = [...(r.houses || []).map(h => [`lord of the ${ordinal(h.house)} house`, h.knowledge]), ...(r.planets || []).map(p => [p.planet, p.knowledge])];
  for (const [factor, k] of rows) {
    for (const t of (k && k.teachings) || []) {
      if (t.repeat_of_above || !t.id) continue;
      const have = seen.get(t.id) || { ...t, factors: [] };
      have.factors.push(`${factor} (${k.quality}, ${k.basis} match)`);
      seen.set(t.id, have);
    }
  }
  return [...seen.values()];
}

export function transitRows(r) {
  return ((r.transits && r.transits.triggers) || []).map(t => {
    const bits = [`now in ${t.transit_sign}`, t.in_topic_house ? `in the ${ordinal(t.in_topic_house)} house` : null,
      t.aspects_topic_houses && t.aspects_topic_houses.length ? `aspects the ${list(t.aspects_topic_houses.map(ordinal))} house` : null].filter(Boolean);
    return `${t.planet}: ${bits.join(", ")}`;
  });
}

/** @returns the whole structured reading; every field is optional data the view shows only when present. */
export function buildReading(r) {
  const first = r.houses[0], planetsMeet = (r.planets || []).filter(p => p.strength === "meets_requirement").length;
  const withStrength = (r.planets || []).filter(p => p.strength).length;
  const lord = (first && first.lord) || {};
  const subtitle = ["Natal chart", r.divisional ? r.divisional.varga : null, r.timing ? "Vimshottari Dasha" : null, r.transits ? "Transits" : null].filter(Boolean);
  const facts = first && lord.planet ? [
    { label: `${ordinal(first.house)} house lord`, value: lord.planet, note: `${first.sign} house` },
    { label: "Natal placement", value: `${ordinal(lord.house)} house · ${lord.sign}`, note: lord.dignity ? cap(lord.dignity) : "" },
    lord.strength ? { label: "Shadbala", value: STRENGTH_LABELS[lord.strength] || lord.strength, note: "" } : null,
  ].filter(Boolean) : [];
  return {
    title: `${TOPIC_TITLES[r.topic] || cap(r.topic)} analysis`, subtitle, ascendant: r.ascendant, facts,
    houses: r.houses.map(houseRow), planets: (r.planets || []).map(planetRow),
    strengthSummary: withStrength ? `${planetsMeet} of ${withStrength} planets meet their Shadbala requirement` : "",
    links: (r.links || []).map(l => l.text), conflicts: conflicts(r), divisional: divisional(r),
    running: running(r), windows: windows(r), timingNote: (r.timing && r.timing.note) || "", transits: transitRows(r), sources: sources(r),
    gaps: r.knowledge_gaps || [], missing: [...(r.missing || []), ...(r.time_sensitivity || [])], legend: r.evidence_grades || "",
  };
}

const LEAD_PRIORITY = [/conclusion|synthesis|in short|bottom line/i, /summary|overview/i];

/**
 * Split a model answer into the section that works as its summary (conclusion, synthesis, overview) and the rest, so the
 * summary can be read first. Nothing is dropped or reworded: with no such section, `lead` is empty and `rest` is all of it.
 * A leading "# Title" line is removed because the reading shows its own title.
 */
export function splitAnswer(markdown) {
  const text = String(markdown || "").replace(/^\s*#\s+[^\n]*\n+/, "");
  const lines = text.split("\n");
  const starts = lines.flatMap((l, i) => (/^#{2,3}\s+/.test(l) ? [i] : []));
  const sections = starts.map((start, k) => ({ title: lines[start].replace(/^#+\s+/, "").trim(), start, end: starts[k + 1] ?? lines.length }));
  const pick = LEAD_PRIORITY.map(re => sections.find(s => re.test(s.title))).find(Boolean);
  const body = pick ? lines.slice(pick.start + 1, pick.end).join("\n").trim() : "";
  if (!pick || !body) return { leadTitle: "", lead: "", rest: text.trim() };
  return { leadTitle: pick.title, lead: body, rest: [...lines.slice(0, pick.start), ...lines.slice(pick.end)].join("\n").trim() };
}
