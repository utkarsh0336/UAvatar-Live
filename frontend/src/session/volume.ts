/**
 * How loud he is, one place for each answer: softer at once when somebody speaks over him, back when it was nothing, and silent without a click when he is interrupted. All of it stands on the
 * clock of the sound, so a page that is busy cannot be late with it. Only used when the server offers "stop"; otherwise his sound goes straight to the loudspeaker as before.
 */
export const SOFT = 0.2;          // -14 dB
const DOWN_S = 0.012, UP_S = 0.04, GONE_S = 0.008; // time constants: after three of them 95 % is done
/** If the server says nothing for so long it was nothing. */
export const WAITS_S = 0.9;
/** After this the sources may be stopped: what is left is below -48 dB. */
export const SILENT_S = 0.045;

type Param = Pick<AudioParam, "setTargetAtTime" | "cancelScheduledValues">;

export class Volume {
  private readonly make: () => { node: AudioNode; gain: Param };
  private readonly now: () => number;
  private turns = new Map<number, { node: AudioNode; gain: Param; softAt: number | null }>();

  constructor(make: () => { node: AudioNode; gain: Param }, now: () => number) {
    this.make = make;
    this.now = now;
  }

  /** Where the sound of this answer goes in. */
  of(turn: number): AudioNode {
    let t = this.turns.get(turn);
    if (!t) this.turns.set(turn, (t = { ...this.make(), softAt: null }));
    return t.node;
  }
  soft(turn: number): void {
    const t = this.turns.get(turn), now = this.now();
    if (!t) return;
    t.gain.cancelScheduledValues(now);
    t.gain.setTargetAtTime(SOFT, now, DOWN_S);
    t.gain.setTargetAtTime(1, now + WAITS_S, UP_S);
    t.softAt = now;
  }
  /** True: he was softer. */
  loud(turn: number): boolean {
    const t = this.turns.get(turn), now = this.now();
    if (!t || t.softAt === null) return false;
    t.softAt = null;
    t.gain.cancelScheduledValues(now);
    t.gain.setTargetAtTime(1, now, UP_S);
    return true;
  }
  /** Silent, and not for good: his sound waits (voiceSession.ts, hush). -> the moment at which nothing of it is heard any more. */
  hush(turn: number): number {
    const t = this.turns.get(turn), now = this.now();
    if (!t) return now;
    t.gain.cancelScheduledValues(now);
    t.gain.setTargetAtTime(0, now, GONE_S);
    t.softAt = Infinity; // no end by itself
    return now + SILENT_S;
  }
  /** He goes on after `hush`, from `at` on: a short fade, and no word is lost in it. */
  back(turn: number, at: number): void {
    const t = this.turns.get(turn);
    if (!t) return;
    t.softAt = null;
    t.gain.cancelScheduledValues(this.now());
    t.gain.setTargetAtTime(1, at, GONE_S);
  }
  /** He is softer, and nobody has said yet what it was. Once true it is over. */
  waited(turn: number): boolean {
    const t = this.turns.get(turn);
    if (!t || t.softAt === null || this.now() < t.softAt + WAITS_S) return false;
    t.softAt = null;
    return true;
  }
  isSoft(turn: number | null): boolean {
    return turn !== null && (this.turns.get(turn)?.softAt ?? null) !== null;
  }
  /** -> the moment (audio clock) at which nothing of it is heard any more. */
  silence(turn: number): number {
    const t = this.turns.get(turn), now = this.now();
    if (!t) return now;
    t.gain.cancelScheduledValues(now);
    t.gain.setTargetAtTime(0, now, GONE_S);
    this.turns.delete(turn);
    setTimeout(() => t.node.disconnect(), 1000);
    return now + SILENT_S;
  }
  /** It was said to its end. */
  done(turn: number): void {
    const t = this.turns.get(turn);
    this.turns.delete(turn);
    if (t) setTimeout(() => t.node.disconnect(), 1000);
  }
}
