/**
 * The layers of the picture, from back to front: the classroom, the ink, the teacher.
 * A teacher is a still cut-out or a clip with its mask: both have the same interface, so the player does not care which one it has.
 */
import { Written } from "../board/written.ts";
import type { Note } from "../board/note.ts";
import { glowsAt, inkAt, type Board, type Page, type Stage } from "../board/board.ts";
import { drawGlow, drawStroke } from "../board/ink.ts";
import type { Point } from "../board/strokes.ts";
import { Print, type Arm } from "./arm.ts";

/**
 * What a finished clip knows about itself (clip.json beside it, trainer/steps/finish.py): for each of its pictures the tip of the stylus and the head.
 * Lengths are shares of the side of the picture. The head: the middle between forehead and chin, the distance between them, and how far it leans, in degrees, clockwise.
 */
export interface Track {
  rate: number;
  tip: (Point | null)[];
  head: ({ x: number; y: number; size: number; angle: number } | null)[];
  /** Where n pictures can be left out: after the picture skip[n]. */
  skip?: number[];
}

/** One picture of the teacher in the frame of a clip, with a transparent background. */
export interface Teacher {
  /** Resolves when it can be drawn. */
  ready: Promise<void>;
  /** Draws it at `seconds` into it (a still ignores them) into the frame `x, y, w, h` of the stage. `arm`: his hand is moved without his body. */
  draw(ctx: CanvasRenderingContext2D, seconds: number, x: number, y: number, w: number, h: number, arm?: Arm): void;
  /** For a clip: it starts to play from here at this speed, so that drawing needs no jump. */
  play?(seconds: number, speed: number): void;
  pause?(): void;
  /** For a clip: its movement is over. It goes back to its beginning and has that picture ready, so that it can begin again at once. */
  rest?(): void;
  dispose?(): void;
  /** For a clip: false until its first picture has been cut out. Until then the still pictures stand in. */
  showing?(): boolean;
  /** For the test: its picture at these seconds has been found and cut out. */
  settled?(seconds: number): boolean;
}

export class Still implements Teacher {
  ready: Promise<void>;
  private picture = new Image();
  private print: Print | null = null;
  constructor(src: string) {
    this.picture.decoding = "async";
    this.picture.src = src;
    this.ready = this.picture.decode().catch(() => undefined);
  }
  draw(ctx: CanvasRenderingContext2D, _: number, x: number, y: number, w: number, h: number, arm?: Arm) {
    const p = this.picture;
    if (!p.complete || !p.naturalWidth) return;
    if (arm && !this.print) (this.print = new Print(false)).take(p, p.naturalHeight);
    if (!arm || !this.print!.draw(ctx, x, y, w, h, arm)) ctx.drawImage(p, x + (arm?.by[0] ?? 0), y + (arm?.by[1] ?? 0), w, h);
  }
  dispose() {
    this.print?.dispose();
  }
}

/** Where to go for the picture that is seen at `seconds`: its middle. At its border the browser may show the one before, and then a film drawn picture by picture shows every second one twice. */
export const middle = (seconds: number, rate: number) => (Math.floor(seconds * rate + 0.02) + 0.5) / rate;

