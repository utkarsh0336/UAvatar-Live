/** His speaking films in the lesson: where they lie, which camera is seen, and what stops them. On the plan of the sample lesson, without a browser. */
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
const data = (cameras: number, change: Record<string, Partial<SpeakingFilm>> = {}): Speaking => ({ cameras, films: [
  film("close", [2], "s01"), film("board", [2], "s02", "s03"), film("board", [1, 2], "s05", "s06", "s07"), film("board", [1, 2], "s12", "s13"), film("close", [2], "s17"),
  film("board", [2], "s20"), film("close", [2], "s21"), film("board", [2], "s22"), film("close", [2], "s23"),
  film("board", [1], "s01", "s02", "s03"), film("board", [1], "s17"), film("board", [1], "s20", "s21", "s22", "s23"), silent("listen"), silent("wait"), answer,
].map((f) => ({ ...f, ...change[f.id] })) });
const lay = (d: Speaking, has: (id: string) => boolean = () => false, practice = false) => prepareFilms(chosen(d, practice).films, cues, ways, has, length);
const now = (t: number, more: Partial<Now> = {}): Now => {
  const c = cues.find((x) => x.what === "say" && x.at <= t && t < x.at + x.seconds);
  return { t, playing: true, spoken: c ? { id: c.step, seconds: t - c.at } : null, talks: false, away: false, asks: null, button: "auto", own: "board", ...more };
};
const two = lay(data(2)), one = lay(data(1)), ids = (f: Films) => f.stretches.map((s) => s.film.id);
const close = (a: number, b: number, by = 1e-6) => assert.ok(Math.abs(a - b) <= by, `${a} is not ${b}`);

test("the number of cameras stands in the data: two with cuts, or camera 1 for the whole lesson", () => {
  assert.deepEqual(ids(two), ["s01-close", "s02-s03-board", "s05-s07-board", "s12-s13-board", "s17-close", "s20-board", "s21-close", "s22-board", "s23-close"]);
  assert.deepEqual(ids(one), ["s01-s03-board", "s05-s07-board", "s12-s13-board", "s17-board", "s20-s23-board"]);
  assert.ok(one.stretches.every((s) => !s.near));
});

test("without films, with practice films and with the word \"again\" the lesson is as it was", () => {
  assert.equal(prepareFilms([], cues, ways, () => true, length), NONE);
  assert.equal(choose(NONE, now(1)), null);
  assert.deepEqual(chosen(undefined, true), { films: [], wide: [] });
  const practice = { cameras: 2, films: data(2).films.map((f) => ({ ...f, practice: true })) };
  assert.equal(chosen(practice, false).films.length, 0);
  assert.equal(chosen(practice, true).films.length, chosen(data(2), false).films.length);
  assert.ok(!ids(lay(data(2, { "s05-s07-board": { word: "again" } }))).includes("s05-s07-board"));
});

test("where a film for two cameras did not pass, camera 1 has the whole run, and the other way round", () => {
  assert.deepEqual(ids(lay(data(2, { "s21-close": { word: "again" } }))).slice(-1), ["s20-s23-board"]);
  assert.deepEqual(ids(lay(data(1, { "s01-s03-board": { word: "again" } }))).slice(0, 2), ["s02-s03-board", "s05-s07-board"], "with one camera never a near film");
  assert.deepEqual(ids(lay(data(2, { "s21-close": { word: "again" }, "s20-s23-board": { word: "again" } }))).slice(-3), ["s20-board", "s22-board", "s23-close"]);
});

test("a film whose sentence lasts otherwise than the sound of the lesson is not played", () => {
  const d = data(2), s = d.films.find((f) => f.id === "s17-close")!;
  s.sentences[0].seconds += 0.3;
  assert.ok(!ids(lay(d)).includes("s17-close"));
});

