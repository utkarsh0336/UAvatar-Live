import type { Turn } from "./faces";
import type { Shape } from "./mesh";
import type { Moves } from "./moves";
import type { Thing } from "./things";

/**
 * From one look after the other to a few simple signs: "nods", "looks away", "holds a phone". Each with how sure it is and since when.
 * They are guesses about a moment, never about a person: no feeling is named, nothing is said about age, sex, health or origin, and nobody is recognised.
 * Everything is measured against how this face usually is in this call, which is forgotten with the page. No browser is needed here.
 */
export const NAMES = ["here", "gone", "several", "screen", "away", "down", "nod", "shake", "smile", "puzzled", "surprised", "phone", "drink", "hand", "wave", "near"] as const;
export type Name = (typeof NAMES)[number];
export interface Sign {
  name: Name;
  /** 0 to 1. Nothing here is ever sure: 0.9 is the most. */
  sure: number;
  /** When it began, in the same milliseconds as the looks. */
  since: number;
}
/** What one picture gave. A part that is not there was not looked for this time. */
export interface Look {
  at: number;
  /** How many faces; the nearest one's direction, and its shape where the face mesh is used. */
  faces?: number;
  /** `rough`: from five points only, where up and down is hardly known; `lost`: the mesh found no face there, so nobody can say that somebody looks at the screen. */
  head?: Turn & { size: number; x: number; y: number; rough?: boolean; lost?: boolean };
  shape?: Shape;
  moves?: Moves;
  things?: Thing[];
  /** Whether a hand is up, and where its wrist is, in pixels. */
  hand?: { up: boolean; x: number };
}

/** The borders, found with the "tune" pictures and films (docs/school/modules/M10.md says how often they are right, and what was set only after a first look at the others).
 * Degrees, or shares of the face; `smile` and `frown` are shares of a movement (moves.ts). `frown` is switched off: with 0.065 only 2 of 6 frowns were seen, and once it was talk. */
export const BORDER = { away: 29, far: 34, down: 15, rough: 9, swing: 4.5, near: 1.28, smile: 0.08, frown: Infinity, raised: 1.3 };
/** How long something must hold before it counts, and how long it must be missing before it ends. */
const HOLD: Partial<Record<Name, [number, number]>> = {
  here: [0, 2500], gone: [3000, 300], several: [1500, 2500], away: [1200, 500], down: [1200, 500], smile: [600, 700], puzzled: [900, 900], surprised: [350, 700],
  phone: [900, 2600], drink: [900, 2600], hand: [600, 1200], near: [1200, 800],
};
/** A body that was seen so long ago is still there: things are looked for only every two or three seconds (Pace). */
const STALE = 4000;
/** A movement is over when it is seen; it stays in the list for so long, so that whoever listens hears of it. */
const MOVED = 2500;

/** True for a while, not for one picture: begins after `on` milliseconds and ends after `off`. */
class Held {
  since = 0;
  sure = 0;
  is = false;
  private yes = 0;
  private no = 0;
  private readonly on: number;
  private readonly off: number;
  constructor(on: number, off: number) {
    [this.on, this.off] = [on, off];
  }
  say(now: boolean, at: number, sure = 0.7) {
    if (now) {
      this.no = 0;
      this.yes ||= at;
      this.sure = this.is ? this.sure * 0.7 + sure * 0.3 : Math.max(this.sure, sure);
      if (!this.is && at - this.yes >= this.on) ((this.is = true), (this.since = this.yes));
    } else if (this.is || this.yes) {
      this.no ||= at;
      if (at - this.no >= (this.is ? this.off : 250)) ((this.is = false), (this.yes = 0), (this.sure = 0));
    }
    return this.is;
  }
}

const median = (n: number[]) => [...n].sort((a, b) => a - b)[Math.floor(n.length / 2)];
const between = (n: number, low: number, high: number) => Math.max(low, Math.min(high, n));

