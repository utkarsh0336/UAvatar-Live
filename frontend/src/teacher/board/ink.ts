/** Digital ink on the glass: the width of the pen changes along the line, and every colour shines softly, as on a real smart board. */
import type { Glow } from "./board.ts";
import type { Ink, Stroke } from "./strokes.ts";

export const INK: Record<Ink, { core: string; shine: string }> = {
  white: { core: "#f6f8fb", shine: "rgba(220, 235, 255, 0.55)" },
  yellow: { core: "#ffd84d", shine: "rgba(255, 205, 60, 0.6)" },
  blue: { core: "#7cc8ff", shine: "rgba(90, 170, 255, 0.6)" },
};

/** One stroke, up to `part` of its length. Two passes: a soft shine, then the pen itself. */
export function drawStroke(ctx: CanvasRenderingContext2D, s: Stroke, part = 1) {
  const last = Math.max(1, Math.min(s.path.length - 1, Math.ceil(part * (s.path.length - 1))));
  if (s.path.length < 2) return dot(ctx, s);
  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const pass of ["shine", "core"] as const) {
    ctx.strokeStyle = INK[s.color][pass];
    ctx.shadowColor = pass === "shine" ? INK[s.color].shine : "transparent";
    ctx.shadowBlur = pass === "shine" ? 9 : 0;
    // A path of short pieces, each with the width of the pen at its place.
    for (let i = 1; i <= last; i++) {
      ctx.lineWidth = (s.width[i - 1] + s.width[i]) / 2 * (pass === "shine" ? 1.35 : 1);
      ctx.beginPath();
      ctx.moveTo(...s.path[i - 1]);
      ctx.lineTo(...s.path[i]);
      ctx.stroke();
    }
  }
  ctx.restore();
}

function dot(ctx: CanvasRenderingContext2D, s: Stroke) {
  ctx.save();
  ctx.fillStyle = INK[s.color].core;
  ctx.shadowColor = INK[s.color].shine;
  ctx.shadowBlur = 9;
  ctx.beginPath();
  ctx.arc(s.path[0][0], s.path[0][1], s.width[0] / 2, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

/** A soft yellow glow behind a part of a line. It comes and goes gently. */
export function drawGlow(ctx: CanvasRenderingContext2D, g: Glow, t: number) {
  const fade = Math.min(1, (t - g.start) / 0.3, (g.end - t) / 0.4);
  if (fade <= 0) return;
  const { left, top, right, bottom } = g.box, pad = 14;
  ctx.save();
  ctx.globalAlpha = 0.32 * fade;
  ctx.fillStyle = "#ffd84d";
  ctx.shadowColor = "#ffd84d";
  ctx.shadowBlur = 24;
  ctx.beginPath();
  ctx.roundRect(left - pad, top - pad, right - left + 2 * pad, bottom - top + 2 * pad, 14);
  ctx.fill();
  ctx.restore();
}
