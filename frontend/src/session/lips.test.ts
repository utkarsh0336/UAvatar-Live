import assert from "node:assert/strict";
import { test } from "node:test";
import { FPS, FREEZE_S, LATE_S, Lips, Sound, mayPlay, quietest } from "./lips.ts";

/** An answer of `seconds` on a screen of 60 pictures a second. `comes(k)`: when picture k is there, in seconds of the voice. */
function play(seconds: number, comes: (k: number) => number, from = 0) {
  const lips = new Lips(from), drawn: { at: number; k: number }[] = [], on: { at: number; on: boolean }[] = [];
  const total = Math.ceil(seconds * FPS), when = Array.from({ length: total }, (_, k) => comes(k));
  for (let at = 0; at < seconds - 1e-3; at += 1 / 60) {
    let newest = -1;
    for (let k = 0; k < total; k++) if (when[k] <= at) newest = k;
    const k = lips.step(at, (n) => n >= 0 && n < total && when[n] <= at, newest);
    if (k !== null) drawn.push({ at, k });
    if (on.at(-1)?.on !== lips.on) on.push({ at, on: lips.on });
  }
  return { drawn, on, late: lips.late, most: Math.max(0, ...drawn.map((d) => d.at - d.k / FPS)), comes: on.filter((x) => x.on).length };
}
/** As the face server sends: 28 at once, the first `start` s after the voice began, a batch in 1.01 s, and batch `n` held up by `more[n]` s. */
const batches = (start: number, more: number[] = []) => (k: number) => start + 1.01 * Math.floor(k / 28) + (more[Math.floor(k / 28)] ?? 0);

test("pictures in time: every one is drawn, in order, with its sound", () => {
  const p = play(5, batches(0));
  assert.deepEqual(p.drawn.map((d) => d.k), Array.from({ length: 125 }, (_, i) => i));
  assert.ok(p.most < 1 / FPS + 1 / 60, String(p.most));
  assert.equal(p.late, 0);
});

test("the mixed pictures at the beginning are left out where they would be a second face", () => {
  const p = play(3, batches(0), 6);
  assert.equal(p.drawn[0].k, 6);
  assert.equal(p.late, 0);
});

test("a mouth behind the voice is never shown, however the pictures come", () => {
  for (const comes of [batches(0.3), batches(0.9), batches(2.5), batches(0, [0, 0.9]), (k: number) => 0.4 + k / FPS, (k: number) => 2 + k / FPS, (k: number) => k / 20]) {
    for (const from of [0, 6]) {
      const p = play(8, comes, from);
      assert.ok(p.most < LATE_S, `${p.most}`);
      assert.ok(p.drawn.every((d, i) => i === 0 || d.k > p.drawn[i - 1].k));
    }
  }
});

test("as in the call of 30 December: the pictures stay 2 s behind, so the face rests, and the voice is not disturbed", () => {
  const p = play(7, (k) => 2 + k / FPS);
  assert.equal(p.drawn.length, 0);
  assert.equal(p.comes, 0);
});

test("a pause in the line: the last picture stands for a moment, then the face rests, then the lips are back and stay", () => {
  const p = play(7, batches(0, [0, 0.9])), gone = p.on.find((x) => !x.on && x.at > 0)!, back = p.on.at(-1)!;
  assert.ok(gone.at > 27 / FPS + FREEZE_S && gone.at < 27 / FPS + FREEZE_S + 0.05, String(gone.at));
  assert.ok(back.on && back.at < 2.1, String(back.at));
  assert.equal(p.comes, 2);
  assert.ok(p.drawn.filter((d) => d.at > back.at).length > (7 - back.at) * FPS - 3);
});

test("a short pause does not send the lips away", () => {
  assert.equal(play(6, batches(0, [0, 0.4])).comes, 1);
});

