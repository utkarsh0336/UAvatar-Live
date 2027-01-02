/**
 * The talk as on a video call (trainer/live/call.py): the microphone stays open, and the service hears by itself when a student begins and has finished.
 * The page only does what has to be fast: when a voice begins while he speaks, it makes him silent at once (within a quarter of a second), and stops the
 * lesson. Everything else, the end of a turn, the small sign, the answer and the way back, comes from the service. In a class the button "Ask" stays
 * (PDF 5.3): this is for one person in front of one screen. Nothing is stored; the sound goes only to the service of this lesson.
 */
import type { Asking } from "./asking.ts";
import { Ear } from "./hearing.ts";
import type { Live } from "./live.ts";
import { Microphone } from "./microphone.ts";
import { Room } from "./room.ts";

/** The same numbers as in trainer/live/turns.py: 20 ms pieces, a voice after 0.1 s, louder than the room. */
const BEGIN = 5, FLOOR = 0.003, ABOVE = 3.2, LEAST = 0.008;
/** While he speaks, what is left of his own voice in the microphone is no student: a student has to be so much louder. */
const WHILE_HE_SPEAKS = 1.6;
/** The service did not hear a student within this time: it was a noise, the lesson goes on. */
const NO_STUDENT = 900;
/** With the part "stop": nothing came from the service so long after he was made softer, so he goes on. */
const ALONE = 2500;
/** He looked up because of a sound, and the service heard no student. */
const LOOKS = 1200;
/** What this page can do of docs/STRICT_INTERACTION.md; the other parts are only the service. */
const CAN = ["listen", "stop"];
/** Every second the page asks whether the service is there; not a word of it for 3 s: the line is lost, also when a proxy still holds the socket. */
const PING = 1000, GONE = 3000;

export type CallFromPage = { type: "call"; what: "open" | "close" | "stopped" | "typed" | "ping"; lesson?: boolean; greet?: boolean; playing?: boolean; text?: string; reactions?: 1; session?: string; interaction?: { v: 2; parts: string[] } }
  | { type: "soft"; turn_id: number; at: number; silent: boolean; playing: boolean };
/** Messages of trainer/live/interaction.py. */
export type Beside = { type: "interaction"; v: number; parts: string[] } | { type: "loud"; turn_id: number }
  | { type: "hearing"; session_id: string; line: number; state: "begins" | "goes_on" | "pause" | "ends" | "dropped"; at: number } | { type: "reaction_off"; session_id: string; line: number; from_clause: number };
export type CallNews = {
  type: "call"; now: "open" | "listening" | "heard" | "thinking" | "speaking" | "waiting" | "ended"; hush?: boolean; heard?: string; lesson?: "" | "here" | "again" | "next";
  practice?: string; pong?: boolean; voice?: "own" | "kokoro" | "windows" | "none" | ""; door?: "school" | "stand-in" | "local" | "";
};
/** What went wrong, for a plain message in the language of the page: the line to the service, or the microphone. */
export type CallProblem = "" | "line" | "microphone";

export class Calling {
  open = false;
  /** What the service says that it does: for the sign that he listens (PDF 5.3). */
  now: CallNews["now"] | "" = "";
  heard = "";
  /** What stands in on this device, for the label: his voice and ear, and where the answers come from. */
  voice: CallNews["voice"] = "";
  door: CallNews["door"] = "";
  problem: CallProblem = "";
  /** Between the click and the open microphone: the page shows at once that something happens. */
  starting = false;
  /** The service said goodbye: his last words may still sound, but no status says that he answers. */
  ending = false;
  private endingTimer = 0;
  /** How loud the microphone is now, 0 to 1, for the light. */
  level = 0;
  private microphone: Microphone | null = null;
  private room = new Room();
  private floor = FLOOR;
  private voiced = 0;
  private waiting = 0;
  private pinging = 0;
  private heardFrom = 0;
  /** The voice and the pen of the lesson, which Teacher.tsx holds. */
  lesson: { soft: () => void; stands: () => void; goesOn: () => void } | null = null;
  private ear = new Ear();
  private judged = false; // a sound in his sentence waits for the word of the service
  private samples = 0; // of the microphone since the talk was opened
  /** performance.now() of what happened last: for the measurements only. */
  times = { onset: 0, attentive: 0, soft: 0, silent: 0 };

