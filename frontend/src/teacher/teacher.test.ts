/** The board and the player without a browser: node --test src/teacher/. The timeline comes from trainer/live/timeline.py (sample-timeline.json). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { counted, inkAt, lay, pageAt, penAt, type Lesson } from "./board/board.ts";
import { arrow, axes, besideText, line, numberLine, rectangle, round, triangle } from "./board/drawings.ts";
import { SIGNS } from "./board/signs.ts";
import { canWrite, write } from "./board/strokes.ts";
import { ARM, fit, LEFT, prepare, reach, saidAll, sceneAt, shows, standIn, stepBack, UP_DOWN, type Film, type Geometry, type Scene } from "./player/scene.ts";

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
  assert.equal(board.pages[0].strokes.filter((s) => s.color === "yellow").length, 3, "what he points at he underlines with his stylus: three yellow lines");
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

/** In a real writing clip his own hand moves a little around the place of the pose. */
const moving = (id: string, s: number): [number, number] | null | undefined => {
  const tip = id.startsWith("write") ? geometry.poses[geometry.ways[id][0]].tip : null;
  return tip ? [tip[0] + 14 * Math.sin(9 * s), tip[1] + 10 * Math.sin(13 * s + 1)] : undefined;
};

/** A clip as trainer/steps/finish.py makes it: 81 pictures of the video model are 127 at 25 a second. Pieces are left out in its middle. */
const film: Film = { rate: 25, pictures: 127, skip: Array.from({ length: 127 }, (_, out) => Math.max(0, Math.round((126 - out) / 2) - 1)) };
const shortened: Geometry = { ...geometry, tips: moving, film: (id) => (/^(wait|talk|ask|write|back)/.test(id) ? film : null) };

test("a clip begins and ends in its poses, whatever time the lesson has for it", () => {
  const cue = geometry.cues.find((c) => c.what === "movement")!;
  for (const seconds of [0.3, 0.52, 1.1, 1.54, 2, 2.76, 3.2, 3.98, 4.42, 5.0625]) {
    const g = { ...geometry, film: () => film, cues: [{ ...cue, at: 0, seconds, speed: 1 }] }, plan = prepare(g, board), { speed, later } = fit(seconds, 1, film);
    let last = 0, leaps = 0;
    for (let t = 0; t < seconds; t += 0.005) {
      const m = sceneAt(g, board, plan, t).movement!, step = m.into - last, at = `${seconds} s, ${t.toFixed(2)}`;
      assert.ok(Math.abs(m.pieces.reduce((sum, p) => sum + p.share, 0) - 1) < 1e-9, `${at}: he is seen once, not more and not less`);
      if (!t) assert.deepEqual(m.pieces, [{ from: 0, into: 0, share: 1 }], `${at}: he begins in his pose`);
      if (step > 0.02) leaps++;
      assert.ok(step >= 0 && (step <= 0.02 || Math.abs(step - later) < 0.02), `${at}: he goes on by ${step}`);
      last = m.into;
    }
    assert.ok(last > 126 / 25 - 0.03 && last < 127 / 25, `${seconds} s: he ends at ${last}, not in his pose`);
    assert.ok(speed >= 1 && speed <= 1.31 && leaps === (later ? 1 : 0), `${seconds} s: speed ${speed}, ${leaps} leaps`);
  }
  assert.deepEqual(fit(2, 1, null), { ...fit(2, 1, null), speed: 1, later: 0 }, "without a real clip nothing changes");
});

test("a clip that is shorter than its movement plays slower, and he does not stand still long", () => {
  const short = { rate: 25, pictures: 95 }, end = 94 / 25; // a clip of 3.8 s; the plan gives a movement up to 81 / 16 s
  for (const seconds of [3.8, 4, 4.4, 4.9, 81 / 16]) {
    const { speed, later } = fit(seconds, 1, short), still = seconds - end / speed;
    assert.ok(later === 0 && speed <= 1.001 && speed >= 1 / 1.31, `${seconds} s: speed ${speed}`);
    assert.ok(still > -0.03 && still < 0.2, `${seconds} s: he stands still for ${still} s`);
  }
  for (const frames of [17, 33, 49, 81]) assert.equal(fit(frames / 16, 1, { rate: 25, pictures: Math.round((frames / 16) * 25) }).speed, 1, `${frames}: a clip of the usual length is not touched`);
});

