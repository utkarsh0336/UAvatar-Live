/** Hears in an open microphone when somebody begins to speak and when they have finished: loudness against the noise of the room, nothing else. No word and no voice is recognised
 * here, and nothing is kept. */

/** So long it has to be quiet after the last word, in seconds. A student who chose more time (module 8) gets more, or presses the button alone. */
const QUIET = 2;
/** So long it has to be loud: a cough or a door is shorter. */
const LOUD = 0.25;
/** The service takes at most 30 seconds. */
export const LONGEST = 28;

export type Heard = "" | "speaks" | "ended" | "long";

export class Speaking {
  private room: number;
  private loud = 0;
  private quiet = 0;
  private all = 0;
  private over = false;
  speaks = false;
  private pause: number;
  /** `more`: the factor of the time that the student chose; null: no end by silence. `room`: the noise of the room as it was heard before; below 0: not known yet. */
  constructor(more: number | null = 1, room = -1) {
    this.room = room;
    this.pause = more === null ? Infinity : QUIET * Math.max(1, more);
  }
  /** The steady noise of the room, as it is known now. */
  get noise() {
    return this.room;
  }
  /** The next piece of sound. Gives what has just happened: the first word, the end, or that it lasts too long. Each comes once. */
  hears(piece: Float32Array, rate: number): Heard {
    const seconds = piece.length / rate;
    let sum = 0;
    for (const v of piece) sum += v * v;
    const level = Math.sqrt(sum / (piece.length || 1));
    if (this.over) return "";
    this.all += seconds;
    if (this.all >= LONGEST) return (this.over = true), "long";
    // the noise of the room: it falls at once and rises slowly, and not while somebody speaks
    this.room = this.room < 0 ? Math.min(level, 0.02) : level < this.room ? level : this.speaks ? this.room : this.room + (level - this.room) * Math.min(1, seconds * 0.4);
    const voice = level > Math.max(0.012, this.room * (this.speaks ? 2 : 3));
    this.loud = voice ? this.loud + seconds : 0;
    this.quiet = voice ? 0 : this.quiet + seconds;
    if (!this.speaks && this.loud >= LOUD) return (this.speaks = true), "speaks";
    if (this.speaks && this.quiet >= this.pause) return (this.over = true), "ended";
    return "";
  }
}
