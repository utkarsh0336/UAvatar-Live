/**
 * Cuts one picture of the teacher out and moves his writing hand, on the graphics card of the device: his body stays where it is, the hand makes the strokes.
 * Pixel by pixel in JavaScript this would block the page; a shader does both at once. Without WebGL 2 nothing breaks: then the whole teacher follows the pen.
 */
import type { Point } from "../board/strokes.ts";

/** The hand: where its stylus touches the board before it is moved, and how far it is moved. Pixels of the stage. */
export interface Arm {
  at: Point;
  by: Point;
}
/** The middle of the hand lies so far from the tip of the stylus (from behind, writing on the board at his right). */
const HAND: Point = [45, 45];
/** Up to so far from there everything moves as one piece: hand, stylus and wrist. From so far on nothing moves; in between the arm gives way softly. */
const FIRM = 120, STILL = 340;
/** A hand that goes to the right leaves the frame of its picture: there the sheet is wider by so much, so that nothing of it is cut off. */
const MORE = 200;

const VERTEX = `#version 300 es
in vec2 corner; out vec2 at;
void main() { at = corner; gl_Position = vec4(corner.x * 2. - 1., 1. - corner.y * 2., 0., 1.); }`;
const FRAGMENT = `#version 300 es
precision highp float;
uniform sampler2D film; uniform bool halves; uniform vec2 size, sheet, hand, by; uniform vec2 reach; uniform float edge;
in vec2 at; out vec4 colour;
void main() {
  vec2 p = at * sheet;
  vec2 from = (p - by * (1. - smoothstep(reach.x, reach.y, distance(p, hand + by)))) / size;
  if (from.x < 0. || from.y < 0. || from.x > 1. || from.y > 1.) { colour = vec4(0.); return; }
  if (!halves) { colour = texture(film, from); return; }
  float y = clamp(from.y * .5, edge, .5 - edge); // colour above, mask below: nothing of one comes into the other
  float mask = texture(film, vec2(from.x, y + .5)).r;
  colour = vec4(texture(film, vec2(from.x, y)).rgb * mask, mask);
}`;

/** The one drawing board on the graphics card: a page may have only a few of them. */
class Card {
  canvas = document.createElement("canvas");
  gl: WebGL2RenderingContext | null;
  private places: Record<string, WebGLUniformLocation | null> = {};
  constructor() {
    const gl = (this.gl = this.canvas.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: false, depth: false }));
    if (!gl) return;
    const program = gl.createProgram()!;
    for (const [kind, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]] as const) {
      const shader = gl.createShader(kind)!;
      gl.shaderSource(shader, text);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      this.gl = null;
      return;
    }
    gl.useProgram(program);
    for (const name of ["halves", "size", "sheet", "hand", "by", "reach", "edge"]) this.places[name] = gl.getUniformLocation(program, name);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    const corner = gl.getAttribLocation(program, "corner");
    gl.enableVertexAttribArray(corner);
    gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0);
  }
  draw(ctx: CanvasRenderingContext2D, halves: boolean, high: number, x: number, y: number, w: number, h: number, arm?: Arm) {
    const gl = this.gl!, c = this.canvas, more = arm && arm.by[0] > 0 ? MORE : 0, [wide, tall] = [Math.ceil(w + more), Math.ceil(h)], u = this.places;
    if (c.width < wide || c.height < tall) Object.assign(c, { width: Math.max(c.width, wide), height: Math.max(c.height, tall) });
    gl.viewport(0, c.height - tall, wide, tall);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1i(u.halves, halves ? 1 : 0);
    gl.uniform1f(u.edge, 0.5 / high);
    gl.uniform2f(u.size, w, h);
    gl.uniform2f(u.sheet, w + more, h);
    gl.uniform2f(u.reach, FIRM, STILL);
    gl.uniform2f(u.hand, arm ? arm.at[0] - x + HAND[0] : 0, arm ? arm.at[1] - y + HAND[1] : 0);
    gl.uniform2f(u.by, arm?.by[0] ?? 0, arm?.by[1] ?? 0);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    ctx.drawImage(c, 0, 0, wide, tall, x, y, wide, tall);
  }
}
let card: Card | null = null;

/** One picture on the graphics card: a cut-out with its own transparency, or a picture of a clip (`halves`: colour above, mask below). */
export class Print {
  private texture: WebGLTexture | null = null;
  private high = 1;
  private readonly halves: boolean;
  constructor(halves: boolean) {
    this.halves = halves;
  }
  /** Takes a new picture. false: this device cannot do it. */
  take(source: HTMLVideoElement | HTMLImageElement, high: number): boolean {
    const gl = (card ??= new Card()).gl;
    if (!gl || gl.isContextLost()) return false;
    const fresh = !this.texture;
    gl.bindTexture(gl.TEXTURE_2D, (this.texture ??= gl.createTexture()));
    if (fresh) for (const [name, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, name, value);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, !this.halves);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
    this.high = high;
    return true;
  }
  /** Draws it into the frame x, y, w, h of the stage. false: this device cannot do it. */
  draw(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, arm?: Arm): boolean {
    const gl = card?.gl;
    if (!gl || !this.texture || gl.isContextLost()) return false;
    gl.bindTexture(gl.TEXTURE_2D, this.texture);
    card!.draw(ctx, this.halves, this.high, x, y, w, h, arm);
    return true;
  }
  dispose() {
    if (this.texture) card?.gl?.deleteTexture(this.texture);
    this.texture = null;
  }
}
