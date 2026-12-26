/** The live face in the page, without a browser: which picture is due, what stays and what is dropped, the setting of the views, the seam on the body. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Stroke } from "../board/strokes.ts";
import { Written } from "../board/written.ts";
import { between, closeAt, CloseUp, moodAt, type Shown } from "./closeup.ts";
import { due, LiveFace, LOST, OLD, type Head, type Seen } from "./face.ts";
import { lightOf, softEdge } from "./onbody.ts";
import type { Geometry } from "./scene.ts";

const { cues, length }: Geometry = JSON.parse(readFileSync(new URL("../sample-timeline.json", import.meta.url), "utf-8"));

/** A face whose pictures are only their time. `give` sends those of a sentence, `at` looks at it at a second of the sentence and of the clock. */
function played() {
  const closed: number[] = [];
  Object.assign(globalThis, { createImageBitmap: async (b: Blob) => { const at = Number(await b.text()); return { at, close: () => closed.push(at) }; } });
  const face = new LiveFace();
  let clock = 0;
  return {
    face, closed,
    give: (sound: string, from: number, to: number) => {
      for (let k = Math.round(from * 25); k < to * 25; k++) face.take({ type: "face", sound, at: k / 25, expression: "neutral", label: "Practice face", head: null }, new TextEncoder().encode(String(k / 25)).buffer as ArrayBuffer);
    },
    /** Sixty pictures of the page a second, for so many seconds; `id` "": he does not speak. */
    play: async (id: string, from: number, seconds: number) => {
      let seen: { at: number; share: number } | null = null;
      for (let k = 0; k <= Math.round(seconds * 60); k++) {
        clock += 1 / 60;
        const s = face.see(id ? { id, seconds: from + k / 60 } : null, clock);
        seen = s && { at: (s.picture as unknown as { at: number }).at, share: s.share };
        await new Promise((r) => setImmediate(r));
      }
      return seen;
    },
  };
}

test("the picture of this moment is the last one that is due, and an old one is none", () => {
  const items = [0, 0.04, 0.08].map((at) => ({ at }));
  assert.equal(due(items, 0.05)?.at, 0.04);
  assert.equal(due(items, -0.01), null);
  assert.equal(due(items, 0.08 + LOST - 0.01)?.at, 0.08);
  assert.equal(due(items, 0.08 + LOST), null);
});

test("the face follows the sound, and comes softly", async () => {
  const { face, give, play } = played();
  give("s01", 0, 3);
  assert.equal(await play("", 0, 0.1), null, "he does not speak yet");
  const soon = await play("s01", 0, 0.05), then = await play("s01", 0.05, 0.95);
  assert.ok(soon === null || soon.share < 1);
  assert.equal(then?.share, 1);
  assert.ok(Math.abs(then!.at - 1.04) < 0.041, `at 1.0 s he shows ${then!.at}`); // a little ahead: it is on the screen a moment later
  assert.ok(face.counts.behind <= 0.04 && face.counts.late === 0, JSON.stringify(face.counts));
});

test("the first pictures of a sentence are ready when it begins", async () => {
  const { face, give, play } = played();
  give("s01", 0, 1);
  give("s02", 0, 1);
  await play("s01", 0, 1);
  const seen = face.see({ id: "s02", seconds: 0 }, 1.02); // no time for anything in between
  assert.equal((seen?.picture as unknown as { at: number }).at, 0.04);
});

test("a picture that is too old is never shown, also when no newer one is there", async () => {
  const { face, give, play } = played();
  give("s01", 0, 2);
  give("s02", 0, 0.2); // the service is behind: only the first ones are there, and they are unpacked already
  const last = await play("s01", 0, 1);
  const stays = await play("s02", 0.6, 0.05); // the newest one of this sentence is 0.45 s old
  assert.equal(stays?.at, last!.at, "the one on the screen stays for the moment");
  assert.ok(face.counts.old > 0 && face.counts.behind <= OLD, JSON.stringify(face.counts));
  give("s02", 0.64, 3);
  const again = await play("s02", 0.66, 0.3);
  assert.ok(Math.abs(again!.at - 0.98) < 0.05, `the right one again: ${again!.at}`);
  assert.ok(face.counts.behind <= OLD, JSON.stringify(face.counts));
});

