import assert from "node:assert/strict";
import { test } from "node:test";
import type { Cue } from "../session/cues.ts";
import type { CallState } from "../session/types.ts";
import { COMES_S, Life, Pace, type Now, type Pose } from "./alive.ts";
import { looks, shares } from "./facePainter.ts";

const RATE = 30, seeded = (s: number) => () => ((s = (s * 16807) % 2147483647) - 1) / 2147483646;
const listens: Now = { speaking: false, covered: false, state: "listening" };
const is = (state: CallState, covered = false): Now => ({ speaking: state === "speaking", covered, state });
type Told = [number, Cue][];
const run = (seconds: number, now: (t: number) => Now = () => listens, cues: Told = [], seed = 7) => {
  const life = new Life(seeded(seed)), out: Pose[] = [], left = [...cues];
  for (let i = 0; i < seconds * RATE; i++) {
    while (left.length && left[0][0] <= i / RATE) life.take(left.shift()![1]);
    out.push(life.step(100 + i / RATE, now(i / RATE)));
  }
  return out;
};
const most = (v: number[]) => Math.max(...v.map(Math.abs));
const steps = (v: number[]) => v.slice(1).map((x, i) => x - v[i]);
const SEEDS = [7, 99, 4242, 31337, 5];
/** A caller who speaks for 2 to 6 seconds and pauses, for a minute and longer. */
const talk = (seconds: number, seed = 3): Told => {
  const random = seeded(seed), out: Told = [];
  for (let t = 1; t < seconds; ) {
    const long = 2 + 4 * random();
    out.push([t, { type: "speech" }], [t + long, { type: "pause", spokeS: long - 0.25 }]);
    t += long + 0.5 + 1.5 * random();
  }
  return out;
};
/** Where the chin goes down by itself: more than 1 degree within a fifth of a second. */
const nods = (x: Pose[]) => x.flatMap((p, i) => (i >= 6 && p.down - x[i - 6].down > 1 && !(x[i - 1].down - (x[i - 7]?.down ?? x[0].down) > 1) ? [i / RATE] : []));
const blinks = (x: Pose[]) => x.filter((p, i) => p.lids > 0.6 && !(x[i - 1]?.lids > 0.6)).length;

test("a pause of the caller is answered within half a second, most often with a nod, and not always in the same way", () => {
  let nodded = 0, answered = 0, all = 0;
  for (let seed = 1; seed <= 120; seed++) {
    const x = run(8, () => listens, [[2, { type: "speech" }], [5, { type: "pause", spokeS: 2.8 }]], seed * 131), before = x[5 * RATE - 1], after = x.slice(5 * RATE, Math.round(5.5 * RATE));
    const nod = after.some((p) => p.down - before.down > 1), other = after.some((p) => p.lids > 0.6 || p.brows > 0.25);
    all++;
    nodded += nod ? 1 : 0;
    answered += nod || other ? 1 : 0;
  }
  assert.ok(answered / all > 0.97, `${answered} of ${all} pauses answered`);
  assert.ok(nodded / all > 0.6 && nodded / all < 0.95, `${nodded} of ${all} with a nod`);
});

test("the nod begins within 150 ms of the cue", () => {
  let seen = 0;
  for (let seed = 1; seed <= 60; seed++) {
    const down = run(6, () => listens, [[2, { type: "speech" }], [5, { type: "pause", spokeS: 2.8 }]], seed * 77).map((p) => p.down).slice(5 * RATE - 1);
    if (Math.max(...down.slice(0, 15)) - down[0] < 2.2) continue; // eyelids or brows this time
    seen++;
    const first = steps(down).findIndex((d) => d > 0.08) / RATE;
    assert.ok(first <= 0.17, `after ${first} s`);
  }
  assert.ok(seen > 30);
});

test("a short word is no reason to nod, and there is never more than about one nod in 2.5 s", () => {
  const short: Told = Array.from({ length: 20 }, (_, i) => [2 + i * 2, { type: "pause", spokeS: 0.6 }] as [number, Cue]);
  assert.equal(nods(run(44, () => listens, short)).length, nods(run(44)).length);
  for (const seed of SEEDS) {
    const quick: Told = Array.from({ length: 40 }, (_, i) => [2 + i * 1.4, { type: "pause", spokeS: 1.3 }] as [number, Cue]);
    const at = nods(run(60, () => listens, quick, seed)), first = at.filter((t, i) => !(t - at[i - 1] < 1.2)); // the second half of a double nod belongs to the first
    assert.ok(first.length > 6 && first.length <= 60 / 2.4, `${first.length} nods in a minute of pauses`);
  }
});

