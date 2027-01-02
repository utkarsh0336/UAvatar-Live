// A small world for the tests of Sofia's engine without a browser: its own clock, a sound system that only keeps time, a viewer that draws nothing and writes down what it was told.
// Stand-ins, all of them. Real is what is tested: sofia.js, ears.js, brain.js, face.js with the movement, listen.js. A green test here is logic, never a picture.
//   const w = await world("v4", { interaction: "stop" });   w.diary: everything that happened, with its time
//   await w.run(500);  w.words("what is", false);  w.loud(true);  w.near("maybe");
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { gzipSync } from "node:zlib";

const PUBLIC = new URL("../../public/", import.meta.url), VIEWER = "data:text/javascript,export const OpenAvatarViewer = { setLexicon() {}, create: (...a) => globalThis.sofiaWorld.viewer(...a) };";
let hooked = false, loads = 0;
const real = { setTimeout: globalThis.setTimeout, setImmediate: globalThis.setImmediate, random: Math.random };
const turn = () => new Promise((r) => real.setImmediate(r));

export async function world(version, { interaction = "", probe = { live: false }, seed = 5, timeZone = "Asia/Kolkata", receive = null } = {}) {
  if (!hooked) { hooked = true; registerHooks({ resolve(name, context, next) {
    if (name.endsWith("openavatar-viewer.js")) return { url: VIEWER, shortCircuit: true };
    const found = next(name, context), fresh = /\/assets\/sofia\/.*(\?\d+)$/.exec(context.parentURL ?? "")?.[1];                  // every world has modules of its own: they remember what was said
    return fresh && !found.url.includes("?") ? { ...found, url: found.url + fresh } : found;
  } }); }
  // ---------- time
  let now = 1000, number = 0; const timers = new Map(), diary = [];
  const note = (what, ...more) => diary.push([Math.round(now), what, ...more]);
  const add = (f, ms, every) => { timers.set(++number, { f, at: now + Math.max(1, ms || 0), every: every && Math.max(1, ms || 0), n: number }); return number; }, drop = (n) => timers.delete(n);
  const set = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  set("setTimeout", (f, ms) => add(f, ms)); set("setInterval", (f, ms) => add(f, ms, true)); set("clearTimeout", drop); set("clearInterval", drop);
  Object.defineProperty(performance, "now", { value: () => now, configurable: true });
  let s = seed; Math.random = () => { s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  AbortSignal.timeout = () => new AbortController().signal;
  const Zone = Intl.DateTimeFormat; if (!Zone.sofia) { const fake = function (...a) { return Object.assign(new Zone(...a), { resolvedOptions: () => ({ timeZone: fake.zone }) }); }; fake.sofia = true; Intl.DateTimeFormat = fake; } Intl.DateTimeFormat.zone = timeZone;
  // ---------- sound
  let level = 0.0004; const sounds = new WeakMap(); let sources = [], node = null;
  class Param { constructor() { this.value = 1; } setTargetAtTime(x) { this.value = x; note("loudness", x); } }
  const part = (kind, more = {}) => ({ kind, context: ctx, out: [], connect(to) { this.out.push(to); return to; }, disconnect() {}, ...more });
  const ctx = {
    state: "running", sampleRate: 48000, outputLatency: .02, baseLatency: .01, destination: { kind: "loudspeaker" }, get currentTime() { return now / 1000; }, resume() {}, close() {},
    createGain: () => part("gain", { gain: new Param() }), createMediaStreamSource: () => part("microphone"),
    createAnalyser: () => part("meter", { getFloatTimeDomainData(d) { d.fill(level); } }),
    createBufferSource() {
      const me = part("voice", { start(at, from = 0) { me.at = at; me.from = from; me.end = at + me.buffer.duration - from; sources.push(me); note("sound begins", me.buffer.id, +from.toFixed(3)); add(() => finish(me), (me.end - now / 1000) * 1000); }, stop(at = now / 1000) { if (me.done) return; me.end = Math.min(me.end, at); note("sound stops", me.buffer.id); add(() => finish(me), (me.end - now / 1000) * 1000); } });
      return me;
    },
    decodeAudioData: async (b) => sounds.get(b),
    audioWorklet: { addModule: async () => {} },
  };
  const finish = (me) => { if (me.done || now / 1000 < me.end - .0005) return; me.done = true; sources = sources.filter((x) => x !== me); me.onended?.(); };
  set("AudioWorkletNode", class { constructor(_, name, o) { Object.assign(this, part(name, { options: o })); node = this; this.port = { onmessage: null, postMessage: (x) => note("to the listener", x) }; } });
  // ---------- ears
  class Recognition { results = []; start() { world.recognition = this; note("listens in", this.lang); } stop() { note("asked to finish"); } abort() { if (world.recognition === this) world.recognition = null; } }
  world.recognition = null;
  const track = { enabled: true, stop() {}, getSettings: () => ({ echoCancellation: true }) };
  set("navigator", { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [track], getAudioTracks: () => [track] }) } });
  // ---------- page and files
  const img = { decode: async () => {}, parentElement: { clientHeight: 500 }, style: {} }, canvas = { parentElement: { querySelector: () => img }, clientHeight: 500, clientWidth: 400, isConnected: true };
  set("window", globalThis); set("SpeechRecognition", Recognition); set("location", { search: "" }); set("devicePixelRatio", 1); set("document", { hidden: false, addEventListener() {}, removeEventListener() {} });
  set("ResizeObserver", class { observe() {} disconnect() {} }); set("Image", class { set src(_) { queueMicrotask(() => this.onload()); } });
  set("fetch", async (url, options) => {
    url = String(url); const body = options?.body && JSON.parse(options.body); note("asks for", body ? body : url.replace(/^.*\/assets\/sofia\//, ""));
    if (body) return body.probe ? Response.json(typeof probe === "function" ? probe() : probe) : receive ? receive(body, options.signal) : new Response("", { status: 503 });
    if (url.includes("iris")) { unpacking = true; return new Response(gzipSync(Buffer.from("model"))); }
    const file = new URL(url.replace(/^.*\/assets\/sofia\//, "assets/sofia/"), PUBLIC);
    if (!url.endsWith(".mp3")) return new Response(readFileSync(file));
    const id = url.match(/([^/]+)\.mp3$/)[1], b = new ArrayBuffer(8); sounds.set(b, { id, duration: JSON.parse(readFileSync(new URL(String(file).replace(".mp3", ".json")), "utf8")).seconds }); return { ok: true, arrayBuffer: async () => b };
  });
  // ---------- the face: the layers are asked 30 times a second, as for a picture
  const layers = new Set(), frame = new Set(); let unpacking = false, preset = { idle: { sway: {}, gaze: { aversion: {} }, blink: {} }, speech: { beat: {} } }, last = null;
  const sum = () => { const o = {}; for (const f of layers) { const r = f() ?? {}; for (const [k, x] of Object.entries({ ...r, ...r.controls, gx: r.gaze?.x, gy: r.gaze?.y })) if (typeof x === "number") o[k] = (o[k] ?? 0) + x; } return o; };
  const pictures = [];
  world.viewer = async () => (unpacking = false, {
    stats: { fps: 60 }, figureY: .4, audioLatency: .02, addLayer(f) { layers.add(f); return () => layers.delete(f); }, on(_, f) { frame.add(f); return () => frame.delete(f); }, getPreset: () => preset, setPreset(p) { preset = p; }, getRender: () => ({}), setRender() {}, setPose() {},
    setFigure(f) { last = f; }, nod(o) { note("nods", o); }, attachAudio(_, o) { note("lips begin", +(o.startTime - now / 1000).toFixed(3)); }, detachAudio() { note("lips rest"); }, setDriver() {}, setTrack() {}, pause() {}, resume() {}, destroy() {},
  });
  globalThis.sofiaWorld = world;
  set("SofiaAvatar", undefined);
  await import(new URL(`assets/sofia/${version}/sofia.js?${++loads}`, PUBLIC));
  const engine = globalThis.SofiaAvatar.create({
    canvas: () => canvas, audio: () => ctx, interaction, go: (p) => note("opens", p), show: (p) => note("shows", p),
    on: { state: (x) => note("state", x), caption: (who, t) => note("says", who, t), face: (x) => note("face", x), trace: (what, t, more) => note("trace", what, more) },
  });
  const me = {
    engine, diary, pictures, get now() { return now; }, get speaking() { return sources.filter((x) => now / 1000 >= x.at && now / 1000 < x.end).map((x) => x.buffer.id); }, get node() { return node; }, get lang() { return world.recognition?.lang; },
    /** Lets the time go by. */
    async run(ms) {
      const end = now + ms; for (let n = 0; n < 6; n++) await turn();
      for (;;) {
        while (unpacking) await new Promise((r) => real.setTimeout(r, 1));                                          // the model is unpacked by another thread: the clock waits for it
        const next = [...timers.values()].sort((a, b) => a.at - b.at || a.n - b.n)[0]; if (!next || next.at > end) break;
        now = Math.max(now, next.at); if (next.every) { next.at = now + next.every; next.n = ++number; } else timers.delete([...timers].find(([, x]) => x === next)[0]);
        next.f(); for (let n = 0; n < 3; n++) await turn();
      }
      now = end;
    },
    words(text, final) { const r = world.recognition; if (!r) return; const x = Object.assign([{ transcript: text }], { isFinal: final }), n = r.results.length; if (n && !r.results[n - 1].isFinal) r.results[n - 1] = x; else r.results.push(x); r.onresult?.({ results: r.results }); },
    loud(on) { level = on ? .1 : .0004; },
    /** What the listener in the audio thread would say; `ago`: it happened so many ms before. */
    near(e, more = {}, ago = 0) { node?.port.onmessage?.({ data: { e, t: (now - ago) / 1000, ...more } }); },
    since: (t, what) => diary.filter((x) => x[0] >= t && (!what || x[1] === what)),
    close() { engine.destroy(); timers.clear(); Math.random = real.random; },
  };
  const picture = () => { const o = sum(); if (layers.size) pictures.push([Math.round(now), { ...o, size: last?.s }]); for (const f of [...frame]) f(); };
  add(picture, 33, true);
  return me;
}
