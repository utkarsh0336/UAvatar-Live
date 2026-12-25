/** Turns text into the strokes of a pen: places, shapes and times. Everything here is plain arithmetic, so that the same lesson always gives the same board. */
import { GAP, RAISED, SAME, SIGNS, SPACE } from "./signs.ts";

export type Point = [x: number, y: number];
export type Ink = "white" | "yellow" | "blue";
export interface Stroke {
  /** The middle of the line, a point about every two pixels. */
  path: Point[];
  /** The width of the pen at each of these points. */
  width: number[];
  length: number;
  color: Ink;
  /** Seconds since the beginning of the step. Before `start` the pen moves here through the air. */
  start: number;
  end: number;
}
export interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}
export interface Written {
  strokes: Stroke[];
  /** One box for each character of the text, also for a space. */
  boxes: Box[];
  /** Where the next character begins. */
  x: number;
}

/** Random numbers that are the same every time. */
function dice(seed: string) {
  let n = 2166136261;
  for (const c of seed) n = Math.imul(n ^ c.charCodeAt(0), 16777619);
  return () => {
    n = (n + 0x6d2b79f5) | 0;
    let t = Math.imul(n ^ (n >>> 15), 1 | n);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Reads one shape of signs.ts: strokes, each with its smooth parts, each with its points. */
function parse(shape: string): Point[][][] {
  return shape.split(" / ").map((stroke) =>
    stroke.split(" | ").map((part) =>
      part.split(" ").flatMap((p): Point[] => {
        const n = p.replace(/[()]/g, "").split(",").map(Number);
        if (n.length === 2) return [n as Point];
        const [cx, cy, rx, ry, from, to] = n, steps = Math.ceil(Math.abs(to - from) / 30);
        return Array.from({ length: steps + 1 }, (_, i) => {
          const a = ((from + ((to - from) * i) / steps) * Math.PI) / 180;
          return [cx + rx * Math.cos(a), cy + ry * Math.sin(a)];
        });
      }),
    ),
  );
}

const far = (a: Point, b: Point) => Math.hypot(b[0] - a[0], b[1] - a[1]);
const mix = (a: Point, b: Point, t: number): Point => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];

/** A smooth curve through all points (centripetal Catmull-Rom: it makes no loops where points lie close together). */
function smooth(p: Point[]): Point[] {
  if (p.length < 3) return p;
  const end = (a: Point, b: Point, c: Point): Point => [3 * a[0] - 3 * b[0] + c[0], 3 * a[1] - 3 * b[1] + c[1]]; // goes on with the same bend
  const all = [end(p[0], p[1], p[2]), ...p, end(p[p.length - 1], p[p.length - 2], p[p.length - 3])];
  const out: Point[] = [p[0]];
  for (let i = 1; i < all.length - 2; i++) {
    const [a, b, c, d] = all.slice(i - 1, i + 3);
    const t1 = Math.sqrt(far(a, b)) || 1e-6, t2 = t1 + (Math.sqrt(far(b, c)) || 1e-6), t3 = t2 + (Math.sqrt(far(c, d)) || 1e-6);
    const steps = Math.max(2, Math.ceil(far(b, c) / 3));
    for (let s = 1; s <= steps; s++) {
      const t = t1 + ((t2 - t1) * s) / steps;
      const ab = mix(a, b, t / t1), bc = mix(b, c, (t - t1) / (t2 - t1)), cd = mix(c, d, (t - t2) / (t3 - t2));
      out.push(mix(mix(ab, bc, t / t2), mix(bc, cd, (t - t1) / (t3 - t1)), (t - t1) / (t2 - t1)));
    }
  }
  return out;
}

/** The same line with points at equal distances. */
function even(p: Point[], step: number): Point[] {
  const out: Point[] = [p[0]];
  let left = step;
  for (let i = 1; i < p.length; i++) {
    let a = p[i - 1];
    for (let d = far(a, p[i]); d >= left; d = far(a, p[i])) {
      a = mix(a, p[i], left / d);
      out.push(a);
      left = step;
    }
    left -= far(a, p[i]);
  }
  const last = p[p.length - 1];
  if (far(out[out.length - 1], last) > step / 4 || out.length === 1) out.push(last);
  return out;
}

/** A line of ink through these points: the width changes a little, as with a real pen. */
export function stroke(points: Point[], color: Ink, thick: number, seed: string): Stroke {
  const path = even(points, 2), roll = dice(seed), waves = [roll() * 6, roll() * 6];
  const length = path.reduce((sum, p, i) => sum + (i ? far(path[i - 1], p) : 0), 0);
  const width = path.map((_, i) => {
    const s = i * 2; // pixels from the beginning
    const press = 1 + 0.07 * Math.sin(s / 23 + waves[0]) + 0.05 * Math.sin(s / 9 + waves[1]);
    const ends = Math.min(1, 0.82 + s / 60, 0.78 + (length - s) / 50); // the pen touches down and lifts
    return length < 4 ? thick * 1.25 : thick * press * ends;
  });
  return { path, width, length, color, start: 0, end: 0 };
}

export const canWrite = (text: string) => [...text].every((c) => c === " " || (SAME[c] ?? c) in SIGNS || c in RAISED);

/**
 * Writes one line. `x` is its left edge, `y` the middle of the capital letters, `height` their height in pixels.
 * `used` counts how often each sign was written on this board: the three versions take turns, so that two equal signs side by side never look the same.
 */
export function write(text: string, { x, y, height, color, used }: { x: number; y: number; height: number; color: Ink; used: Map<string, number> }): Written {
  const size = height / 100, thick = height * 0.1;
  const out: Written = { strokes: [], boxes: [], x };
  const signs = [...text];
  signs.forEach((raw, at) => {
    const top = y - height / 2, left = out.x;
    if (raw === " ") {
      out.x += SPACE * size;
      return out.boxes.push({ left, top, right: out.x, bottom: top + height });
    }
    const [sign, scale, up] = RAISED[raw] ?? [SAME[raw] ?? raw, 1, 0];
    if (!(sign in SIGNS)) throw new Error(`The board cannot write “${raw}”.`);
    const version = used.get(sign) ?? 0, roll = dice(`${sign}${version % 3}`), wild = () => roll() * 2 - 1;
    used.set(sign, version + 1);
    // Three versions of one shape: a little wider or narrower, a little slanted, each point a little beside its place.
    const wide = 1.08 + 0.05 * wild(), high = 1 + 0.025 * wild(), slant = 0.035 + 0.03 * wild(), lift = 1.6 * wild();
    const place = ([px, py]: Point): Point => {
      const h = 100 - py;
      return [left + ((px + 1.3 * wild()) * wide + h * slant) * scale * size, top + (up + (100 - h * high + lift + 1.3 * wild()) * scale) * size];
    };
    const strokes = parse(SIGNS[sign]).map((parts) => {
      const placed = parts.map((p) => p.map(place));
      for (let i = 1; i < placed.length; i++) if (parts[i][0].join() === parts[i - 1][parts[i - 1].length - 1].join()) placed[i][0] = placed[i - 1][placed[i - 1].length - 1]; // the pen stays at the corner
      return placed;
    });
    let right = Math.max(...strokes.flat(2).map((p) => p[0]));
    if (sign === "√") {
      // Its bar reaches over what follows, up to the next space.
      const under = signs.slice(at + 1).join("").split(" ")[0];
      const bar = strokes[0][3], end = write(under, { x: bar[0][0] + 6 * size, y, height, color, used: new Map(used) }).x;
      bar[1] = [end - GAP * size + 4 * size, bar[0][1] + 1];
      right = bar[0][0] - 7 * size;
    }
    out.strokes.push(...strokes.map((parts, i) => stroke(parts.flatMap(smooth), color, thick * (scale < 1 ? 0.75 : 1), `${sign}${version % 3}${i}`)));
    out.x = right + GAP * size;
    out.boxes.push({ left, top, right, bottom: top + height });
  });
  return out;
}

/** A line under something, with a slight bow, as by hand. */
export function underline(box: Box, color: Ink): Stroke {
  const y = box.bottom + 13, w = box.right - box.left;
  return stroke(smooth([[box.left - 8, y + 2], [box.left + w * 0.35, y - 1.5], [box.left + w * 0.7, y + 0.5], [box.right + 10, y - 3]]), color, 5.5, `line${Math.round(w)}`);
}

/** One round around something. The end passes the beginning, as by hand. */
export function circle(box: Box, color: Ink): Stroke {
  const cx = (box.left + box.right) / 2, cy = (box.top + box.bottom) / 2, rx = (box.right - box.left) / 2 + 24, ry = (box.bottom - box.top) / 2 + 17;
  const points = Array.from({ length: 15 }, (_, i): Point => {
    const a = ((-110 - i * 27.5) * Math.PI) / 180, grow = 1 + i * 0.004;
    return [cx + rx * grow * Math.cos(a), cy + ry * grow * Math.sin(a)];
  });
  return stroke(smooth(points), color, 5.5, `round${Math.round(rx)}`);
}

/** The box around a part of a line: `target` inside `text`, whose characters have these boxes. */
export function find(target: string, text: string, boxes: Box[]): Box {
  const all = [...text], wanted = [...target], at = all.findIndex((_, i) => wanted.every((c, k) => all[i + k] === c));
  const some = at < 0 ? boxes : boxes.slice(at, at + wanted.length);
  return { left: Math.min(...some.map((b) => b.left)), top: Math.min(...some.map((b) => b.top)), right: Math.max(...some.map((b) => b.right)), bottom: Math.max(...some.map((b) => b.bottom)) };
}

/** How long a hand needs: for a stroke, and for the way through the air to the next one. */
const drawing = (s: Stroke) => 0.07 + s.length / 520;
const moving = (from: Point, to: Point) => 0.05 + far(from, to) / 1100;
/** The time that the strokes would like to have, in seconds. */
export const natural = (strokes: Stroke[]) => strokes.reduce((sum, s, i) => sum + drawing(s) + (i ? moving(strokes[i - 1].path[strokes[i - 1].path.length - 1], s.path[0]) : 0), 0);

/** Gives each stroke its time: they begin at `from` and take their natural time, or less if only `seconds` are free. */
export function timed(strokes: Stroke[], from: number, seconds = Infinity): Stroke[] {
  const pace = Math.min(1, seconds / natural(strokes));
  let t = from;
  return strokes.map((s, i) => {
    if (i) t += moving(strokes[i - 1].path[strokes[i - 1].path.length - 1], s.path[0]) * pace;
    const start = t;
    t += drawing(s) * pace;
    return { ...s, start, end: t };
  });
}
