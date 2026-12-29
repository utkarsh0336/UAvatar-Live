/**
 * His speaking films (speaking.json beside the lesson, trainer/steps/speaking_lesson.py): what he says to the class, and how he waits and listens, was filmed before.
 *
 * What is shown at a second is worked out here, as a function of the plan alone. There is one camera and it never moves, as in a class that is filmed for YouTube (the owner,
 * 29 December 2026): he stands beside his board the whole time, from the first second to the last one, and no picture ever jumps to another view. A film of head and chest, made
 * when there were two cameras, is laid on the rest of his body (`OnHisBody`). Only the button "Close" brings the near view.
 * Without films nothing of this happens: the lesson is as it was.
 */
import type { Cue } from "../board/board.ts";
import type { Clip, Seen, Teacher } from "./layers.ts";
import type { View } from "./scene.ts";
import type { Point } from "../board/strokes.ts";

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
  /** From the time with two cameras: 2 stands there for a film that began at a cut. The player does not ask for it. */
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
  /** Only head and chest: he ends above the lower edge of the stage. */
  near: boolean;
}
/** speaking.json */
export interface Speaking {
  cameras: number;
  films: SpeakingFilm[];
}

/**
 * The films that this lesson plays. What does not pass is not shown (the word "again"), practice films only where the drawn clips are wanted too. Of two films with the same sentence
 * the longer run is taken, and rather the whole body than head and chest.
 */
export function chosen(data: Speaking | undefined, practice: boolean): SpeakingFilm[] {
  const good = (data?.films ?? []).filter((f) => !!f.file && f.word !== "again" && (!f.practice || practice)), held = new Set<string>(), out = new Set<SpeakingFilm>();
  for (const f of [...good].sort((a, b) => Number(a.near) - Number(b.near) || b.sentences.length - a.sentences.length)) {
    if (f.what === "speak" && f.sentences.every((s) => held.has(s.id))) continue;
    f.sentences.forEach((s) => held.add(s.id));
    out.add(f);
  }
  return good.filter((f) => out.has(f));
}

/** The sound leads, and the film may be this far from it, in seconds. */
export const APART = 0.04;
/** A film goes over into the next picture of him in so many seconds: the camera stays, and nothing of him may jump. */
export const GOES_OVER = 0.2;
/** Between two films the second one begins so long before its sentence, or in the middle of a short pause. */
const EARLY = 0.25;
/** A sentence is the one that he was filmed with if it lasts as long, in seconds. */
export const SAME = 0.1;
/** A sentence that begins a moment late still belongs to the film that runs. */
const LATE = 0.08;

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
}
type Span = [from: number, until: number];

export interface Films {
  films: SpeakingFilm[];
  stretches: Stretch[];
}
export const NONE: Films = { films: [], stretches: [] };

/**
 * Where the films lie in the lesson. `ways`: each movement with the pose it begins in and the one it ends in. He is seen in a film only while he stands before the class.
 * The plan of the session comes piece by piece: what it does not hold yet comes with the next piece.
 */
