/**
 * What a step "board.show" puts on the board: a drawing made from a few numbers, or an approved picture (school/modules/lessons/shown.py has the form and the words).
 * One file for the class (classroom/stage.ts), the board of the lesson page and the small picture in the window, so that the teacher sees what the class will see.
 */

export type Drawing =
  | { kind: "line"; low: number; high: number; marks: number[] }
  | { kind: "triangle"; sides: [number, number, number]; unit: string }
  | { kind: "bars"; bars: { name: string; value: number }[] }
  | { kind: "plane"; points: { name: string; x: number; y: number }[]; joined: boolean }
  | { kind: "picture"; id: string; words: string };
export interface Box { x: number; y: number; w: number; h: number }
/** Where it stands on the board of the class: right of the teacher (the stage is 1536 x 864). */
export const PLACE: Box = { x: 712, y: 92, w: 756, h: 532 };
const WHITE = "#f4f4f0", YELLOW = "#ffd447", BLUE = "#8ec5ff", FAINT = "rgba(244,244,240,0.22)", LETTERS = 'system-ui, "Segoe UI", sans-serif';
type Ctx = CanvasRenderingContext2D;

export function readDrawing(target: string | undefined): Drawing | null {
  try {
    const d = JSON.parse(target ?? "") as Drawing;
    return d && typeof d.kind === "string" ? d : null;
  } catch {
    return null;
  }
}
/** 2.50 is 2.5, and the real minus sign. */
export const num = (x: number) => String(Number(x.toPrecision(6))).replace("-", "−");

const text = (c: Ctx, s: string, x: number, y: number, size: number, color = WHITE, align: CanvasTextAlign = "center", most?: number) => {
  Object.assign(c, { font: `600 ${size}px ${LETTERS}`, fillStyle: color, textAlign: align, textBaseline: "middle" });
  c.fillText(s, x, y, most);
};
const stroke = (c: Ctx, color: string, wide: number, points: [number, number][], closed = false) => {
  Object.assign(c, { strokeStyle: color, lineWidth: wide, lineJoin: "round", lineCap: "round" });
  c.beginPath();
  points.forEach(([x, y], i) => (i ? c.lineTo(x, y) : c.moveTo(x, y)));
  if (closed) c.closePath();
  c.stroke();
};
const dot = (c: Ctx, x: number, y: number, r: number) => {
  c.fillStyle = YELLOW;
  c.beginPath();
  c.arc(x, y, r, 0, 2 * Math.PI);
  c.fill();
};

function line(c: Ctx, d: Extract<Drawing, { kind: "line" }>, b: Box) {
  const left = b.x + 40, right = b.x + b.w - 40, y = b.y + b.h / 2, n = d.high - d.low, at = (v: number) => left + ((v - d.low) / n) * (right - left);
  const every = [1, 2, 5, 10].find((e) => (right - left) / (n / e) >= 24 + 16 * Math.max(num(d.low).length, num(d.high).length)) ?? 10;
  stroke(c, WHITE, 5, [[left - 24, y], [right + 24, y]]);
  for (const [tip, way] of [[left - 30, 1], [right + 30, -1]]) stroke(c, WHITE, 5, [[tip + way * 18, y - 13], [tip, y], [tip + way * 18, y + 13]]);
  for (let v = d.low; v <= d.high; v++) {
    const named = v % every === 0;
    stroke(c, WHITE, named ? 4 : 2, [[at(v), y - (named ? 17 : 10)], [at(v), y + (named ? 17 : 10)]]);
    if (named) text(c, num(v), at(v), y + 50, 36);
  }
  d.marks.forEach((m) => (dot(c, at(m), y, 15), text(c, num(m), at(m), y - 56, 46, YELLOW)));
}

function triangle(c: Ctx, d: Extract<Drawing, { kind: "triangle" }>, b: Box) {
  const [s, m, l] = [...d.sides].sort((x, y) => x - y); // the longest side lies below
  const ax = (m * m + l * l - s * s) / (2 * l), ay = Math.sqrt(Math.max(0, m * m - ax * ax)), k = Math.min((b.w - 260) / l, (b.h - 170) / ay);
  const left = b.x + (b.w - l * k) / 2, low = b.y + (b.h + ay * k) / 2 - 14, A: [number, number] = [left, low], B: [number, number] = [left + l * k, low], C: [number, number] = [left + ax * k, low - ay * k];
  const say = (v: number) => `${num(v)}${d.unit ? ` ${d.unit}` : ""}`;
  c.fillStyle = "rgba(142,197,255,0.16)";
  c.beginPath();
  for (const p of [A, B, C]) c.lineTo(...p);
  c.fill();
  if (Math.abs(s * s + m * m - l * l) < 1e-6 * l * l) { // the right angle, at the corner above
    const to = (p: [number, number]): [number, number] => { const far = Math.hypot(p[0] - C[0], p[1] - C[1]); return [((p[0] - C[0]) / far) * 30, ((p[1] - C[1]) / far) * 30]; }, u = to(A), v = to(B);
    stroke(c, YELLOW, 4, [[C[0] + u[0], C[1] + u[1]], [C[0] + u[0] + v[0], C[1] + u[1] + v[1]], [C[0] + v[0], C[1] + v[1]]]);
  }
  stroke(c, WHITE, 6, [A, B, C], true);
  text(c, say(l), (A[0] + B[0]) / 2, low + 44, 42, YELLOW);
  text(c, say(m), (A[0] + C[0]) / 2 - 20, (A[1] + C[1]) / 2 - 18, 42, YELLOW, "right", 200);
  text(c, say(s), (B[0] + C[0]) / 2 + 20, (B[1] + C[1]) / 2 - 18, 42, YELLOW, "left", 200);
}

