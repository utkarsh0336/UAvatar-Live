/**
 * The ear of the page while he speaks (docs/STRICT_INTERACTION.md, L05 and L06, only with the part "stop"; for "listen" the first loud sample). It is fast and knows no words: softer after
 * 60 ms of any sound, silent as soon as it is a voice. What the voice said decides the service (trainer/live/stopping.py); until then he keeps his place.
 * A voice has a pitch: what comes 2.5 to 14 ms later looks the same. A click, a chair, a cough, keys and a fan have none; a door that bangs is only low, so the lowest tones do not count.
 * The numbers come from 96 words of ten voices and 72 noises: a voice after 60 ms (half of them) and 200 ms (95 of 100; an "s" at the beginning has no pitch), no noise at all.
 */
/** 20 ms pieces of 16 kHz. */
const PIECE = 320, FLOOR = 0.003, ABOVE = 3.2, LEAST = 0.008;
/** While he speaks, a student is so much louder than the room: what is left of his own voice in the microphone is no student. */
const WHILE_HE_SPEAKS = 1.6;
const ATTENTIVE = 2, SOFT = 3, VOICE = 3; // pieces: the face listens; he is softer; so many with a pitch and he is silent
const PITCH = 0.45, LOW = 250, NOT_LOW = 0.5; // how well it fits itself; hertz; and so much of it has to be above them
/** Somebody far away, another student: softer than this part of the voice that talks to him. */
const FAR = 0.22;
/** His own voice comes back out of the loudspeaker: it is gone as soon as he is softer, and never as loud as the student. Then only something louder than that counts for the rest of the talk. */
const ECHO_GONE = 15, ECHO = 1.4, ECHO_MOST = 0.06;

export type Heard = "" | "attentive" | "soft" | "silent";

/** How well 40 ms of sound fit themselves a little later, 0 to 1. */
export function pitched(w: Float32Array): number {
  let best = 0;
  for (let lag = 40; lag < 230; lag += 2) {
    let ab = 0, aa = 0, bb = 0;
    for (let i = lag; i < w.length; i++) {
      const a = w[i - lag], b = w[i];
      ab += a * b;
      aa += a * a;
      bb += b * b;
    }
    const like = ab / (Math.sqrt(aa * bb) + 1e-12);
    if (like > best) best = like;
  }
  return best;
}

const loudness = (x: Float32Array, from = 0) => {
  let sum = 0;
  for (let i = from; i < x.length; i++) sum += x[i] * x[i];
  return Math.sqrt(sum / Math.max(1, x.length - from));
};

export class Ear {
  /** The noise of the room, learned while nobody speaks. */
  floor = FLOOR;
  /** How loud the student is who talks to him; 0: not known yet. */
  near = 0;
  /** How loud his own voice comes back, when it does. */
  echo = 0;
  /** The loudness of the last piece. */
  level = 0;
  /** This piece is the first loud one. */
  begins = false;
  private he = false; // he was heard in the piece before
  private loud = 0; // pieces of sound
  private voice = 0; // of them with a pitch
  private said: Heard = "";
  private since = 0; // pieces since he was made softer
  private gone = 0; // after so many of these the sound was over
  private peak = 0;
  private window = new Float32Array(2 * PIECE); // the last 40 ms, without the lowest tones
  private x = 0;
  private y = 0;

  /** 20 ms of the microphone. `he`: he is heard now, in the lesson or in an answer; also while he is only softer or stands still because of this sound. */
  piece(s: Int16Array, he: boolean): Heard {
    const a = 1 / (1 + (2 * Math.PI * LOW) / 16000), w = this.window;
    w.copyWithin(0, PIECE);
    let sum = 0;
    for (let i = 0; i < PIECE; i++) {
      const v = (s[i] ?? 0) / 32768;
      sum += v * v;
      this.y = a * (this.y + v - this.x);
      this.x = v;
      w[PIECE + i] = this.y;
    }
    const level = (this.level = Math.sqrt(sum / PIECE)), least = Math.max(ABOVE * this.floor, LEAST);
    const loud = level > (he ? Math.max(least * WHILE_HE_SPEAKS, this.echo * ECHO, this.near * FAR) : least);
    if (!loud && !this.said) this.floor = 0.97 * this.floor + 0.03 * Math.min(level, 4 * this.floor);
    if (loud && !he && level > 2 * least) this.near = this.near ? 0.98 * this.near + 0.02 * level : level;
    if (he && !this.he && !loud) this.loud = this.voice = 0; // he begins to speak and it is quiet: what is left of the question before is no voice in his sentence
    this.he = he;
    this.begins = loud && !this.loud;
    this.loud = loud ? this.loud + 1 : Math.max(0, this.loud - 1);
    if (loud) {
      this.peak = Math.max(this.peak, level);
      if (loudness(w, PIECE) > NOT_LOW * level && pitched(w) > PITCH) this.voice++;
    } else if (!this.loud) this.voice = 0;
    if (!he) {
      if (!this.loud) this.said = "";
      if (this.loud >= ATTENTIVE && !this.said) return (this.said = "attentive");
      return "";
    }
    if (this.said === "soft" || this.said === "silent") {
      this.since++;
      if (!this.loud) this.gone ||= this.since;
      else if (this.loud > 1) this.gone = 0;
    }
    if (this.said !== "soft" && this.said !== "silent" && this.loud >= SOFT) {
      this.since = this.gone = 0;
      return (this.said = "soft");
    }
    if (this.said === "soft" && this.voice >= VOICE && this.loud >= VOICE) return (this.said = "silent");
    return "";
  }

  /** The service says that it was nobody. Gone as soon as he was softer, and soft: it was he himself. */
  nobody() {
    if (this.gone && this.gone <= ECHO_GONE && this.peak < (this.near ? this.near / 2 : ECHO_MOST)) this.echo = Math.max(this.echo, this.peak);
    this.again();
  }

  /** The student's turn has begun, or the sound is over: the next one is judged anew. */
  again() {
    Object.assign(this, { said: "", loud: 0, voice: 0, since: 0, gone: 0, peak: 0 });
  }
}
