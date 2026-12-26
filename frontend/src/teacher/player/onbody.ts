/**
 * The live face on the moving body in the board view. Both heads are known by place, size and angle, so the face is laid exactly over the one of the body, whatever
 * the live face does with its head. Only the face itself is taken, with a soft edge inside the hair and the ears; its light and the colour of its skin become those
 * of the body at each place.
 */
import type { Head, Seen } from "./face.ts";
import type { Teacher } from "./layers.ts";

/** The face is worked on upright, in a square of so many pixels, in which forehead to chin are SIZE of the side. */
const SIDE = 288, SIZE = 0.62, MIDDLE = 0.48;
/** Its light is compared in so few pixels: only the light and the skin, no wrinkles. */
const FEW = 18;
const WEAKEST = 0.55, STRONGEST = 1.8;

const canvas = (side: number) => {
  const c = Object.assign(document.createElement("canvas"), { width: side, height: side });
  return c.getContext("2d", { willReadFrequently: true })!;
};

/** How much of the face is seen at this place: x and y from its middle, in heights of the face. 1 inside, 0 outside, soft between them. */
export function softEdge(x: number, y: number): number {
  const down = y > 0.05;
  const far = Math.hypot(x / (down ? 0.37 - 0.05 * Math.max(0, y - 0.05) : 0.37), (y - 0.05) / (down ? 0.55 : 0.4));
  const k = Math.min(1, Math.max(0, (1 - far) / 0.28));
  return k * k * (3 - 2 * k);
}

let edge: HTMLCanvasElement | null = null;
function edges() {
  if (edge) return edge;
  const c = canvas(SIDE), d = c.createImageData(SIDE, SIDE);
  for (let y = 0; y < SIDE; y++)
    for (let x = 0; x < SIDE; x++) d.data[(y * SIDE + x) * 4 + 3] = 255 * softEdge((x / SIDE - 0.5) / SIZE, (y / SIDE - MIDDLE) / SIZE);
  c.putImageData(d, 0, 0);
  return (edge = c.canvas);
}

/** Lays a picture so into the square that this head stands in its middle, upright. `wide`: the width of the picture there. */
function upright(ctx: CanvasRenderingContext2D, side: number, head: Head, draw: (wide: number) => void) {
  const scale = (SIZE * side) / head.size;
  ctx.save();
  ctx.translate(side / 2, MIDDLE * side);
  ctx.rotate((-head.angle * Math.PI) / 180);
  ctx.translate(-head.x * scale, -head.y * scale);
  draw(scale);
  ctx.restore();
}

/** The light of a face as a few pixels, each the mean of its neighbourhood. What is transparent does not count. */
function light(draw: (ctx: CanvasRenderingContext2D, side: number) => void): Float32Array {
  const big = canvas(FEW * 4);
  draw(big, FEW * 4);
  const d = big.getImageData(0, 0, FEW * 4, FEW * 4).data, out = new Float32Array(FEW * FEW * 3);
  for (let y = 0; y < FEW; y++)
    for (let x = 0; x < FEW; x++) {
      const sum = [0, 0, 0];
      let all = 1e-3;
      for (let v = Math.max(0, y * 4 - 6); v < Math.min(FEW * 4, y * 4 + 10); v++)
        for (let u = Math.max(0, x * 4 - 6); u < Math.min(FEW * 4, x * 4 + 10); u++) {
          const i = (v * FEW * 4 + u) * 4, a = (d[i + 3] / 255) * (0.02 + softEdge((u / (FEW * 4) - 0.5) / SIZE, (v / (FEW * 4) - MIDDLE) / SIZE));
          for (let c = 0; c < 3; c++) sum[c] += d[i + c] * a;
          all += a;
        }
      for (let c = 0; c < 3; c++) out[(y * FEW + x) * 3 + c] = sum[c] / all;
    }
  return out;
}

/** By how much each place of the live face has to be brighter in red, green and blue to have the light of the body. */
export function lightOf(body: Float32Array, face: Float32Array): Float32Array {
  return body.map((b, i) => Math.min(STRONGEST, Math.max(WEAKEST, (b + 4) / (face[i] + 4))));
}

