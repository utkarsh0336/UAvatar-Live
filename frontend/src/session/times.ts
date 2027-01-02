/**
 * When something was really heard and seen (docs/STRICT_INTERACTION.md, L11), all on one clock, performance.now(). Three clocks are brought together: the samples of the microphone, which are
 * counted; the sound that is played, which comes out of the loudspeaker later than it is written; and the screen, where a picture is there only after it was drawn. It runs only when the
 * server keeps its log of measurements, and it knows numbers, never words.
 */
const PER_MS = 16; // samples of the microphone
const KEPT = 150;  // pieces, 3 s: the one that was quickest on its way says when the microphone really began
export const LATE_MS = 60; // the next picture is late after that
const PAUSE_MS = 500;      // a longer gap is no late picture: nothing was drawn on purpose, or the page was hidden

export interface Measured {
  type: "measured";
  line: number | null;
  turn_id: number | null;
  onset_ms: number | null;     // the first loud sample
  attentive_ms: number | null; // the first picture on the screen that shows it
  reactions: { clause_id: number; rev: number | null; reaction: string; due_ms: number; drawn_ms: number | null }[];
  over_ms: number | null;      // the first loud sample of a voice over his
  soft_ms: number | null;      // from here on he is heard more softly
  last_sound_ms: number | null;
  last_lips_ms: number | null;
  out_ms: number | null;       // so much later than written the sound is heard
  pictures: { n: number; a_second: number; late: number; p50_ms: number; p95_ms: number } | null;
}

export function share(list: number[], p: number): number {
  const s = [...list].sort((a, b) => a - b);
  return s.length ? s[Math.min(s.length - 1, Math.max(0, Math.ceil(p * s.length) - 1))] : NaN;
}

interface Sound { currentTime: number; outputLatency?: number; baseLatency?: number; getOutputTimestamp?: () => { contextTime?: number; performanceTime?: number } }

export class Times {
  private readonly now: () => number;
  private readonly next: (then: () => void) => void;
  private readonly send: (m: Measured) => void;
  private starts: number[] = [];
  private record: Measured | null = null;
  private touched = 0;
  private gaps: number[] = [];
  private last = 0;
  private current: number | null = null;
  private due = new Map<string, Measured["reactions"][number]>();

  constructor(send: (m: Measured) => void, now: () => number = () => performance.now(), next: (then: () => void) => void = (then) => void requestAnimationFrame(() => then())) {
    this.send = send;
    this.now = now;
    this.next = next;
  }

  /** So many samples of the microphone have come, counted from the start of the call. */
  mic(samples: number): void {
    this.starts.push(this.now() - samples / PER_MS);
    if (this.starts.length > KEPT) this.starts.shift();
    if (this.record && this.now() - this.touched > 4000) this.flush();
  }
  /** It was muted: meanwhile nothing was counted. */
  muted(): void {
    this.starts = [];
  }
  /** When was this sample spoken into the microphone? */
  spoken(sample: number): number {
    return Math.min(...this.starts) + sample / PER_MS;
  }
  /** When is this moment of the audio clock heard? */
  heard(at: number, ctx: Sound): number {
    const t = ctx.getOutputTimestamp?.();
    return t?.contextTime && t.performanceTime ? t.performanceTime + (at - t.contextTime) * 1000 : this.now() + (at - ctx.currentTime + (ctx.outputLatency || ctx.baseLatency || 0)) * 1000;
  }

  private of(): Measured {
    this.touched = this.now();
    return (this.record ??= { type: "measured", line: this.current, turn_id: null, onset_ms: null, attentive_ms: null, reactions: [], over_ms: null, soft_ms: null, last_sound_ms: null, last_lips_ms: null, out_ms: null, pictures: null });
  }
  /** The first loud sample after silence; over his voice: `soft` is when he is heard more softly. */
  onset(sample: number, soft?: number): void {
    const old = this.record;
    if (old && soft === undefined) {
      if (old.over_ms !== null && this.now() - this.touched < 1500) return; // the same voice that has just stopped him
      if (old.onset_ms !== null || old.over_ms !== null) this.flush();
    }
    const r = this.of(), at = this.spoken(sample);
    if (soft === undefined) r.onset_ms = at;
    else if (r.over_ms === null || at - r.over_ms > 3000) r.over_ms = at, r.soft_ms = soft;
  }
  /** It was no voice. */
  nothing(): void {
    if (this.record && this.record.line === null && !this.record.reactions.length && this.record.last_sound_ms === null) this.record = null;
  }
  line(n: number): void {
    const old = this.record;
    if (old && old.line !== null && old.line !== n && (old.reactions.length || this.now() - this.touched > 1500)) this.flush();
    this.current = n;
    this.of().line = n;
  }
  reaction(m: { line?: number; turn_id: number; clause_id: number; rev?: number; reaction: string; offset_samples: number }): void {
    const r = { clause_id: m.clause_id, rev: m.rev ?? null, reaction: m.reaction, due_ms: this.spoken(m.offset_samples), drawn_ms: null };
    this.of().reactions.push(r);
    this.due.set(`${m.line ?? m.turn_id}/${m.clause_id}/${m.reaction}`, r);
  }
  /** A face drew this for the first time. It is on the screen when the next picture is begun. */
  seen(what: string): void {
    const r = this.record;
    this.next(() => {
      const at = this.now(), one = this.due.get(what);
      if (what === "attentive" && r) r.attentive_ms ??= at;
      else if (one) one.drawn_ms ??= at, this.due.delete(what);
    });
  }
  stopped(turn: number, lastSound: number, out: number): void {
    const r = this.of();
    r.turn_id = turn;
    r.last_sound_ms = lastSound;
    r.out_ms = out;
  }
  /** The first picture after the last one of his lips is drawn. */
  lipsGone(): void {
    const r = this.record;
    if (r) this.next(() => (r.last_lips_ms ??= this.now()));
  }
  /** A face drew a picture. */
  picture(): void {
    const now = this.now(), gap = now - this.last;
    this.last = now;
    if (gap < PAUSE_MS) this.gaps.push(gap);
    if (this.gaps.length > 3000) this.gaps.shift();
  }

  flush(): void {
    const r = this.record, g = this.gaps;
    this.record = null;
    this.gaps = [];
    this.due.clear();
    if (!r || (r.onset_ms === null && r.over_ms === null && r.last_sound_ms === null)) return;
    const all = g.reduce((a, b) => a + b, 0);
    r.pictures = g.length < 10 ? null : { n: g.length, a_second: round((1000 * g.length) / all), late: g.filter((x) => x > LATE_MS).length, p50_ms: round(share(g, 0.5)), p95_ms: round(share(g, 0.95)) };
    for (const k of ["onset_ms", "attentive_ms", "over_ms", "soft_ms", "last_sound_ms", "last_lips_ms", "out_ms"] as const) if (r[k] !== null) r[k] = round(r[k]!);
    for (const x of r.reactions) x.due_ms = round(x.due_ms), x.drawn_ms = x.drawn_ms === null ? null : round(x.drawn_ms);
    this.send(r);
  }
}
const round = (x: number) => Math.round(x * 10) / 10;
