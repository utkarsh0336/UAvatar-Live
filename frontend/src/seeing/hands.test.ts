import assert from "node:assert/strict";
import { test } from "node:test";
import { raised } from "./hands.ts";

/** Points of a body at a laptop: nose, mouth and shoulders as the network gives them; the right arm as asked for, the left one on the table. */
function body(wrist: [number, number], elbow: [number, number] = [71, 98], seen = 4) {
  const p = new Float32Array(39 * 5).fill(4);
  const put = (i: number, x: number, y: number, s = 4) => p.set([x, y, 0, s, 4], i * 5);
  for (const [i, x, y] of [[0, 133, 39], [9, 137, 48], [10, 129, 48], [11, 159, 83], [12, 109, 74], [13, 186, 124], [15, 212, 148], [33, 134, 190], [34, 134, 10]]) put(i, x, y);
  put(14, ...elbow);
  put(16, ...wrist, seen);
  return p;
}

test("a hand beside the head is up, although it is not above it", () => {
  assert.equal(raised(body([70, 56]), 0.99), "up");
  assert.equal(raised(body([70, 20]), 0.99), "up");
});

test("a hand at the chin, a phone at the ear, arms on the table and a hidden hand are not", () => {
  for (const [what, points] of Object.entries({ chin: body([126, 58], [90, 110]), ear: body([108, 42], [88, 95]), table: body([75, 140], [80, 110]), hidden: body([70, 56], [71, 98], -3), flat: body([60, 62], [72, 74]) })) assert.notEqual(raised(points, 0.99), "up", what);
  assert.notEqual(raised(body([70, 56]), 0.5), "up", "when it is not even clear that there is a body");
});
