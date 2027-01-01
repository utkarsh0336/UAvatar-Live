import * as ort from "onnxruntime-web/wasm";
import wasm from "onnxruntime-web/ort-wasm-simd-threaded.wasm?url";
import { around as squares, BODY } from "../school/modules/camera/counting";
import { raised } from "./hands";
import { around, faces, FACES, turned, type Found } from "./faces";
import { MESH, next, shape, type Square } from "./mesh";
import { chosen, KNOWN, moves } from "./moves";
import type { Look } from "./signs";
import { THINGS, things, type Thing } from "./things";

/**
 * The only place where the own camera picture is looked at. It gets one picture, gives back a few numbers about the moment, and forgets the picture.
 * Before the first picture comes, the ways out of here are taken away: no call, no line, no store. So neither our code nor that of a package sends a picture by mistake.
 * Only the networks that it was given are used: in a school it never gets the face mesh or the network of its movements, so there nobody can read an expression at all.
 */
export type Model = "faces" | "mesh" | "moves" | "things" | "arms";
export type Models = { faces: ArrayBuffer } & Partial<Record<Exclude<Model, "faces">, ArrayBuffer>>;
/** `search`: look for faces in the whole picture (without the mesh that is done every time); `things`, `arms`: look for these too. */
export type Ask = { models: Models } | { picture: ImageBitmap; id: number; search?: boolean; things?: boolean; arms?: boolean };
export type Say = { ready: true } | { id: number; look: Omit<Look, "at">; ms: number; took: Partial<Record<Model, number>> } | { failed: string; id?: number };

const here = self as unknown as { onmessage: (e: { data: Ask }) => void; postMessage: (say: Say) => void };
ort.env.wasm.numThreads = 1; // more would need a page that is cut off from all others; one is enough
ort.env.wasm.wasmPaths = { wasm };
ort.env.logLevel = "error";

const nets: Partial<Record<Model, ort.InferenceSession>> = {};
async function open(models: Models) {
  for (const [name, bytes] of Object.entries(models) as [Model, ArrayBuffer][]) nets[name] = await ort.InferenceSession.create(new Uint8Array(bytes), { executionProviders: ["wasm"], logSeverityLevel: 3 });
  for (const way of ["fetch", "XMLHttpRequest", "WebSocket", "WebSocketStream", "WebTransport", "EventSource", "importScripts", "indexedDB", "caches", "BroadcastChannel", "Worker"])
    for (let place: object | null = self; place; place = Object.getPrototypeOf(place)) if (place === self || Object.hasOwn(place, way)) Object.defineProperty(place, way, { value: undefined, configurable: false, writable: false });
}

const canvas = (side: number) => new OffscreenCanvas(side, side).getContext("2d", { willReadFrequently: true, alpha: false })!;
const places = { faces: canvas(FACES), mesh: canvas(MESH), things: canvas(THINGS), arms: canvas(BODY) };
const clean = (c: OffscreenCanvasRenderingContext2D) => (c.setTransform(1, 0, 0, 1, 0, 0), (c.fillStyle = "#000"), c.fillRect(0, 0, c.canvas.width, c.canvas.height));
const run = (net: ort.InferenceSession, input: Float32Array, dims: number[]) => net.run({ [net.inputNames[0]]: new ort.Tensor("float32", input, dims) });

/** The whole picture in the upper left corner of a square, blue, green, red, each colour minus `less` and divided by `by`. */
function whole(c: OffscreenCanvasRenderingContext2D, picture: ImageBitmap, less = [0, 0, 0], by = [1, 1, 1]) {
  const side = c.canvas.width, scale = side / Math.max(picture.width, picture.height), n = side * side, input = new Float32Array(3 * n);
  clean(c);
  c.drawImage(picture, 0, 0, picture.width * scale, picture.height * scale);
  const seen = c.getImageData(0, 0, side, side).data;
  for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) input[k * n + i] = (seen[4 * i + 2 - k] - less[k]) / by[k];
  return { input, scale, dims: [1, 3, side, side] };
}
/** A square of the picture, turned upright: red, green, blue from 0 to 1. */
function part(c: OffscreenCanvasRenderingContext2D, picture: ImageBitmap, at: Square) {
  const side = c.canvas.width, k = side / at.side, input = new Float32Array(3 * side * side);
  clean(c);
  c.translate(side / 2, side / 2);
  c.rotate(-at.tilt);
  c.scale(k, k);
  c.drawImage(picture, -at.x, -at.y);
  const seen = c.getImageData(0, 0, side, side).data;
  for (let i = 0, j = 0; i < seen.length; i += 4) {
    input[j++] = seen[i] / 255;
    input[j++] = seen[i + 1] / 255;
    input[j++] = seen[i + 2] / 255;
  }
  return input;
}

