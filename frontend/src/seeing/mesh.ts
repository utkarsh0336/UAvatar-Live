import type { Turn } from "./faces";

/**
 * What the 478 points of one face say about the moment: where the head is turned to, and how open, how raised. Every number is a share of the size of this face,
 * measured in the head's own directions, so it stays the same when the head turns or comes nearer. Nothing here could say who somebody is, and no number leaves the worker's page.
 */
export const MESH = 256;
/** A square in the picture: its middle, its side and how far it is turned. */
export interface Square {
  x: number;
  y: number;
  side: number;
  tilt: number;
}
export interface Shape extends Turn {
  /** How far the mouth is open, how far the brows are above the eyes, how far the eyes are open. */
  open: number;
  brow: number;
  eyes: number;
  /** The size of the face in pixels of the picture, and where its middle is. */
  size: number;
  x: number;
  y: number;
}

type V = [number, number, number];
const less = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a: V, b: V) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const long = (a: V) => Math.hypot(...a), one = (a: V): V => a.map((n) => n / (long(a) || 1)) as V, half = (a: V, b: V): V => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2];
const DEGREES = 180 / Math.PI;
// the points by their numbers in the mesh: as we see them, left and right
const CHEEKS = [234, 454], TOP = 10, CHIN = 152, LIPS = [13, 14], BROWS = [[105, 66, 107], [334, 296, 336]], EYES = [[33, 133, 159, 145], [263, 362, 386, 374]];

/** `points`: x, y and depth of each point in pixels of the 256; `square`: what of the picture these 256 pixels were. */
export function shape(points: Float32Array, square: Square): Shape {
  const p = (i: number): V => [points[3 * i], points[3 * i + 1], points[3 * i + 2]];
  const across = one(less(p(CHEEKS[1]), p(CHEEKS[0]))), up = less(p(CHIN), p(TOP)), flat = dot(up, across), down = one([up[0] - flat * across[0], up[1] - flat * across[1], up[2] - flat * across[2]]);
  const width = long(less(p(CHEEKS[1]), p(CHEEKS[0]))), height = long(up), y = (i: number) => dot(p(i), down), mid = (n: number[]) => n.reduce((a, b) => a + b, 0) / n.length;
  const eye = EYES.map(([a, b]) => (y(a) + y(b)) / 2), k = square.side / MESH, c = half(p(CHEEKS[0]), p(CHEEKS[1]));
  const at = [(c[0] - MESH / 2) * k, (c[1] - MESH / 2) * k], [cos, sin] = [Math.cos(square.tilt), Math.sin(square.tilt)];
  return {
    side: Math.atan2(across[2], across[0]) * DEGREES,
    down: Math.atan2(down[2], Math.hypot(down[0], down[1])) * DEGREES,
    tilt: (Math.atan2(across[1], Math.hypot(across[0], across[2])) + square.tilt) * DEGREES,
    open: Math.abs(y(LIPS[1]) - y(LIPS[0])) / height,
    brow: mid(BROWS.map((b, i) => eye[i] - mid(b.map(y)))) / height,
    eyes: mid(EYES.map(([a, b, over, under]) => Math.abs(y(under) - y(over)) / (long(less(p(a), p(b))) || 1))),
    size: Math.max(width, height) * k,
    x: square.x + at[0] * cos - at[1] * sin,
    y: square.y + at[0] * sin + at[1] * cos,
  };
}

/** The square for the next picture, from the points of this one: so the face is followed without being searched for again. */
export function next(points: Float32Array, square: Square): Square {
  let [x0, y0, x1, y1] = [1e9, 1e9, -1e9, -1e9];
  for (let i = 0; i < 468; i++) {
    x0 = Math.min(x0, points[3 * i]);
    x1 = Math.max(x1, points[3 * i]);
    y0 = Math.min(y0, points[3 * i + 1]);
    y1 = Math.max(y1, points[3 * i + 1]);
  }
  const k = square.side / MESH, [dx, dy] = [((x0 + x1) / 2 - MESH / 2) * k, ((y0 + y1) / 2 - MESH / 2) * k], [cos, sin] = [Math.cos(square.tilt), Math.sin(square.tilt)];
  const turn = Math.atan2(points[3 * 263 + 1] - points[3 * 33 + 1], points[3 * 263] - points[3 * 33]);
  return { x: square.x + dx * cos - dy * sin, y: square.y + dx * sin + dy * cos, side: Math.max(x1 - x0, y1 - y0) * 1.5 * k, tilt: square.tilt + turn };
}
