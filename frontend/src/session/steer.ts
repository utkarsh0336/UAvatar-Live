import { Life, type Pose } from "../visit/alive.ts";
import type { Cue } from "./cues.ts";
import { start, type Drawing } from "./match.ts";

/**
 * The listening picture that the face server sends, moved a little: brows, lids, corners of the mouth and a trace of the head, at the moment at which the caller is heard. For a page without
 * an own resting picture (visit/alive.ts): there the next clip of the server would come a second too late. It is one face, bent, never two laid over each other; the ways are so short
 * (at most about a hundredth of the width) that skin and hair bear them. What is asked for is decided by the same Life as for the page's own picture.
 * It needs to know where the face is: `points` of the clips (index.json on the face server). For a real person they are written there only after that person's and the owner's yes.
 */
export interface Points {
  eyes: [number, number][];  // the middles, as parts of the square
  brows: [number, number][];
  mouth: [number, number][]; // its corners
  head: [number, number, number, number]; // middle and half sizes, hair included
  neck: [number, number];    // here it turns
}

export function readPoints(raw: unknown): Points | null {
  const p = raw as Partial<Points> | null, pair = (x: unknown, n: number) => Array.isArray(x) && x.length === n && x.every((v) => typeof v === "number" && v >= 0 && v <= 1);
  if (typeof p !== "object" || !p) return null;
  for (const name of ["eyes", "brows", "mouth"] as const) if (!Array.isArray(p[name]) || p[name]!.length !== 2 || !p[name]!.every((x) => pair(x, 2)) || p[name]![0][0] >= p[name]![1][0]) return null;
  return pair(p.head, 4) && pair(p.neck, 2) && p.head![2] > 0.05 && p.head![3] > 0.05 ? { eyes: p.eyes!, brows: p.brows!, mouth: p.mouth!, head: p.head!, neck: p.neck! } : null;
}

/** The ways at a full movement, as parts of the width of the square. */
export const WAYS = { browUp: 0.019, browDown: 0.009, browIn: 0.006, lid: 0.012, smileUp: 0.012, smileOut: 0.009, sad: 0.005, turn: 0.0028, down: 0.0026, most: 0.011 };

export interface Bent { browsUp: number; browsDown: number; lid: number; glad: number; serious: number; x: number; y: number; roll: number }
const small = (v: number, most: number) => most * Math.tanh(v / most);
/** What of a pose a sent picture can bear. `calm`: less motion is wished, so the head stays where it is. */
export function bent(p: Pose, calm: boolean): Bent {
  return {
    browsUp: p.brows, browsDown: p.lower ?? 0, lid: Math.min(0.3, p.lids) / 0.3, glad: p.glad, serious: p.serious,
    x: calm ? 0 : small(-p.turn * WAYS.turn, WAYS.most), y: calm ? 0 : small(p.down * WAYS.down, WAYS.most), roll: calm ? 0 : small(p.tilt, 1.6) * (Math.PI / 180),
  };
}
const size = (b: Bent) => Math.max(b.browsUp, b.browsDown, b.lid, b.glad, b.serious, (Math.abs(b.x) + Math.abs(b.y)) / WAYS.most, Math.abs(b.roll) * 40);

const FRAGMENT = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D picture;
uniform vec2 eye[2], brow[2], corner[2], neck; uniform vec4 head;
uniform float up, low, lid, glad, sad, roll; uniform vec2 shift;
float hill(vec2 p, vec2 wide) { p /= wide; return exp(-dot(p, p)); }
// Where does this place of the face come from? First the small ways of its parts, then the head as a whole, which fades out before the picture ends.
vec2 from(vec2 q) {
  float on = 1. - smoothstep(.72, 1.38, length((q - head.xy) / head.zw));
  vec2 r = q - neck;
  q -= on * (shift + roll * vec2(-r.y, r.x));
  vec2 way = vec2(0.);
  float eyes = eye[1].x - eye[0].x;
  for (int i = 0; i < 2; i++) {
    float side = i == 0 ? -1. : 1.;
    float b = hill(q - brow[i], vec2(.42, .17) * eyes);
    way.y += b * (low * ${WAYS.browDown} - up * ${WAYS.browUp});
    way.x -= side * b * low * ${WAYS.browIn};
    way.y += hill(q - eye[i] + vec2(0., .07 * eyes), vec2(.3, .075) * eyes) * lid * ${WAYS.lid};
    float c = hill(q - corner[i], vec2(.26, .24) * eyes);
    way += c * (glad * vec2(side * ${WAYS.smileOut}, -${WAYS.smileUp}) + vec2(0., sad * ${WAYS.sad}));
  }
  return q - way;
}
void main() { color = vec4(texture(picture, from(uv)).rgb, 1.); }`;

export class Steer {
  private readonly points: Points;
  private readonly calm: boolean;
  private readonly life = new Life(Math.random, true);
  private gl: Drawing | null | undefined;
  private now: Bent | null = null;
  private last = -1;

  constructor(points: Points, calm: boolean) {
    this.points = points;
    this.calm = calm;
    this.life.take({ type: "reacts" });
    this.life.take({ type: "listens" });
  }
  take(cue: Cue): void {
    this.life.take(cue);
    this.last = -1;
  }
  shown(): string[] {
    return this.life.shown();
  }
  /** Something of it is seen, or will be: the next picture of the screen is another one. */
  get moves(): boolean {
    return this.last < 0 || (!!this.now && size(this.now) > 0.01) || this.life.busy;
  }
  step(t: number, speaks: boolean): Bent {
    this.last = t;
    return (this.now = bent(this.life.step(t, { speaking: speaks, covered: false, state: speaks ? "speaking" : "listening" }), this.calm));
  }
  /** The picture, bent for this moment; the same picture where nothing is to be seen or it cannot be done. */
  paint(picture: CanvasImageSource & { width: number; height: number }, t: number, speaks: boolean): CanvasImageSource & { width: number; height: number } {
    const b = this.step(t, speaks);
    if (size(b) < 0.004 || picture.width !== picture.height) return picture;
    this.prepare();
    if (!this.gl || this.gl.g.isContextLost()) return picture;
    const { g, at } = this.gl;
    if (g.canvas.width !== picture.width) {
      g.canvas.width = g.canvas.height = picture.width;
      g.viewport(0, 0, picture.width, picture.width);
    }
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, picture as TexImageSource);
    for (const [name, v] of [["up", b.browsUp], ["low", b.browsDown], ["lid", b.lid], ["glad", b.glad], ["sad", b.serious], ["roll", b.roll]] as const) g.uniform1f(at(name), v);
    g.uniform2f(at("shift"), b.x, b.y);
    g.drawArrays(g.TRIANGLES, 0, 3);
    return g.canvas as HTMLCanvasElement;
  }
  /** Before it is needed: the first use of a program stops the page for a moment. */
  prepare(): void {
    if (this.gl !== undefined) return;
    this.gl = start(FRAGMENT);
    if (!this.gl) return;
    const { g, at } = this.gl, { eyes, brows, mouth, head, neck } = this.points;
    g.uniform2fv(at("eye"), eyes.flat());
    g.uniform2fv(at("brow"), brows.flat());
    g.uniform2fv(at("corner"), mouth.flat());
    g.uniform4fv(at("head"), head);
    g.uniform2fv(at("neck"), neck);
    g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, 1, 1, 0, g.RGBA, g.UNSIGNED_BYTE, new Uint8Array(4));
    g.drawArrays(g.TRIANGLES, 0, 3);
  }
  free(): void {
    this.gl?.g.getExtension("WEBGL_lose_context")?.loseContext();
    this.gl = null;
  }
}
