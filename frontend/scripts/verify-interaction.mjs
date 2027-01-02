// He listens while the caller speaks (docs/STRICT_INTERACTION.md, L01 L03 L05 L10 L11): a real Chrome with software graphics, the real server with UAV_INTERACTION=all, and stand-ins for
// everything that is rented (backend/tests/listen_server.py). No GPU, no network, no real microphone: the page's getUserMedia gets sound files, and the echo of what the page itself plays.
//     npx vite build --outDir <dist>; SAID=<folder> FACE=<folder> node scripts/verify-interaction.mjs <out> <dist> [own|sent|plain]
//   own    the page's own face (Jarvis, a made-up person, with his keys) under the live face: what runs where the private face file is
//   sent   no face of the page: the listening pictures of the face server, moved by the page (session/steer.ts). FACE/as-live-site.png lies in the place of Nancy's picture: a made-up person
//   plain  the same without POINTS: what can be seen today where nobody may be moved
//   TALK=he | es | hi | en: not the numbers but one talk in Hebrew (the answer stands in writing: nobody here can say it), Spanish or Hindi (spoken, and interrupted; MUTE_ES=1: Spanish in writing too; LONG=1: a long Hebrew answer).
//           ROOM=1: the same on the other call screen (screens/CallRoom.tsx), which a visitor does not get.
//           PHONE=1: as on a telephone, 390 x 844 and on its side, in every state of the page: nothing cut, nothing over the face, buttons of 44 px. Exit 1 when a check fails; a picture of the page is written
//   --live  (trainer/gpu/call_try.py): no folders and no stand-in for the face, the ear and the voice: FACE_PORT and SPEECH_PORT are those of a real card behind this computer, WHO is Nancy or Jarvis, TRIES how many, OUT the
//           file for {"tries": [{"page_onset_to_picture": s, "page_clause_to_picture": s, "page_onset_to_silence": s, "page_lips": ms, "stopped": bool}]}. What was not seen is left out. It builds the page into a folder
//           of its own without the private face file, makes the caller's sounds once (backend/tests/caller_sounds.py; SAID=<folder> to have them ready), and ends before TRIES * 20 + 45 s. With GRAPHICS=chip, as call_try.py gives it, the page is drawn by the graphics of this computer
//   EARS=card: the real ears on the graphics card of this computer in place of the made-up one (backend/tests/listen_server.py). PARTS=all,hush: what stands in UAV_INTERACTION. SPOKEN=es | hi: the tries in that language
//   GRAPHICS=chip: the page is drawn by the graphics of this computer, as for a visitor, and not by its processor: a small laptop is too slow for that, the page then puts its own face away, and two rows stay empty
//   env: TRIES=3  SEED=1  PORT=8961  ECHO=-34 (dB of his sound that comes back)  TONE=1 (his voice is a tone: how loud is he at each moment?)  LOCK=<module> (at most so many browsers on this computer)
// It writes <out>/<path>-<seed>.json (every time, in ms) and with STRIPS=1 strips of pictures (they cost time: not for numbers). Times are those of the pictures in the canvas and of the sound that leaves the page, not of messages.
import { say as told } from "../src/visit/words.ts";
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright-core";

const LIVE = process.argv.includes("--live"), TALK = process.env.TALK ?? "", PHONE = process.env.PHONE === "1", ROOM = process.env.ROOM === "1", BEGAN = Date.now(), python = process.env.PYTHON ?? "python", BACKEND = resolve(process.env.BACKEND ?? "../backend");
const WHO = process.env.WHO ?? "Jarvis";
if (LIVE && !(Number(process.env.FACE_PORT) && Number(process.env.SPEECH_PORT) && process.env.OUT && ["Nancy", "Jarvis"].includes(WHO))) throw new Error("--live needs FACE_PORT, SPEECH_PORT, OUT, and WHO=Nancy or Jarvis");
const made = LIVE ? mkdtempSync(join(tmpdir(), "interaction-")) : "";
const [out, dist, path] = LIVE ? [dirname(resolve(process.env.OUT)), made, WHO === "Jarvis" ? "own" : "sent"] : [process.argv[2] ?? "verify-out/interaction", process.argv[3] ?? "dist-interaction", process.argv[4] ?? "own"];
if (LIVE) {
  process.env.SAID ??= join(tmpdir(), "uavatar-caller");
  const run = (what, program, args, cwd) => { const p = spawnSync(program, args, { cwd, encoding: "utf8" }); if (p.status !== 0) throw new Error(`${what}: ${(p.stderr || p.error || "").toString().slice(-400)}`); };
  if (!existsSync(join(process.env.SAID, "words.json"))) run("the caller's sounds", python, ["-m", "tests.caller_sounds", process.env.SAID, "en"], BACKEND);
  run("the page", process.execPath, ["node_modules/vite/bin/vite.js", "build", "--outDir", made, "--emptyOutDir"], resolve("."));
  rmSync(join(made, "local-media/nancy-face.bin"), { force: true }); // as on the live site (docs/REAL_CALL.md)
}
const OUT = resolve(out), DIST = resolve(dist), PORT = Number(process.env.PORT ?? 8961), TRIES = Number(process.env.TRIES ?? 3), SEED = Number(process.env.SEED ?? 1), ECHO = Number(process.env.ECHO ?? -34);
const SAID = resolve(process.env.SAID), FACE = resolve(process.env.FACE ?? "."), TONE = process.env.TONE === "1", STRIPS = process.env.STRIPS === "1";
mkdirSync(OUT, { recursive: true });
if (process.env.LOCK) await (await import(pathToFileURL(resolve(process.env.LOCK)))).place();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(f, what, ms = 20000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(25)) {
    const v = await f().catch(() => null);
    if (v) return v;
  }
  throw new Error(`waited in vain: ${what}`);
}
let seed = SEED * 7919;
const dice = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646, one = (list) => list[Math.floor(dice() * list.length)];
const words = JSON.parse(readFileSync(resolve(SAID, "words.json"), "utf8")), length = Object.fromEntries(Object.entries(JSON.parse(readFileSync(resolve(SAID, "index.json"), "utf8"))).map(([k, v]) => [k, v.s]));

