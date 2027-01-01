/** Cuts the teacher out of a clip (colour above, mask below) on the graphics chip. Read back picture by picture, as the processor has to do it, it took half of one processor core: on a weak classroom PC he then moved 8 times a second instead of 56 (docs/school/papers/CLASSROOM-PC.md). */
const CORNERS = "attribute vec2 p; varying vec2 u; void main() { u = p; gl_Position = vec4(p.x * 2. - 1., 1. - p.y * 2., 0., 1.); }";
/** `edge`: half a row of the video, so that the last row of the colour never takes from the mask. */
const CUTTING = `precision highp float; varying vec2 u; uniform sampler2D film; uniform float edge;
void main() { float y = clamp(u.y * .5, edge, .5 - edge), a = texture2D(film, vec2(u.x, y + .5)).r; gl_FragColor = vec4(texture2D(film, vec2(u.x, y)).rgb * a, a); }`;

type Chip = { g: WebGLRenderingContext; edge: WebGLUniformLocation | null };
let chip: Chip | null | undefined;

/** One for all clips: a browser gives a page only a few of them. Null: no graphics chip, or only a made-up one, which is slower than the old way. */
function start(): Chip | null {
  const g = typeof document === "undefined" ? null : document.createElement("canvas").getContext("webgl", { failIfMajorPerformanceCaveat: true });
  if (!g) return null;
  const made = g.createProgram()!;
  for (const [kind, text] of [[g.VERTEX_SHADER, CORNERS], [g.FRAGMENT_SHADER, CUTTING]] as const) {
    const part = g.createShader(kind)!;
    g.shaderSource(part, text);
    g.compileShader(part);
    g.attachShader(made, part);
  }
  g.linkProgram(made);
  if (!g.getProgramParameter(made, g.LINK_STATUS)) return null;
  g.useProgram(made);
  g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer());
  g.bufferData(g.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), g.STATIC_DRAW);
  const at = g.getAttribLocation(made, "p");
  g.enableVertexAttribArray(at);
  g.vertexAttribPointer(at, 2, g.FLOAT, false, 0, 0);
  g.bindTexture(g.TEXTURE_2D, g.createTexture());
  for (const side of [g.TEXTURE_WRAP_S, g.TEXTURE_WRAP_T]) g.texParameteri(g.TEXTURE_2D, side, g.CLAMP_TO_EDGE);
  for (const size of [g.TEXTURE_MIN_FILTER, g.TEXTURE_MAG_FILTER]) g.texParameteri(g.TEXTURE_2D, size, g.LINEAR);
  return { g, edge: g.getUniformLocation(made, "edge") };
}

/** Is there a graphics chip for it? */
export const byChip = () => (chip = chip === undefined ? start() : chip?.g.isContextLost() ? null : chip) !== null;

/** The picture that the video shows now, cut out, on `to`. False: the processor has to do it. */
export function cutOut(video: HTMLVideoElement, to: CanvasRenderingContext2D): boolean {
  if (!byChip()) return false;
  const { g, edge } = chip!, { width, height } = to.canvas;
  if (g.canvas.width !== width || g.canvas.height !== height) Object.assign(g.canvas, { width, height });
  g.viewport(0, 0, width, height);
  g.uniform1f(edge, 0.5 / video.videoHeight);
  g.texImage2D(g.TEXTURE_2D, 0, g.RGB, g.RGB, g.UNSIGNED_BYTE, video);
  g.drawArrays(g.TRIANGLE_STRIP, 0, 4);
  to.clearRect(0, 0, width, height);
  to.drawImage(g.canvas, 0, 0);
  return true;
}
