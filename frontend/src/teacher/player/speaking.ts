/**
 * His speaking films (speaking.json beside the lesson, trainer/steps/speaking_lesson.py): what he says to the class, and how he waits and listens, was filmed before.
 *
 * What is shown at a second is worked out here, as a function of the plan alone. Three views, as in a lesson that was really filmed, and between them only cuts:
 *   board   camera 1: he beside the board, in his film
 *   near    camera 2: head and chest. The greeting, the most important sentence, the goodbye
 *   alone   the board without him, a little closer: where nothing but a still picture of him could be shown for longer than half a second (a turn without a good clip)
 * Without films nothing of this happens: the lesson is as it was. The lesson plays with one camera or with two; the data says it (`cameras`).
 */
import type { Cue } from "../board/board.ts";
import type { Seen } from "./layers.ts";
import type { View } from "./scene.ts";

export interface Sentence {
  id: string;
  /** The second of the film at which it begins. */
  at: number;
  seconds: number;
  /** Its words: the sentences of an answer come without a name. */
  text: string;
}
export type Camera = [left: number, top: number, width: number];
export interface SpeakingFilm {
  id: string;
  /** With how many cameras the lesson plays it. */
  cameras: number[];
  what: "speak" | "wait" | "listen";
  /** Empty: he waits or listens, and the film may begin at any place. */
  sentences: Sentence[];
  /** In the folder of the lesson. */
  file: string;
  seconds: number;
  practice: boolean;
  word: string;
  /** Where it lies on the stage, and the part of the stage that the near camera shows. */
  place: [number, number, number, number];
  camera: Camera;
  /** He ends above the lower edge of the stage: only the near camera can show it. */
  near: boolean;
}
/** speaking.json */
export interface Speaking {
  cameras: number;
  films: SpeakingFilm[];
}

/**
 * The films that this lesson plays, and `wide`: those in which camera 1 sees every sentence, for the button "Board". What does not pass is not shown (the word "again"),
 * practice films only where the drawn clips are wanted too. If a film for two cameras is missing, camera 1 has the whole run of sentences; with one camera only it is used.
 */
export function chosen(data: Speaking | undefined, practice: boolean): { films: SpeakingFilm[]; wide: SpeakingFilm[] } {
  const all = data?.films ?? [], good = (f: SpeakingFilm) => !!f.file && f.word !== "again" && (!f.practice || practice);
  const films = all.filter((f) => good(f) && f.cameras.includes(1) && f.cameras.includes(2));
  const wide = all.filter((f) => good(f) && f.cameras.includes(1));
  const inside = (f: SpeakingFilm, of: SpeakingFilm) => f.sentences.every((s) => of.sentences.some((x) => x.id === s.id));
  const cut = all.filter((f) => !f.cameras.includes(1)), runs = all.filter((f) => !f.cameras.includes(2));
  for (const run of runs) {
    const parts = cut.filter((f) => inside(f, run)), whole = parts.length > 0 && parts.every(good);
    if (data!.cameras === 2 ? whole || !good(run) : !good(run)) films.push(...parts.filter((f) => good(f) && (data!.cameras === 2 || !f.near)));
    else films.push(run);
  }
  if (data?.cameras === 2) films.push(...cut.filter((f) => good(f) && !runs.some((run) => inside(f, run))));
  return { films, wide };
}

/** The sound leads, and the film may be this far from it, in seconds. */
export const APART = 0.04;
/** A film goes over into the next picture of him in so many seconds, while the camera stays. */
export const GOES_OVER = 0.2;
/** A still pose alone for longer than this is not shown. */
export const STILL = 0.5;
/** The camera changes so long before the next work at the board begins. */
const CUT = 0.1;
/** Between two sentences it changes so long before the second one, or in the middle of a short pause. */
const EARLY = 0.25;
/** The board alone stays for so long at least: never two cuts one after the other. */
const LOOK = 2;
/** A sentence is the one that he was filmed with if it lasts as long, in seconds. */
export const SAME = 0.1;
/** A sentence that begins a moment late still belongs to the film that runs. */
const LATE = 0.08;
/** The board without him: the part of the stage with the writing. */
export const BOARD: Camera = [410, 40, 1116];

