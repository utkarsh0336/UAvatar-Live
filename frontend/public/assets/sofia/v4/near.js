// Is somebody speaking to her, and is it really a person? It hears two sounds in the audio thread: the microphone, and what she says herself.
// Nothing is kept of them but a few numbers of the last seconds. It knows no words: `voice` is a voice, whatever it says.
//
//   maybe   something is louder than the room and than her own echo, for about 30 ms: she looks up, and gets softer
//   voice   it has a pitch like a voice, is no hum, and lasts: she stops
//   noise   it was no voice after all (a fan, a cough, a door): back to loud
//   pause   the person is quiet for 0.24 s.   on: and goes on.   end: and has been quiet for 0.6 s
//
// Every event says at which sample (counted by the audio clock) the sound really began or ended, not when that was noticed.
const HOP = 160, FFT = 256, RATE = 16000;              // pieces of 10 ms at 16 kHz
const EDGES = [2, 5, 9, 14, 20, 28, 40, 56, 80, 120];  // bands of a voice, in steps of 62.5 Hz: 125 Hz to 7.5 kHz
const BANDS = EDGES.length - 1, LOWEST = -64;          // no room counts as quieter than this, dB: behind a noise filter silence is nothing at all
const BLOCK = 30, ROOM = 8;                            // the room is the quietest moment of the last 8 x 0.3 s
const LAGS = 50;                                       // her echo may come up to 0.5 s late
const ABOVE_ROOM = 12, ABOVE_ECHO = 6;                 // so much louder than both, dB
const db = (e) => 10 * Math.log10(e + 1e-10);

const COS = new Float32Array(FFT), SIN = new Float32Array(FFT), HANN = new Float32Array(FFT);
for (let i = 0; i < FFT; i++) { COS[i] = Math.cos(2 * Math.PI * i / FFT); SIN[i] = Math.sin(2 * Math.PI * i / FFT); HANN[i] = .5 - .5 * COS[i]; }
const re = new Float32Array(FFT), im = new Float32Array(FFT);
/** How loud each band of a voice is, dB. */
function bands(x, out) {
  for (let i = 0, j = 0; i < FFT; i++) {
    re[j] = x[i] * HANN[i]; im[j] = 0;
    let bit = FFT >> 1; while (j & bit) { j ^= bit; bit >>= 1; } j |= bit;
  }
  for (let n = 2; n <= FFT; n <<= 1) for (let s = 0, half = n >> 1, step = FFT / n; s < FFT; s += n) for (let k = 0; k < half; k++) {
    const a = s + k, b = a + half, c = COS[k * step], d = -SIN[k * step], r = re[b] * c - im[b] * d, q = re[b] * d + im[b] * c;
    re[b] = re[a] - r; im[b] = im[a] - q; re[a] += r; im[a] += q;
  }
  for (let b = 0; b < BANDS; b++) { let e = 0; for (let k = EDGES[b]; k < EDGES[b + 1]; k++) e += re[k] * re[k] + im[k] * im[k]; out[b] = db(e * 5.33 / FFT / FFT); }
  return out;
}

/** How much of the sound repeats itself like a voice (70 to 400 Hz), 0 to 1, and how often in a second. `x`: 40 ms at 4 kHz. The same way as Ear in src/session/ear.ts. */
export function pitch(x) {
  let best = 0, least = 1, at = 0;
  for (let lag = 6; lag <= 57; lag++) {
    let xy = 0, xx = 1e-9, yy = 1e-9;
    for (let i = 0, n = x.length - lag; i < n; i++) { xy += x[i] * x[i + lag]; xx += x[i] * x[i]; yy += x[i + lag] * x[i + lag]; }
    const r = xy / Math.sqrt(xx * yy); least = Math.min(least, r);
    if (lag >= 10 && r - Math.max(least, 0) > .25 && r > best + .02) { best = r; at = lag; }     // it falls and comes back: a dull rumble only falls
  }
  return [best, at && 4000 / at];
}

/** One of the two sounds, in pieces of 10 ms at 16 kHz. */
class Line16 {
  constructor(rate) { this.step = rate / RATE; this.sum = this.n = this.at = this.fill = 0; this.x = new Float32Array(FFT); this.hop = new Float32Array(HOP); }
  /** True when a piece is full: `x` then ends with it. */
  push(v) {
    this.sum += v; this.n++; if (++this.at < this.step) return false;
    this.at -= this.step; this.hop[this.fill++] = this.sum / this.n; this.sum = this.n = 0;
    if (this.fill < HOP) return false;
    this.fill = 0; this.x.copyWithin(0, HOP); this.x.set(this.hop, FFT - HOP); return true;
  }
}

