/** Draws a still portrait in the pose that alive.ts gives: with the private keys of its face (benchmark/liveportrait/face_keys.py), or, where they are missing, by warping it. */
import { CRISP, spread } from "../session/crisp.ts";
import type { AliveMap, Pose } from "./alive";

const VERTEX = `#version 300 es
in vec2 at; out vec2 uv;
void main() { uv = vec2(at.x * .5 + .5, .5 - at.y * .5); gl_Position = vec4(at, 0., 1.); }`;

const SPIN = `vec2 spin(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x + s * v.y, c * v.y - s * v.x); }`;

/* With keys. A key says for each point of the face where it comes from (flow) and which colour is missing after that (rest); so the sharpness is that of the portrait, and
   half a key is half the way. First the body, then the head, then the face on it, so that a blink in the middle of a nod sits where the eyes are. */
const KEYED = `#version 300 es
precision highp float; precision highp sampler2DArray;
in vec2 uv; out vec4 color;
uniform sampler2D photo, body; uniform vec2 size;
uniform sampler2DArray headFlow, headRest, faceFlow, faceRest, gazeFlow, gazeRest;
uniform vec4 headArea, faceArea, gazeArea, eye[2];
uniform vec2 headOn[8], faceOn[8], gazeOn[4]; uniform int headN, faceN, gazeN, lidsN; uniform float clean; // layer and share; the lids come first
uniform vec4 trunk;                                                 // middle, top, where the chest ends, where it stands still
uniform vec4 hand[2]; uniform vec2 wrist[2]; uniform vec3 hands[2];
uniform float breath, sway, lean, lids;
const float ZERO = 128. / 255., FULL = 255. / 0.5; // so is the rest kept: from white to black and back
${SPIN}
uniform vec2 spread;
${CRISP}
void main() {
  vec2 p = uv * size, q = p; vec3 rest = vec3(0.);
  for (int i = 0; i < 2; i++) {
    float w = 1. - smoothstep(.75, 1.35, length((p - hand[i].xy) / hand[i].zw));
    q += w * (spin(p - wrist[i], hands[i].x) - (p - wrist[i]) - hands[i].yz);
  }
  float w = texture(body, uv).r * (1. - smoothstep(trunk.z, trunk.w, p.y)), high = clamp((trunk.w - p.y) / (trunk.w - trunk.y), 0., 1.);
  q.y += breath * w;
  q.x -= (p.x - trunk.x) * breath * .0011 * w * smoothstep(trunk.y, trunk.z, p.y) + sway * w * high;
  q -= (p - vec2(trunk.x, trunk.w)) * lean * w * (.4 + .6 * high);
  vec2 a = (q - headArea.xy) / headArea.zw, head = vec2(0.);
  if (a == clamp(a, 0., 1.)) for (int i = 0; i < headN; i++) {
    head += headOn[i].y * textureLod(headFlow, vec3(a, headOn[i].x), 0.).xy;
    rest += headOn[i].y * (textureLod(headRest, vec3(a, headOn[i].x), 0.).rgb - ZERO) * FULL;
  }
  q += head;
  float open = 0.;                                                    // below a closed lid nobody sees where the eye looks
  for (int i = 0; i < 2; i++) open = max(open, 1. - smoothstep(.8, 1.4, length((q - eye[i].xy) / eye[i].zw)));
  open = 1. - open * smoothstep(.15, .7, lids);
  rest *= open;
  vec2 move = vec2(0.);
  a = (q - faceArea.xy) / faceArea.zw;
  if (a == clamp(a, 0., 1.)) for (int i = 0; i < faceN; i++) {
    float share = faceOn[i].y * (i < lidsN ? 1. : open);
    move += share * textureLod(faceFlow, vec3(a, faceOn[i].x), 0.).xy;
    rest += share * (textureLod(faceRest, vec3(a, faceOn[i].x), 0.).rgb - ZERO) * FULL;
  }
  a = (q - gazeArea.xy) / gazeArea.zw;
  if (a == clamp(a, 0., 1.)) for (int i = 0; i < gazeN; i++) {
    move += open * gazeOn[i].y * textureLod(gazeFlow, vec3(a, gazeOn[i].x), 0.).xy;
    rest += open * gazeOn[i].y * (textureLod(gazeRest, vec3(a, gazeOn[i].x), 0.).rgb - ZERO) * FULL;
  }
  q += move;
  a = (q - faceArea.xy) / faceArea.zw;
  if (a == clamp(a, 0., 1.)) rest += (textureLod(faceRest, vec3(a, clean), 0.).rgb - ZERO) * FULL; // the hard pixels at the outline of the face, taken away once
  color = vec4(crisp(photo, q / size, spread) + rest / 255., 1.);
}`;

