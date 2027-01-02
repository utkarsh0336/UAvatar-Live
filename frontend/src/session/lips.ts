/**
 * Which picture of an answer is shown at this moment of the voice. Only numbers here; liveAvatar.ts draws them.
 * A mouth that comes behind the voice looks worse than a face at rest, so a picture that is too late is never shown: first the last one stands for a moment, then the resting
 * picture is back, and the lips join in again where the voice is by then (the owner's call of 30 December 2026: 2 s behind for the whole greeting).
 */
export const FPS = 25;
export const LATE_S = 0.12;  // further behind the voice than this is seen
export const FREEZE_S = 0.5; // so long the last picture may stand: a short pause in the line
// The lips join in the middle of an answer only when they can stay, else they would come and go with every batch of the face server (28 pictures at once):
const AHEAD = 20;            // so many pictures lie ready,
const STEADY_S = 1;          // or for so long none was missing (a slow line that brings each just in time)

// The voice goes only as far as its pictures are there (the owner's call of 30 December 2026, 8:50: the line was slow, the voice went ahead, and a still face spoke the whole answer).
// So on a slow line both stop together, between two words, and both go on together.
export const START_S = 0.4;    // so much of an answer has its pictures before the voice begins,
export const RESERVE_S = 0.7;  // and so much more after an answer that had to stop: then it is the whole first batch
export const REFILL_S = 0.9;   // so much before it goes on after a stop
const QUIET_S = 0.35;          // it stops at the quietest moment in the last so many seconds that have pictures, or in their second half
/** A sentence is not cut into smaller parts than the second number as long as the first number of seconds is still to be heard. */
const PARTS_S = [[0.3, 0.5], [0.12, 0.25], [-1, 0.1]];
export const NO_PICTURE_S = 8; // no picture at all for so long, and the voice speaks alone,
export const LOST_S = 5;       // or none for so long in the middle of an answer
export const HUNGRY_S = 0.4;   // so long a sentence waits for its last pictures when the face server itself waits for the next sentence,
export const HUNGRY_FIRST_S = 1.5; // and so long the very first words do

/** The quietest moment between these two samples, the last one of several: there a pause is not heard as a cut. */
export function quietest(pcm: Int16Array, from: number, to: number, width = 480): number {
  let best = to, least = Infinity;
  for (let at = from; at + width <= to; at += width / 2) {
    let sum = 0;
    for (let i = at; i < at + width; i++) sum += Math.abs(pcm[i]);
    if (sum <= least) [least, best] = [sum, at + width / 2];
  }
  return best;
}

/** The face server draws 28 pictures at once, from the sound two pictures before. With `seconds` of sound and no end told it can draw no more than this. */
export const drawable = (seconds: number) => Math.floor((Math.floor(seconds * FPS + 1e-6) + 2) / 28) * 28;

/**
 * How many samples of the next piece may be given to the loudspeaker now. `room`: so many seconds after what it has already have pictures. `ahead`: so much of that is not heard yet.
 * `whole`: seconds of this piece; `least`: so much room is needed first (to begin, or to go on after a stop).
 */
export function mayPlay(pcm: Int16Array, room: number, ahead: number, least: number, rate = 24000): number {
  const whole = pcm.length / rate;
  if (room + 1e-6 < least) return 0;
  if (whole <= room + 1e-6) return pcm.length;
  if (room < PARTS_S.find(([more]) => ahead > more)![1]) return 0;
  return quietest(pcm, Math.floor(Math.max(room / 2, room - QUIET_S) * rate), Math.floor(room * rate));
}

/**
 * The sound of an answer, piece by piece as it is played. The pictures are numbered by the sound and not by the time: a pause, because the next piece came late, moves the lips with it.
 */
export class Sound {
  private pieces: { at: number; s: number; from: number }[] = [];

  /** The next piece begins at this moment of the audio clock and lasts so long. */
  add(at: number, s: number): void {
    const last = this.pieces.at(-1);
    this.pieces.push({ at, s, from: last ? last.from + last.s : 0 });
  }

  /** What begins at this moment or later is not played after all. */
  cut(at: number): void {
    this.pieces = this.pieces.filter((p) => p.at < at);
  }

  /** From this moment on nothing is heard, also not the rest of the piece that sounds now: it comes later, as a piece of its own. */
  stop(at: number): void {
    this.cut(at);
    const last = this.pieces.at(-1);
    if (last && last.at + last.s > at) last.s = at - last.at;
  }

  /** What is heard at this moment: the second of the answer, and for how long nothing has been heard since. Null: it has not begun. */
  heard(now: number): { at: number; quiet: number } | null {
    for (let i = this.pieces.length - 1; i >= 0; i--) {
      const p = this.pieces[i], into = now - p.at;
      if (into >= 0) return { at: p.from + Math.min(into, p.s), quiet: Math.max(0, into - p.s) };
    }
    return null;
  }
}

export class Lips {
  on = false;
  /** The last picture that was shown. */
  last = -1;
  /** So often the picture for this moment was not there. */
  late = 0;

  from: number;
  private since = 0;
  private seen = -1;
  private paused = false;

  /** `from`: the first picture that may be shown. */
  constructor(from = 0) {
    this.from = from;
  }

  /** `at`: what is heard now, in seconds of the answer. `newest`: the highest number that has come. `quiet`: for so long nothing has been heard. -> the picture to draw now, or null. */
  step(at: number, has: (k: number) => boolean, newest: number, quiet = 0): number | null {
    if (quiet > FREEZE_S) {
      this.on = false; // a mouth that stands open without a sound looks dead
      this.paused = true;
      return null;
    }
    const need = Math.floor(at * FPS + 1e-6), first = Math.max(this.from, this.last + 1);
    if (need < first) return null;
    let k = need;
    while (k >= first && at - k / FPS < LATE_S && !has(k)) k--;
    if (k < need && !quiet) this.late++;
    if (k >= first && at - k / FPS < LATE_S) {
      if (at - this.seen > 0.3) this.since = at;
      this.seen = at;
      if (this.on || this.paused || need < this.from + 8 || newest - need >= AHEAD || at - this.since >= STEADY_S) {
        this.on = true;
        this.paused = false;
        return (this.last = k);
      }
    }
    if (at - this.last / FPS > FREEZE_S) this.on = false;
    return null;
  }

  /** No later moment can show this one. */
  over(k: number, at: number): boolean {
    return k <= this.last || at - k / FPS >= LATE_S;
  }
}
