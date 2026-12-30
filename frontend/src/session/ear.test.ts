import assert from "node:assert/strict";
import { test } from "node:test";
import type { Cue } from "./cues.ts";
import { Ear, QUIET_S } from "./ear.ts";

// Everything is made up here: a voice is a buzz with formants whose syllables swell and fade, noise comes from a counted dice.
const RATE = 16000;
let seed = 7;
const dice = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x3fffffff) - 1;
const db = (x: number) => 10 ** (x / 20);
const silence = (s: number) => new Float32Array(Math.round(s * RATE));
const louder = (x: Float32Array, rms: number) => {
  const now = Math.sqrt(x.reduce((a, b) => a + b * b, 0) / x.length) || 1;
  return x.map((v) => (v * db(rms)) / now);
};
const join = (...parts: Float32Array[]) => {
  const out = new Float32Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) out.set(p, at), at += p.length;
  return out;
};
const mix = (a: Float32Array, b: Float32Array) => a.map((v, i) => v + (b[i] ?? 0));
/** Words of 0.3 s with these gaps between them. */
function voice(seconds: number, rms: number, gapMs = 60, pitch = 125): Float32Array {
  const out = silence(seconds), word = 0.3, step = word + gapMs / 1000;
  let phase = 0;
  for (let i = 0; i < out.length; i++) {
    const t = i / RATE, into = t % step, f = pitch * (1 + 0.12 * Math.sin(2 * Math.PI * 0.7 * t));
    phase += f / RATE;
    if (into > word) continue;
    const swell = Math.sin((Math.PI * into) / word) ** 0.4;
    for (let h = 1; h * f < 3400; h++) {
      const at = h * f, tone = 1 / (1 + ((at - 550) / 180) ** 2) + 0.5 / (1 + ((at - 1400) / 220) ** 2) + 0.03;
      out[i] += swell * tone * Math.sin(2 * Math.PI * h * phase);
    }
  }
  return louder(out, rms);
}
const hiss = (s: number, rms: number, dull = 0) => {
  const x = silence(s);
  let y = 0;
  for (let i = 0; i < x.length; i++) x[i] = y = dull * y + (1 - dull) * dice();
  return louder(x, rms);
};
/** A key: a click of 8 ms that rings a little, and the softer one when it comes up. */
const keys = (s: number, peak: number) => {
  const x = silence(s);
  for (let at = 0.1; at < s - 0.2; at += 0.13 + 0.05 * Math.abs(dice())) {
    for (const [when, much] of [[at, 1], [at + 0.07, 0.4]]) for (let i = 0; i < 400; i++) x[Math.round(when * RATE) + i] += much * db(peak) * Math.exp(-i / 60) * (0.6 * dice() + 0.4 * Math.sin(i * 0.9));
  }
  return x;
};
function hear(x: Float32Array, ear = new Ear()): (Cue & { t: number })[] {
  const out: (Cue & { t: number })[] = [];
  for (let i = 0; i + 320 <= x.length; i += 320) {
    const pcm = Int16Array.from(x.subarray(i, i + 320), (v) => Math.max(-32768, Math.min(32767, Math.round(v * 32767))));
    for (const c of ear.hear(pcm)) out.push({ ...c, t: (i + 320) / RATE });
  }
  return out;
}
const kinds = (cues: Cue[], ...of: string[]) => cues.filter((c) => of.includes(c.type));
const near = (a: number, b: number, by: number, what: string) => assert.ok(Math.abs(a - b) <= by, `${what}: ${a}, not ${b}`);

test("a phrase at every loudness: one start, one pause a quarter of a second after it", () => {
  for (const rms of [-12, -22, -32, -42]) for (const pitch of [95, 125, 210, 290]) {
    const cues = hear(join(hiss(1, -66), mix(voice(2.1, rms, 60, pitch), hiss(2.1, -66)), hiss(1.5, -66)));
    const [start, pause, ...more] = kinds(cues, "speech", "pause") as ((Cue & { t: number }) | undefined)[];
    assert.ok(start?.type === "speech" && pause?.type === "pause" && !more.length, `${rms} dB, ${pitch} Hz: ${cues.map((c) => c.type)}`);
    assert.ok(start.t - 1 <= 0.16, `heard after ${start.t - 1} s`);
    const end = 1 + 5 * 0.36 + 0.3; // the last word
    near(pause.t, end + QUIET_S, 0.06, `${rms} dB, ${pitch} Hz: the pause`);
    near(pause.spokeS, 2.1, 0.12, "how long he spoke");
  }
});

