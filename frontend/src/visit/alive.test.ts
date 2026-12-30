import assert from "node:assert/strict";
import { test } from "node:test";
import { Life, type Now, type Pose } from "./alive.ts";

const seeded = (s: number) => () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
const run = (seconds: number, now: (t: number) => Now, seed = 7) => {
  const life = new Life(seeded(seed)), out: Pose[] = [];
  for (let i = 0; i < seconds * 30; i++) out.push(life.step(100 + i / 30, now(i / 30)));
  return out;
};
const listens: Now = { speaking: false, covered: false };
const most = (v: number[]) => Math.max(...v.map(Math.abs));
const steps = (v: number[]) => v.slice(1).map((x, i) => x - v[i]);

test("while he listens he breathes, blinks and moves his head a little, never far and never with a jerk", () => {
  for (const seed of [7, 99, 4242]) {
    const x = run(120, () => listens, seed);
    const blinks = x.filter((p, i) => p.blink > 0.9 && !(x[i - 1]?.blink > 0.9)).length;
    assert.ok(blinks >= 18 && blinks <= 55, `${blinks} blinks in two minutes`);
    const breaths = x.filter((p, i) => i > 0 && p.breath > 1.8 && x[i - 1].breath <= 1.8).length;
    assert.ok(breaths >= 24 && breaths <= 33, `${breaths} breaths in two minutes`);
    assert.ok(most(x.map((p) => p.roll)) < 0.9 * (Math.PI / 180) && most(x.map((p) => p.x)) < 4 && most(x.map((p) => p.yaw)) < 6 && most(x.map((p) => p.pitch)) < 8);
    for (const part of [(p: Pose) => p.x, (p: Pose) => p.yaw, (p: Pose) => p.pitch, (p: Pose) => p.breath]) assert.ok(most(steps(x.map(part))) < 0.7, "no jerk");
    assert.equal(most(x.flatMap((p) => p.hands.map((h) => h.x))), 0); // his hands lie still
  }
});

test("nothing comes back like a loop", () => {
  const yaw = run(60, () => listens).map((p) => p.yaw), n = yaw.length / 2, mean = yaw.reduce((a, b) => a + b) / yaw.length;
  const like = (lag: number) => { let a = 0, b = 0, c = 0; for (let i = 0; i < n; i++) { const x = yaw[i] - mean, y = yaw[i + lag] - mean; a += x * y; b += x * x; c += y * y; } return a / Math.sqrt(b * c); };
  for (let lag = 90; lag < n; lag++) assert.ok(like(lag) < 0.9, `after ${lag / 30} s the same again`);
});

test("his hands move only while he speaks, a few pixels, and come to rest", () => {
  const x = run(20, (t) => ({ speaking: t > 2 && t < 12, covered: false })), hand = x.map((p) => p.hands[0].x);
  assert.ok(most(hand.slice(60, 360)) > 2 && most(hand) <= 7 && most(steps(hand)) < 1.6);
  assert.ok(most(hand.slice(14 * 30)) < 0.01);
});

test("below the live face the head waits upright, so the change has no jump", () => {
  const x = run(20, (t) => ({ speaking: t > 5 && t < 15, covered: t > 5 && t < 15 }));
  assert.ok(most(x.slice(8 * 30, 15 * 30).map((p) => p.yaw)) < 0.02 && most(x.slice(8 * 30, 15 * 30).map((p) => p.roll)) < 0.0005);
  assert.ok(most(steps(x.map((p) => p.yaw))) < 0.7);
});
