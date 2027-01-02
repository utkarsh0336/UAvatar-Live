import assert from "node:assert/strict";
import { test } from "node:test";
import { byChip, drawCut, eachPicture, here } from "./cutout.ts";

/** A canvas of this test: it remembers what was drawn on it, as red, green, blue and alpha. Of a film the upper half has the colour 200, the lower half is the outline: white on the left, black on the right. */
function paper() {
  const on = { width: 0, height: 0, isConnected: true, asked: {} as object, px: new Uint8ClampedArray(0), getContext: (_: string, how: object) => ((on.asked = how), to) };
  const to = {
    canvas: on,
    drawImage: (_v: object, _x: number, y: number) => {
      on.px = new Uint8ClampedArray(on.width * on.height * 4);
      for (let i = 0; i < on.px.length; i += 4) on.px.set(y ? Array(3).fill((i / 4) % on.width < on.width / 2 ? 255 : 0) : [200, 200, 200], i), (on.px[i + 3] = 255);
    },
    getImageData: () => ({ data: on.px.slice() }),
    putImageData: (p: { data: Uint8ClampedArray }) => void (on.px = p.data),
  };
  return on;
}
const film = (more: object = {}) => {
  const hears: Record<string, () => void> = {};
  return { readyState: 4, videoWidth: 8, videoHeight: 16, currentTime: 0, hears, addEventListener: (n: string, f: () => void) => (hears[n] = f), removeEventListener: (n: string) => delete hears[n], ...more };
};
type V = HTMLVideoElement;
type C = HTMLCanvasElement;

test("without a graphics chip the processor cuts him out: the outline becomes what can be seen through", () => {
  assert.equal(byChip(), false);
  const on = paper();
  assert.equal(drawCut(film() as unknown as V, on as unknown as C, 4), true);
  assert.deepEqual([on.width, on.height, on.asked], [4, 4, { willReadFrequently: true }]);
  assert.deepEqual([...on.px.slice(0, 16)], [200, 200, 200, 255, 200, 200, 200, 255, 200, 200, 200, 0, 200, 200, 200, 0]);
});

test("no picture yet, or no canvas any more: nothing is drawn", () => {
  const on = paper();
  assert.equal(drawCut(film({ readyState: 1 }) as unknown as V, on as unknown as C), false);
  assert.equal(drawCut(film({ videoWidth: 0 }) as unknown as V, on as unknown as C), false);
  assert.equal(drawCut(film() as unknown as V, null), false);
  assert.equal(on.width, 0);
});

test("each picture of a film is drawn once, and after the end none", () => {
  let call: (() => void) | undefined, drawn = 0;
  const v = film({ requestVideoFrameCallback: (f: () => void) => ((call = f), 1), cancelVideoFrameCallback: () => (call = undefined) });
  const end = eachPicture(v as unknown as V, () => drawn++);
  v.hears.loadeddata();
  for (let i = 0; i < 3; i++) call!();
  assert.equal(drawn, 4);
  end();
  assert.deepEqual([call, Object.keys(v.hears)], [undefined, []]);
});

test("a browser that does not tell of new pictures: the same one is not cut out again", () => {
  let call: (() => void) | undefined, drawn = 0;
  Object.assign(globalThis, { requestAnimationFrame: (f: () => void) => ((call = f), 1), cancelAnimationFrame: () => (call = undefined) });
  const v = film(), end = eachPicture(v as unknown as V, () => drawn++);
  for (let i = 0; i < 5; i++) call!();
  v.currentTime = 0.04;
  for (let i = 0; i < 5; i++) call!();
  assert.equal(drawn, 2);
  end();
  assert.equal(call, undefined);
});

test("a clip that goes empties its canvas; one that only changes its film keeps it", () => {
  const on = Object.assign(paper(), { width: 8, height: 8 });
  here(on as unknown as C)();
  assert.equal(on.width, 8);
  on.isConnected = false;
  here(on as unknown as C)();
  assert.equal(on.width, 0);
});
