/**
 * The live face lies over a part of the still photo. The model and the line change it a little: the colours, the light, the fine detail. Here it is brought back to the photo:
 * what stands still around the head (wall, jacket) shows which colours are missing, and only that much, within narrow limits, is given back to the whole picture. The fine detail is
 * compared at the size at which the screen shows both, in the pictures of the voice too, and without waiting for the graphics card.
 * The numbers come first (tested), then the drawing.
 */
import { FLOW, flow, quickFlow } from "./bend.ts";
import { CRISP, spread } from "./crisp.ts";

export interface Look {
  /** Red, green, blue: value * gain + offset, of 255. */
  gain: number[];
  offset: number[];
}
export const PLAIN: Look = { gain: [1, 1, 1], offset: [0, 0, 0] };
export const MOST = { gain: 0.14, offset: 14, sharp: 4, soft: -0.8 };

const N = 64;          // the colours are compared on so small a picture
const SIZE = 512;
/** The fine detail is compared in the hair (left, top, right, bottom as parts of the square): it always looks the same. Eyes and mouth have half or twice as much with every blink and
 *  every tooth, and the model and the line make all of the picture equally soft. */
const HAIR = [0.37, 0.04, 0.63, 0.15];
const CORE = 1.2;      // detail smaller than this (of 255) is noise and is left as it is
const FAR = 9;         // still so different after the best fit: that is another picture, not this photo (a test picture)

/** Around the head and the neck: there hardly anything moves. */
const still = (i: number) => {
  const x = (i % N) / (N - 1), y = Math.floor(i / N) / (N - 1);
  return ((x - 0.5) / 0.27) ** 2 + ((y - 0.38) / 0.4) ** 2 > 1;
};
const STILL = Array.from({ length: N * N }, (_, i) => i).filter(still);

/** What makes the colours of one picture those of the other; both N x N, RGBA. Null: it is not the same picture. Places where something did move count for little. */
export function colours(live: ArrayLike<number>, photo: ArrayLike<number>): Pick<Look, "gain" | "offset"> | null {
  const gain: number[] = [], offset: number[] = [];
  for (let c = 0; c < 3; c++) {
    let g = 0, o = 0, left: number[] = [];
    for (let round = 0; round < 8; round++) {
      // d = g * x + o, least squares; a plain wall cannot tell gain from offset, so small numbers are preferred
      let w = 0, x = 0, xx = 0, d = 0, xd = 0;
      left = [];
      for (const i of STILL) {
        const l = live[4 * i + c], p = photo[4 * i + c];
        if (l > 246 || p > 246) continue; // white is white: nothing can be read there
        const r = p - l - g * l - o, by = 1 / (1 + (r / 6) ** 2);
        left.push(Math.abs(r));
        w += by, x += by * l, xx += by * l * l, d += by * (p - l), xd += by * l * (p - l);
      }
      if (left.length < STILL.length / 4) return null;
      const a = xx + 60 * w, b = w * 1.02, det = a * b - x * x;
      g = (xd * b - x * d) / det;
      o = (a * d - x * xd) / det;
    }
    left.sort((a, b) => a - b);
    if (left[left.length >> 1] > FAR || Math.abs(g) > 2 * MOST.gain || Math.abs(o) > 2 * MOST.offset) return null;
    gain.push(1 + Math.min(MOST.gain, Math.max(-MOST.gain, g)));
    offset.push(Math.min(MOST.offset, Math.max(-MOST.offset, o)));
  }
  return { gain, offset };
}

/** The head without its eyes and mouth: that much of it only moves as a whole. */
const HEAD = Array.from({ length: N * N }, (_, i) => i).filter((i) => {
  const x = (i % N) / (N - 1) - 0.5, y = Math.floor(i / N) / (N - 1);
  return (x / 0.27) ** 2 + ((y - 0.34) / 0.34) ** 2 < 1 && !(Math.abs(x) < 0.17 && Math.abs(y - 0.31) < 0.055) && (x / 0.13) ** 2 + ((y - 0.48) / 0.085) ** 2 > 1;
});

