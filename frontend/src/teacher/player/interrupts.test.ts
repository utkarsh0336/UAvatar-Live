/** L05 and L06 in the page: a voice while he speaks. The loudspeaker, the microphone and the service are stand-ins that the test moves on; the pages's own code is the real one. */
import assert from "node:assert/strict";
import { test, type TestContext } from "node:test";
import { Asking } from "./asking.ts";
import { Calling } from "./calling.ts";
import { Live } from "./live.ts";
import { Microphone } from "./microphone.ts";
import { Room } from "./room.ts";

class Socket {
  static readonly OPEN = 1;
  static last: Socket;
  readyState = 1;
  binaryType = "";
  sent: Record<string, unknown>[] = [];
  onopen = () => undefined;
  onmessage: (e: { data: unknown }) => void = () => undefined;
  onclose = () => undefined;
  constructor() {
    Socket.last = this;
  }
  send(d: unknown) {
    if (typeof d === "string") this.sent.push(JSON.parse(d));
  }
  close() {
    this.readyState = 3;
  }
}
/** A loudspeaker on the clock of the test. */
class Speaker {
  static all: Speaker[] = [];
  volume = 1;
  paused = true;
  private at = 0;
  private since = 0;
  onplaying: (() => void) | null = null;
  onended: (() => void) | null = null;
  constructor() {
    Speaker.all.push(this);
  }
  get currentTime() {
    return this.paused ? this.at : this.at + (Date.now() - this.since) / 1000;
  }
  async play() {
    if (!this.paused) return;
    [this.paused, this.since] = [false, Date.now()];
    this.onplaying?.();
  }
  pause() {
    [this.at, this.paused] = [this.currentTime, true];
  }
  /** Is anything heard of it? */
  get heard() {
    return !this.paused && this.volume > 0.02;
  }
}
let mic: (piece: ArrayBuffer) => void = () => undefined;
Object.assign(globalThis, { window: globalThis, WebSocket: Socket, Audio: Speaker });
performance.now = () => Date.now();
URL.createObjectURL = () => "blob:";
Microphone.prototype.open = async (piece) => ((mic = piece), true);
Microphone.prototype.close = async () => undefined;
Room.prototype.start = Room.prototype.stop = () => undefined;

const wave = (loud: number, from: number) => Int16Array.from({ length: 320 }, (_, i) => {
  const since = ((from + i) / 16000) % (1 / 150);
  return 32767 * loud * [700, 1200, 2500].reduce((sum, f, k) => sum + (Math.sin(2 * Math.PI * f * since) * Math.exp(-since * 220)) / (k + 1), 0);
}).buffer;

async function talk(t: TestContext, { offer = ["stop"] as string[], playing = false } = {}) {
  t.mock.timers.enable({ apis: ["setInterval", "setTimeout", "Date"], now: 100_000 });
  Speaker.all = [];
  const lesson = { plays: playing, did: [] as string[] };
  const asking = new Asking(() => live, () => ((lesson.plays = false), lesson.did.push("stop"), { step: "s1", part: 0, stroke: 0 }), (how) => void ((lesson.plays = true), lesson.did.push(`on ${how}`)));
  const live: Live = new Live("ws://here", "lesson", () => undefined);
  const calling = new Calling(() => live, asking, () => !!asking.voice || lesson.plays, () => lesson.plays || !!asking.voice, () => undefined);
  calling.lesson = { soft: () => void lesson.did.push("soft"), stands: () => void lesson.did.push("stands"), goesOn: () => void lesson.did.push("loud") };
  Object.assign(live, { calling, asking });
  const socket = Socket.last, says = (...all: object[]) => all.forEach((m) => socket.onmessage({ data: JSON.stringify(m) }));
  socket.onopen();
  if (offer.length) says({ type: "interaction", v: 2, parts: offer });
  await calling.start();
  const sound = (of: string, text: string, seconds = 3) => {
    says({ type: "sound", id: `${of}-${text}`, at: 0, seconds, words: [], question: of, text, silent: false });
    socket.onmessage({ data: new ArrayBuffer(8) });
  };
  let n = 0;
  const tick = (ms: number, loud = 0) => {
    for (let i = 0; i < ms; i += 20) {
      mic(wave(loud || 0.0002, (n += 320)));
      t.mock.timers.tick(20);
    }
  };
  tick(400);
  const answers = () => {
    says({ type: "call", now: "listening" }, { type: "status", now: "listening", say: "" }, { type: "call", now: "speaking" }, { type: "status", now: "answering", say: "" });
    sound("call1", "First.");
    sound("call1", "Second.");
  };
  const sent = (type: string) => socket.sent.filter((m) => m.type === type);
  return { asking, calling, lesson, says, sound, tick, answers, sent, speaker: () => Speaker.all.at(-1)! };
}

test("the page says what it can only to a service that has it switched on", async (t) => {
  const { sent } = await talk(t, { offer: [] });
  assert.ok(!("interaction" in sent("call")[0]), "the same words as before");
  t.mock.timers.reset();
  const on = await talk(t, { offer: ["listen", "stop", "manner"] });
  assert.deepEqual(on.sent("call")[0].interaction, { v: 2, parts: ["listen", "stop"] });
});