test("the gaps between words are no pause", () => {
  for (const gap of [60, 120, 180]) assert.equal(kinds(hear(join(silence(0.5), voice(4, -25, gap))), "pause").length, 0, `${gap} ms`);
});

test("a single word: he begins to speak, but nobody nods", () => {
  assert.deepEqual(kinds(hear(join(silence(0.5), voice(0.3, -25), silence(1))), "speech", "pause").map((c) => c.type), ["speech"]);
});

test("after a pause he goes on, and the next pause counts from there", () => {
  const cues = kinds(hear(join(silence(0.5), voice(1.02, -25), silence(0.6), voice(1.74, -25), silence(0.6))), "speech", "pause");
  assert.deepEqual(cues.map((c) => c.type), ["speech", "pause", "speech", "pause"]);
  near((cues[3] as { spokeS: number }).spokeS, 1.74, 0.12, "the second phrase");
});

test("a fan, keys, breath, a rumble and the room sound of the page are no speech", () => {
  const breath = join(...[0, 1, 2, 3].map(() => join(silence(0.8), hiss(0.45, -34, 0.6))));
  const sounds: [string, Float32Array][] = [["fan", hiss(6, -30, 0.9)], ["a fan is switched on", join(silence(1), hiss(6, -28, 0.8))], ["loud white noise", hiss(5, -20)], ["keys", mix(hiss(6, -62), keys(6, -8))], ["breath", breath], ["rumble", hiss(6, -25, 0.995)], ["room sound", hiss(6, -60, 0.95)], ["nothing", silence(4)]];
  for (const [what, x] of sounds) assert.deepEqual(hear(x), [], what);
});

test("beside a fan he is still heard, and his pause too", () => {
  const x = mix(join(silence(3.5), voice(2.1, -24), silence(1)), hiss(6.6, -42, 0.9));
  assert.deepEqual(kinds(hear(x), "speech", "pause").map((c) => c.type), ["speech", "pause"]);
});

test("breath and keys right after his words do not hide the pause", () => {
  for (const [what, after] of [["breath", hiss(0.6, -46, 0.6)], ["keys", keys(0.9, -20)]] as const) {
    const pause = kinds(hear(join(silence(0.5), voice(2.1, -24), after, silence(0.5))), "pause")[0] as (Cue & { t: number }) | undefined;
    assert.ok(pause && pause.t < 0.5 + 2.1 + 0.5, `${what}: ${pause?.t}`);
  }
});

test("how loud: now and then, half for his usual voice, more when he stresses a word", () => {
  const x = join(silence(0.5), voice(3, -30), voice(0.6, -19));
  const loud = hear(x).filter((c) => c.type === "loud") as { t: number; level: number }[];
  assert.ok(loud.length >= 12 && loud.length <= 20 && loud.every((c) => c.level >= 0 && c.level <= 1), String(loud.length));
  const usual = loud.filter((c) => c.t > 1.5 && c.t < 3.4).map((c) => c.level), stressed = Math.max(...loud.filter((c) => c.t > 3.5).map((c) => c.level));
  assert.ok(Math.max(...usual) < 0.65 && stressed > 0.75, `${Math.max(...usual)}, ${stressed}`);
});

test("while he speaks himself nothing is heard, and afterwards a phrase begins anew", () => {
  const ear = new Ear();
  assert.equal(kinds(hear(join(silence(0.5), voice(1.5, -25)), ear), "speech").length, 1);
  ear.rest();
  assert.equal(ear.speaking, false);
  assert.deepEqual(hear(silence(1), ear), []);
  assert.equal(kinds(hear(voice(1.5, -25), ear), "speech").length, 1);
});
