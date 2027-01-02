import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { FPS } from "./lips.ts";
import { FRAME_MAGIC, LiveAvatarPlayer, MIXED_FRAMES } from "./liveAvatar.ts";
import type { Match } from "./match.ts";

/** A page in numbers: a clock, pictures that can be counted, and a screen that draws only while it is seen. */
let clock = 0, open = 0, most = 0, waiting: (() => void)[] = [], state = "running";
const page = {
  document: { createElement: () => ({ dataset: {}, setAttribute() {}, getContext: () => ({ drawImage: (b: Picture) => { drawn = b; }, fillRect() {}, clearRect() {} }), clientWidth: 100, clientHeight: 100 }) },
  requestAnimationFrame: (f: () => void) => waiting.push(f),
  cancelAnimationFrame: () => { waiting = []; },
  createImageBitmap: async (b: Blob) => new Picture(new Uint8Array(await b.arrayBuffer())[1]),
};
class Picture {
  width = 100;
  height = 100;
  private closed = false;
  readonly k: number;
  constructor(k: number) {
    this.k = k;
    most = Math.max(most, ++open);
  }
  close() {
    assert.ok(!this.closed, "closed once");
    this.closed = true;
    open--;
  }
}
let drawn: Picture | null = null;
Object.assign(globalThis, page);
const audio = { get currentTime() { return clock; }, get state() { return state; }, baseLatency: 0 } as unknown as AudioContext;
const settled = () => new Promise((r) => setImmediate(r));
beforeEach(() => { clock = open = most = 0; waiting = []; state = "running"; drawn = null; });

/** Like the server: a JPEG with its place in front; here its second byte is its number (up to 255). */
function frame(turn: number, k: number, kind = 1): ArrayBuffer {
  const buf = new ArrayBuffer(24), v = new DataView(buf);
  v.setUint32(0, FRAME_MAGIC, true);
  v.setUint8(4, kind);
  v.setUint32(5, turn, true);
  v.setUint32(9, k, true);
  v.setUint8(17, 0xff);
  v.setUint8(18, k);
  return buf;
}

/** One answer: its pieces of sound [comes at, seconds], its pictures as soon as `due(k)` says. -> every picture on the screen with what was heard then. */
async function answer(p: LiveAvatarPlayer, turn: number, pieces: [number, number][], due: (k: number) => number, seen: (t: number) => boolean = () => true) {
  const from = clock, total = Math.ceil(pieces.reduce((s, [, n]) => s + n, 0) * FPS), shown: { k: number; heard: number }[] = [];
  let next = 0, end = 0, k = 0, before = 0;
  const heard: [number, number, number][] = []; // begins, seconds, seconds of the answer before it
  p.noteAudioArrival(turn, 1);
  p.release(turn, "frame");
  for (;; clock += 1 / 60) {
    const t = clock - from;
    while (next < pieces.length && pieces[next][0] <= t) {
      const at = next ? Math.max(end, clock) : clock, s = pieces[next][1];
      p.sounds(turn, at, s, next === 0);
      heard.push([at, s, before]);
      end = at + s;
      before += s;
      next++;
    }
    while (k < total && due(k) <= t) p.onFrame(frame(turn, k++));
    await settled();
    if (next === pieces.length && clock >= end) break;
    if (!seen(t)) continue;
    drawn = null;
    const now = waiting;
    waiting = [];
    now.forEach((f) => f());
    const piece = heard.findLast(([at]) => at <= clock)!;
    if (drawn && p.canvas.dataset.lips === "on") shown.push({ k: (drawn as Picture).k, heard: piece[2] + Math.min(clock - piece[0], piece[1]) });
  }
  p.endTurn(turn);
  return { shown, total };
}
const player = () => {
  const p = new LiveAvatarPlayer(() => audio, () => undefined);
  p.enable("");
  return p;
};
const off = (shown: { k: number; heard: number }[]) => shown.map((x) => (x.heard - x.k / FPS) * 1000); // below 0: the lips are early
const batches = (k: number) => Math.floor(k / 28) * 1.01 - 0.001;