/** A clip as the module makes it: colour above, its mask below (white is the teacher). It is cut out picture by picture. */
export class Clip implements Teacher {
  ready: Promise<void>;
  private video = document.createElement("video");
  private cut = document.createElement("canvas");
  private print = new Print(true);
  private shown = -1;
  /** The time of the picture that was cut out last, as the browser tells it; -1: this browser does not. */
  private stamp = -1;
  private fresh = false;
  private url = "";
  private gone = false;
  track: Track | null = null;
  /** Here it waits until it is needed: 0, or the later place where it goes on when a piece in the middle is left out. */
  private readonly begin: number;
  /** For the time in which he goes over to that later place. */
  readonly over = new Over();
  /**
   * The whole clip is fetched first and played from memory. A clip is small, and a paused video that streams holds its connection open:
   * with a few clips waiting the browser has no connection left, and a jump inside a clip never ends.
   */
  constructor(src: string, track = "", begin = 0) {
    this.begin = begin;
    const v = this.video, next = (_: number, picture: VideoFrameCallbackMetadata) => {
      Object.assign(this, { stamp: picture.mediaTime, fresh: true });
      v.requestVideoFrameCallback(next);
    };
    if ("requestVideoFrameCallback" in v) v.requestVideoFrameCallback(next);
    v.addEventListener("seeked", () => {
      if ("requestVideoFrameCallback" in v) this.stamp = v.currentTime;
      this.take(); // also when nobody draws it now: the first picture is ready before its movement begins
    });
    Object.assign(v, { muted: true, playsInline: true, preload: "auto" });
    const known = track ? fetch(track).then((r) => (r.ok ? r.json() : null)).then((t: Track | null) => void (this.track = t)).catch(() => undefined) : null;
    const film = fetch(src)
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((blob) => new Promise<void>((done) => {
        if (this.gone) return done();
        this.url = URL.createObjectURL(blob);
        this.video.addEventListener("loadeddata", () => done(this.begin ? void (this.video.currentTime = this.begin) : this.take()), { once: true });
        this.video.addEventListener("error", () => done(), { once: true });
        this.video.src = this.url;
      }))
      .catch(() => undefined); // without its clip the still pictures stand in
    this.ready = Promise.all([film, known]).then(() => undefined);
  }
  /** Where the tip of the stylus is in it at these seconds, as shares of its side. null: it cannot be seen. undefined: nothing is known. */
  tipAt(seconds: number): Point | null | undefined {
    if (!this.track) return undefined;
    const { rate, tip } = this.track, at = Math.max(0, Math.min(tip.length - 1, seconds * rate)), i = Math.floor(at), a = tip[i], b = tip[Math.min(i + 1, tip.length - 1)];
    return a && b ? [a[0] + (b[0] - a[0]) * (at - i), a[1] + (b[1] - a[1]) * (at - i)] : a ?? b;
  }
  /** The number of the picture that is drawn now, and where his head is in it: for the live face. */
  private get number() {
    return this.track ? Math.max(0, Math.min(this.track.tip.length - 1, Math.floor((this.stamp >= 0 ? this.stamp : this.shown) * this.track.rate + 0.02))) : 0;
  }
  get head() {
    return this.track?.head[this.number] ?? null;
  }
  play(seconds: number, speed: number) {
    const v = this.video, late = seconds - v.currentTime;
    v.playbackRate = speed * (1 + Math.max(-0.1, Math.min(0.2, 2 * late))); // a little late or early: it comes back softly, so its last picture is seen too
    if (Math.abs(late) > 0.15 && !v.seeking) v.currentTime = seconds;
    if (v.paused && !v.ended) void v.play().catch(() => undefined); // at its end it stays: to play it would begin again
  }
  /** For a film with a sound: this second now. A little late or early comes back quickly; for more than that it goes there. */
  follow(seconds: number) {
    const v = this.video, late = seconds - v.currentTime;
    if (v.seeking) return;
    if (Math.abs(late) > 0.35) v.currentTime = seconds;
    v.playbackRate = 1 + (late < 0 ? Math.max(-0.9, 12 * late) : Math.min(0.4, 6 * late)); // the sound of a sentence begins a moment late: he almost holds still until it is there
    if (v.paused && !v.ended) void v.play().catch(() => undefined);
  }
  /** For a film in which he only waits: it goes on where it stands. Gives its second. */
  goOn(): number {
    const v = this.video;
    v.playbackRate = 1;
    if (v.paused && !v.ended) void v.play().catch(() => undefined);
    return v.currentTime;
  }
  pause() {
    this.video.pause();
  }
  rest() {
    const v = this.video;
    if (!v.paused) v.pause();
    if (Math.abs(v.currentTime - this.begin) > 0.001 && !v.seeking) v.currentTime = this.begin;
  }
  dispose() {
    this.gone = true;
    this.print.dispose();
    this.video.pause();
    this.video.removeAttribute("src");
    this.video.load();
    if (this.url) URL.revokeObjectURL(this.url);
  }
  /** For the test: what the video is doing. */
  state() {
    const v = this.video;
    return { ready: v.readyState, seeking: v.seeking, at: v.currentTime, shown: this.shown, size: [v.videoWidth, v.videoHeight], cut: [this.cut.width, this.cut.height], error: v.error?.code ?? null };
  }
  /** It has found this place, or nearly: a jump to another one takes a moment. */
  near(seconds: number) {
    return !this.video.seeking && this.video.readyState >= 2 && Math.abs(this.video.currentTime - seconds) < 0.3;
  }
  settled(seconds: number) {
    const v = this.video;
    return !v.seeking && v.readyState >= 2 && this.stands(seconds) && this.shown === v.currentTime;
  }
  /** Where the paused video goes for these seconds. */
  private place(seconds: number) {
    return Math.min(this.track ? middle(seconds, this.track.rate) : seconds, (this.video.duration || Infinity) - 0.01);
  }
  /** It stands in the very picture of these seconds. */
  private stands(seconds: number) {
    return Math.abs(this.video.currentTime - this.place(seconds)) <= (this.track ? 0.45 / this.track.rate : 0.03);
  }
  showing() {
    return this.shown >= 0;
  }
  /** Cuts out the picture that the video shows now. */
  private take() {
    const v = this.video;
    if (this.gone || v.readyState < 2 || !v.videoWidth) return;
    this.fresh = false;
    this.shown = v.currentTime;
    if (!this.print.take(v, v.videoHeight)) this.byHand();
  }
  draw(ctx: CanvasRenderingContext2D, seconds: number, x: number, y: number, w: number, h: number, arm?: Arm) {
    const v = this.video;
    if (!this.showing()) return;
    if (v.paused && !v.seeking && !this.stands(seconds)) v.currentTime = this.place(seconds); // paused: the right picture
    // While it seeks, the last picture that was cut out stays: the new one is not there yet.
    if (!v.seeking && (this.fresh || (this.stamp < 0 && this.shown !== v.currentTime))) this.take();
    // The video may be a little behind or ahead: his hand goes to where it belongs at these seconds.
    const wanted = arm && this.tipAt(seconds), has = arm && this.track?.tip[this.number];
    if (arm && wanted && has) {
      const late: Point = [(wanted[0] - has[0]) * w, (wanted[1] - has[1]) * h];
      arm = { at: [arm.at[0] - late[0], arm.at[1] - late[1]], by: [arm.by[0] + late[0], arm.by[1] + late[1]] };
    }
    if (!this.print.draw(ctx, x, y, w, h, arm)) ctx.drawImage(this.cut, x + (arm?.by[0] ?? 0), y + (arm?.by[1] ?? 0), w, h);
  }
  /** Without WebGL 2: the picture is cut out pixel by pixel. */
  private byHand() {
    const v = this.video, side = v.videoWidth, half = v.videoHeight / 2;
    if (this.cut.width !== side) Object.assign(this.cut, { width: side, height: half });
    const c = this.cut.getContext("2d", { willReadFrequently: true })!;
    c.drawImage(v, 0, half, side, half, 0, 0, side, half);
    const mask = c.getImageData(0, 0, side, half).data;
    c.drawImage(v, 0, 0, side, half, 0, 0, side, half);
    const colour = c.getImageData(0, 0, side, half);
    for (let i = 3; i < colour.data.length; i += 4) colour.data[i] = mask[i - 3];
    c.putImageData(colour, 0, 0);
  }
}

