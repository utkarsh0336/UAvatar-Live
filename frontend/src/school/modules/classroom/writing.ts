/**
 * His writing on the board of the class, worked out once from the lesson: every stroke with its second, the way of his pen, and how far he goes along with it.
 * As in module 1's own player only his hand makes the strokes. He himself stands still, or goes along so slowly that nobody sees a step.
 * What is seen is a function of the second alone, without a browser (writing.test.ts): a stop, a step back or a reload can never lose or double a stroke.
 */
import { along, canWrite, circle, find, stroke, timed, underline, write, type Box, type Ink, type Point, type Stroke } from "../../../teacher/offers.ts";
import type { Script, Step } from "./live";

/** The lines of the board, on the stage of module 1 (trainer/data/poses.json): the middle of the capital letters, and their height. */
export const TEXT = { left: 680, right: 1460, lines: [170, 272, 374, 476, 578], height: 60 };
/** The size of the font that writes what the pen has no strokes for, and how far below the middle of a line it stands. */
export const FONT = { size: 60, below: 24 };
/** In these steps he stands at the board with his pen. */
export const WRITING = ["board.write", "board.underline", "board.circle"];
/** Where the point of his pen is in each of his writing poses (poses.json: tip_y; the side is measured by module 1 in each avatar's picture). */
const POSES: Record<string, Point> = { write1: [777, 169], write2: [777, 299], write3: [794, 428], write4: [739, 576] };

/** So long before the first stroke he turns to the board, and in this time his hand goes to the first letter. */
const SOON = 0.35;
/** After the last stroke his hand sinks in so many seconds, and he goes back to his place: in this time, or longer if it is far (pixels a second). */
const SINKS = 0.5, HOME = 1.1, WALK = 230;
/** When he does not hold the pen on the board his hand is so far below where it is in his picture. */
const LOW: Point = [-12, 62];
/** So far only his hand goes, to the left and to the right, up and down: up to there the moved arm looks real in every pose. Beyond it he goes along. */
const REACH = { left: 105, right: 125, up: 60 };
/** His hand between two lines: so many pixels a second. */
const AIR = 900;
/** The way that he goes is worked out for so many moments of a second. */
const RATE = 25;

export interface Glow {
  box: Box;
  start: number;
  end: number;
}
/** A line in signs that the pen does not know (words in Hebrew or Arabic): it comes in the font, from its beginning as far as his pen is. */
export interface Words {
  text: string;
  y: number;
  size: number;
  color: Ink;
  rtl: boolean;
  /** Where it begins: its left edge, or its right one from right to left. */
  edge: number;
  /** What is to be seen of it: from the left to the right. */
  from: number;
  to: number;
}
interface Page {
  from: number;
  strokes: Stroke[];
  lines: { line: number; text: string; boxes: Box[]; start: number }[];
  words: (Omit<Words, "from" | "to"> & { way: Stroke[] })[];
  glows: Glow[];
}
/** Steps in which he writes, one after the other: in between he stays at the board. */
interface Piece {
  from: number;
  /** The next step of another kind: he turns to the class. */
  until: number;
  strokes: Stroke[];
  /** The writing pose for each of these strokes. */
  poses: string[];
  /** How far he has gone along, at each moment from the first stroke to the last. */
  way: Point[];
}
/** His hand at one second: the pose, where its pen is in the picture, where it has to be, and how firmly he holds it there (0: his hand is down). */
export interface Hand {
  pose: string;
  tip: Point;
  pen: Point;
  grip: number;
}
/** What stands on the board at one second: finished strokes, those that are being made with their share, words in the font, and what glows. */
export interface Shown {
  done: Stroke[];
  now: { stroke: Stroke; part: number }[];
  words: Words[];
  glows: Glow[];
}
export interface Writing {
  shownAt(t: number): Shown;
  /** null: he does not stand at the board. */
  handAt(t: number): Hand | null;
  /** How far he stands from his place. */
  bodyAt(t: number): Point;
  /** What he adds while he answers, in blue on the next free line. null: there is no room for it. */
  noteAt(t: number, text: string, seconds: number): Shown | null;
}

/** Where the point of his pen is in a picture of him. undefined: he does not write there. */
export const tipOf = (script: Script, pose: string): Point | undefined => script.teacher.tips?.[pose] ?? POSES[pose];
/** From 0 to 1 without a jerk. */
export const soft = (k: number) => ((k = Math.max(0, Math.min(1, k))), k * k * (3 - 2 * k));
const mix = (a: Point, b: Point, k: number): Point => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k];
/** How far only his hand is moved, when he stands at `place` and the point of his pen is at `tip` in his picture. */
export const reach = ({ pen, grip }: Hand, tip: readonly [number, number], place: readonly [number, number]): Point => mix(LOW, [pen[0] - tip[0] - place[0], pen[1] - tip[1] - place[1]], grip);
const between = (v: number, low: number, high: number) => Math.max(low, Math.min(high, v));
const endOf = (s: Stroke) => s.path[s.path.length - 1];
/** How much of a stroke is there: a hand begins it softly and ends it softly. */
const partOf = (s: Stroke, t: number) => { const k = between((t - s.start) / Math.max(1e-6, s.end - s.start), 0, 1); return 0.4 * k + 0.6 * soft(k); };

