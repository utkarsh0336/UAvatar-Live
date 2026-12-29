/** His speaking films in the lesson: where they lie, what is seen at which second, and what stops them. On the plan of the sample lesson, without a browser. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Geometry } from "./scene.ts";
import { choose, chosen, momentOf, NONE, prepareFilms, restBetween, sentenceOf, type Films, type Now, type Speaking, type SpeakingFilm } from "./speaking.ts";

const { cues, ways, length }: Geometry = JSON.parse(readFileSync(new URL("../sample-timeline.json", import.meta.url), "utf-8"));
const says = new Map(cues.filter((c) => c.what === "say").map((c) => [c.step, c]));

/** A film of these sentences as trainer/steps/speaking_lesson.py lays them: 0.8 s of quiet before the first one, the pauses of the lesson, 1.2 s of quiet at the end. */
function film(view: "board" | "close", cameras: number[], ...ids: string[]): SpeakingFilm {
  const first = says.get(ids[0])!, last = says.get(ids[ids.length - 1])!;
  const sentences = ids.map((id) => ({ id, at: says.get(id)!.at - first.at + 0.8, seconds: says.get(id)!.seconds, text: `The words of ${id}.` }));
  return { id: `${[...new Set([ids[0], ids[ids.length - 1]])].join("-")}-${view}`, cameras, what: "speak", sentences, file: "speaking/x/clip.mp4", seconds: last.at + last.seconds - first.at + 2, practice: false, word: "",
    place: [0, 32, 768, 888], camera: [0, 59, 939], near: view === "close" };
}
const silent = (what: "wait" | "listen"): SpeakingFilm => ({ ...film("board", [1, 2], "s01"), id: `${what}s-1-board`, what, sentences: [], seconds: 20 });
const answer: SpeakingFilm = { ...film("board", [1, 2], "s01"), id: "q1-board", seconds: 6,
  sentences: [{ id: "q1-1", at: 0.8, seconds: 1.4, text: "Good question." }, { id: "q1-2", at: 2.6, seconds: 2, text: "Divide both sides." }] };
/** All the films that were made in December: some for two cameras (runs cut in pieces, near ones among them), some for one. */
const data = (change: Record<string, Partial<SpeakingFilm>> = {}): Speaking => ({ cameras: 1, films: [
  film("close", [2], "s01"), film("board", [2], "s02", "s03"), film("board", [1, 2], "s05", "s06", "s07"), film("board", [1, 2], "s12", "s13"), film("close", [2], "s17"),
  film("board", [2], "s20"), film("close", [2], "s21"), film("board", [2], "s22"), film("close", [2], "s23"),
  film("board", [1], "s01", "s02", "s03"), film("board", [1], "s17"), film("board", [1], "s20", "s21", "s22", "s23"), silent("listen"), silent("wait"), answer,
].map((f) => ({ ...f, ...change[f.id] })) });
const lay = (d: Speaking, practice = false) => prepareFilms(chosen(d, practice), cues, ways, length);
const now = (t: number, more: Partial<Now> = {}): Now => {
  const c = cues.find((x) => x.what === "say" && x.at <= t && t < x.at + x.seconds);
  return { t, playing: true, spoken: c ? { id: c.step, seconds: t - c.at } : null, talks: false, asks: false, button: "auto", own: "board", ...more };
};
const all = lay(data()), again = { word: "again" }, whole = ["s01-s03-board", "s17-board", "s20-s23-board"], pieces = lay(data(Object.fromEntries(whole.map((id) => [id, again])))), ids = (f: Films) => f.stretches.map((s) => s.film.id);
const close = (a: number, b: number, by = 1e-6) => assert.ok(Math.abs(a - b) <= by, `${a} is not ${b}`);

test("the longest run is taken, and rather his whole body; a near film only where nothing else says the sentence", () => {
  assert.deepEqual(ids(all), ["s01-s03-board", "s05-s07-board", "s12-s13-board", "s17-board", "s20-s23-board"]);
  assert.ok(all.stretches.every((s) => !s.film.near));
  assert.deepEqual(ids(pieces), ["s01-close", "s02-s03-board", "s05-s07-board", "s12-s13-board", "s17-close", "s20-board", "s21-close", "s22-board", "s23-close"]);
});

test("without films, with practice films and with the word \"again\" the lesson is as it was", () => {
  assert.equal(prepareFilms([], cues, ways, length), NONE);
  assert.equal(choose(NONE, now(1)), null);
  assert.deepEqual(chosen(undefined, true), []);
  const practice = { cameras: 2, films: data().films.map((f) => ({ ...f, practice: true })) };
  assert.equal(chosen(practice, false).length, 0);
  assert.equal(chosen(practice, true).length, chosen(data(), false).length);
  assert.ok(!ids(lay(data({ "s05-s07-board": again }))).includes("s05-s07-board"));
});

test("where a long film did not pass, the shorter ones stand in for it", () => {
  assert.deepEqual(ids(lay(data({ "s20-s23-board": again }))).slice(-4), ["s20-board", "s21-close", "s22-board", "s23-close"]);
  assert.deepEqual(ids(lay(data({ "s01-s03-board": again }))).slice(0, 2), ["s01-close", "s02-s03-board"]);
});

test("a film whose sentence lasts otherwise than the sound of the lesson is not played", () => {
  const d = data({ "s17-close": again }), s = d.films.find((f) => f.id === "s17-board")!;
  s.sentences[0].seconds += 0.3;
  assert.ok(!ids(lay(d)).includes("s17-board"));
});

