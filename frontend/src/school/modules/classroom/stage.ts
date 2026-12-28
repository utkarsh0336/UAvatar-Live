/**
 * The picture of the big screen: the smart board, what he has written on it, and Eitan himself, cut out of the clips and pictures of module 1.
 * The frame is that of module 1 (trainer/data/poses.json): a stage of 1536 x 864, he stands at the left, the board hangs at the right.
 */
import { drawGlow, drawStroke, Moving, Print, type Arm, type Stroke } from "../../../teacher/offers.ts";
import type { Filmed, Script, Step } from "./live";
import { FONT, type Shown } from "./writing.ts";

export const STAGE = { width: 1536, height: 864 };
const BOARD = { left: 451, top: 69, right: 1501, bottom: 646 };
/** Where a clip or a pose lies on the stage: a square of 960, 40 above the top. */
const FRAME = { x: 0, y: -40, side: 960 };
const INK: Record<string, string> = { white: "#f4f4f0", yellow: "#ffd447", blue: "#8ec5ff" };
const WRITING = '"Segoe Print", "Bradley Hand", "Comic Sans MS", cursive';
/** The side of a cut-out picture: a little smaller than the clip, so a laptop draws it 25 times a second. */
const CUT = 720;

type Place = readonly [number, number];
const HOME: Place = [0, 0];

/** One picture of him with a transparent background: a still pose, or a clip with its mask below the colour. */
export interface Figure {
  ready(): boolean;
  /** `at`: how far he is moved from his own place, in pixels of the stage. `arm`: how far only his writing hand is moved in addition. */
  draw(ctx: CanvasRenderingContext2D, alpha: number, at?: Place, arm?: Place): void;
  /** A picture in which he writes: where the point of his pen is in it now, on the stage. */
  tip?(): Place;
  play(): void;
  pause(): void;
  reset(): void;
  dispose(): void;
}

/** One picture of him changes into the next. Both are added up on a sheet of their own: where he stands in both he stays solid, and the room never shows through him. */
export function change(sheet: CanvasRenderingContext2D, k: number, from: { who: Figure; at: Place; arm?: Place }, to: { who: Figure; at: Place; arm?: Place }): HTMLCanvasElement {
  sheet.clearRect(0, 0, sheet.canvas.width, sheet.canvas.height);
  sheet.globalCompositeOperation = "source-over";
  from.who.draw(sheet, 1 - k, from.at, from.arm);
  sheet.globalCompositeOperation = "lighter";
  to.who.draw(sheet, k, to.at, to.arm);
  return sheet.canvas;
}
/** What module 1 needs to move only his hand: where its pen is on the stage, and how far it goes. */
const armOf = (tip: Place | undefined, at: Place, by: Place | undefined): Arm | undefined => (tip && by ? { at: [tip[0] + at[0], tip[1] + at[1]], by: [by[0], by[1]] } : undefined);

export class Still implements Figure {
  private picture = new Image();
  private print: Print | null = null;
  tip?: () => Place;
  constructor(src: Promise<string>, tip?: Place) {
    if (tip) this.tip = () => tip;
    void src.then((url) => url && (this.picture.src = url));
  }
  ready() {
    return this.picture.complete && this.picture.naturalWidth > 0;
  }
  draw(ctx: CanvasRenderingContext2D, alpha: number, at: Place = HOME, by?: Place) {
    if (!this.ready()) return;
    const arm = armOf(this.tip?.(), at, by), frame = [FRAME.x + at[0], FRAME.y + at[1], FRAME.side, FRAME.side] as const;
    ctx.globalAlpha = alpha;
    if (arm && !this.print) (this.print = new Print(false)).take(this.picture, this.picture.naturalHeight);
    if (!arm || !this.print!.draw(ctx, ...frame, arm)) ctx.drawImage(this.picture, ...frame);
    ctx.globalAlpha = 1;
  }
  play() {}
  pause() {}
  reset() {}
  dispose() {
    this.print?.dispose();
  }
}