test("a normal answer: every picture is shown with its sound, and none is left open", async () => {
  const p = player(), a = await answer(p, 1, [[0, 5]], batches);
  assert.deepEqual(a.shown.map((x) => x.k), Array.from({ length: a.total }, (_, k) => k));
  assert.ok(off(a.shown).every((ms) => ms > -1 && ms < 60));
  assert.equal(open, 0);
});

test("the page has a resting picture of its own: his face comes out of it and goes back into it, and the page hears of it when he is there", async (t) => {
  t.mock.method(performance, "now", () => clock * 1000);
  /** `first`, `begins`: so far lies his head from the resting one in the first picture and in the first one that is not mixed. `way`: he may be bent. `wait`: his first picture comes after so many seconds. */
  const call = async (first: number, begins: number, way: boolean, wait = 0.4) => {
    const p = player(), told: string[] = [], bent: number[] = [];
    p.from = MIXED_FRAMES;
    p.onFace = (face) => told.push(face);
    p.match = { dress: (b: Picture) => b, away: (b: Picture) => ({ x: b.k === 0 ? first : begins, y: 0 }), way: () => (way ? new Float32Array(2) : null), learn() {}, dispose() {},
      between: (b: Picture, _: unknown, much: number) => (bent.push(much), b) } as unknown as Match;
    const a = await answer(p, 1, [[wait, 2]], (k) => wait + batches(k)), atEnd = { begins: a.shown[0].k, comes: bent[0] === 0, goes: "melts" in p.canvas.dataset, told: told.join() };
    bent.length = 0;
    for (; "melts" in p.canvas.dataset && clock < 9; clock += 1 / 60) {
      const now = waiting;
      waiting = [];
      now.forEach((f) => f());
    }
    assert.ok(bent.every((m, i) => i === 0 || m <= bent[i - 1]) && (!way || bent.at(-1) === 0), "all the way to the photo");
    return { ...atEnd, told: `${atEnd.told}|${told.join()}` };
  };
  assert.deepEqual(await call(0.001, 0.006, true), { begins: 0, comes: false, goes: true, told: "soon,on|soon,on,off" }); // he begins where the photo is
  assert.deepEqual(await call(0.02, 0.02, true), { begins: 6, comes: true, goes: true, told: "soon,on|soon,on,off" });    // he begins elsewhere
  assert.deepEqual(await call(0.001, 0.006, true, 0.1), { begins: 3, comes: false, goes: true, told: "soon,on|soon,on,off" }); // so soon that the listening face is not back yet: as soon as it is
  assert.deepEqual(await call(0.02, 0.02, false), { begins: 6, comes: false, goes: false, told: "soon,on,off|soon,on,off" }); // another picture: at once, as before
});

test("after a pause in the sound the lips are neither early nor late", async () => {
  for (const pause of [0.3, 0.8, 1.5]) {
    const a = await answer(player(), 1, [[0, 2], [2 + pause, 6]], (k) => (k < 50 ? 0 : 2 + pause));
    assert.ok(a.shown.filter((x) => x.k > 50).length > 100, `${pause}: he speaks with lips after it`);
    const worst = off(a.shown);
    assert.ok(Math.min(...worst) > -20 && Math.max(...worst) < 120, `${pause} s: ${Math.min(...worst)} to ${Math.max(...worst)} ms`);
  }
});

test("a hidden tab: only the pictures of what is still to be heard are kept, and nothing after the answer", async () => {
  const p = player();
  for (let turn = 1; turn <= 3; turn++) {
    const a = await answer(p, turn, [[0, 9]], (k) => k / FPS - 1, () => false);
    assert.equal(a.shown.length, 0);
    assert.equal(open, 0);
  }
  assert.ok(most <= 32, `${most} at once`);
});

test("the tab is seen again in the middle of an answer: the lips are there, with the sound", async () => {
  const a = await answer(player(), 1, [[0, 9]], (k) => k / FPS - 1, (t) => t < 2 || t > 5);
  assert.ok(a.shown.filter((x) => x.heard > 5).length > 90);
  assert.ok(off(a.shown).every((ms) => ms > -1 && ms < 60));
});

