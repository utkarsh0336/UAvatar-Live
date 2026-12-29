// One talking face without any watermark: draws the avatar in front of a room, and lets it speak a recorded line
// with lip sync, looks, nods and small smiles. Everything runs in the visitor's browser.
import { OpenAvatarViewer as V } from './openavatar-viewer.js';
import { parseTags, anchorCues } from './openavatar-behaviour.js';
import { LIPS, SOUNDS } from './lips.js';
import { MotionPlayer, quietViewer } from './apply_motion.js';
V.setLexicon(SOUNDS);

async function json(file) {
  const r = await fetch(new URL(file, import.meta.url));
  if (!r.ok) throw new Error(file + ' ' + r.status);
  return r.json();
}

// One clock for captions, expression cues, echo suppression and resumption.
export function letters(text, words) {
  let cursor = 0, end = 0;
  const times = [];
  for (const { text: word, start, end: to } of words) {
    const at = text.toLowerCase().replaceAll('’', "'").indexOf(word, cursor);
    if (at < 0) throw new Error('Alignment differs at ' + word);
    while (times.length < at) times.push([end, end]);
    for (let i = 0; i < word.length; i++) {
      const step = (to - start) / word.length;
      times.push([start + step * i, start + step * (i + 1)]);
    }
    cursor = at + word.length;
    end = to;
  }
  while (times.length < text.length) times.push([end, end]);
  return times;
}

const pending = new Map();
export function prepare(key) {
  if (!pending.has(key)) pending.set(key, json('v/' + key + '.json').then(({ track, motion }) => {
    const line = spoken(key);
    const times = letters(line.text, track.words);
    Object.assign(line, { times, track, motion });
  }).catch((e) => {
    pending.delete(key); // Old cached pages can still speak using the original letter track.
    console.warn('Sofia timing', key, e);
  }));
  return pending.get(key);
}

