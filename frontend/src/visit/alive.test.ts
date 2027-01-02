import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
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

// ---------- reactions that the server chose (docs/REACTIONS.md). Whether they look like a listening person, nobody has judged yet: these are only numbers
const shared = JSON.parse(readFileSync(new URL("../../../docs/reactions/cases.json", import.meta.url), "utf8"));
const does = (reaction: string, more: object = {}): Cue =>
  ({ type: "reaction", what: { v: 1, session_id: "s", turn_id: 1, clause_id: 0, phase: "listening", reaction, emotion: "neutral", intensity: 0.6, attack_ms: 240, hold_ms: 400, release_ms: 500, clock: "input", offset_samples: 0, sample_rate: 16000, expires_ms: 1000, confidence: 0.7, source: "words", ...more } }) as Cue;
const CHOSEN: Told[0] = [0, { type: "reacts" }];
/** A quiet moment at 5 s, without a blink or a look aside of his own just then. */
const shows = (reaction: string, more: object = {}, now: (t: number) => Now = () => listens, seed = 7) => run(12, now, [CHOSEN, [5, does(reaction, more)]], seed);
const from = (x: Pose[], a: number, b: number) => x.slice(Math.round(a * RATE), Math.round(b * RATE));

test("with the switch off he moves as he did before there were reactions, to the last digit", () => {
  // Made with alive.ts of 1 January 2027 (commit 2ec627e1). In that form 200 calls of two minutes were compared once, all equal.
  const before = [[4, 1.986075, 1.643927, 1.273881, 0, 0.045826, 0, 0.36, 0], [9, 0.948291, 0.532994, 0.879012, 0, 0.06221, 0, 0.88455, 0], [12, -0.5632, -1.223472, 1.012709, 0, 0.604311, 0, 0.88455, 0.252374],
    [15, 0.318392, -0.168321, -0.633516, 0, -0.032323, 0, 0.368774, 0], [21, 1.556378, 0.8597, 0.969593, 0, 0.08811, 0, 0.318194, 0], [27, 0.083672, 2.447872, 1.36137, 0, 0.182364, 0, 0.204798, 0],
    [41, -0.189003, -0.398755, 0.253821, 0, -0.018442, 0, 0, 0], [46, 0, 0, 0, 0, 0, 0, 0, 0], [52, 0.376967, 1.461622, 0.990781, 0, 0.066795, 0.878644, 0.019563, 0], [71, 1.148821, -0.687864, -1.495061, 0, -0.005948, 0.983263, 0.003313, 0],
    [76, 0, 0, 0, 0, 0, 0, 0, 0], [88, 0.566939, -0.917757, 0.077205, 0, -0.051895, 0, 0.780635, 0]];
  const random = seeded(7), cues: Told = [], now = (t: number): Now => {
    const u = t % 30;
    return u < 11 ? listens : u < 12.5 ? is("thinking") : u < 13 ? is("thinking", t > 30) : u < 19 ? is("speaking", t > 30) : listens;
  };
  for (let t = 1; t < 120; ) {
    const long = 1 + 4 * random();
    cues.push([t, { type: "speech" }], [t + long / 2, { type: "loud", level: random() }], [t + long, { type: "pause", spokeS: long - 0.25 }]);
    cues.push([t + long + 0.3, { type: "mood", mood: (["neutral", "glad", "serious"] as const)[Math.floor(3 * random())], ...(random() < 0.5 ? { keeps: true } : {}) }]);
    t += long + 0.6 + 1.5 * random();
  }
  const x = run(90, now, cues);
  for (const [t, ...values] of before) {
    const p = x[t * RATE], is = [p.down, p.turn, p.tilt, p.lids, p.lookX, p.glad, p.serious, p.brows];
    values.forEach((v, i) => assert.ok(Math.abs(v - is[i]) < 2e-6, `${t} s, ${i}: ${is[i]}, before ${v}`));
  }
});