/** How far the head of the live picture lies from that of the photo, to the right and down, as parts of the width (both N x N, RGBA). Good for small ways, up to about 0.016. */
export function headAway(live: ArrayLike<number>, photo: ArrayLike<number>): { x: number; y: number } {
  const light = (a: ArrayLike<number>, i: number) => 0.299 * a[4 * i] + 0.587 * a[4 * i + 1] + 0.114 * a[4 * i + 2];
  // the difference as a sum of: moved right, moved down, come nearer, brighter, more contrast. Least squares, the five equations in m
  const m = Array.from({ length: 5 }, () => new Array<number>(6).fill(0));
  for (const i of HEAD) {
    const p = light(photo, i), gx = (light(photo, i + 1) - light(photo, i - 1)) / 2, gy = (light(photo, i + N) - light(photo, i - N)) / 2;
    const row = [-gx, -gy, -gx * ((i % N) / N - 0.5) - gy * (Math.floor(i / N) / N - 0.35), 1, p / 128, light(live, i) - p];
    for (let a = 0; a < 5; a++) for (let b = 0; b < 6; b++) m[a][b] += row[a] * row[b];
  }
  for (let a = 0; a < 5; a++) {
    m[a][a] += 1e-3;
    for (let r = 0; r < 5; r++) if (r !== a) for (let b = 5, by = m[r][a] / m[a][a]; b >= a; b--) m[r][b] -= by * m[a][b];
  }
  return { x: m[0][5] / m[0][0] / N, y: m[1][5] / m[1][1] / N };
}

/** How much fine detail there is: the variance of the difference to the four neighbours. `b` (of the same size): what they have in common. */
export function fine(a: ArrayLike<number>, w: number, h: number, b: ArrayLike<number> = a): number {
  let n = 0, x = 0, y = 0, xy = 0;
  for (let r = 1; r < h - 1; r++) for (let i = r * w + 1; i < (r + 1) * w - 1; i++) {
    const p = 4 * a[i] - a[i - 1] - a[i + 1] - a[i - w] - a[i + w], q = 4 * b[i] - b[i - 1] - b[i + 1] - b[i - w] - b[i + w];
    n++, x += p, y += q, xy += p * q;
  }
  return xy / n - (x / n) * (y / n);
}

/** How many times the detail `more` is to be added to the picture `light`, so that it is as fine as the photo (`goal`). Below 0: taken away, for a picture that was made smaller is too hard. */
export function sharpness(light: ArrayLike<number>, more: ArrayLike<number>, w: number, h: number, goal: number): number {
  const has = fine(light, w, h), both = fine(light, w, h, more), extra = fine(more, w, h);
  if (extra < 1e-3) return 0;
  return Math.min(MOST.sharp, Math.max(MOST.soft, (Math.sqrt(Math.max(0, both * both + extra * (goal - has))) - both) / extra)); // has + 2 both s + extra s s = goal
}

/** Slowly, so that nobody sees it: `much` 0 to 1 of the way. */
export const toward = (from: number[], to: number[], much: number): number[] => from.map((x, i) => x + (to[i] - x) * much);

