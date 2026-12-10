// Unit tests for the topic-reading view model (pure functions). Run: node --test tests/ui/reading_model.test.mjs
// The fixture is a recorded /api/chat stream for the public book example chart; its tool result is real toolkit output.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { buildReading, dateText, ordinal, sources, splitAnswer, topicResult } from "../../app/static/js/reading-model.js";

const events = fs.readFileSync(new URL("./fixtures/career_book118.ndjson", import.meta.url), "utf8").trim().split("\n").map(JSON.parse);
const tools = events.filter(e => e.type === "tool");
const result = topicResult(tools);

test("the topic result is the successful analyze_chart_topic tool output, and nothing else qualifies", () => {
  assert.equal(result.topic, "career");
  assert.equal(topicResult([]), null);
  assert.equal(topicResult([{ ok: false, name: "analyze_chart_topic", result: result }]), null);
  assert.equal(topicResult([{ ok: true, name: "calculate_kundli", result: result }]), null);
});

test("every displayed chart value is copied from the tool result, none is computed", () => {
  const m = buildReading(result);
  const lord = result.houses[0].lord;
  assert.equal(m.title, "Career analysis");
  assert.equal(m.facts[0].value, lord.planet);
  assert.equal(m.facts[1].value, `${ordinal(lord.house)} house · ${lord.sign}`);
  assert.equal(m.houses.length, result.houses.length);
  assert.equal(m.planets.length, result.planets.length);
  assert.deepEqual(m.subtitle, ["Natal chart", result.divisional.varga, "Vimshottari Dasha"]);
  assert.equal(m.running[0].lord, result.timing.running[0].lord);
});

test("contradicting planets list both directions; nothing is dropped or merged", () => {
  const m = buildReading(result);
  assert.deepEqual(m.conflicts.mixed.map(x => x.planet), result.contradictions);
  for (const x of m.conflicts.mixed) assert.ok(x.supports.length && x.weakens.length);
});

test("dates are shown as written in the birth time zone, not converted", () => {
  assert.equal(dateText("2026-09-28T12:42:01.250510+05:30"), "28 Sep 2026");
  assert.equal(dateText("2043-01-01T00:00:00+05:30"), "1 Jan 2043");
  assert.equal(dateText("not a date"), "");
});

test("ordinals", () => {
  assert.deepEqual([1, 2, 3, 4, 10, 11, 12, 13, 21].map(ordinal), ["1st", "2nd", "3rd", "4th", "10th", "11th", "12th", "13th", "21st"]);
});

test("each lesson is listed once, with every factor it was matched to", () => {
  const list = sources(result);
  assert.equal(new Set(list.map(s => s.id)).size, list.length);
  assert.ok(list.every(s => s.factors.length >= 1 && s.lesson_seq));
});

test("splitAnswer puts the conclusion first and loses no text", () => {
  const md = "# Title\n\n## Natal picture\nA\n\n## Conclusion\nB line\n\n## Cautions\nC";
  const { leadTitle, lead, rest } = splitAnswer(md);
  assert.equal(leadTitle, "Conclusion");
  assert.equal(lead, "B line");
  assert.ok(rest.includes("Natal picture") && rest.includes("Cautions") && !rest.includes("# Title"));
});

test("splitAnswer with no summary section returns the whole answer", () => {
  const { lead, rest } = splitAnswer("## Placements\nA\n\n## Timing\nB");
  assert.equal(lead, "");
  assert.ok(rest.includes("Placements") && rest.includes("Timing"));
  assert.equal(splitAnswer("## Conclusion\n").lead, ""); // an empty summary is not a summary
});

test("the recorded answer has a summary section to lead with", () => {
  const answer = events.find(e => e.type === "answer").text;
  assert.ok(splitAnswer(answer).lead.length > 100);
});

test("text from the model, the knowledge base or the tool result can never inject markup", async () => {
  const { readingHtml } = await import("../../app/static/js/reading.js");
  const evil = '<img src=x onerror="alert(1)">';
  const bad = structuredClone(result);
  bad.houses[0].lord.planet = evil;
  bad.houses[0].knowledge.teachings[0].says = evil;
  bad.houses[0].knowledge.teachings[0].link = "javascript:alert(1)";
  bad.knowledge_gaps = [evil];
  bad.contradictions = [evil];
  bad.weakening = [{ planet: evil, text: evil, basis: "convention" }];
  const html = readingHtml(bad, `## Conclusion\n${evil}\n\n[x](javascript:alert(1))`, { mismatches: [] });
  assert.ok(!/<img/i.test(html), "no raw tag survives");
  assert.ok(!/href="javascript:/i.test(html), "no script link survives");
});
