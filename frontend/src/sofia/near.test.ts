// The listener in the audio thread (v4/near.js) with made sounds: a voice is a row of pulses through the mouth, a fan is noise, a cough is a burst. Real voices: scripts/verify-sofia-interaction.mjs.
import assert from "node:assert/strict";
import test from "node:test";
// @ts-expect-error a plain script of the page
import { Near } from "../../public/assets/sofia/v4/near.js";

const R = 48000;
type Heard = { e: string; at: number; ms?: number; hum?: boolean; seen: number };
let seed = 1;
const noise = () => { seed = (Math.imul(seed, 1103515245) + 12345) & 0x7fffffff; return (seed / 0x7fffffff) * 2 - 1; };
const silence = (s: number) => Float32Array.from({ length: R * s }, () => noise() * 0.0006);
/** A voice of `hz`, with the loud places of a mouth that says "a". */
function voice(s: number, hz = 130, loud = 0.12, tilt = 6) {
  const x = new Float32Array(R * s), top = Math.floor(7000 / hz), g = Array.from({ length: top }, (_, h) => { const f = (h + 1) * hz; return 10 ** (-(tilt * Math.log2(h + 1)) / 20) * (1 + 3 * Math.exp(-(((f - 700) / 180) ** 2)) + 2.5 * Math.exp(-(((f - 1250) / 220) ** 2)) + 1.4 * Math.exp(-(((f - 2700) / 350) ** 2))); });
  let most = 0;
  for (let i = 0; i < x.length; i++) { const t = i / R, turn = 2 * Math.PI * hz * (t + 0.004 * Math.sin(2 * Math.PI * 4 * t)); let v = 0; for (let h = 0; h < top; h++) v += g[h] * Math.sin(turn * (h + 1)); x[i] = v * Math.min(1, t / 0.01) * Math.min(1, (s - t) / 0.02); most = Math.max(most, Math.abs(v)); }
  return x.map((v) => (v / most) * loud * 3);
}
const put = (to: Float32Array, x: Float32Array, s: number, g = 1) => { const at = Math.round(s * R); for (let i = 0; i < x.length && at + i < to.length; i++) to[at + i] += x[i] * g; return to; };
function hears(mic: Float32Array, own: Float32Array | null = null, echo = -24) {
  const all: Heard[] = [], near = new Near(R, (e: Heard) => all.push({ ...e, seen: near.count }), echo);
  for (let i = 0; i < mic.length; i += 128) near.push(mic.subarray(i, i + 128), own?.subarray(i, i + 128));
  return all;
}
const ms = (samples: number) => (samples / R) * 1000, first = (all: Heard[], e: string) => all.find((x) => x.e === e);

test("a voice: softer within 60 ms, a voice for sure within 200 ms, its begin is known to 20 ms", () => {
  for (const hz of [105, 130, 190, 240]) {
    const all = hears(put(silence(3), voice(0.9, hz), 1.5)), maybe = first(all, "maybe")!, sure = first(all, "voice")!;
    assert.ok(ms(maybe.seen) - 1500 <= 60, `${hz} Hz: ${ms(maybe.seen) - 1500}`);
    assert.ok(ms(sure.seen) - 1500 <= 200, `${hz} Hz: ${ms(sure.seen) - 1500}`);
    assert.ok(Math.abs(ms(sure.at) - 1500) <= 20);
  }
});
test("a pause in a thought, and the end", () => {
  assert.deepEqual(hears(put(put(silence(5), voice(0.6), 1), voice(0.5), 2.5)).map((x) => x.e), ["maybe", "voice", "pause", "end", "maybe", "voice", "pause", "end"]);
  assert.deepEqual(hears(put(put(silence(5), voice(0.6), 1), voice(0.5), 2)).map((x) => x.e), ["maybe", "voice", "pause", "on", "pause", "end"]);
});
test("a fan, a cough and keys are no voice", () => {
  const fan = put(silence(5), Float32Array.from({ length: R * 3 }, () => noise() * 0.02), 1.5), cough = silence(3), keys = silence(3);
  put(cough, Float32Array.from({ length: R * 0.3 }, (_, i) => noise() * 0.4 * Math.exp(-i / R / 0.05)), 1.5);
  for (let k = 0; k < 8; k++) put(keys, Float32Array.from({ length: R * 0.012 }, () => noise() * 0.25), 1 + k * 0.19);
  for (const [name, mic] of Object.entries({ fan, cough, keys })) assert.equal(first(hears(mic), "voice"), undefined, name);
  assert.ok(ms(first(hears(cough), "noise")!.seen) - 1500 < 450, "after a cough she is loud again soon");
});
test("her own voice from the loudspeaker is no person, and a person over it is heard", () => {
  const own = new Float32Array(R * 8); for (let t = 0.5; t < 7.2; t += 0.8) put(own, voice(0.7, 210), t);
  for (const echo of [-40, -28]) {
    const back = silence(8); put(back, own, 0.12, 10 ** (echo / 20));
    assert.equal(first(hears(back, own), "voice"), undefined, `echo ${echo} dB`);
    const all = hears(put(back, voice(0.9, 120), 5.03), own), sure = first(all, "voice")!;
    assert.ok(sure && ms(sure.seen) - 5030 <= 250, `over an echo of ${echo} dB: ${sure && ms(sure.seen) - 5030}`);
  }
});
test("in the audio thread: a nod makes her softer and never silent, a longer voice silent after NOD; 0 is the old rule", async () => {
  const g = globalThis as Record<string, unknown>, sent: { e: string; t: number }[] = []; let Made: (new (o: object) => { port: { onmessage: (m: object) => void }; process(i: Float32Array[][], o: Float32Array[][]): boolean }) | null = null;
  g.sampleRate = R; g.currentTime = 0; g.AudioWorkletProcessor = class { port = { postMessage: (x: { e: string; t: number }) => sent.push(x), onmessage: null }; }; g.registerProcessor = (_: string, c: typeof Made) => (Made = c);
  const at = "../../public/assets/sofia/v4/near.js?thread", { NOD } = (await import(at)) as { NOD: number }; assert.ok(NOD >= 300 && NOD <= 500, "longer than a \"mm-hmm\", and no longer");
  for (const [s, deep] of [[0.3, false], [1.2, true]] as const) {
    sent.length = 0; const p = new Made!({ processorOptions: {} }), mic = put(silence(3), voice(s), 1.5), own = Float32Array.from(voice(3, 210, 0.05)); p.port.onmessage({ data: { ducks: 2 } }); let least = 0, silentAt = 0;
    for (let i = 0; i + 128 <= mic.length; i += 128) { g.currentTime = i / R; g.currentFrame = i; const out = new Float32Array(128); p.process([[mic.subarray(i, i + 128)], [own.subarray(i, i + 128)]], [[out]]); least = Math.min(least, ...out); if (out[127] < -0.99 && !silentAt) silentAt = i / R; }
    assert.ok(least < -0.7, `${s} s: softer, ${least}`); assert.equal(least < -0.99, deep, `${s} s: ${least}`); assert.equal(sent.some((x) => x.e === "long"), deep);
    if (deep) assert.ok(silentAt - 1.5 > 0.35 && silentAt - 1.5 < NOD / 1000 + 0.06, `silent after ${silentAt - 1.5}`);
  }
});
