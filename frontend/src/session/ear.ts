import type { Cue } from "./cues.ts";

/**
 * The page's own ear: when the caller begins to speak, stops for a moment, and how loud he is. The server's ear is better but its word comes too late for a nod.
 * It takes the pieces that go to the server anyway (16 kHz, 20 ms each) and keeps nothing of them but a few numbers. Speech here is what is louder than the room and
 * has a pitch: a fan is steady, so it becomes the room; keys and breath have no pitch.
 */
const RATE = 16000;
export const QUIET_S = 0.24;      // so long nothing: a pause. The gaps between words are shorter
export const LEAST_S = 0.8;       // of speech before it: after a single word nobody nods
const LOUD_EVERY_S = 0.2;
const BEGINS = [4, 8];            // speech begins with so many pieces with a voice among the last so many
const HISS_S = 0.2;               // so long a sound without a pitch still belongs to the word (s, sh, f); longer is breath
const FLOOR_DB = -60;             // no room counts as quieter: behind a noise filter silence is nothing at all, and everything would stand out from it
const BLOCK = 25, BLOCKS = 6;     // the room is the quietest moment of the last 3 s
// Only when it is quick: a first look up, before it is known that it is a voice.
const STANDS_OUT_DB = 10;         // so much louder than the room,
const LOUD_RUN = 2;               // for so many pieces, or for one with a pitch
const COMES_TO_NOTHING_S = [0.24, 0.6]; // so long quiet after it, or so long loud and still no voice: it was nothing
const DOUBTS_S = 4;               // after that only a pitch counts for so long

/** How much of the sound repeats itself like a voice (70 to 400 Hz), 0 to 1. `x`: 40 ms at 4 kHz. */
export function pitch(x: Float32Array): number {
  let best = 0, least = 1;
  for (let lag = 6; lag <= 57; lag++) {
    let xy = 0, xx = 1e-9, yy = 1e-9;
    for (let i = 0, n = x.length - lag; i < n; i++) {
      xy += x[i] * x[i + lag];
      xx += x[i] * x[i];
      yy += x[i + lag] * x[i + lag];
    }
    const r = xy / Math.sqrt(xx * yy);
    least = Math.min(least, r);
    if (lag >= 10 && r - Math.max(least, 0) > 0.25) best = Math.max(best, r); // it falls and comes back: a dull rumble only falls
  }
  return best;
}

export class Ear {
  /** The caller is in the middle of a phrase. */
  speaking = false;
  /** Tells the first loud sound at once ("onset"), and "calm" if no voice comes of it. */
  quick = false;
  /** How loud the caller usually is, dBFS; null before he spoke. */
  get usual(): number | null {
    return this.own;
  }
  /** A first loud sound was told, and it is not known yet what it is. */
  get alert(): boolean {
    return this.early !== null;
  }
  private early: { from: number; last: number } | null = null;
  private loud = 0;
  private loudFrom = 0;
  private doubt = -Infinity;
  private t = 0;
  private from = 0;
  private last = -Infinity;      // when something of the phrase was heard last,
  private voiced = 0;    // and something with a pitch
  private own: number | null = null; // how loud the caller usually is, dBFS
  private run: { t: number; voice: boolean }[] = [];
  private lows: number[] = [];
  private low = Infinity;
  private count = 0;
  private near = [0, 0, 0];
  private told = 0;
  private top = -Infinity;
  private x1 = 0;
  private y1 = 0;
  private x4 = new Float32Array(160);

  /** So long the caller has been quiet, s. */
  get quietS(): number {
    return this.speaking ? 0 : this.t - this.last;
  }

  /** Now it is not listened (he speaks himself, or the microphone is off): what was heard before does not go on after it. */
  rest(): void {
    this.speaking = false;
    this.run = [];
    this.early = null;
    this.loud = 0;
  }