test("each chosen reaction is seen at its moment, stays and goes", () => {
  const middle = (v: number[]) => [...v].sort((a, b) => a - b)[v.length >> 1];
  const seen: [string, (p: Pose) => number, number, object?][] = [["nod", (p) => p.down, 2], ["double_nod", (p) => p.down, 2], ["slow_lids", (p) => p.lids, 0.95], ["brow_raise", (p) => p.brows, 0.5], ["warm_smile", (p) => p.glad, 0.6],
    ["soft_concern", (p) => p.serious, 0.5], ["brief_surprise", (p) => p.brows, 0.6], ["head_tilt", (p) => Math.abs(p.tilt), 1.4], ["firm", (p) => p.serious, 0.3]];
  for (const [name, of, least, more] of seen) {
    const many = Array.from({ length: 40 }, (_, i) => {
      const x = shows(name, more, undefined, 11 + 97 * i), base = of(x[5 * RATE - 1]);
      return [Math.max(...from(x, 5, 6.1).map((p) => of(p) - base)), Math.abs(of(x[9 * RATE]) - base), Math.max(...from(x, 5, 5.07).map((p) => Math.abs(of(p) - base)))];
    });
    assert.ok(middle(many.map((m) => m[0])) > least * 0.8, `${name}: ${middle(many.map((m) => m[0]))}`);
    assert.ok(middle(many.map((m) => m[1])) < Math.max(0.5, least * 0.5), `${name} stays for ever: ${middle(many.map((m) => m[1]))}`);
    assert.ok(middle(many.map((m) => m[2])) < least * 0.45, `${name} comes with a jerk`);
  }
});

test("still: for that time nothing begins, and he is no photo", () => {
  for (const seed of SEEDS) {
    const x = from(shows("still", { hold_ms: 2500 }, undefined, seed), 5, 8);
    assert.ok(nods(x).length === 0 && x.every((p) => p.glad === 0 && p.brows === 0));
    assert.ok(new Set(x.map((p) => p.breath)).size > 60);
  }
});

test("a deliberate reaction is never drawn beside the live face, nor one for the wrong side of the talk", () => {
  for (const seed of SEEDS) for (const name of shared.reactions as string[]) {
    for (const [phase, now] of [["listening", is("speaking", true)], ["speaking", is("speaking", true)], ["listening", is("speaking")], ["speaking", listens]] as [string, Now][]) {
      const with_ = run(9, () => now, [CHOSEN, [5, does(name, { phase })]], seed), without = run(9, () => now, [CHOSEN], seed);
      assert.deepEqual(with_, without, `${name} ${phase}`);
    }
  }
});

test("where only his voice is heard, a reaction to his own words is seen on the still picture, and it is smaller", () => {
  const speaks = (t: number) => (t < 2 ? listens : is("speaking"));
  for (const seed of SEEDS) {
    const x = shows("warm_smile", { phase: "speaking", emotion: "glad" }, speaks, seed), top = Math.max(...from(x, 5, 6.5).map((p) => p.glad));
    assert.ok(top > 0.2 && top <= 0.45, `${top}`);
    const cut = run(12, speaks, [CHOSEN, [5, does("warm_smile", { phase: "speaking", hold_ms: 6000 })], [6, { type: "cut", turn: 1 }]], seed);
    assert.ok(cut[7 * RATE].glad < 0.05 && most(steps(cut.map((p) => p.glad))) < 0.1, "cut off: it goes at once, but softly");
  }
});

test("one large movement at a time: of five at once only the first, and no second nod within 2.6 s", () => {
  for (const seed of SEEDS) {
    const five = ["head_tilt", "nod", "double_nod", "brief_surprise", "nod"].map((n, i) => [5 + i * 0.1, does(n, { attack_ms: 600, hold_ms: 900 })] as [number, Cue]);
    assert.deepEqual(run(12, () => listens, [CHOSEN, ...five], seed), run(12, () => listens, [CHOSEN, five[0]], seed).map((p) => p));
    const nodding = run(20, () => listens, [CHOSEN, ...Array.from({ length: 25 }, (_, i) => [5 + i * 0.5, does("nod")] as [number, Cue])], seed);
    assert.ok(nods(nodding).length <= 15 / 2.6 + 1, `${nods(nodding)}`);
  }
});

test("when he turns away to think in the middle of a large movement, only his eyes go", () => {
  for (const seed of SEEDS) {
    const x = run(9, (t) => (t < 5.3 ? listens : is("thinking")), [CHOSEN, [5, does("head_tilt", { attack_ms: 600, hold_ms: 1500 })]], seed);
    assert.ok(most(steps(from(x, 5, 6.5).map((p) => p.tilt))) < 0.35 && most(from(x, 5.4, 6).map((p) => p.lookX)) > 0.05);
  }
});

