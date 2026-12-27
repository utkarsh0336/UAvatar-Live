/**
 * The picture of the big screen: the smart board, what he has written on it, and Eitan himself, cut out of the clips and pictures of module 1.
 * The frame is that of module 1 (trainer/data/poses.json): a stage of 1536 x 864, he stands at the left, the board hangs at the right.
 */
import type { Script, Step } from "./live";

export const STAGE = { width: 1536, height: 864 };
const BOARD = { left: 451, top: 69, right: 1501, bottom: 646 };
const TEXT = { left: 680, right: 1460, lines: [170, 272, 374, 476, 578], letter: 60 };
/** Where a clip or a pose lies on the stage: a square of 960, 40 above the top. */
const FRAME = { x: 0, y: -40, side: 960 };
const INK: Record<string, string> = { white: "#f4f4f0", yellow: "#ffd447", blue: "#8ec5ff" };
/** The side of a cut-out picture: a little smaller than the clip, so a laptop draws it 25 times a second. */
const CUT = 720;

type Place = readonly [number, number];
const HOME: Place = [0, 0];

/** One picture of him with a transparent background: a still pose, or a clip with its mask below the colour. */
export interface Figure {
  ready(): boolean;
  /** `at`: how far he is moved from his own place, in pixels of the stage. */
  draw(ctx: CanvasRenderingContext2D, alpha: number, at?: Place): void;
  play(): void;
  pause(): void;
  reset(): void;
  dispose(): void;
}

/** One picture of him changes into the next. Both are added up on a sheet of their own: where he stands in both he stays solid, and the room never shows through him. */
export function change(sheet: CanvasRenderingContext2D, from: Figure, to: Figure, k: number, left: Place, place: Place): HTMLCanvasElement {
  sheet.clearRect(0, 0, sheet.canvas.width, sheet.canvas.height);
  sheet.globalCompositeOperation = "source-over";
  from.draw(sheet, 1 - k, left);
  sheet.globalCompositeOperation = "lighter";
  to.draw(sheet, k, place);
  return sheet.canvas;
}

export class Still implements Figure {
  private picture = new Image();
  constructor(src: Promise<string>) {
    void src.then((url) => url && (this.picture.src = url));
  }
  ready() {
    return this.picture.complete && this.picture.naturalWidth > 0;
  }
  draw(ctx: CanvasRenderingContext2D, alpha: number, at: Place = HOME) {
    if (!this.ready()) return;
    ctx.globalAlpha = alpha;
    ctx.drawImage(this.picture, FRAME.x + at[0], FRAME.y + at[1], FRAME.side, FRAME.side);
    ctx.globalAlpha = 1;
  }
  play() {}
  pause() {}
  reset() {}
  dispose() {}
}