/** In the page: the microphone, what leaves for the loudspeaker, every message, and every picture of his face. */
const WATCH = ({ echo }) => {
  const w = (window.__w = { got: [], sent: [], sound: [], px: [], shots: [], keep: 0 }), S = 96; // of the face, see BOX
  const Socket = window.WebSocket;
  window.WebSocket = class extends Socket {
    constructor(...a) {
      super(...a);
      this.addEventListener("message", (e) => typeof e.data === "string" && w.got.push([performance.now(), JSON.parse(e.data)]));
    }
    send(x) {
      if (typeof x === "string") w.sent.push([performance.now(), JSON.parse(x)]);
      return super.send(x);
    }
  };
  // ---- the microphone: files and echo
  let mic, line;
  const ready = () => {
    if (mic) return;
    mic = new AudioContext();
    line = mic.createMediaStreamDestination();
    const hiss = mic.createBuffer(1, mic.sampleRate * 3, mic.sampleRate), d = hiss.getChannelData(0), n = mic.createBufferSource();
    for (let i = 0; i < d.length; i++) d[i] = (Math.random() - 0.5) * 0.0025;
    n.buffer = hiss, n.loop = true, n.__mine = true, n.connect(line), n.start();
  };
  const view = (c = document.createElement("canvas")) => (setInterval(() => (c.getContext("2d").fillRect(0, 0, c.width, c.height)), 200), c.captureStream(5)); // a camera that sees nothing; until __cam there is none
  navigator.mediaDevices.getUserMedia = async (c) => {
    if (c?.video && !window.__cam) throw new DOMException("none", "NotFoundError");
    return c?.video ? view() : sound();
  };
  const sound = async () => (ready(), await mic.resume(), new MediaStream(line.stream.getAudioTracks().map((t) => t.clone())));
  const buffers = {};
  window.__load = async (name, b64) => void (buffers[name] = await (ready(), mic).decodeAudioData(await (await fetch(`data:audio/wav;base64,${b64}`)).arrayBuffer()));
  /** -> the moment (performance.now) at which its first sample is in the microphone. */
  window.__say = (name, gain = 1) => {
    const s = mic.createBufferSource(), g = mic.createGain(), at = mic.currentTime + 0.05;
    s.__mine = true, s.buffer = buffers[name], g.gain.value = gain;
    s.connect(g).connect(line), s.start(at);
    return performance.now() + (at - mic.currentTime) * 1000;
  };
  window.__noise = (kind) => {
    const n = Math.round(mic.sampleRate * (kind === "knock" ? 0.12 : 0.6)), b = mic.createBuffer(1, n, mic.sampleRate), d = b.getChannelData(0), s = mic.createBufferSource(), at = mic.currentTime + 0.05;
    for (let i = 0; i < n; i++) d[i] = (Math.random() - 0.5) * (kind === "knock" ? 0.9 * Math.exp(-i / (0.012 * mic.sampleRate)) : 0.12 * Math.sin((Math.PI * i) / n));
    s.__mine = true, s.buffer = b, s.connect(line), s.start(at);
    return performance.now() + (at - mic.currentTime) * 1000;
  };
  // ---- the loudspeaker: how loud every 2.7 ms, and the largest step between two samples; and back into the microphone
  const TAP = `registerProcessor("tap", class extends AudioWorkletProcessor { process(i) { const x = i[0][0]; if (x) { let s = 0, m = 0; for (let k = 0; k < x.length; k++) { s += x[k] * x[k]; m = Math.max(m, Math.abs(x[k] - (k ? x[k - 1] : this.p ?? 0))); } this.p = x[x.length - 1]; this.port.postMessage([currentTime, Math.sqrt(s / x.length), m]); } return true; } });`;
  const taps = new Map(), connect = AudioNode.prototype.connect;
  const tapOf = (ctx) => {
    if (taps.has(ctx)) return taps.get(ctx);
    const into = ctx.createGain(), back = ctx.createMediaStreamDestination();
    taps.set(ctx, into);
    connect.call(into, back);
    void ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([TAP], { type: "text/javascript" }))).then(() => {
      const t = new AudioWorkletNode(ctx, "tap", { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1, channelCountMode: "explicit" });
      t.port.onmessage = ({ data: [at, rms, step] }) => {
        if (rms < 1e-6) return;
        const o = ctx.getOutputTimestamp(), heard = o.contextTime ? o.performanceTime + (at - o.contextTime) * 1000 : performance.now() + (at - ctx.currentTime + (ctx.outputLatency || 0)) * 1000;
        w.sound.push([heard, rms, step, at]);
      };
      connect.call(into, t);
      const silent = ctx.createGain();
      silent.gain.value = 0;
      connect.call(connect.call(t, silent), ctx.destination);
    });
    const again = () => {
      if (!mic) return void setTimeout(again, 50);
      const s = mic.createMediaStreamSource(back.stream), d = mic.createDelay(1), g = mic.createGain();
      d.delayTime.value = 0.06, g.gain.value = 10 ** (echo / 20);
      connect.call(connect.call(connect.call(s, d), g), line);
    };
    again();
    return into;
  };
  AudioNode.prototype.connect = function (to, ...rest) {
    if (to === this.context.destination && this.context !== mic && !(this instanceof AudioWorkletNode)) connect.call(this, tapOf(this.context));
    return connect.call(this, to, ...rest);
  };
  // ---- his face, whenever one of its two canvases was drawn: in the same task, so the picture is the one that the screen gets
  const small = new OffscreenCanvas(S, S), g2 = small.getContext("2d", { willReadFrequently: true });
  const part = { x: 0, y: 0, width: 1 }, BOX = [0.3, 0.17, 0.4, 0.4]; // brows to chin, as parts of the square
  window.__part = (p) => Object.assign(part, p);
  let due = false;
  const drawn = (c) => {
    if (due || !c.isConnected) return;
    due = true;
    queueMicrotask(() => {
      due = false;
      const live = document.querySelector('[data-testid="live-avatar-canvas"]'), own = document.querySelector(".vs-call__alive"), lips = live?.dataset.lips === "on", melts = live && "melts" in live.dataset;
      const seen = own?.dataset.on === "true" && !lips && !melts ? own : live;
      if (seen !== c || !c.width) return;
      const box = c === own ? [part.x * c.width, part.y * c.height, part.width * c.width, part.width * c.width] : [(c.width - c.height) / 2, 0, c.height, c.height];
      if (c === live && own?.dataset.on !== "true") box.splice(0, 4, 0, 0, c.width, c.height);
      g2.drawImage(c, box[0] + BOX[0] * box[2], box[1] + BOX[1] * box[3], BOX[2] * box[2], BOX[3] * box[3], 0, 0, S, S);
      const d = g2.getImageData(0, 0, S, S).data, a = new Uint8Array(S * S), t = performance.now();
      for (let i = 0; i < a.length; i++) a[i] = (d[4 * i] * 77 + d[4 * i + 1] * 150 + d[4 * i + 2] * 29) >> 8;
      w.px.push([t, lips ? "L" : melts ? "M" : c === own ? "A" : "R", a]);
      if (t < w.keep) {
        const big = new OffscreenCanvas(300, 300);
        big.getContext("2d").drawImage(c, box[0] + 0.24 * box[2], box[1] + 0.06 * box[3], 0.52 * box[2], 0.52 * box[3], 0, 0, 300, 300);
        w.shots.push([t, big]);
      }
    });
  };
  const arrays = WebGL2RenderingContext.prototype.drawArrays, image = CanvasRenderingContext2D.prototype.drawImage;
  WebGL2RenderingContext.prototype.drawArrays = function (...a) {
    arrays.apply(this, a);
    if (this.canvas.className === "vs-call__alive") drawn(this.canvas);
  };
  CanvasRenderingContext2D.prototype.drawImage = function (...a) {
    image.apply(this, a);
    if (this.canvas.dataset?.testid === "live-avatar-canvas") drawn(this.canvas);
  };
  window.__strip = async (from, to, every) => {
    const list = [];
    for (let t = from; t <= to; t += every) {
      const s = w.shots.filter(([at]) => at <= t).at(-1) ?? w.shots[0];
      if (s) list.push([t - from, s]);
    }
    const c = new OffscreenCanvas(302 * list.length, 326), g = c.getContext("2d");
    list.forEach(([t, [at, pic]], i) => {
      g.drawImage(pic, 302 * i, 26);
      g.fillStyle = "#fff", g.font = "17px sans-serif", g.fillText(`${Math.round(t)} ms (${Math.round(at - from)})`, 302 * i + 6, 19);
    });
    w.shots = [];
    const b = await c.convertToBlob({ type: "image/jpeg", quality: 0.9 });
    return new Promise((r) => Object.assign(new FileReader(), { onload() { r(this.result.split(",")[1]); } }).readAsDataURL(b));
  };
};

