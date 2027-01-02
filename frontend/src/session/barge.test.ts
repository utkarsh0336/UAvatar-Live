import assert from "node:assert/strict";
import { test } from "node:test";
import { Barge } from "./barge.ts";

// Made up: his voice and the caller's are buzzes with syllables, the room is an echo of 0.12 s with a tail.
const RATE = 16000;
let seed = 3;
const dice = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x3fffffff) - 1;
const db = (x: number) => 10 ** (x / 20);
function voice(seconds: number, pitch: number, rms: number): Float32Array {
  const x = new Float32Array(Math.round(seconds * RATE));
  let phase = 0;
  for (let i = 0; i < x.length; i++) {
    const t = i / RATE, into = t % 0.34;
    phase += (pitch * (1 + 0.1 * Math.sin(4 * t))) / RATE;
    if (into < 0.28) for (let h = 1; h * pitch < 3000; h++) x[i] += Math.sin((Math.PI * into) / 0.28) ** 0.4 * (1 / (1 + ((h * pitch - 600) / 200) ** 2) + 0.04) * Math.sin(2 * Math.PI * h * phase);
  }
  const now = Math.sqrt(x.reduce((a, b) => a + b * b, 0) / x.length);
  return x.map((v) => (v * db(rms)) / now);
}
/** He speaks from 1 s on; `back`: so much of it comes back (dB); the caller speaks at `at`. -> the moments at which somebody was noticed. */
function call(ear: Barge, from: number, back: number, at: number | null, seconds = 7): number[] {
  const his = voice(seconds - 2, 110, -20), x = new Float32Array(seconds * RATE), got: number[] = [];
  for (let i = 0; i < x.length; i++) x[i] = db(-62) * dice();
  for (let i = 0; i < his.length; i++) for (const [late, g] of [[0.12, 1], [0.15, 0.4], [0.21, 0.15]]) x[Math.round((1 + late) * RATE) + i] += his[i] * g * db(back);
  if (at !== null) voice(1, 190, -25).forEach((v, i) => (x[Math.round(at * RATE) + i] += v));
  ear.plays(from + 1, his, RATE, 1);
  for (let k = 0; k + 320 <= x.length; k += 320) if (ear.hear(Int16Array.from(x.subarray(k, k + 320), (v) => v * 32767), from + (k + 320) / RATE)) got.push((k + 320) / RATE);
  return got;
}

test("his own echo, taken out well or not there at all: nobody is noticed; a voice over him within 0.1 s", () => {
  for (const back of [-200, -45, -34]) {
    const ear = new Barge();
    assert.deepEqual(call(ear, 0, back, null), [], `${back} dB`);
    const [first] = call(ear, 7, back, 3.1);
    assert.ok(first > 3.1 && first <= 3.2, `${back} dB: ${first}`);
  }
});

test("much of it comes back: after two wrong answers it is not startled again in the next six", () => {
  for (const back of [-12, -6, 0]) {
    const ear = new Barge();
    let wrong = 0;
    for (let n = 0; n < 8; n++) if (call(ear, 7 * n, back, null).length) wrong++, ear.wrong();
    assert.ok(wrong <= 2, `${back} dB: ${wrong}`);
  }
});

test("after an mm-hmm, which is no reason to stop, the next real word is noticed as quickly", () => {
  const ear = new Barge();
  call(ear, 0, -34, 3.1);
  ear.wrong();
  const [first] = call(ear, 7, -34, 3.1);
  assert.ok(first <= 3.2, String(first));
  ear.right();
  ear.wrong();
  assert.ok(call(ear, 14, -34, 3.1)[0] <= 3.2);
});

test("a knock is no voice; what was written but does not sound after all does not count as his", () => {
  const ear = new Barge(), x = new Float32Array(3 * RATE).map(() => db(-62) * dice());
  for (let i = 0; i < 300; i++) x[RATE + i] = 0.5 * dice() * Math.exp(-i / 90);
  const at: number[] = [];
  const run = (from: number) => { for (let k = 0; k + 320 <= x.length; k += 320) if (ear.hear(Int16Array.from(x.subarray(k, k + 320), (v) => v * 32767), from + (k + 320) / RATE)) at.push(k / RATE); };
  run(0);
  assert.deepEqual(at, []);
  ear.plays(3, voice(3, 110, -10), RATE, 1);
  ear.silent(3);
  voice(0.5, 190, -38).forEach((v, i) => (x[RATE + i] += v));
  run(3);
  assert.equal(at.length > 0, true);
});