  private readonly line: () => Live | null;
  private readonly asking: Asking;
  private readonly speaks: () => boolean;
  private readonly playing: () => boolean;
  private readonly changed: () => void;
  constructor(line: () => Live | null, asking: Asking, speaks: () => boolean, playing: () => boolean, changed: () => void) {
    this.line = line;
    this.asking = asking;
    this.speaks = speaks;
    this.playing = playing;
    this.changed = changed;
  }

  async start() {
    if (this.open || this.microphone) return;
    const live = this.line();
    Object.assign(this, { now: "", heard: "", problem: "", ending: false });
    clearTimeout(this.endingTimer);
    if (!live?.open) {
      this.problem = "line";
      return this.changed();
    }
    const m = (this.microphone = new Microphone());
    this.starting = true;
    this.changed();
    try {
      if (!(await m.open((piece) => this.piece(piece)))) return void Object.assign(this, { starting: false, microphone: null });
    } catch {
      Object.assign(this, { microphone: null, starting: false, problem: "microphone" });
      return this.changed();
    }
    this.starting = false;
    if (this.microphone !== m) return;
    if (!this.line()?.open) {
      this.microphone = null;
      void m.close();
      this.problem = "line";
      return this.changed();
    }
    this.open = true;
    this.room.start();
    this.now = "open";
    this.heardFrom = Date.now();
    this.pinging = window.setInterval(() => {
      if (Date.now() - this.heardFrom > GONE) return this.lost();
      this.line()?.send({ type: "call", what: "ping" });
    }, PING);
    // This page can show his small reactions (reactions.ts). A service that does not know them, or has them switched off, does not look at these two words.
    const session = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
    this.asking.reactions.begin(session);
    const parts = CAN.filter((x) => live.offer.includes(x));
    this.asking.opens(new Set(parts));
    this.asking.writes = live.offer.includes("languages");
    Object.assign(this, { ear: new Ear(), judged: false, samples: 0 });
    live.send({ type: "call", what: "open", lesson: true, greet: false, reactions: 1, session, ...(live.offer.length && { interaction: { v: 2 as const, parts } }) });
    this.changed();
  }

  /** `now`: what stays shown after the end, "ended" after a goodbye. */
  stop(now: "" | "ended" = "") {
    if (!this.microphone && !this.open) return;
    void this.microphone?.close();
    this.microphone = null;
    clearTimeout(this.waiting);
    clearInterval(this.pinging);
    if (this.open && this.line()?.open) this.line()?.send({ type: "call", what: "close" });
    this.room.stop(this.asking.active && now === "ended" ? 4 : 0);
    if (this.asking.active && now === "ended") { // his goodbye may still sound: let it end, then nothing of the talk is left
      this.ending = true;
      clearTimeout(this.endingTimer);
      this.endingTimer = window.setTimeout(() => {
        this.ending = false;
        if (!this.open && this.asking.active) this.asking.finish(false);
        this.changed();
      }, 4000);
    } else if (this.asking.active) this.asking.finish(false); // "End the talk": silent at once
    Object.assign(this, { open: false, starting: false, now, heard: "", level: 0 });
    this.changed();
  }

  /** The line to the service broke: no sign that he listens any more, a plain message instead, and the button to try again. The lesson stays where it is. */
  lost() {
    if (!this.microphone && !this.open) return;
    clearTimeout(this.waiting);
    clearInterval(this.pinging);
    this.room.stop();
    if (this.asking.active) this.asking.finish(false);
    void this.microphone?.close();
    this.microphone = null;
    Object.assign(this, { open: false, starting: false, now: "", heard: "", level: 0, problem: "line" });
    this.changed();
  }

  /** 20 ms of the microphone: to the service, and here only the beginning of a voice. */
  private piece(piece: ArrayBuffer) {
    this.line()?.sound(piece);
    const s = new Int16Array(piece);
    if (this.open) this.asking.reactions.hears(s.length);
    if (this.asking.parts.size) this.hears(s);
    if (this.asking.parts.has("stop")) return;
    let sum = 0;
    for (const x of s) sum += (x / 32768) ** 2;
    const level = Math.sqrt(sum / Math.max(1, s.length)), he = this.speaks();
    const voice = level > Math.max(ABOVE * this.floor, LEAST) * (he ? WHILE_HE_SPEAKS : 1);
    if (!voice) this.floor = 0.97 * this.floor + 0.03 * Math.min(level, 4 * this.floor);
    this.voiced = voice ? Math.min(BEGIN + 1, this.voiced + 1) : Math.max(0, this.voiced - 1); // the "k" in "okay" is a short silence in a word
    this.level = Math.min(1, level * 12);
    if (this.voiced === BEGIN && (he || this.playing())) this.begins();
  }

