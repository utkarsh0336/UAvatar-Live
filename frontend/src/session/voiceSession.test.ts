import assert from "node:assert/strict";
import { beforeEach, mock, test } from "node:test";
import type { Cue } from "./cues.ts";
import type { SessionEvent } from "./types.ts";
import { FPS, LOST_S, NO_PICTURE_S } from "./lips.ts";
import { FRAME_MAGIC } from "./liveAvatar.ts";
import { SOUND_STOPPED, VoiceSession } from "./voiceSession.ts";

/** The parts of a browser that a call touches. No microphone, no sound, no network. */
let line: Line, sound: Sound, ear: { port: { onmessage?: (e: { data: ArrayBuffer }) => void } }, sent: Record<string, unknown>[] = [], heard: unknown[] = [];
class Line {
  static OPEN = 1;
  readyState = 0;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor() { line = this; }
  send(x: string) { if (typeof x === "string") sent.push(JSON.parse(x)); }
  close() { this.readyState = 3; }
  opens() { this.readyState = 1; this.onopen!(); }
  says(m: object) { this.onmessage!({ data: JSON.stringify(m) }); }
}
class Sound extends EventTarget {
  state = "running";
  currentTime = 0;
  destination = {};
  asked = 0;
  refuses = false;
  played: { at: number; on: boolean; over: boolean; buffer: { duration: number; pcm: Float32Array } | null; onended: (() => void) | null }[] = [];
  audioWorklet = { addModule: async () => undefined };
  constructor() { super(); sound = this; }
  async resume() {
    this.asked++;
    if (this.refuses) throw new Error("a call");
    if (this.state !== "running") this.goes("running");
  }
  async close() { this.state = "closed"; }
  goes(state: string) { this.state = state; this.dispatchEvent(new Event("statechange")); }
  createMediaStreamSource(s: { tracks: unknown[] }) { heard.push(s.tracks[0]); return { connect() {}, disconnect() {} }; }
  createBuffer(_: number, n: number, rate: number) { const pcm = new Float32Array(n); return { duration: n / rate, pcm, getChannelData: () => pcm }; }
  createBufferSource() {
    const p: (typeof this.played)[0] & Record<string, unknown> = { at: 0, on: true, over: false, buffer: null, onended: null, connect() {}, disconnect() {}, start: (at: number) => { p.at = at; }, stop: () => { p.on = false; } };
    this.played.push(p);
    return p;
  }
  /** The clock goes to this moment; what was heard to its end says so. */
  goes_to(now: number) {
    this.currentTime = now;
    for (const p of this.played) if (p.on && !p.over && p.at + p.buffer!.duration <= now + 1e-9) { p.over = true; p.onended?.(); }
  }
}
const page = new EventTarget() as EventTarget & Record<string, unknown>;
page.createElement = () => ({ dataset: {}, setAttribute() {}, getContext: () => null });
Object.assign(globalThis, {
  document: page, WebSocket: Line, AudioContext: Sound,
  AudioWorkletNode: class { port = {}; constructor() { ear = this; } disconnect() {} },
  MediaStream: class { tracks: unknown[]; constructor(tracks: unknown[]) { this.tracks = tracks; } },
  requestAnimationFrame: () => 1, cancelAnimationFrame: () => undefined, createImageBitmap: async () => ({ width: 8, height: 8, close() {} }),
});
const track = (name = "one") => ({ name, enabled: true, readyState: "live" }) as unknown as MediaStreamTrack;
const settled = () => new Promise((r) => setImmediate(r));

let events: SessionEvent[] = [], call: VoiceSession;
async function start(mode: "live" | "voice" = "live") {
  call = new VoiceSession("ws://made.up/ws", mode);
  call.subscribe((e) => events.push(e));
  call.connect({ avatarId: "eitan", avatarName: "Jarvis", microphone: track() });
  await settled();
}
const notices = () => events.flatMap((e) => (e.type === "notice" ? [e.text] : []));
beforeEach(() => { sent = []; heard = []; events = []; });

