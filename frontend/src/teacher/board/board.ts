/**
 * The smart board of a lesson: every stroke with its page and its second, worked out once from the lesson and its timeline.
 * What the board shows is a function of the second alone, so a stop, a step back or a reload can never lose or double a stroke.
 */
import type { components } from "../../studio/contract";
import { circle, find, timed, underline, write, type Box, type Ink, type Point, type Stroke } from "./strokes.ts";

type Schemas = components["schemas"];
export type Cue = Schemas["Cue"];
export type Lesson = Schemas["Lesson"];

export interface Stage {
  size: [number, number];
  board_glass: { left: number; top: number; right: number; bottom: number };
  text_area: { left: number; right: number; lines_y: number[]; letter_height: number };
}
/** A glow behind a part of a line: where the teacher has no time to point. */
export interface Glow {
  box: Box;
  start: number;
  end: number;
}
export interface Line {
  step: string;
  line: number;
  text: string;
  color: Ink;
  boxes: Box[];
}
export interface Page {
  /** The second at which it is turned to. */
  from: number;
  strokes: Stroke[];
  glows: Glow[];
  lines: Line[];
}
/** What the pen does at one second: where it is, and if it touches the board. */
export interface Pen {
  at: Point;
  down: boolean;
  step: string;
}
export interface Board {
  pages: Page[];
  /** Each group of strokes with its time, for the pen: in the air between its strokes, on the board in them. */
  groups: { step: string; part: number; start: number; end: number; strokes: Stroke[] }[];
}

const COLORS: Ink[] = ["white", "yellow", "blue"];

/** Lays the whole lesson on its pages. */
export function lay(lesson: Lesson, cues: Cue[], stage: Stage): Board {
  const steps = new Map(lesson.steps.map((s) => [s.id, s]));
  const { left, lines_y, letter_height } = stage.text_area;
  const pages: Page[] = [{ from: 0, strokes: [], glows: [], lines: [] }];
  const groups: Board["groups"] = [];
  const used = new Map<string, number>();
  const pens = new Map<string, number>(); // where the next part of a line begins
  for (const cue of [...cues].sort((a, b) => a.at - b.at)) {
    const page = pages[pages.length - 1], step = steps.get(cue.step);
    if (cue.what === "page") {
      pages.push({ from: cue.at, strokes: [], glows: [], lines: [] });
      pens.clear();
      continue;
    }
    if (!step || !(cue.what === "write" || (cue.what === "say" && step.event === "board.point"))) continue;
    const row = step.line ?? 1, color = (COLORS.includes(step.color as Ink) ? step.color : "white") as Ink;
    const y = lines_y[Math.min(row, lines_y.length) - 1];
    if (step.event === "board.write" && /^\d+$/.test(cue.id)) {
      const part = step.parts[Number(cue.id)];
      let line = page.lines.find((l) => l.step === step.id);
      if (!line) page.lines.push((line = { step: step.id, line: row, text: "", color, boxes: [] }));
      const written = write(part.write, { x: pens.get(step.id) ?? left, y, height: letter_height, color, used });
      pens.set(step.id, written.x);
      line.text += part.write;
      line.boxes.push(...written.boxes);
      const strokes = timed(written.strokes, cue.at, cue.seconds);
      page.strokes.push(...strokes);
      groups.push({ step: step.id, part: Number(cue.id), start: cue.at, end: cue.at + cue.seconds, strokes });
      continue;
    }
    const target = targetBox(page, row, step.target);
    if (!target) continue;
    if (step.event === "board.point") {
      // He points while he says it, or the target glows: the same place on the board either way.
      if (cue.what === "say") page.glows.push({ box: target, start: cue.at, end: cue.at + Math.max(cue.seconds, 1.5) });
    } else if (cue.id === "glow") {
      page.glows.push({ box: target, start: cue.at, end: cue.at + Math.max(cue.seconds, 1.5) });
    } else {
      const mark = step.event === "board.circle" ? circle(target, color === "white" ? "yellow" : color) : underline(target, color);
      const strokes = timed([mark], cue.at, cue.seconds);
      page.strokes.push(...strokes);
      groups.push({ step: step.id, part: 0, start: cue.at, end: cue.at + cue.seconds, strokes });
    }
  }
  return { pages, groups };
}

/** The box of what a step points at: a part of the line, or the whole line. */
export function targetBox(page: Page, row: number, target: string): Box | null {
  const line = [...page.lines].reverse().find((l) => l.line === row);
  if (!line || !line.boxes.length) return null;
  if (!target) return find(line.text.trim(), line.text, line.boxes);
  return find(target, line.text, line.boxes);
}

/** The page that the board shows at this second. */
export const pageAt = (board: Board, t: number) => board.pages.reduce((at, p, i) => (p.from <= t ? i : at), 0);

/** The strokes of a page as they stand at this second: finished ones whole, the one being drawn up to the pen. */
export function inkAt(page: Page, t: number): { stroke: Stroke; part: number }[] {
  return page.strokes.filter((s) => s.start <= t).map((stroke) => ({ stroke, part: stroke.end <= t ? 1 : (t - stroke.start) / Math.max(1e-6, stroke.end - stroke.start) }));
}

export const glowsAt = (page: Page, t: number) => page.glows.filter((g) => g.start <= t && t < g.end);

/** Where the pen is at this second, if a group of strokes is being made. */
export function penAt(board: Board, t: number): Pen | null {
  const group = board.groups.find((g) => g.start <= t && t <= g.end);
  if (!group) return null;
  const { strokes } = group;
  for (let i = 0; i < strokes.length; i++) {
    const s = strokes[i];
    if (t < s.start) {
      // in the air from the end of the last stroke to the beginning of this one
      const before = strokes[i - 1], from = before ? before.path[before.path.length - 1] : s.path[0], since = before ? before.end : group.start;
      const k = s.start - since > 0 ? (t - since) / (s.start - since) : 1;
      return { at: [from[0] + (s.path[0][0] - from[0]) * k, from[1] + (s.path[0][1] - from[1]) * k], down: false, step: group.step };
    }
    if (t <= s.end) return { at: along(s, (t - s.start) / Math.max(1e-6, s.end - s.start)), down: true, step: group.step };
  }
  const last = strokes[strokes.length - 1];
  return { at: last.path[last.path.length - 1], down: false, step: group.step };
}

/** The point at this share of the length of a stroke. */
export function along(s: Stroke, part: number): Point {
  const want = Math.max(0, Math.min(1, part)) * s.length;
  let gone = 0;
  for (let i = 1; i < s.path.length; i++) {
    const [a, b] = [s.path[i - 1], s.path[i]], d = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (gone + d >= want) {
      const k = d ? (want - gone) / d : 0;
      return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k];
    }
    gone += d;
  }
  return s.path[s.path.length - 1];
}

/** How many strokes stand on all pages at this second, whole or in part: for the tests of stop and go on. */
/** The last stroke that has begun at this second: its step, the part of the step and its number in the part. */
export function strokeAt(board: Board, t: number): { step: string; part: number; stroke: number } | null {
  const group = [...board.groups].reverse().find((g) => g.start <= t);
  if (!group) return null;
  const begun = group.strokes.filter((s) => s.start <= t).length;
  return { step: group.step, part: group.part, stroke: Math.max(0, begun - 1) };
}

export const counted = (board: Board, t: number) => board.pages.reduce((n, p) => n + p.strokes.filter((s) => s.start <= t).length, 0);