/** Of 96 points: left, top, right, bottom. What is between brows and chin moves with the head; brows, lids and corners of the mouth are measured against it. */
const PARTS = { nose: [34, 34, 62, 66], brow1: [14, 20, 42, 37], brow2: [54, 20, 82, 37], eye1: [18, 33, 42, 44], eye2: [54, 33, 78, 44], mouth1: [22, 62, 44, 80], mouth2: [52, 62, 74, 80] };
/** By how many points did this part move from `a` to `b`, right and down? Least squares; good for less than about two points. */
function moved(a, b, [l, t, r, d]) {
  let xx = 1e-3, xy = 0, yy = 1e-3, xd = 0, yd = 0, x0 = 0, y0 = 0, d0 = 0, n = 0;
  const row = [];
  for (let y = t; y < d; y++) for (let x = l; x < r; x++) {
    const i = 96 * y + x, gx = (a[i + 1] - a[i - 1] + b[i + 1] - b[i - 1]) / 4, gy = (a[i + 96] - a[i - 96] + b[i + 96] - b[i - 96]) / 4, e = a[i] - b[i];
    row.push([gx, gy, e]), x0 += gx, y0 += gy, d0 += e, n++;
  }
  for (const [gx, gy, e] of row) { const u = gx - x0 / n, v = gy - y0 / n, w = e - d0 / n; xx += u * u, xy += u * v, yy += v * v, xd += u * w, yd += v * w; }
  const det = xx * yy - xy * xy;
  return [(yy * xd - xy * yd) / det, (xx * yd - xy * xd) / det];
}
/** What a face can do, in points of the picture: the head, and brows, lids and mouth against it. */
function signs(a, b) {
  const m = Object.fromEntries(Object.entries(PARTS).map(([k, p]) => [k, moved(a, b, p)])), [nx, ny] = m.nose, mean = (p, q) => (p + q) / 2;
  return { head: Math.hypot(nx, ny), brows: Math.abs(mean(m.brow1[1], m.brow2[1]) - ny), lids: Math.abs(mean(m.eye1[1], m.eye2[1]) - ny), mouth: Math.hypot(mean(m.mouth1[1], m.mouth2[1]) - ny, (m.mouth2[0] - m.mouth1[0]) / 2) };
}
/** The first picture after `at` in which a part of the face has moved by more than it does by itself in so much time (95 % of the pairs of the 1.5 s before). -> ms after `at`, and what */
function firstChange(px, at, most = 1500) {
  const before = px.filter(([t]) => t > at - 1500 && t <= at), ref = before.at(-1), known = new Map();
  if (before.length < 12) return null;
  const usual = (lag) => {
    const k = Math.round(lag / 40);
    if (!known.has(k)) {
      const all = [];
      for (let i = 0; i < before.length; i += 2) {
        const j = before.findIndex(([t]) => t >= before[i][0] + lag);
        if (j > i) all.push(signs(before[i][2], before[j][2]));
      }
      known.set(k, Object.fromEntries(["head", "brows", "lids", "mouth"].map((s) => [s, all.map((x) => x[s]).sort((p, q) => p - q)[Math.floor(0.95 * (all.length - 1))] ?? 0])));
    }
    return known.get(k);
  };
  for (const [t, , a] of px.filter(([t]) => t > at && t < at + most)) {
    const now = signs(ref[2], a), noise = usual(Math.min(700, t - ref[0]));
    for (const s of ["brows", "mouth", "lids", "head"]) if (now[s] > 0.12 && now[s] > 1.25 * noise[s]) return { ms: t - at, where: s, by: Number(now[s].toFixed(2)) };
  }
  return null;
}
/** Every picture from 1.5 s before to 0.9 s after `at`, against the last one before it: [ms, head, brows, lids, mouth]. To look at what firstChange decided. */
function curve(px, at) {
  const ref = px.filter(([t]) => t <= at).at(-1);
  return ref ? px.filter(([t]) => t > at - 1500 && t < at + 900).map(([t, , a]) => [Math.round(t - at), ...Object.values(signs(ref[2], a)).map((v) => Number(v.toFixed(2)))]) : [];
}

const share = (v, p) => (v.length ? [...v].sort((a, b) => a - b)[Math.min(v.length - 1, Math.max(0, Math.ceil(p * v.length) - 1))] : NaN);

