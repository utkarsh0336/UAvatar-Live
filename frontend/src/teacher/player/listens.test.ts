/** L01 to L03 in the page: his face while the student still speaks. The microphone is a stand-in that the test moves on; the words come as the service sends them (trainer/live/listening.py). */
import assert from "node:assert/strict";
import { test } from "node:test";
import { Asking } from "./asking.ts";
import { Calling } from "./calling.ts";
import type { Live } from "./live.ts";

Object.assign(globalThis, { window: globalThis });
const wave = (loud: number, from: number) => Int16Array.from({ length: 320 }, (_, i) => {
  const since = ((from + i) / 16000) % (1 / 150);
  return 32767 * loud * [700, 1200, 2500].reduce((sum, f, k) => sum + (Math.sin(2 * Math.PI * f * since) * Math.exp(-since * 220)) / (k + 1), 0);
}).buffer;
const LOOK = { warm_smile: "smile", focused: "listening", soft_concern: "serious", nod: "yes", brow_raise: "waiting" } as const;
type What = keyof typeof LOOK;

function talk(parts = ["listen"]) {
  let now = 100_000, n = 0;
  performance.now = () => now;
  const asking = new Asking(() => null, () => ({ step: "s1", part: 0, stroke: 0 }), () => undefined);
  const live = { open: true, send: () => true, sound: () => undefined } as unknown as Live;
  const calling = new Calling(() => live, asking, () => false, () => false, () => undefined);
  asking.reactions.begin("s1");
  asking.parts = new Set(parts);
  Object.assign(calling, { open: true });
  const piece = (calling as unknown as { piece: (p: ArrayBuffer) => void }).piece.bind(calling);
  const look = () => asking.attentive?.id ?? asking.mood?.id ?? null;
  /** So many milliseconds of the microphone, with a picture of the page each 20. */
  const tick = (ms: number, loud = 0) => {
    for (let i = 0; i < ms; i += 20) {
      now += 20;
      piece(wave(loud || 0.0002, (n += 320)));
      asking.reacts(() => true);
    }
  };
  const says = (reaction: What, clause_id: number, more: object = {}) => asking.take({
    type: "reaction", v: 1, session_id: "s1", turn_id: 1, clause_id, phase: "listening", reaction, emotion: "neutral", intensity: 0.4, attack_ms: 300, hold_ms: reaction === "nod" ? 120 : 1300, release_ms: 700,
    clock: "input", offset_samples: n, sample_rate: 16000, expires_ms: 1200, confidence: 0.6, source: "words", answer: "", expression: LOOK[reaction], movement: reaction === "nod" ? "listen_3" : "", line: 1, rev: 1, stable: n, ...more,
  } as never, null);
  const off = (line: number, from_clause: number, session_id = "s1") => calling.beside({ type: "reaction_off", session_id, line, from_clause });
  const listens = () => {
    calling.take({ type: "call", now: "listening" });
    asking.take({ type: "status", now: "listening", say: "" } as never, null);
  };
  tick(400);
  return { asking, calling, tick, says, off, listens, look };
}

test("attentive at once, then the words: the smile for the friend, the earnest look for the sum, all while the student speaks", () => {
  const t = talk();
  t.tick(60, 0.3);
  assert.equal(t.look(), "listening", "before the service knows of anything");
  assert.equal(t.asking.mood, null);
  t.tick(100, 0.3);
  t.listens();
  assert.equal(t.look(), "listening", "the word of the service changes nothing in his face");
  t.tick(600, 0.3);
  t.says("warm_smile", 0);
  t.tick(40, 0.3);
  assert.equal(t.look(), "smile");
  t.tick(700, 0.3);
  t.says("focused", 1);
  t.tick(40, 0.3);
  assert.equal(t.look(), "listening");
  assert.equal(t.asking.mood?.id, "listening", "now it is his answer to the words");
});

test("a nod comes on top: the smile stays in his face, his head nods", () => {
  const t = talk();
  t.tick(200, 0.3);
  t.listens();
  t.says("warm_smile", 0);
  t.tick(200, 0.3);
  const smile = t.asking.mood;
  t.says("nod", 1);
  t.tick(20, 0.3);
  assert.equal(t.asking.mood, smile, "the smile runs on");
  assert.equal(t.asking.react?.id, "listen_3");
  t.tick(2400, 0.3); // the smile is over
  t.says("nod", 2);
  t.tick(20, 0.3);
  assert.equal(t.look(), "yes", "then a nod is a look of its own");
});

test("the words were corrected: what was shown for them goes, and what waits for them never comes", () => {
  const t = talk();
  t.tick(200, 0.3);
  t.listens();
  t.says("warm_smile", 1);
  t.tick(40, 0.3);
  t.says("brow_raise", 2, { offset_samples: 16000 });
  t.off(1, 2);
  assert.equal(t.look(), "smile", "the clause before stays");
  t.off(2, 0);
  t.off(1, 0, "another talk");
  assert.equal(t.look(), "smile", "another line, another talk");
  t.off(1, 1);
  assert.equal(t.look(), null, "calm again");
  t.tick(1200, 0.3);
  assert.equal(t.look(), null, "the raised brow belonged to the words that are gone");
  t.says("warm_smile", 1);
  t.tick(40, 0.3);
  assert.equal(t.look(), null, "the same guess again, on its way while the words were taken back");
  t.says("soft_concern", 1, { rev: 4 });
  t.tick(40, 0.3);
  assert.equal(t.look(), "serious", "a newer guess counts");
});

test("it was nobody: he is calm again. And his listening look does not stay when he thinks", () => {
  const t = talk();
  t.tick(60, 0.3);
  assert.equal(t.look(), "listening");
  t.calling.beside({ type: "hearing", session_id: "s1", line: 1, state: "dropped", at: 0 });
  assert.equal(t.look(), null);
  const u = talk();
  u.tick(60, 0.3);
  u.listens();
  assert.equal(u.look(), "listening");
  u.calling.take({ type: "call", now: "thinking" });
  assert.equal(u.look(), null);
});

test("the next line of the student ends what still waits of the one before; its clauses count from the beginning", () => {
  const t = talk();
  t.tick(200, 0.3);
  t.listens();
  t.says("warm_smile", 0);
  t.tick(40, 0.3);
  t.says("brow_raise", 1, { offset_samples: 32000 });
  t.says("warm_smile", 0, { line: 2, turn_id: 2, offset_samples: 9600 });
  t.tick(1900, 0.3);
  assert.notEqual(t.look(), "waiting");
  t.says("focused", 0, { line: 2, turn_id: 2 });
  t.tick(20, 0.3);
  assert.equal(t.look(), "listening");
  t.off(2, 0);
  assert.equal(t.look(), null);
  t.says("focused", 0, { line: 3, turn_id: 2 });
  t.tick(20, 0.3);
  assert.equal(t.look(), "listening", "the same numbers in another line are another reaction");
});

test("without the part nothing of it: no attentive look, and a small sign takes the place of the last one as before", () => {
  const t = talk([]);
  t.tick(200, 0.3);
  assert.equal(t.look(), null);
  t.listens();
  t.says("warm_smile", 0, { line: undefined, rev: undefined, stable: undefined });
  t.tick(40, 0.3);
  t.says("nod", 1, { line: undefined, rev: undefined, stable: undefined });
  t.tick(40, 0.3);
  assert.equal(t.look(), "yes");
});
