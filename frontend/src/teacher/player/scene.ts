/**
 * What the player shows at one second of a lesson: the pose or the movement, where the teacher stands, the view, the sentence.
 * Like the board, it is a function of the second alone. All pixels are those of the stage (trainer/data/poses.json).
 */
import { penAt, type Board, type Cue, type Pen, type Stage } from "../board/board.ts";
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
  /** His arm goes into another pose without a clip of its own: the old picture goes over softly into the new one. */
  soft: boolean;
}

/** The rules of poses.json: up or down at most this far from the height of the pose, and at most this far to the left of his own place. */
export const UP_DOWN = 60;
export const LEFT = 150;
/** When a line or a pointing is done he goes back to his place in so many seconds; before the next one he comes in the same time. A long way takes longer: so many pixels a second. */
const EASE = 0.6;
const WALK = 450;
/** Beside a clip a still picture of him begins to breathe and sway, and stops again, within so many seconds. */
const WAKES = 0.4;
/** Groups of strokes that follow each other within this time are one piece of writing: in between he does not go back to his place. */
const PAUSE = 1.2;
/** From one line to the next only his hand goes, in so many seconds (trainer/live/timeline.py, REACH). */
const REACH = 0.5;
/** He turns the page with his hand: in so many seconds (SWEEP there), from here to there, and the old page goes with it. */
export const SWEEP = 0.7;
const SWEEPS: [Point, Point] = [[1010, 320], [680, 300]];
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

/** May he make this movement in the middle of an answer? Only one that begins and ends where he stands, and never while his hand writes or he is on his way. */
export const mayMove = (movement: string, scene: Pick<Scene, "pose" | "pen" | "movement">, ways: Geometry["ways"]): boolean =>
  !scene.pen && !scene.pose.startsWith("write") && (scene.movement?.to ?? scene.pose) === scene.pose && ways[movement]?.[0] === scene.pose && ways[movement][1] === scene.pose;

/** The pose at this second, and the movement that runs. */
function bodyAt(g: Geometry, t: number) {
  let pose = "ready", hop: { from: string; k: number } | null = null; // hop: from one line to the next only his hand goes, and no movement leads there
  for (const c of g.cues) {
    if (c.what !== "movement" || c.at > t) continue;
    const [from, to] = g.ways[c.id] ?? [pose, pose];
    if (from !== pose && from.startsWith("write") && pose.startsWith("write")) hop = { from: pose, k: (t - c.at) / REACH };
    if (hop && hop.k >= 1) hop = null;
    if (t < c.at + c.seconds) {
      const { speed, leave, later, over } = fit(c.seconds, c.speed ?? 1, g.film?.(c.id)), into = (t - c.at) * speed, k = Math.min(1, Math.max(0, (into - leave) / over));
      const pieces: Piece[] = [{ from: 0, into, share: 1 - k }, { from: leave + later, into: into + later, share: k }].filter((p) => p.share > 0);
      return { pose: from, movement: { id: c.id, to, part: (t - c.at) / c.seconds, seconds: c.seconds, speed, into: k < 0.5 ? into : into + later, pieces }, hop };
    }
    pose = to;
  }
  return { pose, movement: null, hop };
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

/** The writing poses from the highest stylus to the lowest. In practice mode one picture stands for all of them, and this is empty. */
function arms(g: Geometry): { id: string; x: number; y: number }[] {
  const all = Object.entries(g.poses).flatMap(([id, p]) => (id.startsWith("write") && p.tip ? [{ id, x: p.tip[0], y: p.tip[1] }] : [])).sort((a, b) => a.y - b.y);
  return all.length > 1 && all[all.length - 1].y - all[0].y >= 50 ? all : [];
}

/** The still picture for this height of the stylus: of the four writing poses only the arm is another one, so between two heights the one goes over into the other. */
function byHeight(g: Geometry, y: number, pose: string): Shown & { x: number } {
  const all = arms(g);
  if (!all.length) return { from: pose, to: pose, k: 0, x: g.poses[pose]?.tip?.[0] ?? 0 };
  const n = Math.min(all.length - 2, Math.max(0, all.findIndex((x) => x.y > y) - 1 + (y >= all[all.length - 1].y ? all.length : 0))), [a, b] = [all[n], all[n + 1]];
  const part = Math.min(1, Math.max(0, (y - a.y) / (b.y - a.y)));
  return { from: a.id, to: b.id, k: fade(part, 0.5, 0.24), x: a.x + (b.x - a.x) * part }; // x: where the tip is, if he stands in his place
}

/** How far he goes: the whole teacher (x, y) and in addition only his hand (x, y). */
type Way = [number, number, number, number];
const HOME: Way = [0, 0, 0, 0];
/** Where he is on the stage: how far his body is from its own place, and where the tip of his stylus lies. */
interface Place {
  body: Point;
  tip: Point | null;
}

const mix = <T extends number[]>(a: T, b: T, k: number) => a.map((v, i) => v + (b[i] - v) * k) as T;
const soft = (k: number) => k * k * (3 - 2 * k);
/** How much is seen of the second picture, if the one goes over into the other around this part of the time, and for so long a part of it. */
const fade = (part: number, around: number, long: number) => Math.min(1, Math.max(0, (part - around + long / 2) / long));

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
  let info = hand(g, t, pose);
  if (!info?.tip) return HOME;
  // In a still picture his arm has the height of the pen (byHeight): he stands on the floor and only goes along the line.
  const stands = info.file !== "" && arms(g).length > 0, tip = info.tip;
  if (stands) info = { ...info, tip_y: null };
  const at = (s: number) => { const pen = penIn(board, s); return { pen, tip: stands ? ([byHeight(g, pen[1], pose).x, pen[1]] as Point) : hand(g, s, pose)?.tip ?? tip }; };
  const now = at(t);
  const short = piece.end - piece.start <= 2 * CALM; // an underline: he stands before the middle of it, and his arm makes it
  const near = Array.from({ length: 9 }, (_, i) => at(short ? piece.start + (i / 8) * (piece.end - piece.start) : Math.max(piece.start, Math.min(piece.end, t + ((i - 4) / 4) * CALM))));
  const mean = (of: (x: (typeof near)[0]) => number) => near.reduce((sum, x) => sum + of(x), 0) / near.length;
  const body = reach({ ...info, tip: [mean((x) => x.tip[0]), mean((x) => x.tip[1])] }, [mean((x) => x.pen[0]), mean((x) => x.pen[1])]);
  const whole: Point = [now.pen[0] - now.tip[0], now.pen[1] - now.tip[1]], long = Math.hypot(whole[0] - body[0], whole[1] - body[1]);
  // Further than the hand goes alone, the body goes along, as far as the rules allow.
  const most = reach({ ...info, tip: now.tip }, now.pen), [x, y] = long > ARM ? mix(most, body, ARM / long) : body;
  return [x, y, whole[0] - x, whole[1] - y];
}