test("a clip that I refused, or that is made again, is not shown", () => {
  const clip = { file: "clips/up_2/try-01/clip.mp4", practice: false, state: "done", word: "" };
  assert.ok(shows(clip) && shows({ ...clip, word: "good" }));
  for (const other of [{ word: "again" }, { state: "waiting" }, { state: "failed" }, { file: "" }, { practice: true }]) assert.ok(!shows({ ...clip, ...other }), JSON.stringify(other));
});

test("only waiting and writing stand in for a clip that is missing", () => {
  const real = ["wait_1", "talk_open", "ask_1", "write2_1", "back_2", "point_2", "praise_1", "to_board_1", "up_2"], by = (id: string) => standIn(id, real, geometry.ways);
  assert.deepEqual(["talk_left", "listen_1", "praise_2", "write2_2", "write2_3"].map(by), ["wait_1", "wait_1", "wait_1", "write2_1", "write2_1"]);
  assert.deepEqual(["write3_1", "back_1", "point_1", "underline_low", "to_class_1", "up_1"].map(by), Array(6).fill(null), "another pose, or it means something");
  for (const id of Object.keys(geometry.ways)) assert.ok([null, "wait_1", "write2_1"].includes(by(id)), `${by(id)} for ${id}`);
});

for (const [name, g] of [["still pictures", geometry], ["real clips", { ...geometry, tips: moving }], ["shortened clips", shortened]] as const)
  test(`${name}: his hand makes the strokes, the tip never leaves the pen, and his body follows the line calmly`, () => {
    const plan = prepare(g, board);
    let last: Scene | null = null;
    for (let t = 0; t < g.length; t += 0.04) {
      const scene = sceneAt(g, board, plan, t), step = last ? far(scene.offset, last.offset) : 0, at = `${t.toFixed(2)} s`;
      if (scene.pen) {
        assert.ok(scene.tip && far(scene.tip, scene.pen.at) < 0.01, `${at}: the tip is not on the pen`);
        assert.ok(Math.hypot(...scene.arm) <= ARM + 10, `${at}: the hand is ${Math.hypot(...scene.arm).toFixed(0)} px away from the arm`);
        if (last?.pen) assert.ok(step < 20, `${at}: his body jumps ${step.toFixed(0)} px while he writes`);
      }
      if (scene.pose === last?.pose) assert.ok(step < 34, `${at}: his body jumps ${step.toFixed(0)} px`);
      last = scene;
    }
  });

test("from one line to the next no clip plays: his arm goes there in the still picture, with real clips as without", () => {
  const clips: Geometry = { ...geometry, tips: moving }, plan = prepare(clips, board);
  let ways = 0, last: Scene | null = null;
  for (let t = 0; t < geometry.length; t += 0.04) {
    const scene = sceneAt(clips, board, plan, t);
    if (scene.soft) {
      ways++;
      const still = sceneAt(geometry, board, moments, t);
      assert.ok(far(scene.tip!, still.tip!) < 0.01 && scene.shown.from === still.shown.from && scene.shown.to === still.shown.to, `${t.toFixed(2)} s: not as in the still pictures`);
      if (last?.soft) assert.ok(far(scene.tip!, last.tip!) < 40, `${t.toFixed(2)} s: his hand leaps ${far(scene.tip!, last.tip!).toFixed(0)} px`);
    }
    last = scene;
  }
  assert.ok(ways > 20, `${ways} pictures on the way to another line`);
});

test("where a clip meets a still picture he does not leap: he begins to sway softly, and stops again before the next clip", () => {
  // Only the ways to the board and back have a clip here, as with a teacher who is not finished yet.
  const some: Geometry = { ...geometry, tips: (id) => (/^to_/.test(id) ? null : undefined) }, plan = prepare(some, board);
  const clip = (t: number) => geometry.cues.some((c) => c.what === "movement" && /^to_/.test(c.id) && c.at <= t && t < c.at + c.seconds);
  let joins = 0, sways = 0;
  for (let t = 0.04; t < geometry.length; t += 0.04) {
    const a = sceneAt(some, board, plan, t - 0.04), b = sceneAt(some, board, plan, t), still = !clip(t - 0.04) || !clip(t);
    if (still && !a.pen && !b.pen && !clip(t)) sways = Math.max(sways, Math.abs(b.offset[1]));
    if (clip(t - 0.04) === clip(t)) continue;
    joins++;
    const around = [sceneAt(some, board, plan, t - 0.12), a, b, sceneAt(some, board, plan, t + 0.08)], beside = Math.max(far(around[0].offset, a.offset) / 2, far(b.offset, around[3].offset) / 2);
    assert.ok(far(a.offset, b.offset) <= beside + 0.5, `${t.toFixed(2)} s: he leaps ${far(a.offset, b.offset).toFixed(1)} px`);
  }
  assert.ok(joins >= 8 && sways > 1, `${joins} joins, he sways ${sways.toFixed(1)} px`);
});