test("voice only, chosen before the line is open: the call begins as a voice call, and no video is prepared", async () => {
  await start();
  call.voiceOnly();
  assert.deepEqual(events.at(-1), { type: "live-status", state: "voice", message: "" }); // the page stops waiting for the video at once
  line.opens();
  assert.deepEqual(sent.map((m) => [m.type, m.mode]), [["hello", "voice"]]);
  assert.deepEqual(notices(), []);
  call.end();
});

test("voice only, chosen while the video is prepared: the server hears it; a video call without that choice stays one", async () => {
  await start();
  line.opens();
  call.voiceOnly();
  assert.deepEqual(sent.map((m) => m.type), ["hello", "live_voice_only"]);
  assert.equal(sent[0].mode, "live");
  call.end();
});

test("the sound is stopped for a moment: it is asked back, and nobody reads a line", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "setInterval"] });
  await start();
  const asked = sound.asked;
  sound.goes("interrupted"); // the made-up page gives it back at once
  await settled();
  assert.ok(sound.asked > asked);
  assert.equal(sound.state, "running");
  t.mock.timers.tick(5000);
  assert.deepEqual(notices(), []);
  call.end();
});

test("a phone call stops the sound: a line says so until it is back, and it is asked for again with the next look or touch", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "setInterval"] });
  await start();
  sound.refuses = true;
  sound.goes("interrupted");
  await settled();
  assert.deepEqual(notices(), []);
  t.mock.timers.tick(1600);
  assert.deepEqual(events.filter((e) => e.type === "notice"), [{ type: "notice", text: SOUND_STOPPED, stays: true }]);
  let asked = sound.asked;
  page.dispatchEvent(new Event("visibilitychange"));
  assert.equal(sound.asked, ++asked);
  sound.refuses = false;
  page.dispatchEvent(new Event("pointerup"));
  await settled();
  assert.equal(sound.state, "running");
  assert.deepEqual(notices(), [SOUND_STOPPED, ""]);
  call.end();
  asked = sound.asked;
  sound.goes("suspended");
  page.dispatchEvent(new Event("pointerup"));
  assert.equal(sound.asked, asked, "after the end nobody asks for sound");
});

test("another microphone in the same call", async () => {
  await start();
  line.opens();
  assert.equal(call.setMicrophone(track("two")), true);
  assert.deepEqual(heard.map((x) => (x as { name: string }).name), ["one", "two"]);
  call.end();
  assert.equal(call.setMicrophone(track("three")), false);
});

/** The microphone: `seconds` of a buzz like a voice, or of nothing. */
function mic(seconds: number, voice: boolean) {
  for (let i = 0; i < seconds * 50; i++) {
    sound.currentTime += 0.02;
    ear.port.onmessage!({ data: Int16Array.from({ length: 320 }, (_, k) => (voice ? 2500 * ((((i * 320 + k) % 128) / 128) * 2 - 1) : 0)).buffer });
  }
}

test("what the face reacts to: the caller speaks and stops; while the avatar is heard only the server's word counts; a muted microphone gives nothing", async () => {
  await start("voice");
  line.opens();
  const cues: Cue[] = [], kinds = () => cues.splice(0).map((c) => c.type).filter((x) => x !== "loud");
  call.cues.on((c) => cues.push(c));
  mic(0.5, false), mic(1.2, true), mic(0.5, false);
  assert.deepEqual(kinds(), ["speech", "pause"]);
  line.says({ type: "vad", event: "speech_start" }); // the server says it a little later
  line.says({ type: "mood", mood: "serious", turn_id: 6 });
  line.says({ type: "mood", mood: "furious", turn_id: 6 });
  assert.deepEqual(cues.splice(0), [{ type: "mood", mood: "serious" }]);
  line.says({ type: "mood", mood: "serious", turn_id: 6, keeps: true });
  assert.deepEqual(cues.splice(0), [{ type: "mood", mood: "serious", keeps: true }]);
  mic(1.5, false);
  line.says({ type: "vad", event: "speech_start" }); // somebody whispers
  assert.deepEqual(kinds(), ["speech"]);
  mic(1, true);
  line.says({ type: "vad", event: "speech_start" });
  assert.deepEqual(kinds(), ["speech"], "said once");
  mic(0.5, false);
  kinds();
  line.onmessage!({ data: piece(1, 2) });
  mic(1.5, true); // his own voice from the loudspeaker
  assert.deepEqual(kinds(), []);
  line.says({ type: "vad", event: "speech_start" });
  assert.deepEqual(kinds(), ["speech"]);
  line.says({ type: "interrupt", turn_id: 7 });
  mic(0.2, true); // the room still sounds of him
  assert.deepEqual(kinds(), []);
  mic(1.2, true), mic(0.4, false);
  assert.deepEqual(kinds(), ["speech", "pause"]);
  call.setMicrophoneEnabled(false);
  mic(1.2, true), mic(0.4, false);
  line.says({ type: "vad", event: "speech_start" });
  assert.deepEqual(kinds(), []);
  call.end();
});

