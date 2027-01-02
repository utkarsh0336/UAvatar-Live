import assert from "node:assert/strict";
import { test } from "node:test";
import { Hm } from "./hm.ts";

const desk = () => {
  const d = { played: [] as string[], ended: 0 };
  return Object.assign(d, { hm: new Hm({ play: (sound) => (d.played.push(sound), { until: 2, end: () => d.ended++ }) }) });
};
const call = (more = {}) => ({ line: 2, at: 16000, until: 24000, sound: "a", ...more });

test("in the gap and only there, and only if it is still quiet", () => {
  for (const [spoken, quiet, line, plays] of [[15999, true, 2, 0], [16000, true, 2, 1], [24000, true, 2, 0], [16000, false, 2, 0], [16000, true, 3, 0]] as const) {
    const d = desk();
    d.hm.take(call(), 2);
    assert.equal(d.hm.tick(spoken, quiet, line, 1), plays === 1);
    assert.equal(d.played.length, plays, `${spoken} ${quiet} ${line}`);
  }
});

test("once; a gap that was missed does not come later; of an older line nothing", () => {
  const d = desk();
  d.hm.take(call({ line: 1 }), 2);
  d.hm.tick(16000, true, 2, 1);
  d.hm.take(call(), 2);
  d.hm.tick(16000, false, 2, 1);
  d.hm.tick(16320, true, 2, 1);
  assert.equal(d.played.length, 0);
  d.hm.take(call(), 2);
  d.hm.tick(16640, true, 2, 1);
  d.hm.tick(16960, true, 2, 1);
  assert.equal(d.played.length, 1);
});

test("he goes on: it ends at once, and what waits is gone; when it is over by itself nothing is ended", () => {
  const d = desk();
  d.hm.take(call(), 2);
  d.hm.tick(16000, true, 2, 1);
  assert.equal(d.hm.sounds, true);
  d.hm.take(call({ at: 17000 }), 2);
  d.hm.stop();
  assert.deepEqual([d.ended, d.hm.sounds, d.hm.tick(17000, true, 2, 1.1)], [1, false, false]);
  d.hm.take(call(), 2);
  d.hm.tick(16000, true, 2, 1.5);
  d.hm.tick(16320, true, 2, 2.1);
  d.hm.stop();
  assert.equal(d.ended, 1);
});
