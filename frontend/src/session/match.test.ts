import assert from "node:assert/strict";
import { test } from "node:test";
import { colours, fine, headAway, MOST, sharpness, toward } from "./match.ts";

const N = 64;
/** A made-up photo: a light wall, a dark jacket, a face. */
const photo = (x: number, y: number) => (y > 44 + 6 * Math.cos((x - 32) / 10) ? [28, 33, 56] : (x - 32) ** 2 + (y - 24) ** 2 < 300 ? [205, 160, 135] : [150 + x / 2, 170 + x / 3, 185 + y / 3]);
const picture = (at: (x: number, y: number) => number[], change: (v: number, c: number) => number = (v) => v) =>
  Uint8ClampedArray.from({ length: 4 * N * N }, (_, i) => (i % 4 === 3 ? 255 : change(at((i >> 2) % N, Math.floor((i >> 2) / N))[i % 4], i % 4)));
const PHOTO = picture(photo);
const after = (live: Uint8ClampedArray, look: { gain: number[]; offset: number[] }) => {
  const far = [0, 0, 0];
  for (let i = 0; i < live.length; i++) if (i % 4 < 3) far[i % 4] += live[i] * look.gain[i % 4] + look.offset[i % 4] - PHOTO[i];
  return far.map((x) => Math.abs(x) / N / N);
};

test("a live picture that is redder and darker gets the colours of the photo back", () => {
  const live = picture(photo, (v, c) => v * (c ? 0.94 : 0.996) + (c === 2 ? 4 : 0)), look = colours(live, PHOTO)!;
  assert.ok(after(live, look).every((x) => x < 1), String(after(live, look)));
  assert.ok(Math.abs(look.gain[1] - 1 / 0.94) < 0.02, String(look.gain));
});

test("the same picture stays as it is", () => {
  const look = colours(PHOTO, PHOTO)!;
  assert.ok(look.gain.every((g) => Math.abs(g - 1) < 1e-3) && look.offset.every((o) => Math.abs(o) < 0.1));
});

test("a head that moved and a shoulder that rose do not count as a colour", () => {
  const live = picture((x, y) => (x > 50 && y > 30 ? [28, 33, 56] : photo(x - 3, y + 2)), (v) => v * 0.95), look = colours(live, PHOTO)!;
  assert.ok(look.gain.every((g) => Math.abs(g - 1 / 0.95) < 0.03), String(look.gain));
});

test("no more than a little: a dark room is not made day, and another picture is left alone", () => {
  const dim = colours(picture(photo, (v) => v * 0.8), PHOTO)!;
  assert.ok(dim.gain.every((g) => g <= 1 + MOST.gain) && dim.offset.every((o) => o <= MOST.offset));
  for (const at of [() => [30, 180, 60], () => [20, 60, 200], (x: number, y: number) => ((x >> 3) + (y >> 3)) % 2 ? [240, 240, 240] : [10, 10, 10]]) assert.equal(colours(picture(at), PHOTO), null);
});

test("fine detail: a soft picture gets as much as the photo has, one that is too hard loses some, and there are limits", () => {
  const S = 64, light = (much: number) => Float32Array.from({ length: S * S }, (_, i) => 120 + much * 30 * Math.sin((i % S) * 1.9) * Math.sin(Math.floor(i / S) * 1.7)), more = light(0.5).map((v) => 0.8 * (v - 120));
  const goal = fine(light(1), S, S), soft = light(0.5), s = sharpness(soft, more, S, S, goal);
  assert.ok(Math.abs(fine(soft.map((v, i) => v + s * more[i]), S, S) / goal - 1) < 0.01, String(s));
  assert.ok(sharpness(light(1), more, S, S, fine(light(0.9), S, S)) < 0);
  assert.equal(sharpness(light(1), more, S, S, 0), MOST.soft);
  assert.ok(Math.abs(sharpness(soft, more, S, S, fine(soft, S, S))) < 1e-6);
  assert.equal(sharpness(soft, more, S, S, 1e6), MOST.sharp);
  assert.equal(sharpness(soft, new Float32Array(S * S), S, S, goal), 0); // only noise: nothing to add
});

test("it goes there slowly", () => {
  assert.deepEqual(toward([1, 0], [1.1, 10], 0), [1, 0]);
  assert.deepEqual(toward([1, 0], [2, 10], 1), [2, 10]);
  assert.ok(Math.abs(toward([1], [1.1], 0.01)[0] - 1.001) < 1e-9);
});

test("where the head is: a small way is found, whatever eyes, mouth and light do", () => {
  const face = (x: number, y: number) => { // a soft head with hair, as small as the page looks at it
    const r = Math.hypot((x - 32) / 15, (y - 22) / 18), hair = 1 / (1 + Math.exp((y - 12 + (x - 32) ** 2 / 60) * 1.5)), on = 1 / (1 + Math.exp((r - 1) * 12));
    const v = 200 * (1 - on) + on * (170 - 110 * hair);
    return [v, v, v];
  };
  const calm = picture(face);
  for (const [x, y] of [[0, 0], [0.4, 0], [-0.6, 0.3], [0.9, -0.5]]) {
    const live = picture((a, b) => (Math.abs(a - 32) < 9 && Math.abs(b - 20) < 3 || Math.hypot((a - 32) / 7, (b - 30) / 4) < 1 ? [40, 40, 40] : face(a - x, b - y)), (v) => v * 0.95 + 4);
    const away = headAway(live, calm);
    assert.ok(Math.hypot(away.x * N - x, away.y * N - y) < 0.2, `${x}, ${y}: ${away.x * N}, ${away.y * N}`);
  }
});