export function prepareFilms(films: SpeakingFilm[], cues: Cue[], ways: Record<string, [string, string]>, length: number): Films {
  if (!films.length) return NONE;
  const says = new Map(cues.filter((c) => c.what === "say").map((c) => [c.step, c])), moves = cues.filter((c) => c.what === "movement").sort((a, b) => a.at - b.at);
  const ready: Span[] = []; // when he stands before the class: in "ready", and no movement leads away from it
  let since: number | null = 0;
  for (const m of moves) {
    const [from, to] = ways[m.id] ?? ["ready", "ready"];
    if (from === "ready" && to === "ready") continue;
    if (since !== null && m.at > since) ready.push([since, m.at]);
    since = to === "ready" ? m.at + m.seconds : null;
  }
  if (since !== null && length > since) ready.push([since, length]);

  const laid: (Stretch & { first: number; last: number; ends: number })[] = [];
  for (const film of films) {
    const here = film.sentences.filter((s) => says.has(s.id));
    if (film.what !== "speak" || !here.length || here.some((s) => Math.abs(says.get(s.id)!.seconds - s.seconds) > SAME)) continue; // filmed with another sound: his lips would not fit
    const one = here[here.length - 1], first = says.get(here[0].id)!.at, last = says.get(one.id)!.at + one.seconds;
    const place = ready.find(([a, b]) => a <= first + 0.05 && first < b);
    if (!place) continue; // he says it at the board, with his back to the class
    const begins = first - here[0].at, from = Math.max(place[0], begins), ends = begins + film.seconds; // the second at which the film is over
    laid.push({ from, until: Math.min(place[1], place[1] >= length - 1e-3 ? length : ends), film, starts: from - begins, first, last, ends });
  }
  laid.sort((a, b) => a.from - b.from);
  for (const [n, s] of laid.entries()) {
    const past = laid[n - 1];
    if (!past || past.until <= s.from) continue;
    // One sentence follows the other in the same view: the second film begins just before its sentence, and the first one is seen until then.
    const from = Math.max(s.from, s.first - Math.min(EARLY, Math.max(0, s.first - past.last) / 2));
    s.starts += from - s.from;
    past.until = s.from = from;
  }
  return { films, stretches: laid.map(({ from, until, film, starts }) => ({ from, until, film, starts })) };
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
  /** A question is open. */
  asks: boolean;
  /** The buttons "As the lesson says", "Close" and "Board"; `own`: what the setting of the page chooses at this second. */
  button: "auto" | View;
  own: View;
}
export interface Choice {
  camera: "near" | "board";
  /** null: a clip or a pose in which he waits. */
  film: SpeakingFilm | null;
  /** The second of the film. null: he waits or listens, and it runs on and on. */
  second: number | null;
  /** The board behind him is as it was at this second of the lesson: nothing is written while the near camera shows him. */
  since: number;
}

/** What is shown now. null: exactly what the lesson shows without films. */
export function choose({ films, stretches }: Films, { t, playing, spoken, talks, asks, button, own }: Now): Choice | null {
  if (!films.length) return null;
  const silent = (what: "wait" | "listen") => films.find((f) => f.what === what) ?? films.find((f) => f.what !== "speak") ?? null;
  const camera = button === "close" || (button === "auto" && own === "close") ? "near" : "board";
  if (asks) {
    const m = spoken && momentOf(films, spoken.id, spoken.seconds), film = m?.film ?? silent("listen");
    return !film || (talks && !m) ? null : { camera, film, second: m ? m.second : null, since: t }; // an answer that nobody filmed: the live face says it
  }
  const s = stretches.find((x) => x.from <= t && (t < x.until || (x === stretches[stretches.length - 1] && t <= x.until)));
  if (!s) return null;
  const film = playing ? s.film : silent("wait"), id = spoken && s.film.sentences.some((x) => x.id === spoken.id) ? spoken.id : "";
  const second = playing ? (id && momentOf([s.film], id, spoken!.seconds)?.second) || Math.min(s.film.seconds, s.starts + t - s.from) : null;
  return film || camera === "near" ? { camera, film, second, since: camera === "near" ? s.from : t } : null;
}

/** Which sentence of the films has these words. Two questions may end with the same words: then the one that follows the sentence before it. */
export function sentenceOf(films: SpeakingFilm[], text: string, before = ""): Sentence | null {
  const all = films.flatMap((f) => f.sentences).filter((s) => s.text.trim() === text.trim());
  return all.find((s) => restBetween(films, before, s.id) > 0) ?? all[0] ?? null;
}

const canvas = (width: number, height: number) => Object.assign(document.createElement("canvas"), { width, height });

/** From here on the film is drawn, and above it nothing of the still body: so many pixels of the stage, up to the lower edge of the film. */
const SEAM = 64;
/**
 * A film of head and chest on the rest of his body. The rest is the first picture of a film of his whole body: both kinds begin with the same picture of him, and he moves
 * little there. At the lower edge of the film the one goes over softly into the other.
 */
