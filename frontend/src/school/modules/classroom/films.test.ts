/** His speaking films in the class: which film belongs to a second of the lesson. On a small lesson, without a browser. */
import assert from "node:assert/strict";
import { test } from "node:test";
import { filmsSoon, seenAt, seenSaying } from "./films.ts";
import type { Filmed, Script, Step } from "./live.ts";

const step = (id: string, event: string, start: number, seconds: number, say = id, film = "", film_at = 0) => ({ id, event, say, start, seconds, film, film_at, audio: "", parts: [], line: null, color: "", target: "", clip: "", pose: "" }) as Step;
const film = (id: string, seconds: number, near: boolean, ...sentences: [string, number, number][]): Filmed =>
  ({ id, what: "speak", file: `${id}.mp4`, seconds, near, place: [0, 0, 9, 9], camera: [0, 0, 9], sentences: sentences.map(([s, at, long]) => ({ id: s, at, seconds: long, text: s })) });
const steps = [
  step("hello", "lesson.start", 0, 1.7, "hello", "near", 0.8),
  step("riddle", "speak", 2.05, 4, "riddle", "board", 1.5),
  step("think", "ask.class", 6.4, 3, "think", "board", 5.85),
  step("write", "board.write", 12.25, 5),
  step("point", "board.point", 17.6, 4),
  step("check", "speak", 21.95, 4, "check", "check", 0.8),
  step("clean", "board.new_page", 26.3, 1.5, ""),
];
const script = { steps, films: [film("near", 4.7, true, ["hello", 0.8, 1.7]), film("board", 11, false, ["riddle", 1.5, 4], ["think", 5.85, 3]), film("check", 7, true, ["check", 0.8, 4])] } as unknown as Script;
const at = (t: number) => { const s = seenAt(script, t); return s && [s.film.id, Math.round(s.second * 100) / 100]; };

test("one fixed camera: he speaks to the class in his films beside the board, a film of head and chest is never shown", () => {
  assert.equal(at(0), null);
  assert.deepEqual(at(3.05), ["board", 2.5]);
  assert.deepEqual(at(7), ["board", 6.45]);
});
test("in the pause before a sentence its film runs already", () => {
  assert.equal(at(1.8), null);
  assert.deepEqual(at(1.95), ["board", 1.4]);
});
test("after a question to the class he waits in his film, but its last picture does not stand for long", () => {
  assert.deepEqual(at(11.5), ["board", 10.95]);
  assert.deepEqual(at(11.9), ["board", 11]);
  assert.equal(seenAt({ ...script, films: [film("board", 10, false, ["think", 5.85, 3])] } as Script, 11.5), null);
});
test("he writes, or says what nobody filmed: as without films, he stays in the picture", () => {
  assert.equal(at(14), null);
  assert.equal(at(19), null);
});
test("a step without words does not break his film off", () => assert.deepEqual(seenAt({ ...script, films: [film("check", 7, false, ["check", 0.8, 4])] } as Script, 27)?.film.id, "check"));
test("without films nothing of this happens", () => {
  for (const t of [0, 3, 14, 19]) assert.equal(seenAt({ ...script, films: [] } as Script, t), null);
  assert.equal(seenSaying({ ...script, films: [] } as Script, "riddle", 0), null);
});
test("a sentence of an answer finds its film by its words; nobody filmed it: as without films", () => {
  assert.equal(seenSaying(script, " think ", 1)?.second, 6.85);
  assert.equal(seenSaying(script, "something new", 1), null);
  assert.equal(seenSaying(script, "hello", 1), null, "filmed from near: not shown");
});
test("the films of the next seconds are made ready, each once, a moment before the sentence", () => {
  assert.deepEqual(filmsSoon(script, 0, 12).map((s) => [s.film.id, Math.round(s.second * 100) / 100]), [["board", 1.32]]);
  assert.deepEqual(filmsSoon(script, 6.4, 12).map((s) => s.film.id), ["board"], "after a break the sentence that he begins again");
});
