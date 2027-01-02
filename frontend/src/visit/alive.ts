/**
 * What the face of an avatar does while he listens and thinks: a nod where the caller pauses, a smile or a serious look when the words ask for it, eyes that go aside
 * for a thought, and between that breath, blinks, small glances and a head that is never quite still. Only numbers here, in degrees and shares; facePainter.ts draws them.
 * Nothing repeats: a loop of a few seconds is what made the listening face look false (owner, 29 Dec 2026).
 */
import type { Cue, Mood } from "../session/cues";
import type { ReactionMessage } from "../session/reactions";
import type { CallState } from "../session/types";

/** Where things are in the picture, measured by hand. All lengths are pixels of the picture. */
export interface AliveMap {
  size: [number, number];
  /** The private file with the keys of the face (benchmark/liveportrait/face_keys.py). Where it is missing: today's warping if `head` and `eyes` are known, else the still picture. */
  keys?: string;
  /** Made by AI, so his picture may be bent: the live face comes out of it and goes back into it (session/match.ts). Never for the picture of a real person. */
  bends?: boolean;
  head?: { x: number; y: number; rx: number; ry: number; chin: number; pivot: [number, number] };
  /** From corner to corner, at seven places equally far apart: the fold above the eye, the lower edge of the upper lashes, and where they lie when the eye is closed. */
  eyes?: { left: number; right: number; lines: [number, number, number][] }[];
  /** Half the width of head and body at six heights, from the top; from `still` downwards nothing breathes. */
  body: { x: number; outline: [number, number][]; still: number };
  hands?: { x: number; y: number; rx: number; ry: number; wrist: [number, number] }[];
}

/** Left, right, up and down as the caller sees the picture. 0 everywhere is the portrait itself. */
export interface Pose {
  breath: number; // 0 to 1
  sway: number; // pixels of the picture at the height of the head
  lean: number; // 0 to 1: a little nearer to the caller
  down: number; // degrees, + chin down
  turn: number; // degrees, + to the left
  tilt: number; // degrees, + clockwise
  lids: number; // 0 open, 1 closed
  lookX: number; // -1 to 1, + to the right
  lookY: number; // -1 to 1, + up
  glad: number; // 0 to 1
  serious: number; // 0 to 1
  brows: number; // 0 to 1, up
  lower?: number; // 0 to 1: brows a little together and down, of somebody who thinks along (only "focused")
  hands: { roll: number; x: number; y: number }[];
}

export interface Now {
  speaking: boolean;
  /** The live face lies over the head: the head below it waits in the pose of the portrait, so that one goes over into the other without a jump. */
  covered: boolean;
  /** The live face comes and goes at once, so his eyelids hide it (AlivePicture.tsx). Else it bends from this picture and back into it (session/bend.ts). */
  cut?: boolean;
  /** The rented computer is still starting: for minutes nobody hears the caller, so he only sits there, calmly, and answers no sound (owner, 31 Dec 2026). */
  waits?: boolean;
  state: CallState;
}

/** From the first sound of an answer to the first live picture that is shown (AlivePicture.tsx): in that time the head is back in the pose of the portrait. */
export const COMES_S = 0.2;
const ENDED = { much: 0.55, stays: 2.5, goes: 5, blink: [1.15, 1.7] as const }; // after his answer he looks as he spoke, and the smile of the portrait comes back slowly. He blinks when he has finished, as people do
const KEPT = 0.65; // as serious as portrait_serious.png on the face server
const NOD_GAP_S = 2.6;
const EYE_DEG = 17; // so far do the eyes turn at 1
const WAITS = 0.5; // so much of the head's movement is left while he waits

const ease = (u: number) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * u * (10 + u * (6 * u - 15))); // starts and ends without a jerk
const soon = (u: number) => (u <= 0 ? 0 : u >= 1 ? 1 : 1 - (1 - u ** 1.25) ** 3); // seen at once, and it ends without a jerk: as brows go up when somebody is spoken to
const clamp = (x: number, a: number, b: number) => Math.min(b, Math.max(a, x));
const RAD = Math.PI / 180;

/** Goes to a new place, stays, goes on. A new goal in the middle of the way starts from where it is. */
class Settle {
  at = 0;
  to = 0;
  private from = 0;
  private start = 0;
  private time = 1;
  private curve = ease;
  go(to: number, t: number, time: number, curve = ease): void {
    this.step(t);
    this.curve = curve;
    this.from = this.at;
    this.to = to;
    this.start = t;
    this.time = time;
  }
  step(t: number): number {
    return (this.at = this.from + (this.to - this.from) * this.curve((t - this.start) / this.time));
  }
}

/** A slow, soft line through random places, new ones for ever: what is never quite still. About -1 to 1. */
class Wander {
  private v: number[];
  private at = 0;
  private readonly random: () => number;
  private readonly every: number; // seconds from place to place
  constructor(random: () => number, every: number) {
    this.random = random;
    this.every = every;
    this.v = [0, 0, 0, 0].map(() => random() * 2 - 1);
    this.at = random();
  }
  step(dt: number): number {
    for (this.at += dt / this.every; this.at >= 1; this.at -= 1) this.v = [...this.v.slice(1), this.random() * 2 - 1];
    const [a, b, c, d] = this.v, u = this.at;
    return ((1 - u) ** 3 * a + (3 * u ** 3 - 6 * u * u + 4) * b + (-3 * u ** 3 + 3 * u * u + 3 * u + 1) * c + u ** 3 * d) / 4; // a B-spline: no corner anywhere
  }
}