/** A clip as module 1 makes it: colour above, its mask below (white is the teacher). Each new picture of the video is cut out once. */
export class Clip implements Figure {
  private video = document.createElement("video");
  private cut = document.createElement("canvas");
  private work = this.cut.getContext("2d", { willReadFrequently: true })!;
  private shown = -1;
  constructor(src: Promise<string>) {
    Object.assign(this.video, { muted: true, playsInline: true, loop: true, preload: "auto" });
    Object.assign(this.cut, { width: CUT, height: CUT });
    void src.then((url) => url && (this.video.src = url));
  }
  ready() {
    return this.shown >= 0 || this.video.readyState >= 2;
  }
  private take() {
    const v = this.video;
    if (v.readyState < 2 || !v.videoWidth || v.currentTime === this.shown) return;
    const half = v.videoHeight / 2, c = this.work;
    c.drawImage(v, 0, half, v.videoWidth, half, 0, 0, CUT, CUT);
    const mask = c.getImageData(0, 0, CUT, CUT).data;
    c.drawImage(v, 0, 0, v.videoWidth, half, 0, 0, CUT, CUT);
    const colour = c.getImageData(0, 0, CUT, CUT);
    for (let i = 3; i < colour.data.length; i += 4) colour.data[i] = mask[i - 3];
    c.putImageData(colour, 0, 0);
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

interface Written {
  line: number;
  text: string;
  color: string;
  underline: number;
  glow: string;
}

const WRITING = `500 ${TEXT.letter}px "Segoe Print", "Bradley Hand", "Comic Sans MS", cursive`;

/** How much of a piece of writing is there after so many seconds: 0 to 1. */
const shareOf = (p: Step["parts"][0], inside: number) => Math.max(0, Math.min(1, (inside - p.at) / Math.max(0.2, p.seconds || p.write.length * 0.45)));

/**
 * Where the point of his pen has to be now: at the end of what he has written so far, or on the line that he draws under it. null: he does not write.
 * It comes to the line half a second before the first letter and rests there until the step is over.
 */
export function penAt(ctx: CanvasRenderingContext2D, script: Script, step: Step | null, t: number): { x: number; y: number; line: number } | null {
  if (!step?.line || (step.event !== "board.write" && step.event !== "board.underline")) return null;
  const base = TEXT.lines[step.line - 1], rtl = script.direction === "rtl", inside = t - step.start;
  if (base === undefined) return null;
  ctx.save();
  ctx.font = WRITING;
  const wide = (text: string) => Math.min(ctx.measureText(text).width, TEXT.right - TEXT.left);
  let width = 0, up = 0;
  if (step.event === "board.write") {
    let done = "";
    for (const p of step.parts) {
      const share = shareOf(p, inside), at = share * p.write.length, whole = Math.floor(at), next = p.write.slice(0, whole + 1), so = p.write.slice(0, whole);
      width = wide((done + so).trimStart()) + (wide((done + next).trimStart()) - wide((done + so).trimStart())) * (at - whole);
      if (share > 0 && share < 1) up = Math.abs(Math.sin(inside * 9)); // the hand goes up and down with the letters
      if (share < 1) break;
      done += p.write;
    }
  } else {
    width = wide(boardAt(script, t).find((w) => w.line === step.line)?.text ?? "") * Math.min(1, inside / UNDERLINE);
  }
  ctx.restore();
  return { x: rtl ? TEXT.right - width : TEXT.left + width, y: base - (step.event === "board.write" ? 2 + up * 26 : -18), line: step.line };
}
/** So many seconds he needs for the line under a result. */
const UNDERLINE = 1.1;

/** What stands on the board at this second: the lines since the last new page, each as far as his hand has come. */
export function boardAt(script: Script, t: number): Written[] {
  const lines = new Map<number, Written>();
  for (const step of script.steps) {
    if (step.start > t) break;
    const inside = t - step.start;
    if (step.event === "board.new_page") lines.clear();
    if (step.event === "board.write" && step.line) {
      let text = "";
      for (const p of step.parts) {
        if (p.at > inside) break;
        text += p.write.slice(0, Math.ceil(p.write.length * shareOf(p, inside)));
      }
      lines.set(step.line, { line: step.line, text: text.trimStart(), color: step.color || "white", underline: 0, glow: "" });
    }
    const on = step.line ? lines.get(step.line) : undefined;
    if (on && step.event === "board.underline") on.underline = Math.min(1, inside / UNDERLINE);
    if (on && step.event === "board.point" && inside < step.seconds + 1.5) on.glow = step.target;
  }
  return [...lines.values()];
}

export function drawBoard(ctx: CanvasRenderingContext2D, written: Written[], rtl: boolean) {
  ctx.save();
  ctx.font = WRITING;
  ctx.textBaseline = "alphabetic";
  ctx.direction = rtl ? "rtl" : "ltr";
  for (const w of written) {
    const y = TEXT.lines[w.line - 1];
    if (y === undefined) continue;
    const x = rtl ? TEXT.right : TEXT.left;
    ctx.textAlign = rtl ? "right" : "left";
    ctx.fillStyle = INK[w.color] ?? INK.white;
    ctx.shadowColor = "rgba(255,255,255,0.25)";
    ctx.shadowBlur = 6;
    ctx.fillText(w.text, x, y);
    ctx.shadowBlur = 0;
    const width = Math.min(ctx.measureText(w.text).width, TEXT.right - TEXT.left);
    if (w.glow && w.text.includes(w.glow.trim())) {
      const before = ctx.measureText(w.text.slice(0, w.text.indexOf(w.glow.trim()))).width, wide = ctx.measureText(w.glow.trim()).width;
      ctx.fillStyle = "rgba(255, 212, 71, 0.22)";
      ctx.beginPath();
      ctx.roundRect(rtl ? x - before - wide - 10 : x + before - 10, y - TEXT.letter, wide + 20, TEXT.letter + 22, 14);
      ctx.fill();
    }
    if (w.underline) {
      ctx.strokeStyle = INK.yellow;
      ctx.lineWidth = 6;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(rtl ? x : x - 6, y + 18);
      ctx.lineTo(rtl ? x - (width + 6) * w.underline : x + (width + 6) * w.underline, y + 18);
      ctx.stroke();
    }
  }
  ctx.restore();
}

/** His writing poses and where the point of his pen is in each, on the stage (trainer/data/poses.json: tip_y; the side is measured by module 1 in each avatar's picture). */
const WRITES: Record<string, Place> = { write1: [777, 169], write2: [777, 299], write3: [794, 428], write4: [739, 576] };
const tipOf = (script: Script, pose: string): Place => script.teacher.tips?.[pose] ?? WRITES[pose];

/** Which clip or pose shows him now, and where. While he writes it is the pose with the nearest height, moved so that his pen lies on the letters (the rule of poses.json). */
export function lookFor(script: Script, step: Step | null, moment: "lesson" | "answer" | "listen" | "wait" | "aside", pen: { x: number; y: number } | null = null): { clip: string; pose: string; at?: Place } {
  const clips = script.teacher.clips;
  if (moment === "lesson" && step && pen) {
    const line = TEXT.lines[(step.line ?? 1) - 1], poses = Object.keys(WRITES).filter((p) => script.teacher.poses[p]);
    const pose = poses.sort((a, b) => Math.abs(tipOf(script, a)[1] - line) - Math.abs(tipOf(script, b)[1] - line))[0];
    if (pose) {
      const [x, y] = tipOf(script, pose);
      return { clip: "", pose, at: [Math.max(-150, pen.x - x), Math.max(-56, pen.y - y)] }; // his picture reaches 56 pixels below the stage: higher he does not go
    }
  }
  if (moment === "lesson" && step) return { clip: step.clip, pose: step.pose };
  if (moment === "answer") return { clip: ["talk_open", "wait_1"].find((c) => clips[c]) ?? "", pose: "ready" };
  return (moment !== "lesson" && script.still[moment]) || { clip: "", pose: "ready" };
}

/** Before the start: the title of the lesson on the empty board. */
export function drawTitle(ctx: CanvasRenderingContext2D, title: string, rtl: boolean) {
  ctx.save();
  ctx.font = `600 64px "Segoe Print", "Bradley Hand", "Comic Sans MS", cursive`;
  ctx.direction = rtl ? "rtl" : "ltr";
  ctx.textAlign = "center";
  ctx.fillStyle = INK.white;
  ctx.fillText(title, (BOARD.left + BOARD.right) / 2, (BOARD.top + BOARD.bottom) / 2, BOARD.right - BOARD.left - 80);
  ctx.restore();
}