test("a voice: softer, then silent within a quarter of a second, lips too; the service says that it is a student: everything is over, and nothing old comes later", async (t) => {
  const { asking, tick, says, sound, answers, sent, speaker } = await talk(t);
  answers();
  tick(1000);
  const one = speaker();
  assert.ok(one.heard && one.volume === 1);
  tick(60, 0.3);
  assert.equal(sent("soft").length, 1);
  tick(40, 0.3);
  assert.ok(one.volume < 0.5, "softer");
  let ms = 100;
  for (; one.heard && ms < 600; ms += 20) tick(20, 0.3);
  assert.ok(ms <= 200, `silent after ${ms} ms`);
  assert.ok(asking.stands, "his lips are closed meanwhile");
  assert.deepEqual(sent("soft").map((m) => !!m.silent), [false, true]);
  assert.equal(asking.caption, "First.", "he keeps his place until it is clear what it was");
  tick(300, 0.3);
  says({ type: "call", now: "listening", hush: true });
  assert.deepEqual([asking.caption, asking.voice, asking.stands], ["", null, false]);
  sound("call1", "Old.");
  tick(3000);
  assert.ok(!Speaker.all.some((x) => x.heard), "the sound that was on its way is dropped");
  sound("call2", "New.");
  tick(200);
  assert.equal(asking.caption, "New.");
});

test("\"mm-hmm\": he goes on at the same syllable, and the next sentence comes after it", async (t) => {
  const { asking, tick, says, answers, sent, speaker } = await talk(t);
  answers();
  tick(1000);
  const one = speaker(), before = sent("call").filter((m) => m.what === "stopped").length;
  tick(400, 0.3);
  const stood = one.currentTime;
  tick(500);
  assert.equal(one.currentTime, stood);
  says({ type: "loud", turn_id: 1 });
  tick(140);
  assert.ok(one.heard && one.volume === 1, String(one.volume));
  assert.ok(one.currentTime <= stood + 0.15 && one.currentTime > stood);
  assert.equal(asking.caption, "First.");
  assert.equal(sent("call").filter((m) => m.what === "stopped").length, before, "the lesson does not hear of it");
  one.onended!();
  tick(100);
  assert.equal(asking.caption, "Second.");
});

test("a chair makes him softer for a moment; he does not stand still", async (t) => {
  const { asking, tick, says, answers, sent, speaker } = await talk(t);
  answers();
  tick(1000);
  for (let i = 0; i < 6; i++) {
    mic(Int16Array.from({ length: 320 }, () => 9000 * (Math.random() * 2 - 1)).buffer);
    t.mock.timers.tick(20);
  }
  assert.equal(sent("soft").length, 1);
  assert.ok(!asking.stands && speaker().heard && speaker().volume < 0.5);
  says({ type: "loud", turn_id: 1 });
  tick(140);
  assert.equal(speaker().volume, 1);
});

test("the service does not answer: after a while he goes on by himself", async (t) => {
  const { tick, answers, speaker, says } = await talk(t);
  answers();
  tick(1000);
  tick(300, 0.3);
  tick(1500);
  assert.ok(!speaker().heard);
  says({ type: "call", now: "open", pong: true }); // the line itself is there
  tick(1500);
  assert.ok(speaker().heard);
});

test("into the lesson: its voice and its pen stand still, and it stops only for a student", async (t) => {
  const { tick, says, lesson, sent } = await talk(t, { playing: true });
  tick(300, 0.3);
  assert.deepEqual(lesson.did, ["soft", "stands"]);
  says({ type: "loud", turn_id: 0 });
  assert.deepEqual(lesson.did, ["soft", "stands", "loud"]);
  tick(400);
  tick(300, 0.3);
  says({ type: "call", now: "listening" });
  assert.deepEqual(lesson.did.slice(3), ["soft", "stands", "stop"]);
  assert.equal(sent("call").at(-1)!.playing, true);
});

test("a second question at the moment in which the lesson is about to go on: it is answered, and the service knows that the lesson waits", async (t) => {
  const { asking, tick, says, sound, lesson, sent } = await talk(t, { playing: true });
  tick(300, 0.3);
  says({ type: "call", now: "listening" }, { type: "call", now: "speaking" }, { type: "status", now: "answering", say: "" });
  sound("call1", "Back to our lesson.");
  says({ type: "call", now: "speaking", lesson: "again" }, { type: "status", now: "teaching", say: "" });
  tick(1000);
  tick(300, 0.3);
  says({ type: "call", now: "listening", hush: true });
  assert.ok(!lesson.did.includes("on again"), "not while a student speaks");
  assert.equal(sent("call").filter((m) => m.what === "stopped").length, 2, "the service thought that the lesson runs");
  says({ type: "call", now: "speaking" }, { type: "status", now: "answering", say: "" });
  sound("call2", "The second answer.");
  tick(100);
  assert.equal(asking.caption, "The second answer.");
  says({ type: "call", now: "speaking", lesson: "again" }, { type: "status", now: "teaching", say: "" });
  Speaker.all.at(-1)!.onended!();
  assert.equal(lesson.did.at(-1), "on again");
});