/** The factors, one for each pixel of the square, soft between the few places. */
function spread(gain: Float32Array): Float32Array {
  const out = new Float32Array(SIDE * SIDE * 3);
  for (let y = 0; y < SIDE; y++) {
    const v = Math.min(FEW - 1.001, Math.max(0, ((y + 0.5) / SIDE) * FEW - 0.5)), v0 = Math.floor(v), dv = v - v0;
    for (let x = 0; x < SIDE; x++) {
      const u = Math.min(FEW - 1.001, Math.max(0, ((x + 0.5) / SIDE) * FEW - 0.5)), u0 = Math.floor(u), du = u - u0, i = (v0 * FEW + u0) * 3;
      for (let c = 0; c < 3; c++)
        out[(y * SIDE + x) * 3 + c] = (gain[i + c] * (1 - du) + gain[i + 3 + c] * du) * (1 - dv) + (gain[i + FEW * 3 + c] * (1 - du) + gain[i + FEW * 3 + 3 + c] * du) * dv;
    }
  }
  return out;
}

/** Where his head is in the picture of him that was drawn last. A clip knows it itself (clip.json), for a still pose it comes with the timeline. */
export const headOf = (who: Teacher, pose: Head | null | undefined) => () => ("head" in who ? (who as { head: Head | null }).head : pose) ?? null;

/** One body with the live face on it. The light is compared once for each body and mood. */
export class OnBody {
  private work: CanvasRenderingContext2D | null = null;
  private gains = new WeakMap<Teacher, Map<string, Float32Array>>();
  private made: { from: ImageBitmap; who: Teacher } | null = null;

  /** `head`: where the head of the body is, as shares of its picture; null: his face is not seen, and the body stays as it is. */
  put(who: Teacher, head: () => Head | null, face: Seen | null): Teacher {
    if (!face?.head) return who;
    const mine = face.head;
    return {
      ready: who.ready,
      draw: (ctx, seconds, x, y, w, h, ...more) => {
        who.draw(ctx, seconds, x, y, w, h, ...more);
        const at = head();
        if (!at) return;
        const made = this.prepare(face, mine, who, seconds, at, h / w), side = (at.size * w) / SIZE, alpha = ctx.globalAlpha;
        ctx.save();
        ctx.globalAlpha = alpha * face.share;
        ctx.imageSmoothingQuality = "high";
        ctx.translate(x + at.x * w, y + at.y * w);
        ctx.rotate((at.angle * Math.PI) / 180);
        ctx.drawImage(made, -side / 2, -MIDDLE * side, side, side);
        ctx.restore();
      },
    };
  }

  private prepare(face: Seen, mine: Head, who: Teacher, seconds: number, at: Head, high: number) {
    const ctx = (this.work ??= canvas(SIDE));
    if (this.made?.from === face.picture && this.made.who === who) return ctx.canvas;
    const gains = this.gains.get(who) ?? new Map<string, Float32Array>();
    this.gains.set(who, gains);
    let gain = gains.get(face.expression);
    if (!gain) {
      const body = light((c, side) => upright(c, side, at, (wide) => who.draw(c, seconds, 0, 0, wide, wide * high)));
      const live = light((c, side) => upright(c, side, mine, (wide) => c.drawImage(face.picture, 0, 0, wide, wide)));
      gains.set(face.expression, (gain = spread(lightOf(body, live))));
    }
    ctx.clearRect(0, 0, SIDE, SIDE);
    ctx.imageSmoothingQuality = "high";
    upright(ctx, SIDE, mine, (wide) => ctx.drawImage(face.picture, 0, 0, wide, wide));
    const d = ctx.getImageData(0, 0, SIDE, SIDE), p = d.data;
    for (let i = 0, j = 0; i < p.length; i += 4, j += 3) {
      p[i] *= gain[j];
      p[i + 1] *= gain[j + 1];
      p[i + 2] *= gain[j + 2];
    }
    ctx.putImageData(d, 0, 0);
    ctx.globalCompositeOperation = "destination-in";
    ctx.drawImage(edges(), 0, 0);
    ctx.globalCompositeOperation = "source-over";
    this.made = { from: face.picture, who };
    return ctx.canvas;
  }
}
