import { useEffect, useRef, useState } from "react";
import type { Cues } from "../session/cues";
import type { CallState } from "../session/types";
import { Life, type AliveMap, type Now } from "./alive";

const VERTEX = `#version 300 es
in vec2 at; out vec2 uv;
void main() { uv = vec2(at.x * .5 + .5, .5 - at.y * .5); gl_Position = vec4(at, 0., 1.); }`;

// For each point of the canvas: from where in the picture its colour comes. The moves are small and fade out softly, so the room behind him stays still.
const FRAGMENT = `#version 300 es
precision highp float;
in vec2 uv; out vec4 color;
uniform sampler2D photo; uniform vec2 size;
uniform vec4 head; uniform vec3 neck;            // middle and radii; pivot and chin
uniform vec2 eye[2]; uniform vec3 lid[14];       // left and right corner; seven times fold, lashes, closed
uniform vec2 outline[6]; uniform vec2 body;      // height and half width; middle and where it stands still
uniform vec4 hand[2]; uniform vec2 wrist[2];
uniform float breath, roll, blink; uniform vec2 shift, turn; uniform vec3 hands[2];
vec2 spin(vec2 v, float a) { float c = cos(a), s = sin(a); return vec2(c * v.x + s * v.y, c * v.y - s * v.x); }
vec3 lids(int i, float x) {                      // a smooth line through the seven places
  float t = clamp((x - eye[i].x) / (eye[i].y - eye[i].x), 0., 1.) * 6.; int k = min(int(t), 5), o = i * 7; t -= float(k);
  vec3 a = lid[o + max(k - 1, 0)], b = lid[o + k], c = lid[o + k + 1], d = lid[o + min(k + 2, 6)];
  return b + .5 * t * (c - a + t * (2. * a - 5. * b + 4. * c - d + t * (3. * (b - c) + d - a)));
}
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
  color = vec4(mix(texture(photo, q / size).rgb, skin.rgb, skin.a), 1.);
}`;

function program(g: WebGL2RenderingContext): WebGLProgram | null {
  const p = g.createProgram();
  for (const [kind, text] of [[g.VERTEX_SHADER, VERTEX], [g.FRAGMENT_SHADER, FRAGMENT]] as const) {
    const s = g.createShader(kind);
    if (!s) return null;
    g.shaderSource(s, text);
    g.compileShader(s);
    g.attachShader(p, s);
  }
  g.linkProgram(p);
  if (g.getProgramParameter(p, g.LINK_STATUS)) return p;
  if (import.meta.env.DEV && !g.isContextLost()) console.warn("AlivePicture", g.getProgramInfoLog(p), ...(g.getAttachedShaders(p) ?? []).map((s) => g.getShaderInfoLog(s)));
  return null;
}

/** His eyelids when the live face comes or goes: closed at the moment of the change, so that nobody sees that the head is a little elsewhere. `ms` since they begin to close. */
const lids = (ms: number) => (ms < 0 || ms > 290 ? 0 : ms < 80 ? ms / 80 : ms < 130 ? 1 : (290 - ms) / 160);
const COMES_MS = 200; // from the first sound to that: the first pictures of an answer are not shown (MIXED_FRAMES), and the sound needs a moment to the ear

/** Lies over the still portrait and moves it. Where it cannot run (no WebGL 2, another picture, less motion wished), the portrait below stays as it is. */
export function AlivePicture({ url, map, now }: { url: string; map: AliveMap; now: Now & { state?: CallState }; cues?: Cues | null }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const state = useRef(now);
  state.current = now;
  const [on, setOn] = useState(false);

  useEffect(() => {
    const el = canvas.current!;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const g = el.getContext("webgl2", { alpha: false, antialias: false, powerPreference: "low-power" });
    const p = g && program(g);
    if (!g || !p) return;
    let frame = 0, gone = false, before = 0, shut = -1e9, was = state.current;
    const life = new Life(), image = new Image();
    const stop = () => { cancelAnimationFrame(frame); setOn(false); };
    el.addEventListener("webglcontextlost", stop);
    image.onload = () => {
      if (gone || image.naturalWidth !== map.size[0] || image.naturalHeight !== map.size[1]) return; // measured on another picture
      const u = (name: string) => g.getUniformLocation(p, name);
      g.useProgram(p);
      g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer());
      g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
      const at = g.getAttribLocation(p, "at");
      g.enableVertexAttribArray(at);
      g.vertexAttribPointer(at, 2, g.FLOAT, false, 0, 0);
      g.bindTexture(g.TEXTURE_2D, g.createTexture());
      g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, image);
      g.generateMipmap(g.TEXTURE_2D);
      g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.LINEAR_MIPMAP_LINEAR);
      g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE);
      g.texParameteri(g.TEXTURE_2D, g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE);
      const { head, eyes, body, hands } = map;
      g.uniform2fv(u("size"), map.size);
      g.uniform4f(u("head"), head.x, head.y, head.rx, head.ry);
      g.uniform3f(u("neck"), ...head.pivot, head.chin);
      g.uniform2fv(u("eye"), eyes.flatMap((e) => [e.left, e.right]));
      g.uniform3fv(u("lid"), eyes.flatMap((e) => e.lines.flat()));
      g.uniform2fv(u("outline"), body.outline.flat());
      g.uniform2f(u("body"), body.x, body.still);
      g.uniform4fv(u("hand"), hands.flatMap((h) => [h.x, h.y, h.rx, h.ry]));
      g.uniform2fv(u("wrist"), hands.flatMap((h) => h.wrist));
      const move = { breath: u("breath"), roll: u("roll"), blink: u("blink"), shift: u("shift"), turn: u("turn"), hands: u("hands") };
      const draw = (ms: number) => {
        frame = requestAnimationFrame(draw);
        if (ms - before < 30) return; // 30 pictures a second are enough, and the battery lasts longer
        before = ms;
        const wide = Math.min(map.size[0], Math.round(el.clientWidth * Math.min(2, devicePixelRatio))), high = Math.round((wide * map.size[1]) / map.size[0]);
        if (!wide) return;
        if (el.width !== wide || el.height !== high) {
          el.width = wide;
          el.height = high;
          g.viewport(0, 0, wide, high);
        }
        const is = state.current, x = life.step(ms / 1000, is);
        if (is.covered && is.speaking && !was.speaking) shut = ms + COMES_MS;
        else if (was.covered && !is.covered) shut = ms;
        was = is;
        g.uniform1f(move.breath, x.breath);
        g.uniform1f(move.roll, x.roll);
        g.uniform1f(move.blink, Math.max(x.blink, lids(ms - shut)));
        g.uniform2f(move.shift, x.x, x.y);
        g.uniform2f(move.turn, x.yaw, x.pitch);
        g.uniform3fv(move.hands, x.hands.flatMap((h) => [h.roll, h.x, h.y]));
        g.drawArrays(g.TRIANGLES, 0, 3);
        setOn(true);
      };
      frame = requestAnimationFrame(draw);
    };
    image.src = url;
    return () => {
      gone = true;
      cancelAnimationFrame(frame);
      el.removeEventListener("webglcontextlost", stop);
    };
  }, [url, map]);

  return <canvas ref={canvas} className="vs-call__alive" data-on={on} aria-hidden="true" />;
}
