// Sofia, the talking avatar of the UAvatar-Live home page.
// Prepared replies work offline. Unmatched questions can use the optional local service. Face: face.js. Ears: ears.js. Brain: brain.js. Voice: recorded lines in v/.
// This is v4. New are the parts of SOFIA_INTERACTION (docs/STRICT_INTERACTION.md): "listen", "stop", "pause", "languages". Without them everything is as in v3, step by step
// (src/sofia/off.test.ts). What did not change is still read from ../v3: brain, lines, lips, movement, pictures and all recordings.
// The page loads this file with <script type="module" src=".../sofia.js"> and then uses window.SofiaAvatar.create({ ... }).
import { available, receive, protect, needsAnswer, asksCompany, ofHimself, parts } from './live.js';
import { createFace, spoken, prepare, register, forget, wears } from './face.js';
import { createEars, withoutEcho, beyond, join } from './ears.js';
import { english } from './ask.js';
import { talk } from './clauses.js';
import { TONGUES, IN_WRITING, inHis, its, original, prepareHis, registerHis, soundOf as soundOfHis, tongueOf } from './say.js';
import { createMind, LIVE_CUES, sense, NODS, PAGES, SECTIONS, clean } from '../v3/brain.js';
import { LINES } from '../v3/lines.js';
import { Listening } from './listen.js';
import { Patience, OPEN } from './patience.js';
import { Tongue, danger, fold, latin, warm, wish } from './tongue.js';
import { MORE, ofModules, prepareMore, soundOf } from './more.js';

