// One talking face without any watermark: draws the avatar in front of a room, and lets it speak a recorded line
// with lip sync, looks, nods and small smiles. Everything runs in the visitor's browser.
import { OpenAvatarViewer as V } from './openavatar-viewer.js';
import { createBehaviour, parseTags, anchorCues, makePersona } from './openavatar-behaviour.js';
import { LIPS, SOUNDS } from './lips.js';
V.setLexicon(SOUNDS);

const picture = (url) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
async function unpack(url, progress) {                 // the model files are stored gzipped, about half the size
  const r = await fetch(url); if (!r.ok) throw new Error('HTTP ' + r.status);
  let n = 0; const count = new TransformStream({ transform(part, out) { n += part.length; progress?.(n); out.enqueue(part); } });
  return new Response(r.body.pipeThrough(count).pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}

// What is really said in a recorded line, letter by letter: the text, its looks ([smile] ...) and the times in seconds.
const read = {};
export const spoken = (key) => (read[key] ||= (() => { const [tagged, from, to] = LIPS[key]; return { ...parseTags(tagged), times: from.map((t, i) => [t / 100, to[i] / 100]) }; })());

// Drawn with twice the pixels of the screen, for calm hair and clear eyes. What a slow device gives up, the least visible first: a new depth order in every
// frame, then the pixels in small steps. (On a laptop with Intel Iris Xe twice the pixels cost only 2 of 8 ms, the depth order costs 8 to 30 ms on one core.)
const LEVELS = [{ supersample: 2, sortEvery: 1 }, { supersample: 2, sortEvery: 2 }, { supersample: 1.6, sortEvery: 2 }, { supersample: 1.3, sortEvery: 2 }, { supersample: 1, sortEvery: 3 }];
const CALM = 30;                                       // frames per second while she only stands on the page: saves battery

export async function createFace(canvas, o) {
  const [model, backdrop] = await Promise.all([unpack(o.model, o.progress), picture(o.room)]);
  // In a small picture hair and lashes are fine lines already: sharpened, they would look drawn.
  const detail = () => ({ sharpen: canvas.clientHeight * devicePixelRatio > 640 ? .4 : .12, grain: .01 });
  const v = await V.create(canvas, { model, backdrop, background: '#20242a', render: { ...LEVELS[0], detail: detail(), maxFps: CALM } });
  const sized = new ResizeObserver(() => v.setRender({ detail: detail() })); sized.observe(canvas);
  let level = 0, slow = 0, quick = 0, tries = 2, since = performance.now(); const to = (n) => { level = n; slow = quick = 0; since = performance.now(); v.setRender(LEVELS[n]); };
  const watch = setInterval(() => {
    if (document.hidden || !shown || !document.hasFocus() || performance.now() - since < 4000) return; const { fps } = v.stats;
    slow = fps < 22 ? slow + 1 : 0; quick = fps > 50 ? quick + 1 : 0;
    if (slow > 2 && level < LEVELS.length - 1) to(level + 1); else if (quick > 9 && level && tries-- > 0) to(level - 1);
  }, 1000);
  const home = { yaw: 0, pitch: 0, zoom: o.zoom }; v.setPose(home);
  // In a video call the teacher looks at the visitor most of the time, with short glances away.
  const gaze = { listen: { onS: [4, 7], awayS: [.4, .7] }, speak: { onS: [2.6, 4.4], awayS: [.5, .9] }, idle: { onS: [3, 6], awayS: [.6, 1.2] }, turnStartAwayS: [.25, .5] };
  const b = createBehaviour(v, { persona: makePersona(o.seed, { seed: o.seed }), config: { gaze, idleAfterS: 1e6, analysisAsync: true, noControls: ['xSmileOpen', 'xSmileAh'] } });
  let warm = .3, warmTo = .3;                          // a soft smile between the lines, smaller while the lips speak
  v.addLayer(({ dt }) => { warm += (warmTo - warm) * Math.min(1, dt * 3); return { controls: { smile: warm, xEyeSmile: warm * 1.4 } }; });
  const calm = { valence: .35, arousal: .45, engagement: .8 }; b.setMood(calm); b.setState('idle'); b.setDirector(true);
  let src = null, gain = null, lastNod = 0;
  const api = {
    v, b,
    // Plays the recorded line `key`, from the time `at` in it, and moves the face with it.
    speak(key, sound, ctx, at = 0) {
      api.quiet(); const { text, tags, times } = spoken(key), whole = times.map(([start, end], i) => ({ char: text[i], start, end })), first = Math.max(0, whole.findIndex((t) => t.start >= at - .02));
      const timings = whole.slice(first).map((t) => ({ char: t.char, start: Math.max(0, t.start - at), end: Math.max(0, t.end - at) })), cues = anchorCues(tags, whole).filter((c) => c.t >= at - .05).map((c) => ({ ...c, t: c.t - at, wordEnd: c.wordEnd - at, phraseEnd: c.phraseEnd - at }));
      src = ctx.createBufferSource(); src.buffer = sound; gain = ctx.createGain(); src.connect(gain).connect(ctx.destination); const t0 = ctx.currentTime + .06;
      v.attachAudio(src, { driver: 'timed', startTime: t0 }); v.setDriver('timed', { timings }); v.setTrack({ timings });
      b.setDirector(false); b.auto = true; warmTo = .1; const me = src; src.onended = () => { warmTo = .3; if (src === me) src = null; };      // the end of a line is no interruption: her face stays with the visitor, and the next line can follow
      const pcm = sound.getChannelData(0), part = at ? pcm.slice(Math.round(at * sound.sampleRate)) : pcm;
      b.speak({ pcm: part, sampleRate: sound.sampleRate, timings, cues, duration: sound.duration - at, clock: () => Math.max(0, ctx.currentTime - t0 - v.audioLatency) });
      src.start(t0, at); return t0;
    },
    volume(x) { if (gain && src) gain.gain.setTargetAtTime(x, gain.context.currentTime, .035); },
    quiet() {                                          // stops at once, with a short fade so that nothing clicks
      if (!src) return; const s = src, g = gain; src = null; try { g.gain.setTargetAtTime(0, s.context.currentTime, .025); s.stop(s.context.currentTime + .14); } catch {}
      v.detachAudio(); b.yield(); warmTo = .3;
    },
    listen() { v.setRender({ maxFps: 0 }); warmTo = .3; b.setDirector(false); b.auto = true; b.setState('listening'); },
    think() { warmTo = .15; b.setDirector(false); b.auto = true; b.think(); },
    rest() { v.setRender({ maxFps: CALM }); api.quiet(); b.auto = true; b.setMood(calm); b.setState('idle'); b.setDirector(true); },
    hears() { const now = performance.now(); if (now - lastNod > 2600) { lastNod = now; v.nod({ deg: 2.2 }); } },   // a small nod while the visitor speaks
    show(on) { shown = on; on ? v.resume() : v.pause(); },
    destroy() { api.quiet(); clearInterval(watch); sized.disconnect(); document.removeEventListener('visibilitychange', seen); try { b.stop?.(); b.destroy?.(); } catch {} v.destroy(); },
  };
  let shown = true; const seen = () => { if (document.hidden) v.pause(); else if (shown) { v.resume(); b.noticeUser(); } };
  document.addEventListener('visibilitychange', seen);
  // She is ready when she is really there to be seen: until then the still picture stays in front, otherwise the frame would be black for a moment.
  await new Promise((ok) => { let n = 0; const end = () => { off(); clearInterval(gone); ok(); }, off = v.on('frame', () => { if (++n > 2) end(); }), gone = setInterval(() => { if (!canvas.isConnected) end(); }, 300); });
  return api;
}