test("he blinks 12 to 17 times a minute, at uneven times", () => {
  for (const seed of SEEDS) {
    const x = run(600, () => listens, talk(600, seed), seed), n = blinks(x) / 10;
    assert.ok(n >= 12 && n <= 17, `${n} blinks a minute`);
    const at = x.flatMap((p, i) => (p.lids > 0.6 && !(x[i - 1]?.lids > 0.6) ? [i / RATE] : [])), gaps = steps(at), mean = gaps.reduce((a, b) => a + b) / gaps.length;
    const spread = Math.sqrt(gaps.reduce((a, b) => a + (b - mean) ** 2, 0) / gaps.length) / mean;
    assert.ok(spread > 0.35, `gaps like a clock: ${spread}`);
  }
});

test("nothing comes back like a loop within a minute", () => {
  for (const seed of SEEDS) {
    // The movement of the head as it is seen, about in pixels: down, turn, tilt and sway together.
    const x = run(60, () => listens, talk(60, seed), seed).map((p) => [2.5 * p.down, 2.5 * p.turn, 2.5 * p.tilt, p.sway]), size = 5 * RATE;
    let worst = 0;
    for (let a = 0; a + 2 * size < x.length; a += 15) for (let b = a + size; b + size < x.length; b += 3) {
      let ab = 0, aa = 0, bb = 0;
      for (let k = 0; k < 4; k++) {
        let ma = 0, mb = 0;
        for (let i = 0; i < size; i++) (ma += x[a + i][k] / size), (mb += x[b + i][k] / size);
        for (let i = 0; i < size; i++) (ab += (x[a + i][k] - ma) * (x[b + i][k] - mb)), (aa += (x[a + i][k] - ma) ** 2), (bb += (x[b + i][k] - mb) ** 2);
      }
      worst = Math.max(worst, ab / Math.sqrt(aa * bb));
    }
    assert.ok(worst < 0.95, `five seconds come again: ${worst.toFixed(3)}`);
  }
});

test("small and soft: no movement is large, none has a jerk, his hands lie still", () => {
  for (const seed of SEEDS) {
    const x = run(120, () => listens, talk(120, seed), seed);
    assert.ok(most(x.map((p) => p.turn)) < 4.5 && most(x.map((p) => p.tilt)) < 3.5 && most(x.map((p) => p.down)) < 10);
    assert.ok(most(steps(x.map((p) => p.turn))) < 0.45 && most(steps(x.map((p) => p.tilt))) < 0.35 && most(steps(x.map((p) => p.down))) < 2.2, "no jerk");
    assert.ok(Math.min(...x.map((p) => p.lids)) >= 0 && Math.max(...x.map((p) => p.lids)) <= 1);
    assert.equal(most(x.flatMap((p) => p.hands.map((h) => h.x))), 0);
    const breaths = x.filter((p, i) => i > 0 && p.breath > 0.5 && x[i - 1].breath <= 0.5).length;
    assert.ok(breaths >= 24 && breaths <= 35, `${breaths} breaths in two minutes`);
  }
});

test("he looks at the caller most of the time, more so while the caller speaks", () => {
  const at = (x: Pose[]) => x.filter((p) => Math.hypot(p.lookX - p.turn / 17, p.lookY - p.down / 17) < 0.12).length / x.length;
  const quiet = SEEDS.map((s) => at(run(300, () => listens, [], s))), spoken = SEEDS.map((s) => at(run(300, () => listens, [[1, { type: "speech" }]], s)));
  const mean = (v: number[]) => v.reduce((a, b) => a + b) / v.length;
  assert.ok(Math.min(...quiet) > 0.75 && mean(spoken) > mean(quiet), `${mean(quiet)} ${mean(spoken)}`);
});

