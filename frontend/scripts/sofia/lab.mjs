// The measuring place for Sofia's page: a microphone that plays known sounds, a stand-in for the recognition, and recorders for the microphone, her voice and every picture, all on one clock.
// Give it to Playwright: context.addInitScript(lab, { mic: "file" | "page", echo: dB or null, on: "listen, stop" or "" }). In the page: window.lab.
// The recognition is a stand-in (never the browser's own): it says the words that it is told, at the time it is told.
export function lab({ mic, echo, rate = 48000 }) {
  const L = (window.lab = { mic: [], out: [], frames: [], drawn: [], trace: [], says: [], states: [], clocks: [], waiting: [] });
  const RECORDER = `registerProcessor("lab-recorder", class extends AudioWorkletProcessor {
    constructor() { super(); this.a = []; this.silent = 1e9; this.loud = 0; }
    process([m, o], [out]) {
      const level = (x) => { let e = 0; if (x) for (const v of x) e += v * v; return x ? Math.sqrt(e / x.length) : 0; }, a = level(m[0]), b = Math.max(level(o[0]), level(o[1]));
      this.a.push(a, b); if (a > .008) { if (this.silent > sampleRate * .7) this.port.postMessage({ onset: currentTime }); this.silent = 0; } else this.silent += 128;
      if (this.a.length >= 64) { this.port.postMessage({ t: currentTime - 31 * 128 / sampleRate, a: this.a }); this.a = []; } return true;
    } });`;
  let ctx, recorder, dest, tap;
  const Real = window.AudioContext, connect = AudioNode.prototype.connect;
  async function prepare() {
    tap = ctx.createGain(); await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([RECORDER], { type: "text/javascript" })));
    recorder = new AudioWorkletNode(ctx, "lab-recorder", { numberOfInputs: 2, numberOfOutputs: 1 }); connect.call(tap, recorder, 0, 1); const quiet = ctx.createGain(); quiet.gain.value = 0; connect.call(recorder, quiet); connect.call(quiet, ctx.destination);
    recorder.port.onmessage = ({ data }) => { if (data.onset !== undefined) { L.waiting.splice(0).forEach((f) => f(data.onset)); return; } for (let i = 0; i < data.a.length; i += 2) { const t = data.t + (i / 2) * 128 / ctx.sampleRate; L.mic.push([t, data.a[i]]); L.out.push([t, data.a[i + 1]]); } };
    // The clock of the sound against the clock of the page: they drift, so it is noted all the time. The sound clock moves in steps and is never ahead: the largest difference is the true one.
    setInterval(() => { const t = performance.now(), d = ctx.currentTime * 1000 - t, last = L.clocks.at(-1); if (last && t - last[0] < 250) last[1] = Math.max(last[1], d); else L.clocks.push([t, d]); }, 7);
  }
  window.AudioContext = class extends Real { constructor(...a) { super(...a); if (!ctx) { ctx = L.ctx = this; L.ready = prepare(); } } };
  // Everything that goes to the loudspeaker goes to the recorder too.
  AudioNode.prototype.connect = function (to, ...a) { if (ctx && to === ctx.destination && this !== tap) connect.call(this, tap); return connect.call(this, to, ...a); };
  const media = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  navigator.mediaDevices.getUserMedia = async (o) => {
    await L.ready; let stream;
    if (mic === "file") stream = await media(o);
    else {
      dest = ctx.createMediaStreamDestination(); stream = new MediaStream(dest.stream.getAudioTracks());
      const hiss = ctx.createBuffer(1, rate, rate), d = hiss.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * .0006; const s = ctx.createBufferSource(); s.buffer = hiss; s.loop = true; connect.call(s, dest); s.start();
      // Her voice comes back from the loudspeaker: later, softer, and with the walls of the room.
      if (echo !== null) for (const [late, k] of [[.12, 1], [.133, .5], [.151, .35], [.177, .2], [.21, .1]]) { const w = ctx.createDelay(1), g = ctx.createGain(); w.delayTime.value = late; g.gain.value = 10 ** (echo / 20) * k; connect.call(tap, w); connect.call(w, g); connect.call(g, dest); }
    }
    connect.call(ctx.createMediaStreamSource(stream), recorder, 0, 0); return stream;
  };
  L.play = async (wav, at) => { const b = await ctx.decodeAudioData(Uint8Array.from(atob(wav), (c) => c.charCodeAt(0)).buffer), s = ctx.createBufferSource(); s.buffer = b; connect.call(s, dest); s.start(at); };
  class Recognition { results = []; start() { window.recognition = this; } stop() { const r = this.results.at(-1); if (r && !r.isFinal) setTimeout(() => window.words(r[0].transcript, true), 90); } abort() { if (window.recognition === this) window.recognition = null; } }
  window.SpeechRecognition = window.webkitSpeechRecognition = Recognition;
  window.words = (text, final) => { const r = window.recognition; if (!r) return; const x = Object.assign([{ transcript: text, confidence: 0.9 }], { isFinal: final }), n = r.results.length; if (n && !r.results[n - 1].isFinal) r.results[n - 1] = x; else r.results.push(x); L.trace.push(["words", performance.now(), { text, final }]); r.onresult?.({ results: r.results }); };
  // The engine, and the viewer that draws her.
  let module;
  Object.defineProperty(window, "SofiaAvatar", { configurable: true, get: () => module, set: (m) => (module = { create: (o) => {
    const { caption, state } = o.on; Object.assign(o.on, { trace: (what, t, more) => L.trace.push([what, t, more && { ...more }]), drawn: (t, x) => L.drawn.push([t, { ...x }]), caption: (w, t) => { L.says.push([performance.now(), w, t]); caption?.(w, t); }, state: (s) => { L.states.push([performance.now(), s]); state?.(s); } });
    return (window.sofia = m.create(o));
  } }) });
  L.watch = async () => { const { OpenAvatarViewer: V } = await import("/assets/sofia/v3/openavatar-viewer.js"), create = V.create.bind(V); V.create = async (...a) => { const v = (L.viewer = await create(...a)); v.on("frame", () => L.frames.push(performance.now())); return v; }; };
  L.onset = (ms = 20000) => new Promise((ok) => { const late = setTimeout(() => ok(null), ms); L.waiting.push((t) => { clearTimeout(late); ok(t); }); });
  L.sleep = (ms) => new Promise((r) => setTimeout(r, ms));
}