  /** With docs/STRICT_INTERACTION.md: he looks up at the first loud sound; while he speaks he is softer at once and silent as soon as it is a voice. What it was says the service. */
  private hears(s: Int16Array) {
    const parts = this.asking.parts, he = this.judged || this.speaks(), heard = this.ear.piece(s, he), now = performance.now();
    this.samples += s.length;
    if (this.ear.begins) this.times.onset = now - 20; // the piece holds the last 20 ms
    if (parts.has("stop")) this.level = Math.min(1, this.ear.level * 12);
    if (parts.has("listen") && (heard === "attentive" || (heard === "soft" && !this.judged)) && this.now !== "listening") {
      this.times.attentive = now;
      const looks = (this.asking.attentive = { id: "listening", since: now });
      setTimeout(() => this.asking.attentive === looks && this.now !== "listening" && (this.asking.attentive = null), LOOKS);
    }
    if (!parts.has("stop") || (heard !== "soft" && heard !== "silent") || !this.open) return;
    const playing = this.playing(), silent = heard === "silent";
    this.judged = true;
    this.times[heard] = now;
    if (silent) {
      this.asking.stand();
      if (playing) this.lesson?.stands();
    } else {
      this.asking.soften();
      if (playing) this.lesson?.soft();
      clearTimeout(this.waiting);
      this.waiting = setTimeout(() => this.nobody(), ALONE) as unknown as number;
    }
    this.line()?.send({ type: "soft", turn_id: this.asking.turn, at: this.samples, silent, playing: playing && !this.asking.active });
  }

  /** It was a chair, he himself or "mm-hmm". */
  private nobody() {
    if (!this.judged) return;
    this.judged = false;
    clearTimeout(this.waiting);
    this.ear.nobody();
    this.asking.attentive = null;
    this.asking.goOnSpeaking();
    this.lesson?.goesOn();
  }

  /**
   * Typed in the field below the picture while the talk is open. With several languages it is a line of the talk, as if it had been said: else it would be a question of its own, and that one is
   * answered in the language of the lesson. False: it is none of the talk, as before.
   */
  typed(text: string): boolean {
    if (!this.open || !this.asking.writes || !text.trim()) return false;
    const playing = this.playing() || this.asking.goesOnNext();
    if (this.asking.interrupt()) this.line()?.send({ type: "call", what: "stopped", playing }); // before the line itself: the service has to know that the lesson waits
    this.line()?.send({ type: "call", what: "typed", text: text.trim().slice(0, 500) });
    this.changed();
    return true;
  }

  /** A message of trainer/live/interaction.py. */
  beside(m: Beside) {
    if (!this.open) return;
    if (m.type === "loud") this.nobody();
    else if (m.type === "reaction_off") this.asking.takesBack(m.session_id, m.line, m.from_clause);
    else if (m.type === "hearing" && m.state === "dropped" && m.session_id === this.asking.reactions.session) {
      this.asking.takesBack(m.session_id, m.line, 0);
      this.asking.attentive = null;
    }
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

  /** Something came from the service, whatever it is. On a slow computer the answer to a ping waits behind the pictures of his face: the line is there all the same. */
  alive() {
    this.heardFrom = Date.now();
  }

  /** A message of the service about the call. */
  take(m: CallNews) {
    if (!this.open) return;
    if (m.pong) return;
    this.now = m.now;
    if (m.now === "open") Object.assign(this, { voice: m.voice ?? "", door: m.door ?? "" });
    if (m.heard) this.heard = m.heard;
    if (m.now !== "listening" && m.now !== "open") this.asking.attentive = null;
    if (m.now === "listening") {
      clearTimeout(this.waiting);
      const playing = this.playing() || this.asking.goesOnNext();
      if (this.judged) this.ear.again();
      this.judged = false;
      if (this.asking.interrupt()) this.line()?.send({ type: "call", what: "stopped", playing });
      if (m.hush) this.asking.hush();
    }
    if (m.lesson) this.asking.how = m.lesson;
    if (m.now === "ended") this.stop("ended");
    this.changed();
  }
}
