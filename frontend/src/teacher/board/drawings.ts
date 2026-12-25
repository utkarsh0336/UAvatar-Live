/** Drawings on the smart board, made of the same pen strokes as the writing: line, arrow, rectangle, circle, triangle, number line, axes with a curve. */
import { stroke, write, type Box, type Ink, type Point, type Stroke } from "./strokes.ts";

const THICK = 5;

/** A hand never draws a perfectly straight line: it bends a little, the same way every time for the same line. */
function hand(from: Point, to: Point, seed: string): Point[] {
  const steps = Math.max(2, Math.round(Math.hypot(to[0] - from[0], to[1] - from[1]) / 25));
  const bend = ((seed.length * 7919) % 5) - 2; // -2 to 2 pixels, from the seed
  return Array.from({ length: steps + 1 }, (_, i): Point => {
    const t = i / steps, side = Math.sin(Math.PI * t) * bend;
    const nx = -(to[1] - from[1]), ny = to[0] - from[0], n = Math.hypot(nx, ny) || 1;
    return [from[0] + (to[0] - from[0]) * t + (nx / n) * side, from[1] + (to[1] - from[1]) * t + (ny / n) * side];
  });
}

export const line = (from: Point, to: Point, color: Ink = "white"): Stroke[] => [stroke(hand(from, to, `line${from}${to}`), color, THICK, `line${from}${to}`)];

/** A line with two short strokes at its end. */
export function arrow(from: Point, to: Point, color: Ink = "white"): Stroke[] {
  const a = Math.atan2(to[1] - from[1], to[0] - from[0]), head = 22, open = 0.45;
  const wing = (s: number): Point => [to[0] - head * Math.cos(a + s * open), to[1] - head * Math.sin(a + s * open)];
  return [...line(from, to, color), stroke([wing(1), to, wing(-1)], color, THICK, `arrow${to}`)];
}

export function rectangle(box: Box, color: Ink = "white"): Stroke[] {
  const { left: l, top: t, right: r, bottom: b } = box;
  return [stroke([...hand([l, t], [r, t], "rt"), ...hand([r, t], [r, b], "rb").slice(1), ...hand([r, b], [l, b], "lb").slice(1), ...hand([l, b], [l, t], "lt").slice(1)], color, THICK, `rect${l}${t}`)];
}

/** One round; the end passes the beginning a little, as by hand. */
export function round(middle: Point, radius: number, color: Ink = "white"): Stroke[] {
  const points = Array.from({ length: 37 }, (_, i): Point => {
    const a = ((-100 + i * 10.4) * Math.PI) / 180, grow = 1 + i * 0.002;
    return [middle[0] + radius * grow * Math.cos(a), middle[1] + radius * grow * Math.sin(a)];
  });
  return [stroke(points, color, THICK, `round${radius}`)];
}

export function triangle(a: Point, b: Point, c: Point, color: Ink = "white"): Stroke[] {
  return [stroke([...hand(a, b, "ab"), ...hand(b, c, "bc").slice(1), ...hand(c, a, "ca").slice(1)], color, THICK, `tri${a}${b}${c}`)];
}

/** A number line from `from` to `to` with a tick and its number at every whole number. `y` is the line, `x0` and `x1` its ends on the board. */
export function numberLine(from: number, to: number, { x0, x1, y, color = "white" }: { x0: number; x1: number; y: number; color?: Ink }): Stroke[] {
  const step = (x1 - x0 - 40) / (to - from), used = new Map<string, number>(), out = arrow([x0, y], [x1, y], color);
  for (let n = from; n <= to; n++) {
    const x = x0 + 20 + (n - from) * step;
    out.push(...line([x, y - 10], [x, y + 10], color));
    const label = String(n).replace("-", "−"), wide = write(label, { x: 0, y: 0, height: 26, color, used: new Map(used) }).x;
    out.push(...write(label, { x: x - wide / 2, y: y + 34, height: 26, color, used }).strokes);
  }
  return out;
}

/** Two axes and a curve through f. `box` is the place on the board; x and y run from `-span` to `span`. */
export function axes(box: Box, f: (x: number) => number, { span = 5, color = "white", curve = "yellow" }: { span?: number; color?: Ink; curve?: Ink } = {}): Stroke[] {
  const mx = (box.left + box.right) / 2, my = (box.top + box.bottom) / 2, sx = (box.right - box.left) / (2 * span), sy = (box.bottom - box.top) / (2 * span);
  const out = [...arrow([box.left, my], [box.right, my], color), ...arrow([mx, box.bottom], [mx, box.top], color)];
  const points: Point[] = [];
  for (let x = -span; x <= span; x += span / 40) {
    const y = f(x);
    if (Number.isFinite(y) && Math.abs(y) <= span) points.push([mx + x * sx, my - y * sy]);
  }
  if (points.length > 1) out.push(stroke(points, curve, THICK, "curve"));
  return out;
}

/** A picture beside the writing: its place on the board, at most `most` wide and high, on the right of the text. */
export function besideText(textRight: number, top: number, [width, height]: [number, number], most = 300): Box {
  const scale = Math.min(1, most / width, most / height), left = textRight + 40;
  return { left, top, right: left + width * scale, bottom: top + height * scale };
}
