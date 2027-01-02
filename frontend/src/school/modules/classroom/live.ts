import { useEffect, useRef, useState } from "react";
import type { Head } from "../../../teacher/offers";
import { call, Refused, standIn, type Problem } from "../../kit/api";
import { moreTime } from "../../kit/parts";
import type { Clock } from "./clock";
import { Speaking, type Heard } from "./speaking";

export { clockNow, type Clock } from "./clock";

/** The types of the service (school/modules/classroom/api.py). */
export type State = "planned" | "running" | "paused" | "taken_over" | "ended";
export interface Session {
  id: string;
  state: State;
  code: string;
  class_id: string;
  class_name: string;
  grade: number;
  lesson_id: string | null;
  lesson_title: string;
  avatar_name: string;
  teacher: "practice" | "module1";
  mine: boolean;
  joined: boolean;
  muted: boolean;
  approval: boolean;
  mode: string;
  clock: Clock;
  present: number;
  students: number;
  students_may_use: boolean;
  planned_at: string | null;
  started_at: string | null;
  ended_at: string | null;
}
export interface Part {
  say: string;
  write: string;
  at: number;
  seconds: number;
}
export interface Step {
  id: string;
  event: string;
  say: string;
  start: number;
  seconds: number;
  audio: string;
  parts: Part[];
  line: number | null;
  color: string;
  target: string;
  clip: string;
  pose: string;
  /** The film in which he says this sentence, and the second of the film at which it begins. Empty: nobody filmed it. */
  film?: string;
  film_at?: number;
  /** A question to the class that can be answered; the choices only where the answer is a number. Which one is right only the service knows. */
  answer?: { choices: string[] };
}
/** A film in which he speaks, waits or listens (module 1, speaking.json): colour above, mask below. All places are pixels of the stage. */
export interface Filmed {
  id: string;
  what: "speak" | "wait" | "listen";
  file: string;
  seconds: number;
  /** Head and chest: only the near camera shows it. */
  near: boolean;
  /** Where it lies on the stage: left, top, width, height. */
  place: [number, number, number, number];
  /** The part of the stage that the near camera shows: left, top, width. */
  camera: [number, number, number];
  sentences: { id: string; at: number; seconds: number; text: string }[];
}
export interface Script {
  title: string;
  language: string;
  direction: "ltr" | "rtl";
  /** What he says at each step, in the language of this student's pages, when that is another one than the lesson's. */
  own?: { language: string; direction: "ltr" | "rtl"; said: Record<string, string> } | null;
  length: number;
  steps: Step[];
  films?: Filmed[];
  still: Record<"listen" | "wait" | "aside", { clip: string; pose: string }>;
  not_sure: { say: string; audio: string };
  own_lesson: boolean;
  teacher: { name: string; ai: boolean; kind: string; clips: Record<string, string>; poses: Record<string, string>; tips?: Record<string, [number, number]>; heads?: Record<string, Head>; hears?: boolean; practice: string[];
    /** Only on a classroom PC with an ear and a voice of its own: whether it speaks the language of this lesson, and whether it hears it (`language`: not this one; `away`: not now). */
    this_pc?: { voice: boolean; ear: "yes" | "language" | "away" } };
}
export interface Said {
  text: string;
  audio: string;
  /** The name of this sentence: the pictures of his live face carry it. */
  id?: string;
  /** How long its sound is, when the service knows it already. */
  seconds?: number;
}
export interface Answer {
  question: string;
  asked: string;
  parts: Said[];
  sure: boolean;
  side_note: string;
  sources: string[];
  practice: string;
  seconds: number;
  /** Who wanted him to say it. Empty: a question was asked. */
  by?: "" | "teacher" | "praise" | "reminder" | "assistant";
  /** The name of the second avatar, when `by` is the assistant. */
  name?: string;
}

/** Every voice of his that plays on this page. Stop, take over and the space bar silence them in that very moment. */
export const voices = new Set<HTMLAudioElement>();
export function voice(url = "") {
  const a = new Audio(url);
  voices.add(a);
  a.addEventListener("ended", () => voices.delete(a));
  return a;
}
/**
 * Stop at the big screen or the console: this page is silent in this very moment, before the service has heard of it, and stays silent until the service
 * answers with the new state of the lesson (also when it cannot be reached).
 */
