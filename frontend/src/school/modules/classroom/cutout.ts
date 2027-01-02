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

/** The same by the processor, where there is no graphics chip: every picture is read back twice. */
function slowly(video: HTMLVideoElement, to: CanvasRenderingContext2D) {
  const { width, height } = to.canvas, wide = video.videoWidth, half = video.videoHeight / 2;
  to.drawImage(video, 0, half, wide, half, 0, 0, width, height);
  const mask = to.getImageData(0, 0, width, height).data;
  to.drawImage(video, 0, 0, wide, half, 0, 0, width, height);
  const colour = to.getImageData(0, 0, width, height);
  for (let i = 3; i < colour.data.length; i += 4) colour.data[i] = mask[i - 3];
  to.putImageData(colour, 0, 0);
}

/** For a clip that stands on a page by itself: the picture that the video shows now, cut out, on this canvas, `side` wide (without it as wide as the film). False: there is no picture yet. */
export function drawCut(video: HTMLVideoElement, on: HTMLCanvasElement | null, side = video.videoWidth): boolean {
  const to = video.readyState >= 2 && video.videoWidth ? on?.getContext("2d", { willReadFrequently: !byChip() }) : null;
  if (!on || !to) return false;
  const high = Math.round((side * video.videoHeight) / 2 / video.videoWidth);
  if (on.width !== side || on.height !== high) Object.assign(on, { width: side, height: high });
  if (!cutOut(video, to)) slowly(video, to);
  return true;
}

/** Calls `draw` once for each new picture of a film, and never for the same one again. What it gives back ends it. */
export function eachPicture(video: HTMLVideoElement, draw: () => void): () => void {
  const tells: boolean = "requestVideoFrameCallback" in video;
  let id = 0, shown = -1;
  const next = () => void (id = tells ? video.requestVideoFrameCallback(now) : requestAnimationFrame(now));
  const now = () => {
    if (tells || video.currentTime !== shown) ((shown = video.currentTime), draw());
    next();
  };
  next();
  for (const what of ["loadeddata", "seeked"]) video.addEventListener(what, draw); // the first one stands there before it plays
  return () => {
    if (tells) video.cancelVideoFrameCallback(id);
    else cancelAnimationFrame(id);
    for (const what of ["loadeddata", "seeked"]) video.removeEventListener(what, draw);
  };
}

let clips = 0;
/** Each clip on a page says that it is there. What comes back says that it goes: its canvas is emptied, and with the last one the graphics chip is given back. Whoever still needs the chip (the class) simply gets it anew. */
export function here(on: HTMLCanvasElement | null): () => void {
  clips++;
  return () => {
    if (on && !on.isConnected) Object.assign(on, { width: 0, height: 0 });
    if (--clips || !chip) return;
    chip.g.getExtension("WEBGL_lose_context")?.loseContext();
    chip = undefined;
  };
}