export class Near {
  /** tell(event): { e, at, ms, hum }, `at` counted in samples of `rate`. echo: how loud her echo may be against her voice before it was measured, dB. */
  constructor(rate, tell, echo = -14) {
    this.rate = rate; this.tell = tell; this.mic = new Line16(rate); this.own = new Line16(rate); this.count = 0;
    this.slow = new Float32Array(160); this.m = new Float32Array(BANDS); this.o = new Float32Array(BANDS).fill(-100); this.soft = new Float32Array(BANDS).fill(NaN);
    this.past = Array.from({ length: LAGS }, () => new Float32Array(BANDS).fill(-100)); this.h = 0;            // what she said in the last half second
    this.lows = []; this.low = new Float32Array(BANDS).fill(Infinity); this.age = 0;                             // the room
    this.peaks = Array.from({ length: ROOM }, () => new Float32Array(BANDS).fill(echo)); this.peak = new Float32Array(BANDS).fill(-60); this.peakAge = 0; this.wait = [];   // her echo
    this.run = []; this.begin = 0; this.last = -1e9; this.state = 'quiet'; this.voiced = 0; this.hums = 0; this.paused = false; this.usual = null; this.sum = this.n = 0; this.level = -100; this.hz = this.hisses = this.hops = 0;
  }
  /** Both sounds, the same number of samples. `own` may be missing: she is silent. */
  push(mic, own) {
    for (let i = 0; i < mic.length; i++) { const o = this.own.push(own ? own[i] : 0); this.count++; if (this.mic.push(mic[i])) this.hop(o); }
  }
  hop() {
    const { m, o, past } = this, x = this.mic.x, now = this.count; this.hops++;
    bands(x, m); bands(this.own.x, o); past[this.h = (this.h + 1) % LAGS].set(o);
    let e = 0; for (let i = FFT - HOP; i < FFT; i++) e += x[i] * x[i]; this.level = db(e / HOP);
    this.slow.copyWithin(0, 40); for (let i = 0; i < 40; i++) { const k = FFT - HOP + i * 4; this.slow[120 + i] = (x[k] + x[k + 1] + x[k + 2] + x[k + 3]) / 4; }
    // the room, and her echo
    let hits = 0, tops = 0, low = -100, high = -100, deep = -100, top = -100, speaks = false;
    for (let b = 0; b < BANDS; b++) {
      const s = this.soft[b] = Number.isNaN(this.soft[b]) ? m[b] : this.soft[b] + (m[b] - this.soft[b]) * .3; this.low[b] = Math.min(this.low[b], s);
      let room = this.low[b]; for (const l of this.lows) room = Math.min(room, l[b]);
      let said = -100; for (const p of past) said = Math.max(said, p[b]);
      let echo = -100; if (said > -62) { speaks = true; echo = this.peak[b]; for (const p of this.peaks) echo = Math.max(echo, p[b]); echo += said; }
      this.diff ??= new Float32Array(BANDS); this.diff[b] = said > -50 ? m[b] - said : -100;
      const silent = Math.max(room, LOWEST) + ABOVE_ROOM; if (b < 5 && m[b] > echo + ABOVE_ECHO) deep = Math.max(deep, m[b]);
      if (m[b] > Math.max(silent, echo + ABOVE_ECHO)) { hits++; if (b > 5) { tops++; top = Math.max(top, m[b]); } if (b < 2) low = Math.max(low, m[b]); else if (b > 2) high = Math.max(high, m[b]); }
    }
    this.speaks = speaks;
    if (++this.age >= BLOCK) { this.age = 0; this.lows.push(this.low); if (this.lows.length > ROOM) this.lows.shift(); this.low = new Float32Array(BANDS).fill(Infinity); }
    const hiss = tops >= 2 && top > deep + 16 && top > -54;      // s and sh: far more above 2.5 kHz than below. In the noise of a fan or of water it is only 7 to 11 dB more
    const near = hits >= 3 || hiss || (hits === 2 && low > -45), [r, hz] = near ? pitch(this.slow) : [0, 0], voiced = near && r > .55, hum = voiced && low - Math.max(high, ...m.subarray(3)) > 20;
    this.hz = voiced ? hz : 0;
    // What she is heard with herself is learned only from moments with nobody else in them: a fifth of a second later it is known whether there was somebody.
    if (near) this.wait.length = 0; else if (speaks) { this.wait.push(Float32Array.from(this.diff)); if (this.wait.length > 20) { const d = this.wait.shift(); for (let b = 0; b < BANDS; b++) this.peak[b] = Math.max(this.peak[b], d[b]); if (++this.peakAge >= BLOCK) { this.peakAge = 0; this.peaks.push(this.peak); this.peaks.shift(); this.peak = new Float32Array(BANDS).fill(-60); } } }
    this.decide(near, voiced || hiss && this.hisses > 4, hum, now); this.hisses = hiss ? this.hisses + 1 : 0;
  }
  decide(near, voiced, hum, now) {
    const s = this.rate / 1000, back = (ms) => now - Math.round(ms * s), run = this.run; run.push([near, voiced, hum]); if (run.length > 18) run.shift();
    const last = (n, k) => { let c = 0; for (let i = Math.max(0, run.length - n); i < run.length; i++) if (run[i][k]) c++; return c; };
    if (near) this.last = now;
    const quiet = (now - this.last) / s;
    if (this.state === 'quiet' && last(4, 0) >= 3) {
      let i = run.length - 1; while (i > 0 && (run[i - 1][0] || (i > 1 && run[i - 2][0]))) i--;
      this.state = 'maybe'; this.begin = back((run.length - i) * 10); this.voiced = this.hums = 0; this.sum = this.n = 0; this.tell({ e: 'maybe', at: this.begin });
    }
    if (this.state === 'quiet') return;
    if (voiced) { this.voiced++; this.sum += this.level; this.n++; if (hum) this.hums++; }
    const ms = (now - this.begin) / s;
    if (this.state !== 'voice' && ms >= 130 && last(18, 0) >= 8 && last(18, 1) >= 4 && last(18, 1) - last(18, 2) >= 4) {
      const faint = this.usual !== null && this.speaks && this.sum / this.n < this.usual - 9 && ms < 400;                  // "haan", said for himself: much softer than he speaks to her
      if (!faint) { this.state = 'voice'; this.paused = false; this.tell({ e: 'voice', at: this.begin, ms }); }
    }
    if (this.state === 'maybe' && ms > 300 && last(18, 1) < 4) { this.state = 'noise'; this.tell({ e: 'noise', at: this.begin, ms }); }
    if (this.state === 'voice') {
      if (!this.paused && quiet >= 240) { this.paused = true; this.tell({ e: 'pause', at: this.last, ms: (this.last - this.begin) / s }); }
      else if (this.paused && !quiet && last(4, 0) >= 3) { this.paused = false; this.tell({ e: 'on', at: back(30) }); }
    }
    if (quiet >= (this.state === 'voice' ? 600 : 160)) {
      const was = this.state, long = (this.last - this.begin) / s;
      if (was === 'voice' && !this.speaks && this.n > 30) { const mean = this.sum / this.n; this.usual = this.usual === null ? mean : this.usual + (mean - this.usual) * .4; }
      this.state = 'quiet'; run.length = 0; if (was !== 'noise') this.tell({ e: was === 'voice' ? 'end' : 'noise', at: this.last, ms: long, hum: this.voiced > 5 && this.hums > this.voiced * .6 });
    }
  }
}