let hushed = false;
export const isHushed = () => hushed;
export function silence() {
  hushed = true;
  voices.forEach((a) => a.pause());
  document.querySelectorAll("audio").forEach((a) => a.pause());
}
export const unhush = () => void (hushed = false);
/**
 * Keeps the loudspeaker of this device awake while a lesson is open, with a sound that nobody hears. Else it needs a moment to wake up at each sentence, and the first syllable is
 * lost. A browser that wants a click first gets it with the next one. Gives back what ends it.
 */
export function awake(): () => void {
  const context = new AudioContext(), source = context.createConstantSource(), quiet = context.createGain();
  quiet.gain.value = 0.00001;
  source.connect(quiet).connect(context.destination);
  source.start();
  const on = () => void (context.state === "suspended" && context.resume().catch(() => undefined));
  addEventListener("pointerdown", on);
  addEventListener("keydown", on);
  return () => {
    removeEventListener("pointerdown", on);
    removeEventListener("keydown", on);
    void context.close().catch(() => undefined);
  };
}
/** One voice at a time: before one starts, every other one stops. Nothing starts while the page is silenced. */
export function sing(a: HTMLAudioElement) {
  if (hushed) return Promise.resolve();
  voices.forEach((v) => v !== a && v.pause());
  return a.play();
}
export interface Message {
  n: number;
  kind: string;
  data: Record<string, unknown>;
  /** Seconds since it was sent: only in what a screen gets again after a broken line. */
  age?: number;
}
export interface Member {
  person_id: string;
  name: string;
  seat: string;
  here: boolean;
  way: string;
  named: boolean;
  hand_up: boolean;
  asked: number;
  answers: number;
}
export interface Asked {
  id: string;
  who: string;
  way: string;
  text: string;
  picture: string;
  state: "waiting" | "answered" | "not_sure" | "done" | "skipped";
  proposal: string[];
  note: string;
  practice: string;
  /** The answer for the page of this student in the own language, when the lesson is in another one. */
  own?: string[];
  own_language?: string;
  at: string;
}

export const PICTURES = ["again", "example", "not_understood", "slower", "help"] as const;

/**
 * The channel of a session: a ticket, then the WebSocket. After a broken line it comes back by itself and asks for the rest, from the last number it got.
 * `on` gets every message once, in order. `face`: what this screen wants of his live face; then its pictures come here too, each with its picture, without a number: one that is
 * lost is not sent again.
 */
