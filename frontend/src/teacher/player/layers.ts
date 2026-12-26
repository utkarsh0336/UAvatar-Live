/**
 * The layers of the picture, from back to front: the classroom, the ink, a faint reflection of the teacher in the glass, the teacher.
 * A teacher is a still cut-out or a clip with its mask: both have the same interface, so the player does not care which one it has.
 */
import type { Note } from "../board/note.ts";
import { glowsAt, inkAt, type Board, type Stage } from "../board/board.ts";
import { drawGlow, drawStroke } from "../board/ink.ts";

/** One picture of the teacher in the frame of a clip, with a transparent background. */
export interface Teacher {
  /** Resolves when it can be drawn. */
  ready: Promise<void>;
  /** Draws it at `seconds` into it (a still ignores them) into the frame `x, y, w, h` of the stage. */
  draw(ctx: CanvasRenderingContext2D, seconds: number, x: number, y: number, w: number, h: number): void;
  /** For a clip: it starts to play from here at this speed, so that drawing needs no jump. */
  play?(seconds: number, speed: number): void;
  pause?(): void;
  dispose?(): void;
  /** For a clip: false until its first picture has been cut out. Until then the still pictures stand in. */
  showing?(): boolean;
}

export class Still implements Teacher {
  ready: Promise<void>;
  private picture = new Image();
  constructor(src: string) {
    this.picture.decoding = "async";
    this.picture.src = src;
    this.ready = this.picture.decode().catch(() => undefined);
  }
  draw(ctx: CanvasRenderingContext2D, _: number, x: number, y: number, w: number, h: number) {
    if (this.picture.complete && this.picture.naturalWidth) ctx.drawImage(this.picture, x, y, w, h);
  }
}

