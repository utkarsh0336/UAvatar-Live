/** What is written on the board stays there: each finished stroke is drawn once. */
import { drawStroke } from "./ink.ts";
import type { Stroke } from "./strokes.ts";

/**
 * Finished strokes on a canvas of their own. Their shine is a lot of work for the graphics card, so each one is drawn once and not again for every picture: with a full
 * page the voice and the lips would not stay together.
 */
export class Written {
  private canvas: HTMLCanvasElement | null = null;
  private has: Stroke[] = [];
  draw(ctx: CanvasRenderingContext2D, strokes: Stroke[]) {
    const { width, height } = ctx.canvas, c = (this.canvas ??= document.createElement("canvas"));
    if (c.width !== width || c.height !== height) {
      Object.assign(c, { width, height });
      this.has = [];
    }
    const own = c.getContext("2d")!;
    if (!this.has.every((s, i) => same(s, strokes[i]))) { // another page, or he went back
      own.clearRect(0, 0, width, height);
      this.has = [];
    }
    for (const s of strokes.slice(this.has.length)) drawStroke(own, s);
    this.has = strokes;
    if (strokes.length) ctx.drawImage(c, 0, 0);
  }
}

/** Each piece of the plan that arrives lays the lesson out anew: the same strokes, but other objects. */
export function same(a: Stroke, b: Stroke | undefined): boolean {
  if (a === b) return true;
  const ends = (s: Stroke) => [s.path[0], s.path[s.path.length - 1]].flat();
  return !!b && a.color === b.color && a.path.length === b.path.length && a.width[0] === b.width[0] && ends(a).every((v, i) => v === ends(b)[i]);
}