export interface Moment {
  film: SpeakingFilm;
  second: number;
}

/** The place in the films for a sentence and the second in it. null: no film has it, or its film would already say the next sentence, which does not sound yet. */
export function momentOf(films: SpeakingFilm[], id: string, seconds: number): Moment | null {
  for (const film of films) {
    const n = film.sentences.findIndex((s) => s.id === id);
    if (n < 0) continue;
    const second = film.sentences[n].at + seconds;
    return second < (n + 1 < film.sentences.length ? film.sentences[n + 1].at + LATE : film.seconds) ? { film, second } : null;
  }
  return null;
}

/** So long the film rests between this sentence and the next one of the same film. 0: they do not follow each other in a film. */
export function restBetween(films: SpeakingFilm[], id: string, next: string): number {
  for (const { sentences } of films) {
    const n = sentences.findIndex((s) => s.id === id);
    if (n >= 0 && sentences[n + 1]?.id === next) return Math.max(0, sentences[n + 1].at - sentences[n].at - sentences[n].seconds);
  }
  return 0;
}

/** A time of the lesson in which a film can be seen. */
export interface Stretch {
  from: number;
  until: number;
  film: SpeakingFilm;
  /** The second of the film at `from`. */
  starts: number;
  /** Camera 2 shows it. Else camera 1, at the times `faces`: in between a movement has a clip that passed. */
  near: boolean;
  faces: Span[];
}
type Span = [from: number, until: number];

/** `a` without `b`, both sorted and without overlaps. */
function without(a: Span[], b: Span[]): Span[] {
  return a.flatMap(([from, until]) => {
    const out: Span[] = [];
    for (const [x, y] of b) {
      if (y <= from || x >= until) continue;
      if (x > from) out.push([from, x]);
      from = Math.max(from, y);
    }
    if (until > from) out.push([from, until]);
    return out;
  });
}
const joined = (spans: Span[]) =>
  [...spans].sort((a, b) => a[0] - b[0]).reduce<Span[]>((all, [from, until]) => {
    const last = all[all.length - 1];
    if (last && from <= last[1] + 1e-3) last[1] = Math.max(last[1], until);
    else all.push([from, until]);
    return all;
  }, []);

/** Never two cuts within two seconds: a movement that would be seen for less between two views of the board stays unseen, and the board alone stays long enough. */
function calm(alone: Span[], films: Span[], length: number): Span[] {
  const free = without([[0, length]], films);
  return free.flatMap(([from, until]) => {
    const out: Span[] = [];
    for (const [a, b] of alone.filter(([x, y]) => x >= from - 1e-6 && y <= until + 1e-6)) {
      const last = out[out.length - 1];
      if (last && a - last[1] < LOOK) last[1] = b;
      else out.push([a, b]);
    }
    return joined(out.map(([a, b]): Span => {
      const end = Math.min(until, Math.max(b, a + LOOK));
      return [Math.max(from, Math.min(a, end - LOOK)), end];
    }));
  });
}

export interface Films {
  films: SpeakingFilm[];
  stretches: Stretch[];
  /** When the board is shown alone. */
  alone: Span[];
}
export const NONE: Films = { films: [], stretches: [], alone: [] };

/**
 * Where the films lie in the lesson. `ways`: each movement with the pose it begins in and the one it ends in. `has`: this movement has a clip that may be shown.
 * The plan of the session comes piece by piece: what it does not hold yet comes with the next piece.
 */
