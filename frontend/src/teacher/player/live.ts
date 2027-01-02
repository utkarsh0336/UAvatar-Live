/**
 * The line to the live lesson of the service (WS /avatars/{id}/live, PLAN.md section 10). The server plans ahead; the browser keeps the clock.
 * After a lost connection it says hello again with the last stroke that was drawn, a little later each time, and the lesson goes on there.
 */
import type { components } from "../../studio/contract";
import type { Cue } from "../board/board.ts";
import type { Beside, CallFromPage, CallNews } from "./calling.ts";

type Schemas = components["schemas"];
export type At = Schemas["At"];
type FromServer = Schemas["FromServer"];
type FromBrowser = Schemas["FromBrowser"];

/** After a lost connection: try again after so many seconds, then always after the last one. Well within the 30 seconds of the plan. */
const AGAIN = [0.25, 0.5, 1, 2, 3];

export class Live {
  cues: Cue[] = [];
  /** Up to here everything is planned. */
  until = 0;
  open = false;
  /** How often the connection was lost, and how often it came back. */
  lost = 0;
  back = 0;
  stroke: At | null = null;
  problem = "";
  /** Everything that belongs to a question goes there, a sound together with its message. */
  asking: { take: (m: FromServer, sound: ArrayBuffer | null) => void; lost: () => void } | null = null;
  /** The pictures of the live face go there. */
  face: { take: (m: Schemas["FacePicture"], jpeg: ArrayBuffer) => void } | null = null;
  /** What the service says about the talk as on a call (calling.ts). Not a message of the contract: trainer/live/call.py. */
  calling: { take: (m: CallNews) => void; beside: (m: Beside) => void; lost: () => void; alive: () => void } | null = null;
  /** What the service has switched on of docs/STRICT_INTERACTION.md. It says so when the line opens; a service that does not know it says nothing. */
  offer: string[] = [];
  private before: FromServer | null = null; // its sound or picture is the next binary message
  private socket: WebSocket | null = null;
  private tries = 0;
  private ended = false;
  private changed: () => void;

  private readonly url: string;
  private readonly lesson: string;
  constructor(url: string, lesson: string, changed: () => void) {
    this.url = url;
    this.lesson = lesson;
    this.changed = changed;
    this.connect();
  }

  private connect() {
    const s = (this.socket = new WebSocket(this.url));
    s.binaryType = "arraybuffer";
    this.before = null;
    this.offer = [];
    s.onopen = () => {
      if (this.tries || this.lost) this.back++;
      this.open = true;
      this.tries = 0;
      this.send({ type: "hello", lesson: this.lesson, at: this.stroke, face: !!this.face });
      this.changed();
    };
    s.onmessage = (e) => {
      this.calling?.alive();
      if (typeof e.data !== "string") {
        if (this.before?.type === "face") this.face?.take(this.before, e.data as ArrayBuffer);
        else if (this.before) this.asking?.take(this.before, e.data as ArrayBuffer);
        this.before = null;
        return;
      }
      const m = JSON.parse(e.data) as FromServer | CallNews | Beside;
      if (m.type === "call") return void this.calling?.take(m);
      if (m.type === "interaction") return void (this.offer = m.v === 2 && Array.isArray(m.parts) ? m.parts : []);
      if (m.type === "loud" || m.type === "hearing" || m.type === "reaction_off") return void this.calling?.beside(m);
      if ((m.type === "sound" && m.question && !m.silent) || m.type === "face") this.before = m;
      else this.take(m);
    };
    s.onclose = () => {
      if (this.socket !== s) return;
      const was = this.open;
      this.open = false;
      if (was) {
        this.lost++;
        this.calling?.lost(); // first: a talk that breaks keeps the lesson where it is
        this.asking?.lost();
      }
      this.changed();
      if (!this.ended) setTimeout(() => this.connect(), 1000 * AGAIN[Math.min(this.tries++, AGAIN.length - 1)]);
    };
  }

  private take(m: FromServer) {
    this.asking?.take(m, null);
    if (m.type === "plan") {
      // It replaces what was planned from its start to its end.
      this.cues = [...this.cues.filter((c) => c.at < m.start || c.at >= m.until), ...m.cues].sort((a, b) => a.at - b.at);
      this.until = Math.max(this.until, m.until);
      this.changed();
    } else if (m.type === "problem") {
      this.problem = m.problem.say;
      this.changed();
    }
  }

  send(m: FromBrowser | CallFromPage) {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify(m));
  }

  /** A piece of a spoken question: 16 bit, 16 kHz. */
  sound(piece: ArrayBuffer) {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(piece);
  }

  /** The stroke that is drawn now: the server keeps it, for a lost connection. */
  drawn(at: At | null) {
    if (!at || (this.stroke && at.step === this.stroke.step && at.part === this.stroke.part && at.stroke === this.stroke.stroke)) return;
    this.stroke = at;
    this.send({ type: "stroke", at });
  }

  /** For the test: the connection breaks, as if the line went down. */
  cut() {
    this.socket?.close(4000, "cut");
  }

  close() {
    this.ended = true;
    this.send({ type: "bye" });
    this.socket?.close();
  }
}