/** Two places of a clip, while he goes over from the one to the other. Both are mixed, so no edge of the first one stays behind and the wall does not shine through him. */
export class Over implements Teacher {
  ready = Promise.resolve();
  parts: Seen[] = [];
  private canvas = document.createElement("canvas");
  draw(ctx: CanvasRenderingContext2D, _: number, x: number, y: number, w: number, h: number) {
    const c = this.canvas, on = c.getContext("2d")!;
    if (c.width !== w || c.height !== h) Object.assign(c, { width: w, height: h });
    on.globalCompositeOperation = "source-over";
    on.clearRect(0, 0, w, h);
    on.globalCompositeOperation = "lighter";
    for (const { who, seconds, share, arm } of this.parts) {
      on.globalAlpha = share;
      who.draw(on, seconds, 0, 0, w, h, arm && { at: [arm.at[0] - x, arm.at[1] - y], by: arm.by });
    }
    on.globalAlpha = 1;
    ctx.drawImage(c, x, y);
  }
  /** Where his head is now, for the live face: on its way from the one place to the other. */
  get head(): Track["head"][number] {
    const [a, b] = this.parts.map(({ who }) => (who as Partial<Clip>).head ?? null), k = this.parts[1]?.share ?? 0, mix = (x: number, y: number) => x + (y - x) * k;
    return a && b ? { x: mix(a.x, b.x), y: mix(a.y, b.y), size: mix(a.size, b.size), angle: mix(a.angle, b.angle) } : (k < 0.5 ? a : b) ?? null;
  }
  settled() {
    return this.parts.every(({ who, seconds }) => who.settled?.(seconds) ?? true);
  }
}