const picture = (url) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
async function unpack(url, progress) {                 // the model files are stored gzipped, about half the size
  const r = await fetch(url); if (!r.ok) throw new Error('HTTP ' + r.status);
  let n = 0; const count = new TransformStream({ transform(part, out) { n += part.length; progress?.(n); out.enqueue(part); } });
  return new Response(r.body.pipeThrough(count).pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
}

// What is really said in a recorded line, letter by letter: the text, its looks ([smile] ...) and the times in seconds.
const read = {};
export function register(key, item) {
  const { text, track, motion } = item;
  read[key] = { text, times: letters(text, track.words), track, motion, tags: [] };
}
export function forget(key) { delete read[key]; }
export const spoken = (key) => (read[key] ||= (() => { const [tagged, from, to] = LIPS[key]; return { ...parseTags(tagged), times: from.map((t, i) => [t / 100, to[i] / 100]) }; })());

// Drawn with twice the pixels of the screen, for calm hair and clear eyes. What a slow device gives up, the least visible first: a new depth order in every
// frame, then the pixels in small steps. (On a laptop with Intel Iris Xe twice the pixels cost only 2 of 8 ms, the depth order costs 8 to 30 ms on one core.)
const LEVELS = [{ supersample: 2, sortEvery: 1 }, { supersample: 2, sortEvery: 2 }, { supersample: 1.6, sortEvery: 2 }, { supersample: 1.3, sortEvery: 2 }, { supersample: 1, sortEvery: 3 }];
const CALM = 30;                                       // frames per second while she only stands on the page: saves battery

export async function createFace(canvas, o) {
  const img = canvas.parentElement.querySelector('.sofia__body img');
  const [model, backdrop, idle] = await Promise.all([unpack(o.model, o.progress), picture(o.room), json('idle.json'), img?.decode()]);
  // In a small picture hair and lashes are fine lines already: sharpened, they would look drawn.
  const detail = () => ({ sharpen: canvas.clientHeight * devicePixelRatio > 640 ? .4 : .12, grain: .01 });
  const v = await V.create(canvas, { model, backdrop, hideClothes: {}, limits: { pitchDownDeg: 5, pitchUpDeg: 4, rollDeg: [-3, 4] }, background: '#20242a', render: { ...LEVELS[0], detail: detail(), maxFps: CALM } });
  // The small portrait does not need a full depth sort and two samples
  // per axis on every frame. Reserve that work for a large picture.
  const small = { supersample: 1.1, sortEvery: 4 };
  const quality = () => canvas.clientWidth <= 440
    ? (level === LEVELS.length - 1 ? { supersample: 1, sortEvery: 5 } : small)
    : LEVELS[level];
  const sized = new ResizeObserver(() => v.setRender({ ...quality(), detail: detail() }));
  sized.observe(canvas);
  let level = 0, slow = 0, quick = 0, tries = 2, since = performance.now(); const to = (n) => { level = n; slow = quick = 0; since = performance.now(); v.setRender(quality()); };
  const watch = setInterval(() => {
    if (document.hidden || !shown || performance.now() - since < 4000) return; const { fps } = v.stats;
    slow = fps < (canvas.clientWidth <= 440 ? 38 : 29) ? slow + 1 : 0; quick = fps > 50 ? quick + 1 : 0;
    if (slow && level < LEVELS.length - 1) to(canvas.clientWidth <= 440 ? LEVELS.length - 1 : level + 1); else if (quick > 9 && level && tries-- > 0) to(level - 1);
  }, 1000);
  const home = { yaw: 0, pitch: 0, zoom: o.zoom }; v.setPose(home);
  quietViewer(v);
  const body = new MotionPlayer(v, idle, img);
  // The first three frames can take a while on a busy device. The poster
  // is still opaque during this time, so the entrance starts at reveal.
  body.entered = Infinity;
  let rehearsal = null, disposed = false;
  if (new URLSearchParams(location.search).get('sofiaFilm') === 'rehearsal') {
    import('./film.js').then(m => m.rehearse(canvas)).then(player => {
      if (disposed) player.destroy();
      else rehearsal = player;
    }).catch(() => console.warn('Rehearsal unavailable, using the drawn avatar.'));
  }
  let src = null, gain = null, cues = [], clock = () => 0, lastNod = -Infinity;
  // These cues fade at both ends so interruptions never snap the eyes or head.
  let listeningAt = -Infinity, thinkingAt = -Infinity, side = 1;
  const pulse = (u) => u <= 0 || u >= 1 ? 0 : Math.sin(Math.PI * u) ** 2;
  // Let a vowel carry emphasis instead of nodding to a timer.
  function emphasis(line) {
    const phones = line.track?.phones ?? [];
    const stress = phones.filter(p => /1$/.test(p.phone) && p.start > .12 && p.start < 1.6)
      .sort((a, b) => (b.end - b.start) - (a.end - a.start))[0];
    if (!stress) return [];
    return [{ name: 'accent', t: stress.start - .2 }];
  }
  v.addLayer(() => {
    let smile = 0, browUp = 0, pitchDeg = 0, rollDeg = 0;
    const now = performance.now();
    const listening = pulse((now - listeningAt) / 820);
    browUp += listening * .105;
    rollDeg += listening * .36 * side;
    for (const cue of cues) {
      const u = clock() - cue.t;
      if (u < 0 || u > 1.2) continue;
      const w = Math.sin(Math.PI * u / 1.2) ** 2;
      if (['smile', 'grin', 'warm', 'laugh'].includes(cue.name)) smile += w * (cue.name === 'warm' ? .12 : .22);
      if (['brow', 'curious', 'concern'].includes(cue.name)) browUp += w * .24;
      if (['hmm', 'thinks', 'sad', 'wink'].includes(cue.name)) rollDeg += w * .75;
      if (cue.name === 'accent') {
        const weight = pulse(u / .56) * Math.min(1, Math.max(0, (src.buffer.duration - clock()) / .18));
        browUp += weight * .12;
        pitchDeg -= weight * .65;
      }
      if (cue.name === 'nod' && u < .55) pitchDeg -= Math.sin(Math.PI * u / .55) ** 2 * 1.3;
    }
    return { controls: { smile, browUp, xEyeSmile: smile * .55 }, pitchDeg, rollDeg };
  });
  const end = () => {
    rehearsal?.quiet(); src = null; cues = []; v.detachAudio(); body.rest();
  };
  const api = {
    v,
    speak(key, sound, ctx, at = 0) {
      api.quiet();
      api.listen();
      const line = spoken(key);
      const timings = line.times.map(([start, end], i) => ({ char: line.text[i], start, end }));
      cues = key.startsWith('live_') ? emphasis(line) : anchorCues(line.tags, timings);
      const track = line.track || { timings };
      const me = src = ctx.createBufferSource();
      me.buffer = sound;
      gain = ctx.createGain();
      me.connect(gain).connect(ctx.destination);
      const t0 = ctx.currentTime + (key.startsWith('live_') ? .03 : .06);
      v.attachAudio(me, { driver: 'timed', startTime: t0 - at });
      v.setDriver('timed', track);
      v.setTrack(track);
      clock = () => Math.max(at, ctx.currentTime - t0 + at - v.audioLatency);
      rehearsal?.speak(line, clock);
      if (line.motion) body.play(line.motion, clock);
      // Source completion precedes the last audible sample on wireless outputs.
      // Keep the timed lip driver attached until that sample reaches the ear.
      me.onended = function finish() {
        if (me !== src) return;
        const remaining = t0 + sound.duration - at + v.audioLatency - ctx.currentTime;
        if (remaining > 0 && ctx.state !== 'closed') {
          setTimeout(finish, Math.min(40, Math.max(6, remaining * 1000)));
        } else end();
      };
      me.start(t0, at);
      return t0;
    },
    volume(x) { if (src) gain.gain.setTargetAtTime(x, gain.context.currentTime, .035); },
    quiet() {
      if (!src) return;
      gain.gain.setTargetAtTime(0, src.context.currentTime, .012);
      src.stop(src.context.currentTime + .065);
      end();
    },
    listen() { v.setRender({ maxFps: 0 }); },
    think() {
      api.listen();
      const now = performance.now();
      if (now - thinkingAt > 3500) {
        thinkingAt = now;
        side = Math.random() < .5 ? -1 : 1;
        body.glance(side);
      }
    },
    rest() { v.setRender({ maxFps: CALM }); api.quiet(); },
    hears() {
      const now = performance.now();
      if (now - lastNod > 2600) { lastNod = listeningAt = now; v.nod({ deg: 1.05 + Math.random() * .45 }); }
    },
    show(on) { shown = on; on ? v.resume() : v.pause(); },
    destroy() { disposed = true; rehearsal?.destroy(); api.quiet(); clearInterval(watch); sized.disconnect(); document.removeEventListener('visibilitychange', seen); body.stop(); v.destroy(); },
  };
  let shown = true; const seen = () => { if (document.hidden) v.pause(); else if (shown) { v.resume(); } };
  document.addEventListener('visibilitychange', seen);
  // She is ready when she is really there to be seen: until then the still picture stays in front, otherwise the frame would be black for a moment.
  await new Promise((ok) => { let n = 0; const end = () => { off(); clearInterval(gone); ok(); }, off = v.on('frame', () => { if (++n > 2) end(); }), gone = setInterval(() => { if (!canvas.isConnected) end(); }, 300); });
  body.entered = body.now();
  body.nextBlink = body.entered + 2 + Math.random() * 2;
  return api;
}
