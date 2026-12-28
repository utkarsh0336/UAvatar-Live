/** His writing on the board of the class: the pen lies on the strokes, he stands calmly, and nothing is lost by a stop or a step back. On a small lesson, without a browser. */
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Script } from "./live.ts";
import { layOut, TEXT } from "./writing.ts";

const say = (id: string, start: number, seconds: number) => ({ id, event: "speak", say: id, start, seconds, audio: "", parts: [], line: null, color: "", target: "", clip: "", pose: "ready" });
const board = (id: string, event: string, start: number, seconds: number, line: number, parts: [write: string, at: number, seconds: number][] = [], target = "") =>
  ({ ...say(id, start, seconds), event, line, target, parts: parts.map(([write, at, seconds]) => ({ say: write, write, at, seconds })) });
const steps = [
  say("riddle", 0, 5),
  board("one", "board.write", 5.35, 5, 1, [["3x", 0, 1.1], [" + 5", 1.2, 1.4], [" =", 2.8, 0.6], [" 20", 3.5, 1.4]]),
  board("look", "board.point", 10.7, 3, 1, [], " + 5"),
  board("four", "board.write", 14.05, 4.4, 4, [["x", 0, 0.5], [" =", 0.7, 0.6], [" 15", 1.4, 1.3], [" ÷ 3", 2.9, 1.4]]),
  board("five", "board.write", 18.8, 3, 5, [["x", 0, 0.5], [" =", 1.3, 0.6], [" 5", 2.1, 0.8]]),
  board("under", "board.underline", 22.1, 1, 5),
  say("done", 23.5, 3),
  { ...say("clean", 26.9, 1.5), event: "board.new_page" },
  board("again", "board.write", 28.8, 4, 1, [["3 · 5", 0, 2], [" = 15", 2.1, 1.6]]),
];
const poses = { ready: "r", write1: "1", write2: "2", write3: "3", write4: "4", aside: "a" };
const lesson = (over: object = {}, some = steps) => ({ direction: "ltr", length: 34, steps: some, teacher: { clips: {}, poses, tips: {} }, ...over }) as unknown as Script;
const all = (until: number, every = 1 / 50) => Array.from({ length: Math.round(until / every) }, (_, i) => i * every);
const far = (a: readonly number[], b: readonly number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]);