export function useChannel(session: string, screen: "board" | "console" | "student", on: (m: Message, picture?: ArrayBuffer) => void, face: "full" | "half" | "none" = "none") {
  const [line, setLine] = useState<"opening" | "open" | "lost">("opening");
  // -1: a screen that opens now gets only what comes from now on; it loads the state of the lesson itself. After a broken line: the rest, from the last number.
  const last = useRef(-1);
  const handler = useRef(on);
  handler.current = on;
  const wants = useRef(face), open = useRef<WebSocket | null>(null);
  useEffect(() => {
    wants.current = face;
    if (open.current?.readyState === WebSocket.OPEN) open.current.send(JSON.stringify({ face }));
  }, [face]);
  useEffect(() => {
    let socket: WebSocket | null = null, gone = false, wait = 500, timer = 0, picture: Message | null = null;
    const connect = async () => {
      try {
        const { ticket } = await call<{ ticket: string }>("POST", "/classroom/ticket", { session_id: session, screen });
        if (gone) return;
        const where = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/school-api/classroom/live/${session}?ticket=${encodeURIComponent(ticket)}&after=${last.current}`;
        const now = (open.current = socket = new WebSocket(where));
        now.binaryType = "arraybuffer";
        now.onopen = () => ((wait = 500), setLine("open"), now.send(JSON.stringify({ face: wants.current })));
        now.onmessage = (e) => {
          if (typeof e.data !== "string") {
            if (picture) handler.current(picture, e.data as ArrayBuffer);
            return void (picture = null);
          }
          const m = JSON.parse(e.data) as Message;
          if (m.kind === "face") return void (picture = m);
          if (m.kind === "hello") last.current = Math.max(last.current, Number(m.data.from ?? 0));
          if (m.n && m.n <= last.current) return;
          if (m.n) last.current = m.n;
          handler.current(m);
        };
        now.onclose = () => again();
      } catch {
        again();
      }
    };
    const again = () => {
      if (gone) return;
      setLine("lost");
      timer = window.setTimeout(connect, wait);
      wait = Math.min(wait * 2, 5000);
    };
    void connect();
    return () => {
      gone = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, [session, screen]);
  return line;
}

export const stepAt = (steps: Step[], t: number) => {
  let found = -1;
  for (let i = 0; i < steps.length; i++) if (steps[i].start <= t) found = i;
  return found;
};

/**
 * His pictures, clips and sounds come through the service, as files of this session. They are loaded with the sign-in of the page and kept in memory:
 * a video element cannot send the header of a practice stand-in.
 */
const kept = new Map<string, Promise<string>>();
export function fileOf(session: string, path: string): Promise<string> {
  const key = `${session}/${path}`;
  if (!kept.has(key)) {
    kept.set(
      key,
      fetch(`/school-api/classroom/sessions/${session}/teacher/${path}`, { headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} })
        .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
        .then((b) => URL.createObjectURL(b))
        .catch(() => (kept.delete(key), "")),
    );
  }
  return kept.get(key)!;
}

/** A spoken question: 16 bit, 16,000 values a second, one channel. Nothing is kept on the device. `heard`: somebody has begun to speak, has finished, or it lasts too long. */
export class Recorder {
  private ear: Speaking;
  private heard?: (what: Exclude<Heard, "">) => void;
  /** `noise`: what is known of the noise of the room from before. */
  constructor(heard?: (what: Exclude<Heard, "">) => void, noise = -1) {
    this.heard = heard;
    this.ear = new Speaking(moreTime(), noise);
  }
  get noise() {
    return this.ear.noise;
  }
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: ScriptProcessorNode | null = null;
  private chunks: Float32Array[] = [];
  private rate = 48000;
  /** `device`: one microphone of several, such as the one in the middle of the room; the usual one when it is not there. */
  async start(device = "") {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, ...(device && { deviceId: device }) } });
    this.context = new AudioContext();
    this.rate = this.context.sampleRate;
    const source = this.context.createMediaStreamSource(this.stream);
    this.node = this.context.createScriptProcessor(4096, 1, 1);
    this.node.onaudioprocess = (e) => {
      const piece = new Float32Array(e.inputBuffer.getChannelData(0));
      this.chunks.push(piece);
      const what = this.ear.hears(piece, this.rate);
      if (what) this.heard?.(what);
    };
    source.connect(this.node);
    this.node.connect(this.context.destination);
  }
  async stop(): Promise<Uint8Array<ArrayBuffer>> {
    this.node?.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    await this.context?.close().catch(() => undefined);
    const all = this.chunks.reduce((n, c) => n + c.length, 0), step = this.rate / 16000, out = new Int16Array(Math.floor(all / step));
    let i = 0, k = 0;
    const flat = new Float32Array(all);
    for (const c of this.chunks) flat.set(c, (k += c.length) - c.length);
    for (let j = 0; j < out.length; j++, i += step) out[j] = Math.max(-1, Math.min(1, flat[Math.floor(i)])) * 0x7fff;
    this.chunks = [];
    return new Uint8Array(out.buffer);
  }
}

/** A spoken question goes to the service as it is; the page never keeps it. `person`: the student whom the teacher lets speak into the teacher's device. */
export const sendVoice = (session: string, sound: Uint8Array<ArrayBuffer>, person = "") => sendSound<Asked>(`/classroom/sessions/${session}/ask-voice${person && `?person=${person}`}`, sound);
export async function sendSound<T>(path: string, sound: Uint8Array<ArrayBuffer>): Promise<T> {
  const answer = await fetch(`/school-api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream", ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
    body: sound,
  });
  if (!answer.ok) {
    const problem = (await answer.json().catch(() => null)) as Problem | null;
    throw problem?.code ? new Refused(answer.status, problem) : new Error(String(answer.status));
  }
  return (await answer.json()) as T;
}