// Between two pictures (bend.ts): each goes its part of the way, so that there is one outline at every moment. The colours change over quickly in the middle of the way: open eyes and closed lids are not seen together for long.
const BEND = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D picture, photo, way; uniform float much, lips; // 0 the photo, 1 the picture; at the mouth it may be further than elsewhere
${CRISP}
void main() {
  vec2 w = texture(way, uv).xy, d = (uv - vec2(.5, .49)) / vec2(.17, .11);
  float m = mix(much, lips, exp(-dot(d, d)));
  color = vec4(mix(look(photo, uv - m * w), look(picture, uv + (1. - m) * w), smoothstep(.3, .7, m)), 1.);
}`;
const VERTEX = `#version 300 es
in vec2 at; out vec2 uv;
void main() { uv = vec2(at.x * .5 + .5, .5 - at.y * .5); gl_Position = vec4(at, 0., 1.); }`;
// The blur is 1 4 6 4 1, with nine looks between the points. Only the light is sharpened: no coloured edges.
const FRAGMENT = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D picture; uniform float side; uniform vec3 gain, offset; uniform float sharp; uniform vec2 spread; uniform bool tell; // tell: the light and its detail, to be measured
${CRISP}
void main() {
  vec3 c = crisp(picture, uv, spread), soft = vec3(0.), light = vec3(.299, .587, .114);
  float step = 1.2 / min(side, float(textureSize(picture, 0).x));
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++)
    soft += texture(picture, uv + step * vec2(x, y)).rgb * (x == 0 ? .375 : .3125) * (y == 0 ? .375 : .3125);
  float d = dot(c - soft, light);
  d = clamp(sign(d) * max(abs(d) - ${CORE} / 255., 0.), -.06, .06);
  color = tell ? vec4(dot(c, light), d * 5. + .5, 0., 1.) : vec4((c + clamp(sharp * d, -.13, .13)) * gain + offset / 255., 1.);
}`;

type Picture = CanvasImageSource & { width: number; height: number };
const EVERY_MS = 2000;  // it is measured so often,
const FIRST = 5;        // the first times with every picture: before they are seen
const SLOW_MS = 2500;
/** What is known of the listening pictures, or of the speaking ones: the face server may send them differently. */
const unknown = () => ({ now: 0, goal: 0, needs: [] as number[], times: 0, next: 0 });

export class Match {
  look = PLAIN;
  private goal: Look | null = null;
  private image: { from: HTMLImageElement; x: number; y: number; side: number } | null = null;
  private photo: Uint8ClampedArray | null = null;
  private times = 0;
  private next = 0;
  private before = 0;
  private side = 0;                 // of the square on the screen, in its points,
  private fine = 0;                 // and the photo's detail there
  private sharp = { rest: unknown(), lips: unknown() };
  private asked = false;
  private gone = false;             // the call was over before the photo was there
  private readonly board = document.createElement("canvas");
  private gl: Drawing | null = null;
  private bend: Drawing | null = null;
  private still: Float32Array | null = null;
  private plain: HTMLCanvasElement | null = null; // the photo as `between` uses it

  /** `part`: the square of the photo that the live picture shows, as parts of its width, height and width. `bends`: his picture may be bent (between), never that of a real person. */
  constructor(url: string, part: { x: number; y: number; width: number } = { x: 0, y: 0, width: 1 }, bends = false) {
    this.board.width = this.board.height = SIZE;
    const image = new Image();
    image.src = url;
    image.decode().then(() => { // unpacked beside the page: else the first look at it stops everything for a third of a second
      const w = image.naturalWidth, g = this.board.getContext("2d", { willReadFrequently: true });
      if (!g || this.gone) return;
      this.image = { from: image, x: part.x * w, y: part.y * image.naturalHeight, side: part.width * w };
      this.gl = start(FRAGMENT);
      if (bends) this.prepare();
      this.fit(SIZE);
      this.photo = this.tiny(g, image, this.image.x, this.image.y, this.image.side);
    }, () => undefined);
  }

  /** The square is so large on the screen: the photo as it looks there. */
  private fit(side: number): void {
    const { from, x, y, side: of } = this.image!, still = Object.assign(document.createElement("canvas"), { width: side, height: side }), g = still.getContext("2d"); // no willReadFrequently: such a canvas leaves out points when it makes a picture smaller, the page does not
    this.side = side;
    if (!g) return;
    g.imageSmoothingQuality = "high";
    g.drawImage(from, x, y, of, of, 0, 0, side, side);
    const seen = g.getImageData(0, 0, side, side).data;
    const [l, t, w, h] = this.hair(), at = (i: number) => 4 * ((t + Math.floor(i / w)) * side + l + (i % w));
    this.fine = fine(Float32Array.from({ length: w * h }, (_, i) => 0.299 * seen[at(i)] + 0.587 * seen[at(i) + 1] + 0.114 * seen[at(i) + 2]), w, h);
    this.sharp = { rest: unknown(), lips: unknown() };
    if (!this.bend) return;
    const b = this.bend.g;
    this.still ??= this.light(still, 0, 0, side);
    b.canvas.width = b.canvas.height = side;
    b.viewport(0, 0, side, side);
    b.activeTexture(b.TEXTURE1);
    b.texImage2D(b.TEXTURE_2D, 0, b.RGBA, b.RGBA, b.UNSIGNED_BYTE, still);
    this.plain = still;
    this.between(still, new Float32Array(2 * FLOW * FLOW), 1); // the first use of a program stops the page for a moment: here, before it is needed
  }

