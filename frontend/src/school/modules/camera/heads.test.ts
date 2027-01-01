import assert from "node:assert/strict";
import { test } from "node:test";
import type { Found } from "../../../seeing/faces.ts";
import { settled } from "./counting.ts";
import { ASIDE, cells, front } from "./heads.ts";

const body = (x: number) => ({ x, y: 300, w: 120, h: 200, sure: 0.8 });
/** A face in the cell of a body: its nose so far from the middle, in shares of the length from the eyes to the mouth. */
const face = (of: ReturnType<typeof cells>, i: number, nose: number, eyes = 0.95, low = 0.15): Found => {
  const c = of[i], h = 50, x = c.x + (c.body.w * c.k) / 2, y = c.y + c.body.h * c.k * low + h / 2, long = 20;
  return { x: x - 20, y: y - h / 2, w: 40, h, sure: 0.9, five: [[-eyes / 2, -0.52], [eyes / 2, -0.52], [nose, 0], [-0.3, 0.48], [0.3, 0.48]].map(([a, b]) => ({ x: x + a * long, y: y + b * long })) };
};

test("nine bodies stand side by side in one picture, none over another and none cut off", () => {
  const of = cells(Array.from({ length: 12 }, (_, i) => body(i * 100)));
  assert.equal(of.length, 9);
  for (const [i, c] of of.entries()) {
    const left = (i % 3) * (640 / 3), top = Math.floor(i / 3) * (640 / 3);
    assert.ok(c.x >= left && c.x + c.body.w * c.k <= left + 640 / 3 && c.y >= top && c.y + c.body.h * c.k <= top + 640 / 3);
  }
});

test("a head to the front, one clearly aside, and one of which nobody knows", () => {
  const of = cells([body(0), body(200), body(400), body(600)]), found = [face(of, 0, 0.05), face(of, 1, 0.55, 0.3), face(of, 3, 0, 0.95, 0.72)];
  assert.deepEqual(front(found, of), ["front", "aside", undefined, undefined], "no face is found in the third cell; what lies far below the head of the fourth is not its head");
  assert.ok(ASIDE >= 40, "the camera does not stand in front of everybody: a head that is a little aside is not aside");
});

test("the numbers for the heads are only there when they were counted, and never more than people", () => {
  assert.deepEqual(settled([{ people: 5, hands: 1 }]), { people: 5, hands: 1 });
  assert.deepEqual(settled([{ people: 5, hands: 1, front: 4, aside: 1 }, { people: 5, hands: 1, front: 0, aside: 5 }, { people: 5, hands: 1, front: 4, aside: 1 }]), { people: 5, hands: 1, front: 4, aside: 1 });
  const odd = settled([{ people: 3, hands: 0, front: 9, aside: 2 }]);
  assert.ok(odd.front! + odd.aside! <= odd.people);
});
