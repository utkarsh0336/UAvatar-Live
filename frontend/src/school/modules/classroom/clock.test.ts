import assert from "node:assert/strict";
import { test } from "node:test";
import { audible, clockNow, wish } from "./clock.ts";

test("the clock of a slower lesson goes slower, after the same wait", () => {
  const since = performance.now() - 10_000;
  assert.ok(Math.abs(clockNow({ t: 5, playing: true, wait: 0 }, since, 99).t - 15) < 0.1);
  assert.ok(Math.abs(clockNow({ t: 5, playing: true, wait: 2, rate: 0.85 }, since, 99).t - 11.8) < 0.1);
  assert.equal(clockNow({ t: 5, playing: true, wait: 20, rate: 0.85 }, since, 99).waiting, true);
  assert.equal(clockNow({ t: 5, playing: false, wait: 0, rate: 0.85 }, since, 99).t, 5);
  assert.equal(clockNow({ t: 5, playing: true, wait: 0 }, since, 12).playing, false);
});

test("a sentence that is over does not begin once more", () => {
  assert.deepEqual([0, 2, 2.9, 3, 3.4].map((into) => audible(into, 3)), [true, true, false, false, false]);
});

test("a weak line, and a page that nobody looks at, get no pictures of his face", () => {
  assert.equal(wish("board", "online", false), "full");
  assert.equal(wish("student", "online", false), "half");
  assert.equal(wish("board", "weak", false), "none");
  assert.equal(wish("student", "offline", false), "none");
  assert.equal(wish("student", "online", true), "none");
});