Object.assign(LINES, MORE);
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
const BASE = new URL('../v3/', import.meta.url).href;
const QUIET = 120, PAUSE = 60, SHY = 12;               // no time limit; after 120 s without a word she asks, 60 s later the microphone closes. A visitor who says nothing after the greeting gets one hint after 12 s
const FACE = { model: '/local-media/sofia/iris-26.bin', size: 19.69, room: BASE + 'img/room.jpg', zoom: 0.945, seed: 3 };
const SURE = /^(stop|wait|hold|hang|hi|hey|hello|no|sorry|excuse|sofia|sophia|open|show|go|take|what|how|why|when|who|where|which|can|could|do|does|is|are|will|tell|explain|but|actually|listen|please|let|i)$/;
const SURE_HINDI = /^(ruko|rukiye|ruk|suno|suniye|bas|nahi|nahin|arre|lekin|magar|kya|kyun|kaise|kaun|kab|kahan|kitna|ek|mujhe|matlab)$/;
// ms. A sound shorter than BRIEF may be "haan" or "wait": its words decide, and when none come for NO_WORDS she goes on. After a longer one she waits for words up to NOISE.
const BRIEF = 550, NO_WORDS = 650, NOISE = 1800;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// canvas()      the <canvas> on which she is drawn; a new one after unload(), because the old one has lost its drawing context
// page()        the page that is open now: 'home' | 'select' | 'create' | 'call'
// can(page)     false when the visitor may not open that page yet (then she asks for the access code)
// go(page)      opens the page; a page that may not be opened yet: the box for the access code
// show(part)    scrolls to a part of the first page (an id from SECTIONS in brain.js), or 'down' / 'up'
// audio()       the AudioContext to speak with: made in the click itself, because browsers allow sound only then
// on            { state(state), caption(who, text), level(0..1), face('loading' | 'ready' | 'none', partDone) }
// interaction   the parts that are switched on when there is no server that says it: "", "all" or "listen, stop"
export function create({ canvas, page = () => 'home', can = () => true, go = () => {}, show = () => {}, audio = () => new AudioContext(), on = {}, interaction = '' }) {
  let ctx = null, live = null, loading = null, state = 'off', turn = 0, playing = null, justSaid = { text: '', until: 0 }, plain = null, softer = false, typed = false, said = '', pause = 0, blind = 0, gone = false;
  let taken = null, asking = '', trusting = true, hinted = false;   // taken: a guess of the speech recognition that she has already answered; trusting: a voice without words stops her
  const clips = {}, mind = createMind(), call = { on: false, begin: 0, heard: 0, asked: false, words: false, open: 0 };
  let enabled = false, cards = false, soon = false, names = new Set(), pending = null, cycle = 0, cue = 0, recent = [], activeQuestion = '';
  const generated = [];
  // The parts of SOFIA_INTERACTION
  let written = new Set(), wrote = '', toldWriting = false, soft = 0, soundAt = 0, unsure = false, warmed = false, next = null, nodded = 0;     // nodded: when he last nodded in words that were only a guess yet; next: the sentence she is about to begin; written: her lines without a voice; wrote: this answer, in writing; soft: when she gets louder again; unsure: the server has not answered yet
  let on_ = new Set(), listening = null, line = null, ear = null, lineNo = 0, lineOpen = false, patient = null, tongue = null, mix = null, duck = null, held = null, talking = false, quietAt = 0, began = 0, gentle = false, later = 0, undress = null, himself = false, told = null;   // himself: her last answer was about the visitor; told: the answer that she gives now, as far as it came
  const has = (part) => on_.has(part), plainWords = (t) => (tongue || has('stop') ? latin(t) : t), tell = (what, more) => on.trace?.(what, performance.now(), more);
  function cancelRequest() {
    pending?.abort();
    pending = null;
  }
  function release(id) {
    delete clips[id]; delete LINES[id]; forget(id); written.delete(id);
  }
  function remember(question, text) {
    told = null; if (!question || !text) return;
    recent = [...recent, [question.slice(0, 300), text.slice(0, 400)]].slice(-8);
  }
  // She was stopped in the middle: of her answer only what he has heard to the end of a sentence is remembered, so a question that he did not hear is not taken for asked.
  function cutOff() {
    if (!told) return; const { question, ids } = told, part = playing && ids.at(-1) === playing.id ? upTo(playing.id, place()) : null, whole = part === null ? ids : ids.slice(0, -1);
    const text = [...whole.map((id) => LINES[id]), /^.*[.?!](?=\s)/s.exec(part || '')?.[0]].filter(Boolean).join(' '); told = null; recent = [...recent, [question.slice(0, 300), text.slice(0, 400)]].slice(-8);
  }
  const his = (id) => tongueOf(id) !== 'en', now = () => tongue?.now ?? 'en', says = (text) => (now() === 'he' || now() === 'es' ? talk(text, now()) : null);
  // His words as her brain can read them. Hebrew and Spanish that say nothing she knows stay as they are: that is "unknown" to her.
  const inEnglish = (t) => (now() === 'en' ? null : english(fold(t), now())), meaning = (t) => { const e = inEnglish(t); return e ? sense(e) : says(t) ? fold(t).toLowerCase() : sense(latin(t)); };
  const clip = (id) => (clips[id] ||= Promise.all([MORE[id] ? prepareMore(id) : his(id) ? prepareHis(id) : prepare(id), fetch(MORE[id] ? soundOf(id) : his(id) ? soundOfHis(id) : `${BASE}v/${id}.mp3`).then((r) => { if (!r.ok) throw new Error('voice ' + id); return r.arrayBuffer(); }).then((b) => ctx.decodeAudioData(b))]).then(([, sound]) => sound));
  const place = () => (held ? held.at : playing ? Math.max(0, playing.from + ctx.currentTime - playing.t0 - (ctx.outputLatency || ctx.baseLatency || 0)) : 0);         // where she is in the line, in seconds
  const upTo = (id, t) => { const s = spoken(id), i = s.times.findIndex(([a]) => a > t); return i < 0 ? s.text : s.text.slice(0, i); };   // her words up to the time t
  const set = (s) => { state = s; on.state?.(s); }, caption = (who, t, ...written) => on.caption?.(who, t, ...written), heard = () => { call.heard = performance.now(); call.asked = false; };

  // ---------- face
  function load() {
    return loading ||= (async () => {
      on.face?.('loading', 0);
      try {
        const sheet = canvas(), f = await createFace(sheet, { ...FACE, progress: (n) => on.face?.('loading', Math.min(1, n / 1e6 / FACE.size)) });
        if (gone || !loading || sheet !== canvas()) { f.destroy(); return false; }
        live = f; if (listening) undress = wears(live, listening, drawn); on.face?.('ready', 1); if (call.on) live.listen(); return true;
      } catch (e) { console.warn('Sofia:', e); on.face?.('none', 0); return false; }                      // no WebGL2: the picture stays, the voice still works
    })();
  }
  function unload() { const f = live; live = null; loading = null; f?.destroy(); on.face?.('none', 0); }   // gives the graphics memory back, for example before a call with Nancy

  // ---------- voice
  function hush() {
    turn++; next = null; if (playing) { justSaid = { text: upTo(playing.id, place() + .2), until: performance.now() + 3500 }; clearInterval(playing.caption); playing = null; }
    softer = false; if (held) { held = null; setTimeout(() => ears.tellNear({ goal: 0 }), 100); } ears.speaking = false; listening?.speaking(false); live?.quiet(); try { plain?.stop(); } catch {} plain = null;
  }
  // Says one line (from the time `from` in it). Resolves to true when it was heard to its end.
  async function say(id, from = 0, rest = [], stream = false) {
    hush(); if (written.has(id) || tongueOf(id) === 'he') return write(id);
    const mine = turn; let sound; try { sound = await clip(id); } catch (e) { console.warn('Sofia:', e); delete clips[id]; if (his(id)) return write(id); caption('Sofia', LINES[id]); await sleep(1500); return mine === turn; } if (mine !== turn) return false;
    if (has('pause')) {                                // somebody has just begun to speak: not over them, and not before the words are there that he said
      next = { id, at: from, rest }; let spoke = 0; for (let n = 0; mine === turn && n < 200; n++) { if (talking) spoke = performance.now(); else if (!spoke || performance.now() - spoke > NO_WORDS) break; await sleep(20); }
      if (mine !== turn) return false; next = null;
    }
    const begin = (at) => {
      if (live) return live.speak(id, sound, outlet(), at);
      plain = ctx.createBufferSource(); plain.buffer = sound; plain.connect(outlet().destination); const t = ctx.currentTime + .05; plain.start(t, at); return t;
    };
    set('speaking'); ears.speaking = true; listening?.speaking(true); ears.tellNear({ goal: 0 }); let t0 = begin(from);
    playing = { id, from, t0, rest, skip: from, mixed: !!mix }; begins(id); writeAlong(id);
    // The output device can change while a sentence is playing. Use the
    // same audible clock as the lips and captions, including the scheduled start.
    let audibleEnd = t0 + sound.duration - from + (stream ? .015 : .06);
    while (mine === turn) {
      if (held) {
        if (!over()) { await sleep(16); continue; }
        // It was no interruption: on she goes, with the word in which she fell silent.
        const word = spoken(id).track?.words.find((w) => w.start <= held.at && held.at < w.end), at = word ? Math.max(0, word.start - .06) : held.at; tell('goes on', { silent: performance.now() - held.since });
        held = null; softer = false; ears.speaking = true; on.state?.('speaking'); listening?.speaking(true); ears.tellNear({ goal: 0 }); t0 = begin(at);
        Object.assign(playing, { from: at, t0 }); writeAlong(id); audibleEnd = t0 + sound.duration - at + (stream ? .015 : .06); continue;
      }
      const left = audibleEnd + (ctx.outputLatency || ctx.baseLatency || 0) - ctx.currentTime;
      if (left <= 0 || ctx.state === 'closed') break;
      await sleep(Math.min(60, Math.max(8, left * 1000)));
    }
    if (mine !== turn) return false;
    clearInterval(playing.caption); if (!playing.full || !has('stop')) caption('Sofia', visibleLine(id, from)); justSaid = { text: spoken(id).text, until: performance.now() + 3500 }; playing = null; ears.speaking = false; listening?.speaking(false);
    return true;
  }
  function begins(id) { const of = original(id); mind.begins(of); if (SECTIONS[of]) show(SECTIONS[of]); else if (of === 'modules') show('modules'); }
  // Without a voice for it: the line stands in writing at once, her mouth stays closed, and the page says "in writing" (on.caption gets it as its third word). One answer stays together.
  async function write(id) {
    const mine = turn; if (!wrote) wrote = tongueOf(id) === 'he' && !toldWriting ? IN_WRITING : ''; toldWriting ||= tongueOf(id) === 'he'; wrote = `${wrote} ${LINES[id]}`.trim();
    begins(id); live?.listen(); caption('Sofia', wrote, true); await sleep(250); return mine === turn;
  }
  // The caption grows with her voice, and stays where she was stopped.
  function writeAlong(id) {
    const line = spoken(id), starts = []; let k = 0;
    const skip = playing.skip ? prefix(id) : 0;
    const shown = visibleLine(id, playing.skip).split(' ');
    const words = [...line.text.matchAll(/\S+/g)].filter(m => m.index >= skip).map((m) => line.times[m.index][0]);
    for (const w of shown) { starts.push(words[Math.min(k, words.length - 1)]); k += /UAvatar/.test(w) && !his(id) ? 2 : 1; }
    let last = -1; const step = () => { const t = place(); let n = 0; while (n < starts.length && starts[n] <= t + .12) n++; if (n !== last) { last = n; if (playing) playing.full = n >= starts.length; caption('Sofia', shown.slice(0, Math.max(1, n)).join(' ')); } };
    playing.caption = setInterval(step, 70); step();
  }
  const lower = () => { if (!softer && playing) { softer = true; live?.volume(.28); } }, louder = () => { if (softer) { softer = false; live?.volume(1); } };

  // ---------- ears: always on during the talk
  const lang = /Calcutta|Kolkata/.test(Intl.DateTimeFormat().resolvedOptions().timeZone) ? 'en-IN' : 'en-US';
  const ears = makeEars();
  function makeEars() {
    return createEars({ lang, onWords: words, onVoice: voice, onLevel: (x) => on.level?.(x), onLost() { set(state); caption('', 'The microphone is not available here. Type instead, and I will still answer aloud.'); } });
  }
  // ---------- the parts of SOFIA_INTERACTION
  async function switchOn(says) {
    if (on_.size && [...on_].join() === [...parts(says ?? interaction)].join()) return; on_ = parts(says ?? interaction); patient = tongue = line = ear = null; lineOpen = talking = gentle = false; quietAt = began = 0;
    if (!has('listen')) { undress?.(); undress = listening = null; }
    if (!on_.size) return;
    if (has('pause')) patient = new Patience(); if (!warmed) { warmed = true; warm(); }
    if (has('languages')) { tongue = new Tongue(lang); on.tongue?.('en'); }
    if (has('listen')) {
      const { Line, Ear } = await import('./clauses.js'), seed = String(Math.random()); if (!call.on) return;
      line = new Line(seed, TONGUES, { session_id: 'sofia' }); ear = new Ear(4000); lineNo = 0;
      if (!listening) { listening = new Listening(); listening.speaking(!!playing && !held); if (live) undress = wears(live, listening, drawn); }
    }
    await listenNear();
  }
  // Her voice goes through two loudness controls: in the first it comes together, for the listener in the audio thread; the second belongs to that listener.
  async function listenNear() {
    if (!(has('listen') || has('stop') || has('pause')) || !call.on) return;
    if (!mix) { mix = ctx.createGain(); duck = ctx.createGain(); mix.connect(duck).connect(ctx.destination); }
    if (await ears.near(ctx, mix, duck, near)) ears.tellNear({ ducks: has('stop') ? (trusting ? 2 : 1) : 0, goal: 0 });
  }
  const outlet = () => (mix ? { createBufferSource: () => ctx.createBufferSource(), createGain: () => ctx.createGain(), destination: mix, get currentTime() { return ctx.currentTime; }, get state() { return ctx.state; } } : ctx);
  const drawn = (o) => on.drawn?.(performance.now(), o), at16 = (t = performance.now()) => Math.max(0, Math.round((t - call.begin) * 16));
  // What the listener in the audio thread has noticed (near.js).
  function near(x) {
    if (!call.on) return; if (x.e === 'sound') return void ear?.feed(x.x);
    const t = performance.now() - Math.max(0, ctx.currentTime - x.t) * 1000, { e } = x; tell(e, { at: t, ms: x.ms });
    talking = e === 'maybe' || e === 'voice' || e === 'on' || e === 'long'; if (e === 'maybe') { soundAt = t; ear?.begins(); }
    if (held) { if (talking) held.end = 0; else held.end ||= t; }
    if (playing && !held) {
      if (!has('stop') || !playing.mixed || !trusting) return;
      clearTimeout(soft);                                // her eyes are up already while it is still open what it was. She is only softer for the length of a "mm-hmm"; a longer voice makes her silent
      if (e === 'long') hold(soundAt); else if (e === 'maybe') listening?.attend(); else if (e === 'voice' || e === 'on') listening?.attend(true); else if (e === 'noise') listening?.calm(500);
      else if (e === 'pause' || e === 'end') soft = setTimeout(() => { if (playing && !held) goesOn(); }, Math.max(0, NO_WORDS - (performance.now() - t)));
      return;
    }
    if (e === 'on' && quietAt) { patient?.wentOn(t - quietAt); quietAt = 0; } else if (e === 'pause') quietAt = t;
    if (!listening) return;
    if (e === 'maybe') listening.attend(); else if (e === 'voice') { began = t; listening.attend(true); } else if (e === 'noise' && !lineOpen && !held) listening.calm(500);
    if (lineOpen && e === 'pause') react(line.pause(at16(t))); else if (lineOpen && e === 'on') line.goes_on(at16(t));
  }
  // What the words say, in her face: clauses.js reads them, listen.js moves. A guess of the recognition moves the face and nothing else.
  function react(list) {
    for (const r of list) { tell(r.type, r); if (r.type === 'reaction') listening.react(r, (r.offset_samples - at16()) / 16); else listening.takeBack(r.line, r.from_clause); }
  }
  function understands(text, sure) {
    const now = at16(); listening.attend(true); if (!lineOpen) { lineOpen = true; line.begins(++lineNo, turn + 1, began ? at16(began) : now); }
    react(line.heard(text, sure || null, now, ear.tone()));
  }
  const goesOn = () => { ears.tellNear({ goal: 0 }); listening?.calm(500); tell('louder'); };
  // A voice, while she speaks: silent, lips and subtitles too. The answer itself is kept until it is clear what it was; her place in the line is known.
  function hold(t) {
    held = { at: place(), since: performance.now(), from: t, end: 0, nod: false }; clearInterval(playing.caption); ears.speaking = false; live?.quiet(); try { plain?.stop(); } catch {} plain = null;
    live?.listen(); listening?.speaking(false); listening?.attend(true); on.state?.('listening'); tell('held', { at: t });
  }
  // Was it nothing that should stop her?
  function over() {
    const now = performance.now(); if (!held.end) return now - held.since > 15000;
    const quiet = now - held.end, brief = held.end - held.from < BRIEF; if (held.nod) return true;
    if (brief) return quiet > NO_WORDS; if (quiet < NOISE) return false;
    trusting = false; ears.tellNear({ ducks: 1 }); return true;                                                 // long, and no words at all: noise. From now on only words stop her
  }
  function stopHer() {                                   // the visitor speaks: she stops at once, looks at them and listens
    cancelRequest(); cutOff();
    if (!playing) { if (state === 'thinking') { turn++; waitForWords(); } return; }
    if (!/^(wait_|goon_|think_)/.test(original(playing.id))) mind.interrupted({ id: playing.id, at: place(), rest: playing.rest });
    if (has('stop')) tell('stopped'); hush(); set('listening'); live?.listen();
  }
  function voice(isOn, ms) {
    if (!ears.isNear) talking = isOn; if (isOn && listening && !playing) listening.attend(true);                  // without the listener the level meter says it, a little later
    if (!call.on || !playing || held || (has('stop') && ears.isNear && playing.mixed)) return;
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
      const t = taken; t.sure = join(t.sure, a); const now = join(t.sure, b), rest = beyond(now, t.text), whole = join(t.said, now), means = meaning(whole); if (!b) taken = null;
      if ((rest ? rest.length < 3 : performance.now() - t.at < 4000) && (means === meaning(t.all) || /^(unknown|again)/.test(means))) return;
      taken = null; more = true; a = t.sure; said = t.said;                                              // corrected words or the rest of the sentence: she answers the whole sentence instead
    }
    if (state === 'thinking' && !pending && !more && (a || b)) { more = true; said = asking; }                      // more words before she began: they belong to the sentence
    const all = [said, a, b].filter(Boolean).join(' ').trim(); if (!all) return;
    // The last text of a "haan" that she has already taken as a nod: it is no answer to the question that she has begun since.
    const nods = () => NODS.test(clean(plainWords(all))) || says(all)?.has('listening'); if (nodded && performance.now() - nodded < 2500 && nods()) { if (a) { said = ''; nodded = 0; } return; } nodded = 0;
    if (playing) {
      const is = says(all), c = clean(plainWords(all)), w = is ? fold(all).match(/[\p{L}\p{N}]+/gu) ?? [] : c.trim().split(' ').filter(Boolean); if (!w.length) return;
      if ((is ? is.has('listening') && !is.has('stop') : NODS.test(c)) && !mind.asks(original(playing.id))) { if (b && !a && has('stop')) nodded = performance.now(); if (held) held.nod = true; else if (has('stop') && ears.isNear) goesOn(); if (a) { said = ''; louder(); } return; }     // "mm-hmm", "okay": she goes on. During a question of hers it is the answer
      if (w.length < 2 && !SURE.test(w[0]) && !a && !(has('stop') && SURE_HINDI.test(w[0])) && !is?.has('stop')) return; stopHer();
    } else if (next && state === 'speaking') {                                                   // between two sentences of one answer: a nod changes nothing, his words end it
      if (nods() && !mind.asks(original(mind.last))) { if (a) said = ''; else nodded = performance.now(); return; }
      mind.interrupted(next); next = null; cancelRequest(); turn++; set('listening'); live?.listen();
    } else if (state === 'thinking') { cancelRequest(); turn++; set('listening'); live?.listen(); }
    if (more) mind.undo(); clearTimeout(blind); if (a) said = join(said, a);
    heard(); caption('You', all); clearTimeout(later); if (listening) understands(all, b ? all.length - b.length : all.length); else live?.hears();
    // The visitor's turn is over after a short silence: sooner when the words are final, later when more may come.
    const needs = patient ? (says(all) ? patient.wait(fold(all).toLowerCase(), says(all)) : patient.wait(latin(all))) : 0;                                                // a thought that is not finished gets its time
    clearInterval(pause); let asked = 0; const since = performance.now(); pause = setInterval(() => {
      const t = performance.now() - since, still = ears.cancelsEcho ? ears.silence() : 1e4;
      // With only a guess the recognition is asked to finish its text first: what she answers are its last words, not its first ones.
      if (b && patient && !asked && t > 600 && still > 650 && t < 2400) { asked = performance.now(); ears.finish(); }
      if (asked && performance.now() - asked < 500) return;
      if (needs ? Math.min(still, t + (b ? 650 : 300)) > needs || t > needs + 1800 : b ? (ears.cancelsEcho && t > 600 && still > 650) || t > (ears.cancelsEcho ? 2400 : 1500) : ((ears.cancelsEcho || t > 180) && still > 300) || t > 1300) { clearInterval(pause); pause = 0; if (needs >= OPEN && waits(all)) return; const finals = said; answer(all); asking = all; taken = b ? { text: b, said: finals, sure: '', all, at: performance.now() } : null; }
    }, 60);
  }

  // The sentence stopped in the air, and nobody can tell what it means: she gives time instead of answering a half sentence. Once; then she takes what there is.
  function waits(all) {
    if (gentle || (says(all) ? inEnglish(all) : !/^(unknown|again)/.test(meaning(all)))) return false; gentle = true; tell('gives time');
    (async () => { if (await say(inHis(mind.reply('wait').play.slice(0, 1), now())[0])) waitForWords(); })();
    later = setTimeout(() => { if (call.on && state === 'listening' && !pause) answer(all); }, 9000); return true;
  }

  // ---------- the talk
  // Which answers and which parts does the server have? A full computer may be late with it: then she asks once more with the next question, and they come on between two sentences.
  async function knock(session = cycle) {
    unsure = false; const value = await available(); if (cycle !== session || !call.on) return;
    if (!value.answered) { unsure = true; if (!on_.size && parts(interaction).size) await switchOn(null); return; }
    ({ live: enabled, cards, soon, names } = value); return switchOn(value.interaction);
  }
  function waitForWords() { set('listening'); live?.listen(); call.open = performance.now(); }
  async function start(first) {
    if (call.on) { if (first) ask(first); return; }
    const session = ++cycle;
    enabled = cards = soon = false;
    const ready = knock(session);
    ctx ||= audio(); ctx.resume(); call.on = true; call.words = false; call.begin = call.open = performance.now(); heard(); said = ''; taken = null; typed = !!first; set('connecting'); caption('', 'One moment, please.');
    if (first) ears.mute(true); else { ears.mute(false); await ears.open(ctx); if (!call.on) return; ears.start(); listenNear(); }     // a typed question needs no microphone
    set(state); await Promise.race([load(), sleep(9000)]); if (!call.on) return;
    if (first) { await Promise.race([ready, sleep(800)]); if (call.on && cycle === session) answer(first); } else if (state === 'connecting' && !said) run(mind.greet());
    for (const id of [...mind.likely(), ...LIVE_CUES.thinking]) clip(id).catch(() => {});
  }
  function stop(message = 'The talk has ended. Press the button to start again.') {
    if (!call.on) return;
    cycle++; cancelRequest(); recent = []; activeQuestion = ''; told = null; himself = false;
    clearInterval(pause); clearTimeout(blind); pause = 0; hush(); ears.stop(); call.on = false; set('off'); live?.rest(); caption('', message);
    for (const id of generated.splice(0)) release(id);
    mind.reset(); clearTimeout(soft); wrote = ''; toldWriting = false; clearTimeout(later); if (listening) { listening.drop(); listening.calm(); } lineOpen = talking = gentle = false; quietAt = 0;
  }
  async function answer(t) {
    cancelRequest(); hush(); clearInterval(pause); pause = 0; said = ''; asking = ''; taken = null; heard(); call.words = true; const mine = turn; caption('You', t); set('thinking'); live?.think();
    clearTimeout(later); gentle = false; quietAt = 0; if (listening) { if (lineOpen) react(line.ends(at16(), t)); lineOpen = false; listening.calm(700); }
    if (unsure) knock(); wrote = '';
    const before = now(); if (tongue) { ears.lang = tongue.hear(t); if (now() !== before) on.tongue?.(now()); }   // he is silent now: the moment to change the language
    const known = inEnglish(t), q = known ?? (says(t) ? '' : tongue ? latin(t) : t);                          // '': Hebrew or Spanish that she has no line for
    const guard = on_.size && danger(t) ? 'crisis_live' : protect(q);
    const modules = !guard && ofModules(clean(q)); if (modules) { activeQuestion = t; return carryOut({ ...modules, open: null }); }
    if (tongue && !guard && wish(t) && t.split(/\s+/).length < 9) return carryOut({ play: ['else_1'], open: null });
    let plan = guard ? { play: [guard] } : q ? mind.reply(q) : { play: [mind.reply(t.split(/\s+/).length > 2 ? 'what is the capital of zxcv' : 'zxcv').play[0]], open: null };   // "I do not know that", or for a word or two "once more, please"
    activeQuestion = t; told = null;
    if (enabled && (has('manner') || tongue)) return void askFirst(t, q, guard, guard ? { play: [guard] } : plan);
    if (enabled && !q && !guard && !has('manner')) return openAnswer(t, false, plan);
    if (enabled && cards && asksCompany(q, guard, guard ? { play: [guard] } : plan, generated.includes(mind.last), names)) return openAnswer(t);
    if (enabled && !guard && needsAnswer(q, plan, generated.includes(mind.last))) {
      return openAnswer(t);
    }
    return carryOut(plan);
  }
  async function carryOut(plan) {
    const mine = turn; for (const id of inHis(plan.play, now())) if (tongueOf(id) !== 'he') clip(id).catch(() => {}); await sleep(220); if (mine !== turn) return;
    if (plan.listen) return waitForWords();
    if (plan.move === 'down') show('down');
    if (plan.move === 'up') { show('up'); return waitForWords(); }
    if (plan.move === 'next' && page() === 'create') { show('down'); return waitForWords(); }     // the steps there belong to the visitor
    if (plan.move === 'next') plan = mind.open(PAGES[Math.min(PAGES.length - 1, PAGES.indexOf(page()) + 1)]);
    run(plan);
  }
  // With the parts manner or languages: first whether he speaks of himself, then as always. What she has a line of her own for is asked with `own`.
  function askFirst(t, q, guard, plan) {
    const open = (!q && !guard) || (cards && asksCompany(q, guard, plan, generated.includes(mind.last), names)) || (!guard && needsAnswer(q, plan, generated.includes(mind.last)));
    if (open) return openAnswer(t, false, plan); if (ofHimself(q, guard, plan, himself) || (now() !== 'en' && guard !== 'crisis_live' && !plan.open && !plan.move && !plan.end && !plan.listen)) return openAnswer(t, true, plan);
    himself = false; return carryOut(plan);
  }
  async function openAnswer(question, own, plan) {
    const job = pending = new AbortController();
    const alive = () => pending === job && call.on;
    const queue = [], ids = [];
    let finished = false, limited = false;
    let yours = false; if (own !== undefined) { himself = false; told = { question, ids: [] }; }
    const add = async (item) => {
      if (!alive()) return;
      let id = item.id;
      if (own !== undefined && (id === 'yours' || id === 'himself')) { if (id === 'yours') yours = true; else himself = true; return; }
      if (!id && !item.audio) { id = 'live_' + (++nextSentence); LINES[id] = item.text; written.add(id); generated.push(id); if (generated.length > 24) release(generated.shift()); }   // in writing
      else if (!id) {
        const data = Uint8Array.from(atob(item.audio), c => c.charCodeAt(0));
        const sound = await ctx.decodeAudioData(data.buffer);
        if (!alive()) return;
        id = 'live_' + (++nextSentence);
        (item.tongue ? registerHis : register)(id, item);
        clips[id] = Promise.resolve(sound);
        LINES[id] = item.text;
        generated.push(id);
        if (generated.length > 24) release(generated.shift());
      } else {
        if (!Object.hasOwn(LINES, id) || (id.endsWith('_live') && !LIVE_CUES.fallback.includes(id))) throw Error('Unknown recording');
        id = its(id, now()) ?? id; if (tongueOf(id) !== 'he') await clip(id).catch((e) => { if (!his(id)) throw e; });
      }
      if (alive()) queue.push(id);
    };
    const timer = setTimeout(() => { if (alive()) job.abort(); }, 48000);
    receive(question, recent, job.signal, add, own)
      .catch(error => { limited = error.status === 429; if (own && !ids.length && !queue.length) yours = true; })
      .finally(() => { finished = true; clearTimeout(timer); });
    // Give an immediate semantic match a chance to arrive before the filler. A server with recorded answers sends the
    // first within half a second: then the answer itself comes sooner than after a filler.
    for (let waited = 0; alive() && !finished && !queue.length && waited < (soon || own ? 700 : 185); waited += 20) await sleep(20);
    if (!alive()) return;
    if (yours) { pending = null; told = null; return carryOut(plan); }
    if (!queue.length && !finished && now() === 'en') {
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
        if (alive() && yours && !ids.length) { pending = null; told = null; return carryOut(plan); }
        continue;
      }
      const id = queue.shift();
      ids.push(id); told?.ids.push(id);
      mind.remembered(ids);
      if (!await say(id, 0, queue, true)) return;
    }
    if (!alive()) return;
    pending = null;
    if (!ids.length) {
      if (await say(its('busy_live', now()) ?? 'busy_live')) {
        waitForWords();
        if (limited && now() === 'en') caption('', 'Too many new questions in one minute. Try again shortly, or ask about this page.');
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
    const list = inHis(plan.play, now());
    while (list.length) { const id = list.shift(), from = plan.skipFirst ? after(id, ', ') : 0; if (!(await say(id, from, [...list]))) return; }
    if (!plan.resume) remember(activeQuestion, (now() === 'en' ? plan.play : inHis(plan.play, now())).map(id => LINES[id]).join(' '));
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
    run({ play: list, open: original(cut.id) === 'call' ? 'call' : null });
  }
  const watch = setInterval(() => {
    if (listening?.awake && !lineOpen && !talking && !playing && ears.silence() > 1500) listening.calm();
    if (!call.on || state !== 'listening') return; const quiet = (performance.now() - call.heard) / 1000;
    if (!hinted && !call.words && !said && performance.now() - call.open > SHY * 1000) { hinted = true; return void run({ play: ['nudge'], open: null }); }
    if (quiet > QUIET + PAUSE) stop('It was quiet, so the microphone is closed now. Press the button to go on.');
    else if (quiet > QUIET && !call.asked) { call.asked = true; run({ play: ['still'], open: null }); }
  }, 250);
  function ask(t) { t = t.trim(); if (!t) return; if (!call.on) return void start(t); if (playing) stopHer(); answer(t); }
  // The button for the language: from now on this one, until he chooses another or asks for it in words.
  function speak(to) {
    if (!tongue || !TONGUES.includes(to) || !call.on) return; if (playing || pending) stopHer(); turn++; clearInterval(pause); pause = 0; said = ''; wrote = ''; ears.lang = tongue.choose(to); on.tongue?.(to); heard(); call.words = true; run({ play: ['else_1'], open: null });
  }
  return {
    load, unload, start, stop, ask, speak, interrupt() { if (playing || pending) stopHer(); },
    async mute(quiet) { ears.mute(quiet); if (!quiet) { typed = false; await ears.open(ctx); if (call.on) { ears.start(); listenNear(); } } set(state); },
    show(visible) { live?.show(visible); },
    destroy() { gone = true; stop(''); clearInterval(watch); unload(); ctx?.close(); ctx = null; },
    get on() { return call.on; }, get muted() { return ears.muted; }, get hears() { return ears.words && !typed; }, get state() { return state; }, get place() { return place(); }, get line() { return playing?.id || null; }, get parts() { return [...on_]; }, get tongue() { return now(); },
  };
}
window.SofiaAvatar = { create };
