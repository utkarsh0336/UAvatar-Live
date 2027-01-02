/** When his small reactions are shown, and when never: on the clock of what is really heard (docs/REACTIONS.md). The sound of the browser is a stand-in that the test moves on. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { Asking } from "./asking.ts";
import { Calling } from "./calling.ts";
import type { Live } from "./live.ts";
import { Reactions } from "./reactions.ts";
import { mayMove, type Geometry } from "./scene.ts";

const shared = JSON.parse(readFileSync(new URL("../../../../docs/reactions/cases.json", import.meta.url), "utf-8"));
const { ways }: Geometry = JSON.parse(readFileSync(new URL("../sample-timeline.json", import.meta.url), "utf-8"));
const one = (more: object = {}) => ({ type: "reaction" as const, v: 1 as const, session_id: "s1", turn_id: 1, clause_id: 0, phase: "listening" as const, reaction: "nod" as const, emotion: "neutral" as const, intensity: 0.4,
  attack_ms: 180, hold_ms: 120, release_ms: 320, clock: "input" as const, offset_samples: 16000, sample_rate: 16000, expires_ms: 1200, confidence: 0.6, source: "words" as const, answer: "", expression: "yes", movement: "", ...more });
const speaks = (more: object = {}) => one({ phase: "speaking", clock: "output", source: "answer_text", reaction: "brow_raise", answer: "call1", expression: "waiting", ...more });
const open = () => {
  const r = new Reactions();
  r.begin("s1");
  return r;
};
const heard = (seconds: number, answer = "call1") => ({ answer, seconds });

test("the shared messages: what is of no use is not shown, and a talk of somebody else neither", () => {
  for (const m of shared.messages) {
    const r = open();
    r.take(m.raw);
    if (m.clean?.clock === "input") r.hears(m.clean.offset_samples * (16000 / m.clean.sample_rate));
    const got = r.look({ answer: "", seconds: m.clean ? m.clean.offset_samples / m.clean.sample_rate : 99 });
    assert.equal(got?.reaction ?? null, m.clean?.reaction ?? null, m.id);
  }
  const r = open();
  r.take(one({ session_id: "s2" }));
  r.hears(16000);
  assert.equal(r.look(null), null);
  const none = new Reactions(); // no talk is open
  none.take(one());
  none.hears(16000);
  assert.equal(none.look(null), null);
});

test("to the student: on the clock of his own sound. Too early waits, too late is dropped", () => {
  const r = open();
  r.take(one());
  r.hears(15000);
  assert.equal(r.look(null), null);
  r.hears(1000);
  assert.equal(r.look(null)?.expression, "yes");
  assert.equal(r.look(null), null, "once");
  r.take(one());
  assert.equal(r.look(null), null, "the same one again");
  r.hears(32000);
  r.take(one({ clause_id: 1 }));
  assert.equal(r.look(null), null, "two seconds late");
});

test("to his own words: when that second of this answer is heard", () => {
  const r = open();
  r.take(speaks({ offset_samples: 48000, sample_rate: 24000 }));
  assert.equal(r.look(null), null, "he is silent still");
  assert.equal(r.look(heard(9, "nudge1")), null, "another answer");
  assert.equal(r.look(heard(1.9)), null);
  assert.equal(r.look(heard(2.01))?.expression, "waiting");
  r.take(speaks({ clause_id: 1, offset_samples: 16000 }));
  assert.equal(r.look(heard(4)), null, "its moment is long over");
});

test("a cancelled turn takes everything of it along, also what comes late; the next one goes on", () => {
  const r = open();
  r.take(speaks());
  r.hush();
  r.take(speaks({ clause_id: 1 }));
  assert.equal(r.look(heard(1)), null);
  r.take(one({ turn_id: 2 }));
  r.hears(16000);
  r.hush(); // the service says it once more: he listens already
  assert.equal(r.look(null)?.turn_id, 2, "what he shows to the student who speaks now stays");
  r.take(speaks({ turn_id: 2, answer: "call2" }));
  assert.equal(r.look(heard(1, "call2"))?.turn_id, 2, "and this turn gets its answer");
  r.take(speaks({ turn_id: 3, answer: "call3" }));
  r.take(one({ turn_id: 2, clause_id: 7 }));
  assert.equal(r.look(heard(1, "call3"))?.turn_id, 3, "nothing of an older turn");
  r.stop();
  r.take(speaks({ turn_id: 3, clause_id: 1, answer: "call3" }));
  assert.equal(r.look(heard(1, "call3")), null, "stopped by a button");
});

test("no movement over the hand at the board, on a way, or from another place", () => {
  const scene = (pose: string, more: object = {}) => ({ pose, pen: null, movement: null, ...more }) as Parameters<typeof mayMove>[1];
  const on = (id: string, to: string) => ({ movement: { id, to } });
  assert.ok(mayMove("listen_1", scene("ready"), ways));
  assert.ok(mayMove("listen_1", scene("ready", on("talk_open", "ready")), ways));
  for (const s of [scene("write2"), scene("ready", { pen: [10, 10] }), scene("aside"), scene("ready", on("step", "write2"))]) assert.equal(mayMove("listen_1", s, ways), false, JSON.stringify(s));
  assert.equal(mayMove("nobody_knows_it", scene("ready"), ways), false);
});

// --- with Asking and Calling, as the page does it
class Sound {
  static all: Sound[] = [];
  currentTime = 0;
  paused = true;
  volume = 1;
  onended: (() => void) | null = null;
  onplaying: (() => void) | null = null;
  onerror = null;
  constructor() {
    Sound.all.push(this);
  }
  play() {
    this.paused = false;
    this.onplaying?.();
    return Promise.resolve();
  }
  pause() {
    this.paused = true;
  }
}
Object.assign(globalThis, { window: globalThis, Audio: Sound });
const sentence = (id: string, seconds: number, more: object = {}) => ({ type: "sound" as const, id, at: 0, seconds, file: "", words: [], question: "call1", text: id, silent: false, ...more });

function talk() {
  const sent: Record<string, unknown>[] = [], went: string[] = [];
  const asking = new Asking(() => null, () => ({ step: "s1", part: 0, stroke: 0 }), (how) => went.push(how));
  const live = { open: true, send: (m: Record<string, unknown>) => sent.push(m), sound: () => undefined } as unknown as Live;
  const calling = new Calling(() => live, asking, () => !!asking.voice, () => false, () => undefined);
  asking.reactions.begin("s1");
  Object.assign(calling, { open: true });
  calling.take({ type: "call", now: "listening" });
  asking.take({ type: "status", now: "listening", say: "" }, null);
  const all = () => true;
  return { asking, calling, sent, went, look: (may = all) => (asking.reacts(may), { mood: asking.mood?.id ?? null, body: asking.react?.id ?? null }) };
}

test("in an answer of several sentences the clock counts on, over the pauses too", () => {
  Sound.all = [];
  const t = talk(), wav = new ArrayBuffer(8);
  t.asking.take(speaks({ offset_samples: 16000 * 3.5, movement: "listen_1" }), null);
  t.asking.take(sentence("a", 2), wav);
  t.asking.take(sentence("b", 3), wav);
  Sound.all[0].currentTime = 1.99;
  assert.deepEqual(t.look(), { mood: null, body: null });
  Sound.all[0].onended!();
  Sound.all[1].currentTime = 1.4;
  assert.deepEqual(t.look(), { mood: null, body: null });
  Sound.all[1].currentTime = 1.52;
  assert.deepEqual(t.look(() => false), { mood: "waiting", body: null }, "his hand is at the board: only the face");
  t.asking.finish(false);
});

test("interrupted in the middle: nothing of the old answer, and nothing again when he goes on", () => {
  Sound.all = [];
  const t = talk(), wav = new ArrayBuffer(8);
  t.asking.take(speaks({ offset_samples: 0 }), null);
  t.asking.take(speaks({ clause_id: 1, offset_samples: 32000, movement: "listen_3" }), null);
  t.asking.take(sentence("a", 4), wav);
  Sound.all[0].currentTime = 0.1;
  assert.equal(t.look().mood, "waiting");
  t.calling.take({ type: "call", now: "listening", hush: true });
  assert.deepEqual(t.look(), { mood: null, body: null });
  t.asking.take(speaks({ clause_id: 2, offset_samples: 32000, movement: "listen_3" }), null);
  t.asking.take(sentence("b", 4, { question: "call2" }), wav);
  Sound.all.at(-1)!.currentTime = 3;
  assert.deepEqual(t.look(), { mood: null, body: null });
  t.asking.finish(false);
});

test("the button of the human teacher drops everything at once, and nothing comes after it", () => {
  Sound.all = [];
  const t = talk();
  t.asking.take(speaks({ offset_samples: 16000, movement: "listen_1" }), null);
  t.asking.take(sentence("a", 4), new ArrayBuffer(8));
  t.asking.finish(false);
  Sound.all[0].currentTime = 1;
  t.asking.take(speaks({ clause_id: 1, offset_samples: 16000 }), null);
  assert.deepEqual(t.look(), { mood: null, body: null });
  t.asking.interrupt(); // the student speaks again: still nothing of before
  assert.deepEqual(t.look(), { mood: null, body: null });
  assert.deepEqual(t.went, []);
});

test("a service with the switch off sends none: what he shows comes from the rules as before", () => {
  const t = talk();
  t.asking.take({ type: "react", what: "expression", id: "listening", why: "student.speaks" }, null);
  t.asking.take({ type: "react", what: "movement", id: "listen_2", why: "student.speaks" }, null);
  assert.deepEqual(t.look(), { mood: "listening", body: "listen_2" });
  Sound.all = [];
  t.asking.take(sentence("a", 2), new ArrayBuffer(8));
  assert.deepEqual(t.look(), { mood: null, body: "listen_2" }, "he speaks: calm");
  t.asking.finish(false);
});
