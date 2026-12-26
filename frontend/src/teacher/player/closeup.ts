/**
 * The close-up: his mood as a clip or a still picture, the live face over it while he speaks. And the setting that decides where he speaks: on the body in the board
 * view, or in the close-up, so that the board view is only for writing and pointing.
 */
import type { Cue } from "../board/board.ts";
import type { Head, Seen } from "./face.ts";
import { LIT, type Teacher } from "./layers.ts";

export type Speaks = "body" | "close";

/** Before the board is needed the view changes so early, and after it the line can still be read so long. */
const EARLY = 0.8, READ = 1.6;
/** For less than this he does not go into the close-up: a picture that changes all the time is tiring. */
const SHORTEST = 4;

/** With the setting "speak in the close-up": is the close-up shown at this second? The plan reaches up to `until`. */
export function closeAt(cues: Cue[], t: number, until: number): boolean {
  const board = cues
    .filter((c) => c.what === "write" || c.what === "page" || (c.what === "movement" && /^(point|underline|circle|swipe)_/.test(c.id ?? "")))
    .map((c) => [c.at - EARLY, c.at + c.seconds + READ] as const);
  if (board.some(([a, b]) => a <= t && t < b)) return false;
  const from = Math.max(0, ...board.filter(([, b]) => b <= t).map(([, b]) => b)), to = Math.min(until, ...board.filter(([a]) => a > t).map(([a]) => a));
  return to - from >= SHORTEST;
}

/** The mood of the plan at this second. */
export function moodAt(cues: Cue[], t: number, calm: string): { id: string; seconds: number } {
  const now = cues.filter((c) => c.what === "expression" && c.at <= t && t < c.at + c.seconds).pop();
  return now ? { id: now.id ?? calm, seconds: t - now.at } : { id: calm, seconds: t };
}

/** One source of his picture in the frame of the close-up. `head`: where his head is in what it shows now, if that is known. */
export interface Shown {
  who: Teacher;
  seconds: number;
  head: Head | null;
}

/** One clip goes over into the next, or into the live face, in so many seconds. His head never stands at the same place in both: meanwhile they lie head on head. */
const GOES_OVER = 0.4;
/** Heads that are further apart than this share of the side do not belong together: then nothing is moved. */
const FAR = 0.12;
const soft = (x: number) => x * x * (3 - 2 * x);

/** The head on its way from one place to the other. null: one of them is not known, or they are too far apart. */
export function between(a: Head | null, b: Head | null, share: number): Head | null {
  if (!a || !b || Math.hypot(b.x - a.x, b.y - a.y) > FAR) return null;
  const mix = (p: number, q: number) => p + (q - p) * share;
  return { x: mix(a.x, b.x), y: mix(a.y, b.y), size: mix(a.size, b.size), angle: mix(a.angle, b.angle) };
}

type Frame = [x: number, y: number, side: number];
/** Draws a picture so that its head `from` comes to lie at `to`. */
function onto(ctx: CanvasRenderingContext2D, [x, y, side]: Frame, from: Head | null, to: Head | null, draw: () => void) {
  ctx.save();
  if (from && to) {
    ctx.translate(x + to.x * side, y + to.y * side);
    ctx.rotate(((to.angle - from.angle) * Math.PI) / 180);
    ctx.scale(to.size / from.size, to.size / from.size);
    ctx.translate(-x - from.x * side, -y - from.y * side);
  }
  draw();
  ctx.restore();
}

const canvas = (width: number, height: number) => Object.assign(document.createElement("canvas"), { width, height });

/** Draws his close-up. A cut-out shows the whole head, with the wall around it; a photo with its own background fills the picture. */
export class CloseUp {
  private matte: HTMLCanvasElement | null = null;
  private cut: boolean | null = null;
  private layer: HTMLCanvasElement | null = null;
  /** The clip or still picture of the last picture of the page, and the one before it while it goes. */
  private now: Shown | null = null;
  private old = canvas(640, 640);
  private before: { head: Head | null; since: number } | null = null;
  /** The live face: how strongly it was seen, where its head was, and how far his head has gone over to it, 0 to 1. */
  private share = 0;
  private live: Head | null = null;
  private over = 0;
  private last = 0;