test("by himself: if the words bring nothing he nods a little later, never with a smile or brows, and not beside a chosen one", () => {
  let nodded = 0;
  for (let seed = 1; seed <= 60; seed++) {
    const alone = run(8, () => listens, [CHOSEN, [2, { type: "speech" }], [5, { type: "pause", spokeS: 2.8 }]], seed * 131);
    nodded += nods(from(alone, 5, 7)).length ? 1 : 0;
    assert.ok(from(alone, 5, 7.5).every((p) => p.brows === 0 && p.glad === 0));
    const both = run(8, () => listens, [CHOSEN, [2, { type: "speech" }], [5, { type: "pause", spokeS: 2.8 }], [5.3, does("soft_concern", { emotion: "serious", hold_ms: 2000 })]], seed * 131);
    assert.equal(nods(from(both, 5.2, 7.4)).length, 0, "a chosen look needs no nod of his own");
  }
  assert.ok(nodded > 20 && nodded < 50, `${nodded} of 60`);
});

test("the mood of the words makes no smile of its own any more when the server chooses: the reaction knows more", () => {
  for (const seed of SEEDS) {
    const x = run(9, () => listens, [CHOSEN, [5, { type: "mood", mood: "glad" }]], seed);
    assert.equal(Math.max(...x.map((p) => p.glad)), 0);
    const now = (t: number): Now => (t < 7 ? is("thinking") : is("speaking", true));
    const kept = run(12, now, [CHOSEN, [5, { type: "mood", mood: "serious", keeps: true }]], seed);
    assert.ok(Math.abs(kept[11 * RATE].serious - 0.65) < 0.02, "the live face that begins serious still finds him so");
  }
});

test("the switch may come while he still waits for the start of the call", () => {
  const now = (t: number): Now => ({ ...listens, waits: t < 3 });
  for (const seed of SEEDS) assert.ok(Math.max(...shows("warm_smile", {}, now, seed).map((p) => p.glad)) > 0.5);
});

test("small and soft also with many reactions: no movement is large, none has a jerk", () => {
  const names = shared.reactions as string[], emotions = shared.emotions as string[];
  for (const seed of SEEDS) {
    const random = seeded(seed + 1), told: Told = [...talk(120, seed)];
    for (let t = 2; t < 118; t += 0.3 + 3 * random()) told.push([t, does(names[Math.floor(random() * names.length)], { emotion: emotions[Math.floor(random() * emotions.length)], intensity: random(), attack_ms: 130 + 600 * random(), hold_ms: 3000 * random(), release_ms: 250 + 2000 * random() })]);
    const x = run(120, () => listens, [CHOSEN, ...told.sort((a, b) => a[0] - b[0])], seed);
    assert.ok(most(x.map((p) => p.turn)) < 4.5 && most(x.map((p) => p.tilt)) < 4.2 && most(x.map((p) => p.down)) < 11, `${most(x.map((p) => p.tilt))} ${most(x.map((p) => p.down))}`);
    assert.ok(most(steps(x.map((p) => p.turn))) < 0.45 && most(steps(x.map((p) => p.tilt))) < 0.35 && most(steps(x.map((p) => p.down))) < 2.2, `${most(steps(x.map((p) => p.turn)))} ${most(steps(x.map((p) => p.tilt)))} ${most(steps(x.map((p) => p.down)))}`);
    for (const part of ["glad", "serious", "brows", "lids"] as const) assert.ok(x.every((p) => p[part] >= 0 && p[part] <= 1), part);
  }
});

// ---------- he listens while the caller speaks (docs/STRICT_INTERACTION.md, behind UAV_INTERACTION)
const LISTENS: Told[] = [[0, { type: "reacts" }], [0, { type: "listens" }]];
/** As `run`, with any number of pictures a second, and with what he says was seen. */
const live = (seconds: number, cues: Told[], now: (t: number) => Now = () => listens, seed = 7, rate = 60) => {
  const life = new Life(seeded(seed)), all = [...LISTENS, ...cues].sort((a, b) => a[0] - b[0]), x: (Pose & { t: number })[] = [], seen: [string, number][] = [];
  for (let i = 0; i < seconds * rate; i++) {
    const t = i / rate;
    while (all.length && all[0][0] <= t) life.take(all.shift()![1]);
    x.push({ ...life.step(t, now(t)), t });
    for (const s of life.shown()) seen.push([s, t]);
  }
  return { x, seen, at: (t: number) => x[Math.round(t * rate)] };
};
const onset: Cue = { type: "onset", ago: 480 };
const line = (reaction: string, clause_id: number, more: object = {}): Cue => {
  const cue = does(reaction, more) as Extract<Cue, { type: "reaction" }>;
  return { type: "reaction", what: { ...cue.what, line: 1, clause_id, attack_ms: 300, hold_ms: 2200, release_ms: 1100, intensity: 0.5, ...more } };
};