export function prepareFilms(films: SpeakingFilm[], cues: Cue[], ways: Record<string, [string, string]>, has: (movement: string) => boolean, length: number): Films {
  if (!films.length) return NONE;
  const work = cues.filter((c) => c.what === "say" || c.what === "write" || c.what === "page"), says = new Map(cues.filter((c) => c.what === "say").map((c) => [c.step, c]));
  const moves = cues.filter((c) => c.what === "movement").sort((a, b) => a.at - b.at);
  const clips = joined(moves.filter((m) => has(m.id)).map((m) => [m.at, m.at + m.seconds])).map(([from, until]): Span => {
    // No clip leads him away from the board: the camera changes when his last stroke is done. Else he would glide back to his place, with his back to the class.
    const strokes = cues.filter((c) => c.what === "write" && c.id !== "glow" && c.at < until && c.at + c.seconds > from), end = Math.max(...strokes.map((c) => c.at + c.seconds)) + CUT;
    return strokes.length && moves.some((m) => m.id.startsWith("write") && m.at < until && m.at + m.seconds > until - 1e-3) ? [from, Math.min(until, end)] : [from, until];
  });
  // When he stands before the class: in "ready", and no movement leads away from it.
  const ready: Span[] = [];
  let since: number | null = 0;
  for (const m of moves) {
    const [from, to] = ways[m.id] ?? ["ready", "ready"];
    if (from === "ready" && to === "ready") continue;
    if (since !== null && m.at > since) ready.push([since, m.at]);
    since = to === "ready" ? m.at + m.seconds : null;
  }
  if (since !== null && length > since) ready.push([since, length + 1]);

  const laid: (Stretch & { first: number; last: number; lead: number; before: number })[] = [];
  for (const film of films) {
    const here = film.sentences.filter((s) => says.has(s.id));
    if (film.what !== "speak" || !here.length || here.some((s) => Math.abs(says.get(s.id)!.seconds - s.seconds) > SAME)) continue; // filmed with another sound: his lips would not fit
    const mine = new Set(film.sentences.map((s) => s.id)), one = here[here.length - 1], first = says.get(here[0].id)!.at, last = says.get(one.id)!.at + one.seconds;
    const others = work.filter((c) => !(c.what === "say" && mine.has(c.step)));
    const before = Math.max(-Infinity, ...others.filter((c) => c.at < first).map((c) => c.at + c.seconds)), after = Math.min(Infinity, ...others.filter((c) => c.at >= last - 0.05).map((c) => c.at));
    const from = Math.max(0, first - here[0].at, Math.min(first, before + CUT)), rest = film.seconds - one.at - one.seconds;
    // After the last sentence of the lesson he goes on looking at the class.
    const until = after === Infinity && last + rest > length - 1.5 ? length : Math.max(last, Math.min(last + rest, after - CUT));
    laid.push({ from, until, film, starts: 0, near: film.near, faces: [], first, last, lead: here[0].at, before });
  }
  laid.sort((a, b) => a.from - b.from);
  for (const [n, s] of laid.entries()) {
    const past = laid[n - 1];
    if (past && Math.abs(s.before - past.last) < 0.02) { // one sentence follows the other, seen by the other camera: he looks at the class until the cut
      s.from = Math.max(s.first - Math.min(EARLY, (s.first - past.last) / 2), s.first - s.lead);
      const ends = Math.max(past.last, past.first - past.lead + past.film.seconds), short = s.from - ends;
      // The film before ends a moment too early: the next one begins earlier, and for what is left its last picture stays. Else the board would flash up between the two.
      if (short > 0 && short < STILL) s.from = Math.max(ends, s.first - s.lead);
      past.until = short < STILL ? s.from : ends;
    }
    s.starts = s.lead - (s.first - s.from);
  }
  const shown = laid.map((s): Span => [s.from, s.until]);
  for (const s of laid) {
    const all: Span[] = [[s.from, s.until]], faces = without(all, without(all, ready)), unseen = without(without(all, faces), clips);
    s.faces = s.near || !faces.length || unseen.some(([a, b]) => b - a > STILL) ? all : faces; // no clip leads to him: a cut does
  }
  const covered = joined([...clips, ...laid.flatMap((s) => s.faces)]);
  let alone = without([[0, length]], covered).filter(([a, b]) => b - a > STILL);
  // Where he would stand somewhere else in the next picture of the same camera, the board alone comes between, and long enough to be looked at.
  const gaps = alone.map(([a, b]): Span => [a, b]);
  const jumps = (at: number, near: boolean) => gaps.some(([a, b]) => Math.abs(a - at) < STILL || Math.abs(b - at) < STILL) || (!near && !without([[at - 0.01, at + 0.01]], clips).length);
  for (const s of laid) {
    if (s.faces.length !== 1 || s.faces[0][0] !== s.from || s.faces[0][1] !== s.until) continue;
    if (s.from > 0 && jumps(s.from - 0.05, s.near)) alone.push([Math.max(0, s.from - LOOK), s.from]);
    if (s.until < length && jumps(s.until + 0.05, s.near)) alone.push([s.until, Math.min(length, s.until + LOOK)]);
  }
  alone = calm(without(joined(alone), shown), shown, length);
  return { films, alone, stretches: laid.map(({ from, until, film, starts, near, faces }) => ({ from, until, film, starts, near, faces })) };
}