/** He writes in a film of module 1: his fingers move as they did there, and the hand as a whole goes with his pen. The film begins and ends in the same picture, so it goes round. */
export class Writer implements Figure {
  private film: Moving | null = null;
  private since = 0;
  private second = 0;
  constructor(film: Promise<string>, track: Promise<string>) {
    void Promise.all([film, track]).then(([f, t]) => f && t && (this.film = new Moving(f, t)));
  }
  ready() {
    return !!this.film?.track && this.film.showing();
  }
  tip(): Place {
    const p = this.film?.tipAt(this.second) ?? [0, 0];
    return [FRAME.x + p[0] * FRAME.side, FRAME.y + p[1] * FRAME.side];
  }
  draw(ctx: CanvasRenderingContext2D, alpha: number, at: Place = HOME, by?: Place) {
    ctx.globalAlpha = alpha;
    this.film?.draw(ctx, this.second, FRAME.x + at[0], FRAME.y + at[1], FRAME.side, FRAME.side, armOf(this.tip(), at, by));
    ctx.globalAlpha = 1;
  }
  play() {
    if (!this.ready()) return;
    const { tip, rate } = this.film!.track!;
    this.second = ((performance.now() - this.since) / 1000) % (tip.length / rate);
    this.film!.play(this.second, 1);
  }
  pause() {
    this.film?.pause();
  }
  reset() {
    this.since = performance.now();
    this.second = 0;
    this.film?.rest();
  }
  dispose() {
    this.film?.dispose();
  }
}

/** A clip as module 1 makes it: colour above, its mask below (white is the teacher). Each new picture of the video is cut out once. */
export class Clip implements Figure {
  protected video = document.createElement("video");
  protected cut = document.createElement("canvas");
  private work = this.cut.getContext("2d", { willReadFrequently: true })!;
  protected shown = -1;
  /** The video has a picture that is not cut out yet. A browser that does not tell it: every time is a new picture. */
  private fresh = true;
  private tells = "requestVideoFrameCallback" in this.video;
  constructor(src: Promise<string>, loop = true) {
    Object.assign(this.video, { muted: true, playsInline: true, loop, preload: "auto" });
    Object.assign(this.cut, { width: CUT, height: CUT });
    const next = () => void this.video.requestVideoFrameCallback(() => ((this.fresh = true), next()));
    if (this.tells) next();
    void src.then((url) => url && (this.video.src = url));
  }
  ready() {
    return this.shown >= 0 || this.video.readyState >= 2;
  }
  protected take() {
    const v = this.video;
    if (v.readyState < 2 || !v.videoWidth || (this.tells ? !this.fresh && this.shown >= 0 : v.currentTime === this.shown)) return;
    const half = v.videoHeight / 2, c = this.work, { width: W, height: H } = this.cut;
    c.drawImage(v, 0, half, v.videoWidth, half, 0, 0, W, H);
    const mask = c.getImageData(0, 0, W, H).data;
    c.drawImage(v, 0, 0, v.videoWidth, half, 0, 0, W, H);
    const colour = c.getImageData(0, 0, W, H);
    for (let i = 3; i < colour.data.length; i += 4) colour.data[i] = mask[i - 3];
    c.putImageData(colour, 0, 0);
    this.fresh = false;
    this.shown = v.currentTime;
  }
  draw(ctx: CanvasRenderingContext2D, alpha: number, at: Place = HOME) {
    this.take();
    if (this.shown < 0) return;
    ctx.globalAlpha = alpha;
    ctx.drawImage(this.cut, FRAME.x + at[0], FRAME.y + at[1], FRAME.side, FRAME.side);
    ctx.globalAlpha = 1;
  }
  play() {
    if (this.video.paused) void this.video.play().catch(() => undefined);
  }
  pause() {
    this.video.pause();
  }
  reset() {
    this.video.pause();
    if (this.video.readyState >= 1) this.video.currentTime = 0;
  }
  dispose() {
    this.video.pause();
    this.video.removeAttribute("src");
    this.video.load();
  }
}

type Camera = readonly [left: number, top: number, width: number];
/** The board without him, a little closer: the whole of it, with its last line above the subtitles also when they take two lines. */
export const BOARD_ALONE: Camera = [333, 45, 1286];