test("the second of the film is the second of the sound, over the pauses too", () => {
  const s = two.stretches.find((x) => x.film.id === "s05-s07-board")!;
  for (const id of ["s05", "s06", "s07"]) {
    const c = says.get(id)!, m = momentOf(two.films, id, 1.2)!;
    close(m.second, s.film.sentences.find((x) => x.id === id)!.at + 1.2);
    close(choose(two, now(c.at + 1.2))!.second!, m.second);
    close(s.starts + c.at + 1.2 - s.from, m.second, 0.002); // the plan and the sound mean the same picture
  }
  const quiet = says.get("s05")!.at + says.get("s05")!.seconds + 1; // between two sentences nothing sounds, and the film goes on
  close(choose(two, now(quiet))!.second!, s.starts + quiet - s.from);
  close(choose(two, now(says.get("s06")!.at + 1, { spoken: { id: "s06", seconds: 0.7 } }))!.second!, momentOf(two.films, "s06", 0.7)!.second); // the sound leads, not the clock
});

test("a film says nothing before its sentence sounds", () => {
  assert.equal(momentOf([answer], "q1-1", 1.9), null);
  assert.equal(momentOf([answer], "q1-1", 1.5)?.second, 2.3);
  assert.equal(momentOf([answer], "q9-1", 0), null);
});

test("camera 2 only between two sentences, and never two cuts within two seconds after the beginning", () => {
  for (const f of [two, one, lay(data(2), () => true), lay(data(1), () => true)]) {
    const at = (t: number) => { const c = choose(f, now(t)); return c?.camera === "near" ? "near" : c?.camera === "alone" ? "alone" : "wide"; };
    const cuts: number[] = [];
    for (let t = 0.02, was = at(0); t < length; t += 0.02) {
      const is = at(t);
      if (is !== was) cuts.push(t);
      if (is !== was && (is === "near" || was === "near")) assert.ok(!cues.some((c) => c.what === "say" && c.at + 0.03 < t && t < c.at + c.seconds - 0.03), `no cut to or from camera 2 inside a sentence, at ${t.toFixed(2)} s`);
      was = is;
    }
    cuts.slice(1).forEach((t, i) => assert.ok(t - cuts[i] > 1.95, `${cuts[i].toFixed(2)} and ${t.toFixed(2)} s`));
  }
});

test("a film that ends a moment too early goes on until the cut: the board never flashes up between two films", () => {
  const at = (id: string) => says.get(id)!, end = at("s22").at + at("s22").seconds, room = at("s23").at - 0.25 - end; // from his last word to the cut
  for (const missing of [0.04, 0.12, 0.4]) for (const lead of [0.8, 0.25]) {
    const s23 = data(2).films.find((f) => f.id === "s23-close")!;
    const f = lay(data(2, { "s22-board": { seconds: 0.8 + at("s22").seconds + room - missing }, "s23-close": { sentences: [{ ...s23.sentences[0], at: lead }], seconds: s23.seconds - 0.8 + lead } }), (id) => /^(wait|talk)_/.test(id));
    const [a, b] = f.stretches.slice(-2);
    close(a.until, b.from);
    close(b.starts, lead - (at("s23").at - b.from));
    assert.ok(b.starts >= -1e-9);
    if (lead > 0.7) close(at("s23").at - b.from, 0.25 + missing); // the next film runs already
    assert.ok(!f.alone.some(([x, y]) => y > a.from && x < b.until), JSON.stringify(f.alone));
  }
});

test("when his last stroke is done and no clip leads him away, the board alone is seen: he does not glide back to his place", () => {
  const strokes = cues.filter((c) => c.what === "write" && c.id !== "glow" && c.step === "s09"), last = strokes[strokes.length - 1], end = last.at + last.seconds, away = cues.find((c) => c.id === "down_2")!;
  const by = { ...away, id: "write2_1", at: strokes[0].at, seconds: away.at - strokes[0].at }; // the clip in which he writes, until the way back to his place begins
  const seen = (has: (id: string) => boolean) => prepareFilms(chosen(data(2), false).films, [...cues, by], ways, has, length), f = seen((id) => id === "write2_1");
  assert.equal(choose(f, now(end - 0.05)), null, "he writes the last stroke");
  assert.equal(choose(f, now(end + 0.15))!.camera, "alone");
  const led = seen((id) => /^(write2|down)_/.test(id));
  assert.equal(choose(led, now(end + 0.15)), null, "a clip follows, and he goes on in it");
});