/** What the page knows at this moment. */
export interface Now {
  t: number;
  /** The lesson runs (and does not wait for its plan). */
  playing: boolean;
  /** The sentence that sounds, with the second from the sound itself. */
  spoken: { id: string; seconds: number } | null;
  /** He says something that nobody filmed: an answer to a question that was not known. */
  talks: boolean;
  /** He is on his way or at the board at this second, not before the class. */
  away: boolean;
  /** A question is open. `view`: the side note needs the board. */
  asks: { board: boolean } | null;
  /** The buttons "As the lesson says", "Close" and "Board"; `own`: what the setting of the page chooses at this second. */
  button: "auto" | View;
  own: View;
}
export interface Choice {
  camera: "near" | "board" | "alone";
  /** null: a clip or a pose in which he waits. */
  film: SpeakingFilm | null;
  /** The second of the film. null: he waits or listens, and it runs on and on. */
  second: number | null;
  /** The board behind him is as it was at this second of the lesson: nothing is written while the near camera shows him. */
  since: number;
}

/** What is shown now. null: exactly what the lesson shows without films. `wide`: see `chosen`. */
export function choose({ films, stretches, alone }: Films, { t, playing, spoken, talks, away, asks, button, own }: Now, wide: SpeakingFilm[] = []): Choice | null {
  if (!films.length) return null;
  const silent = (what: "wait" | "listen") => films.find((f) => f.what === what) ?? films.find((f) => f.what !== "speak") ?? null;
  if (asks) {
    const m = spoken && momentOf(films, spoken.id, spoken.seconds), film = m?.film ?? silent("listen"), second = m ? m.second : null;
    if (talks && !m) return null; // the live face says it
    if (!film) return null;
    // He was at the board a moment ago: a cut to near, so that he does not stand somewhere else at once. The board is needed: then he stands beside it all the same.
    const near = film.near || button === "close" || (button === "auto" && !asks.board && (away || own === "close"));
    return { camera: near ? "near" : "board", film, second, since: t };
  }
  const s = stretches.find((x) => x.from <= t && (t < x.until || (x === stretches[stretches.length - 1] && t <= x.until)));
  if (s) {
    const id = spoken && s.film.sentences.some((x) => x.id === spoken.id) ? spoken.id : "";
    let film = playing ? s.film : silent("wait"), second = playing ? (id && momentOf([s.film], id, spoken!.seconds)?.second) || Math.min(s.film.seconds, s.starts + t - s.from) : null;
    if (button === "close" || (button === "auto" && own === "close")) return { camera: "near", film, second, since: s.from };
    if (film?.near && button === "board") { // the same sentence, as camera 1 saw it
      const m = id ? momentOf(wide, id, spoken!.seconds) : null;
      [film, second] = m ? [m.film, m.second] : [null, null];
    }
    if (!film || !s.faces.some(([a, b]) => a <= t && t <= b)) return null;
    return film.near ? { camera: "near", film, second, since: s.from } : { camera: "board", film, second, since: t };
  }
  return button === "auto" && own === "board" && alone.some(([a, b]) => a <= t && t < b) ? { camera: "alone", film: null, second: null, since: t } : null;
}

/** Which sentence of the films has these words. Two questions may end with the same words: then the one that follows the sentence before it. */
export function sentenceOf(films: SpeakingFilm[], text: string, before = ""): Sentence | null {
  const all = films.flatMap((f) => f.sentences).filter((s) => s.text.trim() === text.trim());
  return all.find((s) => restBetween(films, before, s.id) > 0) ?? all[0] ?? null;
}