  private hair = () => [HAIR[0], HAIR[1], HAIR[2] - HAIR[0], HAIR[3] - HAIR[1]].map((v) => Math.round(v * this.side));

  private tiny(g: CanvasRenderingContext2D, from: CanvasImageSource, x: number, y: number, side: number): Uint8ClampedArray {
    g.imageSmoothingQuality = "high";
    g.drawImage(from, x, y, side, side, 0, 0, N, N);
    return g.getImageData(0, 0, N, N).data;
  }

  /** Where the head of this picture lies, measured from the photo (headAway). Null: that cannot be said. */
  away(picture: Picture): { x: number; y: number } | null {
    const g = this.photo && picture.width === picture.height ? this.board.getContext("2d", { willReadFrequently: true }) : null;
    if (!g || !this.photo) return null;
    const live = this.tiny(g, picture, 0, 0, picture.width);
    return colours(live, this.photo) && headAway(live, this.photo);
  }

  /** How far the heads of two live pictures lie from each other. */
  apart(a: Picture, b: Picture): number {
    const g = this.board.getContext("2d", { willReadFrequently: true });
    if (!g) return Infinity;
    const [one, two] = [a, b].map((p) => this.tiny(g, p, 0, 0, Math.min(p.width, p.height))), way = headAway(one, two);
    return Math.hypot(way.x, way.y);
  }

  private light(from: CanvasImageSource, x: number, y: number, side: number): Float32Array {
    const g = this.board.getContext("2d", { willReadFrequently: true })!;
    g.imageSmoothingQuality = "high";
    g.drawImage(from, x, y, side, side, 0, 0, FLOW, FLOW);
    const d = g.getImageData(0, 0, FLOW, FLOW).data;
    return Float32Array.from({ length: FLOW * FLOW }, (_, i) => 0.299 * d[4 * i] + 0.587 * d[4 * i + 1] + 0.114 * d[4 * i + 2]);
  }

  private prepare(): void {
    this.bend = start(BEND);
    if (!this.bend) return;
    const { g, at } = this.bend;
    ["picture", "photo", "way"].forEach((name, unit) => {
      g.activeTexture(g.TEXTURE0 + unit);
      if (unit) texture(g);
      g.uniform1i(at(name), unit);
    });
  }

  /** Where the face is in his clips is known (steer.ts): he may be bent, though the page has no picture of its own for him. */
  mayBend(): void {
    if (this.bend || !this.image) return;
    this.prepare();
    this.fit(this.side);
  }
  /** The way from one live picture to another one of the same size. */
  wayTo(from: Picture, to: Picture): Float32Array | null {
    return this.bends && this.still ? quickFlow(this.light(from, 0, 0, from.height), this.light(to, 0, 0, to.height)) : null;
  }

  /** His picture can be bent: then no change needs a blink. */
  get bends(): boolean {
    return !!this.bend && !this.bend.g.isContextLost();
  }

  /** The way from the photo to this picture, for between(). Null: it is no picture of the photo, or he may not be bent. */
  way(picture: Picture, quick = false): Float32Array | null {
    return this.still && this.bends && this.away(picture) ? (quick ? quickFlow : flow)(this.light(picture, 0, 0, picture.width), this.still) : null;
  }