/** A film in which he speaks. It follows the sound of his voice, so his lips fit the words. */
export class Film extends Clip {
  private at: [number, number, number, number];
  constructor(src: Promise<string>, readonly film: Filmed) {
    super(src, film.what !== "speak");
    const [x, y, w, h] = film.place, [left, top, wide] = film.camera, k = STAGE.width / wide;
    this.at = film.near ? [(x - left) * k, (y - top) * k, w * k, h * k] : [x, y, w, h];
    this.video.addEventListener("loadedmetadata", () => Object.assign(this.cut, { width: this.video.videoWidth, height: this.video.videoHeight / 2 }), { once: true });
  }
  /** Before its time comes: it stands at the second at which it will begin. */
  prepare(second: number) {
    const v = this.video;
    if (!v.paused) v.pause();
    if (v.readyState >= 1 && !v.seeking && Math.abs(v.currentTime - second) > 0.05) v.currentTime = second;
  }
  /** It has the picture of this second, or nearly. */
  holds(second: number) {
    return this.video.readyState >= 2 && !this.video.seeking && Math.abs(this.video.currentTime - second) < 0.35;
  }
  /** This second now. A little late or early comes back quickly; for more than that it goes there. */
  follow(second: number, running: boolean) {
    const v = this.video, want = Math.min(second, (v.duration || second) - 0.04), late = want - v.currentTime;
    if (v.readyState < 1 || v.seeking) return;
    if (!running) return this.prepare(want);
    if (Math.abs(late) > 0.35) v.currentTime = want;
    v.playbackRate = 1 + (late < 0 ? Math.max(-0.9, 12 * late) : Math.min(0.4, 6 * late)); // the sound begins a moment late: he almost holds still until it is there
    if (v.paused && !v.ended) void v.play().catch(() => undefined);
  }
  draw(ctx: CanvasRenderingContext2D, alpha: number, at: Place = HOME) {
    this.take();
    if (this.shown < 0) return;
    const [x, y, w, h] = this.at, by = this.film.near ? HOME : at;
    ctx.globalAlpha = alpha;
    ctx.drawImage(this.cut, x + by[0], y + by[1], w, h);
    ctx.globalAlpha = 1;
  }
  reset() {}
}

const WHOLE: Camera = [0, 0, STAGE.width];
const sheet = () => Object.assign(document.createElement("canvas"), STAGE);
/** From now on everything is drawn as this camera sees it. */
const look = (ctx: CanvasRenderingContext2D, [left, top, wide]: Camera) => { const k = STAGE.width / wide; ctx.setTransform(k, 0, 0, k, -left * k, -top * k); };

/** The ink on the board as one camera sees it. A finished stroke shines, and that is much work for the graphics card: so each is drawn once, on a sheet of its own. */
export class Inked {
  private paper = sheet();
  private has: Stroke[] = [];
  constructor(private camera: Camera = WHOLE) {}
  /** Finished strokes go on the paper, also when this camera is not on. */
  keep({ done }: Shown) {
    const p = this.paper.getContext("2d")!;
    if (!this.has.every((s, i) => s === done[i])) { // another page, or a step back
      p.resetTransform();
      p.clearRect(0, 0, STAGE.width, STAGE.height);
      this.has = [];
    }
    look(p, this.camera);
    for (const s of done.slice(this.has.length)) drawStroke(p, s);
    this.has = done;
  }
  draw(ctx: CanvasRenderingContext2D, on: Shown, t: number) {
    this.keep(on);
    ctx.save();
    look(ctx, this.camera);
    for (const g of on.glows) drawGlow(ctx, g, t);
    ctx.textBaseline = "alphabetic";
    for (const w of on.words) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(w.from, w.y - 70, w.to - w.from, 140);
      ctx.clip();
      ctx.font = `500 ${w.size}px ${WRITING}`;
      ctx.direction = w.rtl ? "rtl" : "ltr";
      ctx.textAlign = w.rtl ? "right" : "left";
      ctx.fillStyle = INK[w.color];
      ctx.shadowColor = "rgba(255,255,255,0.25)";
      ctx.shadowBlur = 6;
      ctx.fillText(w.text, w.edge, w.y + FONT.below);
      ctx.restore();
    }
    ctx.resetTransform();
    if (on.done.length) ctx.drawImage(this.paper, 0, 0);
    look(ctx, this.camera);
    for (const { stroke, part } of on.now) drawStroke(ctx, stroke, part);
    ctx.restore();
  }
}