test("his words come with his voice; an answer that is dropped before it is heard shows none, and leaves alone what stands there", async () => {
  await start("voice");
  line.opens();
  const captions = () => events.splice(0).flatMap((e) => (e.type === "caption" ? [`${e.speaker}: ${e.text}`] : []));
  line.says({ type: "caption", speaker: "user", text: "Hello", final: true, turn_id: 6 });
  line.says({ type: "caption", speaker: "avatar", text: "Good", final: false, turn_id: 6 });
  assert.deepEqual(captions(), ["user: Hello"]);
  line.says({ type: "interrupt", turn_id: 6 });
  assert.deepEqual(captions(), []);
  line.says({ type: "caption", speaker: "avatar", text: "Good", final: false, turn_id: 7 });
  line.says({ type: "caption", speaker: "avatar", text: "Good morning.", final: false, turn_id: 7 });
  line.onmessage!({ data: piece(1, 1) });
  line.says({ type: "caption", speaker: "avatar", text: "Good morning. How are you?", final: true, turn_id: 7 });
  assert.deepEqual(captions(), ["avatar: Good morning.", "avatar: Good morning. How are you?"]);
  sound.currentTime = 0.2;
  line.says({ type: "interrupt", turn_id: 7 }); // cut off before it was really heard
  assert.deepEqual(captions(), ["avatar: "]);
  line.says({ type: "caption", speaker: "avatar", text: "No voice today.", final: true, turn_id: 8 });
  line.says({ type: "turn_audio_done", turn_id: 8, chunks: 0 });
  assert.deepEqual(captions(), ["avatar: No voice today."]);
  call.end();
});

test("the end of a call: the sentence that sounds is finished, and those after it have neither voice nor lips", async () => {
  await start();
  line.opens();
  line.says({ type: "avatar", live: true });
  const silent = mock.method(call.live!, "silent"), sounds = mock.method(call.live!, "sounds");
  for (const [seq, s] of [[1, 1], [1, 1], [2, 3]]) line.onmessage!({ data: piece(seq, s) });
  await pictures(0, 5 * FPS);
  assert.deepEqual(sounds.mock.calls.map((c) => c.arguments[3]).slice(0, 3), [true, false, false]);
  sound.currentTime = 0.5;
  line.says({ type: "finish", turn_id: 7 });
  const stay = sound.played.filter((p) => p.on);
  assert.equal(Math.round(stay.reduce((s, p) => s + p.buffer!.duration, 0) * 1000), 2000);
  assert.deepEqual(silent.mock.calls[0].arguments, [7, sound.played[stay.length].at]);
  call.end();
});

