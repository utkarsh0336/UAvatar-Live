import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { BOUNDS, EMOTIONS, PHASES, REACTIONS, Reactions, SOURCES, readReaction, type ReactionMessage } from "./reactions.ts";

const shared = JSON.parse(readFileSync(new URL("../../../docs/reactions/cases.json", import.meta.url), "utf8"));
const good: ReactionMessage = shared.messages.find((m: { id: string }) => m.id === "whole").clean;
/** A reaction of turn 5 to what was said until second 2. */
const said = (more: Partial<ReactionMessage> = {}): ReactionMessage => ({ ...good, turn_id: 5, clause_id: 0, clock: "input", phase: "listening", offset_samples: 32000, sample_rate: 16000, expires_ms: 1000, ...more });
const speaks = (more: Partial<ReactionMessage> = {}) => said({ clock: "output", phase: "speaking", offset_samples: 24000, sample_rate: 24000, ...more });
function call(late = 0, sent = 0) {
  const is = { now: 10 }, shown: [number, number, string][] = [];
  const all = new Reactions("s1", () => is.now, (m) => shown.push([+is.now.toFixed(3), m.turn_id, m.reaction]), () => late, sent);
  return { is, shown, all, at: (t: number) => ((is.now = t), all.look()), speaks: (s: number) => { for (let i = 0; i < s * 50; i++) (is.now += 0.02), all.hears(320); } };
}

test("the shared messages: right ones go through, wrong words become the mildest, and what has no time or place is dropped", () => {
  for (const m of shared.messages) assert.deepEqual(readReaction(m.raw), m.clean, m.id);
  assert.deepEqual([REACTIONS, EMOTIONS, PHASES, SOURCES].map((l) => [...l].sort()), [shared.reactions, shared.emotions, shared.phases, shared.sources].map((l: string[]) => [...l].sort()));
  assert.deepEqual(BOUNDS, shared.bounds);
  for (const no of [null, undefined, 3, "x", [], {}, { v: 1 }, { ...good, v: true }, { ...good, turn_id: 1.5 }, { ...good, offset_samples: NaN }, { ...good, session_id: "x".repeat(65) }]) assert.equal(readReaction(no), null);
  assert.deepEqual(Object.keys(readReaction({ ...good, feels: "sad", text: "my words" })!), Object.keys(good), "nothing else comes through");
});

test("to his words: the clock is his own sound, not the time of arrival", () => {
  const c = call();
  c.speaks(1.5);
  c.all.take(said());
  c.speaks(0.48);
  assert.deepEqual(c.shown, []);
  c.speaks(0.04);
  assert.equal(c.shown.length, 1);
  assert.ok(Math.abs(c.shown[0][0] - 12) < 0.03);
  const late = call(0, 40000); // the words took half a second: still good, so at once
  late.all.take(said());
  assert.equal(late.shown.length, 1);
  const too = call(0, 49000);
  too.all.take(said());
  assert.deepEqual([too.shown, too.all.waiting], [[], 0], "more than a second late: dropped");
});

test("while he is muted his clock stands still, and a reaction does not wait for minutes", () => {
  const c = call(0, 16000);
  c.all.take(said());
  c.at(10.5);
  assert.equal(c.all.waiting, 1);
  c.at(40);
  assert.deepEqual([c.shown, c.all.waiting], [[], 0]);
});

test("to an answer: when that sample is heard, also when the sound waits for pictures, comes in pieces or pauses", () => {
  const c = call(0.05);
  c.all.take(speaks()); // at one second of the answer
  c.at(18);
  assert.equal(c.all.waiting, 1, "the answer does not sound yet, however long it takes");
  c.all.plays(5, 18.1, 12000);
  c.at(19.5);
  assert.deepEqual(c.shown, [], "the second half is not there yet");
  c.all.plays(5, 20, 24000);
  c.at(20.5);
  assert.deepEqual(c.shown, []);
  c.at(20.55);
  assert.deepEqual(c.shown, [[20.55, 5, good.reaction]]);
});

test("twice, in the wrong order, of another call, of an older turn", () => {
  const c = call(0, 32000);
  const words: ReactionMessage["reaction"][] = ["nod", "warm_smile", "slow_lids"];
  const three = words.map((reaction, i) => said({ clause_id: i, reaction, offset_samples: 32000 + 1600 * (i + 1) }));
  for (const m of [three[2], three[0], three[1], three[0], three[2]]) c.all.take(m);
  c.speaks(0.5);
  assert.deepEqual(c.shown.map((s) => s[2]), words);
  c.all.take(said({ session_id: "s2", turn_id: 6 }));
  c.all.take(said({ turn_id: 4, offset_samples: 41000 }));
  assert.equal(c.all.waiting, 0);
  assert.equal(c.shown.length, 3);
});

test("a cancelled turn takes everything along, also what comes later; a newer one ends what waits of the older", () => {
  const c = call(0, 16000);
  c.all.take(said());
  c.all.cut(5);
  c.all.take(said({ reaction: "nod" }));
  c.all.plays(5, 10, 48000);
  c.all.take(speaks());
  assert.equal(c.all.waiting, 0);
  c.all.take(said({ turn_id: 6 }));
  c.all.take(said({ turn_id: 7, reaction: "nod" }));
  c.speaks(1.1);
  assert.deepEqual(c.shown.map((s) => s.slice(1)), [[7, "nod"]]);
  c.all.take(speaks({ turn_id: 7 }));
  c.all.ended(7); // the answer was over before this moment of it was heard
  assert.equal(c.all.waiting, 0);
  c.all.take(said({ turn_id: 8, offset_samples: 64000 }));
  c.all.close();
  assert.equal(c.all.waiting, 0);
});

test("the sentence that is left out at the end of the time has no reaction either", () => {
  const c = call();
  c.all.plays(5, 10, 24000);
  c.all.plays(5, 11, 24000);
  c.all.take(speaks({ offset_samples: 36000 }));
  c.all.silent(5, 11);
  c.at(11.6);
  assert.deepEqual(c.shown, []);
  c.all.ended(5);
  assert.equal(c.all.waiting, 0);
});

test("two calls at once know nothing of each other", () => {
  const a = call(0, 32000), b = { shown: [] as string[] }, other = new Reactions("s2", () => 10, (m) => b.shown.push(m.reaction), () => 0, 32000);
  for (const m of [said({ reaction: "nod" }), said({ session_id: "s2", reaction: "soft_concern" })]) a.all.take(m), other.take(m);
  a.all.cut(5);
  other.take(said({ session_id: "s2", reaction: "slow_lids" }));
  assert.deepEqual([a.shown.map((s) => s[2]), b.shown], [["nod"], ["soft_concern", "slow_lids"]]);
});