const env = { ...process.env, SAID, ...(LIVE ? {} : { FACE, FACE_PORT: "", SPEECH_PORT: "" }), PYTHONIOENCODING: "utf-8", UAV_INTERACTION: process.env.PARTS ?? "all", UAV_INTERACTION_LOG: "1", ...(process.env.EARS === "card" ? {} : { CUDA_VISIBLE_DEVICES: "" }), ...(path === "sent" && !LIVE ? { POINTS: "1" } : {}) };
/** In the page: what is cut, too small for a finger, outside, or over the face. Where the face is comes from the map of the picture (profiles/*.json, `head`). */
const FITS = () => {
  const bad = [], W = innerWidth, H = innerHeight, root = document.querySelector("dialog[open]") ?? document.querySelector("main"), call = root.matches(".vs-call, .uav-call:not(.uav-call--ended)"), name = (e) => `${e.className || e.tagName} "${(e.getAttribute("aria-label") ?? e.textContent).slice(0, 40)}"`;
  const shown = (e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 1 && r.height > 1 && s.visibility !== "hidden" && s.opacity !== "0"; };
  if (document.documentElement.scrollWidth > W + 1) bad.push(`the page is ${document.documentElement.scrollWidth} wide`);
  for (const b of root.querySelectorAll("button, .vs-tongues label, .vs-contact a")) if (shown(b)) {
    const r = b.getBoundingClientRect();
    if ((r.width < 43.5 || r.height < 43.5) && !b.matches("a")) bad.push(`small ${Math.round(r.width)}x${Math.round(r.height)} ${name(b)}`);
    if (call && (r.top < -1 || r.bottom > H + 1)) bad.push(`outside ${name(b)}`);
  }
  const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let t = texts.nextNode(); t; t = texts.nextNode()) {
    const p = t.parentElement;
    if (!t.data.trim() || !shown(p) || p.closest("[aria-hidden=true], [hidden], details:not([open]) > :not(summary)")) continue;
    const range = document.createRange();
    range.selectNodeContents(t);
    for (const r of range.getClientRects()) {
      let cut = r.left < -1 || r.right > W + 1;
      for (let a = p, scrolls = false; a && a !== document.documentElement; a = a.parentElement) {
        const s = getComputedStyle(a), box = a.getBoundingClientRect();
        if (s.overflowX !== "visible" && (r.left < box.left - 1 || r.right > box.right + 1)) cut = true;
        if (/auto|scroll/.test(s.overflowY)) scrolls = true;
        else if (s.overflowY !== "visible") for (const c of a.querySelectorAll(".vs-caption--written")) if (c.getBoundingClientRect().bottom > box.bottom + 2) cut = true; // what is scrolled has to be seen whole itself
        if (!scrolls && s.overflowY !== "visible" && (r.top < box.top - 2 || r.bottom > box.bottom + 2)) cut = true;
        if (a === root && call && !scrolls && (r.bottom > H + 1 || r.top < -1)) cut = true;
      }
      if (cut) { bad.push(`cut "${t.data.trim().slice(0, 50)}" ${[r.left, r.top, r.right, r.bottom].map(Math.round)}`); break; }
    }
  }
  const drawn = (e) => { // where the whole picture lies in its element
    const b = e?.getBoundingClientRect(), k = b && Math.min(b.width / e.naturalWidth, b.height / e.naturalHeight), w = b && k * e.naturalWidth, h = b && k * e.naturalHeight;
    return b && { left: b.left + (b.width - w) / 2, top: b.top + (b.height - h) / 2, width: w, height: h };
  };
  const signs = [...root.querySelectorAll(".uav-call__state, .uav-room__you, .uav-room__self-placeholder, .vs-call__you, .uav-room__nameplate, .uav-room__video-tag, .vs-label")].filter(shown), rect = signs.map((e) => e.getBoundingClientRect());
  signs.forEach((e, i) => signs.slice(0, i).forEach((o, j) => { if (!e.contains(o) && !o.contains(e) && Math.min(rect[i].right, rect[j].right) - Math.max(rect[i].left, rect[j].left) > 2 && Math.min(rect[i].bottom, rect[j].bottom) - Math.max(rect[i].top, rect[j].top) > 2) bad.push(`${name(e)} lies on ${name(o)}`); }));
  const scene = document.querySelector(".vs-call__scene")?.getBoundingClientRect() ?? drawn(document.querySelector("img.uav-room__portrait, .uav-room__portrait img"));
  if (scene && call) {
    const f = { left: scene.left + scene.width * 0.436, right: scene.left + scene.width * 0.573, top: scene.top + scene.height * 0.088, bottom: scene.top + scene.height * 0.337 };
    for (const e of root.querySelectorAll(".vs-caption, .vs-label, .vs-call__you, .vs-call__wait, .sg-ask, .sg-sign, .vs-call__bar, .uav-room__table, .uav-room__caption, .uav-room__notice, .uav-room__topbar, .uav-room__nameplate, .uav-call__state, .uav-room__self, .uav-room__dock, .uav-call__toast, .uav-room__video-tag")) if (shown(e)) for (const r of e.matches(".vs-call__wait") ? [...e.children].map((c) => c.getBoundingClientRect()) : [e.getBoundingClientRect()]) { // of the waiting card the words: the rest of it is a shadow
      if (Math.min(r.right, f.right) - Math.max(r.left, f.left) > 2 && Math.min(r.bottom, f.bottom) - Math.max(r.top, f.top) > 2) bad.push(`over the face ${name(e)}`);
    }
    if (f.top < -1 || f.bottom > H || f.left < -1 || f.right > W + 1) bad.push("the face is cut");
    const label = document.querySelector(".vs-call__label")?.getBoundingClientRect(), top = label && document.elementFromPoint((label.left + label.right) / 2, (label.top + label.bottom) / 2);
    if (label && !top?.closest(".vs-call__label")) bad.push("the sign of the AI is covered");
  }
  return bad;
};
const server = spawn(python, ["-m", "tests.listen_server", String(PORT), DIST, "900"], { cwd: BACKEND, stdio: ["pipe", "pipe", "pipe"], env });
let said = "", browser;
server.stdout.on("data", (d) => (said += d));
server.stderr.on("data", (d) => (said += d));
const result = { path, seed: SEED, echo: ECHO, tone: TONE, graphics: "", tries: [], checks: [], errors: [] };
try {
  await until(async () => said.includes("ready"), `the server\n${said}`, 90000);
  browser = await chromium.launch({ channel: "chrome", headless: true, args: [...(process.env.GRAPHICS === "chip" ? ["--use-angle=d3d11", "--ignore-gpu-blocklist"] : ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--disable-gpu-compositing"]), "--autoplay-policy=no-user-gesture-required", "--mute-audio", "--disable-background-timer-throttling"] });
  const page = await (await browser.newContext({ viewport: PHONE ? { width: 390, height: 844 } : { width: 720, height: 450 }, ...(PHONE && { deviceScaleFactor: 2, hasTouch: true }), ...(TALK && { locale: { en: "en-GB", he: "he-IL", es: "es-ES", hi: "hi-IN" }[TALK] }) })).newPage();
  page.on("pageerror", (e) => result.errors.push(String(e)));
  await page.addInitScript(WATCH, { echo: ECHO });
  if (PHONE) await page.route("**/api/access", async (r) => { const a = await (await r.fetch()).json(); if (a.public_calls) a.public_calls.sees = true; await r.fulfill({ json: a }); }); // the question whether the browser may look
  await page.goto(`http://127.0.0.1:${PORT + 1}/`);
  const who = path === "own" ? "Jarvis" : "Nancy", profile = JSON.parse(readFileSync(`src/profiles/${path === "own" ? "eitan" : "nancy"}.json`, "utf8"));
  await page.evaluate((p) => window.__part(p), profile.portrait.live);
  for (const name of Object.keys(words)) await page.evaluate(([n, b]) => window.__load(n, b), [name, readFileSync(resolve(SAID, `${name}.wav`)).toString("base64")]);
  result.graphics = await page.evaluate(() => { const g = new OffscreenCanvas(1, 1).getContext("webgl2"); return g ? g.getParameter(g.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL) : "none"; });
  await page.locator("#modules .hm-module, .vs-card").getByRole("button", { name: `Talk to ${who}` }).click();
  const offered = TALK && (await page.evaluate(() => fetch("/api/access").then((r) => r.json()))).public_calls?.languages?.includes(TALK), T = (english) => told(offered ? TALK : "en", english, who);
  const check = (name, ok, seen = "") => (result.checks.push([name, !!ok, seen]), console.log(ok ? "ok  " : "FAIL", name, ok ? "" : JSON.stringify(seen)));
  const fits = async (stage) => {
    for (const [width, height] of PHONE ? [[844, 390], [390, 844]] : []) {
      await page.setViewportSize({ width, height });
      await sleep(350);
      const bad = await page.evaluate(FITS);
      writeFileSync(resolve(OUT, `phone-${TALK}-${stage}-${width}.png`), await page.screenshot());
      check(`${stage}, ${width} x ${height}: nothing cut, nothing over the face, buttons of 44 px`, !bad.length, bad);
    }
  };
  async function publicly() {
    if (offered) {
      const sheet = page.locator(".uav-dialog[open]");
      check("the sheet begins in the language of the browser", (await sheet.locator("input:checked + span").textContent()) === { en: "English", he: "עברית", es: "Español", hi: "Hindi" }[TALK] && (await sheet.getByRole("heading").textContent()).replace(/[\u2067\u2069]/g, "") === T(`Talk to ${who}`), await sheet.textContent());
      check("it says that an AI answers", (await sheet.textContent()).includes(T("This is an AI avatar. Your voice is used to answer you and is not kept. Your words are sent as text to a language service.")));
      await fits("sheet");
    }
    await page.locator(".uav-dialog[open]").getByRole("button", { name: T("Start the call") }).click();
    const join = page.getByRole("button", { name: T("Join the call"), exact: true });
    await until(() => join.isEnabled(), "the microphone");
    await fits("microphone");
    await join.click();
    if (PHONE) await page.locator(".vs-call__wait").waitFor({ timeout: 8000 }).then(() => fits("waiting"), () => check("the waiting card was seen", false));
  }
  async function privately() {
    await page.locator(".uav-precall").getByRole("button", { name: /microphone/i }).first().click();
    await page.locator('.uav-precall input[value="live"]').check();
    const join = page.locator(".uav-precall").getByRole("button", { name: "Join the call", exact: true });
    await until(() => join.isEnabled(), "the microphone");
    await join.click();
  }
  if (ROOM) await privately();
  else await publicly();
  await until(async () => /live video failed/.test(said) || (ROOM ? await page.locator('[data-testid="live-avatar-slot"]').isVisible() : (await page.locator(".vs-call").getAttribute("data-picture")) === "live"), "the live picture", LIVE ? 90000 : 30000);
  if (/live video failed/.test(said)) throw new Error(`no live picture: ${/live video failed.*/.exec(said)[0].trim()}`);
  /** Since when is he speaking or silent, by the sound that leaves the page. */
  const silentFor = () => page.evaluate(() => performance.now() - (window.__w.sound.filter(([, rms]) => rms > 0.004).at(-1)?.[0] ?? -1e9));
  const quiet = (ms, most = 40000) => until(async () => (await silentFor()) > ms, `silence of ${ms} ms`, most);
  const speaks = (after) => until(() => page.evaluate((t) => window.__w.sound.find(([at, rms]) => at > t && rms > 0.004)?.[0], after), "an answer", 15000);
  const take = (from, to) => page.evaluate(([a, b]) => {
    const w = window.__w, px = w.px.filter(([t]) => t > a && t < b), all = new Uint8Array(9216 * px.length);
    px.forEach(([, , x], i) => all.set(x, 9216 * i));
    let s = "";
    for (let i = 0; i < all.length; i += 32768) s += String.fromCharCode(...all.subarray(i, i + 32768));
    return { got: w.got.filter(([t]) => t > a && t < b), sent: w.sent.filter(([t]) => t > a && t < b), sound: w.sound.filter(([t]) => t > a && t < b), px: px.map(([t, k]) => [t, k]), all: btoa(s) };
  }, [from, to]).then((r) => {
    const all = Buffer.from(r.all, "base64");
    return { ...r, px: r.px.map(([t, k], i) => [t, k, all.subarray(9216 * i, 9216 * (i + 1))]) };
  });
  const strip = async (name, from, to, every) => writeFileSync(resolve(OUT, `${path}-${SEED}-${name}.jpg`), Buffer.from(await page.evaluate((a) => window.__strip(...a), [from, to, every]), "base64"));
  const shoot = (ms) => page.evaluate((m) => void (window.__w.keep = performance.now() + m), ms);
  /** Two lines in Hebrew or Spanish. What is checked is the page: language, direction, the mark, the small words, no sound and no lips where nobody can speak. */
  async function talkIn(language) {
    const WHOSE = { en: "bf_emma", hi: "hf_alpha" }[language] ?? "ef_dora", ORDER = language === "en" ? "story" : `${language}-order`, STOP = language === "en" ? "wait" : `${language}-wait`, WRITTEN = language === "he" || (language === "es" && process.env.MUTE_ES === "1"), S = (english) => told(language, english, who);
    const tag = { hi: "hi-Latn" }[language] ?? language;
    const captions = () => page.evaluate(() => [...document.querySelectorAll(".vs-call__words .vs-caption")].map((p) => ({ text: p.textContent, lang: p.lang, dir: getComputedStyle(p).direction, mark: p.querySelector(".vs-caption__mark")?.textContent ?? "", you: p.matches(".vs-caption--you") })));
    const small = () => page.evaluate(() => [document.querySelector(".vs-call__info [role=status]")?.textContent, ...[...document.querySelectorAll(".vs-round")].map((b) => b.title)].join(" | "));
    const answer = (after) => until(() => page.evaluate((t) => window.__w.got.find(([at, m]) => at > t && m.type === "caption" && m.speaker === "avatar" && m.text)?.[0], after), "an answer", 20000);
    const say = async (name) => { const at = await page.evaluate((n) => window.__say(n), `${name}-${WHOSE}`); await sleep(1000 * length[`${name}-${WHOSE}`]); return at; };
    const begin = await say(ORDER), came = await answer(begin);
    await sleep(900);
    const [you, his] = [(await captions()).find((c) => c.you), (await captions()).find((c) => !c.you)], words = await small(), a = await take(begin, came + 900);
    Object.assign(result, { answer: Math.round(came - begin - 1000 * length[`${ORDER}-${WHOSE}`]), captions: [you, his], words, reactions: a.got.filter(([, m]) => m.type === "reaction" && m.line).map(([t, m]) => `${m.reaction}@${Math.round(t - begin)}`) });
    writeFileSync(resolve(OUT, `talk-${language}.png`), await page.screenshot());
    const dir = language === "he" ? "rtl" : "ltr";
    check("the caller's line: language and direction", you?.lang === tag && you.dir === dir, you);
    check("the answer: language and direction", his?.lang === tag && his.dir === dir, his);
    check("the small words of the page are in the language of the talk", ["Mute", "Turn camera on", "End", "Room sound", "Captions"].every((w) => words.split(" | ").includes(S(w))), words);
    check("the sign of the AI, in that language", (await page.locator(".vs-call__label").textContent()) === S("AI avatar"));
    if (!WRITTEN) await speaks(begin + 1000 * length[`${ORDER}-${WHOSE}`]);
    await fits("answer");
    check("reactions came while he spoke", result.reactions.length, result.reactions);
    if (WRITTEN && process.env.LONG === "1") {
      const whole = await page.evaluate(() => { const p = document.querySelector(".vs-caption--written"); p.scrollTop = 1e6; return { text: p.textContent.length, shows: p.clientHeight, has: p.scrollHeight, end: p.scrollTop + p.clientHeight >= p.scrollHeight - 2, touch: getComputedStyle(p).pointerEvents }; });
      check("a long written answer: whole, and it can be scrolled to its end", whole.text > 400 && whole.end && whole.shows > 60 && whole.touch === "auto", whole);
      result.long = whole;
    }
    if (WRITTEN) {
      const loud = a.sound.filter(([t, rms]) => t > begin + 300 && rms > 0.004).length, lips = a.px.filter(([t, k]) => t > begin + 300 && k === "L").length;
      check("in writing: the mark, no sound, no lips, and he listens", his?.mark === S("In writing only") && !loud && !lips && (await page.locator(".vs-call").getAttribute("data-state")) === "listening", { mark: his?.mark, loud, lips });
      await page.getByRole("button", { name: S("Captions") }).click(); // captions off: the only form of the answer stays
      check("with captions off the written answer stays, the other line goes", (await captions()).length === 1 && (await captions())[0].mark, await captions());
      await page.getByRole("button", { name: S("Captions") }).click();
      const second = await say(`${language}-more`), next = await answer(second);
      await sleep(300);
      check("the second line gets its own answer, and only that stands there", next > second && (await captions()).filter((c) => !c.you).length === 1 && /עכשיו|ahora/.test((await captions()).find((c) => c.you)?.text ?? ""), await captions());
    } else if (!PHONE) { // on the phone the pictures take longer than his answer
      await speaks(begin + 1000 * length[`${ORDER}-${WHOSE}`]);
      check("spoken: no mark", !his?.mark, his);
      await sleep(700);
      const at = await page.evaluate((n) => window.__say(n), `${STOP}-${WHOSE}`);
      await sleep(2500);
      const b = await take(at, at + 2500), stop = b.got.find(([, m]) => m.type === "interrupt"), last = b.sound.filter(([t, rms]) => rms > 0.004 && (!stop || t < stop[0] + 300)).at(-1)?.[0];
      result.stop = { interrupt: stop ? Math.round(stop[0] - at) : null, silent: stop && last ? Math.round(last - at) : null };
      check("\"Wait\" in his language stops him", stop && last - stop[0] < 100, result.stop);
    }
    if (PHONE) {
      const camera = () => page.getByRole("button", { name: S("Turn camera on") }).click();
      await camera(), await sleep(200);
      check("a notice in the language of the talk", (await page.locator(".vs-caption--notice").textContent()) === S("No camera found"), await captions());
      await fits("notice");
      await page.evaluate(() => void (window.__cam = true)), await camera(), await page.locator(".sg-ask").waitFor({ timeout: 4000 });
      await fits("camera");
      await page.locator(".sg-ask button").last().click();
    }
    await page.getByRole("button", { name: S("End"), exact: true }).click();
    await page.locator("#vs-title").waitFor();
    await sleep(1200);
    const after = await page.locator(".vs-panel").textContent();
    check("after the call: thanks, the reason, and the next call in the same language", [S("Thank you for the call"), S("You ended the call"), S("Call again"), S("Back to the first page")].every((w) => after.includes(w)), after);
    await fits("after");
  }
  /** The other call screen: one line and its answer, the buttons, a notice, and the page after it. */
  async function inRoom(language) {
    const voice = { en: "bf_emma", hi: "hf_alpha" }[language] ?? "ef_dora", order = language === "en" ? "story" : `${language}-order`, S = (english) => told(language, english, who), tag = language === "hi" ? "hi-Latn" : language;
    const begin = await page.evaluate((n) => window.__say(n), `${order}-${voice}`);
    await until(() => page.evaluate((t) => window.__w.got.some(([at, m]) => at > t && m.type === "caption" && m.speaker === "avatar" && m.text), begin + 1000 * length[`${order}-${voice}`]), "an answer", 20000);
    await sleep(900);
    const lines = await page.evaluate(() => [...document.querySelectorAll(".uav-room__caption")].map((p) => ({ text: p.textContent, lang: p.lang, dir: getComputedStyle(p).direction })));
    check("both lines: language and direction", lines.length === 2 && lines.every((l) => (l.lang === tag || (language === "en" && !l.lang)) && l.dir === (language === "he" ? "rtl" : "ltr")), lines);
    const words = await page.locator(".uav-call").textContent();
    check("the buttons, the state and the sign of the AI are in the language of the talk", ["End call", "Camera off", "Captions", "You", "AI-generated"].every((w) => words.includes(S(w))) && (language === "en" || !/\b(Mute|Listening|Speaking|Captions|Camera off|Call with|Layout)\b/.test(words)), words.slice(0, 700));
    await fits("room-answer");
    await page.locator(".uav-call").getByRole("button", { name: S("Turn camera on") }).click();
    await sleep(400);
    check("a notice in the language of the talk", (await page.locator(".uav-call__toast").first().textContent()).includes(S("No camera found")), await page.locator(".uav-room__toasts").textContent());
    await page.getByRole("button", { name: S("End call"), exact: true }).last().click();
    await page.locator("#ended-title").waitFor();
    const after = await page.locator(".uav-ended").textContent();
    check("after the call in the same language", ["Call ended", "You ended the call", "Your microphone and camera are off.", `Call ${who} again`, "Back to avatars"].every((w) => after.includes(S(w))), after);
    await fits("room-after");
  }
  const SPOKEN = process.env.SPOKEN ?? "en", VOICES = { es: ["ef_dora"], hi: ["hf_alpha"] }[SPOKEN] ?? ["bf_emma", "am_michael"];
  if (TALK) await until(() => page.evaluate(() => window.__w.sound.some(([, rms]) => rms > 0.004) || !!document.querySelector(".vs-caption__mark")), "the welcome, to be heard or in writing", 15000);
  else await speaks(0); // the welcome
  await quiet(900);
  if (TALK) await (ROOM ? inRoom : talkIn)(TALK);
  let broken = 0;
  for (let n = 0; result.tries.length < (TALK ? 0 : TRIES); n++) try {
    if (LIVE && Date.now() - BEGAN > (TRIES * 20 + 15) * 1000) break; // whoever started it waits only so long
    const r = { n }, voice = one(VOICES), story = SPOKEN !== "en" ? `${SPOKEN}-order-${voice}` : LIVE ? `${n % 2 ? "tale" : "story"}-${voice}` : (n + SEED) % 3 === 0 ? `long-${voice}` : (n + SEED) % 3 === 1 ? `story-${voice}` : `tale-${voice}`;
    // ---- he listens: the first sound, each part of the sentence
    const cut = result.tries.at(-1)?.stop;
    if (cut?.stopped) await until(() => page.evaluate((t) => window.__w.sound.some(([at, rms]) => at > t && rms > 0.004), cut.at + cut.interrupt + 300), "his answer to what stopped him", 7000).catch(() => undefined); // a "wait" may have none
    await quiet(LIVE ? 700 + 500 * dice() : 1300 + 700 * dice());
    await until(async () => (await page.locator(".vs-call").getAttribute("data-state")) === "listening", "that he listens", 15000);
    if (STRIPS && n < 3) await shoot(5000);
    const begin = await page.evaluate((s) => window.__say(s), story);
    Object.assign(r, { story, begin });
    await sleep(1000 * length[story]);
    const his = await speaks(begin + 1000 * length[story]);
    const a = await take(begin - 2000, his + 50), first = firstChange(a.px, begin);
    r.face = first?.ms ?? null, r.where = first?.where ?? null;
    r.curve = curve(a.px, begin);
    r.reactions = a.got.filter(([t, m]) => m.type === "reaction" && m.line && m.phase === "listening" && t > begin && t < his).map(([t, m]) => ({ came: t - begin, clause: m.clause_id, rev: m.rev, reaction: m.reaction, stable: m.stable, pixels: firstChange(a.px, t)?.ms ?? null }));
    r.off = a.got.filter(([, m]) => m.type === "reaction_off").map(([t]) => t - begin);
    r.hearing = a.got.filter(([, m]) => m.type === "hearing").map(([t, m]) => [Math.round(t - begin), m.state, m.line]);
    r.answer = his - begin - 1000 * length[story];
    const gaps = a.px.filter(([t]) => t > begin).map(([t], i, l) => t - (l[i - 1]?.[0] ?? t)).slice(1);
    r.pictures = { a_second: 1000 / (gaps.reduce((x, y) => x + y, 0) / gaps.length), late: gaps.filter((g) => g > 60).length, n: gaps.length };
    if (STRIPS && n < 3) await strip(`listens-${n}`, begin, begin + 480, 60);
    // ---- over his answer: first what is no reason to stop, then what is one
    const before = await page.evaluate(() => window.__w.sent.length);
    if (n % 2 === 0 && !LIVE) {
      await sleep(900 + 600 * dice());
      const what = one(["mmhmm", "knock", "breath"]), at = await page.evaluate(([k, v]) => (k === "mmhmm" ? window.__say(`mmhmm-${v}`, 0.6) : window.__noise(k)), [what, SPOKEN === "en" ? voice : "bf_emma"]);
      await sleep(1500);
      const b = await take(at - 300, at + 1500), stop = b.got.find(([t, m]) => m.type === "interrupt" && t > at);
      const h = b.got.find(([t, m]) => m.type === "hush" && t > at)?.[0], on = h && b.got.find(([t, m]) => m.type === "loud" && t > h)?.[0];
      r.small = { what, ...(h && { hush: h - at, silent_for: (on ?? stop?.[0] ?? NaN) - h }), stopped: !!stop, soft: b.sent.find(([t, m]) => m.type === "soft" && t > at)?.[0] - at || null, loud: b.got.find(([, m]) => m.type === "loud")?.[0] - at || null, speaks_on: b.sound.filter(([, rms]) => rms > 0.004).at(-1)?.[0] - at > 1200 };
    } else await sleep(700 + 900 * dice());
    if ((await silentFor()) < 200) {
      const what = one({ es: ["es-wait", "es-more"], hi: ["hi-wait"] }[SPOKEN] ?? ["actually", "wait", "but", "no", "how", "stop"]);
      if (STRIPS && n < 3) await shoot(2500);
      const at = await page.evaluate((s) => window.__say(s), `${what}-${voice}`);
      await sleep(1000 * length[`${what}-${voice}`] + 500);
      const b = await take(at - 1700, at + 1000 * length[`${what}-${voice}`] + 480), stop = b.got.find(([t, m]) => m.type === "interrupt" && t > at - 50), turn = stop?.[1].turn_id;
      const until_ = b.sent.find(([t, m]) => m.type === "playback" && m.event === "started" && t > at)?.[0] ?? Infinity;
      const loud = b.sound.filter(([t, rms]) => t < until_ && rms > 0.004), last = loud.at(-1)?.[0], lips = b.px.filter(([t, k]) => k === "L" && t < until_).at(-1)?.[0];
      // after the last of his own sound: which picture shows somebody who listens? The first one that is no lips and differs from the resting pose is asked for in the strip
      const free = b.px.find(([t, k]) => k !== "L" && k !== "M" && t > (lips ?? at))?.[0], melts = b.px.find(([t, k]) => k !== "L" && t > (lips ?? at))?.[0];
      const soft = b.sent.find(([t, m]) => m.type === "soft" && t > at - 50);
      r.stop = { what, at, hush: (b.got.find(([t, m]) => m.type === "hush" && t > at - 50)?.[0] ?? NaN) - at, stopped: !!stop, soft: soft ? soft[0] - at : null, interrupt: stop ? stop[0] - at : null, silent: stop && last ? last - at : null, lips: stop && lips ? lips - at : null, lips_gone: stop && melts ? melts - at : null, own_face: stop && free ? free - at : null,
        words_gone: stop ? await page.evaluate(() => !document.querySelector(".vs-caption")?.textContent?.includes("I see what you mean")) : null, step: Math.max(0, ...b.sound.filter(([t]) => t > at).map(([, , s]) => s)), turn };
      if (TONE && r.stop) r.stop.envelope = b.sound.filter(([t]) => t > at - 30 && t < at + 900).map(([t, rms, step]) => [Number((t - at).toFixed(1)), Number(rms.toFixed(4)), Number(step.toFixed(4))]);
      if (!(r.stop.hush >= 0) && !b.sound.some(([t, rms]) => t > at + 250 && rms > 0.004)) r.stop = null; // he had just finished by himself ("hush": he was silenced sooner than that)
      if (r.stop && STRIPS && n < 3) await strip(`stops-${n}-${what}`, (stop?.[0] ?? at) - 20, (stop?.[0] ?? at) + 180, 20);
    }
    const offs = await page.evaluate((t) => window.__w.sent.filter(([at]) => at > t).flatMap(([, m]) => JSON.stringify(m).match(/"offset_ms_p95_abs":([\d.]+)/)?.[1] ?? []), begin);
    r.lips = offs.length ? Number(offs.at(-1)) : null; // of the last answer that was played: how far its pictures were from their sound, ms (p95)
    result.tries.push(r);
    console.log(JSON.stringify({ n, story: r.story, face: r.face && Math.round(r.face), where: r.where, reactions: r.reactions.map((x) => `${x.reaction}@${Math.round(x.came)}+${x.pixels === null ? "-" : Math.round(x.pixels)}`).join(" "), small: r.small, stop: r.stop && Object.fromEntries(Object.entries(r.stop).filter(([k]) => k !== "envelope").map(([k, v]) => [k, typeof v === "number" ? Math.round(v * 100) / 100 : v])), fps: Math.round(r.pictures.a_second) }));
    if (!before) break;
    await sleep(900);
    await page.evaluate(() => { const w = window.__w, t = performance.now() - 4000; for (const k of ["px", "sound"]) w[k] = w[k].filter(([at]) => at > t); });
  } catch (e) { // on a card that is paid, one try that broke does not cost the others
    if (!LIVE) throw e;
    result.errors.push(`try ${n}: ${String(e).slice(0, 300)}`);
    if (++broken > 3) break;
  }
  result.measured = await page.evaluate(() => window.__w.sent.filter(([, m]) => m.type === "measured").map(([, m]) => m));
  if (process.env.TRACE) result.trace = await page.evaluate(() => globalThis.__trace ?? null); // of a build made to look for a fault
  const near = (t) => result.measured.filter((m) => m.onset_ms && m.onset_ms > t.begin - 400 && m.onset_ms < t.begin + 1000 * length[t.story]), first = (v) => v.find((x) => x !== undefined && x !== null && Number.isFinite(x));
  if (LIVE) result.live = result.tries.map((t) => Object.fromEntries(Object.entries({
    page_onset_to_picture: first(near(t).filter((m) => m.onset_ms < t.begin + 400 && m.attentive_ms).map((m) => (m.attentive_ms - t.begin) / 1000)),
    page_clause_to_picture: first(near(t).flatMap((m) => m.reactions).filter((x) => x.drawn_ms).map((x) => (x.drawn_ms - x.due_ms) / 1000)),
    page_onset_to_silence: t.stop?.stopped && t.stop.silent ? t.stop.silent / 1000 : undefined, page_lips: t.lips ?? undefined, stopped: t.stop ? t.stop.stopped : undefined,
  }).filter(([, v]) => v !== undefined).map(([k, v]) => [k, typeof v === "number" ? Number(v.toFixed(4)) : v])));
  result.truth = result.tries.map((t) => ({ begin: t.begin, story: t.story }));
  await page.locator(".vs-call").getByRole("button", { name: /end|hang/i }).first().click({ timeout: 1000 }).catch(() => undefined);
} catch (e) {
  result.errors.push(String(e.stack ?? e));
  const last = await browser?.contexts()[0]?.pages()[0]?.evaluate(() => [performance.now(), window.__w.got.filter(([, m]) => m.type !== "reaction").slice(-25).map(([t, m]) => `${Math.round(t)} ${m.type} ${m.state ?? m.speaker ?? m.event ?? ""} ${m.line ?? m.turn_id ?? ""} ${(m.text ?? "").slice(0, 60)}`), window.__w.sent.filter(([, m]) => !/ping|stats/.test(m.type)).slice(-12).map(([t, m]) => `${Math.round(t)} ${m.type} ${m.event ?? ""} ${m.turn_id ?? ""}`)]).catch(() => null);
  console.log(String(e), JSON.stringify(last, null, 1), said.slice(-700));
} finally {
  await browser?.close();
  server.kill();
  result.server = said.slice(-6000);
  if (LIVE) {
    writeFileSync(resolve(process.env.OUT), JSON.stringify({ tries: result.live ?? [], who: WHO, graphics: result.graphics, errors: result.errors, ...(result.errors.length && { server: said.slice(-1500) }) }));
    rmSync(made, { recursive: true, force: true });
  } else writeFileSync(resolve(OUT, `${TALK ? `talk-${TALK}` : `${path}-${SEED}${TONE ? "-tone" : ""}`}.json`), JSON.stringify(result));
}
console.log(`${result.tries.length} tries, ${result.errors.length} errors, ${result.graphics}`, result.errors.slice(0, 3).join("\n").slice(0, 600));
process.exit(result.errors.length || result.checks.some(([, ok]) => !ok) ? 1 : 0);