test("without the switch a voice of 0.1 s still stops him, as before", async (t) => {
  const { asking, tick, answers, sent } = await talk(t, { offer: [] });
  answers();
  tick(1000);
  tick(80, 0.3);
  assert.ok(asking.voice);
  tick(20, 0.3);
  assert.equal(asking.voice, null);
  assert.deepEqual(sent("soft"), []);
});

test("typed while the talk is open: with several languages it is a line of the talk, so he answers in the language of the student; he is silent at once and the lesson waits", async (t) => {
  const { asking, calling, lesson, answers, sent, speaker, says } = await talk(t, { offer: ["stop", "languages"], playing: true });
  assert.equal(calling.typed("¿Qué significa tres x?"), true);
  assert.deepEqual(sent("call").slice(-2).map(({ what, playing, text }) => ({ what, playing, text })), [{ what: "stopped", playing: true, text: undefined }, { what: "typed", playing: undefined, text: "¿Qué significa tres x?" }]);
  assert.ok(asking.active && lesson.did.at(-1) === "stop" && !sent("question").length);
  says({ type: "call", now: "listening" });
  assert.equal(sent("call").filter((m) => m.what === "stopped").length, 1, "said once");
  answers();
  assert.ok(speaker().heard, "what he says to it is heard");
  calling.typed("Espera.");
  assert.ok(!asking.voice && sent("call").at(-1)!.text === "Espera.");
  assert.equal(calling.typed("  "), false);
});

test("typed while the talk is open, without the part: a question of its own, as before", async (t) => {
  const { calling, sent } = await talk(t, { offer: ["stop"] });
  assert.equal(calling.typed("What does three x mean?"), false);
  assert.equal(sent("call").filter((m) => m.what === "typed").length, 0);
});

test("after a question into the lesson his answer has its full volume from the first word on", async (t) => {
  const { tick, says, answers, lesson, speaker } = await talk(t, { offer: ["listen", "stop"], playing: true });
  tick(60, 0.3);
  tick(400, 0.3);
  says({ type: "call", now: "listening" });
  tick(900, 0.3);
  tick(700);
  says({ type: "call", now: "heard" }, { type: "call", now: "thinking", heard: "Why?" }, { type: "status", now: "thinking", say: "" });
  assert.ok(!lesson.plays);
  answers();
  tick(40);
  for (let i = 0; i < 20; i++) {
    assert.ok(speaker().heard && speaker().volume === 1, `${speaker().volume} after ${i * 100} ms`);
    tick(100);
  }
});

test("in a talk the page stops the lesson itself, and the service says \"paused\" to that: his answer is heard all the same", async (t) => {
  const { asking, says, tick, sound, speaker } = await talk(t, { offer: ["listen", "stop"], playing: true });
  says({ type: "call", now: "listening" }, { type: "status", now: "listening", say: "" }, { type: "status", now: "paused", say: "" });
  tick(100);
  assert.ok(asking.active, "nothing has ended it");
  says({ type: "call", now: "heard" }, { type: "call", now: "thinking", heard: "Why?" }, { type: "status", now: "thinking", say: "" }, { type: "call", now: "speaking" }, { type: "status", now: "answering", say: "" });
  sound("call1", "Because both sides belong together.");
  tick(40);
  assert.ok(speaker()?.heard);
});

test("a call for help at the button: after his words the lesson rests until somebody presses Go on", async (t) => {
  for (const now of ["paused", "teaching"]) {
    const { asking, lesson, says, sound, speaker } = await talk(t, { offer: [], playing: true });
    asking.typed("I want to die.");
    assert.ok(!lesson.plays);
    says({ type: "status", now: "thinking", say: "" }, { type: "status", now: "answering", say: "" });
    sound("q1", "Please tell an adult you trust now.");
    says({ type: "status", now, say: now === "paused" ? "The lesson waits." : "" });
    assert.ok(asking.active && !lesson.plays, "his words are heard to the end");
    speaker().onended?.();
    assert.deepEqual([asking.active, lesson.plays], [false, now === "teaching"], now);
    t.mock.timers.reset();
  }
});

test("a second talk on the same page: his answers are heard from the first turn on", async (t) => {
  const { calling, says, sound, tick, speaker } = await talk(t, { offer: ["listen", "stop"] });
  for (const turn of ["call1", "call2", "call3"]) {
    says({ type: "call", now: "listening" }, { type: "status", now: "listening", say: "" }, { type: "call", now: "speaking" }, { type: "status", now: "answering", say: "" });
    sound(turn, "Of the first talk.");
    tick(100);
  }
  calling.stop();
  tick(200);
  await calling.start();
  says({ type: "call", now: "listening" }, { type: "status", now: "listening", say: "" }, { type: "call", now: "speaking" }, { type: "status", now: "answering", say: "" });
  const before = Speaker.all.length;
  sound("call1", "Of the second talk.");
  tick(100);
  assert.equal(Speaker.all.length, before + 1, "not taken for a turn of the talk before");
  assert.ok(speaker().heard);
});