/** What the teacher reaches for at this second: the pen while it writes, the page while he turns it. */
function aim(g: Geometry, board: Board, t: number, pose: string): { place: Place; pen: Pen | null } | null {
  const piece = pieces(board).find((x) => x.start <= t && t <= x.end);
  if (piece) {
    const [x, y] = writing(g, board, piece, t, pose);
    return { place: { body: [x, y], tip: penIn(board, t) }, pen: penAt(board, t) };
  }
  const page = board.pages.find((p) => p.from > 0 && p.from <= t && t <= p.from + SWEEP);
  if (!page) return null;
  const tip = mix(...SWEEPS, soft((t - page.from) / SWEEP)), info = hand(g, t, pose), body = reach(info, tip);
  return { place: { body: info?.file && arms(g).length ? [body[0], 0] : body, tip }, pen: null };
}

/** The pose that he has at this second, or on his way to the board the one that he will have there. */
function goalAt(g: Geometry, t: number): string {
  const { pose, movement } = bodyAt(g, t);
  return movement?.to.startsWith("write") ? movement.to : pose;
}

/** Whether a clip is seen at this second. Not while only his hand goes to another line. */
function clipAt(g: Geometry, { movement, hop }: ReturnType<typeof bodyAt>): boolean {
  return !!movement && !hop && g.tips?.(movement.id, 0) !== undefined;
}

/** How much he breathes and sways in a still picture, 0 to 1: nothing where a clip ends or begins, else he would leap there. */
function awake(g: Geometry, t: number): number {
  if (!g.tips) return 1;
  let far = WAKES;
  for (const c of g.cues) {
    if (c.what !== "movement" || !c.seconds) continue;
    for (const at of [c.at, c.at + REACH, c.at + c.seconds]) {
      const away = Math.abs(t - at);
      if (away < far && clipAt(g, bodyAt(g, at + (at <= t ? -1e-3 : 1e-3)))) far = away;
    }
  }
  return soft(far / WAKES);
}

/** The moments at which the teacher reaches for something, each with its way at its beginning and at its end. */
function reaches(g: Geometry, board: Board) {
  const out: { start: number; end: number; hold: number; from: Place; to: Place }[] = [], home = { body: [0, 0] as Point, tip: null }, all = pieces(board);
  for (const [n, { start, end }] of all.entries()) {
    const group = board.groups.find((x) => x.start <= end && end <= x.end), say = g.cues.find((c) => c.what === "say" && c.step === group?.step);
    // Under what he has just marked his stylus stays while he speaks of it.
    const marks = group?.strokes.length === 1 && group.end - group.start <= 1 && !!say && say.at + say.seconds - end > 1, next = Math.min(all[n + 1]?.start ?? Infinity, ...board.pages.map((p) => p.from).filter((x) => x > end));
    const hold = marks ? Math.max(end, Math.min(say.at + say.seconds - 0.2, next - PAUSE)) : end;
    out.push({ start, end, hold, from: aim(g, board, start, goalAt(g, start + 1e-3))?.place ?? home, to: aim(g, board, end - 1e-3, goalAt(g, end - 1e-3))?.place ?? home });
  }
  for (const { from } of board.pages.filter((p) => p.from > 0)) {
    out.push({ start: from, end: from + SWEEP, hold: from + SWEEP, from: aim(g, board, from, goalAt(g, from + 1e-3))?.place ?? home, to: aim(g, board, from + SWEEP - 1e-3, goalAt(g, from + SWEEP - 1e-3))?.place ?? home });
  }
  return out.sort((a, b) => a.start - b.start);
}

