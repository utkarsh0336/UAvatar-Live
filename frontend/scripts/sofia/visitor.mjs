// A simulated visitor for the tests of Sofia. Give it to Playwright: context.addInitScript(visitor).
// The voice is noise, and a stand-in for the browser's speech recognition delivers the words with the timing of the real one.
// In the page: voice(true | false), words(text, isFinal), window.said (every line she has started) and window.sofia (her engine).
export function visitor() {
  // The microphone: near silence, and noise while the visitor "speaks".
  let ctx, gain, dest;
  const mic = () => {
    if (ctx) return;
    ctx = new AudioContext();
    dest = ctx.createMediaStreamDestination();
    const noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate), d = noise.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    const source = ctx.createBufferSource();
    source.buffer = noise;
    source.loop = true;
    gain = ctx.createGain();
    gain.gain.value = 0.0002;
    source.connect(gain).connect(dest);
    source.start();
  };
  navigator.mediaDevices.getUserMedia = async () => {
    mic();
    await ctx.resume();
    return new MediaStream(dest.stream.getAudioTracks().map((t) => t.clone()));
  };
  window.voice = (on) => {
    mic();
    gain.gain.value = on ? 0.12 : 0.0002;
  };
  // Speech recognition: words("what is", false) is a guess, words("what is this", true) the final text.
  class Recognition {
    results = [];
    start() {
      window.recognition = this;
    }
    abort() {
      if (window.recognition === this) window.recognition = null;
    }
  }
  window.SpeechRecognition = window.webkitSpeechRecognition = Recognition;
  window.words = (text, final) => {
    const r = window.recognition;
    if (!r) return;
    const result = Object.assign([{ transcript: text, confidence: 0.9 }], { isFinal: final }), n = r.results.length;
    if (n && !r.results[n - 1].isFinal) r.results[n - 1] = result;
    else r.results.push(result);
    r.onresult?.({ results: r.results });
  };
  // What she says: every start of a recorded line, with the place in the line.
  window.said = [];
  let module, was = null;
  Object.defineProperty(window, "SofiaAvatar", { configurable: true, get: () => module, set: (m) => (module = { create: (o) => (window.sofia = m.create(o)) }) });
  setInterval(() => {
    const s = window.sofia, line = s?.line ?? null, at = s?.place ?? 0;
    if (line && (line !== was?.line || at < was.at - 0.05)) window.said.push({ line, from: +at.toFixed(2), to: at, t: Math.round(performance.now()) });
    else if (line && window.said.length) window.said.at(-1).to = +at.toFixed(2);
    was = line ? { line, at } : null;
  }, 15);
}
