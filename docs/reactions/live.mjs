/** The cases of cases-live.json in JavaScript, every message of every case and seed as JSON: node docs/reactions/live.mjs [seeds]. backend/tests/test_clauses.py compares them with Python. */
import { readFileSync } from "node:fs";
import { LANGUAGES, Line, talk } from "../../frontend/src/session/clauses.js";

const data = JSON.parse(readFileSync(new URL("./cases-live.json", import.meta.url), "utf8")), seeds = Number(process.argv[2] ?? 3);
const at = (s) => Math.round(s * 16000);

function play(c, seed) {
  const line = new Line(seed, LANGUAGES, { session_id: "case", person: c.person ?? "caller" }), out = [], before = c.before ?? [];
  let t = 1;
  before.forEach((text, i) => {
    line.begins(i + 1, i + 1, at(t));
    line.heard(text, null, at(t + 2));
    line.ends(at(t + 2.6), text);
    t += 2.6 + 3;
  });
  line.begins(before.length + 1, before.length + 1, at(t));
  const steps = c.ear.map((g) => [g[0], 1, (n) => line.heard(g[1], g[2], n)]);
  for (const [a, b] of c.pauses ?? []) steps.push([a, 0, (n) => line.pause(n)], ...(b === null ? [] : [[b, 2, (n) => line.goes_on(n)]]));
  steps.push([c.ends, 3, (n) => (c.dropped ? line.dropped() : line.ends(n, c.final))]);
  for (const [second, , go] of steps.sort((a, b) => a[0] - b[0] || a[1] - b[1])) out.push(...go(at(t + second)));
  return out;
}

const all = {};
for (const c of [...data.cases, ...data.later, ...data.heard, ...data.heard_later]) all[c.id] = Array.from({ length: seeds }, (_, seed) => play(c, seed));
all.talk = data.talk.map(([language, text]) => [...talk(text, language)].sort().join(" "));
process.stdout.write(JSON.stringify(all));