test("the second of the film is the second of the sound, over the pauses too", () => {
  const s = all.stretches.find((x) => x.film.id === "s05-s07-board")!;
  for (const id of ["s05", "s06", "s07"]) {
    const c = says.get(id)!, m = momentOf(all.films, id, 1.2)!;
    close(m.second, s.film.sentences.find((x) => x.id === id)!.at + 1.2);
    close(choose(all, now(c.at + 1.2))!.second!, m.second);
    close(s.starts + c.at + 1.2 - s.from, m.second, 0.002); // the plan and the sound mean the same picture
  }
  const quiet = says.get("s05")!.at + says.get("s05")!.seconds + 1; // between two sentences nothing sounds, and the film goes on
  close(choose(all, now(quiet))!.second!, s.starts + quiet - s.from);
  close(choose(all, now(says.get("s06")!.at + 1, { spoken: { id: "s06", seconds: 0.7 } }))!.second!, momentOf(all.films, "s06", 0.7)!.second); // the sound leads, not the clock
});

test("a film says nothing before its sentence sounds", () => {
  assert.equal(momentOf([answer], "q1-1", 1.9), null);
  assert.equal(momentOf([answer], "q1-1", 1.5)?.second, 2.3);
  assert.equal(momentOf([answer], "q9-1", 0), null);
});

test("one fixed camera: nothing but the board view from the first second to the last one, whatever films there are", () => {
  for (const f of [all, pieces]) for (let t = 0; t < length; t += 0.02) {
    const c = choose(f, now(t));
    assert.ok(!c || (c.camera === "board" && c.film && c.second !== null), `${t.toFixed(2)} s: ${JSON.stringify(c)}`);
  }
});

test("a film is seen only while he stands before the class: never at the board, never in a turn", () => {
  const away = cues.filter((c) => c.what === "movement" && ways[c.id!].some((p) => p !== "ready"));
  for (const f of [all, pieces]) for (const s of f.stretches) for (const m of away)
    assert.ok(m.at + m.seconds <= s.from + 1e-6 || s.until <= m.at + 1e-6, `${s.film.id} runs from ${s.from} to ${s.until}, and ${m.id} from ${m.at}`);
  for (const c of cues.filter((c) => c.what === "write")) assert.equal(choose(all, now(c.at + c.seconds / 2)), null, `he writes at ${c.at} s`);
  const turn = cues.find((c) => c.id === "to_board_1")!;
  assert.equal(choose(all, now(turn.at + 1)), null, "the clip of the turn is seen");
});

test("from one film to the next he is always seen in one of them", () => {
  const said = (id: string) => says.get(id)!, end = said("s22").at + said("s22").seconds;
  for (const lead of [0.8, 0.25]) {
    const s23 = data().films.find((f) => f.id === "s23-close")!;
    const f = lay(data({ "s20-s23-board": again, "s23-close": { sentences: [{ ...s23.sentences[0], at: lead }], seconds: s23.seconds - 0.8 + lead } })), [a, b] = f.stretches.slice(-2);
    close(a.until, b.from);
    close(b.starts, lead - (said("s23").at - b.from), 0.002);
    assert.ok(b.starts >= -1e-9 && b.from > end - 1e-6 && b.from < said("s23").at, `the second film begins at ${b.from}, between the two sentences`);
  }
});

test("pause: he stops speaking at once, and waits beside the board", () => {
  for (const t of [1, says.get("s06")!.at + 1]) {
    const c = choose(all, now(t, { playing: false, spoken: null }))!;
    assert.deepEqual([c.camera, c.film!.id, c.second], ["board", "waits-1-board", null]);
  }
  const t = says.get("s06")!.at + 1; // go on: at the same place
  close(choose(all, now(t))!.second!, momentOf(all.films, "s06", 1)!.second);
});

test("a question: he listens, a filmed answer is played with its sound, and an unknown one says the live face", () => {
  const t = says.get("s06")!.at + 1, ask = (more: Partial<Now>) => choose(all, now(t, { asks: true, spoken: null, ...more }));
  assert.deepEqual([ask({})!.film!.id, ask({})!.second, ask({})!.camera], ["listens-1-board", null, "board"]);
  const a = ask({ spoken: { id: "q1-2", seconds: 0.5 } })!;
  assert.deepEqual([a.film!.id, a.second], ["q1-board", 3.1]);
  assert.equal(ask({ talks: true }), null, "never closed lips over a voice");
});

test("the button Close brings the near view, and nothing else does", () => {
  const t = says.get("s17")!.at + 1;
  assert.deepEqual(["auto", "board", "close"].map((button) => choose(all, now(t, { button: button as Now["button"] }))!.camera), ["board", "board", "near"]);
  assert.equal(choose(all, now(t, { own: "close" }))!.camera, "near", "the setting of the page");
  assert.equal(choose(all, now(t, { own: "close", button: "board" }))!.camera, "board");
});

test("the sentences of an answer are found by their words", () => {
  const films = [answer, { ...answer, id: "q2-board", sentences: [{ id: "q2-1", at: 0.8, seconds: 1, text: "Look." }, { id: "q2-2", at: 2, seconds: 2, text: "Divide both sides." }] }];
  assert.equal(sentenceOf(films, " Divide both sides. ")!.id, "q1-2");
  assert.equal(sentenceOf(films, "Divide both sides.", "q2-1")!.id, "q2-2");
  assert.equal(sentenceOf(films, "Something else."), null);
  close(restBetween(films, "q1-1", "q1-2"), 0.4);
  assert.equal(restBetween(films, "q1-1", "q2-2"), 0);
});
