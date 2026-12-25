/**
 * What the player shows at one second of a lesson: the pose or the movement, where the teacher stands, the view, the sentence.
 * Like the board, it is a function of the second alone. All pixels are those of the stage (trainer/data/poses.json).
 */
import { glowsAt, pageAt, penAt, type Board, type Cue, type Pen, type Stage } from "../board/board.ts";
import type { Point } from "../board/strokes.ts";

export interface PoseInfo {
  /** Its picture in the folder of the avatar. */
  file: string;
  /** Where that picture lies on the stage: left, top, width, height. */
  frame: [number, number, number, number];
  /** The point that has to lie on the stroke: the tip of the stylus or of the finger. null: this pose has none. */
  tip: Point | null;
  /** Where the pose holds the stylus, after poses.json. */
  tip_y: number | null;
  /** The first row of the teacher on the stage. */
  top: number | null;
  /** How far the picture reaches below the stage: so far he can be moved up. */
  below: number;
}
export interface Geometry {
  cues: Cue[];
  length: number;
  stage: Stage;
  poses: Record<string, PoseInfo>;
  /** Each movement: the pose it starts in and the pose it ends in. */
  ways: Record<string, [string, string]>;
}
export type View = "close" | "board";
/** What is drawn of him: one pose, or two while one turns into the other (`k` of the second). */
export interface Shown {
  from: string;
  to: string;
  k: number;
}
export interface Scene {
  t: number;
  /** The pose, or during a movement the pose it comes from. */
  pose: string;
  /** During a movement: its id, the pose it goes to, and how far it is (0 to 1). */
  movement: { id: string; to: string; part: number; seconds: number } | null;
  /** The still pictures to draw, which may stand in for the pose (see `stills`). */
  shown: Shown;
  /** How far the teacher is moved from his own place. */
  offset: Point;
  /** Where the tip of the pose that is shown lies now, null if it has none. */
  tip: Point | null;
  pen: Pen | null;
  view: View;
  say: Cue | null;
  step: string;
}

/** The rules of poses.json: up or down at most this far from the height of the pose, and at most this far to the left of his own place. */
export const UP_DOWN = 60;
export const LEFT = 150;
/** When a line or a pointing is done he goes back to his place in so many seconds; before the next one he comes in the same time. */
const EASE = 0.6;
/** The tip of a pointing finger lies so far below the middle of its target, so that the arm covers nothing of that line. */
const BELOW = 45;
/** A tip further from its target than this has not reached it. */
const REACHED = 6;

/** The pose at this second, and the movement that runs. */
function bodyAt(g: Geometry, t: number) {
  let pose = "ready";
  for (const c of g.cues) {
    if (c.what !== "movement" || c.at > t) continue;
    const [from, to] = g.ways[c.id] ?? [pose, pose];
    if (t < c.at + c.seconds) return { pose: from, movement: { id: c.id, to, part: (t - c.at) / c.seconds, seconds: c.seconds } };
    pose = to;
  }
  return { pose, movement: null };
}

/**
 * The offset that puts the tip of this pose on a point, inside the rules: up or down at most 60 pixels from the height of the pose,
 * never higher than its picture reaches below the stage, the head inside the picture, at most 150 pixels to the left.
 */
export function reach(info: PoseInfo | undefined, want: Point): Point {
  if (!info?.tip) return [0, 0];
  const [tx, ty] = info.tip, nominal = info.tip_y ?? ty;
  const y = Math.max(nominal - UP_DOWN, Math.min(nominal + UP_DOWN, want[1]));
  const dy = Math.max(y - ty, -info.below, info.top != null ? -info.top : -Infinity);
  return [Math.max(-LEFT, want[0] - tx), dy];
}

const far = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const tipOf = (info: PoseInfo | undefined, offset: Point): Point | null => (info?.tip ? [info.tip[0] + offset[0], info.tip[1] + offset[1]] : null);

/** The writing pose whose tip is nearest to this height: still pictures show it while he underlines or circles, where a clip has its own arm. */
function writingPoseFor(g: Geometry, y: number) {
  const writing = Object.keys(g.poses).filter((p) => p.startsWith("write") && g.poses[p].tip && g.poses[p].tip_y != null);
  return writing.sort((a, b) => Math.abs(g.poses[a].tip_y! - y) - Math.abs(g.poses[b].tip_y! - y))[0];
}

/** What the teacher reaches for at this second: the pen while it writes, the target while he points. */
function aim(g: Geometry, board: Board, t: number, pose: string): { offset: Point; pen: Pen | null; pose: string; target: Point } | null {
  const pen = penAt(board, t);
  if (pen) {
    const marking = g.cues.find((c) => c.what === "movement" && /^(underline|circle)_/.test(c.id) && c.at <= t && t <= c.at + c.seconds);
    const by = marking ? writingPoseFor(g, pen.at[1]) ?? pose : pose;
    return { offset: reach(g.poses[by], pen.at), pen, pose: by, target: pen.at };
  }
  const pointing = g.cues.find((c) => c.what === "movement" && c.id.startsWith("point_") && c.at <= t && t <= c.at + c.seconds);
  if (pointing) {
    const page = board.pages[pageAt(board, t)], glow = glowsAt(page, t)[0] ?? page.glows.find((x) => x.start >= pointing.at - 1);
    if (glow) {
      const target: Point = [(glow.box.left + glow.box.right) / 2, (glow.box.top + glow.box.bottom) / 2 + BELOW];
      return { offset: reach(g.poses.aside, target), pen: null, pose: "aside", target };
    }
  }
  return null;
}

