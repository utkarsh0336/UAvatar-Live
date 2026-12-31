import assert from "node:assert/strict";
import { test } from "node:test";
import { noise, ROOM_DB, RoomSound } from "./roomSound.ts";

const RATE = 24000, dB = (x: number) => 20 * Math.log10(x);
const loud = (x: Float32Array) => dB(Math.sqrt(x.reduce((s, v) => s + v * v, 0) / x.length));
/** The power of one tone in it. */
function tone(x: Float32Array, hz: number): number {
  let re = 0, im = 0;
  for (let i = 0; i < x.length; i++) {
    re += x[i] * Math.cos((2 * Math.PI * hz * i) / RATE);
    im += x[i] * Math.sin((2 * Math.PI * hz * i) / RATE);
  }
  return (re * re + im * im) / x.length;
}
const around = (x: Float32Array, hz: number) => {
  let sum = 0;
  for (let k = 0; k < 20; k++) sum += tone(x, hz * (0.9 + k * 0.01));
  return 10 * Math.log10(sum / 20);
};

test("the room sound: as loud as it should be, dull, without a hum and without a seam", () => {
  const x = noise(2 * RATE, RATE, 70, 240, ROOM_DB);
  assert.ok(Math.abs(loud(x) - ROOM_DB) < 0.01, String(loud(x)));
  const at = (hz: number) => around(x, hz) - around(x, 200);
  assert.ok(at(1000) < -10 && at(4000) < -30, `1 kHz ${at(1000)}, 4 kHz ${at(4000)} dB: no hiss`);
  for (const hum of [50, 60, 100, 120]) assert.ok(10 * Math.log10(tone(x, hum) + 1e-30) - around(x, hum) < 12, `${hum} Hz`);
  const steps = x.map((v, i) => Math.abs(v - x[(i + x.length - 1) % x.length]));
  assert.ok(steps[0] <= Math.max(...steps.slice(1)), "from its end to its beginning is a step like any other");
});

test("silent until it is wanted; begins and ends softly; two layers that never meet again", () => {
  const goals: [number, number, number][] = [], lengths: number[] = [];
  const node = (more = {}) => ({ connect: (to: unknown) => to, start() {}, ...more });
  const ctx = {
    currentTime: 3, destination: {},
    createGain: () => node({ gain: { value: 1, setTargetAtTime: (...a: [number, number, number]) => goals.push(a) } }),
    createOscillator: () => node({ frequency: { value: 0 } }),
    createBufferSource: () => node({ loop: false }),
    createBuffer: (sides: number, n: number) => (lengths.push(n), { copyToChannel: (x: Float32Array, side: number) => assert.ok(side < sides && x.length === n) }),
  };
  const room = new RoomSound(ctx as unknown as BaseAudioContext);
  assert.deepEqual(goals, []);
  room.set(true), room.set(false);
  assert.deepEqual(goals.map((g) => [g[0], g[1]]), [[1, 3], [0, 3]]);
  assert.ok(goals[0][2] >= 0.25 && goals[1][2] >= 0.1, "no step");
  assert.notEqual(lengths[0], lengths[1]);
});