export class OnHisBody implements Teacher {
  ready: Promise<void>;
  private readonly film: Clip;
  private readonly body: Clip;
  private readonly place: SpeakingFilm["place"];
  private parts = [0, 1, 2].map(() => null as HTMLCanvasElement | null);
  /** `body`: such a film, which stands still at its beginning; `place`: where that one lies on the stage. */
  constructor(film: Clip, body: Clip, place: SpeakingFilm["place"]) {
    this.film = film;
    this.body = body;
    this.place = place;
    this.ready = Promise.all([film.ready, body.ready]).then(() => undefined);
  }
  settled(seconds: number) {
    return this.film.settled(seconds) && this.body.settled(0);
  }
  draw(ctx: CanvasRenderingContext2D, seconds: number, x: number, y: number, w: number, h: number) {
    const { width: W, height: H } = ctx.canvas, seam = Math.round(y + h) - 2;
    const layer = (n: number, who: Clip, at: number, [l, t, wide, high]: SpeakingFilm["place"], keep: "destination-in" | "destination-out") => {
      const c = (this.parts[n] ??= canvas(W, H)), on = c.getContext("2d")!, edge = on.createLinearGradient(0, seam - SEAM, 0, seam);
      on.globalCompositeOperation = "source-over";
      on.clearRect(0, 0, W, H);
      who.draw(on, at, l, t, wide, high);
      for (let k = 0; k <= 8; k++) edge.addColorStop(k / 8, `rgba(0, 0, 0, ${1 - (k / 8) ** 2 * (3 - k / 4)})`);
      on.globalCompositeOperation = keep; // above the seam the film, below it the rest: both together are always whole
      on.fillStyle = edge;
      on.fillRect(0, 0, W, H);
      return c;
    };
    const all = (this.parts[2] ??= canvas(W, H)), on = all.getContext("2d")!;
    on.clearRect(0, 0, W, H);
    on.globalCompositeOperation = "lighter";
    on.drawImage(layer(0, this.body, 0, this.place, "destination-out"), 0, 0);
    on.drawImage(layer(1, this.film, seconds, [x, y, w, h], "destination-in"), 0, 0);
    ctx.drawImage(all, 0, 0);
  }
}

/** Draws him, and lets one picture of him go over softly into the next one. Where a button changes the view, it is a cut. */
export class Change {
  private before: HTMLCanvasElement | null = null;
  private both: HTMLCanvasElement | null = null;
  private last: { key: string; camera: string; seen: Seen[]; soft: boolean; tip: Point | null } | null = null;
  private since = -Infinity;
  private left: Point | null = null; // where his stylus was in the picture that goes away
  /**
   * `key`: what is seen (the film, the movement); `soft`: it goes over softly into what comes. Two clips that meet in the same pose do not need it.
   * `tip`: where his stylus is. While he walks along the board the old picture goes with it, else he would be seen twice.
   */
  draw(ctx: CanvasRenderingContext2D, seen: Seen[], key: string, camera: string, soft: boolean, clock = performance.now() / 1000, tip: Point | null = null) {
    const { width, height } = ctx.canvas, last = this.last;
    if (last && last.key !== key) {
      this.since = -Infinity;
      if (last.camera === camera && (soft || last.soft)) {
        const c = (this.before ??= canvas(width, height)).getContext("2d")!;
        c.clearRect(0, 0, width, height);
        show(c, last.seen); // as he was in the last picture of the page
        this.since = clock;
        this.left = last.tip;
      }
    }
    this.last = { key, camera, seen, soft, tip };
    const k = Math.min(1, (clock - this.since) / GOES_OVER);
    if (k >= 1 || !this.before) return show(ctx, seen);
    const on = (this.both ??= canvas(width, height)).getContext("2d")!;
    on.globalCompositeOperation = "source-over";
    on.clearRect(0, 0, width, height);
    on.globalCompositeOperation = "lighter"; // both together are always whole: the board never shines through him
    on.globalAlpha = 1 - k;
    const [x, y] = this.left && tip ? [tip[0] - this.left[0], tip[1] - this.left[1]] : [0, 0];
    on.drawImage(this.before, x, y);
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
