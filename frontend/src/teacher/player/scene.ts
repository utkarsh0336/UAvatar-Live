/**
 * What the player shows at one second of a lesson: the pose or the movement, where the teacher stands, the view, the sentence.
 * Like the board, it is a function of the second alone. All pixels are those of the stage (trainer/data/poses.json).
 */
import { glowsAt, pageAt, penAt, type Board, type Cue, type Pen, type Stage } from "../board/board.ts";
import type { Point } from "../board/strokes.ts";
import type { Head } from "./face.ts";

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
  /** Where his head is in the picture, if he looks into the camera: the live face goes there. */
  head?: Head | null;
}
export interface Geometry {
  cues: Cue[];
  length: number;
  stage: Stage;
  poses: Record<string, PoseInfo>;
  /** Each movement: the pose it starts in and the pose it ends in. */
  ways: Record<string, [string, string]>;
  /** The tip of the stylus in the real clip of a movement, so many seconds into it, on the stage. null: it is not known or cannot be seen. undefined: there is no real clip. */
  tips?: (movement: string, seconds: number) => Point | null | undefined;
  /** The real clip of a movement, as soon as it is loaded. */
  film?: (movement: string) => Film | null | undefined;
}
/** How many pictures a clip has, how many of them in a second, and after which picture it is seen the least when n of them are left out (clip.json, "skip"). */
export interface Film {
  rate: number;
  pictures: number;
  skip?: number[];
}
/** A part of a clip that is drawn: where this part starts to play, how far it is now (seconds of the clip), and how strongly it is seen. */
export interface Piece {
  from: number;
  into: number;
  share: number;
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
  /** During a movement: its id, the pose it goes to, how far it is (0 to 1), how fast its clip plays, where it is in its clip, and what is drawn of it. */
  movement: { id: string; to: string; part: number; seconds: number; speed: number; into: number; pieces: Piece[] } | null;
  /** The still pictures to draw, which may stand in for the pose (see `stills`). */
  shown: Shown;
  /** How far the teacher is moved from his own place. */
  offset: Point;
  /** How far only his writing hand is moved in addition: it makes the strokes, his body follows the line calmly. */
  arm: Point;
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
/** When a line or a pointing is done he goes back to his place in so many seconds; before the next one he comes in the same time. A long way takes longer: so many pixels a second. */
const EASE = 0.6;
const WALK = 450;
/** Groups of strokes that follow each other within this time are one piece of writing: in between he does not go back to his place. */
const PAUSE = 1.2;
/** The tip of a pointing finger lies so far below the middle of its target, so that the arm covers nothing of that line. */
const BELOW = 45;
/** A tip further from its target than this has not reached it. */
const REACHED = 6;
/** While he writes, his body goes the mean way of so many seconds before and after this one. */
const CALM = 0.6;
/** Further than this only his hand does not go: then the whole teacher follows. */
export const ARM = 90;
/** So far the picture of a clip reaches below the stage (poses.json, clip_frame). */
const CLIP_BELOW = 56;

/** If that is enough, a clip plays a little faster to be ready in time. A clip that is shorter than its movement plays slower, by as much at most; then he stands in his pose. */
const FASTER = 1.3;
/** Else a piece in its middle is left out, and he goes over to the later place in so many seconds of the clip (trainer/steps/finish.py, FADE). */
const FADE = 0.24;

/**
 * How a clip is played when the lesson has only so many seconds for its movement: it always begins and ends in its poses. `leave`: the second of the clip in which he begins to
 * go over to a later place, `later` seconds further behind, for `over` seconds.
 */
export function fit(seconds: number, speed: number, film?: Film | null) {
  const whole = { speed, leave: Infinity, later: 0, over: FADE };
  if (!film || seconds <= 0) return whole;
  const time = Math.round(seconds * speed * film.rate), out = film.pictures - time; // in pictures of the clip
  if (out === 0) return whole;
  if (out < 0) return { ...whole, speed: Math.max(speed / FASTER, (film.pictures - 0.5) / film.rate / seconds) };
  if (film.pictures / time <= FASTER) return { ...whole, speed: (film.pictures - 0.5) / film.rate / seconds };
  const after = film.skip?.[out], over = Math.min(FADE, seconds * speed);
  return after === undefined ? whole : { speed, over, leave: Math.max(0, Math.min((after + 1) / film.rate - over / 2, seconds * speed - over)), later: out / film.rate };
}

/** Whether a movement has a real clip that may be shown: a finished one that I did not refuse. Else it is as if there were none. */
export const shows = (m: { file: string; practice: boolean; state: string; word: string }) => !!m.file && !m.practice && m.state === "done" && m.word !== "again";

/**
 * Where a movement has no real clip yet, another real one may stand in for it: one that begins and ends in the same pose and in which he only waits, or writes instead of
 * writing. Never one that means something, and never for pointing: there the still picture is right.
 */
export function standIn(movement: string, real: string[], ways: Geometry["ways"]): string | null {
  const calm = /^write/.test(movement) ? /^write/ : /^(wait|listen|talk|ask|think|praise)_/.test(movement) ? /^wait_/ : null, [from, to] = ways[movement] ?? [];
  return (calm && from && from === to && real.find((id) => calm.test(id) && ways[id]?.[0] === from && ways[id][1] === to)) || null;
}

/** The pose at this second, and the movement that runs. */
function bodyAt(g: Geometry, t: number) {
  let pose = "ready";
  for (const c of g.cues) {
    if (c.what !== "movement" || c.at > t) continue;
    const [from, to] = g.ways[c.id] ?? [pose, pose];
    if (t < c.at + c.seconds) {
      const { speed, leave, later, over } = fit(c.seconds, c.speed ?? 1, g.film?.(c.id)), into = (t - c.at) * speed, k = Math.min(1, Math.max(0, (into - leave) / over));
      const pieces: Piece[] = [{ from: 0, into, share: 1 - k }, { from: leave + later, into: into + later, share: k }].filter((p) => p.share > 0);
      return { pose: from, movement: { id: c.id, to, part: (t - c.at) / c.seconds, seconds: c.seconds, speed, into: k < 0.5 ? into : into + later, pieces } };
    }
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

/** The pose with its hand as it is at this second: in a real clip the hand moves. */
function hand(g: Geometry, t: number, pose: string): PoseInfo | undefined {
  const m = bodyAt(g, t).movement, tip = m && g.tips?.(m.id, m.into), info = g.poses[pose];
  return tip === undefined || !m ? info : { file: "", frame: [0, 0, 0, 0], tip_y: info?.tip_y ?? null, top: info?.top ?? null, tip: tip ?? info?.tip ?? null, below: CLIP_BELOW };
}

const far = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const tipOf = (info: PoseInfo | undefined, way: Way): Point | null => (info?.tip ? [info.tip[0] + way[0] + way[2], info.tip[1] + way[1] + way[3]] : null);

/** The writing pose whose tip is nearest to this height: still pictures show it while he underlines or circles, where a clip has its own arm. */
function writingPoseFor(g: Geometry, y: number) {
  const writing = Object.keys(g.poses).filter((p) => p.startsWith("write") && g.poses[p].tip && g.poses[p].tip_y != null);
  return writing.sort((a, b) => Math.abs(g.poses[a].tip_y! - y) - Math.abs(g.poses[b].tip_y! - y))[0];
}

/** How far he goes: the whole teacher (x, y) and in addition only his hand (x, y). */
type Way = [number, number, number, number];
const HOME: Way = [0, 0, 0, 0];

const mix = <T extends number[]>(a: T, b: T, k: number) => a.map((v, i) => v + (b[i] - v) * k) as T;
const soft = (k: number) => k * k * (3 - 2 * k);

/** The pieces of writing: from the first stroke to the last one, over the short pauses. */
const pieces = (board: Board) => board.groups.reduce<{ start: number; end: number }[]>((all, { start, end }) => {
  const last = all[all.length - 1];
  if (last && start - last.end <= PAUSE) last.end = end;
  else all.push({ start, end });
  return all;
}, []);

/** Where the pen is in a piece of writing. Between two groups of strokes it goes over softly. */
function penIn(board: Board, t: number): Point {
  const pen = penAt(board, t);
  if (pen) return pen.at;
  const before = [...board.groups].reverse().find((x) => x.end <= t)!, after = board.groups.find((x) => x.start > t)!;
  return mix(penAt(board, before.end)!.at, penAt(board, after.start)!.at, soft((t - before.end) / (after.start - before.end)));
}

/** The way to the pen in a piece of writing: the hand makes the strokes, the body only follows the line. The tip lies on the pen in every moment. */
function writing(g: Geometry, board: Board, piece: { start: number; end: number }, t: number, pose: string): Way {
  const info = hand(g, t, pose), at = (s: number) => ({ pen: penIn(board, s), tip: hand(g, s, pose)?.tip ?? info!.tip! });
  if (!info?.tip) return HOME;
  const now = at(t);
  const near = Array.from({ length: 9 }, (_, i) => at(Math.max(piece.start, Math.min(piece.end, t + ((i - 4) / 4) * CALM))));
  const mean = (of: (x: (typeof near)[0]) => number) => near.reduce((sum, x) => sum + of(x), 0) / near.length;
  const body = reach({ ...info, tip: [mean((x) => x.tip[0]), mean((x) => x.tip[1])] }, [mean((x) => x.pen[0]), mean((x) => x.pen[1])]);
  const whole: Point = [now.pen[0] - now.tip[0], now.pen[1] - now.tip[1]], long = Math.hypot(whole[0] - body[0], whole[1] - body[1]);
  // Further than the hand goes alone, the body goes along, as far as the rules allow.
  const most = reach({ ...info, tip: now.tip }, now.pen), [x, y] = long > ARM ? mix(most, body, ARM / long) : body;
  return [x, y, whole[0] - x, whole[1] - y];
}

/** What the teacher reaches for at this second: the pen while it writes, the target while he points. */
function aim(g: Geometry, board: Board, t: number, pose: string): { way: Way; pen: Pen | null; pose: string; target: Point } | null {
  const piece = pieces(board).find((x) => x.start <= t && t <= x.end);
  if (piece) {
    const pen = penAt(board, t), at = penIn(board, t);
    const marking = g.cues.find((c) => c.what === "movement" && /^(underline|circle)_/.test(c.id) && c.at <= t && t <= c.at + c.seconds);
    const by = marking ? writingPoseFor(g, at[1]) ?? pose : pose;
    return { way: writing(g, board, piece, t, by), pen, pose: by, target: at };
  }
  const pointing = g.cues.find((c) => c.what === "movement" && c.id.startsWith("point_") && c.at <= t && t <= c.at + c.seconds);
  if (pointing) {
    const page = board.pages[pageAt(board, t)], glow = glowsAt(page, t)[0] ?? page.glows.find((x) => x.start >= pointing.at - 1);
    if (glow) {
      const target: Point = [(glow.box.left + glow.box.right) / 2, (glow.box.top + glow.box.bottom) / 2 + BELOW];
      const info = hand(g, pointing.at + pointing.seconds / 2, "aside"), [x, y] = reach(info, target); // his arm is out in the middle
      const rest: Point = info?.tip && g.tips?.(pointing.id, 0) !== undefined ? [target[0] - info.tip[0] - x, target[1] - info.tip[1] - y] : [0, 0]; // a real arm goes the rest
      const k = Math.min(1, ARM / Math.max(1, Math.hypot(...rest)));
      return { way: [x, y, rest[0] * k, rest[1] * k], pen: null, pose: "aside", target };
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
    const middle = c.at + c.seconds / 2, a = aim(g, board, middle, "aside");
    const tip = a && tipOf(hand(g, middle, "aside"), a.way);
    if (a && tip && far(tip, a.target) <= REACHED) continue;
    const into = [...moves].reverse().find((m) => m.at < c.at && g.ways[m.id]?.[1] === "aside" && g.ways[m.id]?.[0] !== "aside");
    const away = moves.find((m) => m.at > c.at && g.ways[m.id]?.[0] === "aside" && g.ways[m.id]?.[1] !== "aside");
    const from = into?.at ?? c.at, until = away ? away.at + away.seconds : c.at + c.seconds;
    if (!moves.some((m) => from <= m.at && m.at < until && g.tips?.(m.id, 0) !== undefined)) out.push([from, until]); // in a real clip he does stand there
  }
  return out;
}

/** The moments at which the teacher reaches for something, each with its way at its beginning and at its end. */
function reaches(g: Geometry, board: Board) {
  const out: { start: number; end: number; from: Way; to: Way }[] = [];
  for (const { start, end } of pieces(board)) {
    const pose = bodyAt(g, start + 1e-3).pose;
    out.push({ start, end, from: aim(g, board, start, pose)?.way ?? HOME, to: aim(g, board, end, pose)?.way ?? HOME });
  }
  for (const c of g.cues.filter((c) => c.what === "movement" && c.id.startsWith("point_"))) {
    const o = aim(g, board, c.at + c.seconds / 2, "aside")?.way ?? HOME;
    out.push({ start: c.at, end: c.at + c.seconds, from: o, to: o });
  }
  return out.sort((a, b) => a.start - b.start);
}

export interface Prepared {
  moments: ReturnType<typeof reaches>;
  ready: [number, number][];
}
export const prepare = (g: Geometry, board: Board): Prepared => ({ moments: reaches(g, board), ready: stills(g, board) });

/** So long he needs for this way, if `room` seconds are free. */
const takes = (way: Way, room: number) => Math.min(Math.max(EASE, Math.hypot(way[0], way[1]) / WALK), room * 0.45);

/** Everything at this second. */
export function sceneAt(g: Geometry, board: Board, { moments, ready }: Prepared, t: number): Scene {
  const body = bodyAt(g, t), m = body.movement;
  const goal = m?.to.startsWith("write") ? m.to : body.pose;
  const now = aim(g, board, t, goal);
  const asReady = ready.some(([a, b]) => a <= t && t <= b), stand = (p: string) => (asReady && p === "aside" ? "ready" : p);
  let way = HOME;
  if (now && moments.some((x) => x.start <= t && t <= x.end)) way = now.way;
  else {
    const before = [...moments].reverse().find((x) => x.end <= t), after = moments.find((x) => x.start > t);
    const room = (after?.start ?? Infinity) - (before?.end ?? -Infinity);
    if (before && after && room <= PAUSE) way = mix(before.to, after.from, soft((t - before.end) / room)); // from one to the next
    else if (before && t - before.end < takes(before.to, room)) way = mix(before.to, HOME, soft((t - before.end) / takes(before.to, room))); // back to his place
    else if (after && after.start - t < takes(after.from, room)) way = mix(HOME, after.from, soft(1 - (after.start - t) / takes(after.from, room))); // on his way to the next
  }
  if (asReady) way = HOME;
  // Still pictures: one pose turns into the next in the middle of a movement, with a short fade. Underlining shows the writing pose of its height.
  let shown: Shown = { from: stand(body.pose), to: stand(body.pose), k: 0 };
  if (m) shown = { from: stand(body.pose), to: stand(m.to), k: Math.min(1, Math.max(0, (m.part - 0.45) / 0.1)) };
  if (now?.pen && now.pose !== goal) shown = { from: now.pose, to: now.pose, k: 0 };
  const seen = shown.k >= 0.5 ? shown.to : shown.from;
  const views = g.cues.filter((c) => c.what === "view" && c.at <= t);
  const say = g.cues.find((c) => c.what === "say" && c.at <= t && t < c.at + c.seconds) ?? null;
  const step = [...g.cues].reverse().find((c) => c.at <= t)?.step ?? g.cues[0]?.step ?? "";
  return {
    t, pose: body.pose, movement: m, shown, offset: [way[0], way[1]], arm: [way[2], way[3]], tip: tipOf(hand(g, t, seen), way), pen: now?.pen ?? null,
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

/**
 * Has the sound of a sentence come to its end, `inside` seconds after the sentence began? A sentence may count longer in the plan than its sound lasts.
 * Then he is quiet until the next one: played again, the sound would begin at its first word, take the clock back with it, and the lesson would never go on.
 */
export const saidAll = (inside: number, sound: { duration: number; ended: boolean }): boolean => inside > sound.duration - (sound.ended ? 0.2 : 0);