/** `measure`: how wide a text is in the font of the board, in pixels at its size. */
export function layOut(script: Script, measure: (text: string) => number = (text) => text.length * 30): Writing {
  const rtl = script.direction === "rtl", used = new Map<string, number>();
  const page = (from: number): Page => ({ from, strokes: [], lines: [], words: [], glows: [] });
  const pages = [page(0)], pieces: Piece[] = [], tips = { ...POSES, ...script.teacher.tips };
  const poses = Object.keys(POSES).filter((p) => script.teacher.poses[p]);
  const poseFor = (y: number) => [...poses].sort((a, b) => Math.abs(tips[a][1] - y) - Math.abs(tips[b][1] - y))[0] ?? "";

  let piece: Piece | null = null;
  for (const step of script.steps) {
    const on = pages[pages.length - 1], y = TEXT.lines[(step.line ?? 0) - 1], writes = WRITING.includes(step.event) && y !== undefined;
    if (!writes) {
      if (piece) piece.until = step.start;
      piece = null;
      if (step.event === "board.new_page") pages.push(page(step.start));
      if (step.event === "board.point" && y !== undefined) {
        const box = boxOf(on, step);
        if (box) on.glows.push({ box, start: step.start, end: step.start + step.seconds + 1.5 });
      }
      continue;
    }
    if (!piece) pieces.push((piece = { from: step.start, until: Infinity, strokes: [], poses: [], way: [] }));
    const made = step.event === "board.write" ? line(on, step, y) : mark(on, step), before = piece.strokes[piece.strokes.length - 1];
    if (!made.length) continue;
    // From the line before it he needs a moment to the new one. The words of the first part leave room for that.
    const late = before ? before.end + 0.12 + Math.hypot(made[0].path[0][0] - endOf(before)[0], made[0].path[0][1] - endOf(before)[1]) / AIR - made[0].start : 0;
    if (late > 0) {
      const first = made.filter((s) => s.start < step.start + (step.parts[1]?.at || step.seconds)), last = first[first.length - 1], room = step.start + (step.parts[1]?.at || step.seconds) - last.end;
      for (const s of first) ((s.start += between(late, 0, room)), (s.end += between(late, 0, room)));
    }
    piece.strokes.push(...made);
    piece.poses.push(...made.map(() => poseFor(y)));
  }
  for (const p of pieces) if (p.strokes.length && poses.length) p.way = wayOf(p);

  /** Writes one line, in strokes or in the font, and gives back the way of the pen. */
  function line(on: Page, step: Step, y: number): Stroke[] {
    const parts = step.parts.filter((p) => p.write.trim()), texts = parts.map((p, i) => (i ? p.write : p.write.trimStart())), text = texts.join(""), color = inkOf(step.color, "white"), times = timesOf(step, parts);
    on.lines = on.lines.filter((l) => l.line !== step.line);
    if (!text) return [];
    if (canWrite(text)) {
      const lay = (height: number) => {
        const count = new Map(used), out = { x: TEXT.left, count, rows: [] as ReturnType<typeof write>[] };
        for (const part of texts) out.rows.push(write(part, { x: out.x, y, height, color, used: count })), (out.x = out.rows[out.rows.length - 1].x);
        return out;
      };
      let laid = lay(TEXT.height);
      if (laid.x > TEXT.right) laid = lay((TEXT.height * (TEXT.right - TEXT.left)) / (laid.x - TEXT.left));
      laid.count.forEach((n, sign) => used.set(sign, n));
      const strokes = laid.rows.flatMap((row, i) => timed(row.strokes, step.start + times[i][0], times[i][1]));
      on.strokes.push(...strokes);
      on.lines.push({ line: step.line!, text, boxes: laid.rows.flatMap((r) => r.boxes), start: step.start });
      return strokes;
    }
    const whole = measure(text), k = Math.min(1, (TEXT.right - TEXT.left) / whole), edge = rtl ? TEXT.right : TEXT.left, x = (n: number) => edge + (rtl ? -1 : 1) * measure(text.slice(0, n)) * k;
    let n = 0;
    const way = texts.map((part, i) => {
      const from = n + part.length - part.trimStart().length;
      n += part.length;
      return timed([hills(x(from), x(n), y, color)], step.start + times[i][0], times[i][1])[0];
    });
    on.words.push({ text, y, size: FONT.size * k, color, rtl, edge, way });
    on.lines.push({ line: step.line!, text, start: step.start, boxes: [...text].map((_, i) => ({ left: Math.min(x(i), x(i + 1)), right: Math.max(x(i), x(i + 1)), top: y - TEXT.height / 2, bottom: y + TEXT.height / 2 })) });
    return way;
  }

  /** Draws a line under something, or a round around it. */
  function mark(on: Page, step: Step): Stroke[] {
    const box = boxOf(on, step);
    if (!box) return [];
    const strokes = timed([step.event === "board.circle" ? circle(box, inkOf(step.color, "yellow")) : underline(box, inkOf(step.color, "yellow"))], step.start, Math.max(0.6, step.seconds));
    on.strokes.push(...strokes);
    return strokes;
  }

  /** How he goes along: as little and as evenly as his arm allows. The last stroke leaves him where he is. */
  function wayOf(p: Piece): Point[] {
    const start = p.strokes[0].start, n = Math.max(2, Math.ceil((p.strokes[p.strokes.length - 1].end - start) * RATE) + 1);
    const room = Array.from({ length: n }, (_, i): [Point, Point] | null => {
      const t = start + i / RATE, at = p.strokes.findIndex((s) => s.start <= t + 0.5 / RATE && t - 0.5 / RATE <= s.end);
      if (at < 0) return null;
      const [x] = penIn(p, t), tip = tips[p.poses[at]], rise = lineOf(p.strokes[at]) - tip[1], up = between(rise > 0 ? Math.max(0, rise - REACH.up) : Math.min(0, rise + REACH.up), -56, 60); // his picture reaches 56 pixels below the stage: higher he does not go
      return [[x - tip[0] - REACH.right, x - tip[0] + REACH.left], [up, up]];
    });
    const [x, y] = [0, 1].map((axis) => calm(room.map((r) => r?.[axis] ?? null)));
    return x.map((v, i): Point => [v, y[i]]);
  }

  const pieceAt = (t: number) => { for (let i = pieces.length - 1; i >= 0; i--) if (pieces[i].way.length && pieces[i].from - SOON <= t) return pieces[i]; return null; };
  const notes = new Map<string, Stroke[] | null>();
  const wordsOf = (w: Page["words"][0], t: number): Words | null => {
    const begun = w.way.filter((s) => s.start < t);
    if (!begun.length) return null;
    const far = along(begun[begun.length - 1], partOf(begun[begun.length - 1], t))[0] + (rtl ? -6 : 6);
    return { ...w, from: rtl ? far : w.edge - 20, to: rtl ? w.edge + 20 : far };
  };
  const shown = (strokes: Stroke[], t: number): Shown => {
    const begun = strokes.filter((s) => s.start < t); // in the very second in which it begins there is nothing of it yet: there he goes on after a question
    return { done: begun.filter((s) => s.end <= t), now: begun.filter((s) => s.end > t).map((s) => ({ stroke: s, part: partOf(s, t) })), words: [], glows: [] };
  };
  const pageAt = (t: number) => pages.reduce((at, p) => (p.from <= t ? p : at), pages[0]);

  return {
    shownAt(t) {
      const p = pageAt(t);
      return { ...shown(p.strokes, t), words: p.words.map((w) => wordsOf(w, t)).filter((w) => !!w), glows: p.glows.filter((g) => g.start <= t && t < g.end) };
    },
    handAt(t) {
      const p = pieceAt(t);
      if (!p || t >= p.until) return null;
      const { strokes } = p, first = strokes[0].start, end = strokes[strokes.length - 1].end, i = Math.max(0, strokes.filter((s) => s.start <= t).length - 1), next = strokes[i + 1];
      const pose = next && t > (strokes[i].end + next.start) / 2 ? p.poses[i + 1] : p.poses[i]; // on the way to another line his arm changes in the middle
      return { pose, tip: tips[pose], pen: penIn(p, t), grip: t < first ? soft((t - first + SOON) / (SOON - 0.05)) : 1 - soft((t - end - 0.1) / SINKS) };
    },
    bodyAt(t) {
      const p = pieceAt(t);
      if (!p) return [0, 0];
      const at = (t - p.strokes[0].start) * RATE, last = p.way[p.way.length - 1], after = at - (p.way.length - 1);
      if (after >= 0) return mix(last, [0, 0], soft((after / RATE - 0.1) / Math.max(HOME, Math.hypot(...last) / WALK)));
      const i = Math.max(0, Math.floor(at));
      return mix(p.way[i], p.way[i + 1], Math.max(0, at) - i);
    },
    noteAt(t, text, seconds) {
      const on = pageAt(t).lines.filter((l) => l.start <= t), y = TEXT.lines[Math.max(0, ...on.map((l) => l.line))], key = `${pages.indexOf(pageAt(t))} ${on.length} ${text}`;
      if (!text || text.length > 26 || seconds <= 0) return null;
      if (!canWrite(text)) return y === undefined ? null : { done: [], now: [], glows: [], words: [{ text: text.slice(0, Math.ceil(seconds / 0.13)), y, size: FONT.size, color: "blue", rtl, edge: rtl ? TEXT.right : TEXT.left, from: 0, to: 9999 }] };
      if (!notes.has(key)) {
        const at = (x: number, y: number, height = TEXT.height) => write(text, { x, y, height, color: "blue", used: new Map() }), long = at(TEXT.left, 0).x - TEXT.left, room = TEXT.right - TEXT.left;
        // On the next free line. When the board is full: beside the lowest line that leaves room for it.
        const beside = [...on].sort((a, b) => b.line - a.line).map((l) => ({ x: Math.max(...l.boxes.map((b) => b.right)) + 80, y: TEXT.lines[l.line - 1] })).find((p) => p.x + long <= TEXT.right);
        const made = y !== undefined ? at(TEXT.left, y, TEXT.height * Math.min(1, room / long)) : beside && at(beside.x, beside.y);
        notes.set(key, made ? timed(made.strokes, 0) : null);
      }
      const made = notes.get(key);
      return made ? shown(made, seconds) : null;
    },
  };
}