test("the live face finds the pose of the portrait when the answer begins, and the second after the answer is calm", () => {
  for (const seed of SEEDS) {
    const now = (t: number): Now => (t < 9 ? listens : t < 11 ? is("thinking") : t < 11.3 ? is("thinking", true) : t < 16 ? is("speaking", true) : listens);
    const x = run(24, now, [...talk(9, seed).filter(([t]) => t < 9), [9.1, { type: "mood", mood: "serious" }]], seed), still = x.slice(Math.ceil((11.3 + COMES_S) * RATE), 16 * RATE);
    for (const part of ["down", "turn", "tilt", "sway", "lookX", "lookY", "glad", "serious", "brows", "lean"] as const) assert.ok(most(still.map((p) => p[part])) < 0.01, `${part} ${most(still.map((p) => p[part]))}`);
    const calm = x.slice(16 * RATE, 17 * RATE);
    assert.ok(most(steps(calm.map((p) => p.down))) < 0.1 && most(steps(calm.map((p) => p.turn))) < 0.1);
  }
  for (const seed of SEEDS) { // also at once, out of the middle of a nod
    const x = run(8, (t) => (t < 5.2 ? listens : is("speaking", true)), [[2, { type: "speech" }], [5, { type: "pause", spokeS: 2.8 }]], seed), p = x[Math.ceil((5.2 + COMES_S) * RATE) + 1];
    assert.ok(Math.abs(p.down) < 0.05 && Math.abs(p.turn) < 0.05 && Math.abs(p.tilt) < 0.05, JSON.stringify(p));
  }
});

test("when the live face begins serious, he does not go back to the smile of the portrait before it", () => {
  for (const keeps of [true, false]) for (const seed of SEEDS) {
    const now = (t: number): Now => (t < 9 ? listens : t < 11 ? is("thinking") : t < 11.3 ? is("thinking", true) : t < 16 ? is("speaking", true) : listens);
    const x = run(24, now, [[9.1, { type: "mood", mood: "serious", ...(keeps ? { keeps } : {}) }]], seed).map((p) => p.serious), at = (a: number, b: number) => x.slice(Math.ceil(a * RATE), b * RATE);
    if (keeps) assert.ok(at(10, 16).every((v) => v > 0.4) && at(11.3 + COMES_S, 16).every((v) => Math.abs(v - 0.65) < 0.02), `${Math.min(...at(10, 16))}`);
    else assert.ok(Math.max(...at(11.3 + COMES_S, 16)) < 0.01);
    assert.ok(Math.max(...at(19, 24)) < 0.5 && most(steps(at(16, 18))) < 0.06);
  }
});

test("a thought: the eyes go aside or down at once, come back within a second or so, and never go the same way twice in a row", () => {
  const ways: string[] = [], life = new Life(seeded(11));
  for (let i = 0, back = 0; i < 30 * 12 * RATE; i++) {
    const t = i / RATE, frame = i % (12 * RATE), turn = frame / RATE, p = life.step(t, turn < 9 ? listens : is("thinking")); // each twelve seconds a thought of three
    const x = p.lookX - p.turn / 17, y = p.lookY - p.down / 17, far = Math.hypot(x, y);
    if (frame === 9 * RATE) back = 0;
    if (frame === 9 * RATE + 4) {
      assert.ok(far > 0.4, `${far} after 0.13 s`);
      ways.push(`${Math.abs(x) > 0.3 ? Math.sign(x) : 0} ${Math.abs(y) > 0.2 ? Math.sign(y) : 0}`);
    }
    if (turn > 9.3 && !back && far < 0.12) back = turn - 9;
    if (frame === 9 * RATE + 43) assert.ok(back > 0.55 && back < 1.35, `back after ${back}`);
  }
  assert.ok(ways.length >= 29 && ways.every((w, i) => w !== ways[i - 1]) && new Set(ways).size >= 5, ways.join(" | "));
});

test("a glad word brings a smile in 0.4 s that goes slowly; a serious one takes the smile away and keeps the head still", () => {
  for (const seed of SEEDS) {
    const glad = run(14, () => listens, [[2, { type: "mood", mood: "glad" }]], seed).map((p) => p.glad);
    assert.ok(glad[2 * RATE - 1] === 0 && glad[Math.round(2.45 * RATE)] > 0.7 && glad[Math.round(3.5 * RATE)] > 0.7 && glad[13 * RATE] < 0.05 && most(steps(glad.slice(4 * RATE))) < 0.03);
    const x = run(12, () => listens, [[2, { type: "mood", mood: "serious" }]], seed), then = x.slice(4 * RATE, Math.round(6.8 * RATE));
    assert.ok(then.every((p) => p.serious > 0.75 && p.glad < 0.01), "serious for some seconds");
    assert.ok(Math.max(...then.map((p) => p.turn)) - Math.min(...then.map((p) => p.turn)) < 1.5, "the head is still");
  }
});