/** Sound of answer 7: every sample has its own number, so that each one is found again. */
let numbered = 0;
function piece(seq: number, seconds: number, quiet: number[] = []): ArrayBuffer {
  const b = new ArrayBuffer(8 + seconds * 48000), v = new DataView(b), pcm = new Int16Array(b, 8);
  v.setUint32(0, 7, true);
  v.setUint32(4, seq, true);
  for (let i = 0; i < pcm.length; i++) pcm[i] = 1000 + (numbered++ % 30000);
  for (const at of quiet) pcm.fill(1, (at - 0.03) * 24000, (at + 0.03) * 24000);
  return b;
}
async function pictures(from: number, to: number) {
  for (let k = from; k < to; k++) {
    const b = new ArrayBuffer(24), v = new DataView(b);
    v.setUint32(0, FRAME_MAGIC, true);
    v.setUint8(4, 1);
    v.setUint32(5, 7, true);
    v.setUint32(9, k, true);
    line.onmessage!({ data: b });
  }
  await settled();
}
/** An answer in a live call. `sounds`: [comes at, piece]; `when(k)`: picture k comes. -> what was heard, and whether the voice was ever further than its pictures. */
async function answer(t: { mock: typeof mock }, sounds: [number, ArrayBuffer][], when: (k: number) => number, until: number, also: (now: number) => void = () => undefined) {
  t.mock.timers.enable({ apis: ["setInterval"] });
  await start();
  line.opens();
  line.says({ type: "avatar", live: true });
  const total = sounds.reduce((s, [, b]) => s + (b.byteLength - 8) / 48000, 0), seen: { now: number; voice: number; there: number }[] = [];
  let k = 0, i = 0, done = false;
  for (let step = 0; step * 0.02 <= until; step++) {
    const now = step * 0.02;
    sound.goes_to(now);
    while (i < sounds.length && sounds[i][0] <= now) line.onmessage!({ data: sounds[i++][1] });
    if (i === sounds.length && !done) line.says({ type: "turn_audio_done", turn_id: 7 }), (done = true);
    const from = k;
    while (k < Math.ceil(total * FPS) && when(k) <= now) k++;
    if (k > from) await pictures(from, k);
    also(now);
    t.mock.timers.tick(20);
    seen.push({ now, voice: sound.played.reduce((s, p) => s + (p.on ? Math.min(Math.max(0, now - p.at), p.buffer!.duration) : 0), 0), there: k / FPS });
  }
  const played = sound.played.filter((p) => p.on), stats = sent.find((m) => m.type === "avatar_stats") as { released_by: string } | undefined;
  const whole = Float32Array.from(sounds.flatMap(([, b]) => [...new Int16Array(b, 8)].map((x) => x / 32768))), heard = Float32Array.from(played.flatMap((p) => [...p.buffer!.pcm]));
  return {
    played, stats, total, begins: played[0]?.at, ended: seen.find((s) => s.voice >= total - 0.001)?.now, further: Math.max(...seen.map((s) => s.voice - s.there)),
    complete: heard.length === whole.length && heard.every((x, n) => x === whole[n]), stops: played.slice(1).map((p, n) => p.at - played[n].at - played[n].buffer!.duration).filter((s) => s > 0.006),
    over: sent.some((m) => m.type === "playback" && m.event === "ended"),
  };
}
/** As the face server sends: 28 at once, a batch in 1.01 s. */
const from = (start: number, more: number[] = []) => (k: number) => start + 1.01 * Math.floor(k / 28) + (more[Math.floor(k / 28)] ?? 0);

test("a slow line: the voice waits for the face and never speaks without it (the call of 30 December 2026, 8:50)", async (t) => {
  const a = await answer(t, [[0, piece(1, 5.16)]], from(3.5), 12);
  assert.ok(a.begins >= 3.5 && a.begins < 3.6, String(a.begins));
  assert.ok(a.further <= 0.001, `${a.further} s further than the pictures`);
  assert.deepEqual([a.complete, a.stops, a.over, a.stats?.released_by], [true, [], true, "frame"]);
  assert.ok(a.ended! < 3.5 + 5.16 + 0.1, String(a.ended));
  call.end();
});

test("the line stops in the middle: both stop at the quietest moment, and go on with the next pictures; nothing is lost or said twice", async (t) => {
  const a = await answer(t, [[0, piece(1, 5, [1.06])]], from(1.4, [0, 1.6, 1.6, 1.6, 1.6]), 14);
  assert.ok(a.further <= 0.001, `${a.further}`);
  assert.deepEqual([a.complete, a.over, a.stops.length], [true, true, 1]);
  const before = a.played.filter((p) => p.at < 3).reduce((s, p) => s + p.buffer!.duration, 0);
  assert.ok(Math.abs(before - 1.06) < 0.03, String(before));
  assert.ok(a.stops[0] > 1.5 && a.stops[0] < 2, String(a.stops[0]));
  call.end();
});