/** How this face usually is: the middle of what was seen in the last minute, one value every half second. */
class Usual {
  private readonly kept: Record<string, number>[] = [];
  private last = -1e9;
  add(values: Record<string, number>, at: number) {
    if (at - this.last < 500) return;
    this.last = at;
    this.kept.push(values);
    if (this.kept.length > 120) this.kept.shift();
  }
  get ready() {
    return this.kept.length >= 6;
  }
  of(name: string) {
    return median(this.kept.map((k) => k[name]));
  }
}

/** The turns of a movement: how often it changed its direction with at least `least` degrees between, within the time that is given. */
export function swings(values: [number, number][], least: number): number {
  let turns = 0, way = 0, edge = values[0]?.[1] ?? 0;
  for (const [, v] of values) {
    if (way === 0) {
      if (Math.abs(v - edge) >= least) ((way = Math.sign(v - edge)), (edge = v), turns++);
    } else if (Math.sign(v - edge) === way) edge = v;
    else if (Math.abs(v - edge) >= least) ((way = -way), (edge = v), turns++);
  }
  return turns;
}
const reach = (values: [number, number][]) => Math.max(...values.map((v) => v[1])) - Math.min(...values.map((v) => v[1]));

export class Watcher {
  private readonly held = Object.fromEntries(Object.entries(HOLD).map(([n, [on, off]]) => [n, new Held(on, off)])) as Record<Name, Held>;
  private readonly moved = new Map<Name, { at: number; sure: number }>();
  private readonly usual = new Usual();
  private readonly downs: [number, number][] = [];
  private readonly sides: [number, number][] = [];
  private readonly wrists: [number, number][] = [];
  private last?: { side: number; down: number; at: number; size: number; lost?: boolean };
  private body = false;
  private many = false;
  private sawThings = -1e9;
  private screenSince = 0;
  private odd = 0;

  private movement(name: Name, at: number, sure: number) {
    const now = this.moved.get(name);
    if (!now || at - now.at > MOVED) this.moved.set(name, { at, sure });
  }

  /** One picture more. Gives the signs that hold now. */
  look(l: Look): Sign[] {
    const at = l.at, held = this.held;
    if (l.things) {
      const people = l.things.filter((t) => t.what === "person"), phone = l.things.find((t) => t.what === "phone"), cup = l.things.find((t) => t.what === "cup"), h = l.head;
      this.body = people.length > 0;
      this.sawThings = at;
      const [big, ...others] = people.sort((a, b) => b.w * b.h - a.w * a.h); // the same body is sometimes framed twice
      const common = (p: Thing) => Math.max(0, Math.min(p.x + p.w, big.x + big.w) - Math.max(p.x, big.x)) * Math.max(0, Math.min(p.y + p.h, big.y + big.h) - Math.max(p.y, big.y));
      this.many = others.some((p) => p.w * p.h > big.w * big.h * 0.25 && common(p) < p.w * p.h * 0.5);
      held.phone.say(!!phone, at, phone ? between(phone.sure, 0.4, 0.85) : 0);
      // a cup counts only at the face: one that stands on the table says nothing
      held.drink.say(!!cup && !!h && Math.abs(cup.x + cup.w / 2 - h.x) < h.size * 0.8 && cup.y < h.y + h.size * 0.75 && cup.y + cup.h > h.y, at, 0.6);
    }
    if (l.faces !== undefined) {
      const body = this.body && at - this.sawThings < STALE, there = l.faces > 0 || body;
      held.here.say(there, at, l.faces ? 0.9 : 0.6);
      held.gone.say(!there, at, 0.8);
      held.several.say(l.faces > 1 || (this.many && body), at, l.faces > 1 ? 0.8 : 0.5);
    }
    if (l.hand) {
      const up = l.hand.up && !held.away.is && !!this.last && at - this.last.at < 1500; // from the side the network takes a shoulder for a hand
      held.hand.say(up, at, 0.7);
      if (up) this.wrists.push([at, l.hand.x]);
      while (this.wrists.length && at - this.wrists[0][0] > 2500) this.wrists.shift();
      if (this.wrists.length > 3 && swings(this.wrists, (this.last?.size ?? 100) * 0.16) >= 3) this.movement("wave", at, 0.6);
    }
    if (l.head) this.direction(l.head, at);
    else if (l.faces === 0) this.noFace(at);
    if (l.shape && l.head) this.face(l.shape, at, l.moves);
    return this.now(at);
  }

