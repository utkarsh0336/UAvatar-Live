import { useEffect, useRef, useState } from "react";
import { call, standIn } from "../../kit/api";

/** The types of the service (school/modules/classroom/api.py). */
export type State = "planned" | "running" | "paused" | "taken_over" | "ended";
export interface Clock {
  t: number;
  playing: boolean;
  wait: number;
}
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
  length: number;
  steps: Step[];
  films?: Filmed[];
  still: Record<"listen" | "wait" | "aside", { clip: string; pose: string }>;
  not_sure: { say: string; audio: string };
  own_lesson: boolean;
  teacher: { name: string; ai: boolean; kind: string; clips: Record<string, string>; poses: Record<string, string>; tips?: Record<string, [number, number]>; practice: string[] };
}
export interface Said {
  text: string;
  audio: string;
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
  at: string;
}

export const PICTURES = ["again", "example", "not_understood", "slower", "help"] as const;

/**
 * The channel of a session: a ticket, then the WebSocket. After a broken line it comes back by itself and asks for the rest, from the last number it got.
 * `on` gets every message once, in order.
 */
export function useChannel(session: string, screen: "board" | "console" | "student", on: (m: Message) => void) {
  const [line, setLine] = useState<"opening" | "open" | "lost">("opening");
  // -1: a screen that opens now gets only what comes from now on; it loads the state of the lesson itself. After a broken line: the rest, from the last number.
  const last = useRef(-1);
  const handler = useRef(on);
  handler.current = on;
  useEffect(() => {
    let socket: WebSocket | null = null, gone = false, wait = 500, timer = 0;
    const open = async () => {
      try {
        const { ticket } = await call<{ ticket: string }>("POST", "/classroom/ticket", { session_id: session, screen });
        if (gone) return;
        const where = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/school-api/classroom/live/${session}?ticket=${encodeURIComponent(ticket)}&after=${last.current}`;
        socket = new WebSocket(where);
        socket.onopen = () => ((wait = 500), setLine("open"));
        socket.onmessage = (e) => {
          const m = JSON.parse(e.data as string) as Message;
          if (m.kind === "hello") last.current = Math.max(last.current, Number(m.data.from ?? 0));
          if (m.n && m.n <= last.current) return;
          if (m.n) last.current = m.n;
          handler.current(m);
        };
        socket.onclose = () => again();
      } catch {
        again();
      }
    };
    const again = () => {
      if (gone) return;
      setLine("lost");
      timer = window.setTimeout(open, wait);
      wait = Math.min(wait * 2, 5000);
    };
    void open();
    return () => {
      gone = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, [session, screen]);
  return line;
}

/** Where the lesson is now, from the last clock of the service and the time that has gone by since. */
export function clockNow(clock: Clock, since: number, length: number) {
  if (!clock.playing) return { t: clock.t, playing: false, waiting: false };
  const gone = (performance.now() - since) / 1000;
  if (gone < clock.wait) return { t: clock.t, playing: true, waiting: true };
  const t = Math.min(length, clock.t + gone - clock.wait);
  return { t, playing: t < length, waiting: false };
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

/** A spoken question: 16 bit, 16,000 values a second, one channel, while the button is held. Nothing is kept on the device. */
export class Recorder {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: ScriptProcessorNode | null = null;
  private chunks: Float32Array[] = [];
  private rate = 48000;
  async start() {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    this.context = new AudioContext();
    this.rate = this.context.sampleRate;
    const source = this.context.createMediaStreamSource(this.stream);
    this.node = this.context.createScriptProcessor(4096, 1, 1);
    this.node.onaudioprocess = (e) => this.chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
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

/** A spoken question goes to the service as it is; the page never keeps it. */
export async function sendVoice(session: string, sound: Uint8Array<ArrayBuffer>) {
  const answer = await fetch(`/school-api/classroom/sessions/${session}/ask-voice`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream", ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
    body: sound,
  });
  if (!answer.ok) throw new Error(String(answer.status));
  return (await answer.json()) as Asked;
}
