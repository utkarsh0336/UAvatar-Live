// Sofia, the talking avatar of the UAvatar-Live home page.
// Everything runs in the visitor's browser: no server, no key, no cost. Face: face.js (OpenIris). Ears: ears.js. Brain: brain.js. Voice: recorded lines in v/.
// The page loads this file with <script type="module" src=".../sofia.js"> and then uses window.SofiaAvatar.create({ ... }).
import { createFace, spoken } from './face.js';
import { createEars, withoutEcho } from './ears.js';
import { createMind, NODS, PAGES, clean } from './brain.js';
import { LINES } from './lines.js';

const BASE = new URL('.', import.meta.url).href;
const QUIET = 120, PAUSE = 60;                         // no time limit; after 120 s without a word she asks, 60 s later the microphone closes
const FACE = { model: BASE + 'faces/sofia.bin', size: 23.2, room: BASE + 'img/room.jpg', zoom: .95, seed: 3 };
const SURE = /^(stop|wait|hold|hang|hi|hey|hello|no|sorry|excuse|sofia|sophia|open|show|go|take|what|how|why|when|who|where|which|can|could|do|does|is|are|will|tell|explain|but|actually|listen|please|let|i)$/;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// canvas()      the <canvas> on which she is drawn; a new one after unload(), because the old one has lost its drawing context
// page()        the page that is open now: 'home' | 'select' | 'call'
// can(page)     false when the visitor may not open that page yet (then she asks for the access code)
// go(page)      opens the page
// on            { state(state), caption(who, text), level(0..1), face('loading' | 'ready' | 'none', partDone) }
export function create({ canvas, page = () => 'home', can = () => true, go = () => {}, on = {} }) {
  let ctx = null, live = null, loading = null, state = 'off', turn = 0, playing = null, justSaid = { text: '', until: 0 }, plain = null, softer = false, typed = false, said = '', pause = 0, blind = 0, gone = false;
  const clips = {}, mind = createMind(), call = { on: false, begin: 0, heard: 0, asked: false };
  const clip = (id) => (clips[id] ||= fetch(`${BASE}v/${id}.mp3`).then((r) => { if (!r.ok) throw new Error('voice ' + id); return r.arrayBuffer(); }).then((b) => ctx.decodeAudioData(b)));
  const place = () => (playing ? Math.max(0, playing.from + ctx.currentTime - playing.t0) : 0);         // where she is in the line, in seconds
  const upTo = (id, t) => { const s = spoken(id), i = s.times.findIndex(([a]) => a > t); return i < 0 ? s.text : s.text.slice(0, i); };   // her words up to the time t
  const set = (s) => { state = s; on.state?.(s); }, caption = (who, t) => on.caption?.(who, t), heard = () => { call.heard = performance.now(); call.asked = false; };

  // ---------- face
  function load() {
    return loading ||= (async () => {
      on.face?.('loading', 0);
      try {
        const sheet = canvas(), f = await createFace(sheet, { ...FACE, progress: (n) => on.face?.('loading', Math.min(1, n / 1e6 / FACE.size)) });
        if (gone || !loading || sheet !== canvas()) { f.destroy(); return false; }
        live = f; on.face?.('ready', 1); if (call.on) live.listen(); return true;
      } catch (e) { console.warn('Sofia:', e); on.face?.('none', 0); return false; }                      // no WebGL2: the picture stays, the voice still works
    })();
  }
  function unload() { const f = live; live = null; loading = null; f?.destroy(); on.face?.('none', 0); }   // gives the graphics memory back, for example before a call with Nancy

  // ---------- voice
  function hush() {
    turn++; if (playing) { justSaid = { text: upTo(playing.id, place() + .2), until: performance.now() + 3000 }; clearInterval(playing.caption); playing = null; }
    softer = false; ears.speaking = false; live?.quiet(); try { plain?.stop(); } catch {} plain = null;
  }
  // Says one line (from the time `from` in it). Resolves to true when it was heard to its end.
  async function say(id, from = 0, rest = []) {
    hush(); const mine = turn; let sound; try { sound = await clip(id); } catch (e) { console.warn('Sofia:', e); delete clips[id]; caption('Sofia', LINES[id]); await sleep(1500); return mine === turn; } if (mine !== turn) return false;
    set('speaking'); ears.speaking = true; let t0;
    if (live) t0 = live.speak(id, sound, ctx, from);
    else { plain = ctx.createBufferSource(); plain.buffer = sound; plain.connect(ctx.destination); t0 = ctx.currentTime + .05; plain.start(t0, from); }
    playing = { id, from, t0, rest }; mind.last = id; writeAlong(id);
    await sleep((sound.duration - from) * 1000 + 120); if (mine !== turn) return false;
    clearInterval(playing.caption); caption('Sofia', LINES[id]); justSaid = { text: spoken(id).text, until: performance.now() + 1500 }; playing = null; ears.speaking = false; mind.spoke(id);
    return true;
  }
  // The caption grows with her voice, and stays where she was stopped.
  function writeAlong(id) {
    const shown = LINES[id].split(' '), line = spoken(id), starts = []; let k = 0;
    const words = [...line.text.matchAll(/\S+/g)].map((m) => line.times[m.index][0]);
    for (const w of shown) { starts.push(words[Math.min(k, words.length - 1)]); k += /UAvatar/.test(w) ? 2 : 1; }
    let last = -1; const step = () => { const t = place(); let n = 0; while (n < starts.length && starts[n] <= t + .12) n++; if (n !== last) { last = n; caption('Sofia', shown.slice(0, Math.max(1, n)).join(' ')); } };
    playing.caption = setInterval(step, 70); step();
  }
  const lower = () => { if (!softer && playing) { softer = true; live?.volume(.28); } }, louder = () => { if (softer) { softer = false; live?.volume(1); } };

  // ---------- ears: always on during the talk
  const lang = /Calcutta|Kolkata/.test(Intl.DateTimeFormat().resolvedOptions().timeZone) ? 'en-IN' : 'en-US';
  const ears = makeEars();
  function makeEars() {
    return createEars({ lang, onWords: words, onVoice: voice, onLevel: (x) => on.level?.(x), onLost() { set(state); caption('', 'The microphone is not available here. Type instead, and I will still answer aloud.'); } });
  }
  function stopHer() {                                   // the visitor speaks: she stops at once, looks at them and listens
    if (!playing) return; mind.interrupted({ id: playing.id, at: place(), rest: playing.rest }); hush(); set('listening'); live?.listen();
  }
  function voice(isOn, ms) {
    if (!call.on || !playing) return;
    if (isOn && ms > 140) lower();                       // someone starts to speak: she gets quieter while the words arrive
    if (isOn && ms > 850) { const cut = { ...playing, at: place() }; stopHer(); clearTimeout(blind); blind = setTimeout(() => { if (call.on && state === 'listening' && !said && !pause) resume(cut); }, 2600); }   // clearly a voice, even without words yet
    if (!isOn) setTimeout(() => { if (!ears.voice) louder(); }, 450);                                   // only a cough: she goes on
  }
  function words(sure, maybe) {
    if (!call.on) return;
    // Loudspeakers: her own words can come back through the microphone. With echo cancelling this is rare, and only while she speaks.
    const clear = ears.cancelsEcho && ears.heardVoice(1200), own = playing ? upTo(playing.id, place() + .6) : !clear && performance.now() < justSaid.until ? justSaid.text : '', after = !playing;
    const mine = (t) => (t && own ? withoutEcho(t, own, clear ? 4 : 2, after) : t), a = mine(sure), b = mine(maybe), all = [said, a, b].filter(Boolean).join(' ').trim(); if (!all) return;
    if (playing) {
      const w = clean(all).trim().split(' ').filter(Boolean); if (!w.length) return;
      if (NODS.test(clean(all))) { if (a) { said = ''; louder(); } return; }                           // "mm-hmm", "okay": she goes on
      if (w.length < 2 && !SURE.test(w[0]) && !a) return; stopHer();
    } else if (state === 'thinking') { turn++; set('listening'); live?.listen(); }                     // more words before she began: take them too
    clearTimeout(blind); if (a) said = (said + ' ' + a).trim();
    heard(); caption('You', all); live?.hears();
    // The visitor's turn is over after a short silence: sooner when the words are final, later when more may come.
    clearInterval(pause); const since = performance.now(); pause = setInterval(() => {
      const t = performance.now() - since, still = ears.cancelsEcho ? ears.silence() : 1e4;
      if (b ? (ears.cancelsEcho && t > 600 && still > 650) || t > (ears.cancelsEcho ? 2400 : 1500) : (t > 300 && still > 380) || t > 1300) { clearInterval(pause); pause = 0; said = ''; answer(all); }
    }, 60);
  }

  // ---------- the talk
  function waitForWords() { set('listening'); live?.listen(); }
  async function start(first) {
    if (call.on) { if (first) ask(first); return; }
    ctx ||= new AudioContext(); ctx.resume(); call.on = true; call.begin = performance.now(); heard(); said = ''; typed = !!first; set('connecting'); caption('', 'One moment, please.');
    if (first) ears.mute(true); else { ears.mute(false); await ears.open(ctx); if (!call.on) return; ears.start(); }     // a typed question needs no microphone
    set(state); await Promise.race([load(), sleep(9000)]); if (!call.on) return;
    if (first) answer(first); else if (state === 'connecting' && !said) run({ play: ['hi'], open: null });
    for (const id of ['hear', 'wait', 'goon', 'what', 'how', 'select', 'nancy', 'price', 'unknown', 'again']) clip(id).catch(() => {});
  }
  function stop(message = 'The talk has ended. Press the button to start again.') {
    if (!call.on) return; clearInterval(pause); clearTimeout(blind); pause = 0; hush(); ears.stop(); call.on = false; set('off'); live?.rest(); caption('', message);
  }
  async function answer(t) {
    hush(); clearInterval(pause); pause = 0; said = ''; heard(); const mine = turn; caption('You', t); set('thinking'); live?.think();
    const before = mind.last, plan = mind.reply(t); await sleep(220); if (mine !== turn) return;
    if (plan.listen) return waitForWords();
    const id = plan.play[0];
    if (id === 'repeat') plan.play = [before || 'hi'];
    if (id === 'down') scrollBy({ top: innerHeight * .8, behavior: 'smooth' });
    if (id === 'up') { scrollTo({ top: 0, behavior: 'smooth' }); return waitForWords(); }
    if (id === 'next') { plan.open = PAGES[Math.min(PAGES.length - 1, PAGES.indexOf(page()) + 1)]; plan.play = [plan.open]; }
    run(plan);
  }
  async function run(plan) {
    let last = null;
    if (plan.open && !can(plan.open)) plan = { play: ['locked'], open: null };
    else if (plan.open === 'call') last = 'call';        // she says it first: the call page needs the microphone for itself
    else if (plan.open) go(plan.open);
    const list = [...plan.play];
    while (list.length) { const id = list.shift(), from = plan.skipFirst ? after(id, ', ') : 0; if (!(await say(id, from, [...list]))) return; }
    if (last) { stop(''); return go(last); }
    if (plan.resume) return resume(plan.resume);
    if (plan.end) return stop();
    waitForWords();
  }
  const after = (id, mark) => { const s = spoken(id), i = s.text.indexOf(mark); return i < 0 ? 0 : Math.max(0, s.times[i + mark.length][0] - .04); };
  // Goes on from the beginning of the sentence in which she was stopped.
  async function resume(cut) {
    const s = spoken(cut.id), now = Math.max(0, s.times.findLastIndex(([t]) => t <= cut.at)), end = s.times.at(-1)[1]; let from = 0;
    for (const m of s.text.matchAll(/[.?!:] +/g)) if (m.index + m[0].length <= now) from = s.times[m.index + m[0].length][0] - .04;
    const list = [...(cut.rest || [])];
    if (end - cut.at > .5) { if (!(await say(cut.id, Math.max(0, from), list))) return; } else if (!list.length) return waitForWords();
    run({ play: list, open: cut.id === 'call' ? 'call' : null });
  }
  const watch = setInterval(() => {
    if (!call.on || state !== 'listening') return; const quiet = (performance.now() - call.heard) / 1000;
    if (quiet > QUIET + PAUSE) stop('It was quiet, so the microphone is closed now. Press the button to go on.');
    else if (quiet > QUIET && !call.asked) { call.asked = true; run({ play: ['still'], open: null }); }
  }, 250);
  function ask(t) { t = t.trim(); if (!t) return; if (!call.on) return void start(t); if (playing) stopHer(); answer(t); }
  return {
    load, unload, start, stop, ask, interrupt() { if (playing) stopHer(); },
    async mute(quiet) { ears.mute(quiet); if (!quiet) { typed = false; await ears.open(ctx); if (call.on) ears.start(); } set(state); },
    show(visible) { live?.show(visible); },
    destroy() { gone = true; stop(''); clearInterval(watch); unload(); ctx?.close(); ctx = null; },
    get on() { return call.on; }, get muted() { return ears.muted; }, get hears() { return ears.words && !typed; }, get state() { return state; }, get place() { return place(); }, get line() { return playing?.id || null; },
  };
}
window.SofiaAvatar = { create };