test("attentive: within 100 ms of the first loud sound something in the face has clearly changed, each time a little differently and without a jump", () => {
  const ways = new Set<string>(), late: number[] = [];
  for (const seed of SEEDS) for (const at of [4, 6.3, 9.1]) {
    const a = live(12, [[at, onset], [at + 0.3, { type: "speech" }]], undefined, seed), b = live(12, [], undefined, seed), t = at + 0.1;
    late.push(a.seen.find(([what]) => what === "attentive")![1] - at);
    assert.ok(a.at(t).brows - b.at(t).brows > 0.12, `${seed}: ${a.at(t).brows - b.at(t).brows}`);
    assert.ok(Math.hypot(a.at(t).lookX, a.at(t).lookY) < 0.45, "his eyes are on the caller");
    const now = a.at(at + 0.35), plain = b.at(at + 0.35);
    ways.add([now.down - plain.down, now.turn - plain.turn, now.tilt - plain.tilt].map((v) => Math.round(v)).join());
    for (const k of ["down", "turn", "tilt"] as const) assert.ok(most(steps(a.x.filter((p) => p.t > at - 0.1 && p.t < at + 1).map((p) => p[k]))) < 0.3, `${k} jumps`);
    assert.ok(most(steps(a.x.filter((p) => p.t > at - 0.1 && p.t < at + 1).map((p) => p.brows))) < 0.16);
  }
  assert.ok(ways.size >= 4, [...ways].join(" | "));
  assert.ok(Math.max(...late) <= 0.07, String(Math.max(...late)));
});

test("attentive: nothing came of the sound, so he is calm again within a second; while the caller goes on he keeps some of it", () => {
  const nothing = live(9, [[4, onset], [4.4, { type: "calm" }]]), plain = live(9, []), story = live(9, [[4, onset], [4.2, { type: "speech" }]]);
  assert.ok(nothing.at(5.6).brows - plain.at(5.6).brows < 0.02);
  const kept = story.at(7).brows;
  assert.ok(kept > 0.05 && kept < 0.3, String(kept));
});

test("focused: no smile, brows lower, eyes narrower, a little nearer; its beginning is seen well before the 300 ms are over", () => {
  const a = live(12, [[5, line("warm_smile", 0)], [6.2, line("focused", 1, { emotion: "neutral" })]]), b = live(12, []);
  assert.ok(a.at(5.9).glad > 0.5);
  const then = a.at(7.2);
  assert.ok(then.glad < 0.02 && then.brows < 0.1 && then.lower! > 0.5 && then.serious > 0.2 && then.serious < 0.6, JSON.stringify(then));
  assert.ok(a.x.filter((p) => p.t > 6.8 && p.t < 8).every((p) => p.lids >= 0.07));
  assert.ok(then.down + 4 * then.lean > b.at(7.2).down + 4 * b.at(7.2).lean + 0.4);
  const t = a.seen.find(([what]) => what === "1/1/focused")![1] - 6.2;
  assert.ok(t <= 0.12, String(t));
  for (let i = 1; i < a.x.length; i++) if (a.x[i].t > 6.2 && a.x[i].t < 7) assert.ok(a.x[i].glad <= a.x[i - 1].glad + 1e-9, "the smile only goes");
  assert.ok(!a.at(11.5).lower && a.at(11.5).serious < 0.4, "and it goes again");
});

test("taken back: from that clause on it goes within about 300 ms, softly; an earlier one stays", () => {
  const back = live(9, [[5, line("warm_smile", 1)], [6, { type: "off", line: 1, from: 1 }]]);
  assert.ok(back.at(5.95).glad > 0.5 && back.at(6.4).glad < 0.02);
  assert.ok(most(steps(back.x.filter((p) => p.t > 5.9).map((p) => p.glad))) < 0.1);
  for (const off of [{ type: "off", line: 1, from: 2 }, { type: "off", line: 2, from: 0 }] as Cue[]) assert.ok(live(9, [[5, line("warm_smile", 1)], [6, off]]).at(6.4).glad > 0.5);
  const nod = live(9, [[5, line("nod", 1, { attack_ms: 300, hold_ms: 0, release_ms: 400 })], [5.15, { type: "off", line: 1, from: 0 }]]), plain = live(9, []);
  assert.ok(Math.abs(nod.at(5.5).down - plain.at(5.5).down) < 0.2);
});