/** Down fast, up slower, and at the end a trace higher than before, as a neck does it. */
const nodAt = (u: number, down: number) => (u <= 0 || u >= 1 ? 0 : u < down ? ease(u / down) : 1 - ease((u - down) / (1 - down)) - 0.1 * Math.sin(Math.PI * ((u - down) / (1 - down))) ** 2 * ((u - down) / (1 - down)));

type Gesture = "nod" | "double" | "lids" | "brow";
/** What he does by himself in a pause, when the server chooses the rest from the words (docs/REACTIONS.md): only small things, for the words are not known yet. By his manner at that moment. */
const BY_HIMSELF: Record<ReactionMessage["emotion"], [Gesture, number][]> = {
  neutral: [["nod", 0.6], ["lids", 0.4]], curious: [["nod", 0.6], ["lids", 0.4]], surprised: [["nod", 0.6], ["lids", 0.4]], glad: [["nod", 0.5], ["double", 0.15], ["lids", 0.35]],
  serious: [["nod", 0.35], ["lids", 0.65]],
};
const HIS_WAIT_S = 0.6; // after a pause: so long the words may take. If nothing comes of them, he nods by himself
const REST_S = 1.2; // after a chosen reaction he does nothing by himself for so long
const MANNER_S = 20; // so long after the last words he keeps their manner
interface Dip { start: number; time: number; down: number; size: number; clause?: number; gone?: number }
const OFF_S = 0.3; // so long it takes to take something back
const WOKEN_S = 1.5; // the caller began just before his own turn was over: then he does not rest first

/** Does less where the computer is too slow, so that lips and voice come first. It hears of every picture that the screen shows. */
export class Pace {
  private gap = 17;  // ms between two pictures of the screen, on average
  private last = 0;
  private since = 0;
  /** Points of the picture for one of the page: 2, 1, 0.5; 0: the photo has to do. It never goes up again, for every change is seen. */
  fine = 2;

  screen(ms: number): void {
    const gap = ms - this.last;
    this.last = ms;
    this.since ||= ms;
    if (gap > 500) return void (this.since = ms); // the tab was hidden
    this.gap += (gap - this.gap) * 0.04;
    if (ms - this.since < 2500 || this.gap < 50) return;
    this.fine = this.fine > 0.5 ? this.fine / 2 : 0;
    this.since = ms;
    this.gap = 17;
  }

  /** ms between two pictures of the still face: 30 a second are enough, and the battery lasts longer. Under his live face (covered) 12, when the time is short. */
  every(covered: boolean): number {
    return covered && this.gap > 28 ? 80 : 30;
  }
}

const SEEN = 0.08; // so much of a brow, of a smile or of a turn of the head can be seen

export class Life {
  private last: number | null = null;
  private was: Now | null = null;
  private heard: Cue[] = [];
  private readonly between = (a: number, b: number) => a + (b - a) * this.random();
  /** Mostly near `middle`, now and then much longer: gaps between blinks and glances are like that. */
  private gap = (middle: number, spread: number, a: number, b: number) =>
    clamp(middle * Math.exp(spread * Math.sqrt(-2 * Math.log(1 - 0.999 * this.random())) * Math.cos(2 * Math.PI * this.random())), a, b);

  private phase: number;
  private period = 4.2;
  private depth = 1;
  private free = new Settle(); // 0: the pose of the portrait, 1: all of what is below
  private calm = 0; // until then nothing begins
  private quiet = new Settle(); // 1: he waits for the start of the call
  private hearing = false;
  private lean = new Settle();

  private head = { down: new Settle(), turn: new Settle(), tilt: new Settle(), sway: new Settle() };
  private nextHead = 0;
  private drift: { down: Wander; turn: Wander; tilt: Wander; sway: Wander; face: Wander };
  private dips: Dip[] = [];
  private lastNod = -1e9;
  private gestures: Gesture[] = [];

  // Only when the server chooses (the cue "reacts"). Without it nothing of this is used.
  private chosen = false;
  private act = { turn: -1, speaking: false, ends: -1e9 }; // the last chosen reaction
  private less = new Settle(); // so much less does he move after serious words
  private large = -1e9; // until then a large movement goes on, and no second one begins
  private back: { at: number; time: number } | null = null; // the head goes back to the middle
  private manner: { is: ReactionMessage["emotion"]; until: number } = { is: "neutral", until: -1e9 };
  private paused: number | null = null; // the caller paused then, and nothing was done about it yet
  private goes: { glad?: number; serious?: number; brows?: number } = {}; // so long the chosen look takes to go

  // Only when he listens while the caller speaks (the cue "listens"). Without it nothing of this is used.
  private listens = false;
  private attends = { on: false, since: -1e9, ends: Infinity, rests: false, way: -1, size: 0, brows: new Settle(), down: new Settle(), turn: new Settle(), tilt: new Settle() };
  private woken = -1e9; // the caller was heard while he could not show it
  private narrow = new Settle(); // the eyes of somebody who thinks along,
  private lower = new Settle(); // and his brows
  private still = -1e9; // until then he does nothing by himself
  private line = { is: -1, clause: -1 }; // what was chosen last while the caller speaks
  private marks: { what: string; from: number[] }[] = [];
  private news: string[] = [];
  private done = [0, 0, 0, 0, 0, 0, 0, 0];