test("what comes too late is dropped, and after a second without a picture the face goes", async () => {
  const { face, give, play } = played();
  give("s01", 0, 0.5);
  assert.equal((await play("s01", 0, 1.3))?.share, 1, "for a second the last one stays");
  assert.equal(await play("s01", 1.3, 0.7), null, "then his calm picture takes over");
  give("s01", 0.5, 1.5);
  assert.equal(face.counts.late, 25);
  give("s01", 2, 3);
  const back = await play("s01", 2, 0.4);
  assert.ok(back?.share === 1 && Math.abs(back.at - 2.4) < 0.08 && face.counts.behind <= 0.04, JSON.stringify([back, face.counts]));
});

test("a sentence that a question broke off is still there, one that was heard is not", async () => {
  const { closed, give, play } = played();
  give("s01", 0, 2);
  await play("s01", 0, 2.1);
  give("s02", 0, 3);
  await play("s02", 0, 0.5);
  assert.equal(new Set(closed).size, 50, "all pictures of the first sentence are given back");
  for (let i = 0; i < 12; i++) {
    give(`answer${i}`, 0, 0.6);
    assert.equal((await play(`answer${i}`, 0, 0.6))?.share, 1);
  }
  const on = await play("s02", 0.5, 0.2);
  assert.ok(on && Math.abs(on.at - 0.74) < 0.05, `he goes on with ${on?.at}`);
});

test("speaking in the close-up: the board view while he writes and points, and no short changes", () => {
  const shows = (t: number) => closeAt(cues, t, length);
  for (const c of cues.filter((c) => c.what === "write")) for (const t of [c.at - 0.5, c.at, c.at + c.seconds]) assert.ok(!shows(t), `${c.step} at ${t.toFixed(1)} s`);
  let since = 0, was = shows(0), views = 0;
  for (let t = 0.05; t < length; t += 0.05) {
    if (shows(t) === was) continue;
    if (was) assert.ok(t - since >= 3.9, `a close-up of ${(t - since).toFixed(1)} s`);
    [since, was, views] = [t, !was, views + 1];
  }
  assert.ok(shows(0.5) && views >= 2);
  const smiles = [{ at: 2, seconds: 4, step: "s01", what: "expression", id: "smile" }] as Geometry["cues"];
  assert.deepEqual([1.9, 2, 5.9, 6].map((t) => moodAt(smiles, t, "neutral").id), ["neutral", "smile", "smile", "neutral"]);
  assert.equal(moodAt([], 5, "serious").id, "serious");
});