test("still, sent on purpose: nothing of his own in that time, also when the caller pauses", () => {
  const a = live(12, [[4, onset], [4.2, { type: "speech" }], [5, line("still", 0, { hold_ms: 2000 })], [5.3, { type: "pause", spokeS: 2 }]]);
  const x = a.x.filter((p) => p.t > 5.1 && p.t < 8.3);
  assert.equal(x.flatMap((p, i) => (i >= 12 && p.down - x[i - 12].down > 1 ? [p.t] : [])).length, 0);
});

test("interrupted: he looks attentive within 0.2 s of the end of his lips, and a prepared answer that is thrown away takes no look from him", () => {
  const now = (t: number): Now => (t < 3 ? is("speaking", true) : listens);
  const a = live(6, [[2.98, { type: "stopped" }]], now), b = live(6, [], now);
  assert.ok(a.at(3.2).brows > 0.15 && b.at(3.2).brows < 0.01);
  assert.ok(a.seen.some(([what, t]) => what === "attentive" && t <= 3.12), JSON.stringify(a.seen));
  assert.ok(live(9, [[5, line("warm_smile", 1)], [5.6, { type: "cut", turn: 1 }]]).at(6.2).glad > 0.5);
});

test("with all of it nothing is large and nothing jerks, and no picture comes while the live face speaks", () => {
  const words = ["warm_smile", "focused", "nod", "brow_raise", "soft_concern", "head_tilt", "firm", "slow_lids", "still"];
  for (const seed of SEEDS) {
    const r = seeded(seed + 1), cues: Told[] = [];
    for (let t = 2, n = 0; t < 110; t += 0.7 + 1.5 * r(), n++) cues.push([t, r() < 0.25 ? onset : r() < 0.15 ? { type: "off", line: 1, from: 0 } : line(words[Math.floor(r() * words.length)], n)]);
    const { x } = live(115, cues, undefined, seed, 30);
    for (const [k, large, step] of [["down", 11, 2.2], ["turn", 5.5, 0.9], ["tilt", 5.2, 0.8]] as const) {
      assert.ok(most(x.map((p) => p[k])) < large, `${k} ${most(x.map((p) => p[k]))}`);
      assert.ok(most(steps(x.map((p) => p[k]))) < step, `${k} jumps ${most(steps(x.map((p) => p[k])))}`);
    }
    assert.ok(x.every((p) => p.glad >= 0 && p.glad <= 1 && p.serious >= 0 && p.serious <= 1 && p.brows >= 0 && p.brows <= 1 && !(p.lower! < 0 || p.lower! > 1) && p.lids >= 0 && p.lids <= 1));
    assert.deepEqual(live(6, [[2, onset], [3, line("warm_smile", 0)]], () => is("speaking", true), seed).seen, []);
  }
});

test("he is attentive already when the voice comes: that is told at once, not with the next change of his face", () => {
  for (let seed = 1; seed < 40; seed++) for (const calm of [false, true]) {
    let s = seed * 7919, t = 1;
    const life = new Life(() => (s = (s * 16807) % 2147483647) / 2147483647), seen: number[] = [];
    const step = (n: number) => { for (let i = 0; i < n; i++) life.step((t += 1 / 30), { speaking: false, covered: false, state: "listening" }), life.shown().includes("attentive") && seen.push(t); };
    life.take({ type: "reacts" }), life.take({ type: "listens" });
    step(40);
    life.take({ type: "onset", ago: 0 }), step(9);
    if (calm) life.take({ type: "calm" }), step(3);
    const at = t;
    seen.length = 0;
    life.take({ type: "onset", ago: 0 }), step(40);
    assert.ok(seen.length && seen[0] - at < 0.11, `seed ${seed}, ${calm ? "after calm" : "twice"}: ${seen[0] && (seen[0] - at).toFixed(2)} s`);
  }
});

test("still: nothing is to be seen, so nothing is reported as seen", () => {
  const life = new Life(() => 0.5), all: string[] = [];
  life.take({ type: "reacts" }), life.take({ type: "listens" });
  for (let i = 0; i < 200; i++) {
    if (i === 60) life.take({ type: "reaction", what: { v: 1, session_id: "s", turn_id: 1, clause_id: 0, phase: "listening", reaction: "still", emotion: "neutral", intensity: 0.5, attack_ms: 200, hold_ms: 900, release_ms: 300, clock: "input", offset_samples: 0, sample_rate: 16000, expires_ms: 1500, confidence: 0.8, source: "words", line: 1, rev: 1, stable: 0 } });
    if (i === 100) life.take({ type: "onset", ago: 0 });
    life.step(1 + i / 30, { speaking: false, covered: false, state: "listening" });
    all.push(...life.shown());
  }
  assert.deepEqual(all, ["attentive"]);
});