const INKS: Ink[] = ["white", "yellow", "blue"];
const inkOf = (color: string, otherwise: Ink) => INKS.find((c) => c === color) ?? otherwise;
/** The middle of the line on which a stroke lies. */
const lineOf = (s: Stroke) => { const y = (Math.min(...s.path.map((p) => p[1])) + Math.max(...s.path.map((p) => p[1]))) / 2; return [...TEXT.lines].sort((a, b) => Math.abs(a - y) - Math.abs(b - y))[0]; };

/** When each part of a line is written: its second in the step, and how long. A lesson that nobody has timed yet: one part after the other. */
function timesOf(step: Step, parts: Step["parts"]): [at: number, seconds: number][] {
  const long = parts.map((p) => Math.max(0.2, p.seconds || p.write.trim().length * 0.45)), all = long.reduce((sum, s) => sum + s, 0), k = Math.min(1, Math.max(1, step.seconds) / all);
  if (parts.every((p, i) => !i || p.at > parts[i - 1].at)) return parts.map((p, i) => [p.at, long[i]]);
  return parts.map((_, i) => [long.slice(0, i).reduce((sum, s) => sum + s, 0) * k, long[i] * k]);
}

/** What a step points at on its line: a part of it, or the whole line. */
function boxOf(page: Page, step: Step): Box | null {
  const line = page.lines.find((l) => l.line === step.line), target = step.target.trim();
  return line && line.text.includes(target) ? find(target || line.text.trim(), line.text, line.boxes) : null;
}

