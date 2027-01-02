// What her face does while somebody speaks (v4/listen.js), picture by picture, with a clock of its own.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
// @ts-expect-error a plain script of the page
import { Listening } from "../../public/assets/sofia/v4/listen.js";

type Look = Record<string, number>;
const KEYS = ["smile", "xEyeSmile", "browUp", "furrow", "xSad", "xEyesWide", "pitch", "roll", "z", "blink"];
const r = (reaction: string, more = {}) => ({ type: "reaction", reaction, line: 1, clause_id: 0, intensity: 0.5, attack_ms: 300, hold_ms: 800, release_ms: 900, expires_ms: 1500, ...more });
function face() {
  let t = 0; const l = new Listening(() => t, () => 1), film: [number, Look][] = [];
  return { l, film, run(ms: number) { for (const end = t + ms; t < end; t += 1000 / 60) film.push([t, { ...l.frame() }]); return film.at(-1)![1]; } };
}
const jump = (film: [number, Look][]) => Math.max(...film.slice(1).map(([, o], i) => Math.max(...KEYS.map((k) => Math.abs(o[k] - film[i][1][k]) / (k === "z" ? 30 : /pitch|roll/.test(k) ? 4 : 1)))));

test("the copy of clauses.js is the original", () => {
  const at = (p: string) => readFileSync(new URL(p, import.meta.url));
  assert.ok(at("../session/clauses.js").equals(at("../../public/assets/sofia/v4/clauses.js")), "copy frontend/src/session/clauses.js to public/assets/sofia/v4 again");
});
test("nothing said: nothing is added", () => { const f = face(); const o = f.run(3000); for (const k of KEYS) assert.ok(Math.abs(o[k]) < 1e-9, k); });
test("attentive: the eyes are seen moving within three pictures, the head comes later", () => {
  const f = face(); f.run(50); f.l.attend(); const a = f.run(50);
  assert.ok(a.xEyesWide > 0.15 && a.browUp > 0.1, JSON.stringify(a)); assert.equal(a.roll, 0);
  f.l.attend(true); const b = f.run(450); assert.ok(b.roll > 0.9 && b.z > 10);
  const c = f.run(1800); assert.ok(c.xEyesWide < b.xEyesWide && c.xEyesWide > 0.1, "nobody keeps his eyes wide, and she stays attentive");
});
test("smile, then the look for a difficulty: one takes over from the other without a jump", () => {
  const f = face(); f.l.attend(true); f.l.react(r("warm_smile")); const a = f.run(450); assert.ok(a.smile > 0.2);
  f.l.react(r("focused", { clause_id: 1, hold_ms: 2200 })); const b = f.run(400); assert.ok(b.furrow > 0.25 && b.smile < 0.02, JSON.stringify(b)); f.run(6000);
  assert.ok(jump(f.film) < 0.16, `largest step ${jump(f.film)}`);
});
test("taken back: gone softly, and what waits never comes", () => {
  const f = face(); f.l.react(r("warm_smile")); f.l.react(r("nod", { clause_id: 1 }), 600); f.run(400); f.l.takeBack(1, 0); const a = f.run(120); assert.ok(a.smile > 0.03); const b = f.run(300); assert.ok(Math.abs(b.smile) < 1e-3);
  f.run(1200); assert.ok(Math.min(...f.film.map(([, o]) => o.pitch)) > -0.01, "the nod that waited");
  f.l.react(r("focused", { line: 2 })); f.run(400); f.l.takeBack(1, 0); assert.ok(f.run(100).furrow > 0.2, "another line stays");
});
test("she never moves on top of her own speaking", () => {
  const f = face(); f.l.attend(true); f.l.react(r("warm_smile")); f.l.react(r("nod")); f.run(300); f.l.speaking(true); f.l.react(r("nod")); f.run(220); const o = f.run(400); for (const k of KEYS) assert.ok(Math.abs(o[k]) < 1e-9, k);
});
test("too late is never, two large movements are never at once", () => {
  const f = face(); f.l.react(r("nod"), -1600); assert.ok(Math.abs(f.run(300).pitch) < 1e-9);
  f.l.react(r("head_tilt", { attack_ms: 550, hold_ms: 1300 })); f.run(200); f.l.react(r("nod")); f.run(300); assert.ok(f.film.at(-1)![1].pitch > -0.01);
});
test("every word of the contract does something, `still` does nothing", () => {
  for (const name of ["nod", "double_nod", "slow_lids", "brow_raise", "warm_smile", "soft_concern", "focused", "brief_surprise", "head_tilt", "firm"]) {
    const f = face(); f.l.react(r(name)); f.run(1000); const most = Math.max(...f.film.map(([, o]) => Math.max(...KEYS.map((k) => Math.abs(o[k]))))); assert.ok(most > 0.15, `${name}: ${most}`); assert.ok(jump(f.film) < 0.16, `${name}: step ${jump(f.film)}`);
  }
  const f = face(); f.l.react(r("still")); f.run(1000); assert.ok(f.film.every(([, o]) => KEYS.every((k) => Math.abs(o[k]) < 1e-9)));
});