let square: Square | undefined, body: Thing | undefined, count = 0, fits = 0;

async function see(picture: ImageBitmap, ask: { search?: boolean; things?: boolean; arms?: boolean }) {
  const look: Omit<Look, "at"> = {}, took: Partial<Record<Model, number>> = {};
  const timed = async <T,>(name: Model, work: () => Promise<T>) => {
    const begin = performance.now(), done = await work();
    took[name] = performance.now() - begin;
    return done;
  };
  const search = () => timed("faces", async () => {
    const { input, scale, dims } = whole(places.faces, picture), found = faces((await run(nets.faces!, input, dims)) as never, scale), big = found[0];
    count = found.filter((f) => f.h > big.h * 0.45).length; // a small face far behind, or one on a poster, is not a second person at this device
    return big as Found | undefined;
  });
  let first: Found | undefined;
  if (!nets.mesh || ask.search || !square) {
    first = await search();
    if (!first) square = undefined;
    else if (!square || Math.hypot(square.x - first.x - first.w / 2, square.y - first.y - first.h / 2) > first.h) square = around(first);
  }
  let lost = false;
  if (nets.mesh && square) {
    const at = square;
    await timed("mesh", async () => {
      const out = await run(nets.mesh!, part(places.mesh, picture, at), [1, MESH, MESH, 3]), points = out.points.data as Float32Array;
      if ((out.face.data as Float32Array)[0] > 2) {
        const s = shape(points, at);
        [look.shape, look.head, square] = [s, { side: s.side, down: s.down, tilt: s.tilt, size: s.size, x: s.x, y: s.y }, next(points, at)];
        count = Math.max(count, 1);
        if (nets.moves) look.moves = moves((await run(nets.moves, chosen(points), [1, KNOWN.length, 2])).moves.data as Float32Array);
      } else square = undefined;
    });
    if (!square) { // a profile, a hand before the face, or nobody: the whole picture is searched at once
      lost = true;
      first ??= await search();
    }
  }
  if (!look.head && first) look.head = { ...turned(first.five), size: first.h, x: first.x + first.w / 2, y: first.y + first.h / 2, rough: true, ...(lost && { lost }) };
  look.faces = count;
  if (ask.things && nets.things)
    await timed("things", async () => {
      const { input, scale, dims } = whole(places.things, picture, [103.53, 116.28, 123.675], [57.375, 57.12, 58.395]);
      look.things = things(Object.values(await run(nets.things!, input, dims)) as never, scale);
      body = look.things.filter((t) => t.what === "person").sort((a, b) => b.w * b.h - a.w * a.h)[0];
    });
  if (ask.arms && nets.arms && body) {
    const frame = body;
    await timed("arms", async () => {
      // one square for each look, as this network is the slowest: the one that was clear the last time, and when it is not, another one the next time
      const all = squares(frame), s = all[fits % all.length], at = { x: s.x + s.side / 2, y: s.y + s.side / 2, side: s.side, tilt: 0 };
      const lists = Object.values(await run(nets.arms!, part(places.arms, picture, at), [1, BODY, BODY, 3]));
      const of = (size: number) => lists.find((l) => l.size === size)!.data as Float32Array, points = of(195), says = raised(points, of(1)[0]);
      if (says === "unsure") fits++;
      const wrist = points[15 * 5 + 1] < points[16 * 5 + 1] ? 15 : 16;
      look.hand = says === "unsure" ? { up: false, x: 0 } : { up: says === "up", x: s.x + (points[wrist * 5] / BODY) * s.side };
    });
  }
  return { look, took };
}

here.onmessage = async ({ data }) => {
  try {
    if ("models" in data) {
      await open(data.models);
      return here.postMessage({ ready: true });
    }
    const begin = performance.now();
    try {
      const { look, took } = await see(data.picture, data);
      here.postMessage({ id: data.id, look, took, ms: performance.now() - begin });
    } finally {
      data.picture.close();
      Object.values(places).forEach(clean); // what is left of the picture in the drawing places goes too
    }
  } catch (e) {
    here.postMessage({ failed: String(e), id: "id" in data ? data.id : undefined });
  }
};
