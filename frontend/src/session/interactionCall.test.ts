import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import type { Cue } from "./cues.ts";

/**
 * A whole call in a made-up browser: what goes over the line and what is done with the sound. Without the offer of the server it is the same to the last byte as before there was one
 * (the sums below were made with the session of commit 10bf1009); with it he becomes softer, stops and listens.
 */
type World = ReturnType<typeof world>;
function world() {
  const w = { now: 0, log: [] as string[], sent: [] as Record<string, unknown>[], bytes: 0, socket: null as never as { onopen(): void; onmessage(e: { data: unknown }): void; onclose: unknown }, mic: null as never as (pcm: Int16Array) => void, gains: [] as { list: [string, number, number, number?][] }[], plays: [] as { at: number; s: number; stop?: number; cut?: boolean }[] };
  const ctx = {
    get currentTime() { return w.now; }, state: "running", outputLatency: 0.02, baseLatency: 0.01, sampleRate: 48000, destination: { name: "out" },
    resume: async () => undefined, close: async () => undefined, addEventListener() {}, removeEventListener() {}, audioWorklet: { addModule: async () => undefined },
    createMediaStreamSource: () => ({ connect() {}, disconnect() {} }),
    createBuffer: (_: number, n: number, rate: number) => ({ duration: n / rate, n, getChannelData: () => new Float32Array(n) }),
    createGain() {
      const list: [string, number, number, number?][] = [], node = { name: "gain", list, connect: (to: unknown) => to, disconnect() {}, gain: { setTargetAtTime: (...a: [number, number, number]) => list.push(["to", ...a]), cancelScheduledValues: (at: number) => list.push(["cancel", 0, at]) } };
      w.gains.push(node);
      return node;
    },
    createBufferSource() {
      const play: World["plays"][number] = { at: 0, s: 0 }, node = {
        buffer: null as { duration: number; n: number } | null, onended: null as (() => void) | null,
        connect: (to: { name: string }) => (w.log.push(`sound to ${to.name}`), to), disconnect: () => (play.cut = true, void w.log.push("disconnect")),
        start: (at: number, from = 0) => (play.at = at, play.from = from, play.s = node.buffer!.duration - from, w.plays.push(play), void w.log.push(`start ${at.toFixed(4)} ${node.buffer!.n}`), void ends.push([at + play.s, () => play.stop === undefined && node.onended?.()])),
        stop: (at?: number) => (play.stop = at ?? w.now, void w.log.push(`stop ${at === undefined ? "now" : at.toFixed(4)}`)),
      };
      return node;
    },
  };
  const ends: [number, () => void][] = [], g = globalThis as Record<string, unknown>;
  g.AudioContext = function () { return ctx; };
  g.AudioWorkletNode = function () { return { port: { set onmessage(f: (e: { data: ArrayBuffer }) => void) { w.mic = (pcm) => f({ data: pcm.slice().buffer as ArrayBuffer }); } }, disconnect() {} }; };
  g.MediaStream = function () { return {}; };
  g.WebSocket = Object.assign(function () {
    return (w.socket = { send: (x: unknown) => (typeof x === "string" ? (w.log.push(x.replace(/"stop_ms":[\d.e-]+/, '"stop_ms":0')), w.sent.push(JSON.parse(x))) : ((w.bytes += (x as ArrayBuffer).byteLength), w.log.push(`sound ${(x as ArrayBuffer).byteLength}`))), close() {}, readyState: 1 } as never);
  }, { OPEN: 1 });
  g.location = { protocol: "http:", host: "here", hostname: "here" };
  const tick = (s: number) => {
    w.now = Math.round((w.now + s) * 1e6) / 1e6;
    for (const e of ends.splice(0)) (e[0] <= w.now ? e[1]() : ends.push(e));
  };
  return Object.assign(w, { tick });
}
const RATE = 16000;
let seed = 11;
const dice = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x3fffffff) - 1;
/** A second of a made-up voice (a buzz in words) or of the quiet room, 20 ms at a time into the microphone. */
function speaks(w: World, seconds: number, loud: number) {
  for (let k = 0; k < Math.round(seconds * 50); k++) {
    w.tick(0.02);
    w.mic(Int16Array.from({ length: 320 }, (_, i) => {
      const t = (k * 320 + i) / RATE, into = (t % 0.36) / 0.3;
      let v = 12 * dice();
      if (loud && into < 1) for (let h = 1; h < 24; h++) v += loud * 5000 * Math.sin(Math.PI * into) ** 0.4 * (1 / (1 + ((h * 130 - 550) / 200) ** 2) + 0.05) * Math.sin(2 * Math.PI * h * 130 * t);
      return Math.max(-32768, Math.min(32767, v));
    }));
  }
}
const says = (turn: number, seconds: number) => {
  const b = new ArrayBuffer(8 + 2 * Math.round(24000 * seconds)), v = new DataView(b), x = new Int16Array(b, 8);
  v.setUint32(0, turn, true), v.setUint32(4, 0, true);
  for (let i = 0; i < x.length; i++) x[i] = 3000 * Math.sin((2 * Math.PI * 110 * i) / 24000) * (0.6 + 0.4 * Math.sin(i / 2000));
  return b;
};
async function begin(offer?: object, ready: object = {}) {
  seed = 11;
  const w = world(), { VoiceSession } = await import("./voiceSession.ts"), cues: Cue[] = [], captions: string[] = [];
  const real = globalThis.document;
  const s = new VoiceSession("ws://here/ws");
  (globalThis as Record<string, unknown>).document = { addEventListener() {}, removeEventListener() {} };
  s.cues.on((c) => cues.push(c));
  s.subscribe((e) => e.type === "caption" && captions.push(`${e.speaker}: ${e.text}${e.lang ? ` (${e.lang}${e.written ? ", written" : ""})` : ""}`));
  s.connect({ avatarId: "a", avatarName: "A", microphone: { enabled: true, readyState: "live" } } as never);
  for (let i = 0; i < 20; i++) await null;
  await new Promise((r) => setTimeout(r, 5));
  w.socket.onopen();
  const tell = (m: object) => w.socket.onmessage({ data: JSON.stringify(m) });
  tell({ type: "ready", ...ready, ...(offer && { interaction: { v: 2, session_id: "s", ...offer } }) });
  return { w, s, cues, captions, tell, sound: (b: ArrayBuffer) => w.socket.onmessage({ data: b }), done: () => (s.end(), ((globalThis as Record<string, unknown>).document = real)) };
}
const ALL = { parts: ["listen", "stop", "pause", "languages", "manner"] };
const line = (n: number, clause_id: number, more: object = {}) => ({ type: "reaction", v: 1, session_id: "s", turn_id: 5, clause_id, phase: "listening", reaction: "warm_smile", emotion: "glad", intensity: 0.5, attack_ms: 300, hold_ms: 2000, release_ms: 900, clock: "input", offset_samples: 0, sample_rate: RATE, expires_ms: 1500, confidence: 0.8, source: "words", line: n, rev: 1, stable: 0, ...more });