test("the point of his pen lies on the end of the stroke that is being made", () => {
  const w = layOut(lesson());
  let strokes = 0;
  for (const t of all(34)) for (const { stroke, part } of w.shownAt(t).now) {
    strokes++;
    const { path } = stroke, ink = path[Math.round(part * (path.length - 1))];
    assert.ok(far(w.handAt(t)!.pen, ink) < 4, `at ${t.toFixed(2)} s the pen is ${far(w.handAt(t)!.pen, ink)} pixels beside the ink`);
    assert.ok(w.handAt(t)!.grip === 1, `at ${t.toFixed(2)} s`);
  }
  assert.ok(strokes > 300);
});
test("he himself moves only slowly while he writes, never up and down, and his arm never goes further than it can", () => {
  const w = layOut(lesson());
  let was = w.bodyAt(0);
  for (const t of all(34)) {
    const now = w.bodyAt(t), hand = w.handAt(t);
    if (hand?.grip === 1) {
      assert.ok(far(now, was) * 50 < 80, `at ${t.toFixed(2)} s he goes ${Math.round(far(now, was) * 50)} pixels a second`);
      assert.ok(far([hand.pen[0] - hand.tip[0] - now[0], hand.pen[1] - hand.tip[1] - now[1]], [0, 0]) < 175, `at ${t.toFixed(2)} s`);
    }
    assert.ok(far(now, was) * 50 < 400 && now[1] === 0);
    was = now;
  }
});
test("after a line he is back at his place, and only while he writes he stands with his back to the class", () => {
  const w = layOut(lesson());
  assert.deepEqual([w.bodyAt(2), w.bodyAt(12.5), w.bodyAt(26)], [[0, 0], [0, 0], [0, 0]]);
  assert.deepEqual([4.9, 5.1, 10.5, 10.8, 13.8, 18.6, 23.3, 23.6].map((t) => !!w.handAt(t)), [false, true, true, false, true, true, true, false]);
  assert.deepEqual([6, 15, 20].map((t) => w.handAt(t)!.pose), ["write1", "write3", "write4"]);
});
test("each part is written when he says it, and it stays until a new page", () => {
  const w = layOut(lesson()), count = (t: number) => w.shownAt(t).done.length + w.shownAt(t).now.length;
  assert.deepEqual([count(5.3), count(5.35)], [0, 0]); // after a question he begins the sentence again: nothing of it is left on the board
  assert.ok(count(6.5) < count(8) && count(8) < count(10.3));
  assert.equal(count(12), count(14));
  assert.equal(count(27), 0);
  assert.equal(w.shownAt(33.9).now.length, 0);
  assert.deepEqual(layOut(lesson()).shownAt(20), w.shownAt(20)); // a reload shows the same board
});
test("what he points at glows: a part of the line, for as long as he speaks of it", () => {
  const w = layOut(lesson()), [glow] = w.shownAt(11).glows;
  assert.ok(glow.box.left > TEXT.left + 60 && glow.box.right < 1000 && !w.shownAt(10).glows.length && !w.shownAt(16).glows.length);
});
test("a long line gets smaller letters and stays on the board", () => {
  const w = layOut(lesson({}, [board("long", "board.write", 1, 20, 2, [["(3x + 5 − 5) × 2 = (20 − 5) × 2 = 30 = 6x + 0", 0, 18]])]));
  for (const s of w.shownAt(30).done) for (const [x] of s.path) assert.ok(x < TEXT.right + 6);
});
test("a lesson that nobody has timed yet: one part after the other", () => {
  const w = layOut(lesson({}, [board("raw", "board.write", 1, 4, 1, [["3x", 0, 0], [" + 5", 0, 0], [" = 20", 0, 0]])])), xs = [1.5, 2.5, 4.5].map((t) => w.handAt(t)!.pen[0]);
  assert.ok(xs[0] < 780 && xs[1] > 780 && xs[2] > 900, String(xs));
});
test("words in Hebrew come in the font, from the right, as far as his pen is; maths stays strokes", () => {
  const w = layOut(lesson({ direction: "rtl" }, [board("words", "board.write", 1, 4, 1, [["פותרים", 0, 1.5], [" משוואה", 1.6, 2]]), board("maths", "board.write", 5.35, 4, 2, [["3x = 15", 0, 3]])]));
  const [half] = w.shownAt(2).words, [whole] = w.shownAt(9.5).words;
  assert.ok(half.to > TEXT.right && half.from > whole.from + 60 && whole.text === "פותרים משוואה" && w.shownAt(9.5).done.length > 5);
});
test("a note in an answer stands on the next free line, or beside a line when the board is full", () => {
  const w = layOut(lesson()), note = w.noteAt(12, "3x = x + x + x", 9)!;
  assert.ok(note.done.every((s) => s.path.every(([, y]) => y > 230 && y < 320)) && note.done[0].color === "blue");
  const lines = w.shownAt(24).done.flatMap((s) => s.path).filter(([, y]) => y > 530), beside = w.noteAt(24, "3x = x + x + x", 9)!.done.flatMap((s) => s.path);
  assert.ok(Math.min(...beside.map(([x]) => x)) > Math.max(...lines.map(([x]) => x)) + 40, "it does not touch the line");
  assert.ok(beside.every(([x, y]) => x < TEXT.right + 10 && y > 530 && y < 626));
  const wide = Array.from({ length: 5 }, (_, i) => board(`w${i}`, "board.write", 1 + 5 * i, 4, i + 1, [["3x + 5 - 5 = 20 - 5 + 3", 0, 3.5]]));
  assert.equal(layOut(lesson({}, wide)).noteAt(27, "3x = x + x + x", 9), null, "there is no room at all");
  assert.equal(w.noteAt(12, "", 9), null);
});
test("without pictures of him at the board nobody stands there, but the board is written all the same", () => {
  const w = layOut(lesson({ teacher: { clips: {}, poses: { ready: "r" }, tips: {} } }));
  assert.equal(w.handAt(6), null);
  assert.ok(w.shownAt(10.3).done.length > 5);
});