test("no still picture of him alone for longer than half a second while he speaks, and with a clip that passed he turns as before", () => {
  for (const has of [() => false, () => true, (id: string) => /^(up|down)_/.test(id)]) {
    const f = lay(data(2), has), moves = cues.filter((c) => c.what === "movement" && has(c.id!));
    let still = 0;
    for (let t = 0; t < length; t += 0.02) {
      still = choose(f, now(t)) || moves.some((m) => m.at <= t && t <= m.at + m.seconds) ? 0 : still + 0.02;
      assert.ok(still <= 0.52, `${has}: a still picture at ${t.toFixed(2)} s`);
    }
  }
  const turn = cues.find((c) => c.id === "to_board_1")!;
  assert.equal(choose(lay(data(2), () => true), now(turn.at + 1)), null, "the clip of the turn is seen");
  assert.equal(choose(two, now(turn.at + 1))!.film!.id, "s02-s03-board", "without the clip he goes on speaking to the class");
  assert.equal(choose(two, now(says.get("s04")!.at + 2))!.camera, "alone");
});

test("pause: he stops speaking at once, and waits beside the board", () => {
  for (const t of [1, says.get("s06")!.at + 1]) {
    const c = choose(two, now(t, { playing: false, spoken: null }))!;
    assert.deepEqual([c.camera, c.film!.id, c.second], ["board", "waits-1-board", null]);
  }
  const t = says.get("s06")!.at + 1; // go on: at the same place
  close(choose(two, now(t))!.second!, momentOf(two.films, "s06", 1)!.second);
});

test("a question: he listens, a filmed answer is played with its sound, and an unknown one says the live face", () => {
  const asks = { board: false }, t = says.get("s06")!.at + 1, ask = (more: Partial<Now>) => choose(two, now(t, { asks, spoken: null, ...more }));
  assert.deepEqual([ask({})!.film!.id, ask({})!.second, ask({})!.camera], ["listens-1-board", null, "board"]);
  assert.equal(ask({ away: true })!.camera, "near", "he was at the board: a cut, not a jump");
  assert.equal(ask({ away: true, asks: { board: true } })!.camera, "board", "the note at the side has to be read");
  const a = ask({ spoken: { id: "q1-2", seconds: 0.5 } })!;
  assert.deepEqual([a.film!.id, a.second], ["q1-board", 3.1]);
  assert.equal(ask({ talks: true }), null, "never closed lips over a voice");
});

test("the buttons: Close goes near, Board stays with camera 1", () => {
  const t = says.get("s17")!.at + 1, { wide } = chosen(data(2), false);
  assert.equal(choose(two, now(t), wide)!.film!.id, "s17-close");
  assert.deepEqual([choose(two, now(t, { button: "board" }), wide)!.camera, choose(two, now(t, { button: "board" }), wide)!.film!.id], ["board", "s17-board"]);
  assert.equal(choose(two, now(t, { button: "board" }), []), null, "without a film of camera 1 the lesson is as it was");
  assert.equal(choose(two, now(says.get("s06")!.at + 1, { button: "close" }), wide)!.camera, "near");
});

test("the sentences of an answer are found by their words", () => {
  const films = [answer, { ...answer, id: "q2-board", sentences: [{ id: "q2-1", at: 0.8, seconds: 1, text: "Look." }, { id: "q2-2", at: 2, seconds: 2, text: "Divide both sides." }] }];
  assert.equal(sentenceOf(films, " Divide both sides. ")!.id, "q1-2");
  assert.equal(sentenceOf(films, "Divide both sides.", "q2-1")!.id, "q2-2");
  assert.equal(sentenceOf(films, "Something else."), null);
  close(restBetween(films, "q1-1", "q1-2"), 0.4);
  assert.equal(restBetween(films, "q1-1", "q2-2"), 0);
});
