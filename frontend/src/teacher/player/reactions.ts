/**
 * His small reactions while he listens and speaks (trainer/live/reactions.py, docs/REACTIONS.md), only with TRAINER_REACTIONS=1 in the service. Here is only when: the time of arrival
 * does not count. What he shows while a student speaks runs on the student's sound, what he shows while he speaks on the sound of his answer that is really heard. Too early waits, too
 * late is dropped, and a turn that is over takes everything of it along: after a pause nothing is shown again.
 * What a message may hold is read in one place for all pages: src/session/reactions.ts.
 */
import { readReaction, type ReactionMessage } from "../../session/reactions.ts";

/** With what this avatar has for it: an expression, and a movement of the body or "". */
export interface Reaction extends ReactionMessage {
  answer: string;
  expression: string;
  movement: string;
}

/** 16 kHz: what the microphone sends (microphone.ts). */
const RATE = 16000;
const text = (x: unknown) => (typeof x === "string" && /^[\w-]{1,40}$/.test(x) ? x : "");

export class Reactions {
  /** The talk that the page has open now. Messages of another one are dropped. */
  session = "";
  private waits: Reaction[] = [];
  private known = new Set<string>();
  private newest = -1;
  private spoken = -1; // the newest turn in which he has thought or spoken
  private over = -1; // turns up to this one are over
  private sent = 0;

  /** A talk was opened. The service counts the student's sound from here on, too. */
  begin(session: string) {
    Object.assign(this, { session, waits: [], known: new Set(), newest: -1, spoken: -1, over: -1, sent: 0 });
  }

  /** So many samples of the student went over the line. */
  hears(samples: number) {
    this.sent += samples;
  }

  take(raw: unknown) {
    const m = readReaction(raw);
    if (!m || !this.session || m.session_id !== this.session || m.turn_id <= this.over || m.turn_id < this.newest) return;
    const name = `${m.turn_id} ${m.clause_id} ${m.phase} ${m.reaction} ${m.line ?? ""} ${m.rev ?? ""}`, more = raw as Record<string, unknown>;
    if (this.known.has(name)) return;
    this.known.add(name);
    if (m.turn_id > this.newest) { // a newer turn ends what still waits of an older one
      this.newest = m.turn_id;
      this.waits = [];
    }
    if (m.line) this.waits = this.waits.filter((w) => !w.line || w.line === m.line); // and a newer line of the student what waits of the one before
    if (m.phase !== "listening") this.spoken = m.turn_id;
    this.waits.push({ ...m, answer: text(more.answer), expression: text(more.expression), movement: text(more.movement) });
    this.waits.sort((a, b) => a.offset_samples / a.sample_rate - b.offset_samples / b.sample_rate);
  }

  /**
   * What begins now, the newest one. `heard`: the answer that sounds, and its seconds that were heard so far; null: he is silent.
   */
  look(heard: { answer: string; seconds: number } | null): Reaction | null {
    let now: Reaction | null = null;
    this.waits = this.waits.filter((m) => {
      if (m.clock === "output" && heard?.answer !== m.answer) return true; // this answer does not sound yet; a newer turn or its end takes it away
      const late = (m.clock === "input" ? this.sent / RATE : heard!.seconds) - m.offset_samples / m.sample_rate;
      if (late < 0) return true;
      if (late <= m.expires_ms / 1000) now = m;
      return false;
    });
    return now;
  }

  /** The ear has corrected itself: what waits for the words of this line from this clause on is not shown any more. Another talk: false. */
  off(session: string, line: number, from: number): boolean {
    if (!this.session || session !== this.session) return false;
    this.waits = this.waits.filter((m) => m.line !== line || m.clause_id < from);
    return true;
  }

  /** He was interrupted: nothing more of what he wanted to say. What he shows to the student who speaks now goes on. */
  hush() {
    this.over = Math.max(this.over, this.spoken);
    this.waits = this.waits.filter((m) => m.turn_id > this.over && m.phase === "listening");
  }

  /** Stopped by a button, by the human teacher or by a broken line: everything is gone, also what comes late. */
  stop() {
    this.over = this.newest;
    this.waits = [];
  }
}
