// Sofia, the talking avatar of the UAvatar-Live home page.
// Prepared replies work offline. Unmatched questions can use the optional local service. Face: face.js. Ears: ears.js. Brain: brain.js. Voice: recorded lines in v/.
// The page loads this file with <script type="module" src=".../sofia.js"> and then uses window.SofiaAvatar.create({ ... }).
import { available, receive, protect, needsAnswer, asksCompany } from './live.js';
import { createFace, spoken, prepare, register, forget } from './face.js';
import { createEars, withoutEcho, beyond, join } from './ears.js';
import { createMind, LIVE_CUES, sense, NODS, PAGES, SECTIONS, clean } from './brain.js';
import { LINES } from './lines.js';

let nextSentence = 0;
// Keep the complete thought after a pause. The synthesizer reads the
// initial "Hm" as a separate word, and an AI cannot claim a question is new.
const cueStart = { think_1: 'Good question. ', think_2: 'Hm, ', think_5: "I haven't been asked that before. " };
const prefix = id => cueStart[id] && LINES[id]?.startsWith(cueStart[id]) ? cueStart[id].length : 0;
function visibleLine(id, from) {
  if (!from || !prefix(id)) return LINES[id];
  const text = LINES[id].slice(prefix(id));
  return text[0].toUpperCase() + text.slice(1);
}
const BASE = new URL('.', import.meta.url).href;
const QUIET = 120, PAUSE = 60, SHY = 12;               // no time limit; after 120 s without a word she asks, 60 s later the microphone closes. A visitor who says nothing after the greeting gets one hint after 12 s
const FACE = { model: '/local-media/sofia/iris-26.bin', size: 19.69, room: BASE + 'img/room.jpg', zoom: 0.945, seed: 3 };
const SURE = /^(stop|wait|hold|hang|hi|hey|hello|no|sorry|excuse|sofia|sophia|open|show|go|take|what|how|why|when|who|where|which|can|could|do|does|is|are|will|tell|explain|but|actually|listen|please|let|i)$/;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// canvas()      the <canvas> on which she is drawn; a new one after unload(), because the old one has lost its drawing context
// page()        the page that is open now: 'home' | 'select' | 'create' | 'call'
// can(page)     false when the visitor may not open that page yet (then she asks for the access code)
// go(page)      opens the page; a page that may not be opened yet: the box for the access code
// show(part)    scrolls to a part of the first page (an id from SECTIONS in brain.js), or 'down' / 'up'
// audio()       the AudioContext to speak with: made in the click itself, because browsers allow sound only then
// on            { state(state), caption(who, text), level(0..1), face('loading' | 'ready' | 'none', partDone) }
export function create({ canvas, page = () => 'home', can = () => true, go = () => {}, show = () => {}, audio = () => new AudioContext(), on = {} }) {
  let ctx = null, live = null, loading = null, state = 'off', turn = 0, playing = null, justSaid = { text: '', until: 0 }, plain = null, softer = false, typed = false, said = '', pause = 0, blind = 0, gone = false;
  let taken = null, asking = '', trusting = true, hinted = false;   // taken: a guess of the speech recognition that she has already answered; trusting: a voice without words stops her
  const clips = {}, mind = createMind(), call = { on: false, begin: 0, heard: 0, asked: false, words: false, open: 0 };
  let enabled = false, cards = false, soon = false, names = new Set(), pending = null, cycle = 0, cue = 0, recent = [], activeQuestion = '';
  const generated = [];
  function cancelRequest() {
    pending?.abort();
    pending = null;
  }
  function release(id) {
    delete clips[id]; delete LINES[id]; forget(id);
  }
  function remember(question, text) {
    if (!question || !text) return;
    recent = [...recent, [question.slice(0, 300), text.slice(0, 400)]].slice(-8);
  }
  const clip = (id) => (clips[id] ||= Promise.all([prepare(id), fetch(`${BASE}v/${id}.mp3`).then((r) => { if (!r.ok) throw new Error('voice ' + id); return r.arrayBuffer(); }).then((b) => ctx.decodeAudioData(b))]).then(([, sound]) => sound));
  const place = () => (playing ? Math.max(0, playing.from + ctx.currentTime - playing.t0 - (ctx.outputLatency || ctx.baseLatency || 0)) : 0);         // where she is in the line, in seconds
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
    turn++; if (playing) { justSaid = { text: upTo(playing.id, place() + .2), until: performance.now() + 3500 }; clearInterval(playing.caption); playing = null; }
    softer = false; ears.speaking = false; live?.quiet(); try { plain?.stop(); } catch {} plain = null;
  }
  // Says one line (from the time `from` in it). Resolves to true when it was heard to its end.
  async function say(id, from = 0, rest = [], stream = false) {
    hush(); const mine = turn; let sound; try { sound = await clip(id); } catch (e) { console.warn('Sofia:', e); delete clips[id]; caption('Sofia', LINES[id]); await sleep(1500); return mine === turn; } if (mine !== turn) return false;
    set('speaking'); ears.speaking = true; let t0;
    if (live) t0 = live.speak(id, sound, ctx, from);
    else { plain = ctx.createBufferSource(); plain.buffer = sound; plain.connect(ctx.destination); t0 = ctx.currentTime + .05; plain.start(t0, from); }
    playing = { id, from, t0, rest }; mind.begins(id); if (SECTIONS[id]) show(SECTIONS[id]); writeAlong(id);
    // The output device can change while a sentence is playing. Use the
    // same audible clock as the lips and captions, including the scheduled start.
    const audibleEnd = t0 + sound.duration - from + (stream ? .015 : .06);
    while (mine === turn) {
      const left = audibleEnd + (ctx.outputLatency || ctx.baseLatency || 0) - ctx.currentTime;
      if (left <= 0 || ctx.state === 'closed') break;
      await sleep(Math.min(60, Math.max(8, left * 1000)));
    }
    if (mine !== turn) return false;
    clearInterval(playing.caption); caption('Sofia', visibleLine(id, from)); justSaid = { text: spoken(id).text, until: performance.now() + 3500 }; playing = null; ears.speaking = false;
    return true;
  }
  // The caption grows with her voice, and stays where she was stopped.
  function writeAlong(id) {
    const line = spoken(id), starts = []; let k = 0;
    const skip = playing.from ? prefix(id) : 0;
    const shown = visibleLine(id, playing.from).split(' ');
    const words = [...line.text.matchAll(/\S+/g)].filter(m => m.index >= skip).map((m) => line.times[m.index][0]);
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
    cancelRequest();
    if (!playing) { if (state === 'thinking') { turn++; waitForWords(); } return; }
    if (!/^(wait_|goon_|think_)/.test(playing.id)) mind.interrupted({ id: playing.id, at: place(), rest: playing.rest });
    hush(); set('listening'); live?.listen();
  }
  function voice(isOn, ms) {
    if (!call.on || !playing) return;
    if (isOn && ms > 140 && ms < 1600) lower();          // someone starts to speak: she gets quieter while the words arrive
    else if (isOn && ms >= 1600) louder();               // no words come: a noise in the room, she speaks normally again
    // Clearly a voice, even without words yet: she stops. If it was only noise she goes on where she was, and from then on only words stop her.
    if (isOn && ms > 850 && trusting) { const cut = { ...playing, at: place() }; stopHer(); clearTimeout(blind); blind = setTimeout(() => { if (call.on && state === 'listening' && !said && !pause) { trusting = false; resume(cut, true); } }, 1800); }
    if (!isOn) setTimeout(() => { if (!ears.voice) louder(); }, 450);                                   // only a cough: she goes on
  }
  function words(sure, maybe) {
    if (!call.on) return;
    // Loudspeakers: her own words can come back through the microphone. With echo cancelling this is rare, and only while she speaks.
    const clear = ears.cancelsEcho && ears.heardVoice(1200), own = playing ? upTo(playing.id, place() + .6) : !clear && performance.now() < justSaid.until ? justSaid.text : '', after = !playing;
    const mine = (t) => (t && own ? withoutEcho(t, own, clear ? 4 : 2, after) : t), b = mine(maybe); let a = mine(sure), more = false;
    if (taken && performance.now() - taken.at > 9000) taken = null;
    if (taken && (a || b)) {
      // The words she has already answered arrive again, now as the final text. The same words again are no new question.
      const t = taken; t.sure = join(t.sure, a); const now = join(t.sure, b), rest = beyond(now, t.text), whole = join(t.said, now), means = sense(whole); if (!b) taken = null;
      if ((rest ? rest.length < 3 : performance.now() - t.at < 4000) && (means === sense(t.all) || /^(unknown|again)/.test(means))) return;
      taken = null; more = true; a = t.sure; said = t.said;                                              // corrected words or the rest of the sentence: she answers the whole sentence instead
    }
    if (state === 'thinking' && !pending && !more && (a || b)) { more = true; said = asking; }                      // more words before she began: they belong to the sentence
    const all = [said, a, b].filter(Boolean).join(' ').trim(); if (!all) return;
    if (playing) {
      const w = clean(all).trim().split(' ').filter(Boolean); if (!w.length) return;
      if (NODS.test(clean(all)) && !mind.asks(playing.id)) { if (a) { said = ''; louder(); } return; }     // "mm-hmm", "okay": she goes on. During a question of hers it is the answer
      if (w.length < 2 && !SURE.test(w[0]) && !a) return; stopHer();
    } else if (state === 'thinking') { cancelRequest(); turn++; set('listening'); live?.listen(); }
    if (more) mind.undo(); clearTimeout(blind); if (a) said = join(said, a);
    heard(); caption('You', all); live?.hears();
    // The visitor's turn is over after a short silence: sooner when the words are final, later when more may come.
    clearInterval(pause); const since = performance.now(); pause = setInterval(() => {
      const t = performance.now() - since, still = ears.cancelsEcho ? ears.silence() : 1e4;
      if (b ? (ears.cancelsEcho && t > 600 && still > 650) || t > (ears.cancelsEcho ? 2400 : 1500) : ((ears.cancelsEcho || t > 180) && still > 300) || t > 1300) { clearInterval(pause); pause = 0; const finals = said; answer(all); asking = all; taken = b ? { text: b, said: finals, sure: '', all, at: performance.now() } : null; }
    }, 60);
  }

  // ---------- the talk
  function waitForWords() { set('listening'); live?.listen(); call.open = performance.now(); }
  async function start(first) {
    if (call.on) { if (first) ask(first); return; }
    const session = ++cycle;
    enabled = cards = soon = false;
    const ready = available().then(value => { if (cycle === session) ({ live: enabled, cards, soon, names } = value); });
    ctx ||= audio(); ctx.resume(); call.on = true; call.words = false; call.begin = call.open = performance.now(); heard(); said = ''; taken = null; typed = !!first; set('connecting'); caption('', 'One moment, please.');
    if (first) ears.mute(true); else { ears.mute(false); await ears.open(ctx); if (!call.on) return; ears.start(); }     // a typed question needs no microphone
    set(state); await Promise.race([load(), sleep(9000)]); if (!call.on) return;
    if (first) { await Promise.race([ready, sleep(800)]); if (call.on && cycle === session) answer(first); } else if (state === 'connecting' && !said) run(mind.greet());
    for (const id of [...mind.likely(), ...LIVE_CUES.thinking]) clip(id).catch(() => {});
  }
  function stop(message = 'The talk has ended. Press the button to start again.') {
    if (!call.on) return;
    cycle++; cancelRequest(); recent = []; activeQuestion = '';
    clearInterval(pause); clearTimeout(blind); pause = 0; hush(); ears.stop(); call.on = false; set('off'); live?.rest(); caption('', message);
    for (const id of generated.splice(0)) release(id);
    mind.reset();
  }
  async function answer(t) {
    cancelRequest(); hush(); clearInterval(pause); pause = 0; said = ''; asking = ''; taken = null; heard(); call.words = true; const mine = turn; caption('You', t); set('thinking'); live?.think();
    const guard = protect(t);
    let plan = guard ? { play: [guard] } : mind.reply(t);
    activeQuestion = t;
    if (enabled && cards && asksCompany(t, guard, guard ? { play: [guard] } : plan, generated.includes(mind.last), names)) return openAnswer(t);
    if (enabled && !guard && needsAnswer(t, plan, generated.includes(mind.last))) {
      return openAnswer(t);
    }
    for (const id of plan.play) clip(id).catch(() => {}); await sleep(220); if (mine !== turn) return;
    if (plan.listen) return waitForWords();
    if (plan.move === 'down') show('down');
    if (plan.move === 'up') { show('up'); return waitForWords(); }
    if (plan.move === 'next' && page() === 'create') { show('down'); return waitForWords(); }     // the steps there belong to the visitor
    if (plan.move === 'next') plan = mind.open(PAGES[Math.min(PAGES.length - 1, PAGES.indexOf(page()) + 1)]);
    run(plan);
  }
  async function openAnswer(question) {
    const job = pending = new AbortController();
    const alive = () => pending === job && call.on;
    const queue = [], ids = [];
    let finished = false, limited = false;
    const add = async (item) => {
      if (!alive()) return;
      let id = item.id;
      if (!id) {
        const data = Uint8Array.from(atob(item.audio), c => c.charCodeAt(0));
        const sound = await ctx.decodeAudioData(data.buffer);
        if (!alive()) return;
        id = 'live_' + (++nextSentence);
        register(id, item);
        clips[id] = Promise.resolve(sound);
        LINES[id] = item.text;
        generated.push(id);
        if (generated.length > 24) release(generated.shift());
      } else {
        if (!Object.hasOwn(LINES, id) || (id.endsWith('_live') && !LIVE_CUES.fallback.includes(id))) throw Error('Unknown recording');
        await clip(id);
      }
      if (alive()) queue.push(id);
    };
    const timer = setTimeout(() => { if (alive()) job.abort(); }, 48000);
    receive(question, recent, job.signal, add)
      .catch(error => { limited = error.status === 429; })
      .finally(() => { finished = true; clearTimeout(timer); });
    // Give an immediate semantic match a chance to arrive before the filler. A server with recorded answers sends the
    // first within half a second: then the answer itself comes sooner than after a filler.
    for (let waited = 0; alive() && !finished && !queue.length && waited < (soon ? 700 : 185); waited += 20) await sleep(20);
    if (!alive()) return;
    if (!queue.length && !finished) {
      const id = LIVE_CUES.thinking[cue++ % LIVE_CUES.thinking.length];
      const start = prefix(id);
      const offset = start ? Math.max(0, spoken(id).times[start][0] - (id === 'think_2' ? .01 : .04)) : 0;
      if (!await say(id, offset, [], true)) return;
    }
    while (alive()) {
      if (!queue.length) {
        if (finished) break;
        set('thinking'); live?.think();
        while (alive() && !finished && !queue.length) await sleep(16);
        continue;
      }
      const id = queue.shift();
      ids.push(id);
      mind.remembered(ids);
      if (!await say(id, 0, queue, true)) return;
    }
    if (!alive()) return;
    pending = null;
    if (!ids.length) {
      if (await say('busy_live')) {
        waitForWords();
        if (limited) caption('', 'Too many new questions in one minute. Try again shortly, or ask about this page.');
      }
      return;
    }
    remember(question, ids.map(id => LINES[id]).join(' '));
    waitForWords();
  }
  async function run(plan) {
    let last = null;
    if (plan.open && !can(plan.open)) { go(plan.open); plan = { play: ['locked'], open: null }; }
    else if (plan.open === 'call') last = 'call';        // she says it first: the call page needs the microphone for itself
    else if (plan.open) go(plan.open);
    const list = [...plan.play];
    while (list.length) { const id = list.shift(), from = plan.skipFirst ? after(id, ', ') : 0; if (!(await say(id, from, [...list]))) return; }
    if (!plan.resume) remember(activeQuestion, plan.play.map(id => LINES[id]).join(' '));
    if (last) { stop(''); return go(last); }
    if (plan.resume) return resume(plan.resume);
    if (plan.end) return stop();
    waitForWords();
  }
  const after = (id, mark) => { const s = spoken(id), i = s.text.indexOf(mark); return i < 0 ? 0 : Math.max(0, s.times[i + mark.length][0] - .04); };
  // Goes on from the beginning of the sentence in which she was stopped; after a false alarm (exact) from the very word, so that nothing is said twice.
  async function resume(cut, exact = false) {
    const s = spoken(cut.id), end = s.times.at(-1)[1]; let from = 0; mind.interrupted(null);
    for (const m of s.text.matchAll(exact ? / +/g : /(?<!\bA\.I)[.?!:] +/g)) { const start = s.times[m.index + m[0].length][0]; if (start <= cut.at) from = start - .04; }
    // A false interruption often lands in a gap. Resume in that gap
    // instead of repeating the entire word that was just heard.
    if (exact) {
      const word = s.track?.words.find(w => w.start <= cut.at && cut.at < w.end);
      from = word ? Math.max(0, word.start - .015) : cut.at;
    }
    const list = [...(cut.rest || [])];
    if (end - cut.at > .5) { if (!(await say(cut.id, Math.max(0, from), list))) return; } else if (!list.length) return waitForWords();
    run({ play: list, open: cut.id === 'call' ? 'call' : null });
  }
  const watch = setInterval(() => {
    if (!call.on || state !== 'listening') return; const quiet = (performance.now() - call.heard) / 1000;
    if (!hinted && !call.words && !said && performance.now() - call.open > SHY * 1000) { hinted = true; return void run({ play: ['nudge'], open: null }); }
    if (quiet > QUIET + PAUSE) stop('It was quiet, so the microphone is closed now. Press the button to go on.');
    else if (quiet > QUIET && !call.asked) { call.asked = true; run({ play: ['still'], open: null }); }
  }, 250);
  function ask(t) { t = t.trim(); if (!t) return; if (!call.on) return void start(t); if (playing) stopHer(); answer(t); }
  return {
    load, unload, start, stop, ask, interrupt() { if (playing || pending) stopHer(); },
    async mute(quiet) { ears.mute(quiet); if (!quiet) { typed = false; await ears.open(ctx); if (call.on) ears.start(); } set(state); },
    show(visible) { live?.show(visible); },
    destroy() { gone = true; stop(''); clearInterval(watch); unload(); ctx?.close(); ctx = null; },
    get on() { return call.on; }, get muted() { return ears.muted; }, get hears() { return ears.words && !typed; }, get state() { return state; }, get place() { return place(); }, get line() { return playing?.id || null; },
  };
}
window.SofiaAvatar = { create };
