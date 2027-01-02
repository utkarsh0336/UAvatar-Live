/**
 * A question in the lesson, on the side of the browser (PLAN.md, section 11). The lesson stops here at once; what the service sends for the answer is
 * played one after the other: sentences, the side note, "Is it clear now?". When everything is played, the lesson goes on at the same second.
 */
import type { components } from "../../studio/contract";
import type { View } from "./scene.ts";
import type { At, Live } from "./live.ts";
import { Microphone } from "./microphone.ts";
import { Reactions, type Reaction } from "./reactions.ts";
import { BACK_IN, fadeOut, Loudness, SILENT_IN, SOFT_IN, SOFTER } from "./room.ts";

type FromServer = components["schemas"]["FromServer"];
type Sentence = { what: "sound"; id: string; text: string; seconds: number; sound: ArrayBuffer | null; answer: boolean; of: string };
type Next = Sentence | { what: "view"; view: View } | { what: "note"; text: string } | { what: "clear" } | { what: "end"; rests?: boolean };

const LONGEST = 30; // seconds: the service hears no more than that
const FEELS = new Set<Reaction["reaction"]>(["warm_smile", "focused", "soft_concern", "firm"]); // one of these fills his face; a nod or a raised brow comes on top of it
const AFTER = 150; // milliseconds that the microphone stays open after the release

export class Asking {
  active = false;
  /** The microphone: closed, opening (perhaps the browser asks), open. */
  mic: "" | "opens" | "open" = "";
  now = "";
  say = "";
  heard = "";
  caption = "";
  /** This sentence has no voice, it stands only in writing: Hebrew where no voice for it is there. Said only in a talk in several languages (`writes`). */
  written = false;
  writes = false;
  problem = "";
  view: View | null = null;
  note = "";
  clear = false;
  react: { id: string; since: number } | null = null;
  /** The mood that the rules chose for this moment, and since when (performance.now()). `small`: one of his small reactions, which he shows also while he speaks. */
  mood: { id: string; since: number; small?: Reaction["phase"]; of?: Reaction } | null = null;
  readonly reactions = new Reactions();
  /** The answer that sounds now and how many of its seconds were heard, with the pauses between its sentences: the clock of his small reactions. */
  private sounds: { answer: string; before: number; now: () => number } | null = null;
  /** The sentence that he speaks now: its id, and the second in it, from the sound itself. After its end it counts on, until the next one begins. */
  voice: { id: string; seconds: () => number; text: string; lasts: number } | null = null;
  /** So many seconds he is quiet between these two sentences (their words), as in the film in which he says both. Teacher.tsx sets it. */
  rest: (before: string, next: string) => number = () => 0;
  private said = { text: "", ended: 0 };
  /** performance.now() of what counts: pressed or sent, asked, the first sound, the first sound of the answer. For the measurements. */
  times: Record<"stopped" | "asked" | "first" | "answer", number> = { stopped: 0, asked: 0, first: 0, answer: 0 };
  private next: Next[] = [];
  private playing: { stop: () => void; hold: (on: boolean) => void; loud?: Loudness } | null = null;
  private begun = false; // the service works on it
  private answers = false; // what comes now belongs to the answer
  private many = 0;
  private id = "";
  private open = new Set<string>();
  private microphone: Microphone | null = null;
  private limit = 0;
  /** Where the lesson goes on after a turn of the call: where it stopped, at the beginning of its sentence, or with the next one. */
  how: "here" | "again" | "next" = "here";

  /** What of docs/STRICT_INTERACTION.md is agreed with the service for this talk (calling.ts). Empty: everything as before. */
  parts: ReadonlySet<string> = new Set();
  /** Somebody made a sound that is a voice: he stands still in the middle of his word, with closed lips, until the service says what it was. */
  stands = false;
  private softened = false;
  private newest = 0; // the newest turn whose sound came
  private over = 0; // what still comes of the turns up to this one is old
  /** The first loud sample of a student: he looks up before the service has heard anything. */
  attentive: { id: string; since: number } | null = null;