/**
 * Still pictures cannot point higher than their finger: there he stays in "ready" while the target glows (avatar.json of the kit).
 * Gives the times in which "aside" is shown as "ready": from the movement that leads to the side to the one that leads away.
 */
function stills(g: Geometry, board: Board) {
  const moves = g.cues.filter((c) => c.what === "movement");
  const out: [number, number][] = [];
  for (const c of moves.filter((c) => c.id.startsWith("point_"))) {
    const a = aim(g, board, c.at + c.seconds / 2, "aside");
    const tip = a && tipOf(g.poses.aside, a.offset);
    if (a && tip && far(tip, a.target) <= REACHED) continue;
    const into = [...moves].reverse().find((m) => m.at < c.at && g.ways[m.id]?.[1] === "aside" && g.ways[m.id]?.[0] !== "aside");
    const away = moves.find((m) => m.at > c.at && g.ways[m.id]?.[0] === "aside" && g.ways[m.id]?.[1] !== "aside");
    out.push([into?.at ?? c.at, away ? away.at + away.seconds : c.at + c.seconds]);
  }
  return out;
}

/** The moments at which the teacher reaches for something, each with its offset at its beginning and at its end. */
function reaches(g: Geometry, board: Board) {
  const out: { start: number; end: number; from: Point; to: Point }[] = [];
  for (const grp of board.groups) {
    const pose = bodyAt(g, grp.start + 1e-3).pose;
    out.push({ start: grp.start, end: grp.end, from: aim(g, board, grp.start, pose)?.offset ?? [0, 0], to: aim(g, board, grp.end, pose)?.offset ?? [0, 0] });
  }
  for (const c of g.cues.filter((c) => c.what === "movement" && c.id.startsWith("point_"))) {
    const o = aim(g, board, c.at + c.seconds / 2, "aside")?.offset ?? [0, 0];
    out.push({ start: c.at, end: c.at + c.seconds, from: o, to: o });
  }
  return out.sort((a, b) => a.start - b.start);
}

export interface Prepared {
  moments: ReturnType<typeof reaches>;
  ready: [number, number][];
}
export const prepare = (g: Geometry, board: Board): Prepared => ({ moments: reaches(g, board), ready: stills(g, board) });

const mix = (a: Point, b: Point, k: number): Point => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k];
const soft = (k: number) => k * k * (3 - 2 * k);

/** Everything at this second. */
export function sceneAt(g: Geometry, board: Board, { moments, ready }: Prepared, t: number): Scene {
  const body = bodyAt(g, t), m = body.movement;
  const goal = m?.to.startsWith("write") ? m.to : body.pose;
  const now = aim(g, board, t, goal);
  const asReady = ready.some(([a, b]) => a <= t && t <= b), stand = (p: string) => (asReady && p === "aside" ? "ready" : p);
  let offset: Point = [0, 0];
  if (now && moments.some((x) => x.start <= t && t <= x.end)) offset = now.offset;
  else {
    const before = [...moments].reverse().find((x) => x.end <= t), after = moments.find((x) => x.start > t);
    if (before && after && after.start - before.end <= 1.2) offset = mix(before.to, after.from, soft((t - before.end) / (after.start - before.end))); // from one group to the next
    else if (before && t - before.end < EASE) offset = mix(before.to, [0, 0], soft((t - before.end) / EASE)); // back to his place
    else if (after && after.start - t < EASE) offset = mix([0, 0], after.from, soft(1 - (after.start - t) / EASE)); // on his way to the next
  }
  if (asReady) offset = [0, 0];
  // Still pictures: one pose turns into the next in the middle of a movement, with a short fade. Underlining shows the writing pose of its height.
  let shown: Shown = { from: stand(body.pose), to: stand(body.pose), k: 0 };
  if (m) shown = { from: stand(body.pose), to: stand(m.to), k: Math.min(1, Math.max(0, (m.part - 0.45) / 0.1)) };
  if (now?.pen && now.pose !== goal) shown = { from: now.pose, to: now.pose, k: 0 };
  const seen = shown.k >= 0.5 ? shown.to : shown.from;
  const views = g.cues.filter((c) => c.what === "view" && c.at <= t);
  const say = g.cues.find((c) => c.what === "say" && c.at <= t && t < c.at + c.seconds) ?? null;
  const step = [...g.cues].reverse().find((c) => c.at <= t)?.step ?? g.cues[0]?.step ?? "";
  return {
    t, pose: body.pose, movement: m, shown, offset, tip: tipOf(g.poses[seen], offset), pen: now?.pen ?? null,
    view: (views[views.length - 1]?.id as View) ?? "board", say, step,
  };
}

/** The beginning of the step before this second's step: "one step back". Within the first second of a step it goes to the step before. */
export function stepBack(g: Geometry, t: number): number {
  const starts = [...new Set(g.cues.map((c) => c.step))].map((s) => Math.min(...g.cues.filter((c) => c.step === s).map((c) => c.at))).sort((a, b) => a - b);
  const now = starts.filter((s) => s <= t);
  const here = now[now.length - 1] ?? 0;
  return t - here > 1 ? here : (now[now.length - 2] ?? 0);
}