test("a slow line: pictures that come after their sound do not pile up", async () => {
  const p = player();
  for (let turn = 1; turn <= 3; turn++) await answer(p, turn, [[0, 8]], (k) => k / FPS + 3);
  assert.equal(open, 0);
  assert.ok(most <= 3, `${most} at once`);
  p.onFrame(frame(3, 199)); // and one that comes after the answer
  await settled();
  assert.equal(open, 0);
});

test("the sound is stopped by a phone call: the face rests, and no more than a few pictures wait", async () => {
  const p = player();
  p.sounds(1, 0, 9, true);
  for (let k = 0; k < 10; k++) p.onFrame(frame(1, k));
  await settled();
  clock = 0.2;
  waiting.splice(0).forEach((f) => f());
  assert.equal(p.canvas.dataset.lips, "on");
  state = "interrupted";
  waiting.splice(0).forEach((f) => f());
  assert.equal(p.canvas.dataset.lips, "off");
  for (let k = 10; k < 220; k++) p.onFrame(frame(1, k));
  await settled();
  assert.ok(open <= 51, String(open));
  p.stopTurn(1);
  assert.equal(open, 0);
});

test("the end of the call: nothing stays, not even a picture that was still being unpacked", async () => {
  const p = player();
  p.onFrame(frame(0, 0, 0));
  await settled();
  p.sounds(1, 0, 5, true);
  p.onFrame(frame(1, 5));
  await settled();
  assert.equal(open, 2);
  p.onFrame(frame(1, 6));
  p.dispose();
  await settled();
  assert.equal(open, 0);
});

test("he has finished and listens: first the pictures after the last word, then the mouth, then the head, and he never stands still; whoever speaks meanwhile has him at once", async (t) => {
  t.mock.method(performance, "now", () => clock * 1000);
  /** `tail`: so many pictures come after the last word. `speaks`: the caller begins so many seconds after it. */
  const call = async (tail: number, speaks = Infinity) => {
    const p = player(), told: [string, number][] = [], bent: { ms: number; head: number; lips: number }[] = [], after: number[] = [];
    let cue: (c: { type: string }) => void = () => undefined, at = Infinity;
    Object.assign(p, { from: MIXED_FRAMES, quick: true, cues: { under: null, on: (f: typeof cue) => ((cue = f), () => (cue = () => undefined)) } });
    p.onFace = (face) => told.push([face, (clock - at) * 1000]);
    p.match = { bends: true, dress: (b: Picture) => b, away: () => ({ x: 0.001, y: 0 }), way: () => new Float32Array(2), ends() {}, learn() {}, dispose() {}, mayBend() {},
      between: (b: Picture, _: unknown, head: number, lips = head) => (clock >= at && bent.push({ ms: (clock - at) * 1000, head, lips }), b) } as unknown as Match;
    const ends = p.endTurn.bind(p);
    p.endTurn = (turn) => { for (let i = 0; i < tail; i++) p.onFrame(frame(turn, 50 + i)); void settled().then(() => { at = clock; drawn = null; ends(turn); if (drawn && (drawn as Picture).k >= 50) after.push((drawn as Picture).k); }); };
    await answer(p, 1, [[0.4, 2]], (k) => 0.4 + batches(k));
    await settled();
    for (let i = 0, said = false; i < 120; i++, clock += 1 / 60) {
      if (!said && clock - at >= speaks) (said = true), cue({ type: "speech" });
      drawn = null;
      const now = waiting;
      waiting = [];
      now.forEach((f) => f());
      if (drawn && (drawn as Picture).k >= 50 && !bent.length) after.push((drawn as Picture).k);
      await settled();
    }
    assert.equal(open, 0, "no picture is left open");
    assert.ok(!("melts" in p.canvas.dataset));
    assert.ok(bent.every((b, i) => b.lips <= b.head + 1e-9 && (!i || b.head <= bent[i - 1].head)) && bent.at(-1)!.head === 0, "the mouth is never behind the head, and all the way");
    return { after, bent, off: told.find(([face]) => face === "off")![1] };
  };
  const alone = await call(0), drawnAfter = await call(20), spoken = await call(0, 0.2), early = await call(20, 0.1);
  assert.ok(alone.bent[0].ms < 20 && alone.bent.at(-1)!.ms > 700 && alone.bent.at(-1)!.ms < 1000);
  assert.ok(alone.bent.find((b) => b.lips < 0.1)!.ms < 300, "the mouth is closed long before the head rests");
  assert.ok(alone.bent.every((b, i) => !i || alone.bent[i - 1].head - b.head < 0.05), "no jump of the head");
  assert.deepEqual(drawnAfter.after, Array.from({ length: 14 }, (_, k) => 50 + k)); // not more, and every one in its turn
  assert.ok(drawnAfter.bent[0].ms < 600);
  for (const x of [alone, drawnAfter]) assert.ok(x.off < 350, "his own face lives below it from the beginning on");
  assert.ok(spoken.bent.at(-1)!.ms < 200 + 160 && early.bent.at(-1)!.ms < 100 + 180, `${spoken.bent.at(-1)!.ms} ${early.bent.at(-1)!.ms}`);
});

