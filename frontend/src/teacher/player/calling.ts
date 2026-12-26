/**
 * The talk as on a video call (trainer/live/call.py): the microphone stays open, and the service hears by itself when a student begins and has finished.
 * The page only does what has to be fast: when a voice begins while he speaks, it makes him silent at once (within a quarter of a second), and stops the
 * lesson. Everything else, the end of a turn, the small sign, the answer and the way back, comes from the service. In a class the button "Ask" stays
 * (PDF 5.3): this is for one person in front of one screen. Nothing is stored; the sound goes only to the service of this lesson.
 */
import type { Asking } from "./asking.ts";
import type { Live } from "./live.ts";
import { Microphone } from "./microphone.ts";

/** The same numbers as in trainer/live/turns.py: 20 ms pieces, a voice after 0.1 s, louder than the room. */
const BEGIN = 5, FLOOR = 0.003, ABOVE = 3.2, LEAST = 0.008;
/** While he speaks, what is left of his own voice in the microphone is no student: a student has to be so much louder. */
const WHILE_HE_SPEAKS = 1.6;
/** The service did not hear a student within this time: it was a noise, the lesson goes on. */
const NO_STUDENT = 900;

export type CallFromPage = { type: "call"; what: "open" | "close" | "stopped" | "typed"; lesson?: boolean; greet?: boolean; playing?: boolean; text?: string };
export type CallNews = { type: "call"; now: "open" | "listening" | "thinking" | "speaking" | "waiting" | "ended"; hush?: boolean; heard?: string; lesson?: "" | "here" | "again" | "next"; practice?: string };

export class Calling {
  open = false;
  /** What the service says that it does: for the sign that he listens (PDF 5.3). */
  now: CallNews["now"] | "" = "";
  heard = "";
  practice = "";
  problem = "";
  /** How loud the microphone is now, 0 to 1, for the light. */
  level = 0;
  private microphone: Microphone | null = null;
  private floor = FLOOR;
  private voice = 0;
  private waiting = 0;

  constructor(private line: () => Live | null, private asking: Asking, private speaks: () => boolean, private playing: () => boolean, private changed: () => void) {}

  async start() {
    if (this.open || this.microphone) return;
    const live = this.line();
    if (!live?.open) return void (this.problem = "The line to the service is down. Try again in a moment.");
    const m = (this.microphone = new Microphone());
    this.problem = "";
    try {
      if (!(await m.open((piece) => this.piece(piece)))) return;
    } catch {
      this.microphone = null;
      this.problem = "The microphone is not free or not allowed. Use the button “Hold to ask”, or type.";
      return this.changed();
    }
    if (this.microphone !== m) return;
    this.open = true;
    this.now = "open";
    live.send({ type: "call", what: "open", lesson: true, greet: false });
    this.changed();
  }

  stop() {
    if (!this.microphone && !this.open) return;
    void this.microphone?.close();
    this.microphone = null;
    clearTimeout(this.waiting);
    if (this.open) this.line()?.send({ type: "call", what: "close" });
    Object.assign(this, { open: false, now: "", heard: "", level: 0 });
    this.changed();
  }

  /** 20 ms of the microphone: to the service, and here only the beginning of a voice. */
  private piece(piece: ArrayBuffer) {
    this.line()?.sound(piece);
    const s = new Int16Array(piece);
    let sum = 0;
    for (const x of s) sum += (x / 32768) ** 2;
    const level = Math.sqrt(sum / Math.max(1, s.length)), he = this.speaks();
    const voice = level > Math.max(ABOVE * this.floor, LEAST) * (he ? WHILE_HE_SPEAKS : 1);
    if (!voice) this.floor = 0.97 * this.floor + 0.03 * Math.min(level, 4 * this.floor);
    this.voice = voice ? this.voice + 1 : 0;
    this.level = Math.min(1, level * 12);
    if (this.voice === BEGIN && (he || this.playing())) this.begins();
  }

  /** A voice began while he spoke or the lesson ran: silent now. If the service does not hear a student, it goes on. */
  private begins() {
    const playing = this.playing();
    if (this.asking.interrupt()) this.line()?.send({ type: "call", what: "stopped", playing });
    clearTimeout(this.waiting);
    this.waiting = window.setTimeout(() => {
      if (this.now !== "listening" && this.now !== "thinking") this.asking.finish(true);
    }, NO_STUDENT);
    this.changed();
  }

  /** A message of the service about the call. */
  take(m: CallNews) {
    this.now = m.now;
    if (m.practice !== undefined && m.now === "open") this.practice = m.practice;
    if (m.heard) this.heard = m.heard;
    if (m.now === "listening") {
      clearTimeout(this.waiting);
      const playing = this.playing();
      if (this.asking.interrupt()) this.line()?.send({ type: "call", what: "stopped", playing });
      if (m.hush) this.asking.hush();
    }
    if (m.lesson) this.asking.how = m.lesson;
    if (m.now === "ended") this.stop();
    this.changed();
  }
}
