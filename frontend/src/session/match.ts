/**
 * The live face lies over a part of the still photo. The model and the line change it a little: the colours, the light, the fine detail. Here it is brought back to the photo:
 * what stands still around the head (wall, jacket) shows how much is missing, and only that much, within narrow limits, is given back to the whole picture.
 * The numbers come first (tested), then the drawing.
 */
import { FLOW, flow } from "./bend.ts";

export interface Look {
  /** Red, green, blue: value * gain + offset, of 255. */
  gain: number[];
  offset: number[];
  /** So much of the fine detail is added once more. */
  sharp: number;
}
export const PLAIN: Look = { gain: [1, 1, 1], offset: [0, 0, 0], sharp: 0 };
export const MOST = { gain: 0.14, offset: 14, sharp: 1.6 };

const N = 64;          // the colours are compared on so small a picture,
const FACE = 256;      // the detail on a piece of the face in its full size, beginning here (of 512):
const FACE_AT = [128, 96];
const SIZE = 512;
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

/** How much fine detail a square picture (RGBA) has, and how much of it is more than noise. */
export function detail(rgba: ArrayLike<number>, size: number): { all: number; clear: number } {
  const y = new Float32Array(size * size), h = new Float32Array(size * size);
  for (let i = 0; i < y.length; i++) y[i] = 0.299 * rgba[4 * i] + 0.587 * rgba[4 * i + 1] + 0.114 * rgba[4 * i + 2];
  for (let i = 2; i < y.length - 2; i++) h[i] = (6 * y[i] + 4 * (y[i - 1] + y[i + 1]) + y[i - 2] + y[i + 2]) / 16;
  let all = 0, clear = 0, n = 0;
  for (let r = 2; r < size - 2; r++) for (let i = r * size + 2; i < (r + 1) * size - 2; i++) {
    const d = Math.abs(y[i] - (6 * h[i] + 4 * (h[i - size] + h[i + size]) + h[i - 2 * size] + h[i + 2 * size]) / 16);
    all += d;
    clear += Math.max(0, d - CORE);
    n++;
  }
  return { all: all / n, clear: clear / n };
}

/** How much of its own detail the live picture needs once more to look as sharp as the photo. Never less than it has. */
export const sharpness = (live: { all: number; clear: number }, photo: { all: number }): number => Math.min(MOST.sharp, Math.max(0, (photo.all - live.all) / Math.max(0.05, live.clear)));

/** Slowly, so that nobody sees it: `much` 0 to 1 of the way. */
export function toward(from: Look, to: Look, much: number): Look {
  const go = (a: number, b: number) => a + (b - a) * much;
  return { gain: from.gain.map((x, c) => go(x, to.gain[c])), offset: from.offset.map((x, c) => go(x, to.offset[c])), sharp: go(from.sharp, to.sharp) };
}

// Between two pictures (bend.ts): each goes its part of the way, so that there is one outline at every moment. The colours change over quickly in the middle of the way: open eyes and closed lids are not seen together for long.
const BEND = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D picture, photo, way; uniform float much; // 0 the photo, 1 the picture
void main() {
  vec2 w = texture(way, uv).xy;
  color = vec4(mix(texture(photo, uv - much * w).rgb, texture(picture, uv + (1. - much) * w).rgb, smoothstep(.3, .7, much)), 1.);
}`;
const VERTEX = `#version 300 es
in vec2 at; out vec2 uv;
void main() { uv = vec2(at.x * .5 + .5, .5 - at.y * .5); gl_Position = vec4(at, 0., 1.); }`;
// The blur is the one of detail(): 1 4 6 4 1, with nine looks between the points. Only the light is sharpened: no coloured edges.
const FRAGMENT = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D picture; uniform vec2 size; uniform vec3 gain, offset; uniform float sharp;
void main() {
  vec3 c = texture(picture, uv).rgb, soft = vec3(0.);
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++)
    soft += texture(picture, uv + 1.2 * vec2(x, y) / size).rgb * (x == 0 ? .375 : .3125) * (y == 0 ? .375 : .3125);
  float d = dot(c - soft, vec3(.299, .587, .114));
  d = clamp(sign(d) * max(abs(d) - ${CORE} / 255., 0.) * sharp, -.09, .09);
  color = vec4((c + d) * gain + offset / 255., 1.);
}`;

type Picture = CanvasImageSource & { width: number; height: number };
const EVERY_MS = 2000;  // it is measured so often,
const FIRST = 5;        // the first times with every picture: before they are seen
const SLOW_MS = 2500;

export class Match {
  look = PLAIN;
  private goal: Look = PLAIN;
  private photo: { colours: Uint8ClampedArray; detail: { all: number; clear: number } } | null = null;
  private times = 0;
  private next = 0;
  private before = 0;
  private readonly board = document.createElement("canvas");
  private gl: Drawing | null | undefined;
  private bend: Drawing | null = null;

  /** `part`: the square of the photo that the live picture shows, as parts of its width, height and width. `bends`: his picture may be bent (between), never that of a real person. */
  constructor(url: string, part: { x: number; y: number; width: number } = { x: 0, y: 0, width: 1 }, bends = false) {
    this.board.width = this.board.height = SIZE;
    const image = new Image();
    image.src = url;
    image.decode().then(() => { // unpacked beside the page: else the first look at it stops everything for a third of a second
      const w = image.naturalWidth, side = part.width * w;
      this.photo = this.see(image, part.x * w, part.y * image.naturalHeight, side);
      if (bends) this.prepare(image, part.x * w, part.y * image.naturalHeight, side);
    }, () => undefined);
  }

