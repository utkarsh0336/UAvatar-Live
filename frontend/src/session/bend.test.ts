import assert from "node:assert/strict";
import { test } from "node:test";
import { FLOW, flow, quickFlow } from "./bend.ts";

const N = FLOW;
/** A made-up face before a wall with a line in it: hair, two eyes, a mouth that is open or shut. `dx`, `dy`: where the head is. */
const face = (dx: number, dy: number, open = 0) => Float32Array.from({ length: N * N }, (_, i) => {
  const wx = i % N, x = wx - 64 - dx, y = Math.floor(i / N) - 50 - dy, on = 1 / (1 + Math.exp((Math.hypot(x / 26, y / 34) - 1) * 14)), at = (a: number, b: number, r: number) => Math.exp(-(((x - a) / r) ** 2 + ((y - b) / (r / 2)) ** 2));
  const skin = 165 - 100 / (1 + Math.exp((y + 20 + x * x / 90) * 0.8)) - 90 * (at(-10, -4, 5) + at(10, -4, 5)) - 60 * at(0, 16, 10) + open * 120 * at(0, 17, 6);
  return on * skin + (1 - on) * (195 - 25 * Math.exp(-(((wx - 12) / 3) ** 2)));
});
const bent = (a: Float32Array, way: Float32Array) => a.map((_, i) => { // the nearest point is enough here
  const x = Math.round((i % N) + way[2 * i]), y = Math.round(Math.floor(i / N) + way[2 * i + 1]);
  return a[Math.min(N - 1, Math.max(0, y)) * N + Math.min(N - 1, Math.max(0, x))];
});
const unlike = (a: Float32Array, b: Float32Array) => a.reduce((s, v, i) => s + (Math.hypot((i % N - 64) / 32, (Math.floor(i / N) - 50) / 40) < 1 ? Math.abs(v - b[i]) : 0), 0) / 4021;

test("a head that is elsewhere is found and brought back, with its mouth open too; the line in the wall stays", () => {
  const photo = face(0, 0);
  for (const [dx, dy, open] of [[3, 0, 0], [-4, 2, 0], [5, 4, 1], [0, -5, 1]]) {
    const live = face(dx, dy, open), way = flow(live, photo), middle = 2 * (50 * N + 64), wall = 2 * (90 * N + 12);
    assert.ok(Math.hypot(way[middle] - dx, way[middle + 1] - dy) < 1.2, `${dx}, ${dy}: found ${way[middle].toFixed(1)}, ${way[middle + 1].toFixed(1)}`);
    assert.ok(Math.abs(way[wall]) < 1, `the upright line in the wall goes ${way[wall]}`);
    assert.ok(unlike(bent(live, way), photo) < 0.55 * unlike(live, photo), `${unlike(live, photo).toFixed(1)}, bent ${unlike(bent(live, way), photo).toFixed(1)}`);
  }
});

test("the same picture goes nowhere", () => {
  assert.ok(flow(face(0, 0), face(0, 0)).every((v) => Math.abs(v) < 1e-3));
});

test("the quick way, of half the size, finds the head as well", () => {
  const n = N / 2, photo = face(0, 0);
  for (const [dx, dy, open] of [[3, 0, 0], [-4, 2, 0], [5, 4, 1], [0, -5, 1]]) {
    const way = quickFlow(face(dx, dy, open), photo), middle = 2 * (25 * n + 32);
    assert.equal(way.length, 2 * n * n);
    assert.ok(Math.hypot(2 * way[middle] - dx, 2 * way[middle + 1] - dy) < 1.5, `${dx}, ${dy}: found ${2 * way[middle]}, ${2 * way[middle + 1]}`);
  }
});
