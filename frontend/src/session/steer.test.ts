import assert from "node:assert/strict";
import { test } from "node:test";
import { Steer, WAYS, bent, readPoints } from "./steer.ts";
import type { Cue } from "./cues.ts";

const POINTS = { eyes: [[0.43, 0.32], [0.57, 0.32]], brows: [[0.42, 0.27], [0.58, 0.27]], mouth: [[0.45, 0.44], [0.55, 0.44]], head: [0.5, 0.3, 0.21, 0.3], neck: [0.5, 0.6] };
const points = readPoints(POINTS)!;
const line = (reaction: string, more = {}) => ({ type: "reaction", what: { v: 1, session_id: "s", turn_id: 1, clause_id: 0, line: 1, phase: "listening", reaction, emotion: "neutral", intensity: 0.6, attack_ms: 300, hold_ms: 2000, release_ms: 900, clock: "input", offset_samples: 0, sample_rate: 16000, expires_ms: 1000, confidence: 1, source: "words", ...more } }) as Cue;
const film = (cues: [number, Cue][], speaks = (_: number) => false, calm = false) => {
  const s = new Steer(points, calm), out = [], left = [...cues];
  for (let i = 0; i < 600; i++) {
    while (left.length && left[0][0] <= i / 60) s.take(left.shift()![1]);
    out.push({ ...s.step(i / 60, speaks(i / 60)), moves: s.moves });
  }
  return out;
};

test("points: only whole and possible ones; without them nothing is moved", () => {
  assert.deepEqual(readPoints(POINTS), POINTS);
  for (const no of [null, undefined, {}, [], { ...POINTS, eyes: [[0.43, 0.32]] }, { ...POINTS, eyes: [[0.57, 0.32], [0.43, 0.32]] }, { ...POINTS, mouth: [[0.45, 1.4], [0.55, 0.44]] }, { ...POINTS, head: [0.5, 0.3, 0, 0.3] }, { ...POINTS, neck: "x" }]) assert.equal(readPoints(no), null);
});

test("by itself it does nothing at all: breath, blinks and glances belong to the film", () => {
  for (const b of film([])) assert.ok([b.browsUp, b.browsDown, b.lid, b.glad, b.serious, b.x, b.y, b.roll].every((v) => Math.abs(v) < 1e-9), JSON.stringify(b));
});

test("the first sound: brows within 100 ms, and afterwards the film is as it was; no way is longer than the skin bears", () => {
  const x = film([[1, { type: "onset", ago: 300 }], [1.4, { type: "calm" }]]);
  assert.ok(x[66].browsUp > 0.12);
  assert.ok(x[150].browsUp < 1e-9 && !x[150].moves);
  for (const r of ["nod", "double_nod", "warm_smile", "focused", "soft_concern", "head_tilt", "firm", "brief_surprise"]) for (const b of film([[1, { type: "onset", ago: 300 }], [1.5, line(r, { intensity: 1 })]])) {
    assert.ok(Math.abs(b.x) <= WAYS.most && Math.abs(b.y) <= WAYS.most && Math.abs(b.roll) < 0.03, r);
    assert.ok([b.browsUp, b.browsDown, b.lid, b.glad, b.serious].every((v) => v >= 0 && v <= 1), r);
  }
});

test("when his answer begins all of it is gone within 0.2 s, without a jump; less motion wished: the head stays", () => {
  const x = film([[1, line("warm_smile")]], (t) => t >= 2);
  assert.ok(x[118].glad > 0.5 && x[133].glad < 1e-3);
  for (let i = 1; i < x.length; i++) assert.ok(Math.abs(x[i].glad - x[i - 1].glad) < 0.2);
  const calm = film([[1, { type: "onset", ago: 300 }], [1.5, line("nod")]], undefined, true);
  assert.ok(calm.every((b) => b.x === 0 && b.y === 0 && b.roll === 0) && calm.some((b) => b.browsUp > 0.2));
});