test("one camera for the whole lesson: it never moves", () => {
  assert.deepEqual(geometry.cues.filter((c) => c.what === "view").map((c) => [c.at, c.id]), [[0, "board"]]);
  for (let t = 0; t < geometry.length; t += 0.5) assert.equal(sceneAt(geometry, board, moments, t).view, "board");
});

test("nothing appears on the board by itself: every new bit of ink lies under the tip of his stylus", () => {
  for (const g of [geometry, { ...geometry, tips: moving }, shortened]) {
    const plan = prepare(g, board);
    let was = new Map<object, number>(), bits = 0;
    for (let t = 0; t < g.length; t += 0.04) {
      const page = pageAt(board, t), ink = inkAt(board.pages[page], t), scene = sceneAt(g, board, plan, t), now = new Map<object, number>(ink.map((x) => [x.stroke, x.part]));
      const more = ink.filter((x) => x.part > (was.get(x.stroke) ?? 0) + 1e-6);
      if (more.length) {
        bits++;
        assert.ok(scene.tip, `${t.toFixed(2)} s: something is written and his stylus is not seen`);
        const pen = scene.pen?.at ?? scene.tip!;
        assert.ok(far(scene.tip!, pen) < 0.01, `${t.toFixed(2)} s: his stylus is ${far(scene.tip!, pen).toFixed(0)} px from the ink`);
        assert.ok((scene.movement?.to ?? scene.pose).startsWith("write"), `${t.toFixed(2)} s: he stands at the board when he writes, not ${scene.pose}`);
      }
      was = now;
    }
    assert.ok(bits > 300, `${bits} pictures with new ink`);
  }
  assert.ok(board.pages.every((p) => p.glows.length === 0), "nothing lights up by itself");
});

test("his face never leaves the picture", () => {
  for (let t = 0; t < geometry.length; t += 0.1) {
    const scene = sceneAt(geometry, board, moments, t), pose = geometry.poses[scene.shown.k >= 0.5 ? scene.shown.to : scene.shown.from];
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

test("a sentence that has been said is not said again", () => {
  const sound = (ended: boolean, duration = 4.3) => ({ ended, duration });
  assert.equal(saidAll(4.5, sound(true)), true, "the plan gives the sentence more time than its sound lasts");
  assert.equal(saidAll(4.2, sound(true)), true, "the sound was a little faster than the clock");
  assert.equal(saidAll(4.2, sound(false)), false, "it still speaks");
  assert.equal(saidAll(1, sound(true)), false, "a jump back into the sentence says it again from there");
  assert.equal(saidAll(1, sound(false, NaN)), false, "not loaded yet");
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

test("the label that he is an AI teacher is on his picture the whole time, and in every film that leaves the page", () => {
  const page = readFileSync(new URL("./Teacher.tsx", import.meta.url), "utf8").replaceAll("\r\n", "\n"), look = readFileSync(new URL("./teacher.css", import.meta.url), "utf8");
  const frame = page.slice(page.indexOf('<div className="tc-frame"')), before = frame.slice(frame.indexOf(">\n") + 1, frame.indexOf('<span className="tc-ai-tag">'));
  assert.equal(before.replace(/\{\/\*[^]*?\*\/\}/g, "").trim(), "", "the first thing on the picture, and no condition stands before it");
  assert.equal(page.split("tc-ai-tag").length, 2, "one place");
  assert.ok(!/\.tc-ai-tag[^}]*(display:\s*none|visibility|opacity:\s*0)/.test(look), "it is never hidden");
  const film = readFileSync(new URL("../../scripts/film-teacher.mjs", import.meta.url), "utf8");
  assert.ok(film.includes(".tc-ai-tag") && /if \(!says\) throw/.test(film), "without the label there is no film");
});