  private mood: Mood = "neutral";
  private glad = new Settle();
  private serious = new Settle();
  private ended = new Settle(); // so much of the calm look with which he spoke is still there
  private endedAt = Infinity;
  private kept = new Settle(); // so serious is he also in the pose in which the live face begins
  private brows = new Settle();
  private moodEnds = Infinity;
  private browEnds = Infinity;

  private look = { x: 0, y: 0, fromX: 0, fromY: 0, start: 0, time: 0.05 };
  private away = false;
  private nextLook = 0;
  private tiny = { x: 0, y: 0, next: 0 };
  private thoughts: number[] = [];
  private thinks = false;

  private blink = { start: -1e9, close: 0.08, shut: 0.04, open: 0.2, size: 1 };
  private nextBlink = 0;
  private hands = [0, 1].map(() => ({ roll: new Settle(), x: new Settle(), y: new Settle(), next: 0 }));
  private readonly random: () => number;
  private readonly bare: boolean;

  /** `bare`: only what is done on purpose, for a film that breathes and blinks by itself (session/steer.ts). */
  constructor(random: () => number = Math.random, bare = false) {
    this.random = random;
    this.bare = bare;
    this.phase = random();
    this.drift = { down: new Wander(random, 0.9), turn: new Wander(random, 1.1), tilt: new Wander(random, 1.4), sway: new Wander(random, 2.3), face: new Wander(random, 2.9) };
  }

  /** Taken at the next picture. */
  take(cue: Cue): void {
    if (cue.type === "reacts") this.chosen = true; // also while he waits for the start of the call
    else if (cue.type === "listens") this.listens = true;
    else this.heard.push(cue);
  }

  /** How much of the pose is allowed just now: 0 when the live face takes over. For tests and films. */
  get freedom(): number {
    return this.free.at;
  }

  /** What can be seen since the last picture, for the first time: "attentive" or line/clause/reaction. To measure (session/times.ts), and only when he listens while the caller speaks. */
  shown(): string[] {
    return this.news.splice(0);
  }
  /** Something is on its way or waits to be taken. */
  get busy(): boolean {
    return this.heard.length > 0 || this.attends.on || this.moodEnds !== Infinity || this.browEnds !== Infinity || this.dips.length > 0 || this.back !== null;
  }
  private mark(what: string): void {
    this.marks = [...this.marks.filter((m) => m.what !== what).slice(-5), { what, from: this.done }];
  }

  /** Somebody begins to speak: brows, eyes and a little of the head turn to him at once. Never twice in the same way. */
  private attend(t: number): void {
    const a = this.attends, { between } = this, again = a.on;
    a.ends = Infinity;
    const sees = Math.max(Math.abs(a.brows.at), (Math.abs(a.down.at) + Math.abs(a.turn.at) + Math.abs(a.tilt.at)) / 6) >= SEEN;
    if (sees && !this.marks.some((m) => m.what === "attentive")) this.news.push("attentive"); // he is so already: nothing new will be seen, and nobody has to wait for it
    if (again && t - a.since < 0.8) return;
    a.on = true;
    a.rests = false;
    a.since = t;
    a.way = (a.way + 1 + Math.floor(this.random() * 3)) % 4;
    a.size = (again ? 0.6 : 1) * between(0.85, 1.15);
    const sad = this.mood === "serious" || this.narrow.to > 0, k = a.size, side = this.random() < 0.5 ? -1 : 1, time = between(0.26, 0.36);
    const [brows, down, turn, tilt] = [[0.7, -1.5, 0.3, 0.2], [0.55, 0.3, 1.2, 1.4], [0.6, 1.9, 0.3, -0.4], [0.78, 0.4, 1.5, -0.5]][a.way];
    a.brows.go(sad ? 0.16 * k : k * brows, t, between(0.13, 0.18), soon); // raised brows after bad news would look cheerful
    a.down.go(k * down * (sad ? 1.4 : 1), t, time, soon);
    a.turn.go(k * turn * side, t, time, soon);
    a.tilt.go(k * tilt * side, t, time, soon);
    if (this.away || Math.hypot(this.look.x, this.look.y) > 0.1) this.lookTo(0, 0, t, true);
    this.nextBlink = Math.max(this.nextBlink, t + between(0.5, 1.6)); // open eyes look at somebody
    this.away = false;
    this.nextLook = t + this.gap(6, 0.4, 2.5, 20);
    this.calm = Math.min(this.calm, t + 0.15);
    this.nextHead = Math.max(this.nextHead, t + between(0.9, 1.8));
    if (!sees) this.mark("attentive");
  }
  private attention(to: number, t: number, time: number, head = to): void {
    const a = this.attends;
    a.brows.go(a.brows.to * to, t, time);
    for (const part of [a.down, a.turn, a.tilt]) part.go(part.to * head, t, time);
  }

  /** The words were corrected, or count no more: what was shown of them goes. */
  private takesBack(t: number): void {
    this.glad.go(0, t, OFF_S);
    this.serious.go(0, t, OFF_S);
    this.narrow.go(0, t, OFF_S);
    this.lower.go(0, t, OFF_S);
    if (this.browEnds !== Infinity || this.brows.to) this.brows.go(0, t, OFF_S);
    this.browEnds = this.moodEnds = Infinity;
    this.mood = "neutral";
    this.goes = {};
    this.still = -1e9;
    for (const d of this.dips) d.gone ??= t;
    if (this.back) this.back = { at: t, time: OFF_S + 0.1 };
    this.line = { is: -1, clause: -1 };
    this.marks = this.marks.filter((m) => m.what === "attentive");
  }