test("he never jumps in the close-up: not when he begins to speak, not when he stops, not from one clip to the next", () => {
  const head = (x: number, y = 0.5, angle = 0): Head => ({ x, y, size: 0.5, angle });
  assert.deepEqual(between(head(0.5), head(0.54, 0.52, 4), 0.5), { x: 0.52, y: 0.51, size: 0.5, angle: 2 });
  assert.equal(between(head(0.3), head(0.5), 0.5), null); // too far apart: they do not belong together
  assert.equal(between(null, head(0.5), 0.5), null);

  // A stage that only notes where the head of each layer lies, as its matrix says.
  const drawn: { from: string; x: number; y: number }[] = [];
  const stage = () => {
    let m = [1, 0, 0, 1, 0, 0];
    const kept: number[][] = [], times = (n: number[]) => (m = [m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3], m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5]]);
    return {
      save: () => kept.push(m), restore: () => (m = kept.pop()!), translate: (x: number, y: number) => times([1, 0, 0, 1, x, y]), scale: (x: number, y: number) => times([x, 0, 0, y, 0, 0]),
      rotate: (a: number) => times([Math.cos(a), Math.sin(a), -Math.sin(a), Math.cos(a), 0, 0]), fillRect() {}, clearRect() {}, createRadialGradient: () => ({ addColorStop() {} }), getImageData: () => ({ data: new Uint8ClampedArray(256 * 256 * 4).fill(255, 400, 500) }),
      drawImage(p: { name?: string; head?: Head }, x: number, y: number, side: number) {
        if (p.head) drawn.push({ from: p.name!, x: m[0] * (x + p.head.x * side) + m[2] * (y + p.head.y * side) + m[4], y: m[1] * (x + p.head.x * side) + m[3] * (y + p.head.y * side) + m[5] });
      },
    };
  };
  const layers = new Map<object, { name: string; head: Head }>();
  Object.assign(globalThis, { document: { createElement: () => { const c = { getContext: () => ({ ...stage(), drawImage: (p: { name: string; head: Head }) => void (p.name !== "copy" && layers.set(c, p)) }), get head() { return layers.get(c)?.head; }, name: "copy" }; return c; } } });
  const clip = (name: string, at: Head): Shown => ({ who: { ready: Promise.resolve(), draw: (ctx, _, x, y, w) => ctx.drawImage({ name, head: at } as never, x, y, w, w) }, seconds: 0, head: at });
  const close = new CloseUp(), ctx = stage() as never, still = clip("still", head(0.5)), calm = clip("calm", head(0.49, 0.51, 2)), smile = clip("smile", head(0.53));
  let share = 0, last: { x: number; y: number } | null = null;
  const most = (from: number, to: number, mood: Shown, speaks: boolean) => {
    let step = 0, apart = 0;
    for (let i = Math.round(from * 60); i < to * 60; i++) {
      share = Math.max(0, Math.min(1, share + (speaks ? 1 / 7 : -1 / 18)));
      const face = share > 0 ? ({ picture: { name: "live", head: head(0.55, 0.48, -1), width: 512, height: 512 }, expression: "neutral", head: head(0.55, 0.48, -1), share } as unknown as Seen) : null;
      drawn.length = 0;
      close.draw(ctx, [1280, 720], still, mood, face, 10 + i / 60);
      for (const d of drawn) apart = Math.max(apart, Math.hypot(d.x - drawn[0].x, d.y - drawn[0].y));
      if (last) step = Math.max(step, Math.hypot(drawn[0].x - last.x, drawn[0].y - last.y));
      last = drawn[0];
    }
    return { step, apart };
  };
  for (const [from, to, mood, speaks] of [[0, 1, calm, false], [1, 2, calm, true], [2, 3, calm, false], [3, 4, smile, false], [4, 4.2, smile, true], [4.2, 5, calm, false]] as const) {
    const { step, apart } = most(from, to, mood, speaks);
    assert.ok(apart < 1e-6, `the heads lie on one another (${apart})`);
    assert.ok(step < 4.5, `from picture to picture he moves a little only (${step})`); // the heads are 57 pixels apart
  }
});

test("a full page is no more work than an empty one: each finished stroke is drawn once", () => {
  let pieces = 0, cleared = 0;
  const context = new Proxy({}, { get: (_, what) => () => void (what === "stroke" ? pieces++ : what === "clearRect" ? cleared++ : 0), set: () => true });
  const canvas = () => ({ width: 1920, height: 1080, getContext: () => context });
  Object.assign(globalThis, { document: { createElement: canvas } });
  const ctx = { canvas: canvas(), drawImage: () => undefined } as unknown as CanvasRenderingContext2D, written = new Written();
  const stroke = (n: number): Stroke => ({ path: [[n, 0], [n, 9], [n, 20]], width: [5, 6, 5], color: "white", start: n, end: n + 1 }) as Stroke;
  const draw = (...n: number[]) => { pieces = 0; written.draw(ctx, n.map(stroke)); return pieces / 4; }; // two pieces, each once for the shine and once for the pen
  assert.deepEqual([draw(1), draw(1), draw(1, 2, 3), draw(1, 2, 3)], [1, 0, 2, 0], "also when the plan has laid it out anew");
  assert.deepEqual([draw(1, 2), draw(1, 2), draw(7), draw()], [2, 0, 1, 0], "one step back, and another page");
  assert.equal(cleared, 3);
});

test("the seam on the body is soft, and the light stays within reason", () => {
  assert.equal(softEdge(0, 0), 1);
  assert.equal(softEdge(0, 0.28), 1, "the mouth is all of the live face");
  for (const [x, y] of [[0.4, 0], [0, -0.4], [0, 0.62], [0.3, 0.5]]) assert.equal(softEdge(x, y), 0, `${x} ${y}`);
  for (let y = 0; y < 0.6; y += 0.01) assert.ok(softEdge(0, y) >= softEdge(0, y + 0.01) && softEdge(0, y) - softEdge(0, y + 0.01) < 0.12);
  const gain = lightOf(Float32Array.of(100, 100, 100, 200), Float32Array.of(100, 50, 5, 20));
  assert.ok(gain[0] === 1 && gain[1] > 1.6 && gain[2] < 1.81 && gain[3] < 1.81);
});