test("a voice without a live face: he is neutral at the first sound and no photo after it", () => {
  const x = run(20, (t) => (t > 5 && t < 15 ? is("speaking") : listens));
  assert.ok(Math.abs(x[Math.ceil(5.23 * RATE)].turn) < 0.05);
  assert.ok(most(x.slice(8 * RATE, 14 * RATE).map((p) => p.turn)) > 0.05 && most(x.slice(8 * RATE, 14 * RATE).map((p) => p.hands[0].x)) > 1);
});

test("while the call is not ready he sits calmly: less than two fifths of the movement, no nod at a sound, and he still breathes and blinks", () => {
  const waits = (): Now => ({ ...listens, waits: true }), ways = (x: Pose[]) => (["turn", "down", "tilt"] as const).reduce((sum, k) => sum + steps(x.map((p) => p[k])).reduce((s, d) => s + Math.abs(d), 0), 0);
  for (const seed of SEEDS) {
    const before = run(120, undefined, [], seed), calm = run(120, waits, talk(118, seed), seed);
    assert.ok(ways(calm) < 0.4 * ways(before) && ways(calm) > 0.12 * ways(before), `${ways(calm)} of ${ways(before)} degrees`);
    assert.ok(most(calm.map((p) => p.turn)) < 1.8 && most(calm.map((p) => p.tilt)) < 1.3 && most(calm.map((p) => p.down)) < 1.3);
    assert.equal(nods(calm).length, 0);
    assert.equal(most(calm.map((p) => p.lean)), 0);
    assert.ok(blinks(calm) >= 16 && most(calm.map((p) => p.breath)) > 0.7);
    // The call is ready: he comes to life without a jump.
    const wakes = run(40, (t) => ({ ...listens, waits: t < 20 }), [], seed), jump = (x: Pose[]) => most((["turn", "down", "tilt"] as const).flatMap((k) => steps(x.map((p) => p[k]))));
    assert.ok(jump(wakes.slice(19.5 * RATE, 23 * RATE)) < 0.3); // degrees from picture to picture, 9 a second
  }
});

test("a pose is made of the keys beside it", () => {
  const keys = [{ move: "lids", at: 0.4 }, { move: "lids", at: 1 }, { move: "up", at: 5 }] as Parameters<typeof shares>[0];
  assert.deepEqual(shares(keys, { lids: 0.2 }), [[0, 0.5]]);
  assert.deepEqual(shares(keys, { lids: 1 }), [[0, 0], [1, 1]]);
  assert.deepEqual(shares(keys, { up: 9 }), [[2, 1]]);
  const net = [[-1, 0], [1, 0], [-1, 1], [0, 1], [1, 1], [0, -1], [-1, -1], [1, -1]].map((at) => ({ at: at as [number, number] }));
  assert.deepEqual(looks(net, 0, 0), []);
  assert.deepEqual(looks(net, 0.5, 0), [[1, 0.5]]);
  assert.deepEqual(looks(net, 2, 1), [[4, 1]]);
  assert.equal(looks(net, 0.5, 0.5).reduce((a, [, w]) => a + w, 0), 0.75);
});

test("a slow computer: the face takes fewer points, then the photo has to do; a hidden tab or one long task changes nothing", () => {
  const run = (pace: Pace, from: number, gap: number, s: number) => { let t = from; for (; t < from + s * 1000; t += gap) pace.screen(t); return t; };
  const fast = new Pace(), t = run(fast, 1000, 17, 20);
  run(fast, t + 60000, 17, 20); // a minute away
  fast.screen(t + 100000);
  assert.equal(fast.fine, 2);
  assert.equal(fast.every(true), 30);
  const half = new Pace();
  run(half, 1000, 36, 20); // 28 pictures a second: only under the live face it does less
  assert.deepEqual([half.fine, half.every(false), half.every(true)], [2, 30, 80]);
  const slow = new Pace(), then = run(slow, 1000, 90, 4);
  assert.equal(slow.fine, 1);
  run(slow, then, 17, 20); // enough: it stays so
  assert.equal(slow.fine, 1);
  run(slow, 100000, 200, 60);
  assert.equal(slow.fine, 0);
});