  private lidsDown(t: number, slow = 1, apart = 0): void {
    if (t < this.blink.start + Math.max(apart, this.blink.close + this.blink.shut + this.blink.open)) return;
    this.blink = { start: t, close: this.between(0.07, 0.1) * slow, shut: this.between(0.025, 0.05) * slow, open: this.between(0.16, 0.26) * slow, size: this.random() < 0.15 ? this.between(0.75, 0.9) : 1 };
    this.nextBlink = t + this.gap(6.0, 0.45, 1.4, 14);
  }

  private lookTo(x: number, y: number, t: number, awake = false): void {
    const l = this.look, far = Math.hypot(x - l.x, y - l.y);
    this.look = { x, y, fromX: this.lookNow(t).x, fromY: this.lookNow(t).y, start: t, time: clamp(0.04 + 0.045 * far, 0.04, 0.08) };
    if (!awake && far > 0.3 && this.random() < 0.45) this.lidsDown(t, 1, 2);
  }
  private lookNow(t: number): { x: number; y: number } {
    const l = this.look, u = ease((t - l.start) / l.time);
    return { x: l.fromX + (l.x - l.fromX) * u, y: l.fromY + (l.y - l.fromY) * u };
  }

  /** The caller pauses: a listener shows that he is with him, but not each time and not in the same way. */
  private react(t: number): void {
    const { between } = this;
    if (this.chosen) return this.byHimself(t);
    const [a, b] = this.gestures.slice(-2), late = t - this.lastNod < NOD_GAP_S;
    const all: [Gesture, number][] = late ? [["lids", 0.6], ["brow", 0.4]] : [["nod", 0.5], ["double", 0.24], ["lids", 0.13], ["brow", 0.13]];
    const open = all.filter(([g]) => !(g === b && (g !== "nod" || g === a)));
    let r = this.random() * open.reduce((sum, [, p]) => sum + p, 0);
    const what = open.find(([, p]) => (r -= p) <= 0)?.[0] ?? open[0][0];
    this.gestures = [...this.gestures.slice(-1), what];
    const start = t + between(0, 0.09), still = this.mood === "serious" ? 0.75 : 1;
    if (what === "lids") this.lidsDown(start, between(1.2, 1.5)); // slower than a blink: it says yes too
    else if (what === "brow") {
      this.raise(start, between(0.5, 0.9), between(0.35, 0.8));
      if (!late) this.dips.push({ start: start + 0.1, time: between(0.5, 0.7), down: 0.42, size: between(1.2, 2) });
    } else {
      const size = between(3.2, 6.4) * still, time = between(0.52, 0.78) / still;
      this.dips.push({ start, time, down: between(0.36, 0.46), size });
      if (what === "double") this.dips.push({ start: start + time * between(0.78, 0.92), time: time * between(0.8, 1), down: 0.42, size: size * between(0.45, 0.75) });
      if (this.random() < 0.3) this.lidsDown(start + between(0.02, 0.12), 1, 2);
      this.lastNod = t;
    }
  }

  private byHimself(t: number): void {
    const { between } = this;
    if (t < this.act.ends + REST_S || t < this.large || t < this.still) return;
    const all = BY_HIMSELF[t < this.manner.until ? this.manner.is : "neutral"], late = t - this.lastNod < NOD_GAP_S, [a, b] = this.gestures.slice(-2);
    const open = all.filter(([g]) => (g === "lids" || !late) && !(g === b && (g !== "nod" || g === a)));
    if (!open.length) return;
    let r = this.random() * open.reduce((sum, [, p]) => sum + p, 0);
    const what = open.find(([, p]) => (r -= p) <= 0)?.[0] ?? open[0][0];
    this.gestures = [...this.gestures.slice(-1), what];
    if (what === "lids") return this.lidsDown(t, between(1.2, 1.5));
    this.nod(t, between(0.52, 0.78), between(3, 5.2) * (this.mood === "serious" ? 0.75 : 1), what === "double");
  }

  private nod(t: number, time: number, size: number, twice = false): void {
    const { between } = this, down = between(0.36, 0.46), again = t + time * between(0.78, 0.92);
    this.dips.push({ start: t, time, down, size });
    if (twice) this.dips.push({ start: again, time: time * 0.9, down: 0.42, size: size * between(0.45, 0.75) });
    this.lastNod = t;
    this.large = twice ? again + time * 0.9 : t + time;
  }