  // Written out, so that the tests of this file need no compiler.
  private readonly line: () => Live | null;
  private readonly stop: () => At;
  private readonly goOn: (how: "here" | "again" | "next") => void;
  constructor(line: () => Live | null, stop: () => At, goOn: (how: "here" | "again" | "next") => void) {
    this.line = line;
    this.stop = stop;
    this.goOn = goOn;
  }

  /**
   * The talk as on a call (calling.ts): a student began to speak. Silent at once, here in the page: the lesson stands still and what he says fades out.
   * The service hears it too and decides when the student has finished. False: it was so already.
   */
  interrupt(): boolean {
    const goingOn = this.goesOnNext();
    this.hush();
    if (this.active) return goingOn;
    this.stop();
    Object.assign(this, { active: true, begun: false, answers: false, heard: "", caption: "", written: false, view: null, note: "", clear: false, now: "listening", say: "", react: null, mood: null, voice: null, how: "here" });
    this.problem = "";
    return true;
  }

  /** Only with "stop": the lesson was about to go on after his last words, and the service believes that it does. */
  goesOnNext() {
    return this.parts.has("stop") && this.next.some((n) => n.what === "end");
  }

  /** The number of the turn whose answer came last. */
  get turn() {
    return this.newest;
  }

  /** A new talk: the service counts its turns from one again. */
  opens(parts: ReadonlySet<string>) {
    this.parts = parts;
    this.newest = this.over = 0;
  }

  /** Somebody may be speaking: softer, at once. */
  soften() {
    this.softened = true;
    this.playing?.loud?.to(SOFTER, SOFT_IN);
  }

  /** It is a voice: silent. He keeps his place. */
  stand() {
    this.softened = this.stands = true;
    const p = this.playing;
    if (p?.loud) p.loud.to(0, SILENT_IN, () => this.stands && this.playing === p && p.hold(true));
    else p?.hold(true);
  }

  /** It was nobody, or only "mm-hmm": on from the same syllable. */
  goOnSpeaking() {
    if (!this.softened) return;
    const stood = this.stands;
    this.softened = this.stands = false;
    if (stood && !this.mic) this.playing?.hold(false);
    this.playing?.loud?.to(1, BACK_IN);
  }

  /** What he says now and what was still to come of it is dropped: the student speaks. */
  hush() {
    this.playing?.stop();
    this.playing = null;
    this.softened = this.stands = false;
    this.over = Math.max(this.over, this.newest);
    this.next = this.parts.has("stop") ? [] : this.next.filter((n) => n.what === "end");
    this.caption = "";
    this.written = false;
    this.voice = null;
    this.sounds = null;
    this.reactions.hush();
    if (this.mood?.small && this.mood.small !== "listening") this.mood = null;
  }

  /** At every picture of the page. `may`: can he make this movement of the body now, without leaving his place or his writing hand? */
  reacts(may: (movement: string) => boolean) {
    if (!this.active || this.mic) return;
    const s = this.sounds, m = this.reactions.look(s && { answer: s.answer, seconds: s.before + s.now() });
    if (!m) return;
    const since = performance.now();
    if (m.expression && !(m.line && !FEELS.has(m.reaction) && this.feels(since))) this.mood = { id: m.expression, since, small: m.phase, ...(m.line && { of: m }) };
    if (m.line) this.attentive = null; // he answers the words now
    if (m.movement && may(m.movement)) this.react = { id: m.movement, since };
  }

  /** Only while a student speaks: a smile or an earnest look is in his face and not over yet. */
  private feels(now: number): boolean {
    const m = this.mood?.of;
    return !!m && FEELS.has(m.reaction) && now - this.mood!.since < m.attack_ms + m.hold_ms + m.release_ms;
  }

  /** The words for it were taken back, or the line was nothing: his look goes back softly. A nod that has begun ends by itself. */
  takesBack(session: string, line: number, from: number) {
    const m = this.mood?.of;
    if (this.reactions.off(session, line, from) && m?.line === line && m.clause_id >= from) this.mood = null;
  }