  /** What `between` ends in: the page's own resting picture as it is just now (the whole portrait), a live picture (`square`), or again the photo. */
  ends(whole: HTMLCanvasElement | null, square = false): void {
    if (!this.bend || !this.bends || !this.image || !this.plain) return;
    const { g } = this.bend, { from, x, y, side } = this.image, k = whole ? whole.width / from.naturalWidth : 1;
    let now = this.plain;
    if (whole) {
      now = Object.assign(document.createElement("canvas"), { width: this.side, height: this.side });
      if (square) now.getContext("2d")?.drawImage(whole, 0, 0, this.side, this.side);
      else now.getContext("2d")?.drawImage(whole, x * k, y * k, side * k, side * k, 0, 0, this.side, this.side);
    }
    g.activeTexture(g.TEXTURE1);
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, now);
  }

  /** `much` 0: the photo, 1: the picture, and between them one face on its way. `lips`: how far the mouth is, when it closes before the head comes to rest. */
  between(picture: Picture, way: Float32Array, much: number, lips = much): Picture {
    if (!this.bend || !this.bends) return picture;
    const { g, at } = this.bend, n = Math.sqrt(way.length / 2);
    g.activeTexture(g.TEXTURE2);
    g.texImage2D(g.TEXTURE_2D, 0, g.RG16F, n, n, 0, g.RG, g.FLOAT, way.map((v) => v / n));
    g.activeTexture(g.TEXTURE0);
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, picture as TexImageSource);
    g.uniform1f(at("much"), much);
    g.uniform1f(at("lips"), lips);
    g.drawArrays(g.TRIANGLES, 0, 3);
    return g.canvas as HTMLCanvasElement;
  }

  /** The picture as it is to be drawn, for a square of so many points of the screen. The colours are compared only while he listens: that may wait for the graphics card. */
  dress(picture: Picture, speaks = false, side = picture.width): Picture {
    const now = performance.now(), sharp = speaks ? this.sharp.lips : this.sharp.rest;
    if (!this.photo || picture.width !== picture.height) return picture;
    if (side !== this.side) this.fit(side);
    if (!speaks && (this.times < FIRST || now >= this.next)) {
      this.next = now + EVERY_MS;
      this.goal = colours(this.tiny(this.board.getContext("2d", { willReadFrequently: true })!, picture, 0, 0, picture.width), this.photo);
      if (this.times++ < FIRST) this.look = this.goal ?? PLAIN;
    }
    if (!speaks) this.learn(picture, false);
    const much = 1 - Math.exp((this.before - now) / SLOW_MS), { gain, offset } = this.goal ?? PLAIN;
    this.look = { gain: toward(this.look.gain, gain, much), offset: toward(this.look.offset, offset, much) };
    sharp.now += (sharp.goal - sharp.now) * much;
    this.before = now;
    return this.goal && this.load(picture) ? this.paint(sharp.now) : picture; // no goal: it is another picture, not this photo
  }

  private load(picture: Picture): boolean {
    if (!this.gl || this.gl.g.isContextLost()) return false;
    const { g, at } = this.gl, el = g.canvas;
    if (el.width !== this.side) {
      el.width = el.height = this.side;
      g.viewport(0, 0, this.side, this.side);
      g.uniform1f(at("side"), this.side);
      g.uniform2fv(at("spread"), [0, 1].flatMap(() => spread(this.side, picture.width)));
    }
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, picture as TexImageSource);
    return true;
  }

  private paint(sharp: number): Picture {
    const { g, at } = this.gl!, { gain, offset } = this.look;
    g.uniform3fv(at("gain"), gain);
    g.uniform3fv(at("offset"), offset);
    g.uniform1f(at("sharp"), sharp);
    g.drawArrays(g.TRIANGLES, 0, 3);
    return g.canvas as HTMLCanvasElement;
  }

  /** How much detail does this picture need to look like the photo? Of the voice's pictures it is asked when they come, before they are seen. The answer comes a moment later, by itself. */
  learn(picture: Picture, speaks: boolean): void {
    const now = performance.now(), sharp = speaks ? this.sharp.lips : this.sharp.rest;
    if (this.asked || !this.goal || (sharp.times >= FIRST && now < sharp.next) || picture.width !== picture.height || !this.load(picture)) return;
    const { g, at } = this.gl!, side = this.side, [l, t, w, h] = this.hair(), buffer = g.createBuffer();
    this.asked = true;
    sharp.next = now + EVERY_MS;
    g.uniform1i(at("tell"), 1);
    g.drawArrays(g.TRIANGLES, 0, 3);
    g.uniform1i(at("tell"), 0);
    g.bindBuffer(g.PIXEL_PACK_BUFFER, buffer);
    g.bufferData(g.PIXEL_PACK_BUFFER, 4 * w * h, g.STREAM_READ);
    g.readPixels(l, side - t - h, w, h, g.RGBA, g.UNSIGNED_BYTE, 0);
    g.bindBuffer(g.PIXEL_PACK_BUFFER, null);
    const done = g.fenceSync(g.SYNC_GPU_COMMANDS_COMPLETE, 0);
    g.flush();
    const look = () => {
      if (!this.gl || !done || g.isContextLost()) return;
      if (g.clientWaitSync(done, 0, 0) === g.TIMEOUT_EXPIRED) return void setTimeout(look, 8);
      const all = new Uint8Array(4 * w * h);
      g.bindBuffer(g.PIXEL_PACK_BUFFER, buffer);
      g.getBufferSubData(g.PIXEL_PACK_BUFFER, 0, all);
      g.bindBuffer(g.PIXEL_PACK_BUFFER, null);
      g.deleteBuffer(buffer);
      g.deleteSync(done);
      this.asked = false;
      if (side !== this.side) return;
      const light = new Float32Array(w * h), more = new Float32Array(w * h);
      for (let i = 0; i < light.length; i++) light[i] = all[4 * i], more[i] = (all[4 * i + 1] - 127.5) / 5;
      sharp.times++;
      sharp.needs = [...sharp.needs.slice(-8), sharpness(light, more, w, h, this.fine)];
      sharp.goal = [...sharp.needs].sort((a, b) => a - b)[sharp.needs.length >> 1];
      if (sharp.times <= FIRST) sharp.now = sharp.goal;
    };
    setTimeout(look, 4);
  }

  dispose(): void {
    this.gone = true;
    for (const one of [this.gl, this.bend]) one?.g.getExtension("WEBGL_lose_context")?.loseContext();
    this.gl = this.bend = null;
  }
}