export interface Prepared {
  moments: ReturnType<typeof reaches>;
}
export const prepare = (g: Geometry, board: Board): Prepared => ({ moments: reaches(g, board) });

/** So long he needs for the way of his body, if `room` seconds are free. */
const takes = ({ body }: Place, room: number) => Math.min(Math.max(EASE, Math.hypot(...body) / WALK), room * 0.45);
const between = (a: Place, b: Place, k: number): Place => ({ body: mix(a.body, b.body, k), tip: a.tip && b.tip ? mix(a.tip, b.tip, k) : b.tip ?? a.tip });

/** Everything at this second. */
export function sceneAt(g: Geometry, board: Board, { moments }: Prepared, t: number): Scene {
  const body = bodyAt(g, t), { movement: m, hop } = body, clip = clipAt(g, body), tip = (pose: string) => g.poses[pose]?.tip ?? null;
  const goal = goalAt(g, t), now = aim(g, board, t, goal);
  // Raising and lowering his arm without a clip of its own: only the arm is another one in the second picture, so the stylus goes from the one place to the other.
  const raised = m && !clip && body.pose !== m.to ? [tip(body.pose), tip(m.to)] : hop && !clip ? [tip(hop.from), tip(body.pose)] : [null, null];
  const rest: Place = { body: [0, 0], tip: raised[0] && raised[1] ? mix(raised[0], raised[1], soft(hop ? hop.k : m!.part)) : hand(g, t, body.pose)?.tip ?? null };
  let place = rest;
  if (now && moments.some((x) => x.start <= t && t <= x.end)) place = now.place;
  else {
    const before = [...moments].reverse().find((x) => x.end <= t), after = moments.find((x) => x.start > t);
    const room = (after?.start ?? Infinity) - (before?.hold ?? -Infinity);
    if (before && t <= before.hold) place = before.to;
    else if (before && after && room <= PAUSE + 1e-6) place = between(before.to, after.from, soft((t - before.hold) / room)); // from one to the next
    else if (before && t - before.hold < takes(before.to, room)) place = between(before.to, rest, soft((t - before.hold) / takes(before.to, room))); // back to his place
    else if (after && after.start - t < takes(after.from, room)) place = between(rest, after.from, soft(1 - (after.start - t) / takes(after.from, room))); // on his way to the next
  }
  // Still pictures: one pose turns into the next in the middle of a movement, with a short fade. At the board the picture follows the height of the stylus.
  let shown: Shown = { from: body.pose, to: m?.to ?? body.pose, k: m ? fade(m.part, 0.5, 0.1) : 0 };
  if (!clip && place.tip && (goal.startsWith("write") || (raised[0] && raised[1]))) {
    const high = goal.startsWith("write") ? goal : body.pose, lines = byHeight(g, place.tip[1], high), near = lines.k >= 0.5 ? lines.to : lines.from;
    const low = !m || body.pose === m.to || !raised[0] ? 0 : body.pose === high ? fade(m.part, 0.7, 0.16) : 1 - fade(m.part, 0.3, 0.16); // how much of the pose with the lowered arm is seen
    shown = !low ? lines : body.pose === high ? { from: near, to: m!.to, k: low } : { from: body.pose, to: near, k: 1 - low };
  }
  const seen = shown.k >= 0.5 ? shown.to : shown.from, own = clip ? hand(g, t, seen)?.tip : tip(seen);
  let way: Way = own && place.tip ? [...place.body, place.tip[0] - own[0] - place.body[0], place.tip[1] - own[1] - place.body[1]] : [...place.body, 0, 0];
  // A still picture of him breathes and sways a little, as nobody stands still like a stone; his hand stays where it is.
  if (own && !clip) {
    const much = awake(g, t), x = much * (2.2 * Math.sin(1.17 * t) + 1.1 * Math.sin(0.53 * t + 1)), y = Math.max(much * 1.4 * Math.sin(1.65 * t + 2), -(g.poses[seen]?.top ?? Infinity) - way[1]); // his head stays inside the picture
    way = [way[0] + x, way[1] + y, way[2] - x, way[3] - y];
  }
  const views = g.cues.filter((c) => c.what === "view" && c.at <= t);
  const say = g.cues.find((c) => c.what === "say" && c.at <= t && t < c.at + c.seconds) ?? null;
  const step = [...g.cues].reverse().find((c) => c.at <= t)?.step ?? g.cues[0]?.step ?? "";
  return {
    t, pose: body.pose, movement: m, shown, offset: [way[0], way[1]], arm: [way[2], way[3]], tip: own ? [own[0] + way[0] + way[2], own[1] + way[1] + way[3]] : null, pen: now?.pen ?? null,
    view: (views[views.length - 1]?.id as View) ?? "board", say, step, soft: !!hop,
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