/** The same call for both: he speaks, she asks, he answers, is interrupted, is muted, answers again and ends. */
async function story(ready: object = {}) {
  const c = await begin(undefined, ready), { w, s, tell, sound } = c;
  speaks(w, 1.5, 0);
  speaks(w, 2, 1);
  tell({ type: "hearing", session_id: "s", line: 1, state: "begins", at: 24000 });
  tell(line(1, 0, { offset_samples: Math.round(w.now * RATE), line: undefined, rev: undefined, stable: undefined })); // as a server without the offer sends it
  speaks(w, 0.8, 0);
  tell({ type: "caption", speaker: "user", text: "a question", final: true, turn_id: 1 });
  tell({ type: "caption", speaker: "avatar", text: "an answer", final: false, turn_id: 1 });
  sound(says(1, 1)), sound(says(1, 2));
  speaks(w, 1, 0);
  speaks(w, 0.5, 1);
  tell({ type: "soft" }), tell({ type: "loud", turn_id: 1 }), tell({ type: "hm", line: 1, at: 0, until: 9e9, sound: "a" });
  tell({ type: "interrupt", turn_id: 1 });
  speaks(w, 1, 1);
  s.setMicrophoneEnabled(false), speaks(w, 0.2, 1), s.setMicrophoneEnabled(true);
  sound(says(2, 0.6)), tell({ type: "turn_audio_done", turn_id: 2, chunks: 1 });
  speaks(w, 1.2, 0);
  tell({ type: "reaction_off", session_id: "s", line: 1, from_clause: 0 });
  c.done();
  return c;
}

