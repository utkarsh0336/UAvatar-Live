/**
 * The live face on the picture of him that is shown now: whatever his body does, his face is the one that speaks. Without a live face (the line to it is away, or this device has
 * only a weak line) he is drawn as he was before, so nothing jumps when it goes and nothing when it comes back.
 */
import { OnBody, type Face, type Moved } from "../../../teacher/offers.ts";
import { FRAME, STAGE, type Figure } from "./stage.ts";

type At = readonly [number, number];
export type Drawn = Pick<Figure, "draw">;
interface Body extends Moved {
  /** What is drawn at this moment; for anything else (his light is compared on a small sheet) he is drawn as he is. */
  now: { on: CanvasRenderingContext2D; at: At; arm?: At } | null;
}

export class Lively {
  private face = new OnBody();
  private bodies = new WeakMap<Figure, Body>();
  private sheet: CanvasRenderingContext2D | null = null;

  /** He with this face. Nobody knows where his head is in this picture: he as he is. */
  on(figure: Figure, face: Face | null): Drawn {
    if (!face?.head || !figure.head?.()) return figure;
    return {
      draw: (ctx, alpha, at = [0, 0], arm) => {
        if (alpha >= 1) return this.put(ctx, figure, face, at, arm);
        // he comes or goes: body and face together become one picture first, else the one would shine through the other
        const s = (this.sheet ??= Object.assign(document.createElement("canvas"), STAGE).getContext("2d")!);
        s.clearRect(0, 0, STAGE.width, STAGE.height);
        this.put(s, figure, face, at, arm);
        ctx.globalAlpha = alpha;
        ctx.drawImage(s.canvas, 0, 0);
        ctx.globalAlpha = 1;
      },
    };
  }

  private put(ctx: CanvasRenderingContext2D, figure: Figure, face: Face, at: At, arm?: At) {
    const body = this.bodies.get(figure) ?? this.body(figure);
    body.now = { on: ctx, at, arm };
    this.face.put(body, () => figure.head!(), face).draw(ctx, 0, FRAME.x + at[0], FRAME.y + at[1], FRAME.side, FRAME.side);
    body.now = null;
  }

  private body(figure: Figure): Body {
    const body: Body = {
      now: null,
      ready: Promise.resolve(),
      draw: (c, _, x, y, w, h) => {
        if (body.now?.on === c) return figure.draw(c, 1, body.now.at, body.now.arm);
        c.save();
        c.translate(x, y);
        c.scale(w / FRAME.side, h / FRAME.side);
        c.translate(-FRAME.x, -FRAME.y);
        figure.draw(c, 1);
        c.restore();
      },
    };
    this.bodies.set(figure, body);
    return body;
  }
}