test("pictures that come one by one, just in time: no cut into small parts, no stop that nobody needs", async (t) => {
  const a = await answer(t, [[0, piece(1, 4)], [1, piece(2, 2)]], (k) => 0.5 + k / 27, 9);
  assert.deepEqual([a.complete, a.stops, a.over], [true, [], true]);
  assert.ok(a.further <= 0.001 && a.played.length <= 30, `${a.further}, ${a.played.length} parts`);
  call.end();
});

test("a short answer does not wait for more pictures than it has", async (t) => {
  const a = await answer(t, [[0, piece(1, 0.3)]], from(1.2), 3);
  assert.deepEqual([a.complete, a.over], [true, true]);
  assert.ok(a.begins < 1.25, String(a.begins));
  call.end();
});

test("no picture at all, or none any more: after a while the voice speaks alone, to its end", async (t) => {
  const a = await answer(t, [[0, piece(1, 3)], [1, piece(2, 1)]], () => Infinity, NO_PICTURE_S + 6);
  assert.deepEqual([a.complete, a.over, a.stats?.released_by], [true, true, "timeout"]);
  assert.ok(a.begins >= NO_PICTURE_S && a.begins < NO_PICTURE_S + 0.3, String(a.begins));
  call.end();
  t.mock.timers.reset();
  sent = [];
  const b = await answer(t, [[0, piece(1, 5)]], (k) => (k < 28 ? 1 : Infinity), LOST_S + 9);
  assert.deepEqual([b.complete, b.over, b.stops.length], [true, true, 1]);
  assert.ok(b.stops[0] > LOST_S - 0.4 && b.stops[0] < LOST_S + 0.4, String(b.stops[0]));
  call.end();
});

test("the second sentence comes long after the first: its pictures are waited for as well", async (t) => {
  const a = await answer(t, [[0, piece(1, 1)], [LOST_S + 4, piece(2, 2)]], (k) => (k < 25 ? 1 : LOST_S + 5.5), LOST_S + 12);
  assert.ok(a.further <= 0.001, `${a.further}`);
  assert.deepEqual([a.complete, a.over], [true, true]);
  call.end();
});

test("the caller speaks, or the time is over, while the rest of an answer waits: nothing of it is said later", async (t) => {
  let told = false;
  const a = await answer(t, [[0, piece(1, 5)]], (k) => (k < 28 ? 1 : 4), 8, (now) => {
    if (now >= 3 && !told) line.says({ type: "interrupt", turn_id: 7 }), (told = true);
  });
  assert.equal(a.played.filter((p) => p.at >= 3).length, 0);
  call.end();
  t.mock.timers.reset();
  sent = [], told = false;
  const b = await answer(t, [[0, piece(1, 2)], [0, piece(2, 3)]], (k) => (k < 28 ? 1 : 4), 9, (now) => {
    if (now >= 3 && !told) line.says({ type: "finish", turn_id: 7 }), (told = true);
  });
  assert.equal(Math.round(b.played.reduce((s, p) => s + p.buffer!.duration, 0) * 1000), 2000, "the sentence that sounds, to its end");
  assert.ok(b.over);
  call.end();
});

test("the video is lost while an answer waits: the voice goes on at once", async (t) => {
  let told = false;
  const a = await answer(t, [[0, piece(1, 3)]], () => Infinity, 7, (now) => {
    if (now >= 2 && !told) line.says({ type: "avatar", live: false }), (told = true);
  });
  assert.deepEqual([a.complete, a.over], [true, true]);
  assert.ok(a.begins >= 2 && a.begins < 2.1, String(a.begins));
  call.end();
});

test("the next sentence is still being thought of, and the face server waits for it: this one is said to its end", async (t) => {
  const sent1 = 5.16, drawn = Math.floor((129 + 2) / 28) * 28; // of 129 pictures it can draw 112 before more sound comes
  const a = await answer(t, [[0, piece(1, sent1)], [9, piece(2, 2)]], (k) => (k < drawn ? 1 + 1.01 * Math.floor(k / 28) : 10.3 + 1.01 * Math.floor((k - drawn) / 28)), 16);
  assert.deepEqual([a.complete, a.over], [true, true]);
  assert.ok(a.stops[0] < 0.6, String(a.stops[0]));
  assert.ok(a.stops.length === 2, String(a.stops));
  call.end();
  t.mock.timers.reset();
  sent = [];
  const b = await answer(t, [[0, piece(1, 0.6)], [6, piece(2, 2)]], (k) => (k < 28 ? 7.3 : 8.3), 12);
  assert.ok(b.begins > 1.4 && b.begins < 1.8, String(b.begins));
  assert.deepEqual([b.complete, b.over], [true, true]);
  call.end();
});

