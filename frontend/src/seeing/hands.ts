import { hand } from "../school/modules/camera/counting.ts";

const NOSE = 0, MOUTH = [9, 10], SHOULDERS = [11, 12], ARMS = [[13, 15], [14, 16]];
/**
 * A hand that somebody at a laptop holds up. In a class a hand counts when it is above the head (counting.ts); so near to the camera it is beside the head, and lower: the wrist is nearer to
 * the mouth than to the shoulder, well above its elbow, and well beside the face, so that a hand at the chin or a phone at the ear does not count.
 * `points`: 39 points with 5 numbers each (x, y, depth, seen, there); `sure`: that this is a body at all.
 */
export function raised(points: Float32Array, sure: number): "up" | "down" | "unsure" {
  const first = hand(points, sure);
  if (first === "up" || sure < 0.8) return first;
  const x = (p: number) => points[p * 5], y = (p: number) => points[p * 5 + 1], seen = (p: number) => 1 / (1 + Math.exp(-points[p * 5 + 3])), mean = (n: number[], of: (p: number) => number) => (of(n[0]) + of(n[1])) / 2;
  const wide = Math.max(1, Math.abs(x(SHOULDERS[0]) - x(SHOULDERS[1]))), low = (mean(MOUTH, y) + mean(SHOULDERS, y)) / 2;
  return ARMS.some(([elbow, wrist]) => seen(wrist) >= 0.5 && y(wrist) < low && y(elbow) - y(wrist) > 0.4 * wide && Math.abs(x(wrist) - x(NOSE)) > 0.75 * wide) ? "up" : first;
}