/** Messages and steps with the sound, cues of the face, subtitles, and how many nodes for loudness were made. */
const BEFORE: [string, object, unknown[]][] = [
  ["as the live site is today", {}, [416, "1b462bb91f6b5b07", 15, "c27ec07657afa935", "d86af27b61b29a18", 0]],
  ["with the older reactions", { reactions: { v: 1, session_id: "s" } }, [417, "60a501595051f8ae", 18, "42fa434b94122ce4", "d86af27b61b29a18", 0]],
];
for (const [name, ready, sums] of BEFORE) test(`without the offer, ${name}: every message, every piece of sound and every step with it as before`, async () => {
  const { w, cues, captions } = await story(ready);
  const sum = (x: unknown) => createHash("sha1").update(JSON.stringify(x)).digest("hex").slice(0, 16);
  assert.equal(cues.some((c) => c.type === "reaction"), "reactions" in ready);
  assert.deepEqual([w.log.length, sum(w.log), cues.length, sum(cues), sum(captions), w.gains.length], sums);
});

test("with it: the page says what it can, and listens", async () => {
  const c = await begin(ALL), { w, cues, tell } = c, now = () => ({ offset_samples: Math.round(w.now * RATE) });
  assert.deepEqual(w.sent.at(-1), { type: "interaction", v: 2, session_id: "s", parts: ALL.parts });
  speaks(w, 1.5, 0);
  speaks(w, 0.1, 1);
  assert.deepEqual(cues.map((x) => x.type).filter((x) => x !== "speech"), ["reacts", "listens", "onset"]);
  tell({ type: "hearing", session_id: "s", line: 1, state: "begins", at: 24000 });
  tell(line(1, 0, now()));
  tell({ type: "reaction_off", session_id: "s", line: 1, from_clause: 0 });
  tell({ type: "reaction_off", session_id: "another", line: 1, from_clause: 0 });
  tell(line(1, 1, { reaction: "focused", ...now() }));
  tell({ type: "hearing", session_id: "s", line: 2, state: "begins", at: 24000 });
  tell(line(1, 2, { reaction: "nod", ...now() }));
  assert.deepEqual(cues.filter((x) => x.type === "reaction" || x.type === "off").map((x) => (x.type === "reaction" ? x.what.reaction : "off")), ["warm_smile", "off", "focused"]);
  tell({ type: "hearing", session_id: "s", line: 2, state: "dropped", at: 24000 });
  assert.equal(cues.at(-1)!.type, "over");
  c.done();
});

test("with it: a voice over his: softer at once, back when it was nothing; interrupted: silent in 45 ms, words gone, and he listens", async () => {
  const c = await begin(ALL), { w, cues, captions, tell, sound } = c;
  speaks(w, 1, 0);
  tell({ type: "caption", speaker: "avatar", text: "an answer", final: false, turn_id: 1 });
  sound(says(1, 3)), sound(says(1, 3));
  speaks(w, 1.5, 0);
  assert.equal(w.sent.filter((m) => m.type === "soft").length, 0, "the quiet room is no voice");
  const at = w.now;
  speaks(w, 0.1, 1);
  const [soft] = w.sent.filter((m) => m.type === "soft"), gain = w.gains[0].list;
  assert.ok(soft && soft.turn_id === 1 && Math.abs((soft.at as number) - 2.5 * RATE) < 0.02 * RATE, JSON.stringify(soft));
  assert.ok(gain[1][1] === 0.2 && gain[1][2] - at <= 0.06, JSON.stringify(gain));
  tell({ type: "loud", turn_id: 1 });
  assert.deepEqual(gain.at(-1)!.slice(0, 2), ["to", 1]);
  tell({ type: "interrupt", turn_id: 1 });
  const sounding = w.plays[0], later = w.plays[1];
  assert.ok(Math.abs(sounding.stop! - w.now - 0.045) < 1e-9 && !sounding.cut, "what sounds fades");
  assert.ok(later.cut, "what waits is gone");
  assert.deepEqual(gain.at(-1)!.slice(0, 2), ["to", 0]);
  assert.equal(captions.at(-1), "avatar: ");
  assert.ok(cues.some((x) => x.type === "stopped"));
  sound(says(1, 1)); // on its way when he was stopped
  assert.equal(w.plays.length, 2);
  sound(says(2, 1));
  assert.deepEqual([w.plays.length, w.gains.length, w.gains[1].list.length], [3, 2, 0], "the next answer has a loudness of its own");
  c.done();
});