/** The server offers reactions in its first message (docs/REACTIONS.md, UAV_REACTIONS=1). */
const READY = { type: "ready", reactions: { v: 1, session_id: "s1" } };
const reaction = (more: object = {}) => ({ type: "reaction", v: 1, session_id: "s1", turn_id: 7, clause_id: 0, phase: "listening", reaction: "nod", emotion: "neutral", intensity: 0.4, attack_ms: 230, hold_ms: 50, release_ms: 340,
  clock: "input", offset_samples: 3200, sample_rate: 16000, expires_ms: 1000, confidence: 0.7, source: "words", ...more });

test("reactions: a server that offers none hears nothing new, and nothing that it says of them is shown", async () => {
  const given: Cue[] = [];
  for (const first of [{ type: "ready" }, { type: "ready", reactions: { v: 2, session_id: "s1" } }, { type: "ready", reactions: true }]) {
    await start("voice");
    call.cues.on((c) => given.push(c));
    line.opens();
    line.says(first);
    line.says(reaction({ offset_samples: 0 }));
    call.end();
  }
  assert.deepEqual(given, []);
  assert.deepEqual([...new Set(sent.map((m) => m.type))], ["hello", "bye"]);
  assert.deepEqual(Object.keys(sent[0]), ["type", "sampleRate", "mode", "avatar"], "the first message is the one of today");
});

test("reactions: the page says once that it can show them, and counts the caller's sound from the first sample on", async () => {
  await start("voice");
  const given: Cue[] = [];
  call.cues.on((c) => c.type !== "loud" && given.push(c));
  line.opens();
  const hears = (n: number) => { for (let i = 0; i < n; i++) (sound.currentTime += 0.02), ear.port.onmessage!({ data: new Int16Array(320).buffer }); };
  hears(5); // before the server's first message is here
  line.says(READY);
  line.says(READY);
  assert.deepEqual(sent.filter((m) => m.type === "reactions"), [{ type: "reactions", v: 1 }]);
  assert.ok(call.cues.reacts, "also for a face that comes later");
  line.says(reaction()); // at 0.2 s
  hears(4);
  assert.deepEqual(given.map((c) => c.type), ["reacts"]);
  hears(2);
  await new Promise((r) => setTimeout(r, 40));
  assert.deepEqual(given.map((c) => c.type), ["reacts", "reaction"]);
  call.end();
});

test("reactions: one of an answer is shown when its sample is heard, and an interruption takes the rest along", async () => {
  await start("voice");
  const given: Cue[] = [];
  call.cues.on((c) => given.push(c));
  line.opens();
  line.says(READY);
  const one = (at: number, what: string) => line.says(reaction({ clock: "output", phase: "speaking", sample_rate: 24000, offset_samples: at * 24000, reaction: what, emotion: "glad" }));
  one(0.5, "warm_smile"), one(1.5, "nod");
  const wait = async (t: number) => (sound.goes_to(t), await new Promise((r) => setTimeout(r, 40)));
  await wait(3);
  line.onmessage!({ data: piece(1, 1) });
  line.onmessage!({ data: piece(1, 2) });
  const shown = () => given.flatMap((c) => (c.type === "reaction" ? [c.what.reaction] : []));
  await wait(3.4);
  assert.deepEqual(shown(), []);
  await wait(3.6);
  assert.deepEqual(shown(), ["warm_smile"]);
  line.says({ type: "interrupt", turn_id: 7 });
  one(1.6, "slow_lids");
  await wait(4.7);
  assert.deepEqual([shown(), given.at(-1)], [["warm_smile"], { type: "cut", turn: 7 }]);
  call.end();
});