/** A clip as the module makes it: colour above, its mask below (white is the teacher). It is cut out picture by picture. */
export class Clip implements Teacher {
  ready: Promise<void>;
  private video = document.createElement("video");
  private cut = document.createElement("canvas");
  private shown = -1;
  private url = "";
  private gone = false;
  /**
   * The whole clip is fetched first and played from memory. A clip is small, and a paused video that streams holds its connection open:
   * with a few clips waiting the browser has no connection left, and a jump inside a clip never ends.
   */
  constructor(src: string) {
    Object.assign(this.video, { muted: true, playsInline: true, preload: "auto" });
    this.ready = fetch(src)
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((blob) => new Promise<void>((done) => {
        if (this.gone) return done();
        this.url = URL.createObjectURL(blob);
        this.video.addEventListener("loadeddata", () => done(), { once: true });
        this.video.addEventListener("error", () => done(), { once: true });
        this.video.src = this.url;
      }))
      .catch(() => undefined); // without its clip the still pictures stand in
  }
  play(seconds: number, speed: number) {
    this.video.playbackRate = speed;
    if (Math.abs(this.video.currentTime - seconds) > 0.15) this.video.currentTime = seconds;
    void this.video.play().catch(() => undefined);
  }
  pause() {
    this.video.pause();
  }
  dispose() {
    this.gone = true;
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
  /** For the test: its picture at these seconds has been found and cut out. */
  settled(seconds: number) {
    const v = this.video;
    return !v.seeking && v.readyState >= 2 && Math.abs(v.currentTime - seconds) <= 0.03 && this.shown === v.currentTime;
  }
  showing() {
    return this.shown >= 0 || (this.video.readyState >= 2 && !this.video.seeking);
  }
  draw(ctx: CanvasRenderingContext2D, seconds: number, x: number, y: number, w: number, h: number) {
    const v = this.video;
    if (v.readyState < 2 || !v.videoWidth) return;
    if (v.paused && !v.seeking && Math.abs(v.currentTime - seconds) > 0.03) v.currentTime = Math.min(seconds, (v.duration || seconds) - 0.01); // paused: the right picture
    const side = v.videoWidth, half = v.videoHeight / 2;
    if (this.cut.width !== side) Object.assign(this.cut, { width: side, height: half });
    const c = this.cut.getContext("2d", { willReadFrequently: true })!;
    // While it seeks, the last picture that was cut out stays: the new one is not there yet.
    if (!v.seeking && this.shown !== v.currentTime) {
      c.drawImage(v, 0, half, side, half, 0, 0, side, half);
      const mask = c.getImageData(0, 0, side, half).data;
      c.drawImage(v, 0, 0, side, half, 0, 0, side, half);
      const colour = c.getImageData(0, 0, side, half);
      for (let i = 3; i < colour.data.length; i += 4) colour.data[i] = mask[i - 3];
      c.putImageData(colour, 0, 0);
      this.shown = v.currentTime;
    }
    ctx.drawImage(this.cut, x, y, w, h);
  }
}

/** The classroom of poses.json, drawn: a light grey wall, the black smart board at the right, its glass a little brighter at the top left. */
export function classroom(stage: Stage): HTMLCanvasElement {
  const [W, H] = stage.size, glass = stage.board_glass;
  const out = Object.assign(document.createElement("canvas"), { width: W, height: H }), ctx = out.getContext("2d")!;
  const wall = ctx.createRadialGradient(W * 0.08, H * 0.35, 40, W * 0.45, H * 0.5, W * 0.85);
  wall.addColorStop(0, "#f4f3ef");
  wall.addColorStop(1, "#d9d8d3");
  ctx.fillStyle = wall;
  ctx.fillRect(0, 0, W, H);
  const frame = { left: glass.left - 11, top: glass.top - 11, right: glass.right + 11, bottom: glass.bottom + 15 };
  ctx.save();
  ctx.shadowColor = "rgba(0, 0, 0, 0.35)";
  ctx.shadowBlur = 22;
  ctx.shadowOffsetY = 10;
  ctx.fillStyle = "#1c1e21";
  ctx.beginPath();
  ctx.roundRect(frame.left, frame.top, frame.right - frame.left, frame.bottom - frame.top, 8);
  ctx.fill();
  ctx.restore();
  const g = ctx.createLinearGradient(glass.left, glass.top, glass.right, glass.bottom);
  g.addColorStop(0, "#15181c");
  g.addColorStop(1, "#0a0c0f");
  ctx.fillStyle = g;
  ctx.fillRect(glass.left, glass.top, glass.right - glass.left, glass.bottom - glass.top);
  const shine = ctx.createLinearGradient(glass.left, glass.top, glass.left + 260, glass.top + 300); // the window of the room, faint in the glass
  shine.addColorStop(0, "rgba(255, 255, 255, 0.05)");
  shine.addColorStop(1, "rgba(255, 255, 255, 0)");
  ctx.fillStyle = shine;
  ctx.fillRect(glass.left, glass.top, 420, 360);
  return out;
}

/** One picture of him: what, how far into it, how strongly, and where its frame lies on the stage (left, top, width, height). */
export interface Seen {
  who: Teacher;
  seconds: number;
  share: number;
  frame: [number, number, number, number];
}

/** Draws the board view of one second. A picture that fades in lies over the one that fades out, so nothing shines through him. */
export function drawBoard(ctx: CanvasRenderingContext2D, room: HTMLCanvasElement, stage: Stage, board: Board, page: number, t: number, teachers: Seen[], offset: [number, number],
  note: { note: Note; seconds: number } | null = null) {
  const glass = stage.board_glass, [W, H] = stage.size;
  ctx.clearRect(0, 0, W, H);
  ctx.drawImage(room, 0, 0);
  ctx.save();
  ctx.beginPath();
  ctx.rect(glass.left, glass.top, glass.right - glass.left, glass.bottom - glass.top);
  ctx.clip();
  const shown = board.pages[page];
  if (!note?.note.alone) {
    for (const g of glowsAt(shown, t)) drawGlow(ctx, g, t);
    for (const { stroke, part } of inkAt(shown, t)) drawStroke(ctx, stroke, part);
  }
  for (const s of note?.note.strokes ?? []) if (s.start <= note!.seconds) drawStroke(ctx, s, s.end <= note!.seconds ? 1 : (note!.seconds - s.start) / Math.max(1e-6, s.end - s.start));
  // His reflection: faint, soft, mirrored at the left edge of the glass.
  ctx.filter = "blur(5px)";
  ctx.translate(2 * glass.left + 60, 0);
  ctx.scale(-1, 1);
  for (const [i, { who, seconds, share, frame }] of teachers.entries()) {
    ctx.globalAlpha = 0.07 * (i ? share : 1);
    who.draw(ctx, seconds, frame[0] + offset[0], frame[1] + offset[1], frame[2], frame[3]);
  }
  ctx.restore();
  for (const [i, { who, seconds, share, frame }] of teachers.entries()) {
    ctx.globalAlpha = i ? share : 1;
    who.draw(ctx, seconds, frame[0] + offset[0], frame[1] + offset[1], frame[2], frame[3]);
  }
  ctx.globalAlpha = 1;
}