// In the audio thread. Input 0: the microphone, input 1: her voice. The output is no sound: it is what is taken off her loudness (0: nothing, -0.75: soft, -1: silent),
// and goes straight to her loudness control. So she gets softer although the page may be busy drawing; and if this ever fails, nothing is taken off.
// Messages in: { ducks } 0: never, 1: softer only, 2: softer, and silent for a voice that is longer than a "mm-hmm". { goal }: back to loud (0), or silent.
// Messages out: the events of Near, { e: 'long' } at that moment, and { e: 'sound' }.
export const NOD = 420;                                 // ms from the first sound to the last one so far: the quarter of a second after a short word, in which it is not yet known that he is done, does not count. 0: silent at once for every voice, also for "haan" and "mm-hmm"
if (typeof registerProcessor === 'function') registerProcessor('sofia-near', class extends AudioWorkletProcessor {
  constructor({ processorOptions: o }) {
    super(); this.take = this.goal = this.ducks = this.sent = this.base = this.voice = 0;
    this.near = new Near(sampleRate, (x) => {
      this.voice = x.e === 'voice' ? this.near.count - (x.ms || 0) * sampleRate / 1000 : x.e === 'on' ? this.near.count : 0;
      if (this.ducks && this.near.speaks) { if (x.e === 'maybe') this.goal = -.75; else if (x.e === 'voice' && this.ducks > 1) this.goal = -.88; else if (x.e === 'noise' || (this.ducks < 2 && x.e === 'end')) this.goal = 0; }
      this.port.postMessage({ ...x, t: (currentFrame + x.at - this.base) / sampleRate });
    }, o.echo);
    this.port.onmessage = ({ data }) => { if ('ducks' in data) this.ducks = data.ducks; if ('goal' in data) this.goal = data.goal; };
  }
  process([mic, own], [out]) {
    const to = out[0], near = this.near; this.base = near.count; near.push(mic[0] ?? new Float32Array(to.length), own[0]);
    if (this.voice && near.last - this.voice > NOD * sampleRate / 1000) { this.voice = 0; if (this.ducks > 1 && near.speaks) this.goal = -1; this.port.postMessage({ e: 'long', t: currentTime }); }
    const way = 1 / sampleRate / (this.goal < this.take ? .014 : this.take < -.8 ? .02 : .09);
    for (let i = 0; i < to.length; i++) { this.take += Math.max(-way, Math.min(way, this.goal - this.take)); to[i] = this.take; }
    // 40 ms at 4 kHz while somebody may be speaking: how loud and how high, for Ear in clauses.js. It stays in this tab and is not kept.
    if (near.hops - this.sent >= 4) { this.sent = near.hops; if (near.state !== 'quiet') this.port.postMessage({ e: 'sound', t: currentTime, x: near.slow.slice() }); }
    return true;
  }
});