  /** The first loud sound after silence. `pcm`: this piece, `t`: its end. */
  private looksUp(pcm: Int16Array, t: number, db: number, floor: number, voice: boolean): Cue | null {
    const line = Math.max(floor + STANDS_OUT_DB, this.own === null ? FLOOR_DB + 12 : this.own - 18), loud = db >= line || voice;
    if (this.early) {
      if (loud) this.early.last = t;
      if (t - this.early.last < COMES_TO_NOTHING_S[0] && t - this.early.from < COMES_TO_NOTHING_S[1]) return null;
      this.early = null;
      this.loud = 0;
      this.doubt = t + DOUBTS_S;
      return { type: "calm" };
    }
    if (!loud) return (this.loud = 0), null;
    if (!this.loud++) {
      const least = 32768 * 10 ** (Math.max(floor + STANDS_OUT_DB - 3, line - 6) / 20), at = pcm.findIndex((v) => Math.abs(v) >= least);
      this.loudFrom = t - (pcm.length - Math.max(0, at)) / RATE;
    }
    if (!voice && (this.loud < LOUD_RUN || t < this.doubt)) return null;
    this.early = { from: t, last: t };
    return { type: "onset", ago: Math.round((t - this.loudFrom) * RATE) };
  }

  private level(pcm: Int16Array): number {
    const n = pcm.length / 4, x = this.x4;
    x.copyWithin(0, n);
    let sum = 0;
    for (let i = 0; i < n; i++) {
      let four = 0;
      for (let k = 4 * i; k < 4 * i + 4; k++) {
        const v = pcm[k] / 32768;
        this.y1 = 0.961 * (this.y1 + v - this.x1); // without the rumble below 100 Hz
        this.x1 = v;
        sum += this.y1 * this.y1;
        four += this.y1;
      }
      x[x.length - n + i] = four / 4;
    }
    return 10 * Math.log10(sum / pcm.length + 1e-10);
  }

  private room(power: number): number {
    this.near = [this.near[1], this.near[2], power];
    this.low = Math.min(this.low, 10 * Math.log10((this.near[0] + this.near[1] + this.near[2]) / 3 + 1e-10));
    if (++this.count % BLOCK === 0) {
      this.lows = [...this.lows.slice(1 - BLOCKS), this.low];
      this.low = Infinity;
    }
    return Math.max(FLOOR_DB, Math.min(this.low, ...this.lows));
  }

  /** One piece of the microphone -> what the face may react to now. */
  hear(pcm: Int16Array): Cue[] {
    const s = pcm.length / RATE, t = (this.t += s), db = this.level(pcm), floor = this.room(10 ** (db / 10)), own = this.own ?? -Infinity, out: Cue[] = [];
    if (this.count < 4) return out; // the first numbers mean nothing yet
    const enough = this.speaking ? Math.max(floor + 5, own - 20) : Math.max(floor + 9, own - 20);
    const voice = db >= enough && pitch(this.x4) > 0.5;
    if (voice) this.own = this.own === null ? db : this.own + (db > this.own ? 0.15 : 0.02) * (db - this.own);
    else if (!this.speaking && this.own !== null) this.own -= 0.3 * s; // he may have gone further away
    if (!this.speaking) {
      const up = this.quick ? this.looksUp(pcm, t, db, floor, voice) : null;
      if (up) out.push(up);
      this.run = [...this.run.slice(1 - BEGINS[1]), { t, voice }];
      const with_ = this.run.filter((x) => x.voice);
      if (with_.length < BEGINS[0]) return out;
      this.speaking = true;
      this.from = with_[0].t - s;
      this.last = this.voiced = this.told = t;
      this.top = db;
      this.run = [];
      this.early = null;
      this.loud = 0;
      return [...out, { type: "speech" }];
    }
    this.top = Math.max(this.top, db);
    if (voice) this.last = this.voiced = t;
    else if (db >= Math.max(floor + 8, own - 18) && t - this.voiced <= HISS_S) this.last = t;
    if (t - this.last >= QUIET_S - 1e-6) {
      this.speaking = false;
      const spokeS = this.last - this.from;
      if (spokeS >= LEAST_S) out.push({ type: "pause", spokeS });
    } else if (t - this.told >= LOUD_EVERY_S - 1e-6 && this.own !== null) {
      out.push({ type: "loud", level: Math.min(1, Math.max(0, 0.5 + (this.top - this.own) / 24)) });
      this.told = t;
      this.top = -Infinity;
    }
    return out;
  }
}