/** The way of a pen along words in the font: up and down with the letters. */
function hills(from: number, to: number, y: number, color: Ink): Stroke {
  const n = Math.max(2, Math.round(Math.abs(to - from) / 15));
  return stroke(Array.from({ length: n + 1 }, (_, i): Point => [from + ((to - from) * i) / n, y + (i % 2 ? -14 : 16)]), color, 1, "");
}

/** Where the pen is in a piece of writing. In the air it goes over softly to the next stroke. */
function penIn(p: Piece, t: number): Point {
  const i = p.strokes.filter((s) => s.start <= t).length - 1, s = p.strokes[Math.max(0, i)], next = p.strokes[i + 1];
  if (i < 0) return s.path[0];
  return t > s.end && next ? mix(endOf(s), next.path[0], soft((t - s.end) / (next.start - s.end))) : along(s, partOf(s, t));
}

/** The calmest way through these gates (null: open): it begins at 0, goes as straight as it can, and its corners are round. */
function calm(gates: (Point | null)[]): number[] {
  const n = gates.length, inside = (v: number, i: number) => (gates[i] ? between(v, ...gates[i]) : v), way = gates.map((_, i) => inside(0, i)), over = 2 / (1 + Math.sin(Math.PI / (2 * n)));
  for (let turn = 0; turn < 30 * n; turn++) {
    let moved = 0;
    for (let i = 1; i < n; i++) {
      const was = way[i], middle = i + 1 < n ? (way[i - 1] + way[i + 1]) / 2 : way[i - 1];
      moved = Math.max(moved, Math.abs((way[i] = inside(was + over * (middle - was), i)) - was));
    }
    if (moved < 0.02) break;
  }
  const wide = Math.round(0.35 * RATE), mean = (v: number[]) => v.map((_, i) => { let sum = 0; for (let j = -wide; j <= wide; j++) sum += v[between(i + j, 0, n - 1)]; return sum / (2 * wide + 1); });
  return mean(mean(way));
}
