/**
 * What the two networks say, made into two numbers: how many people, how many of them have a hand up. No browser is needed here, so the tests can use it.
 * Only a frame around a body and the points of nose, elbows and wrists are looked at, for the moment of one picture. Nothing about a face, nothing about who it is.
 */

/** A body in the picture: left, top, width and height in pixels, and how sure the network is (0 to 1). */
export interface Frame {
  x: number;
  y: number;
  w: number;
  h: number;
  sure: number;
}
export interface Counted {
  people: number;
  hands: number;
  /** For the little frames over the picture on this page. They never leave the browser. */
  bodies: (Frame & { up: boolean })[];
  front?: number;
  aside?: number;
}

/** NanoDet looks at 416 x 416 pixels; its three grids have cells of 8, 16 and 32 pixels; class 0 of its 80 is "person". */
export const LOOK = 416;
const GRIDS = [8, 16, 32], CLASSES = 80, STEPS = 8;
/** The borders, found with the "tune" pictures of frontend/scripts/school/camera/room.py, before the "measure" pictures were looked at. */
export const SURE_PERSON = 0.4, SURE_BODY = 0.3, SURE_WRIST = 0.5;
/** The pose network looks at 256 x 256 pixels. */
export const BODY = 256;

/** The parts of a picture that are looked at: the whole of it, and its left and its right half a little larger, so that somebody far away is not too small. */
export function parts(width: number, height: number): { x: number; w: number }[] {
  const half = Math.round(width * 0.6);
  return width < height * 1.2 ? [{ x: 0, w: width }] : [{ x: 0, w: width }, { x: 0, w: half }, { x: width - half, w: half }];
}

/** The same body, found twice: the frames lie on each other, or the small one lies in the large one. */
const same = (a: Frame, b: Frame) => {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x), h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
  if (w <= 0 || h <= 0) return false;
  const one = a.w * a.h, two = b.w * b.h;
  return (w * h) / (one + two - w * h) > 0.5 || (w * h) / Math.min(one, two) > 0.8;
};
/** Each body once, the surest first. */
export function once(found: Frame[]): Frame[] {
  const kept: Frame[] = [];
  for (const f of [...found].sort((a, b) => b.sure - a.sure)) if (!kept.some((k) => same(k, f))) kept.push(f);
  return kept;
}

/** The people that NanoDet found in one part of the picture, some of them more than once. `outputs`: its six lists; `scale`: pixels of its square for one pixel of the picture. */
export function people(outputs: { data: Float32Array; dims: readonly number[] }[], scale: number, part: { x: number; w: number }, width: number): Frame[] {
  const found: Frame[] = [];
  for (const cell of GRIDS) {
    const side = LOOK / cell, cells = side * side;
    const scores = outputs.find((o) => o.dims[1] === cells && o.dims[2] === CLASSES)?.data, edges = outputs.find((o) => o.dims[1] === cells && o.dims[2] === 4 * STEPS)?.data;
    if (!scores || !edges) throw new Error("This is not the network that was expected.");
    for (let i = 0; i < cells; i++) {
      const sure = scores[i * CLASSES];
      if (sure < SURE_PERSON) continue;
      let best = true;
      for (let k = 1; k < CLASSES && best; k++) best = scores[i * CLASSES + k] <= sure;
      if (!best) continue;
      // the distance to each of the four edges comes as eight shares: their middle, in cells
      const edge = [0, 1, 2, 3].map((e) => {
        let all = 0, sum = 0;
        for (let k = 0; k < STEPS; k++) {
          const share = Math.exp(edges[i * 4 * STEPS + e * STEPS + k]);
          all += share;
          sum += share * k;
        }
        return (sum / all) * cell;
      });
      const x = (i % side) * cell + (cell - 1) / 2, y = Math.floor(i / side) * cell + (cell - 1) / 2;
      const f = { x: (x - edge[0]) / scale, y: (y - edge[1]) / scale, w: (edge[0] + edge[2]) / scale, h: (edge[1] + edge[3]) / scale, sure };
      if ((part.x > 0 && f.x < 4) || (part.x + part.w < width && f.x + f.w > part.w - 4)) continue; // cut off by the edge of this part: another part has the whole body
      found.push({ ...f, x: f.x + part.x });
    }
  }
  return found;
}

/** The squares around one body for the pose network, one after the other until it is clear. It wants the hips in the middle, and room above the head for a raised hand:
 * somebody who sits behind a desk has the hips at the lower edge of his frame, somebody who stands in its middle. */
export function around(f: Frame): { x: number; y: number; side: number }[] {
  const stands = f.h > 2.3 * f.w;
  return [2.2, 2.8, 3.4].map((wide) => {
    const side = f.h * (stands ? wide * 0.8 : wide);
    return { x: f.x + f.w / 2 - side / 2, y: f.y + f.h * (stands ? 0.55 : 1) - side / 2, side };
  });
}

const NOSE = 0, HIPS = 33, LONG = 34, ARMS = [[15, 13], [16, 14]];
/** A hand is up when a wrist is above the nose and above its elbow. "down" is only said when it is clear; with "unsure" the next square is looked at.
 * `points`: 39 points with 5 numbers each (x, y, depth, seen, there); `sure`: that this is a body at all. */
export function hand(points: Float32Array, sure: number): "up" | "down" | "unsure" {
  const x = (p: number) => points[p * 5], y = (p: number) => points[p * 5 + 1], seen = (p: number) => 1 / (1 + Math.exp(-points[p * 5 + 3]));
  if (sure >= SURE_BODY && ARMS.some(([wrist, elbow]) => seen(wrist) >= SURE_WRIST && y(wrist) < y(NOSE) && y(wrist) < y(elbow))) return "up";
  const long = Math.max(1, Math.hypot(x(LONG) - x(HIPS), y(LONG) - y(HIPS))); // about from the hips to the top of the head
  return sure >= 0.9 && ARMS.every(([wrist]) => y(wrist) - y(NOSE) > 0.4 * long) ? "down" : "unsure";
}

export interface Numbers {
  people: number;
  hands: number;
  /** Heads turned to the front, and clearly aside; only where that may be counted (heads.ts). */
  front?: number;
  aside?: number;
}
/** One wrong picture among three changes nothing: the middle one of the last three counts. */
export function settled(last: Numbers[]): Numbers {
  const middle = (n: number[]) => n.sort((a, b) => a - b)[Math.floor((n.length - 1) / 2)] ?? 0, three = last.slice(-3), count = middle(three.map((c) => c.people));
  const seen = three.filter((c) => c.front !== undefined && c.aside !== undefined), aside = Math.min(count, middle(seen.map((c) => c.aside!)));
  return { people: count, hands: Math.min(count, middle(three.map((c) => c.hands))), ...(seen.length && { front: Math.min(count - aside, middle(seen.map((c) => c.front!))), aside }) };
}