function bars(c: Ctx, d: Extract<Drawing, { kind: "bars" }>, b: Box) {
  const low = b.y + b.h - 62, most = Math.max(...d.bars.map((x) => x.value), 1e-9), each = (b.w - 20) / d.bars.length, wide = Math.min(110, each * 0.64), size = d.bars.length > 5 ? 26 : 34;
  d.bars.forEach((x, i) => {
    const mid = b.x + 10 + each * (i + 0.5), high = (x.value / most) * (b.h - 140);
    c.fillStyle = BLUE;
    c.beginPath();
    c.roundRect(mid - wide / 2, low - high, wide, high, [Math.min(8, high), Math.min(8, high), 0, 0]);
    c.fill();
    text(c, num(x.value), mid, low - high - 28, size + 4, YELLOW, "center", each - 8);
    text(c, x.name, mid, low + 34, size, WHITE, "center", each - 8);
  });
  stroke(c, WHITE, 4, [[b.x, low], [b.x + b.w, low]]);
}

function plane(c: Ctx, d: Extract<Drawing, { kind: "plane" }>, b: Box) {
  const r = Math.max(...d.points.flatMap((p) => [Math.abs(p.x), Math.abs(p.y)])) > 5 ? 10 : 5, side = Math.min(b.w, b.h) - 24, k = side / (2 * r + 1), cx = b.x + b.w / 2, cy = b.y + b.h / 2, end = (r + 0.5) * k;
  const at = (x: number, y: number): [number, number] => [cx + x * k, cy - y * k];
  for (let i = -r; i <= r; i++) {
    stroke(c, FAINT, 1.5, [at(i, -r), at(i, r)]);
    stroke(c, FAINT, 1.5, [at(-r, i), at(r, i)]);
  }
  stroke(c, WHITE, 4, [[cx - end, cy], [cx + end, cy]]);
  stroke(c, WHITE, 4, [[cx, cy + end], [cx, cy - end]]);
  const every = r > 5 ? 5 : 1;
  for (let i = -r; i <= r; i += every) if (i) (text(c, num(i), ...at(i, 0).map((v, n) => v + (n ? 22 : 0)) as [number, number], 24), text(c, num(i), cx - 12, at(0, i)[1], 24, WHITE, "right"));
  text(c, "x", cx + end + 20, cy, 30);
  text(c, "y", cx + 24, cy - end + 4, 30);
  if (d.joined && d.points.length > 1) stroke(c, BLUE, 5, d.points.map((p) => at(p.x, p.y)));
  for (const p of d.points) {
    const [x, y] = at(p.x, p.y);
    dot(c, x, y, 11);
    if (p.name) text(c, p.name, x + 18, y - 24, 38, YELLOW, "left");
  }
}

/** Everything from left to right, as mathematics is written in every language. `picture`: the approved picture, as soon as it is there. */
export function drawShown(c: Ctx, d: Drawing, b: Box, alpha = 1, picture?: HTMLImageElement | null) {
  c.save();
  c.globalAlpha = alpha;
  c.direction = "ltr";
  if (d.kind === "line") line(c, d, b);
  else if (d.kind === "triangle") triangle(c, d, b);
  else if (d.kind === "bars") bars(c, d, b);
  else if (d.kind === "plane") plane(c, d, b);
  else if (picture?.complete && picture.naturalWidth) {
    const k = Math.min(b.w / picture.naturalWidth, b.h / picture.naturalHeight), w = picture.naturalWidth * k, h = picture.naturalHeight * k;
    c.fillStyle = "#ffffff"; // a picture with a clear background stays readable on the black board
    c.fillRect(b.x + (b.w - w) / 2, b.y + (b.h - h) / 2, w, h);
    c.drawImage(picture, b.x + (b.w - w) / 2, b.y + (b.h - h) / 2, w, h);
  }
  c.restore();
}

interface Stepped { event: string; target?: string; start: number; words?: string }
/** What stands on the board at second t beside the writing, and for how long already: the last step that shows something, until the page is turned. */
export function shownNow<T extends Stepped>(steps: readonly T[], t: number): { step: T; since: number } | null {
  let on: T | null = null;
  for (const s of steps) {
    if (s.start > t) break;
    if (s.event === "board.show") on = s;
    else if (s.event === "board.new_page") on = null;
  }
  return on && { step: on, since: t - on.start };
}