const canvas = (width: number, height: number) => Object.assign(document.createElement("canvas"), { width, height });

/** Draws him, and lets one picture of him go over softly into the next one. Where the camera changes, it is a cut. */
export class Change {
  private before: HTMLCanvasElement | null = null;
  private both: HTMLCanvasElement | null = null;
  private last: { key: string; camera: string; seen: Seen[]; soft: boolean } | null = null;
  private since = -Infinity;
  /** `key`: what is seen (the film, the movement); `soft`: it is a film, which goes over softly into what comes. Two clips meet in the same pose. */
  draw(ctx: CanvasRenderingContext2D, seen: Seen[], key: string, camera: string, soft: boolean, clock = performance.now() / 1000) {
    const { width, height } = ctx.canvas, last = this.last;
    if (last && last.key !== key) {
      this.since = -Infinity;
      if (last.camera === camera && (soft || last.soft)) {
        const c = (this.before ??= canvas(width, height)).getContext("2d")!;
        c.clearRect(0, 0, width, height);
        show(c, last.seen); // as he was in the last picture of the page
        this.since = clock;
      }
    }
    this.last = { key, camera, seen, soft };
    const k = Math.min(1, (clock - this.since) / GOES_OVER);
    if (k >= 1 || !this.before) return show(ctx, seen);
    const on = (this.both ??= canvas(width, height)).getContext("2d")!;
    on.globalCompositeOperation = "source-over";
    on.clearRect(0, 0, width, height);
    on.globalCompositeOperation = "lighter"; // both together are always whole: the board never shines through him
    on.globalAlpha = 1 - k;
    on.drawImage(this.before, 0, 0);
    for (const [i, x] of seen.entries()) show(on, [x], k * (i ? x.share : 1 - (seen[1]?.share ?? 0)));
    on.globalAlpha = 1;
    ctx.drawImage(this.both, 0, 0);
  }
  /** Nothing was drawn here in this picture of the page: the next one begins with a cut. */
  forget() {
    this.last = null;
    this.since = -Infinity;
  }
}

function show(ctx: CanvasRenderingContext2D, seen: Seen[], alpha = 1) {
  for (const [i, { who, seconds, share, frame, arm }] of seen.entries()) {
    ctx.globalAlpha = alpha * (i ? share : 1);
    who.draw(ctx, seconds, frame[0], frame[1], frame[2], frame[3], arm);
  }
  ctx.globalAlpha = 1;
}

/** A place on the stage, as this camera sees it. */
export const through = ([left, top, wide]: Camera, W: number, [x, y, w, h]: [number, number, number, number]): [number, number, number, number] => {
  const k = W / wide;
  return [(x - left) * k, (y - top) * k, w * k, h * k];
};

/** The board as a camera sees it: near him it lies a little out of focus, as behind a person who is filmed. It is worked out once for each state of the board. */
export class Behind {
  private made = "";
  private picture: HTMLCanvasElement | null = null;
  draw(ctx: CanvasRenderingContext2D, [left, top, wide]: Camera, soft: number, state: string, board: (ctx: CanvasRenderingContext2D) => void) {
    const { width: W, height: H } = ctx.canvas, high = (wide * H) / W, name = `${state} ${left} ${top} ${wide} ${soft}`;
    if (this.made !== name) {
      const whole = canvas(W, H), out = (this.picture ??= canvas(W, H)), o = out.getContext("2d")!;
      board(whole.getContext("2d")!);
      o.imageSmoothingQuality = "high";
      o.filter = soft ? `blur(${soft}px)` : "none";
      const over = soft * 3; // beyond the edges, else they would be darker
      o.drawImage(whole, 0, 0, W, H, (-left * W) / wide - over, (-top * H) / high - over, (W * W) / wide + 2 * over, (H * H) / high + 2 * over);
      this.made = name;
    }
    ctx.drawImage(this.picture!, 0, 0);
  }
}