  private direction(head: NonNullable<Look["head"]>, at: number) {
    const held = this.held, straight = this.usual.ready ? { side: between(this.usual.of("side"), -18, 18), down: between(this.usual.of("down"), -15, 22), size: this.usual.of("size") } : { side: 0, down: 4, size: head.size };
    const side = head.side - straight.side, down = head.rough ? (head.down - (this.usual.ready && !head.lost ? straight.down : 0) > BORDER.rough ? BORDER.down + 1 : 0) : head.down - straight.down;
    const aside = Math.abs(side) > (head.rough ? BORDER.far : BORDER.away); // five points take a bent head for a turned one now and then: rather one too few than one wrong
    // whoever looks away or down for long is not "usual" like that; only after three minutes without a break the camera seems to stand somewhere else
    if (aside || Math.abs(down) > BORDER.down) this.odd ||= at;
    else this.odd = 0;
    if (!head.lost && Math.abs(head.side) < 40 && Math.abs(head.down) < 40 && (!this.odd || !this.usual.ready || at - this.odd > 180_000)) this.usual.add({ side: head.side, down: head.down, size: head.size }, at);
    this.last = { side, down, at, size: head.size, lost: head.lost };
    held.away.say(aside, at, between(0.5 + (Math.abs(side) - BORDER.away) / 60, 0.5, 0.85));
    held.down.say(!aside && down > BORDER.down, at, between(0.5 + (down - BORDER.down) / 50, 0.5, 0.8));
    held.near.say(this.usual.ready && head.size > straight.size * BORDER.near, at, 0.6);
    for (const [list, v] of [[this.downs, head.down], [this.sides, head.side]] as const) {
      list.push([at, v]);
      while (at - list[0][0] > 1900) list.shift();
    }
    if (this.downs.length < 5) return;
    const nods = swings(this.downs, BORDER.swing), shakes = swings(this.sides, BORDER.swing * 1.4), [up, across] = [reach(this.downs), reach(this.sides)];
    if (nods >= 3 && up > across * 1.2) this.movement("nod", at, nods > 3 ? 0.8 : 0.65);
    else if (shakes >= 3 && across > up * 1.5) this.movement("shake", at, shakes > 3 ? 0.8 : 0.65);
  }

  /** No face, but perhaps somebody: whoever turned the head aside before it was lost still looks aside; whoever bent it still looks down. Otherwise nobody knows. */
  private noFace(at: number) {
    const held = this.held, was = this.last, fresh = !!was && at - was.at < 1500, body = this.body && at - this.sawThings < STALE;
    if (!body) ((this.last = undefined), held.away.say(false, at), held.down.say(false, at));
    else if (held.away.is || (fresh && Math.abs(was.side) > BORDER.away * 0.75)) held.away.say(true, at, 0.55);
    else if (held.down.is || (fresh && was.down > BORDER.down * 0.6)) held.down.say(true, at, 0.5);
    for (const n of ["smile", "puzzled", "surprised", "near"] as const) held[n].say(false, at);
    this.downs.length = this.sides.length = 0;
  }