/** The room and the board behind him as the near camera sees them, a little out of focus, as behind a person who is filmed. Drawn once for each state of the board. */
export class Behind {
  private made = "";
  private paper = sheet();
  draw(ctx: CanvasRenderingContext2D, back: HTMLCanvasElement, ink: Inked, on: Shown, t: number, film: Filmed) {
    const [left, top, wide] = film.camera, soft = 3, over = soft * 3, k = STAGE.width / wide, name = [film.camera, on.done.length, on.now.length, on.words.map((w) => w.text), on.glows.length].join();
    if (name !== this.made) {
      const whole = sheet(), w = whole.getContext("2d")!, o = this.paper.getContext("2d")!;
      w.drawImage(back, 0, 0);
      ink.draw(w, on, t);
      o.filter = `blur(${soft}px)`;
      o.drawImage(whole, -left * k - over, -top * k - over, STAGE.width * k + 2 * over, STAGE.height * k + 2 * over); // beyond the edges, else they would be darker
      this.made = name;
    }
    ctx.drawImage(this.paper, 0, 0);
  }
}
/** The board without him, a little closer. */
export function alone(ctx: CanvasRenderingContext2D, back: HTMLCanvasElement) {
  ctx.save();
  look(ctx, BOARD_ALONE);
  ctx.drawImage(back, STAGE.width - 2, 0, 2, STAGE.height, STAGE.width - 1, 0, STAGE.width, STAGE.height); // the wall goes on beside the picture
  ctx.drawImage(back, 0, 0);
  ctx.restore();
}

/** The classroom behind him and the black smart board, drawn once. */
export function room(): HTMLCanvasElement {
  const c = Object.assign(document.createElement("canvas"), STAGE), x = c.getContext("2d")!;
  const wall = x.createLinearGradient(0, 0, 0, STAGE.height);
  wall.addColorStop(0, "#e9e6e1");
  wall.addColorStop(1, "#cfcac3");
  x.fillStyle = wall;
  x.fillRect(0, 0, STAGE.width, STAGE.height);
  const light = x.createRadialGradient(330, 330, 40, 330, 330, 520);
  light.addColorStop(0, "rgba(255,255,255,0.55)");
  light.addColorStop(1, "rgba(255,255,255,0)");
  x.fillStyle = light;
  x.fillRect(0, 0, STAGE.width, STAGE.height);
  x.fillStyle = "#2b2e34";
  x.beginPath();
  x.roundRect(BOARD.left - 12, BOARD.top - 12, BOARD.right - BOARD.left + 24, BOARD.bottom - BOARD.top + 24, 18);
  x.fill();
  const glass = x.createLinearGradient(BOARD.left, BOARD.top, BOARD.right, BOARD.bottom);
  glass.addColorStop(0, "#1b1e23");
  glass.addColorStop(1, "#0d0f12");
  x.fillStyle = glass;
  x.beginPath();
  x.roundRect(BOARD.left, BOARD.top, BOARD.right - BOARD.left, BOARD.bottom - BOARD.top, 8);
  x.fill();
  x.fillStyle = "#8d8a85";
  x.fillRect(BOARD.left + 40, BOARD.bottom + 12, BOARD.right - BOARD.left - 80, 10);
  return c;
}

/** Which clip or pose shows him now, when he does not write. */
export function lookFor(script: Script, step: Step | null, moment: "lesson" | "answer" | "listen" | "wait" | "aside"): { clip: string; pose: string } {
  const clips = script.teacher.clips;
  if (moment === "lesson" && step) return { clip: step.clip, pose: step.pose };
  if (moment === "answer") return { clip: ["talk_open", "wait_1"].find((c) => clips[c]) ?? "", pose: "ready" };
  return (moment !== "lesson" && script.still[moment]) || { clip: "", pose: "ready" };
}

/** How wide a text is in the font of the board. */
export function widths(): (text: string) => number {
  const ctx = document.createElement("canvas").getContext("2d")!;
  return (text) => ((ctx.font = `500 ${FONT.size}px ${WRITING}`), ctx.measureText(text).width);
}

/** Before the start: the title of the lesson on the empty board. */
export function drawTitle(ctx: CanvasRenderingContext2D, title: string, rtl: boolean) {
  ctx.save();
  ctx.font = `600 64px ${WRITING}`;
  ctx.direction = rtl ? "rtl" : "ltr";
  ctx.textAlign = "center";
  ctx.fillStyle = INK.white;
  ctx.fillText(title, (BOARD.left + BOARD.right) / 2, (BOARD.top + BOARD.bottom) / 2, BOARD.right - BOARD.left - 80);
  ctx.restore();
}