  /** A reaction that the server chose from the words, at its moment. It comes, stays and goes as the message says. What does not fit the moment is left out: it is not done later. */
  private does(m: ReactionMessage, t: number, now: Now, talks: boolean): void {
    if (now.covered || now.waits || talks !== (m.phase === "speaking") || (!talks && t < this.calm)) return; // the live face has its own movement, and only one face is ever seen
    const { between, head } = this, comes = m.attack_ms / 1000, stays = m.hold_ms / 1000, goes = m.release_ms / 1000, k = m.intensity, all = comes + stays + goes;
    const large = m.reaction === "nod" || m.reaction === "double_nod" || m.reaction === "head_tilt" || m.reaction === "brief_surprise", serious = m.emotion === "serious";
    const slow = Math.max(comes, 0.5); // a whole head needs longer than a face
    this.paused = null; // the words are answered
    this.manner = { is: m.emotion, until: t + MANNER_S };
    if (large && (t < this.large || (m.reaction.endsWith("nod") && t - this.lastNod < NOD_GAP_S))) return;
    this.act = { turn: m.line === undefined ? m.turn_id : -1, speaking: talks, ends: t + (large ? all : comes + Math.min(stays, 1)) }; // what belongs to the caller's line does not end with an answer that nobody heard
    const curve = this.listens && !talks ? soon : ease;
    if (m.line !== undefined) this.line = { is: m.line, clause: m.clause_id };
    if (this.listens && m.reaction !== "still") this.mark(`${m.line ?? m.turn_id}/${m.clause_id}/${m.reaction}`);
    const look = (of: "glad" | "serious", much: number) => {
      const other = of === "glad" ? "serious" : "glad";
      this[of].go(much, t, comes, curve);
      this[other].go(0, t, Math.min(comes, 0.4));
      if (this.narrow.to) this.narrow.go(0, t, Math.min(comes, 0.4)), this.lower.go(0, t, Math.min(comes, 0.4));
      if (of === "serious" && this.attends.on) this.attention(0.2, t, comes, 1);
      this.goes[of] = goes;
      this.moodEnds = t + comes + stays;
      this.mood = of;
    };
    switch (m.reaction) {
      case "nod":
        this.nod(t, clamp(all, 0.45, 1), (2.8 + 4.2 * k) * (serious ? 0.75 : 1));
        break;
      case "double_nod":
        this.nod(t, clamp(all, 0.45, 0.8), 2.8 + 4 * k, true);
        break;
      case "slow_lids":
        if (t < this.blink.start + this.blink.close + this.blink.shut + this.blink.open) break;
        this.blink = { start: t, close: comes, shut: stays, open: goes, size: 1 };
        this.nextBlink = t + all + this.gap(6, 0.45, 1.4, 14);
        break;
      case "brow_raise":
        this.lift(t, clamp(0.25 + 0.7 * k, 0, 0.9), comes, stays, goes);
        break;
      case "warm_smile":
        look("glad", clamp(0.35 + 0.7 * k, 0, 1));
        break;
      case "soft_concern":
        look("serious", clamp(0.4 + 0.6 * k, 0, 1));
        if (t < this.large) break;
        head.tilt.go(between(0.8, 1.7) * (this.random() < 0.5 ? -1 : 1), t, 1.1);
        head.turn.go(between(-0.6, 0.6), t, 1.1);
        head.down.go(between(0.3, 1.1), t, 1.1);
        this.nextHead = this.moodEnds + between(0, 1);
        break;
      case "focused":
        look("serious", clamp(0.2 + 0.4 * k, 0, 0.5)); // what the serious key has of sad brows is taken away by the next line
        this.lower.go(clamp(0.3 + 0.9 * k, 0, 1), t, comes, curve);
        this.narrow.go(clamp(0.09 + 0.13 * k, 0, 0.18), t, comes, curve);
        if (this.brows.to) this.brows.go(0, t, Math.min(comes, 0.4));
        this.browEnds = Infinity;
        if (t < this.large) break;
        head.down.go(clamp(head.down.at + between(0.5, 1), 0.8, 2.6), t, 0.5); // and nearer: see `near`
        this.softly(head.tilt, 0.5 * head.tilt.at, t, slow);
        this.nextHead = Math.max(this.nextHead, t + comes + stays * between(0.5, 1));
        break;
      case "brief_surprise":
        this.lift(t, clamp(0.45 + 0.6 * k, 0, 1), comes, stays, goes);
        head.down.go(-between(1, 1.8) * (0.5 + k), t, Math.max(comes * 1.4, 0.25)); // a little back
        this.returns(t + comes + stays, goes);
        break;
      case "head_tilt":
        head.down.go(between(-0.2, 0.8), t, slow);
        this.returns(t + this.softly(head.tilt, (1.2 + 2 * k) * (head.tilt.at > 0 ? 1 : -1) * between(0.9, 1.1), t, slow) + stays, goes); // further to the side where it is
        break;
      case "firm":
        look("serious", clamp(0.25 + 0.4 * k, 0, 1));
        this.brows.go(0, t, comes);
        if (t < this.large) break;
        this.softly(head.tilt, 0, t, slow);
        this.softly(head.turn, 0, t, slow);
        this.nextHead = t + all;
        break;
      case "still":
        this.nextHead = Math.max(this.nextHead, t + all);
        if (this.listens) this.still = t + all;
    }
    if (serious && m.reaction !== "soft_concern" && m.reaction !== "firm" && m.reaction !== "focused" && this.mood !== "serious") {
      look("serious", 0.45); // a small nod to bad news is no cheerful one
      this.goes.serious = 2.4;
      this.moodEnds = Math.max(this.moodEnds, t + 2.5);
    }
  }

  private lift(t: number, size: number, comes: number, stays: number, goes: number): void {
    this.brows.go(size, t, comes, this.listens && !this.act.speaking ? soon : ease);
    this.browEnds = t + comes + stays;
    this.goes.brows = goes;
  }
  /** Serious words make him more still. Not from one picture to the next: that was a jump of up to half a degree. */
  private calmer(t: number): number {
    const less = this.mood === "serious" ? 0.5 : 0;
    if (less !== this.less.to) this.less.go(less, t, 0.8);
    return 1 - this.less.step(t);
  }

  /** In this time, or slower if the way is long: a head never jumps. */
  private softly(part: Settle, to: number, t: number, time: number): number {
    const needs = Math.max(time, 0.35, 0.21 * Math.abs(to - part.at));
    part.go(to, t, needs);
    return needs;
  }
  private returns(at: number, time: number): void {
    this.back = { at, time };
    this.large = this.nextHead = at + time;
  }