  private ask(): { id: string; at: At } {
    this.times = { stopped: performance.now(), asked: 0, first: 0, answer: 0 };
    const at = this.stop();
    if (!this.active) Object.assign(this, { active: true, begun: false, answers: false, heard: "", caption: "", written: false, view: null, note: "", clear: false, now: "thinking", say: "", react: null, mood: null, voice: null });
    this.problem = "";
    const id = `q${++this.many}`;
    this.open.add(id);
    return { id, at };
  }

  typed(text: string) {
    if (!text.trim() || !this.line()?.open) return void (this.problem = text.trim() ? "The line to the service is down. Try again in a moment." : "");
    const { id, at } = this.ask();
    this.times.asked = performance.now();
    this.line()!.send({ type: "question", id, at, text: text.trim().slice(0, 500), sound: "" });
  }

  /** The button is pressed: the lesson is silent at once, then the microphone opens. */
  async press() {
    if (this.mic) return;
    if (!this.line()?.open) return void (this.problem = "The line to the service is down. Try again in a moment.");
    const { id, at } = this.ask(), m = (this.microphone = new Microphone());
    this.mic = "opens";
    this.playing?.hold(true); // he does not talk while a student speaks
    try {
      if (!(await m.open((piece) => this.line()?.sound(piece)))) return;
    } catch {
      this.release();
      this.problem = "The microphone is not free or not allowed. Type your question, please.";
      return;
    }
    if (this.microphone !== m) return;
    this.id = id;
    this.mic = "open";
    this.line()?.send({ type: "question", id, at, text: "", sound: "begins" });
    this.limit = window.setTimeout(() => this.release(), LONGEST * 1000);
  }

  release() {
    const m = this.microphone, was = this.mic;
    if (!m) return;
    this.microphone = null;
    clearTimeout(this.limit);
    if (was !== "open") {
      void m.close();
      this.mic = "";
      this.playing?.hold(false);
      this.problem = "Hold the button while you speak.";
      if (!this.begun) this.finish(true);
      return;
    }
    const id = this.id, at = this.stop();
    void m.close(AFTER).then(() => {
      this.mic = "";
      this.times.asked = performance.now();
      this.line()?.send({ type: "question", id, at, text: "", sound: "ends" });
      this.playing?.hold(false);
    });
  }

  answerClear(clear: boolean) {
    this.clear = false;
    this.line()?.send({ type: "clear", question: [...this.open].pop() ?? "", clear });
  }

  take(m: FromServer, sound: ArrayBuffer | null) {
    if (!this.active) return;
    if (m.type === "sound" && this.parts.has("stop")) {
      const turn = Number(/^(?:call|later)(\d+)$/.exec(m.question ?? "")?.[1] ?? 0);
      if (turn && turn <= this.over) return; // it was on its way when he was interrupted
      this.newest = Math.max(this.newest, turn);
    }
    if (m.type === "reaction") this.reactions.take(m);
    else if (m.type === "status") {
      if (["thinking", "listening", "answering"].includes(m.now)) {
        this.begun = true;
        this.now = m.now;
        this.say = m.say === "Is it clear now?" ? "" : m.say;
        if (m.now === "thinking") this.answers = false;
        if (m.say === "Is it clear now?") this.add({ what: "clear" });
      } else if (m.now === "teaching" && this.begun) this.add({ what: "end" }); // before that it belongs to something older
      else if (m.now === "paused" && m.say && this.begun) this.add({ what: "end", rests: true }); // after a call for help: the lesson waits for "Go on". Without words it only answers the pause of this page
    } else if (m.type === "problem") {
      this.problem = m.problem.say;
      if (!this.begun) this.finish(true);
    } else if (!this.begun) return;
    else if (m.type === "answer") {
      this.heard = m.heard;
      this.answers = true;
    } else if (m.type === "view") this.add({ what: "view", view: m.view === "close" ? "close" : "board" });
    else if (m.type === "side_note") this.add({ what: "note", text: m.text });
    else if (m.type === "react" && m.what === "movement") this.react = { id: m.id, since: performance.now() };
    else if (m.type === "react" && m.what === "expression") this.mood = { id: m.id, since: performance.now() };
    else if (m.type === "sound" && m.question) this.add({ what: "sound", id: m.id, text: m.text, seconds: m.seconds, sound: m.silent ? null : sound, answer: this.answers, of: m.question });
  }

