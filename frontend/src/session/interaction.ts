/**
 * "He listens while you speak" (docs/STRICT_INTERACTION.md): what the server offers in its first message, and what this page answers. Without the offer nothing of it is used, and the
 * server hears nothing new.
 */
import type { Tongue } from "./types";

const TONGUES: readonly string[] = ["en", "hi", "he", "es"] satisfies Tongue[];
/** What a caption says of its language. Only what is known is taken over. */
export function readTongue(msg: Record<string, unknown>): { lang?: Tongue; written?: true } {
  return { ...(TONGUES.includes(msg.lang as string) && { lang: msg.lang as Tongue }), ...(msg.written === true && msg.speaker === "avatar" && { written: true as const }) };
}

export const PARTS = ["listen", "stop", "pause", "languages", "manner", "hush"] as const; // "hush" is offered only by its own name (docs/STRICT_INTERACTION.md)
export type Part = (typeof PARTS)[number];

export interface Offer {
  session: string;
  parts: Part[];
  /** The log of measurements is on: the page tells its times (times.ts). */
  measure: boolean;
  /** Small sounds that lie ready: name -> address on this server. */
  hm: [name: string, url: string][];
}

/** Null: an old server, another version, or nothing that this page knows. */
export function readOffer(raw: unknown): Offer | null {
  if (typeof raw !== "object" || raw === null) return null;
  const { v, session_id, parts, measure, hm } = raw as Record<string, unknown>;
  if (v !== 2 || typeof session_id !== "string" || !session_id || session_id.length > 64 || !Array.isArray(parts)) return null;
  const known = PARTS.filter((p) => parts.includes(p));
  if (!known.length) return null;
  const sounds = typeof hm === "object" && hm !== null ? Object.entries(hm).filter((x): x is [string, string] => typeof x[1] === "string" && /^\/(?!\/)/.test(x[1])).slice(0, 12) : []; // only from this server
  return { session: session_id, parts: known, measure: measure === true, hm: sounds };
}

const STATES = ["begins", "goes_on", "pause", "ends", "dropped"] as const;
export type Hearing = { line: number; state: (typeof STATES)[number]; at: number };
const count = (n: unknown, least = 0): n is number => typeof n === "number" && Number.isInteger(n) && n >= least && n < 2 ** 31;

/** `session`: that of the offer. Messages of another call are of no use. */
export function readHearing(m: Record<string, unknown>, session: string): Hearing | null {
  const state = STATES.find((s) => s === m.state);
  return m.session_id === session && state && count(m.line, 1) ? { line: m.line, state, at: count(m.at) ? m.at : 0 } : null;
}

export function readOff(m: Record<string, unknown>, session: string): { line: number; from: number } | null {
  return m.session_id === session && count(m.line, 1) && count(m.from_clause) ? { line: m.line, from: m.from_clause } : null;
}

export interface HmCall { line: number; at: number; until: number; sound: string }
export function readHm(m: Record<string, unknown>): HmCall | null {
  return count(m.line, 1) && count(m.at) && count(m.until) && m.until > m.at && typeof m.sound === "string" ? { line: m.line, at: m.at, until: m.until, sound: m.sound } : null;
}