  private raise(t: number, size: number, hold: number): void {
    this.brows.go(size, t, this.between(0.16, 0.28));
    this.browEnds = t + 0.25 + hold;
  }

  private feel(mood: Mood, t: number): void {
    const { between } = this;
    this.mood = mood;
    if (mood === "glad") {
      this.glad.go(between(0.75, 1), t, 0.4);
      this.serious.go(0, t, 0.4);
      this.moodEnds = t + 0.4 + between(1.6, 2.8);
      if (this.random() < 0.5) this.raise(t, between(0.25, 0.5), between(0.3, 0.7));
    } else if (mood === "serious") {
      this.serious.go(between(0.8, 1), t, 0.55);
      this.glad.go(0, t, 0.35);
      this.moodEnds = t + between(5, 8);
      this.head.tilt.go(between(0.8, 1.7) * (this.random() < 0.5 ? -1 : 1), t, 1.1);
      this.head.turn.go(between(-0.6, 0.6), t, 1.1);
      this.head.down.go(between(0.3, 1.1), t, 1.1);
      this.nextHead = this.moodEnds + between(0, 1);
    } else this.moodEnds = Math.min(this.moodEnds, t + 0.3);
  }

  /** Aside or down for a moment, a little of the head goes with it, and back to the caller. Never the same way twice. */
  private think(t: number): void {
    const { between } = this;
    const ways: [number, number][] = [[0.62, 0.42], [-0.62, 0.42], [0.55, -0.6], [-0.55, -0.6], [0.12, -0.85], [-0.85, 0.05]];
    const open = ways.map((_, i) => i).filter((i) => !this.thoughts.includes(i)), i = open[Math.floor(this.random() * open.length)];
    this.thoughts = [...this.thoughts, i].slice(-3);
    const [x, y] = ways[i], hold = between(0.6, 1.2), k = between(0.8, 1.15);
    this.lookTo(clamp(x * k, -1, 1), clamp(y * k, -1, 1), t);
    this.away = true;
    this.nextLook = t + hold;
    if (t < this.large) return; // his head is busy: only the eyes go
    const time = between(0.45, 0.75);
    this.head.turn.go(-x * between(2, 3.4), t, time);
    this.head.down.go(-y * between(1.6, 2.8), t, time);
    this.head.tilt.go((this.random() < 0.7 ? Math.sign(x) : -Math.sign(x)) * between(0.9, 2), t, time * 1.2);
    this.nextHead = t + hold + between(0.05, 0.25);
    if (y > 0 && !this.chosen) this.raise(t, between(0.25, 0.5), hold * 0.7); // raised brows after bad news look cheerful (docs/reactions/measure.py), so then they come only when they are chosen
  }

