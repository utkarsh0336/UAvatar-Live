import { pitch } from "./ear.ts";

/**
 * While he speaks the page listens as well: is there a voice that is not his own? The browser takes his sound out of the microphone (echoCancellation), but not all of it and not at once.
 * So each piece is compared with what the loudspeaker was given: how much of it comes back is learned during the call, and only what is clearly more is somebody else. Where much comes back
 * the page soon hears nobody over him, and that is right: then the server alone decides. The answer is used for one thing only: he becomes softer for a moment.
 * (Tried and dropped: a filter of our own that learns the room. Behind the one of the browser it made 47 false alarms a minute instead of none.)
 */
const RATE = 16000, SLOT_S = 0.01;
const BACK_S = 0.36;        // so long after a sound the microphone may still have it: loudspeaker, room, microphone
const MORE_DB = 6;          // so much more than the echo is somebody else,
const CLEAR_DB = 6;         // and with so much more on top one piece is enough
const ROOM_DB = 12;         // so much louder than the quiet room
const USUAL_DB = 16;        // not so much softer than the caller usually speaks
const BEGINS_DB = -16;      // so much of his sound comes back, until it is known better
const LEAST_DB = -45;
const FORGETS_DB_S = 2.5;   // what comes back no more is forgotten,
const KEEPS_DB = 5;         // but what led to a wrong answer only so far
const START_DB = 15, START_S = 0.8; // when he begins after silence the browser needs a moment to take him out
const QUIET_DB = -80;
const RUN = 3;              // a hiss or a breath, which has no pitch, needs so many pieces
const AGAIN_S = 0.5;        // after one answer
const WRONG_S = 1.5;        // after a wrong one
const OVER_S = 1;           // so long after the last loud piece a moment is over

export class Barge {
  /** How loud the caller usually is, dBFS, if it is known (ear.ts). */
  usual: number | null = null;
  private played = new Map<number, number>(); // slot of 10 ms on the audio clock -> dBFS
  private leak = BEGINS_DB;
  private least = LEAST_DB;
  private began = -Infinity; // he, after silence
  private sounded = -Infinity;
  private most = QUIET_DB; // the loudest of the last answer against his own sound
  private floor = -60;
  private x4 = new Float32Array(160);
  private x1 = 0;
  private y1 = 0;
  private run = 0;
  private voices = 0;
  private from = 0;
  private next = -Infinity;
  private wrongs = 0;
  private last = 0;
  private busy = -Infinity; // the last loud piece

  /** This sounds from `at` (audio clock, s) on. */
  plays(at: number, pcm: ArrayLike<number>, rate = 24000, full = 32768): void {
    const n = Math.round(rate * SLOT_S), first = Math.floor(at / SLOT_S);
    for (let i = 0; i * n < pcm.length; i++) {
      let sum = 0;
      const end = Math.min(pcm.length, (i + 1) * n);
      for (let k = i * n; k < end; k++) sum += (pcm[k] / full) ** 2;
      this.played.set(first + i, 10 * Math.log10(sum / n + 1e-10));
    }
    for (const slot of this.played.keys()) {
      if (slot * SLOT_S > at - 1) break;
      this.played.delete(slot);
    }
  }
  /** From then on it does not sound after all. */
  silent(at: number): void {
    for (const slot of this.played.keys()) if (slot * SLOT_S >= at) this.played.delete(slot);
  }

  /** The loudest of his own that can be in a piece that was taken up until `t`. */
  private own(t: number): number {
    let most = QUIET_DB;
    for (let slot = Math.floor((t - BACK_S) / SLOT_S); slot <= Math.floor(t / SLOT_S); slot++) most = Math.max(most, this.played.get(slot) ?? QUIET_DB);
    return most;
  }

  /** It was nothing. Once: a noise, or the caller said "mm-hmm". Twice in a row: it is his echo, and as loud as that is usual from now on. */
  wrong(): void {
    this.leak = Math.min(6, this.wrongs++ ? Math.max(this.leak + 3, this.most) : this.leak + 3);
    if (this.wrongs > 1) this.least = this.leak - KEEPS_DB;
    this.next = Math.max(this.next, this.last + WRONG_S);
  }

  /** It was the caller, who had something to say. */
  right(): void {
    this.wrongs = 0;
    this.least = LEAST_DB;
  }

  /** One piece of the microphone (16 kHz, 20 ms) that ends at `t` on the audio clock. -> so many samples ago somebody began to speak. */
  hear(pcm: Int16Array, t: number): { ago: number } | null {
    const n = pcm.length / 4;
    this.last = t;
    this.x4.copyWithin(0, n);
    let sum = 0;
    for (let i = 0; i < n; i++) {
      let four = 0;
      for (let k = 4 * i; k < 4 * i + 4; k++) {
        const v = pcm[k] / 32768;
        this.y1 = 0.961 * (this.y1 + v - this.x1);
        this.x1 = v;
        sum += this.y1 * this.y1;
        four += this.y1;
      }
      this.x4[160 - n + i] = four / 4;
    }
    const db = 10 * Math.log10(sum / pcm.length + 1e-10), own = this.own(t), sounds = own > -60;
    if (sounds && t - this.sounded > 1) this.began = t;
    if (sounds) this.sounded = t;
    const start = START_DB * Math.max(0, 1 - (t - this.began) / START_S), echo = sounds ? own + this.leak + start : QUIET_DB;
    this.floor = db < this.floor ? Math.max(-75, this.floor + 0.3 * (db - this.floor)) : this.floor + 0.04;
    const line = Math.max(echo + MORE_DB, this.floor + ROOM_DB, this.usual === null ? -48 : this.usual - USUAL_DB), loud = db >= line, voice = loud && pitch(this.x4) > 0.5;
    if (sounds && t < this.next + AGAIN_S && this.next > 0) this.most = Math.max(this.most, db - own);
    if (!loud) {
      // learned only where he is loud, from what stands out of the room, and not while somebody may be speaking: a voice is no echo. If it was one, `wrong` says so
      const more = db - own - this.leak - start;
      if (own > -40 && (more <= 0 || t > this.busy + OVER_S)) this.leak = Math.max(this.least, more > 0 && db > this.floor + 6 ? this.leak + 0.3 * more : this.leak - FORGETS_DB_S * (pcm.length / RATE));
      this.run = this.voices = 0;
      return null;
    }
    this.busy = t;
    if (!this.run++) {
      const least = 32768 * 10 ** ((line - 6) / 20), at = pcm.findIndex((v) => Math.abs(v) >= least);
      this.from = t - (pcm.length - Math.max(0, at)) / RATE;
    }
    if (voice) this.voices++;
    if (t < this.next || !(this.voices >= 2 || (voice && db >= line + CLEAR_DB) || this.run >= RUN)) return null;
    this.next = t + AGAIN_S;
    this.most = sounds ? db - own : QUIET_DB;
    return { ago: Math.round((t - this.from) * RATE) };
  }
}