// Without keys, for each point of the canvas: from where in the picture its colour comes. The moves are small and fade out softly, so the room behind him stays still.
const WARPED = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D photo; uniform vec2 size;
uniform vec4 head; uniform vec3 neck;            // middle and radii; pivot and chin
uniform vec2 eye[2]; uniform vec3 lid[14];       // left and right corner; seven times fold, lashes, closed
uniform vec2 outline[6]; uniform vec2 body;      // height and half width; middle and where it stands still
uniform vec4 hand[2]; uniform vec2 wrist[2];
uniform float breath, roll, blink; uniform vec2 shift, turn; uniform vec3 hands[2];
${SPIN}
vec3 lids(int i, float x) {                      // a smooth line through the seven places
  float t = clamp((x - eye[i].x) / (eye[i].y - eye[i].x), 0., 1.) * 6.; int k = min(int(t), 5), o = i * 7; t -= float(k);
  vec3 a = lid[o + max(k - 1, 0)], b = lid[o + k], c = lid[o + k + 1], d = lid[o + min(k + 2, 6)];
  return b + .5 * t * (c - a + t * (2. * a - 5. * b + 4. * c - d + t * (3. * (b - c) + d - a)));
}
uniform vec2 spread;
${CRISP}
void main() {
  vec2 p = uv * size, q = p;
  for (int i = 0; i < 2; i++) {
    float w = 1. - smoothstep(.75, 1.35, length((p - hand[i].xy) / hand[i].zw));
    q += w * (spin(p - wrist[i], hands[i].x) - (p - wrist[i]) - hands[i].yz);
  }
  float wide = outline[0].y;
  for (int i = 1; i < 6; i++) wide = mix(wide, outline[i].y, smoothstep(outline[i - 1].x, outline[i].x, p.y));
  float chest = outline[3].x;
  float w = (1. - smoothstep(wide, wide + 80., abs(p.x - body.x))) * (1. - smoothstep(chest, body.y, p.y));
  q.y += breath * w;
  q.x -= (p.x - body.x) * breath * .0011 * w * smoothstep(outline[1].x, chest, p.y);
  float r = length((q - head.xy) / head.zw), h = (1. - smoothstep(1., 1.6, r)) * (1. - smoothstep(neck.z, neck.y + 60., q.y));
  q += h * (spin(q - neck.xy, roll) - (q - neck.xy) - shift) - turn * sqrt(max(0., 1. - r * r)) * (1. - smoothstep(neck.z, neck.y + 60., q.y));
  vec4 skin = vec4(0.);
  for (int i = 0; i < 2; i++) {                  // the lashes come down as they are; only the skin between them and the fold is drawn out
    if (q.x < eye[i].x || q.x > eye[i].y) continue;
    vec3 l = lids(i, q.x); float edge = mix(l.y, l.z, blink), hair = min(2.8, l.y - l.x - .5);
    if (q.y <= l.x || q.y >= edge) continue;
    if (q.y > edge - hair) { q.y += l.y - edge; continue; }
    float part = (q.y - l.x) / (edge - hair - l.x);
    for (int j = -4; j <= 4; j++) {              // a few pixels of skin over a whole lid would be streaks: the neighbours are mixed in
      float x = clamp(q.x + float(j) * 1.7, eye[i].x, eye[i].y); vec3 n = lids(i, x);
      skin.rgb += texture(photo, vec2(x, mix(n.x, n.y - min(2.8, n.y - n.x - .5), part * .8)) / size).rgb / 9.;
    }
    skin.a = blink * smoothstep(0., .25, part);
    q.y = mix(l.x, l.y - hair, part);
  }
  color = vec4(mix(crisp(photo, q / size, spread), skin.rgb, skin.a), 1.);
}`;

function program(g: WebGL2RenderingContext, fragment: string): WebGLProgram | null {
  const p = g.createProgram();
  for (const [kind, text] of [[g.VERTEX_SHADER, VERTEX], [g.FRAGMENT_SHADER, fragment]] as const) {
    const s = g.createShader(kind);
    if (!s) return null;
    g.shaderSource(s, text);
    g.compileShader(s);
    g.attachShader(p, s);
  }
  g.linkProgram(p);
  if (g.getProgramParameter(p, g.LINK_STATUS)) return p;
  if (import.meta.env.DEV && !g.isContextLost()) console.warn("facePainter", g.getProgramInfoLog(p), ...(g.getAttachedShaders(p) ?? []).map((s) => g.getShaderInfoLog(s)));
  return null;
}

type Move = "down" | "up" | "left" | "right" | "tiltLeft" | "tiltRight" | "lids" | "glad" | "serious" | "brows" | "clean";
interface Part<Key> { area: [number, number, number, number]; flow: [number, number]; rest: [number, number]; keys: Key[] }
type Step = { move: Move; at: number };
type Look = { at: [number, number] };
type Name = "head" | "face" | "gaze";
export interface FaceKeys { size: [number, number]; eyes: [number, number, number, number][]; head: Part<Step>; face: Part<Step>; gaze: Part<Look>; body: [number, number]; blocks: Record<`${Name}Flow`, Uint16Array> & Record<`${Name}Rest` | "body", Uint8Array> }

/** The private file with the keys. Null: there is none here, or this browser cannot open it; then the picture is warped as before. */
export async function loadKeys(url: string): Promise<FaceKeys | null> {
  try {
    const answer = await fetch(url);
    if (!answer.ok || !answer.body || /text\/html/.test(answer.headers.get("content-type") ?? "")) return null;
    const file = await new Response(answer.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
    const long = new DataView(file).getUint32(0, true), info = JSON.parse(new TextDecoder().decode(new Uint8Array(file, 4, long))) as Omit<FaceKeys, "blocks">;
    let at = 4 + long;
    const take = (bytes: number) => ((at += bytes), at - bytes);
    const flow = ({ flow: [w, h], keys }: Part<unknown>) => new Uint16Array(file, take(w * h * keys.length * 4), w * h * keys.length * 2);
    const rest = ({ rest: [w, h], keys }: Part<unknown>) => new Uint8Array(file, take(w * h * keys.length * 3), w * h * keys.length * 3);
    return { ...info, blocks: { headFlow: flow(info.head), faceFlow: flow(info.face), gazeFlow: flow(info.gaze), headRest: rest(info.head), faceRest: rest(info.face), gazeRest: rest(info.gaze), body: new Uint8Array(file, take(info.body[0] * info.body[1]), info.body[0] * info.body[1]) } };
  } catch {
    return null;
  }
}

/** How much of each movement a pose has. A movement goes straight from key to key; a little against its direction is allowed (eyes a trace wider). */
export function shares(keys: Step[], much: Partial<Record<Move, number>>): [number, number][] {
  const out: [number, number][] = [];
  for (const move of new Set(keys.map((k) => k.move))) {
    const v = much[move] ?? 0, steps = keys.flatMap((k, layer) => (k.move === move ? [{ at: k.at, layer }] : []));
    if (Math.abs(v) < 0.002) continue;
    const i = steps.findIndex((s) => v <= s.at), next = steps[i < 0 ? steps.length - 1 : i], before = steps[(i < 0 ? steps.length : i) - 1];
    if (i < 0 || !before) out.push([next.layer, i < 0 ? 1 : v / next.at]);
    else {
      const u = (v - before.at) / (next.at - before.at);
      out.push([before.layer, 1 - u], [next.layer, u]);
    }
  }
  return out;
}

/** The eyes between the four nearest looks of the net. Its middle is the portrait and has no layer. */
export function looks(keys: Look[], x: number, y: number): [number, number][] {
  const out: [number, number][] = [], line = (i: 0 | 1, v: number): [number, number][] => {
    const at = [...new Set(keys.map((k) => k.at[i]))].sort((a, b) => a - b), k = Math.min(at.length - 2, Math.max(0, at.findIndex((a) => a > v) - 1)), n = v >= at[at.length - 1] ? at.length - 2 : k;
    const u = Math.min(1, Math.max(0, (v - at[n]) / (at[n + 1] - at[n])));
    return [[at[n], 1 - u], [at[n + 1], u]];
  };
  for (const [ay, wy] of line(1, y)) for (const [ax, wx] of line(0, x)) {
    const layer = keys.findIndex((k) => k.at[0] === ax && k.at[1] === ay);
    if (layer >= 0 && wx * wy > 0.002) out.push([layer, wx * wy]);
  }
  return out;
}

/** `fine`: so many points at most for one of the page. `draw`: false when the graphics card has no room for it; then the canvas holds nothing that may be seen. `free` gives the graphics card back; the canvas cannot be used again. */
export interface Painter { draw(pose: Pose, fine?: number): boolean; free(): void; keyed: boolean }

/** Null: it cannot run here (no WebGL 2, another picture than the measured one, nothing known about the face). */
export function createPainter(canvas: HTMLCanvasElement, map: AliveMap, image: HTMLImageElement, found: FaceKeys | null): Painter | null {
  const [wide, high] = map.size, keys = found && found.size[0] === wide && found.size[1] === high ? found : null;
  if (image.naturalWidth !== wide || image.naturalHeight !== high || !(keys || (map.head && map.eyes))) return null;
  const g = canvas.getContext("webgl2", { alpha: false, antialias: false, powerPreference: "low-power" });
  const p = g && program(g, keys ? KEYED : WARPED);
  if (!g || !p) return null;
  const u = (name: string) => g.getUniformLocation(p, name);
  g.useProgram(p);
  g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer());
  g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
  const at = g.getAttribLocation(p, "at");
  g.enableVertexAttribArray(at);
  g.vertexAttribPointer(at, 2, g.FLOAT, false, 0, 0);
  let unit = 0;
  const texture = (name: string, kind: number, smooth: number = g.LINEAR) => {
    g.activeTexture(g.TEXTURE0 + unit);
    g.bindTexture(kind, g.createTexture());
    g.texParameteri(kind, g.TEXTURE_MIN_FILTER, smooth);
    g.texParameteri(kind, g.TEXTURE_MAG_FILTER, g.LINEAR);
    g.texParameteri(kind, g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE);
    g.texParameteri(kind, g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE);
    g.uniform1i(u(name), unit++);
  };
  texture("photo", g.TEXTURE_2D);
  g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, image);
  g.uniform2f(u("size"), wide, high);
  const { body } = map, hands = map.hands ?? [];
  g.uniform4fv(u("hand"), [0, 1].flatMap((i) => (hands[i] ? [hands[i].x, hands[i].y, hands[i].rx, hands[i].ry] : [-9999, -9999, 1, 1])));
  g.uniform2fv(u("wrist"), [0, 1].flatMap((i) => hands[i]?.wrist ?? [0, 0]));
  const top = body.outline[0][0], chest = body.outline[Math.min(3, body.outline.length - 1)][0];

  if (keys) {
    g.pixelStorei(g.UNPACK_ALIGNMENT, 1);
    texture("body", g.TEXTURE_2D);
    g.texImage2D(g.TEXTURE_2D, 0, g.R8, keys.body[0], keys.body[1], 0, g.RED, g.UNSIGNED_BYTE, keys.blocks.body);
    for (const part of ["head", "face", "gaze"] as const) {
      const { flow, rest, keys: list, area } = keys[part];
      texture(`${part}Flow`, g.TEXTURE_2D_ARRAY);
      g.texImage3D(g.TEXTURE_2D_ARRAY, 0, g.RG16F, flow[0], flow[1], list.length, 0, g.RG, g.HALF_FLOAT, keys.blocks[`${part}Flow`]);
      texture(`${part}Rest`, g.TEXTURE_2D_ARRAY);
      g.texImage3D(g.TEXTURE_2D_ARRAY, 0, g.RGB8, rest[0], rest[1], list.length, 0, g.RGB, g.UNSIGNED_BYTE, keys.blocks[`${part}Rest`]);
      g.uniform4f(u(`${part}Area`), ...area);
    }
    g.uniform4fv(u("eye"), keys.eyes.flat());
    g.uniform1f(u("clean"), keys.face.keys.findIndex((k) => k.move === "clean"));
    g.uniform4f(u("trunk"), body.x, top, chest, body.still);
  } else {
    const head = map.head!, eyes = map.eyes!;
    g.uniform4f(u("head"), head.x, head.y, head.rx, head.ry);
    g.uniform3f(u("neck"), ...head.pivot, head.chin);
    g.uniform2fv(u("eye"), eyes.flatMap((e) => [e.left, e.right]));
    g.uniform3fv(u("lid"), eyes.flatMap((e) => e.lines.flat()));
    g.uniform2fv(u("outline"), body.outline.flat());
    g.uniform2f(u("body"), body.x, body.still);
  }
  // A picture that did not fit into the memory of the card is black or empty: better the photo. Asked only here and at a new size, for the question waits for the card.
  const fits = () => !g.isContextLost() && g.getError() === g.NO_ERROR, free = () => g.getExtension("WEBGL_lose_context")?.loseContext();
  if (!fits()) return free(), null;
  const to = Object.fromEntries(["breath", "sway", "lean", "lids", "headOn", "faceOn", "gazeOn", "headN", "faceN", "gazeN", "lidsN", "hands", "roll", "blink", "shift", "turn"].map((n) => [n, u(n)]));
  const layers = (part: Name, list: [number, number][]) => {
    if (list.length) g.uniform2fv(to[`${part}On`], list.flat());
    g.uniform1i(to[`${part}N`], list.length);
  };
  const scale = wide / 1536; // the lengths of a pose are those of a picture so wide
  return {
    keyed: !!keys,
    free,
    draw(x, fine = 2) {
      let fresh = false;
      const w = Math.round(canvas.clientWidth * Math.min(fine, devicePixelRatio)) || canvas.width, h = Math.round((w * high) / wide);
      if (canvas.width !== w || canvas.height !== h) {
        fresh = true;
        canvas.width = w;
        canvas.height = h;
        // more points on the screen than in the photo: made larger once, as well as the page itself does it
        const large = Object.assign(document.createElement("canvas"), { width: w, height: h }), to = w > wide ? large.getContext("2d") : null;
        if (to) to.imageSmoothingQuality = "high";
        to?.drawImage(image, 0, 0, w, h);
        g.activeTexture(g.TEXTURE0); // the first one: the photo
        g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, to ? large : image);
        g.uniform2fv(u("spread"), spread(w, wide).concat(spread(h, high)));
      }
      g.viewport(0, 0, w, h);
      g.uniform1f(to.breath, 3.6 * scale * x.breath);
      g.uniform3fv(to.hands, x.hands.flatMap((m) => [m.roll, m.x, m.y]));
      if (keys) {
        g.uniform1f(to.sway, scale * x.sway);
        g.uniform1f(to.lean, 0.007 * x.lean);
        g.uniform1f(to.lids, x.lids);
        const side = (v: number, plus: Move, minus: Move) => ({ [v >= 0 ? plus : minus]: Math.abs(v) }), lids = shares(keys.face.keys, { lids: x.lids });
        layers("head", shares(keys.head.keys, { ...side(x.down, "down", "up"), ...side(x.turn, "left", "right"), ...side(x.tilt, "tiltRight", "tiltLeft") }));
        layers("face", [...lids, ...shares(keys.face.keys, { glad: x.glad, serious: x.serious, brows: x.brows - 0.6 * (x.lower ?? 0) })]);
        layers("gaze", looks(keys.gaze.keys, x.lookX, x.lookY));
        g.uniform1i(to.lidsN, lids.length);
      } else {
        const small = (v: number, most: number) => most * Math.tanh(v / most); // a warped photo bears only little
        g.uniform1f(to.roll, small(x.tilt, 0.8) * (Math.PI / 180));
        g.uniform1f(to.blink, x.lids);
        g.uniform2f(to.shift, small(x.sway, 3), 0);
        g.uniform2f(to.turn, small(-x.turn * 1.6, 4.5), small(x.down * 1.2, 5.5));
      }
      g.drawArrays(g.TRIANGLES, 0, 3);
      return !fresh || fits();
    },
  };
}
