import assert from "node:assert/strict";
import { test } from "node:test";
import { drawShown, num, PLACE, readDrawing, shownNow, type Drawing } from "./drawn.ts";

/** A canvas that only keeps where something was drawn. */
function paper() {
  const at: [number, number][] = [], words: string[] = [];
  const c = { save() {}, restore() {}, beginPath() {}, closePath() {}, stroke() {}, fill() {}, clip() {}, moveTo: (x: number, y: number) => at.push([x, y]), lineTo: (x: number, y: number) => at.push([x, y]), arc: (x: number, y: number) => at.push([x, y]),
    roundRect: (x: number, y: number, w: number, h: number) => at.push([x, y], [x + w, y + h]), fillText: (s: string, x: number, y: number) => (words.push(s), at.push([x, y])) };
  return { c: c as unknown as CanvasRenderingContext2D, at, words };
}
const ALL: Drawing[] = [
  { kind: "line", low: -3, high: 5, marks: [2] }, { kind: "line", low: -1000, high: -960, marks: [] }, { kind: "line", low: 0, high: 40, marks: [0, 40] },
  { kind: "triangle", sides: [3, 4, 5], unit: "cm" }, { kind: "triangle", sides: [1, 10, 10], unit: "" }, { kind: "triangle", sides: [10, 10.5, 20], unit: "km" },
  { kind: "bars", bars: [{ name: "Mon", value: 4 }, { name: "Tue", value: 0 }] }, { kind: "bars", bars: Array.from({ length: 8 }, (_, i) => ({ name: `Group ${i}`, value: i * 1000 })) },
  { kind: "plane", points: [{ name: "A", x: 10, y: -10 }, { name: "B", x: -10, y: 10 }], joined: true }, { kind: "plane", points: [{ name: "", x: 0, y: 0 }], joined: false },
];

test("every drawing stays on the board, right of the teacher", () => {
  for (const d of ALL) {
    const { c, at, words } = paper();
    drawShown(c, d, PLACE);
    assert.ok(at.length > 4, d.kind);
    for (const [x, y] of at) assert.ok(x >= 680 && x <= 1496 && y >= 72 && y <= 644 && Number.isFinite(x + y), `${JSON.stringify(d)} at ${x}, ${y}`);
    assert.ok(words.every((w) => !w.includes("-")), "the real minus sign");
  }
});

test("a triangle is true to its sizes", () => {
  const { c, at } = paper();
  drawShown(c, { kind: "triangle", sides: [3, 4, 5], unit: "" }, PLACE);
  const [a, b, top] = at, far = (p: number[], q: number[]) => Math.hypot(p[0] - q[0], p[1] - q[1]);
  assert.ok(Math.abs(far(a, b) / far(a, top) - 5 / 4) < 1e-9 && Math.abs(far(a, b) / far(b, top) - 5 / 3) < 1e-9);
});

test("it stands until the page is turned", () => {
  const steps = [{ event: "speak", start: 0 }, { event: "board.show", target: "x", start: 4 }, { event: "speak", start: 8 }, { event: "board.new_page", start: 12 }, { event: "board.write", start: 14 }];
  assert.equal(shownNow(steps, 3), null);
  assert.equal(shownNow(steps, 5)?.since, 1);
  assert.equal(shownNow(steps, 11)?.step.target, "x");
  assert.equal(shownNow(steps, 12.5), null);
});

test("what cannot be read is no drawing", () => {
  assert.equal(readDrawing("3x"), null);
  assert.equal(readDrawing(undefined), null);
  assert.equal(readDrawing('{"kind":"line","low":0,"high":5,"marks":[]}')?.kind, "line");
  assert.equal(num(-2.5), "−2.5");
});
