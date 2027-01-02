import type { Tongue } from "../session/types";

/** Public calls (the server says `public_calls` in /api/access): what the page knows, its texts, and the line of the queue. */

export interface Refused {
  code: "cookie" | "day" | "gap" | "busy" | "full" | "taken" | "near" | "unused" | "offline";
  wait_s: number;
}
export interface PublicCalls {
  avatars: string[];
  call_s: number;
  /** Sentences from the approved contact cards of the server. */
  contact: string[];
  /** The live video, and with it the caller's voice, is made on a rented computer. */
  rented_gpu?: boolean;
  /** The avatars that are called by video, as long as `live_video` is true. Without this word: all of them. */
  video?: string[];
  /** The server takes signs of the caller's own browser (SEES=1): then the page may ask for them. */
  sees?: boolean;
  /** The languages the call can begin in (UAV_INTERACTION with "languages"): then the sheet asks for one. */
  languages?: Tongue[];
  refused: Refused | null;
}
export type Waiting = { type: "turn"; keep_s: number } | { type: "queue"; number: number; wait_s: number } | { type: "lost" } | ({ type: "refused" } & Refused);

/** Is this avatar called by video now? For the others the server has no live face, so their call is a voice call from its beginning. */
export const byVideo = (on: boolean | undefined, calls: Pick<PublicCalls, "video"> | undefined, id: string) => !!on && (calls?.video?.includes(id) ?? true);

export const clock = (s: number) => `${Math.floor(Math.max(0, s) / 60)}:${String(Math.max(0, s) % 60).padStart(2, "0")}`;
const some = (n: number, what: string) => `${n} ${what}${n === 1 ? "" : "s"}`;
export const minutes = (s: number) => some(Math.max(1, Math.round(s / 60)), "minute");

export const SHEET = "This is an AI avatar. Your voice is used to answer you and is not kept. Your words are sent as text to a language service.";
/** Below the three sentences of the owner. Their words wait for the owner's yes. */
export const SHEET_RENTED = "In a video call your voice is also processed on a computer that we rent.";
export const SHEET_COUNT = "A cookie and a scrambled form of your address count your calls for one day.";
export const sheetLines = (rented?: boolean) => [SHEET, ...(rented ? [SHEET_RENTED] : []), SHEET_COUNT];
export const callLine = (video: boolean, s: number) => `Live ${video ? "video" : "voice"} call with an AI avatar, ${s < 60 ? some(s, "second") : minutes(s)}`;
export const queueLine = (number: number, s: number) => `You are number ${number}, about ${minutes(s)}`;
/** Without a measured time no number is named. When it has passed, that is said: a caller who only sees "getting ready" thinks that nothing comes any more. */
export const readyLine = (name: string, s?: number) => (s === 0 ? `${name} needs a little longer today. Please stay, the video is still coming` : s && s > 0 ? `${name} is getting ready, about ${s < 90 ? some(s, "second") : minutes(s)}` : `${name} is getting ready`);
export const joinsLine = (name: string) => `${name} is joining now`;

/** Why the picture does not come. "full": a cap of the server or its switch. */
export const noVideoLine = (name: string, code?: string) => (code === "full" ? "Video calls are full for today" : `${name}'s video can't start right now`);
export const VOICE_NOW = "The video stopped. We go on by voice.";
export const MIC_GONE = "Your microphone has stopped. Press its button to try again.";
/** A microphone ended by itself (unplugged, or taken back in the browser), `ms` after it was given: ask for one again? One that ends at once would be asked for without end. */
export const asksAgain = (ms: number) => ms > 2000;

export function refusedText(r: Refused, name: string): { title: string; text: string } {
  switch (r.code) {
    case "day":
      return { title: "That was all for today", text: "You can make 3 calls a day. Please come back tomorrow." };
    case "gap":
      return { title: "One moment, please", text: "Between two calls there is a minute for other visitors." };
    case "busy":
      return { title: "You are already in a call", text: "It is open in another tab of this browser. End it there first." };
    case "full":
      return { title: "Many visitors are waiting", text: `Please try again in about ${minutes(r.wait_s)}.` };
    case "taken":
      return { title: "Your place went to the next visitor", text: "Each place is kept for 30 seconds. You can wait again in a few minutes." };
    case "near":
      return { title: "Somebody else is waiting already", text: `From one internet connection one visitor can wait at a time. Please try again in about ${minutes(r.wait_s)}.` };
    case "unused":
      return { title: "Your place was not used", text: `You can wait again in about ${minutes(r.wait_s)}.` };
    case "cookie":
      return { title: "Your browser did not send its cookie", text: "We need one cookie to count the calls of a day. Allow it for this site and try again." };
    default:
      return { title: `${name} can't be reached`, text: "Check your connection and try again." };
  }
}

export async function askAccess<T extends { public_calls?: PublicCalls }>(): Promise<T | null> {
  try {
    const r = await fetch("/api/access", { credentials: "same-origin" });
    return r.ok ? ((await r.json()) as T) : null;
  } catch {
    return null;
  }
}

/** The sentence of a contact card in pieces: what can be called, written to or opened becomes a link. */
export function contactParts(text: string): { text: string; href?: string }[] {
  const found = /([\w.+-]+@[\w-]+(?:\.[\w-]+)+)|((?:https?:\/\/|www\.)[\w-]+(?:\.[\w-]+)+(?:\/[\w./-]*\w)?)|(\+?\d[\d -]{6,}\d)/g;
  const parts: { text: string; href?: string }[] = [];
  let at = 0;
  for (const m of text.matchAll(found)) {
    if (m.index > at) parts.push({ text: text.slice(at, m.index) });
    const [all, mail, web] = m;
    parts.push({ text: all, href: mail ? `mailto:${mail}` : web ? (web.startsWith("http") ? web : `https://${web}`) : `tel:${all.replace(/[^\d+]/g, "")}` });
    at = m.index + all.length;
  }
  if (at < text.length) parts.push({ text: text.slice(at) });
  return parts;
}

/** Waits for a place. The line stays open until `leave`; when the tab closes, the server sees it and gives the place to the next. */
export function waitForPlace(on: (w: Waiting) => void): () => void {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/ws/wait`);
  let told = false;
  let left = false;
  ws.onmessage = (e) => {
    const w = JSON.parse(String(e.data)) as Waiting;
    told = w.type === "lost" || w.type === "refused";
    if (!left) on(w);
  };
  ws.onclose = () => {
    if (!told && !left) on({ type: "refused", code: "offline", wait_s: 0 });
  };
  return () => {
    left = true;
    ws.close();
  };
}
