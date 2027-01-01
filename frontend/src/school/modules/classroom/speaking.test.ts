import assert from "node:assert/strict";
import test from "node:test";
import { LONGEST, Speaking, type Heard } from "./speaking.ts";

const RATE = 48000, PIECE = 4096;
/** Pieces of sound: [seconds, loudness]. Gives what was heard, with the second. */
function play(s: Speaking, ...parts: [number, number][]) {
  const out: [Heard, number][] = [];
  let at = 0, k = 0;
  for (const [seconds, loud] of parts)
    for (let i = 0; i < (seconds * RATE) / PIECE; i++) {
      const what = s.hears(Float32Array.from({ length: PIECE }, () => Math.sin(k++ / 20) * loud * Math.SQRT2), RATE);
      at += PIECE / RATE;
      if (what) out.push([what, at]);
    }
  return out;
}

test("the first word and the end are noticed, once each", () => {
  const got = play(new Speaking(), [1, 0.002], [1.5, 0.1], [0.8, 0.002], [1, 0.08], [4, 0.002]);
  assert.deepEqual(got.map(([w]) => w), ["speaks", "ended"]);
  assert.ok(Math.abs(got[0][1] - 1.3) < 0.2, String(got[0][1]));
  assert.ok(Math.abs(got[1][1] - 6.3) < 0.3, `a breath of 0.8 s is not the end: ${got[1][1]}`);
});
test("a loud room: its hum is no voice, and a voice above it is", () => {
  assert.deepEqual(play(new Speaking(), [5, 0.02]), []);
  assert.deepEqual(play(new Speaking(), [2, 0.02], [1, 0.15], [3, 0.02]).map(([w]) => w), ["speaks", "ended"]);
});
test("the noise of the room is learned, and the next time it is known from the first moment", () => {
  const first = new Speaking();
  play(first, [6, 0.05]);
  assert.ok(Math.abs(first.noise - 0.05) < 0.01, String(first.noise));
  assert.deepEqual(play(new Speaking(1, first.noise), [3, 0.06]), []);
  assert.deepEqual(play(new Speaking(1, first.noise), [1, 0.05], [1, 0.3], [3, 0.05]).map(([w]) => w), ["speaks", "ended"]);
});
test("a knock is no word, and silence alone ends nothing", () => assert.deepEqual(play(new Speaking(), [1, 0.002], [0.1, 0.5], [12, 0.002]), []));
test("who chose more time has more time, and without a limit only the button ends it", () => {
  const more = play(new Speaking(2), [1, 0.002], [1, 0.1], [6, 0.002]);
  assert.ok(more[1][0] === "ended" && more[1][1] > 5.8, JSON.stringify(more));
  assert.deepEqual(play(new Speaking(null), [1, 0.002], [1, 0.1], [20, 0.002]).map(([w]) => w), ["speaks"]);
});
test("it ends before the service would refuse it", () => {
  const got = play(new Speaking(null), [40, 0.1]);
  assert.deepEqual(got.map(([w]) => w), ["speaks", "long"]);
  assert.ok(got[1][1] <= LONGEST + 0.1 && LONGEST < 30);
});