  /** Where the frame of the close-up lies on the stage: left, top, side. */
  static frame([W, H]: [number, number], cut: boolean): Frame {
    const side = cut ? H / 0.87 : W;
    return [(W - side) / 2, cut ? 0 : (H - side) * 0.35, side];
  }

  /**
   * The outline of the cut-out, wider and soft: outside of it the live picture is not needed, and its wall never shows an edge. He moves his head while he speaks,
   * by up to 6 percent of the side as measured in a film of the real face: so far the outline is wider without any loss.
   */
  private outline(still: Teacher) {
    const small = canvas(256, 256), c = small.getContext("2d", { willReadFrequently: true })!;
    still.draw(c, 0, 0, 0, 256, 256);
    const d = c.getImageData(0, 0, 256, 256).data;
    if (!d.some((v, i) => i % 4 === 3 && v)) return; // not loaded yet
    this.cut = d[3] < 128 && d[255 * 4 + 3] < 128; // both upper corners are empty
    const out = canvas(256, 256), o = out.getContext("2d")!;
    o.filter = "blur(14px)";
    for (let i = 0; i < 24; i++) o.drawImage(small, 0, 0);
    this.matte = out;
  }

  draw(ctx: CanvasRenderingContext2D, stage: [number, number], still: Shown, mood: Shown | null, face: Seen | null, clock = performance.now() / 1000) {
    if (this.cut === null) this.outline(still.who);
    const [W, H] = stage, frame = CloseUp.frame(stage, !!this.cut), [x, y, side] = frame, base = mood ?? still, passed = clock - this.last;
    if (passed > 0.5) Object.assign(this, { now: null, before: null, over: face ? 1 : 0 }); // he was not seen here: there is nothing to go on from
    if (this.now && this.now.who !== base.who) {
      const c = this.old.getContext("2d")!;
      c.clearRect(0, 0, 640, 640);
      this.now.who.draw(c, this.now.seconds, 0, 0, 640, 640);
      this.before = { head: this.now.head, since: clock };
    }
    const comes = !!face && face.share >= this.share, turn = this.before ? (clock - this.before.since) / GOES_OVER : 1;
    if (turn >= 1) this.before = null;
    this.over = Math.max(0, Math.min(1, this.over + (comes ? passed : -passed) / GOES_OVER));
    if (face) this.live = face.head;
    Object.assign(this, { now: base, share: face?.share ?? 0, last: clock });
    // Where his head lies in this picture of the page: between the two clips, and between them and the live face.
    const both = this.before && between(this.before.head, base.head, soft(turn)), rests = both ?? base.head, to = face || this.over > 0 ? between(rests, this.live, soft(this.over)) : null;

    const board = ctx.createRadialGradient(W / 2, H * 0.45, H * 0.8, W / 2, H * 0.45, H * 1.2); // the same board; its light is even as far as the live picture reaches
    board.addColorStop(0, LIT);
    board.addColorStop(1, "#0e1114");
    ctx.fillStyle = board;
    ctx.fillRect(0, 0, W, H);
    if (!face || face.share < 1) {
      ctx.save();
      if (this.before) {
        ctx.globalAlpha = Math.min(1, 2 - 2 * turn);
        onto(ctx, frame, both && this.before.head, to ?? rests, () => ctx.drawImage(this.old, x, y, side, side));
        ctx.globalAlpha = Math.min(1, 2 * turn);
      }
      onto(ctx, frame, base.head, to ?? rests, () => base.who.draw(ctx, base.seconds, x, y, side, side));
      ctx.restore();
    }
    if (!face) return;
    let picture: CanvasImageSource = face.picture;
    if (this.cut && this.matte) {
      // In its own size: so it is made larger only once, which stays sharp and is quick also without a graphics card.
      const { width, height } = face.picture, l = (this.layer ??= canvas(width, height)).getContext("2d")!;
      l.globalCompositeOperation = "copy";
      l.drawImage(face.picture, 0, 0, width, height);
      l.globalCompositeOperation = "destination-in";
      l.drawImage(this.matte, 0, 0, width, height);
      picture = this.layer;
    }
    ctx.save();
    ctx.globalAlpha = face.share;
    ctx.imageSmoothingQuality = "high";
    onto(ctx, frame, face.head, to, () => ctx.drawImage(picture, x, y, side, side));
    ctx.restore();
  }
}
