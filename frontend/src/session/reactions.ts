/**
 * Reactions that the server chose from what was said (backend/uav_backend/reactions.py, docs/REACTIONS.md): what a message may hold, and when each one is due.
 * The time at which a message arrives says nothing: a reaction to the caller belongs to a moment of his own sound, one of an answer to a moment of the sound that is really heard.
 */
export const REACTIONS = ["nod", "double_nod", "slow_lids", "brow_raise", "warm_smile", "soft_concern", "brief_surprise", "head_tilt", "still", "firm", "focused"] as const;
export const EMOTIONS = ["neutral", "glad", "serious", "surprised", "curious"] as const;
export const PHASES = ["listening", "thinking", "speaking"] as const;
export const SOURCES = ["words", "pause", "opt_in_sign", "lesson", "answer_text"] as const;
/** Least, most, and what it is when there is no number; null: then the message is of no use. */
export const BOUNDS = {
  intensity: [0, 1, 0.4], confidence: [0, 1, 0.5], attack_ms: [60, 1500, 200], hold_ms: [0, 8000, 300], release_ms: [80, 3000, 400], expires_ms: [100, 5000, 1200],
  offset_samples: [0, 2 ** 31 - 1, null], sample_rate: [8000, 48000, null],
} as const;

export interface ReactionMessage {
  v: 1;
  session_id: string;
  turn_id: number;
  clause_id: number;
  phase: (typeof PHASES)[number];
  reaction: (typeof REACTIONS)[number];
  /** The avatar's own manner. Never what the caller feels. */
  emotion: (typeof EMOTIONS)[number];
  intensity: number;
  attack_ms: number;
  hold_ms: number;
  release_ms: number;
  clock: "input" | "output";
  offset_samples: number;
  sample_rate: number;
  expires_ms: number;
  confidence: number;
  source: (typeof SOURCES)[number];
  /** While the caller still speaks (docs/STRICT_INTERACTION.md): the number of his line, the number of the guess, and up to which sample the words are sure. */
  line?: number;
  rev?: number;
  stable?: number;
}

const oneOf = <T extends string>(list: readonly T[], x: unknown, other: T): T => (list.includes(x as T) ? (x as T) : other);
const whole = (n: unknown): n is number => typeof n === "number" && Number.isInteger(n) && n >= 0 && n < 2 ** 31;

/** One message in its right form. null: of no use, because nobody could tell when it is meant or for what. */
export function readReaction(raw: unknown): ReactionMessage | null {
  if (typeof raw !== "object" || raw === null) return null;
  const m = raw as Record<string, unknown>, id = m.session_id, clock = m.clock;
  if (m.v !== 1 || typeof id !== "string" || !id || id.length > 64 || !whole(m.turn_id) || !whole(m.clause_id) || (clock !== "input" && clock !== "output")) return null;
  const phase = oneOf(PHASES, m.phase, clock === "output" ? "speaking" : "listening");
  if ((phase === "speaking") !== (clock === "output")) return null;
  const { line, rev, stable } = m;
  if (line !== undefined && (!whole(line) || line < 1 || clock !== "input" || (rev !== undefined && !whole(rev)))) return null;
  const n = {} as Record<keyof typeof BOUNDS, number>;
  for (const [name, [least, most, without]] of Object.entries(BOUNDS) as [keyof typeof BOUNDS, readonly [number, number, number | null]][]) {
    const given = m[name], x = typeof given === "number" && Number.isFinite(given) ? given : without;
    if (x === null) return null;
    const held = Math.min(most, Math.max(least, x));
    n[name] = name === "intensity" || name === "confidence" ? held : Math.floor(held + 0.5);
  }
  return {
    v: 1, session_id: id, turn_id: m.turn_id, clause_id: m.clause_id, phase, reaction: oneOf(REACTIONS, m.reaction, "still"), emotion: oneOf(EMOTIONS, m.emotion, "neutral"),
    intensity: n.intensity, attack_ms: n.attack_ms, hold_ms: n.hold_ms, release_ms: n.release_ms, clock, offset_samples: n.offset_samples, sample_rate: n.sample_rate,
    expires_ms: n.expires_ms, confidence: n.confidence, source: oneOf(SOURCES, m.source, "words"),
    ...(whole(line) && { line, ...(whole(rev) && { rev }), ...(whole(stable) && { stable }) }),
  };
}

const KEPT = 200; // names of reactions that were here already
const FRAME_S = 0.04; // between two pieces of the microphone its clock runs on, but no further than this

/**
 * Of one call. All times here are seconds of the page's audio clock. `show` is called once for each reaction, at its moment; too late, twice, cancelled, of another call: never.
 */
export class Reactions {
  private waits: { m: ReactionMessage; until: number }[] = [];
  private known: string[] = [];
  private cutTurns = new Set<number>();
  private newest = -1;
  // Of the line that is going on. It hangs on its own number and not on that of the next answer: a prepared answer is often thrown away because the caller only goes on.
  private line = 0;
  private gone = 0; // up to this line nothing is shown any more
  private rev = 0;
  private sent: number; // samples of the caller that went over the line
  private sentAt = -Infinity;
  private played = new Map<number, { from: number; at: number; n: number }[]>(); // of an answer: which samples sound when
  private timer: ReturnType<typeof setInterval> | null = null;
  readonly session: string;
  private readonly now: () => number;
  private readonly late: () => number;
  private readonly show: (m: ReactionMessage) => void;