  step(t: number, now: Now): Pose {
    const dt = this.last === null ? 0 : clamp(t - this.last, 0, 0.1), was = this.was, { between, head } = this;
    const talks = now.speaking || now.state === "speaking", talked = !!was && (was.speaking || was.state === "speaking");
    if (!was) {
      this.nextBlink = t + between(1, 3);
      this.nextHead = t + between(0.2, 1);
      this.nextLook = t + between(2, 5);
      this.free.go(now.covered || talks ? 0 : 1, t - 10, 1);
      this.quiet.go(now.waits ? 1 : 0, t - 10, 1);
    }
    this.last = t;
    this.was = now;

    // Whose turn is it? The live face needs the pose of the portrait in time; after it the first second is calm.
    if (was && (now.covered !== was.covered || talks !== talked)) {
      if (now.covered || talks) {
        this.free.go(0, t, talks && !talked ? COMES_S : Math.max(COMES_S, 0.26 * this.free.at));
        this.ended.go(0, t, COMES_S);
        this.endedAt = Infinity;
        this.calm = Infinity;
        this.dips = [];
        this.large = -1e9;
        this.back = this.paused = null;
        if (this.attends.on) this.attention(0, t, COMES_S);
        this.attends.on = false;
        this.narrow.go(0, t, COMES_S);
        this.lower.go(0, t, COMES_S);
        this.still = -1e9;
        this.marks = [];
      } else {
        const woken = this.listens && t - this.woken < WOKEN_S;
        this.free.go(1, t, woken ? 0.5 : 1.5);
        if (this.listens && was.covered && talked) { // he spoke with the live face
          this.ended.go(ENDED.much, t, 0.3);
          this.endedAt = t + ENDED.stays;
          if (!woken) this.nextBlink = t + between(...ENDED.blink);
        }
        this.calm = t + (woken ? 0.15 : 1);
        this.nextHead = t + between(0.9, 1.6);
        this.nextLook = t + between(1.8, 4);
        Object.values(head).forEach((h) => h.go(0, t, 0.6));
        this.lookTo(0, 0, t);
        this.away = false;
        this.glad.go(0, t, 0.1);
        this.serious.go(0, t, 0.1);
        this.kept.go(0, t, 1.2);
        this.mood = "neutral";
        this.moodEnds = Infinity;
        this.large = -1e9;
        this.back = null;
        this.goes = {};
        if (woken) this.attend(t);
      }
    }
    if (talks && !now.covered && this.free.to === 0 && this.free.at === 0) this.free.go(0.45, t, 2); // his voice alone, no live face: he is not a photo meanwhile

    if (+!!now.waits !== this.quiet.to) this.quiet.go(now.waits ? 1 : 0, t, 2);
    if (now.waits) {
      this.heard = [];
      this.hearing = false;
      if (this.attends.on && this.attends.ends === Infinity) this.attends.ends = t;
    }
    const quiet = this.quiet.step(t);

    for (const cue of this.heard.splice(0)) {
      if (this.listens && (cue.type === "onset" || cue.type === "speech" || cue.type === "stopped")) {
        if (now.covered || talks) this.woken = t;
        else if (cue.type !== "stopped" || t - this.attends.since > 0.3) this.attend(t);
        if (cue.type === "speech") this.hearing = true;
      } else if (cue.type === "calm") this.attends.ends = Math.min(this.attends.ends, t);
      else if (cue.type === "off") {
        if (cue.line === this.line.is && this.line.clause >= cue.from) this.takesBack(t);
      } else if (cue.type === "over") {
        this.takesBack(t);
        this.hearing = false;
        this.attends.ends = t;
      } else if (cue.type === "speech") this.hearing = true;
      else if (cue.type === "pause") {
        this.hearing = false;
        if (this.attends.on) this.attends.ends = t + between(1.4, 2.2);
        if (cue.spokeS >= 1.2 && t >= this.calm && now.state !== "thinking") {
          if (this.chosen) this.paused = t;
          else this.react(t);
        }
      } else if (cue.type === "reaction") this.does(cue.what, t, now, talks);
      else if (cue.type === "cut") {
        if (cue.turn !== this.act.turn) continue;
        if (this.act.speaking) this.dips = [];
        this.moodEnds = Math.min(this.moodEnds, t); // what is there goes, softly
        this.browEnds = Math.min(this.browEnds, t);
        if (this.back) this.back.at = Math.min(this.back.at, t);
        this.paused = null;
      } else if (cue.type === "mood") {
        if (!now.covered && !talks) {
          if (!this.chosen) this.feel(cue.mood, t); // else the chosen reaction says it, which knows more than the one word
          this.kept.go(cue.keeps && cue.mood === "serious" ? KEPT : 0, t, 0.3);
        }
      } else if (cue.type === "loud" && cue.level > 0.75 && t >= this.calm && t >= this.still && this.browEnds === Infinity && t - this.lastNod > 4 && this.random() < 0.15) this.raise(t, between(0.25, 0.5), between(0.2, 0.5));
    }
    if (this.paused !== null && t >= this.paused + HIS_WAIT_S) {
      this.paused = null;
      if (!talks && !now.covered && t >= this.calm && now.state !== "thinking") this.react(t);
    }
    if (this.back && t >= this.back.at) {
      this.softly(head.tilt, 0, t, this.back.time);
      this.softly(head.down, 0, t, this.back.time);
      this.back = null;
    }
    if (this.attends.on) {
      const a = this.attends;
      if (now.state === "thinking" && a.ends === Infinity && t - a.since > 0.5) a.ends = t + 0.2;
      if (t >= a.ends) {
        this.attention(0, t, 0.6);
        a.on = false;
      } else if (!a.rests && t > a.since + 0.6) {
        a.rests = true;
        this.attention(0.38, t, 0.9, 0.55);
      }
    }
    const near = (this.hearing || this.lower.to > 0) && !now.covered && !talks ? 1 : 0;
    if (near !== this.lean.to) this.lean.go(near, t, near ? between(1.1, 1.7) : between(1.8, 2.8));

    if (this.bare) {
      this.nextHead = this.nextLook = this.nextBlink = Infinity;
      this.paused = null;
    }
    const thinks = now.state === "thinking" && !now.covered && !talks;
    if (thinks && !this.thinks) {
      this.hearing = false; // also when the pause was never told
      this.think(t);
    }
    this.thinks = thinks;

    // Breath: in for two fifths, out, a short rest. No two are equally long or deep.
    this.phase += dt / this.period;
    if (this.phase >= 1) {
      this.phase -= 1;
      this.period = between(3.5, 5);
      this.depth = between(0.8, 1.1);
    }
    const p = this.phase, breath = this.depth * (p < 0.42 ? ease(p / 0.42) : 1 - ease((p - 0.42) / 0.5));

    // The head settles somewhere else now and then. Whoever listens closely moves less.
    if (t >= this.nextHead && t >= this.calm) {
      const time = between(0.7, 1.6) * (1 + quiet), much = this.mood === "serious" ? 0.45 : this.hearing ? 0.75 : 1;
      head.turn.go(much * between(-2.6, 2.6), t, time);
      head.tilt.go(much * between(-1.9, 1.9), t, time * 1.1);
      head.down.go(much * between(-1.1, 1.7), t, time);
      head.sway.go(much * between(-3.6, 3.6), t, time * 1.5);
      this.nextHead = t + time + this.gap(2.1, 0.6, 0.6, 7) * (1 + quiet);
      if (this.random() < 0.25) this.lidsDown(t + 0.1, 1, 2);
    }
    this.dips = this.dips.filter((d) => t < d.start + d.time);
    const nod = this.dips.reduce((sum, d) => sum + d.size * nodAt((t - d.start) / d.time, d.down) * (d.gone === undefined ? 1 : 1 - ease((t - d.gone) / OFF_S)), 0);

    if (t >= this.endedAt) {
      this.ended.go(0, t, ENDED.goes);
      this.endedAt = Infinity;
    }
    // Feelings come soon and go slowly.
    if (t >= this.moodEnds) {
      this.glad.go(0, t, this.goes.glad ?? between(2.4, 3.6));
      this.serious.go(0, t, this.goes.serious ?? between(2.2, 3.2));
      if (this.narrow.to) this.narrow.go(0, t, this.goes.serious ?? 1), this.lower.go(0, t, this.goes.serious ?? 1);
      this.goes = { brows: this.goes.brows };
      this.mood = "neutral";
      this.moodEnds = Infinity;
    }
    if (t >= this.browEnds) {
      this.brows.go(0, t, this.goes.brows ?? between(0.35, 0.6));
      this.goes.brows = undefined;
      this.browEnds = Infinity;
    }

    // Eyes: on the caller, now and then a quick look aside, and always tiny jumps.
    if (t >= this.nextLook && t >= this.calm && t >= this.still) {
      if (this.away) {
        this.lookTo(0, 0, t);
        this.away = false;
        this.nextLook = t + (thinks ? between(0.8, 1.7) : this.gap(this.hearing || now.waits ? 9 : 5.5, 0.5, 2, 20));
      } else if (thinks) this.think(t);
      else {
        const side = between(0.16, this.hearing || now.waits ? 0.34 : 0.55) * (this.random() < 0.5 ? -1 : 1);
        this.lookTo(side, between(-0.35, 0.15), t);
        this.away = true;
        this.nextLook = t + between(0.25, 0.75);
      }
    }
    if (t >= this.tiny.next) this.tiny = { x: between(-0.06, 0.06), y: between(-0.045, 0.045), next: t + this.gap(0.8, 0.6, 0.25, 3) };

    if (t >= this.nextBlink) {
      const twice = t - this.blink.start < 0.7;
      this.lidsDown(t);
      if (!twice && this.random() < 0.1) this.nextBlink = t + between(0.42, 0.6);
    }
    const b = this.blink, s = t - b.start;
    const lids = s < 0 ? 0 : b.size * (s < b.close ? ease(s / b.close) : s < b.close + b.shut ? 1 : 1 - (1 - (1 - clamp((s - b.close - b.shut) / b.open, 0, 1)) ** 2) ** 1.4); // opens fast at first and then slowly

    for (const h of this.hands) {
      if (talks !== talked) h.next = t + (talks ? between(0.1, 0.5) : 0);
      if (t < h.next) continue;
      const time = between(0.5, 0.9), much = talks ? 1 : 0;
      h.roll.go(much * between(-1.3, 1.3) * RAD, t, time);
      h.x.go(much * between(-7, 7), t, time);
      h.y.go(much * between(-4, 0.5), t, time);
      h.next = talks ? t + time + between(0.2, 1.4) : Infinity;
    }

    const f = this.free.step(t), still = this.bare ? 0 : this.chosen ? this.calmer(t) : this.mood === "serious" ? 0.5 : 1, { drift } = this, look = this.lookNow(t);
    const moves = f * (1 - (1 - WAITS) * quiet), slow = dt * (1 - 0.5 * quiet);
    const a = this.attends, at = { brows: a.brows.step(t), down: a.down.step(t), turn: a.turn.step(t), tilt: a.tilt.step(t) }, narrow = this.narrow.step(t), lower = f * this.lower.step(t);
    const down = at.down + moves * (head.down.step(t) + 0.55 * still * drift.down.step(slow) + nod);
    const turn = at.turn + moves * (head.turn.step(t) + 0.7 * still * drift.turn.step(slow));
    // The smile of a portrait does not stand still for minutes: at rest it is mostly a little less.
    const face = drift.face.step(dt), glad = this.glad.step(t), rest = this.bare ? 0 : clamp(0.16 + 0.3 * face, 0, 0.36) * (1 - glad);
    const brows = f * this.brows.step(t) + at.brows;
    if (this.marks.length) {
      // only what is done on purpose: breath, the restless head and a glance aside say nothing
      this.done = [glad, this.serious.at, brows, lower, (nod + head.down.at) / 5, head.tilt.at / 5, (Math.abs(at.down) + Math.abs(at.turn) + Math.abs(at.tilt)) / 6, this.marks.some((m) => m.what.endsWith("slow_lids")) ? lids : 0];
      this.marks = this.marks.filter((m) => {
        const sees = this.done.some((v, i) => Math.abs(v - m.from[i]) >= SEEN);
        if (sees) this.news.push(m.what);
        return !sees;
      });
    } else this.done = [glad, this.serious.at, brows, lower, (nod + head.down.at) / 5, head.tilt.at / 5, (Math.abs(at.down) + Math.abs(at.turn) + Math.abs(at.tilt)) / 6, 0];
    return {
      breath: breath * (0.25 + 0.75 * f),
      sway: moves * (head.sway.step(t) + 1.6 * drift.sway.step(slow)),
      lean: f * this.lean.step(t),
      down,
      turn,
      tilt: at.tilt + moves * (head.tilt.step(t) + 0.4 * still * drift.tilt.step(slow)),
      lids: Math.max(lids, f * narrow),
      // The eyes hold the caller while the head moves.
      lookX: clamp(f * (look.x + this.tiny.x) + turn / EYE_DEG, -1, 1),
      lookY: clamp(f * (look.y + this.tiny.y) + down / EYE_DEG, -1, 1),
      glad: f * glad,
      serious: Math.max(f * Math.max(this.serious.step(t), rest), (1 - f) * this.kept.step(t), this.ended.step(t) * (1 - glad)),
      brows: brows > 1 ? 1 : brows,
      ...(lower > 0 && { lower }),
      hands: this.hands.map((h) => ({ roll: h.roll.step(t), x: h.x.step(t), y: h.y.step(t) })),
    };
  }
}