test("too late at the beginning: the lips do not come and go with every batch, they join when they can stay", () => {
  for (const start of [0.7, 0.9, 1.4]) assert.ok(play(12, batches(start)).comes <= 1, String(start));
  const p = play(12, batches(0.9)), first = p.on.find((x) => x.on)!;
  assert.ok(first.at > 3 && first.at < 9, String(first.at)); // the face server draws a little faster than the voice speaks
});

test("a slow line that brings each picture just in time: the lips join after a second without a gap", () => {
  const p = play(8, (k) => (k < 50 ? 3 : k / FPS));
  assert.ok(p.on.some((x) => x.on && x.at > 2.9 && x.at < 4.2), JSON.stringify(p.on));
});

test("what is heard is counted in the sound: a pause between two pieces does not count, and nothing is heard after the last one", () => {
  const sound = new Sound();
  assert.equal(sound.heard(5), null);
  sound.add(10, 2);
  sound.add(12, 1);
  sound.add(14.5, 3); // 1.5 s late
  const heard = (now: number) => { const h = sound.heard(now); return h && [h.at, h.quiet].map((x) => Math.round(x * 1000) / 1000); };
  assert.deepEqual([9.9, 10, 11, 12.5, 13, 14, 14.5, 15.5, 17.5, 19].map(heard), [null, [0, 0], [1, 0], [2.5, 0], [3, 0], [3, 1], [3, 0], [4, 0], [6, 0], [6, 1.5]]);
  sound.cut(14.5); // the end of the call: the sentences after this one are left out
  assert.deepEqual(heard(16), [3, 3]);
});

test("nothing is heard for long: the face rests, and its lips are back with the sound when their pictures are there", () => {
  const lips = new Lips(), has = (k: number) => k < 200;
  for (let at = 0; at < 1.98; at += 1 / 60) lips.step(at, has, 199);
  assert.ok(lips.on);
  assert.equal(lips.step(2, has, 199, FREEZE_S - 0.1), 50);
  assert.ok(lips.on);
  assert.equal(lips.step(2, has, 199, FREEZE_S + 0.01), null);
  assert.ok(!lips.on);
  assert.equal(lips.step(2.05, has, 199), 51);
  assert.ok(lips.on);
});

test("a picture that is not there while nothing is heard is not a late one", () => {
  const lips = new Lips();
  lips.step(1, (k) => k < 20, 19, 0.2);
  assert.equal(lips.late, 0);
  lips.step(1, (k) => k < 20, 19);
  assert.equal(lips.late, 1);
});

test("the voice stops where it is quiet, and only as far as there are pictures", () => {
  const pcm = new Int16Array(5 * 24000).fill(3000);
  pcm.fill(2, 0.95 * 24000, 1.0 * 24000);
  assert.ok(Math.abs(quietest(pcm, 0.7 * 24000, 1.12 * 24000) / 24000 - 0.975) < 0.02);
  assert.ok(Math.abs(mayPlay(pcm, 1.12, 0, 0.4) / 24000 - 0.975) < 0.02);
  assert.equal(mayPlay(pcm, 0.3, 0, 0.4), 0); // to begin it needs more
  assert.equal(mayPlay(pcm, 0.45, 1, 0), 0);  // enough is still to be heard: no small parts
  assert.ok(mayPlay(pcm, 0.45, 0.2, 0) > 0);  // the end of what is heard comes near
  assert.equal(mayPlay(pcm, 5, 0, 0.4), pcm.length);
  for (let room = 0; room < 5; room += 0.07) assert.ok(mayPlay(pcm, room, 0, 0) / 24000 <= room + 1e-6);
});

test("after a pause of voice and pictures together the lips are there again with the first word", () => {
  const lips = new Lips(), has = (k: number) => k < 28;
  for (let at = 0; at < 1; at += 1 / 60) lips.step(at, has, 27);
  assert.equal(lips.on, true);
  lips.step(1, has, 27, FREEZE_S + 0.1);
  assert.equal(lips.on, false);
  assert.equal(lips.step(1, (k) => k < 30, 29), 25); // only a few lie ready
  assert.equal(lips.on, true);
});
