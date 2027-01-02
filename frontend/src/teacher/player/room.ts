/**
 * What keeps his voice from coming out of nothing, the same as in trainer/live/sound.py: the tone of a quiet room under the whole talk, also in his pauses,
 * and a soft end when a student interrupts him, instead of a cut inside a word.
 */
/** 40 dB below his voice. */
const LOUD = 10 ** (-58 / 20), SECONDS = 8;
/** Milliseconds in which he falls silent: 0.1 s until a voice is heard (calling.ts) and this are less than a quarter of a second. */
export const FADE = 80;

/** Noise with little above 400 Hz. Its end runs into its beginning, so that nobody hears where it starts again. */
export function roomTone(seconds: number, rate: number, random: () => number = Math.random): Float32Array<ArrayBuffer> {
  const n = Math.round(seconds * rate), over = Math.round(rate / 5), raw = new Float32Array(n + over), a = 1 - Math.exp((-2 * Math.PI * 400) / rate), b = 1 - Math.exp((-2 * Math.PI * 40) / rate);
  let one = 0, two = 0, deep = 0;
  for (let i = -rate; i < n + over; i++) { // the first second only lets the filters settle
    one += a * (random() * 2 - 1 - one);
    two += a * (one - two);
    deep += b * (two - deep);
    if (i >= 0) raw[i] = two - deep;
  }
  const tone = raw.slice(0, n);
  for (let i = 0; i < over; i++) {
    const t = (i / over) * (Math.PI / 2);
    tone[i] = raw[i] * Math.sin(t) + raw[n + i] * Math.cos(t);
  }
  let sum = 0;
  for (const x of tone) sum += x * x;
  const by = LOUD / Math.sqrt(sum / n);
  return tone.map((x) => x * by);
}

/** The tone runs while a talk is open. A browser without Web Audio, or one that refuses it, has a talk without it. */
export class Room {
  private sound: { context: AudioContext; gain: GainNode } | null = null;

  start() {
    if (this.sound || typeof AudioContext === "undefined") return;
    try {
      const context = new AudioContext(), gain = context.createGain(), source = context.createBufferSource(), tone = roomTone(SECONDS, context.sampleRate);
      source.buffer = context.createBuffer(1, tone.length, context.sampleRate);
      source.buffer.copyToChannel(tone, 0);
      source.loop = true;
      source.connect(gain).connect(context.destination);
      gain.gain.setValueAtTime(0, context.currentTime);
      gain.gain.linearRampToValueAtTime(1, context.currentTime + 0.5);
      source.start();
      void context.resume().catch(() => undefined);
      this.sound = { context, gain };
    } catch {
      this.sound = null;
    }
  }

  /** `after`: seconds in which his goodbye may still sound. */
  stop(after = 0) {
    const s = this.sound;
    if (!s) return;
    this.sound = null;
    const at = s.context.currentTime + after;
    s.gain.gain.cancelScheduledValues(at);
    s.gain.gain.setValueAtTime(1, at);
    s.gain.gain.linearRampToValueAtTime(0, at + 0.5);
    setTimeout(() => void s.context.close().catch(() => undefined), (after + 0.6) * 1000);
  }
}

/** Softly to nothing, then `over`. Where the volume cannot be set (a telephone of Apple) he is silent after the same time. */
export function fadeOut(voice: { volume: number }, over: () => void, clock: () => number = () => performance.now()) {
  const began = clock(), from = voice.volume; // he may be softer already, because somebody began to speak
  const step = () => {
    const left = 1 - (clock() - began) / FADE;
    if (left <= 0) return over();
    voice.volume = from * Math.sin((left * Math.PI) / 2) ** 2;
    setTimeout(step, 8);
  };
  step();
}

/** Softer or louder in so many milliseconds, without a click. What is asked last counts. */
export class Loudness {
  private timer = 0;
  private readonly voice: { volume: number };
  constructor(voice: { volume: number }) {
    this.voice = voice;
  }

  to(volume: number, ms: number, then: () => void = () => undefined) {
    clearTimeout(this.timer);
    const from = this.voice.volume, began = performance.now();
    const step = () => {
      const k = ms ? Math.min(1, (performance.now() - began) / ms) : 1;
      this.voice.volume = from + (volume - from) * k;
      if (k >= 1) return then();
      this.timer = setTimeout(step, 8) as unknown as number;
    };
    step();
  }
}
/** What is left of his voice when somebody may be speaking; and the milliseconds to there, to silence, and back. */
export const SOFTER = 0.25, SOFT_IN = 30, SILENT_IN = 25, BACK_IN = 80;