  private see(from: CanvasImageSource, x: number, y: number, side: number): Match["photo"] {
    const g = this.board.getContext("2d", { willReadFrequently: true });
    if (!g) return null;
    g.imageSmoothingQuality = "high";
    g.drawImage(from, x, y, side, side, 0, 0, SIZE, SIZE);
    const face = detail(g.getImageData(FACE_AT[0], FACE_AT[1], FACE, FACE).data, FACE);
    return { colours: this.tiny(g, from, x, y, side), detail: face };
  }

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
    return colours(live, this.photo.colours) && headAway(live, this.photo.colours);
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

  /** Everything for between(), before it is needed: the first use of a new program stops the page for a moment. */
  private prepare(image: CanvasImageSource, x: number, y: number, side: number): void {
    const bend = (this.bend = start(BEND));
    if (!bend) return;
    const { g, at } = bend, el = g.canvas as HTMLCanvasElement, still = Object.assign(document.createElement("canvas"), { width: SIZE, height: SIZE }), to = still.getContext("2d");
    if (!to) return void (this.bend = null);
    to.imageSmoothingQuality = "high";
    to.drawImage(image, x, y, side, side, 0, 0, SIZE, SIZE);
    this.still = this.light(still, 0, 0, SIZE);
    el.width = el.height = SIZE;
    g.viewport(0, 0, SIZE, SIZE);
    ["picture", "photo", "way"].forEach((name, unit) => {
      g.activeTexture(g.TEXTURE0 + unit);
      if (unit) g.bindTexture(g.TEXTURE_2D, texture(g));
      g.uniform1i(at(name), unit);
    });
    g.activeTexture(g.TEXTURE1);
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, still);
    this.between(still, new Float32Array(2 * FLOW * FLOW), 1);
  }
  private still: Float32Array | null = null;

  /** His picture can be bent: then no change needs a blink. */
  get bends(): boolean {
    return !!this.bend && !this.bend.g.isContextLost();
  }

  /** The way from the photo to this picture, for between(). Null: it is no picture of the photo, or he may not be bent. */
  way(picture: Picture): Float32Array | null {
    return this.still && this.bends && this.away(picture) ? flow(this.light(picture, 0, 0, picture.width), this.still) : null;
  }

  /** `much` 0: the photo, 1: the picture, and between them one face on its way. */
  between(picture: Picture, way: Float32Array, much: number): Picture {
    if (!this.bend || !this.bends) return picture;
    const { g, at } = this.bend;
    g.activeTexture(g.TEXTURE2);
    g.texImage2D(g.TEXTURE_2D, 0, g.RG16F, FLOW, FLOW, 0, g.RG, g.FLOAT, way.map((v) => v / FLOW));
    g.activeTexture(g.TEXTURE0);
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, picture as TexImageSource);
    g.uniform1f(at("much"), much);
    g.drawArrays(g.TRIANGLES, 0, 3);
    return g.canvas as HTMLCanvasElement;
  }

  /** The picture as it is to be drawn. `look`: compare it with the photo, if it is time. That may wait for the graphics card, so not while he speaks. */
  dress(picture: Picture, look = false): Picture {
    const now = performance.now();
    if (look && this.photo && picture.width === picture.height && (this.times < FIRST || now >= this.next)) {
      this.next = now + EVERY_MS;
      const live = this.see(picture, 0, 0, picture.width), c = live && colours(live.colours, this.photo.colours);
      this.goal = c ? { ...c, sharp: sharpness(live.detail, this.photo.detail) } : PLAIN;
      if (this.times++ < FIRST) this.look = this.goal;
    }
    this.look = toward(this.look, this.goal, 1 - Math.exp((this.before - now) / SLOW_MS));
    this.before = now;
    return this.goal === PLAIN && this.look.sharp < 0.02 ? picture : this.paint(picture);
  }

  private paint(picture: Picture): Picture {
    if (this.gl === undefined) this.gl = start(FRAGMENT);
    const gl = this.gl;
    if (!gl || gl.g.isContextLost()) return picture;
    const { g, at } = gl, el = g.canvas as HTMLCanvasElement, { gain, offset, sharp } = this.look;
    if (el.width !== picture.width || el.height !== picture.height) {
      el.width = picture.width;
      el.height = picture.height;
      g.viewport(0, 0, el.width, el.height);
    }
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, picture as TexImageSource);
    g.uniform2f(at("size"), el.width, el.height);
    g.uniform3fv(at("gain"), gain);
    g.uniform3fv(at("offset"), offset);
    g.uniform1f(at("sharp"), sharp);
    g.drawArrays(g.TRIANGLES, 0, 3);
    return el;
  }

  dispose(): void {
    for (const one of [this.gl, this.bend]) one?.g.getExtension("WEBGL_lose_context")?.loseContext();
    this.gl = this.bend = null;
  }
}

function texture(g: WebGL2RenderingContext): WebGLTexture {
  const t = g.createTexture();
  g.bindTexture(g.TEXTURE_2D, t);
  for (const [what, how] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, what, how);
  return t;
}

interface Drawing { g: WebGL2RenderingContext; at: (name: string) => WebGLUniformLocation | null }
/** One program that fills a canvas. Null without WebGL 2: the pictures stay as they come. */
function start(fragment: string): Drawing | null {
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