test("interrupted: the mouth begins to close with the next picture of the screen and is closed within 100 ms, in even steps; to find the way is a part of that time", async (t) => {
  t.mock.method(performance, "now", () => clock * 1000);
  for (const own of [true, false]) for (const finds of [0.002, 0.017]) for (const [hz, draws] of [[60, 0], [30, 0], [250, 0.024], [250, 0.029]]) { // the last two: a computer without a card, where one picture takes so long to draw
    const p = player(), way = () => ((clock += finds), new Float32Array(2)), steps: [number, number][] = [];
    let at = Infinity;
    Object.assign(p, { quick: true, cues: { under: null, on: () => () => undefined } });
    if (own) p.from = MIXED_FRAMES;
    else Object.assign(p, { rest: new Picture(200), steer: { paint: (b: Picture) => b, prepare() {}, shown: () => [], step() {}, moves: false } });
    p.match = { dress: (b: Picture) => b, away: (b: Picture) => ({ x: b.k === 200 ? 0 : 0.001, y: 0 }), apart: () => 1, way, wayTo: way, ends() {}, learn() {}, dispose() {}, mayBend() {},
      between: (b: Picture, _: unknown, much: number) => (clock >= at && (clock += draws) && steps.push([(clock - at) * 1000, much]), b) } as unknown as Match;
    const turn = async (n: number) => { for (let i = 0; i < n; i++, clock += 1 / hz) { await settled(); const now = waiting; waiting = []; now.forEach((f) => f()); } };
    Object.assign(p.canvas, { width: 100, height: 100 });
    p.noteAudioArrival(1, 2);
    p.release(1, "frame");
    p.sounds(1, clock, 2, true);
    for (let k = 0; k < 50; k++) p.onFrame(frame(1, k));
    await turn(hz);
    assert.equal(p.canvas.dataset.lips, "on");
    at = clock;
    p.stopTurn(1);
    await turn(hz);
    const name = `${own ? "own" : "sent"}, ${finds * 1000} ms, ${hz} Hz, ${draws * 1000} ms to draw: ${steps.map(([ms, u]) => `${Math.round(ms)}:${u.toFixed(2)}`).join(" ")}`, closed = steps.find(([, u]) => u === 0);
    assert.ok(steps.every(([, u]) => u < 1), `no picture is drawn twice. ${name}`);
    assert.ok(steps.some(([ms, u]) => ms <= 1000 / hz + (finds + draws) * 1000 + 1 && u <= (draws ? 0.98 : 0.9)), `the next picture. ${name}`);
    const late = 500 * draws; // where a picture takes that long, the last one may come half of it later: one picture less would be a jump
    assert.ok(own ? closed && closed[0] <= 100 + 1000 / hz + late : steps.at(-1)![0] <= 100 + late, `closed. ${name}`);
    assert.ok(steps.every(([, u], i) => (i ? steps[i - 1][1] : 1) - u <= Math.max(draws ? 0.65 : 0.29, 1.35 * (1000 / hz + (i ? 0 : 1000 * finds)) / 90)), `no jump. ${name}`);
  }
});