/** Behind him, in the board view and in the close-up: so bright that his dark hair stands out. The live face gets the same colour behind it (trainer/live/face.py). */
export const LIT = "#37404b";

/** The black smart board fills the whole picture, as in a class on video. A soft light lies on it behind his place, a thin dark frame around it. */
export function classroom(stage: Stage): HTMLCanvasElement {
  const [W, H] = stage.size, out = Object.assign(document.createElement("canvas"), { width: W, height: H }), ctx = out.getContext("2d")!;
  const board = ctx.createLinearGradient(0, 0, W, H);
  board.addColorStop(0, "#15181c");
  board.addColorStop(1, "#0a0c0f");
  ctx.fillStyle = board;
  ctx.fillRect(0, 0, W, H);
  ctx.save();
  ctx.translate(330, 330); // his head, where he stands and speaks
  ctx.scale(430, 420);
  const light = ctx.createRadialGradient(0, 0, 0, 0, 0, 2);
  for (let k = 0; k <= 10; k++) light.addColorStop(k / 10, `rgba(55, 64, 75, ${k < 10 ? Math.exp(-2 * (k / 5) ** 2).toFixed(3) : 0})`); // LIT, as a bell curve
  ctx.fillStyle = light;
  ctx.fillRect(-2, -2, 8, 4);
  ctx.restore();
  ctx.strokeStyle = "#1f2226";
  ctx.lineWidth = 10;
  ctx.strokeRect(0, 0, W, H);
  return out;
}

/** One picture of him: what, how far into it, how strongly, and where its frame lies on the stage (left, top, width, height). */
export interface Seen {
  who: Teacher;
  seconds: number;
  share: number;
  frame: [number, number, number, number];
  arm?: Arm;
}

const written = { page: new Written(), old: new Written(), note: new Written() };
/** So long the old page goes away, with his hand (SWEEP in scene.ts). */
const GOES = 0.7;

/** Draws the board view of one second. A picture that fades in lies over the one that fades out, so nothing shines through him. */
export function drawBoard(ctx: CanvasRenderingContext2D, room: HTMLCanvasElement, stage: Stage, board: Board, page: number, t: number, teachers: Seen[], offset: [number, number],
  note: { note: Note; seconds: number } | null = null) {
  const [W, H] = stage.size;
  ctx.clearRect(0, 0, W, H);
  ctx.drawImage(room, 0, 0);
  const shown = board.pages[page], ink = (p: Page, all: Written) => {
    const some = inkAt(p, t);
    for (const g of glowsAt(p, t)) drawGlow(ctx, g, t);
    all.draw(ctx, some.filter((i) => i.part >= 1).map((i) => i.stroke));
    for (const { stroke, part } of some) if (part < 1) drawStroke(ctx, stroke, part);
  };
  if (!note?.note.alone) {
    ink(shown, written.page);
    const gone = (t - shown.from) / GOES;
    if (page > 0 && gone >= 0 && gone < 1) { // the old page follows his hand to the left
      const k = gone * gone * (3 - 2 * gone);
      ctx.save();
      ctx.globalAlpha = 1 - k;
      ctx.translate(-0.5 * W * k, 0);
      ink(board.pages[page - 1], written.old);
      ctx.restore();
    }
  }
  if (note) {
    const { note: { strokes }, seconds } = note;
    written.note.draw(ctx, strokes.filter((s) => s.end <= seconds));
    for (const s of strokes) if (s.start <= seconds && seconds < s.end) drawStroke(ctx, s, (seconds - s.start) / (s.end - s.start));
  }
  for (const [i, { who, seconds, share, frame, arm }] of teachers.entries()) {
    ctx.globalAlpha = i ? share : 1;
    who.draw(ctx, seconds, frame[0] + offset[0], frame[1] + offset[1], frame[2], frame[3], arm);
  }
  ctx.globalAlpha = 1;
}
