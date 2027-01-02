// The visitor's voice. The microphone stays open during the whole talk, also while the avatar speaks, so the visitor can interrupt.
// Two helpers work together: a level meter that notices a voice within about 0.15 s, and the browser's own speech recognition for the words.
// The same as in v3. New is near(): a listener in the audio thread (near.js), only for the parts "listen" and "stop"; and the language can be changed during a talk.
import * as v3 from '../v3/ears.js';
import { fold } from './tongue.js';
// These three compare words in Latin letters and Devanagari. Spanish comes to them without its accents, and each Hebrew letter as a Latin one; what goes on is his own text.
const plain = (t) => /^[\0-\u02ff\u0900-\u097f\u2000-\u206f]*$/.test(t ?? '') && !/[\u00c0-\u02ff]/.test(t ?? ''), key = (t) => fold(t ?? '').replace(/[\u05d0-\u05ea]/g, (c) => String.fromCharCode(97 + (c.charCodeAt(0) - 0x5d0) % 26));
export const beyond = (text, start) => (plain(text) && plain(start) ? v3.beyond(text, start) : v3.beyond(key(text), key(start)));
export function join(a, b) { if (plain(a) && plain(b)) return v3.join(a, b); const r = v3.join(key(a), key(b)); return r === key(b).trim() ? b.trim() : r === key(a).trim() ? a.trim() : `${a} ${b}`.trim(); }
export function withoutEcho(text, own, least, tail) { if (plain(text) && plain(own)) return v3.withoutEcho(text, own, least, tail); if (/[\u05d0-\u05ea]/.test(text)) return text; const r = v3.withoutEcho(key(text), key(own), least, tail); return r === key(text) ? text : r; }   // she never speaks Hebrew aloud
export function createEars({ lang, onWords, onVoice, onLevel, onLost }) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  let stream = null, source = null, node = null, meter = null, data, rec = null, live = false, muted = false, floor = -62, loud = 0, quiet = 0, voice = false, began = 0, lastVoice = 0, clock = 0, tick = 0, refused = !SR;
  const api = {
    get words() { return !refused; }, get cancelsEcho() { return !!stream; }, get voice() { return voice; }, get muted() { return muted; },
    heardVoice: (ms) => voice || performance.now() - lastVoice < ms, silence: () => performance.now() - lastVoice,
    // Asks for the microphone (with echo cancelling, so that the avatar does not hear herself). Without it the words still work.
    async open(ctx) {
      if (!stream && navigator.mediaDevices?.getUserMedia) {
        try {
          stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
          meter = ctx.createAnalyser(); meter.fftSize = 1024; data = new Float32Array(1024); source = ctx.createMediaStreamSource(stream); source.connect(meter);
        } catch (e) { stream = null; }
      }
      return !!stream;
    },
    start() { live = true; if (stream) for (const t of stream.getTracks()) t.enabled = !muted; clearInterval(clock); if (meter) clock = setInterval(measure, 40); listen(); },
    mute(on) { muted = on; if (stream) for (const t of stream.getTracks()) t.enabled = !on; if (on) { deaf(); onLevel(0); } else if (live) listen(); },
    stop() { live = false; clearInterval(clock); deaf(); onLevel(0); if (stream) { for (const t of stream.getTracks()) t.stop(); stream = null; source = null; meter = null; } if (node) { node.port.onmessage = null; node.disconnect(); node = null; } voice = false; },
    // Hears the microphone and her own voice side by side, sample by sample, and is never kept waiting by the drawing. `own`: where her voice comes together, `duck`: her loudness.
    // tell(event): see near.js; `t` is when it happened, on the clock of the audio. False: this browser cannot, everything stays as it was.
    async near(ctx, own, duck, tell) {
      if (!source || !ctx.audioWorklet || node) return !!node;
      const from = source; try { await ctx.audioWorklet.addModule(new URL('near.js', import.meta.url)); } catch (e) { console.warn('Sofia:', e); return false; }
      if (source !== from || node) return !!node;                                                                 // the talk has ended meanwhile
      const clean = stream.getAudioTracks()[0]?.getSettings?.().echoCancellation !== false;
      node = new AudioWorkletNode(ctx, 'sofia-near', { numberOfInputs: 2, numberOfOutputs: 1, outputChannelCount: [1], channelCount: 1, channelCountMode: 'explicit', processorOptions: { echo: clean ? -24 : -12 } });
      source.connect(node, 0, 0); own.connect(node, 0, 1); node.connect(duck.gain); node.port.onmessage = ({ data }) => tell(data); return true;
    },
    finish() { try { rec?.stop(); } catch {} },                                                                // what it has only guessed so far comes as its last text, and it begins again
    get isNear() { return !!node; }, tellNear(x) { node?.port.postMessage(x); },
    get lang() { return lang; }, set lang(x) { if (x === lang) return; lang = x; if (rec) listen(); },         // the recognition begins again, so only while nobody speaks
    speaking: false,                                   // set by the page while the avatar's voice is playing
  };
  function measure() {
    if (muted) return; meter.getFloatTimeDomainData(data); let e = 0; for (const x of data) e += x * x;
    const db = 10 * Math.log10(e / data.length + 1e-9), now = performance.now(), dt = Math.min(300, now - tick); tick = now; floor += (db - floor) * (db < floor ? .2 : .003); floor = Math.min(-38, Math.max(-75, floor));
    const over = db - Math.max(floor + 11, -50) - (api.speaking ? 5 : 0); onLevel(Math.max(0, Math.min(1, (db - floor - 4) / 32)));
    if (over > 0) { loud += dt; quiet = 0; lastVoice = voice ? now : lastVoice; } else { quiet += dt; if (quiet > 120) loud = 0; }
    if (!voice && loud >= 110) { voice = true; began = now - loud; lastVoice = now; } else if (voice && quiet >= 420) { voice = false; onVoice(false, now - began - quiet); }
    if (voice && !quiet) onVoice(true, now - began);
  }
  function deaf() { if (rec) { rec.onresult = rec.onend = rec.onerror = null; try { rec.abort(); } catch {} rec = null; } }
  function listen() {
    deaf(); if (refused || muted || !live) return;
    const r = rec = new SR(); let done = 0; r.lang = lang; r.continuous = true; r.interimResults = true;
    r.onresult = (e) => {
      let sure = '', maybe = '';
      for (let i = done; i < e.results.length; i++) { const x = e.results[i], t = x[0].transcript.trim(); if (x.isFinal) { sure += ' ' + t; done = i + 1; } else maybe += ' ' + t; }
      onWords(sure.trim(), maybe.trim());
    };
    r.onerror = (e) => { if (/not-allowed|service-not|audio-capture|language/.test(e.error)) { refused = true; onLost(); } };
    r.onend = () => { if (rec === r) { rec = null; if (live && !muted && !refused) setTimeout(() => { if (!rec && live) listen(); }, 120); } };
    const track = stream?.getAudioTracks()[0];
    try { track ? r.start(track) : r.start(); } catch { try { r.start(); } catch { refused = true; onLost(); } }
  }
  return api;
}