test("hush: silent at the word of the server, and he goes on with the same sample; what comes meanwhile waits, and nothing is said twice", async () => {
  const c = await begin({ parts: [...ALL.parts, "hush"] }), { w, tell, sound } = c;
  assert.deepEqual(w.sent.find((m) => m.type === "interaction")!.parts, [...ALL.parts, "hush"]);
  speaks(w, 1, 0);
  sound(says(1, 2)), sound(says(1, 1));
  const began = w.plays[0].at;
  speaks(w, 0.5, 0);
  tell({ type: "hush", turn_id: 1 });
  const at = w.now, gain = w.gains[0].list;
  assert.deepEqual(gain.at(-1)!.slice(0, 2), ["to", 0]);
  assert.ok(Math.abs(w.plays[0].stop! - at - 0.045) < 1e-9 && w.plays[1].cut, "what sounds fades, what waits is kept back");
  tell({ type: "hush", turn_id: 1 }); // once is enough
  sound(says(1, 1)), tell({ type: "turn_audio_done", turn_id: 1, chunks: 3 }), tell({ type: "state", state: "listening" });
  speaks(w, 0.6, 1);
  assert.equal(w.plays.length, 2, "nothing of it is heard meanwhile");
  assert.ok(!w.sent.some((m) => m.type === "playback" && m.event === "ended"));
  tell({ type: "loud", turn_id: 1 });
  const [first, second, third] = w.plays.slice(2);
  assert.ok(Math.abs(first.from! - (at - began)) < 1e-6, `goes on at ${first.from}, was at ${at - began}`);
  assert.ok(first.at - w.now < 0.011 && Math.abs(second.at - first.at - first.s) < 1e-9 && Math.abs(third.at - second.at - 1) < 1e-9, "one after the other");
  assert.deepEqual([second.from, second.s, third.s], [0, 1, 1]);
  assert.deepEqual(gain.at(-1)!.slice(0, 2), ["to", 1]);
  tell({ type: "loud", turn_id: 1 });
  assert.equal(w.plays.length, 5);
  speaks(w, 4, 0);
  assert.equal(w.sent.filter((m) => m.type === "playback" && m.event === "ended").length, 1);
  c.done();
});

test("hush: interrupted while he is silent, forgotten by the server, and not without the offer", async () => {
  for (const how of ["interrupt", "forgotten", "no offer"]) {
    const c = await begin(how === "no offer" ? ALL : { parts: [...ALL.parts, "hush"], measure: true }), { w, tell, sound } = c;
    speaks(w, 1, 0);
    sound(says(1, 3)), sound(says(1, 9));
    speaks(w, 0.5, 0);
    tell({ type: "hush", turn_id: how === "no offer" ? 1 : 1 }), tell({ type: "hush", turn_id: 2 });
    if (how === "no offer") assert.ok(w.plays[0].stop === undefined);
    else if (how === "interrupt") {
      const n = w.plays.length;
      tell({ type: "interrupt", turn_id: 1 }), tell({ type: "loud", turn_id: 1 }), sound(says(1, 1));
      assert.equal(w.plays.length, n, "nothing of it comes back");
      sound(says(2, 1));
      assert.equal(w.plays.length, n + 1);
    } else {
      speaks(w, 5.2, 0);
      assert.equal(w.plays.length, 4, "he goes on by himself");
    }
    c.done();
  }
});

test("with it: muted, nothing of the line is shown any more; only a server that measures gets times", async () => {
  for (const measure of [false, true]) {
    (globalThis as Record<string, unknown>).requestAnimationFrame = (f: () => void) => setTimeout(f, 1);
    const c = await begin({ ...ALL, measure }), { w, s, cues, tell } = c;
    speaks(w, 1, 0), speaks(w, 1, 1);
    tell({ type: "hearing", session_id: "s", line: 1, state: "begins", at: 16000 });
    s.setMicrophoneEnabled(false);
    assert.equal(cues.at(-1)!.type, "over");
    tell(line(1, 0, { offset_samples: 32000 }));
    assert.ok(!cues.some((x) => x.type === "reaction"));
    c.done();
    assert.equal(w.sent.filter((m) => m.type === "measured").length, measure ? 1 : 0);
  }
});

test("the language of a line, and an answer that nobody can say: it is shown at once; without the part \"languages\" nothing is taken over", async () => {
  for (const parts of [ALL.parts, ["listen", "stop"]]) {
    const c = await begin({ parts }), { w, captions, tell } = c, all = parts === ALL.parts;
    tell({ type: "caption", speaker: "user", text: "שלום", final: true, turn_id: 1, lang: "he", written: true });
    tell({ type: "caption", speaker: "avatar", text: "תשובה", final: true, turn_id: 1, lang: "he", written: true });
    tell({ type: "caption", speaker: "user", text: "ok", final: true, turn_id: 2, lang: "ar" });
    assert.deepEqual(captions, all ? ["user: שלום (he)", "avatar: תשובה (he, written)", "user: ok"] : ["user: שלום", "user: ok"]);
    assert.ok(!w.sent.some((m) => m.type === "playback"), "nobody says it was heard");
    c.done();
  }
});
