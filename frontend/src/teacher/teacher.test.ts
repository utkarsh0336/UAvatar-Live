/** The board and the player without a browser: node --test src/teacher/. The timeline comes from trainer/live/timeline.py (sample-timeline.json). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { counted, inkAt, lay, pageAt, penAt, type Lesson } from "./board/board.ts";
import { arrow, axes, besideText, line, numberLine, rectangle, round, triangle } from "./board/drawings.ts";
import { SIGNS } from "./board/signs.ts";
import { canWrite, write } from "./board/strokes.ts";
import { LEFT, prepare, reach, sceneAt, stepBack, UP_DOWN, type Geometry } from "./player/scene.ts";

const lesson: Lesson = JSON.parse(readFileSync(new URL("../../../trainer/data/sample_lesson.json", import.meta.url), "utf-8"));
const geometry: Geometry = JSON.parse(readFileSync(new URL("./sample-timeline.json", import.meta.url), "utf-8"));
const board = lay(lesson, geometry.cues, geometry.stage);
const moments = prepare(geometry, board);
const far = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]);

test("every digit, letter and sign can be written, in three versions that differ", () => {
  const all = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ+−×÷=·().,:?/%°√π²³ -*";
  assert.ok(canWrite(all));
  for (const c of [..."0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"]) {
    assert.ok(c in SIGNS, c);
    const used = new Map<string, number>(), three = [0, 1, 2].map(() => write(c, { x: 0, y: 100, height: 60, color: "white", used }).strokes[0].path.slice(0, 6).join());
    assert.equal(new Set(three).size, 3, `${c} has three versions`);
  }
});

test("the sample lesson lies on two pages, line by line, in its colours", () => {
  assert.equal(board.pages.length, 2);
  const lines = board.pages.map((p) => p.lines.map((l) => `${l.line} ${l.color} ${l.text}`));
  assert.deepEqual(lines[0], ["1 white 3x + 5 = 20", "2 white 3x + 5 − 5 = 20 − 5", "3 white 3x = 15", "4 white x = 15 ÷ 3", "5 white x = 5"]); // the lesson underlines it in yellow (s16)
  assert.deepEqual(lines[1], ["1 yellow 3 · 5 + 5 = 20"]);
  for (const p of board.pages) for (const l of p.lines) {
    const right = Math.max(...l.boxes.map((b) => b.right));
    assert.ok(right <= geometry.stage.text_area.right, `line ${l.line} ends at ${right}: inside the board`);
  }
  assert.equal(board.pages[0].glows.length + board.pages[1].glows.length, 2, "two pointings");
  assert.deepEqual(board.pages[0].strokes.filter((s) => s.color === "yellow").length, 1, "and one yellow underline");
});

test("each group of strokes begins with its word and ends before the next", () => {
  for (const g of board.groups) {
    assert.ok(g.strokes.every((s) => s.start >= g.start - 1e-6 && s.end <= g.end + 1e-6));
    for (let i = 1; i < g.strokes.length; i++) assert.ok(g.strokes[i].start >= g.strokes[i - 1].end - 1e-6);
  }
});

test("twenty random stops and go-ons: no stroke is lost or doubled", () => {
  let seed = 7;
  const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const all = board.pages.reduce((n, p) => n + p.strokes.length, 0);
  let t = 0, last = 0;
  for (let i = 0; i < 20; i++) {
    t = Math.min(geometry.length, t + random() * 12); // plays on, then stops here
    const shown = counted(board, t);
    assert.ok(shown >= last, "nothing is lost when it goes on");
    const again = counted(board, t); // the same second after a pause: the same strokes
    assert.equal(again, shown);
    const page = board.pages[pageAt(board, t)], ink = inkAt(page, t);
    assert.equal(new Set(ink.map((x) => x.stroke)).size, ink.length, "no stroke twice");
    last = shown;
  }
  assert.equal(counted(board, geometry.length + 1), all, "at the end every stroke is there");
});

test("the tip of the stylus lies on the stroke, at ten moments", () => {
  const drawing = board.groups.filter((g) => lesson.steps.find((s) => s.id === g.step)?.event === "board.write").flatMap((g) => g.strokes);
  const moments10 = Array.from({ length: 10 }, (_, i) => drawing[Math.floor(((i + 0.5) * drawing.length) / 10)]);
  for (const s of moments10) {
    const t = (s.start + s.end) / 2, scene = sceneAt(geometry, board, moments, t), pen = penAt(board, t);
    assert.ok(pen?.down && scene.tip, `${t}: he writes`);
    assert.ok(far(scene.tip!, pen!.at) <= 6, `${t.toFixed(2)} s, ${scene.pose}: the tip is ${far(scene.tip!, pen!.at).toFixed(1)} px from the stroke`);
  }
});

test("his face never leaves the picture", () => {
  for (let t = 0; t < geometry.length; t += 0.1) {
    const scene = sceneAt(geometry, board, moments, t), pose = geometry.poses[scene.movement && scene.movement.part > 0.5 ? scene.movement.to : scene.pose];
    assert.ok(scene.offset[0] >= -LEFT, `${t}: too far to the left`);
    if (pose?.top != null) assert.ok(pose.top + scene.offset[1] >= 0, `${t.toFixed(1)}: his head is above the picture`);
  }
});

test("the moves keep to poses.json", () => {
  const write3 = geometry.poses.write3;
  assert.deepEqual(reach(write3, [700, 600]), [700 - 766, 430 + UP_DOWN - 275], "at most 60 below the height of the pose");
  assert.deepEqual(reach(geometry.poses.ready, [10, 10]), [0, 0], "a pose without a tip is not moved");
  assert.equal(reach(write3, [100, 430])[0], -LEFT);
});

test("one step back", () => {
  const s04 = geometry.cues.filter((c) => c.step === "s04").map((c) => c.at);
  assert.equal(stepBack(geometry, Math.min(...s04) + 2), Math.min(...s04));
  assert.ok(stepBack(geometry, Math.min(...s04) + 0.5) < Math.min(...s04));
  assert.equal(stepBack(geometry, 0), 0);
});

test("the drawings are pen strokes inside their place", () => {
  const box = { left: 700, top: 100, right: 1000, bottom: 400 };
  const all = [line([700, 100], [900, 100]), arrow([700, 200], [900, 260]), rectangle(box), round([850, 250], 80), triangle([700, 400], [850, 120], [1000, 400]),
    numberLine(-3, 3, { x0: 700, x1: 1400, y: 500 }), axes(box, (x) => (x * x) / 5)];
  for (const strokes of all) {
    assert.ok(strokes.length > 0);
    for (const s of strokes) assert.ok(s.path.every(([x, y]) => x > 650 && x < 1450 && y > 60 && y < 560), "inside");
  }
  assert.equal(numberLine(-3, 3, { x0: 700, x1: 1400, y: 500 }).filter((s) => s.length < 25).length >= 7, true, "a tick at each number");
  assert.deepEqual(besideText(1000, 200, [600, 300]), { left: 1040, top: 200, right: 1340, bottom: 350 });
});