  private add(n: Next) {
    this.next.push(n);
    if (!this.playing) this.go();
  }

  /** The next things, up to a sound; that one calls it again when it is over. */
  private go() {
    this.playing = null;
    for (let n = this.next.shift(); n; n = this.next.shift()) {
      if (n.what === "sound") {
        const { text, ended } = this.said, one = n, wait = text && n.sound ? this.rest(text, n.text) * 1000 - (performance.now() - ended) : 0;
        if (wait < 30) return this.play(n);
        let timer = window.setTimeout(() => this.play(one), wait);
        this.playing = { stop: () => clearTimeout(timer), hold: (on) => { clearTimeout(timer); if (!on) timer = window.setTimeout(() => this.play(one), wait); } };
        return;
      }
      if (n.what === "view") Object.assign(this, { view: n.view, note: "", clear: false });
      else if (n.what === "note") Object.assign(this, { note: n.text, view: "board" });
      else if (n.what === "clear") this.clear = true;
      else return this.finish(!n.rests);
    }
  }

  private play(s: Sentence) {
    const before = this.sounds?.answer === s.of ? this.sounds.before + this.sounds.now() : 0, began = performance.now();
    this.caption = s.text;
    this.written = this.writes && !s.sound;
    this.clear = false;
    const begins = () => {
      this.times.first ||= performance.now();
      if (s.answer) this.times.answer ||= performance.now();
    };
    this.voice = null;
    if (!s.sound) {
      begins();
      this.sounds = { answer: s.of, before, now: () => Math.min(s.seconds, (performance.now() - began) / 1000) };
      const timer = setTimeout(() => this.go(), s.seconds * 1000);
      this.playing = { stop: () => clearTimeout(timer), hold: () => undefined };
      return;
    }
    const url = URL.createObjectURL(new Blob([s.sound], { type: "audio/wav" })), a = new Audio(url);
    if (this.softened) a.volume = this.stands ? 0 : SOFTER;
    let over = false, ended = 0;
    this.voice = { id: s.id, text: s.text, lasts: s.seconds, seconds: () => (ended ? s.seconds + (performance.now() - ended) / 1000 : a.currentTime) };
    this.sounds = { answer: s.of, before, now: () => (over ? s.seconds : Math.min(s.seconds, a.currentTime)) };
    if (!this.mood?.small) this.mood = null; // he speaks again: calm
    const end = (next: boolean) => {
      if (over) return;
      over = true;
      ended = performance.now();
      const silent = () => {
        a.pause();
        URL.revokeObjectURL(url);
      };
      if (next || a.paused) silent();
      else fadeOut(a, silent); // interrupted: no word is cut hard
      this.said = { text: next ? s.text : "", ended };
      if (next) this.go();
    };
    a.onplaying = begins;
    a.onended = a.onerror = () => end(true);
    const start = () => void a.play().catch((e: DOMException) => e.name !== "AbortError" && end(true));
    this.playing = { stop: () => end(false), hold: (on) => (on ? a.pause() : start()), loud: new Loudness(a) };
    if (!this.mic && !this.stands) start();
  }

  /** Everything of the answer ends. With `goOn` the lesson goes on where it stopped. */
  finish(goOn: boolean) {
    this.playing?.stop();
    this.playing = null;
    this.sounds = null;
    this.softened = this.stands = false;
    this.attentive = null;
    this.reactions.stop();
    this.next = [];
    this.open.clear();
    clearTimeout(this.limit);
    void this.microphone?.close();
    this.microphone = null;
    if (!this.active) return;
    Object.assign(this, { active: false, mic: "", view: null, note: "", clear: false, caption: "", written: false, now: "", say: "", react: null, mood: null, voice: null });
    const how = this.how;
    this.how = "here";
    if (goOn) this.goOn(how);
  }

  /** The line went down: the service has forgotten the question. */
  lost() {
    if (!this.active) return;
    this.finish(true);
    this.problem = "The line was lost during the answer. Please ask again.";
  }
}