export function texture(g: WebGL2RenderingContext): WebGLTexture {
  const t = g.createTexture();
  g.bindTexture(g.TEXTURE_2D, t);
  for (const [what, how] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, what, how);
  return t;
}

export interface Drawing { g: WebGL2RenderingContext; at: (name: string) => WebGLUniformLocation | null }
/** One program that fills a canvas. Null without WebGL 2: the pictures stay as they come. */
export function start(fragment: string): Drawing | null {
  const g = document.createElement("canvas").getContext("webgl2", { alpha: false, antialias: false, depth: false, powerPreference: "low-power" }), p = g?.createProgram();
  if (!g || !p) return null;
  for (const [kind, text] of [[g.VERTEX_SHADER, VERTEX], [g.FRAGMENT_SHADER, fragment]] as const) {
    const s = g.createShader(kind);
    if (!s) return null;
    g.shaderSource(s, text);
    g.compileShader(s);
    g.attachShader(p, s);
  }
  g.linkProgram(p);
  if (!g.getProgramParameter(p, g.LINK_STATUS)) return null;
  g.useProgram(p);
  g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer());
  g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
  const place = g.getAttribLocation(p, "at");
  g.enableVertexAttribArray(place);
  g.vertexAttribPointer(place, 2, g.FLOAT, false, 0, 0);
  texture(g);
  const known = new Map<string, WebGLUniformLocation | null>();
  return { g, at: (name) => (known.has(name) || known.set(name, g.getUniformLocation(p, name)), known.get(name) ?? null) };
}
