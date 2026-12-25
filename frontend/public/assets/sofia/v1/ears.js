// The visitor's voice. The microphone stays open during the whole talk, also while the avatar speaks, so the visitor can interrupt.
// Two helpers work together: a level meter that notices a voice within about 0.15 s, and the browser's own speech recognition for the words.
export function createEars({ lang, onWords, onVoice, onLevel, onLost }) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  let stream = null, meter = null, data, rec = null, live = false, muted = false, floor = -62, loud = 0, quiet = 0, voice = false, began = 0, lastVoice = 0, clock = 0, tick = 0, refused = !SR;
  const api = {
    get words() { return !refused; }, get cancelsEcho() { return !!stream; }, get voice() { return voice; }, get muted() { return muted; },
    heardVoice: (ms) => voice || performance.now() - lastVoice < ms, silence: () => performance.now() - lastVoice,
    // Asks for the microphone (with echo cancelling, so that the avatar does not hear herself). Without it the words still work.
    async open(ctx) {
      if (!stream && navigator.mediaDevices?.getUserMedia) {
        try {
          stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
          meter = ctx.createAnalyser(); meter.fftSize = 1024; data = new Float32Array(1024); ctx.createMediaStreamSource(stream).connect(meter);
        } catch (e) { stream = null; }
      }
      return !!stream;
    },
    start() { live = true; if (stream) for (const t of stream.getTracks()) t.enabled = !muted; clearInterval(clock); if (meter) clock = setInterval(measure, 40); listen(); },
    mute(on) { muted = on; if (stream) for (const t of stream.getTracks()) t.enabled = !on; if (on) { deaf(); onLevel(0); } else if (live) listen(); },
    stop() { live = false; clearInterval(clock); deaf(); onLevel(0); if (stream) { for (const t of stream.getTracks()) t.stop(); stream = null; meter = null; } voice = false; },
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

// ---------- telling the visitor's words from the avatar's own voice in the speakers
const split = (t) => t.toLowerCase().replace(/[’'`.]/g, '').replace(/[^a-z0-9\u0900-\u097f]+/g, ' ').trim().split(' ').filter(Boolean);
const same = (a, b) => a === b || (a.length > 3 && b.length > 3 && (a.slice(0, 4) === b.slice(0, 4) || near(a, b)));
function near(a, b) { if (Math.abs(a.length - b.length) > 1) return false; let i = 0, j = 0, d = 0; while (i < a.length && j < b.length) { if (a[i] === b[j]) { i++; j++; } else { if (++d > 1) return false; if (a.length > b.length) i++; else if (b.length > a.length) j++; else { i++; j++; } } } return d + (a.length - i) + (b.length - j) <= 1; }
const common = (T, S) => { const L = Array.from({ length: T.length + 1 }, () => new Uint16Array(S.length + 1)); for (let i = T.length - 1; i >= 0; i--) for (let j = S.length - 1; j >= 0; j--) L[i][j] = same(T[i], S[j]) ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]); return L[0][0]; };
// Speech recognition sends one sentence several times: first guesses, later the final text. Returns the words of `text` that come after `start`
// when both are the same sentence (some words may have been corrected), or null when `text` is another sentence.
export function beyond(text, start) {
  const T = split(text), S = split(start); if (!T.length || !S.length) return null;
  const n = Math.min(T.length, S.length), hits = common(T.slice(0, S.length + 1), S); return hits >= Math.max(1, Math.ceil(n * .6)) ? T.slice(S.length) : null;
}
// Puts two final texts together. Some phones send "what", "what does", "what does it cost" as three final texts: then the longest one counts.
export function join(a, b) {
  if (!a || !b) return (a || b || '').trim(); const A = split(a), B = split(b);
  if (B.length >= A.length && A.every((w, i) => w === B[i])) return b.trim(); return A.length >= B.length && B.every((w, i) => w === A[A.length - B.length + i]) ? a.trim() : (a + ' ' + b).trim();
}
// Returns `text` without the runs of words that come from the avatar (`own`: what she has said of her line so far).
// least: how many words in a row count as an echo. tail: she has just finished, so only the end of her line can still be heard.
export function withoutEcho(text, own, least = 2, tail = false) {
  const T = split(text), S = split(own); if (!T.length || !S.length) return text;
  const n = T.length, m = S.length, L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = same(T[i], S[j]) ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const at = new Int16Array(n).fill(-1); for (let i = 0, j = 0; i < n && j < m;) { if (same(T[i], S[j]) && L[i][j] === L[i + 1][j + 1] + 1) { at[i++] = j++; } else if (L[i + 1][j] >= L[i][j + 1]) i++; else j++; }
  const drop = new Array(n).fill(false);
  for (let i = 0; i < n;) { if (at[i] < 0) { i++; continue; } let k = i + 1; while (k < n && at[k] >= 0 && at[k] - at[k - 1] <= 2) k++; const run = k - i, echo = tail ? run >= 6 || (run >= 2 && at[k - 1] >= m - 2) : run >= least || (run === n && least < 3); if (echo) for (let q = i; q < k; q++) drop[q] = true; i = k; }
  if (!drop.includes(true)) return text; return T.filter((_, i) => !drop[i]).join(' ');
}
