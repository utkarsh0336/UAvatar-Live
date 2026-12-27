import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { around, hand, LOOK, once, parts, people, settled, type Frame } from "./counting.ts";

const here = dirname(fileURLToPath(import.meta.url));

/** What NanoDet would say: empty lists, and at one place of the grid of 16 pixels a body whose edges are `away` cells from there. */
function said(at?: { column: number; row: number; sure: number; away: number; other?: number }) {
  return [8, 16, 32].flatMap((cell) => {
    const side = LOOK / cell, scores = new Float32Array(side * side * 80), edges = new Float32Array(side * side * 32);
    if (at && cell === 16) {
      const i = at.row * side + at.column;
      scores[i * 80] = at.sure;
      scores[i * 80 + 5] = at.other ?? 0;
      for (let e = 0; e < 4; e++) edges[i * 32 + e * 8 + at.away] = 50;
    }
    return [{ data: scores, dims: [1, side * side, 80] }, { data: edges, dims: [1, side * side, 32] }];
  });
}
const whole = { x: 0, w: 832 };

test("a body is found where the network says, in pixels of the picture", () => {
  assert.deepEqual(people(said(), 0.5, whole, 832), []);
  const [one, ...more] = people(said({ column: 10, row: 8, sure: 0.8, away: 3 }), 0.5, whole, 832);
  assert.equal(more.length, 0);
  for (const [name, is, wanted] of [["x", one.x, 239], ["y", one.y, 175], ["w", one.w, 192], ["h", one.h, 192]] as const) assert.ok(Math.abs(is - wanted) < 0.5, `${name} ${is}`);
});

test("what is not sure, or is surer to be something else, is nobody", () => {
  assert.equal(people(said({ column: 10, row: 8, sure: 0.39, away: 3 }), 0.5, whole, 832).length, 0);
  assert.equal(people(said({ column: 10, row: 8, sure: 0.5, away: 3, other: 0.7 }), 0.5, whole, 832).length, 0, "a chair");
  assert.throws(() => people([], 1, whole, 832), "another network is a mistake, not an empty room");
});

test("the picture is looked at whole and in two halves, and a body that a half cuts off is left to the others", () => {
  assert.deepEqual(parts(1000, 560), [{ x: 0, w: 1000 }, { x: 0, w: 600 }, { x: 400, w: 600 }]);
  assert.equal(parts(720, 1280).length, 1, "a picture that stands is not cut");
  const at = (column: number, part: { x: number; w: number }) => people(said({ column, row: 8, sure: 0.8, away: 3 }), 1, part, 1000)[0];
  assert.equal(Math.round(at(10, { x: 400, w: 416 }).x), 520, "in pixels of the whole picture");
  assert.equal(at(2, { x: 400, w: 600 }), undefined, "it touches the inner edge");
  assert.ok(at(2, { x: 0, w: 600 }), "at the edge of the picture itself it counts");
});

test("a body that was found in two parts counts once, two people beside each other count twice", () => {
  const f = (x: number, w: number, sure: number, h = 200): Frame => ({ x, y: 100, w, h, sure });
  assert.deepEqual(once([f(100, 100, 0.6), f(105, 98, 0.8), f(260, 100, 0.5)]).map((k) => k.sure), [0.8, 0.5]);
  assert.equal(once([f(100, 100, 0.8), f(110, 60, 0.5, 90)]).length, 1, "a head and a chest inside the whole body");
  assert.equal(once([f(100, 100, 0.8), f(160, 100, 0.7)]).length, 2);
});

test("the square for the arms leaves room for a hand above the head", () => {
  const sits = { x: 100, y: 300, w: 120, h: 150, sure: 1 }, stands = { x: 100, y: 100, w: 100, h: 300, sure: 1 };
  for (const f of [sits, stands])
    for (const s of around(f)) {
      assert.ok(s.y <= f.y - 0.09 * f.h, "above the head");
      assert.ok(Math.abs(s.x + s.side / 2 - (f.x + f.w / 2)) < 1e-6, "in the middle");
    }
});

const NOSE = 0, HIPS = 33, LONG = 34;
/** Points of a body: the heights of nose, wrists and elbows, and how well the wrists are seen (as the network says it: 0 is "half"). */
function body({ left = 160, right = 160, leftElbow = 140, rightElbow = 140, seen = 3 }) {
  const p = new Float32Array(39 * 5), y = (i: number, v: number) => (p[i * 5 + 1] = v);
  y(NOSE, 70), y(13, leftElbow), y(14, rightElbow), y(15, left), y(16, right), y(HIPS, 150), y(LONG, 40);
  p[15 * 5 + 3] = p[16 * 5 + 3] = seen;
  return p;
}
test("a hand is up when a wrist is above the nose and above its elbow", () => {
  assert.equal(hand(body({}), 0.99), "down");
  assert.equal(hand(body({ left: 20, leftElbow: 60 }), 0.99), "up");
  assert.equal(hand(body({ right: 20, rightElbow: 60 }), 0.4), "up", "either hand");
  assert.equal(hand(body({ left: 20, right: 20, leftElbow: 60, rightElbow: 60 }), 0.99), "up", "both hands of one person are one person");
  assert.equal(hand(body({ left: 85 }), 0.99), "unsure", "a hand at the chin is not up, and is looked at again");
  assert.equal(hand(body({ left: 20, leftElbow: 10 }), 0.99), "unsure", "arms behind the head");
  assert.equal(hand(body({ left: 20, leftElbow: 60, seen: -3 }), 0.99), "unsure", "a wrist that is only guessed");
  assert.equal(hand(body({ left: 20, leftElbow: 60 }), 0.1), "unsure", "not a body at all");
  assert.equal(hand(body({}), 0.5), "unsure");
});

test("one wrong picture among three changes nothing, and nobody raises a hand who is not there", () => {
  assert.deepEqual(settled([]), { people: 0, hands: 0 });
  assert.deepEqual(settled([{ people: 5, hands: 2 }, { people: 0, hands: 0 }, { people: 5, hands: 2 }]), { people: 5, hands: 2 });
  assert.deepEqual(settled([{ people: 9, hands: 9 }, { people: 1, hands: 1 }, { people: 1, hands: 1 }, { people: 2, hands: 0 }]), { people: 1, hands: 1 }, "only the last three");
  assert.deepEqual(settled([{ people: 1, hands: 0 }, { people: 1, hands: 5 }, { people: 4, hands: 5 }]), { people: 1, hands: 1 });
});

test("the code of the camera calls no address of another place, and takes no sound and no photo", () => {
  for (const file of readdirSync(here).filter((f) => /\.(tsx?|css)$/.test(f) && !f.includes(".test."))) {
    const code = readFileSync(join(here, file), "utf8");
    assert.doesNotMatch(code, /https?:\/\//, file);
    assert.doesNotMatch(code, /toDataURL|toBlob|convertToBlob|MediaRecorder|ImageCapture|captureStream|audio: true|localStorage|indexedDB\./, file);
  }
  assert.match(readFileSync(join(here, "parts.tsx"), "utf8"), /audio: false/);
});
