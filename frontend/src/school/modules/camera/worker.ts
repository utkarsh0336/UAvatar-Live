import * as ort from "onnxruntime-web/wasm";
import wasm from "onnxruntime-web/ort-wasm-simd-threaded.wasm?url";
import { faces, FACES } from "../../../seeing/faces";
import { around, BODY, hand, LOOK, once, parts, people, type Counted, type Frame } from "./counting";
import { cells, front as fronts, GRID } from "./heads";

/**
 * The only place where a picture is looked at. It gets one picture, gives back numbers and frames, and forgets the picture.
 * Before the first picture comes, the ways out of here are taken away: no call, no line, no store. So neither our code nor that of a package sends a picture by mistake.
 */
export type Ask = { models: { people: ArrayBuffer; arms: ArrayBuffer } } | { heads: ArrayBuffer } | { picture: ImageBitmap; id: number; front?: boolean };
export type Say = { ready: true } | { id: number; counted: Counted; ms: number } | { failed: string; id?: number };

const here = self as unknown as { onmessage: (e: { data: Ask }) => void; postMessage: (say: Say) => void };
ort.env.wasm.numThreads = 1; // more would need a page that is cut off from all others; one is enough for a picture a second
ort.env.wasm.wasmPaths = { wasm };
ort.env.logLevel = "error";

let finds: ort.InferenceSession, bends: ort.InferenceSession, turns: ort.InferenceSession | undefined; // the third one only where it is allowed (heads.ts)
async function open(models: { people: ArrayBuffer; arms: ArrayBuffer }) {
  const how: ort.InferenceSession.SessionOptions = { executionProviders: ["wasm"], logSeverityLevel: 3 };
  finds = await ort.InferenceSession.create(new Uint8Array(models.people), how);
  bends = await ort.InferenceSession.create(new Uint8Array(models.arms), how);
  for (const way of ["fetch", "XMLHttpRequest", "WebSocket", "WebSocketStream", "WebTransport", "EventSource", "importScripts", "indexedDB", "caches", "BroadcastChannel", "Worker"])
    for (let place: object | null = self; place; place = Object.getPrototypeOf(place)) if (place === self || Object.hasOwn(place, way)) Object.defineProperty(place, way, { value: undefined, configurable: false, writable: false });
}

const canvas = (side: number) => new OffscreenCanvas(side, side).getContext("2d", { willReadFrequently: true, alpha: false })!;
const look = canvas(LOOK), body = canvas(BODY), many = canvas(FACES);
const clean = (c: OffscreenCanvasRenderingContext2D, side: number) => ((c.fillStyle = "#000"), c.fillRect(0, 0, side, side), (c.imageSmoothingQuality = "high"));

/** How many of these bodies have the head to the front, and how many clearly aside. */
async function heads(picture: ImageBitmap, bodies: Frame[]) {
  const n = FACES * FACES, seen = { front: 0, aside: 0 };
  for (let i = 0; i < bodies.length; i += GRID * GRID) {
    const of = cells(bodies.slice(i, i + GRID * GRID)), input = new Float32Array(3 * n);
    clean(many, FACES);
    for (const { body: b, k, x, y } of of) many.drawImage(picture, b.x, b.y, b.w, b.h, x, y, b.w * k, b.h * k);
    const points = many.getImageData(0, 0, FACES, FACES).data;
    for (let p = 0; p < n; p++) for (let c = 0; c < 3; c++) input[c * n + p] = points[4 * p + 2 - c];
    const out = await turns!.run({ [turns!.inputNames[0]]: new ort.Tensor("float32", input, [1, 3, FACES, FACES]) });
    for (const way of fronts(faces(out as never, 1, 0.4), of)) if (way) seen[way]++;
  }
  clean(many, FACES);
  return seen;
}

async function count(picture: ImageBitmap, front = false): Promise<Counted> {
  const n = LOOK * LOOK, found: Frame[] = [];
  for (const part of parts(picture.width, picture.height)) {
    const scale = LOOK / Math.max(part.w, picture.height), input = new Float32Array(3 * n);
    clean(look, LOOK);
    look.drawImage(picture, part.x, 0, part.w, picture.height, 0, 0, part.w * scale, picture.height * scale);
    const seen = look.getImageData(0, 0, LOOK, LOOK).data;
    for (let i = 0; i < n; i++) {
      input[i] = (seen[4 * i + 2] - 103.53) / 57.375; // blue, green, red, as NanoDet learned them
      input[n + i] = (seen[4 * i + 1] - 116.28) / 57.12;
      input[2 * n + i] = (seen[4 * i] - 123.675) / 58.395;
    }
    const out = await finds.run({ [finds.inputNames[0]]: new ort.Tensor("float32", input, [1, 3, LOOK, LOOK]) });
    found.push(...people(Object.values(out) as unknown as { data: Float32Array; dims: readonly number[] }[], scale, part, picture.width));
  }
  const bodies: Counted["bodies"] = [];
  for (const frame of once(found)) {
    let up = false;
    for (const square of around(frame)) {
      const k = BODY / square.side, one = new Float32Array(3 * BODY * BODY);
      clean(body, BODY);
      body.drawImage(picture, -square.x * k, -square.y * k, picture.width * k, picture.height * k);
      const seen = body.getImageData(0, 0, BODY, BODY).data;
      for (let i = 0, j = 0; i < seen.length; i += 4) {
        one[j++] = seen[i] / 255;
        one[j++] = seen[i + 1] / 255;
        one[j++] = seen[i + 2] / 255;
      }
      const lists = Object.values(await bends.run({ [bends.inputNames[0]]: new ort.Tensor("float32", one, [1, BODY, BODY, 3]) }));
      const of = (size: number) => lists.find((l) => l.size === size)!.data as Float32Array, says = hand(of(195), of(1)[0]);
      if (says === "unsure") continue;
      up = says === "up";
      break;
    }
    bodies.push({ ...frame, up });
  }
  // what is left of the picture in the two drawing places goes too
  clean(look, LOOK);
  clean(body, BODY);
  return { people: bodies.length, hands: bodies.filter((b) => b.up).length, bodies, ...(front && turns && (await heads(picture, bodies))) };
}

here.onmessage = async ({ data }) => {
  try {
    if ("models" in data) {
      await open(data.models);
      return here.postMessage({ ready: true });
    }
    if ("heads" in data) return void (turns = await ort.InferenceSession.create(new Uint8Array(data.heads), { executionProviders: ["wasm"], logSeverityLevel: 3 }));
    const begin = performance.now(), counted = await count(data.picture, data.front).finally(() => data.picture.close());
    here.postMessage({ id: data.id, counted, ms: performance.now() - begin });
  } catch (e) {
    here.postMessage({ failed: String(e), id: "id" in data ? data.id : undefined });
  }
};
