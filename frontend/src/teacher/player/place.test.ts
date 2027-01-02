/** The lesson goes on at the exact place of speech and board: interrupted in the middle of a stroke, and twice in a row. With the real timeline of the sample lesson. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { counted, lay, type Cue, type Lesson } from "../board/board.ts";
import { groups, Place } from "./place.ts";
import type { Geometry } from "./scene.ts";

const read = (file: string) => JSON.parse(readFileSync(new URL(file, import.meta.url), "utf-8"));
const geometry: Geometry = read("../sample-timeline.json"), lesson: Lesson = read("../../../../trainer/data/sample_lesson.json");
const board = lay(lesson, geometry.cues, geometry.stage);
const says = (step: string) => geometry.cues.find((c: Cue) => c.what === "say" && c.step === step)!;

test("in the middle of a board step: the strokes stay, he says the cut words again, and the pen goes on with the same stroke", () => {
  const say = says("s09"), parts = lesson.steps.find((s) => s.id === "s09")!.parts!.map((p) => p.at), stroke = board.pages.flatMap((p) => p.strokes).filter((s) => s.start > say.at + 1.5)[1];
  const stop = (stroke.start + stroke.end) / 2, place = new Place(); // the pen is in the middle of a stroke
  place.stops(stop);
  const from = place.goesOn(stop, "here", say, parts);
  assert.ok(from < stop && parts.some((p) => Math.abs(say.at + p - from) < 1e-9), "from the beginning of a group of words");
  const ink = counted(board, stop);
  let before = -1;
  for (let t = from; t < stop + 2; t += 0.02) { // his voice goes on from there
    const shown = place.shows(t);
    assert.ok(shown >= stop, "never less on the board than before");
    assert.ok(shown >= before, "and the pen never goes back");
    before = shown;
    if (t < stop) assert.equal(counted(board, shown), ink, "no stroke too early either");
    else assert.ok(Math.abs(shown - t) < 1e-9, "from here on speech and board are together again");
  }
});

test("the pictures that are drawn while he stands still and answers do not forget how far the board is", () => {
  const say = says("s21"), place = new Place(), stop = say.at + 3.5;
  place.stops(stop);
  for (let i = 0; i < 100; i++) assert.equal(place.shows(stop), stop);
  const from = place.goesOn(stop, "again", say, [0, 1.3, 3]);
  assert.ok(from < stop);
  assert.equal(place.shows(from), stop, "no stroke is taken away and written a second time");
});

test("two interruptions in a row do not lead further and further back", () => {
  const say = says("s21"), starts = [0, 1.3, 3, 4.2], place = new Place(), stop = say.at + 3.5;
  place.stops(stop);
  const first = place.goesOn(stop, "again", say, starts);
  assert.equal(first, say.at + 1.3);
  const again = first + 0.3;
  place.stops(again);
  assert.equal(place.shows(again), stop, "the board is still the one of the first stop");
  assert.equal(place.goesOn(again, "again", say, starts), first);
  place.stops(stop + 0.5); // and a third one, when he has said something new
  assert.equal(place.goesOn(stop + 0.5, "again", say, starts), say.at + 3);
});

test("between two sentences, at the very beginning and at the very end nothing is said twice", () => {
  const say = says("s21"), place = new Place();
  for (const [t, sentence] of [[say.at - 0.2, null], [say.at + 0.05, say], [say.at + say.seconds - 0.1, say]] as const) {
    place.stops(t);
    assert.equal(place.goesOn(t, "again", sentence, [0, 1]), t);
  }
});

test("a button forgets the place", () => {
  const place = new Place();
  place.stops(20);
  place.forget();
  assert.equal(place.shows(5), 5);
});

test("the groups of words are found in the sound", () => {
  const rate = 16000, sound = Float32Array.from({ length: 3 * rate }, (_, i) => ((i / rate > 0.9 && i / rate < 1.05) || (i / rate > 1.5 && i / rate < 1.53) || i / rate > 2.6 ? 0.001 : 0.2) * Math.sin(i / 9));
  assert.deepEqual(groups(sound, rate).map((x) => Math.round(x * 100) / 100), [0, 1.02]);
});