  private readonly calm = new Usual();
  private readonly lately: [number, Shape][] = [];
  /** The mouth of somebody who talks opens and closes all the time: so the middle of the last second counts, not one picture. */
  private face(s: Shape, at: number, m?: Moves) {
    const held = this.held;
    if (Math.abs(s.side) > 28 || Math.abs(s.down) > 28) return ["smile", "puzzled", "surprised"].forEach((n) => held[n as Name].say(false, at));
    this.calm.add({ open: s.open, brow: s.brow, eyes: s.eyes, side: s.side, ...m }, at);
    this.lately.push([at, s]);
    while (at - this.lately[0][0] > 900) this.lately.shift();
    if (!this.calm.ready) return;
    const more = (n: "open" | "brow" | "eyes") => median(this.lately.map(([, one]) => one[n])) - this.calm.of(n);
    // surprise opens eyes and mouth; a smile and a frown are read from the movements below
    const raised = more("brow") / 0.016 + more("open") / 0.03 + more("eyes") / 0.03;
    const ahead = Math.abs(s.side - this.calm.of("side")) < 8; // a head that turns bends every face a little
    if (m) this.small(m, ahead && s.size < this.usual.of("size") * 1.15 && more("eyes") < 0.008, at);
    held.surprised.say(raised > BORDER.raised && ahead && more("eyes") > 0.012 && more("open") > 0.01, at, between(0.35 + raised / 10, 0.45, 0.7));
  }

  private readonly moves: [number, Moves][] = [];
  /** A smile: more than usual for this face, and not only because the head is bent. A frown: lowered brows and narrowed eyes; who talks or smiles moves them as well, and so does a face that
   * turns or comes nearer, so then it does not count. */
  private small(m: Moves, still: boolean, at: number) {
    this.moves.push([at, m]);
    while (at - this.moves[0][0] > 1500) this.moves.shift();
    const more = (n: "frown" | "smile") => median(this.moves.filter(([t]) => at - t <= 900).map(([, one]) => one[n])) - this.calm.of(n);
    const smile = more("smile"), frown = more("frown"), talks = swings(this.moves.map(([t, one]) => [t, one.mouth]), 0.03) > 1;
    this.held.smile.say(smile > BORDER.smile && this.last!.down < 10, at, between(0.5 + smile, 0.5, 0.85));
    this.held.puzzled.say(frown > BORDER.frown && still && !talks && smile < 0.05 && !this.held.smile.is, at, between(0.3 + frown * 2, 0.4, 0.65));
  }

  private now(at: number): Sign[] {
    const out: Sign[] = [], held = this.held;
    if (held.gone.is) return [{ name: "gone", sure: held.gone.sure, since: held.gone.since }];
    for (const name of Object.keys(HOLD) as Name[]) if (name !== "gone" && held[name].is) out.push({ name, sure: Math.round(held[name].sure * 100) / 100, since: held[name].since });
    const screen = held.here.is && !!this.last && !this.last.lost && at - this.last.at < 1500 && !held.away.is && !held.down.is;
    this.screenSince = screen ? this.screenSince || at : 0;
    if (screen) out.push({ name: "screen", sure: 0.7, since: this.screenSince });
    for (const [name, m] of this.moved) if (at - m.at <= MOVED) out.push({ name, sure: m.sure, since: m.at });
    return out;
  }
}

/** What each look is for. Things, hands and the search for faces are slow and a nod is quick: so they take turns, come seldom, and wait a moment while the head moves. A hand that is up is
 * watched more closely, to see whether it waves; and when no face is there, it is soon looked whether somebody is still there. */
export class Pace {
  private hand = -1e9;
  private moves = -1e9;
  private empty = false;
  private head?: Look["head"];
  private readonly last = { things: -1e9, search: -1e9, arms: -1e9 };
  private readonly rest: number;
  constructor(rest = 2500) {
    this.rest = rest;
  }
  next(at: number): { things: boolean; search: boolean; arms: boolean } {
    const last = this.last, wait = at - this.moves < 700, due = (what: keyof typeof last, rest: number) => at - last[what] >= (wait ? rest * 2 : rest) && ((last[what] = at), true);
    const things = due("things", this.empty ? Math.min(1000, this.rest) : this.rest), search = !things && due("search", 5000);
    return { things, search, arms: !things && !search && due("arms", at - this.hand < 2500 ? 600 : 2000) };
  }
  saw(look: Look) {
    if (look.hand?.up) this.hand = look.at;
    if (look.faces !== undefined) this.empty = look.faces === 0;
    if (look.head && this.head && Math.hypot(look.head.side - this.head.side, look.head.down - this.head.down) > 4) this.moves = look.at;
    this.head = look.head;
  }
}