  /** `late`: seconds from the loudspeaker's clock until it is heard. `sent`: samples of the caller that went over the line before this was made. */
  constructor(session: string, now: () => number, show: (m: ReactionMessage) => void, late: () => number = () => 0, sent = 0) {
    this.sent = sent;
    this.session = session;
    this.now = now;
    this.show = show;
    this.late = late;
  }

  /** The number of the caller's line that is going on, 0 before the first. */
  get lineNow(): number {
    return this.line;
  }
  get waiting(): number {
    return this.waits.length;
  }

  take(raw: unknown): void {
    const m = readReaction(raw);
    if (!m || m.session_id !== this.session) return;
    if (m.line !== undefined) {
      if (m.line <= this.gone || m.line < this.line) return;
      if (m.line > this.line) this.begins(m.line);
      if ((m.rev ?? this.rev) < this.rev) return;
      this.rev = m.rev ?? this.rev;
    } else if (this.cutTurns.has(m.turn_id) || m.turn_id < this.newest) return;
    const name = `${m.line === undefined ? m.turn_id : `line ${m.line}`}/${m.clause_id}/${m.phase}/${m.reaction}`;
    if (this.known.includes(name)) return;
    this.known = [...this.known.slice(1 - KEPT), name];
    if (m.line === undefined && m.turn_id > this.newest) {
      this.newest = m.turn_id;
      this.waits = this.waits.filter((w) => w.m.line !== undefined || w.m.turn_id >= m.turn_id);
    }
    // His clock stands still while he is muted. What belongs to his next words then would come much too late.
    const ahead = m.clock === "input" ? Math.max(0, m.offset_samples / m.sample_rate - this.heardS()) : Infinity;
    this.waits.push({ m, until: this.now() + ahead + m.expires_ms / 1000 });
    this.waits.sort((a, b) => a.m.offset_samples / a.m.sample_rate - b.m.offset_samples / b.m.sample_rate);
    this.look();
  }

  /** The caller begins a new line: what waits of the one before is too late now. */
  begins(line: number): void {
    if (line <= this.line) return;
    this.line = line;
    this.rev = 0;
    this.drop((m) => m.line !== undefined && m.line < line);
  }
  /** The words were corrected: from this clause of the line on nothing of it is shown. */
  off(line: number, from: number): void {
    this.drop((m) => m.line === line && m.clause_id >= from);
    this.known = this.known.filter((name) => !(name.startsWith(`line ${line}/`) && Number(name.split("/")[1]) >= from)); // a better guess may bring the same again
  }
  /** Mute, an interruption, his answer, the end: this line and those before it are over. */
  over(): void {
    this.gone = this.line;
    this.drop((m) => m.line !== undefined);
  }
  private drop(which: (m: ReactionMessage) => boolean): void {
    this.waits = this.waits.filter((w) => !which(w.m));
    if (!this.waits.length) this.rest();
  }

  /** So many samples of the caller were sent. */
  hears(samples: number): void {
    this.sent += samples;
    this.sentAt = this.now();
    if (this.waits.length) this.look();
  }
  private heardS(): number {
    return this.sent / 16000 + Math.max(0, Math.min(FRAME_S, this.now() - this.sentAt));
  }

  /** This much of an answer will sound from `at` on. */
  plays(turn: number, at: number, samples: number): void {
    const parts = this.played.get(turn) ?? [], last = parts.at(-1);
    parts.push({ from: last ? last.from + last.n : 0, at, n: samples });
    this.played.set(turn, parts);
    if (this.waits.length) this.look();
  }
  /** From then on it does not sound after all. */
  silent(turn: number, at: number): void {
    this.played.set(turn, (this.played.get(turn) ?? []).filter((p) => p.at < at));
  }

  /** From then on he is silent for a moment, in the middle of a piece. */
  halts(turn: number, at: number): void {
    this.silent(turn, at);
    const last = this.played.get(turn)?.at(-1);
    if (last) last.n = Math.min(last.n, Math.round((at - last.at) * 24000));
  }

  /** When is it due? null: that is not known yet, because this part of the answer does not sound yet. */
  private due(m: ReactionMessage): number | null {
    const s = m.offset_samples / m.sample_rate;
    if (m.clock === "input") return this.now() + s - this.heardS();
    const n = s * 24000, part = this.played.get(m.turn_id)?.find((p) => n >= p.from && n < p.from + p.n);
    return part ? part.at + (n - part.from) / 24000 + this.late() : null;
  }

  /** Every few hundredths of a second while something waits, and with every message. */
  look(): void {
    const now = this.now(), ready: ReactionMessage[] = [];
    this.waits = this.waits.filter((w) => {
      const due = this.due(w.m);
      if (now > w.until || (due !== null && now > due + w.m.expires_ms / 1000)) return false;
      if (due === null || now < due) return true;
      ready.push(w.m);
      return false;
    });
    if (this.waits.length) this.timer ??= setInterval(() => this.look(), 25);
    else this.rest();
    ready.forEach(this.show);
  }

  /** Everything of this turn is gone, also what comes later. */
  cut(turn: number): void {
    this.cutTurns.add(turn);
    this.ended(turn);
  }
  /** The answer was heard to its end. */
  ended(turn: number): void {
    this.played.delete(turn);
    this.waits = this.waits.filter((w) => w.m.turn_id !== turn || w.m.line !== undefined || (w.m.clock === "input" && !this.cutTurns.has(turn)));
    if (!this.waits.length) this.rest();
  }

  close(): void {
    this.waits = [];
    this.played.clear();
    this.rest();
  }
  private rest(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }
}
