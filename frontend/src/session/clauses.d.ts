/** Types of clauses.js, which is plain JavaScript so that a page without a bundler can take it as it is. */
import type { ReactionMessage } from "./reactions";

/** How he speaks, each from -1 to 1 against his own last seconds; 0 is as usual. rising: null when it is not known. */
export interface Tone {
  loud: number;
  pitch: number;
  pace: number;
  rising: number | null;
}
export type LineReaction = Omit<ReactionMessage, "reaction"> & { type: "reaction"; reaction: ReactionMessage["reaction"] | "focused"; line: number; rev: number; stable: number };
export interface ReactionOff {
  type: "reaction_off";
  session_id: string;
  line: number;
  from_clause: number;
}
export type LineMessage = LineReaction | ReactionOff;
export interface Clause {
  start: number;
  end: number;
  kind: string;
  lead: string;
  hit: [number, number] | null;
  waits: boolean;
}
export const RULES: Record<string, unknown>;
export const LANGUAGES: string[];
/** Hebrew and Spanish only: which of "stop", "only_stop", "listening", "bye", "whole", "open" a line is. */
export function talk(text: string, language: string): Set<string>;
export function parse(text: string, languages?: string[], person?: string): [Clause[], string[], number[]];
export class Luck {
  constructor(seed: string | number);
  next(): number;
}
export class Line {
  constructor(seed: string | number, languages?: string[], options?: { session_id?: string; person?: "caller" | "student"; rate?: number });
  line: number;
  turn_id: number;
  begins(line: number, turnId: number, at?: number): void;
  heard(text: string, stable: number | null, at: number, tone?: Tone | null): LineMessage[];
  pause(at: number): LineMessage[];
  goes_on(at: number): LineMessage[];
  settles(text: string, at: number, tone?: Tone | null): LineMessage[];
  ends(at: number, text?: string | null): LineMessage[];
  dropped(): LineMessage[];
}
export class Ear {
  constructor(rate?: number);
  begins(): void;
  feed(pcm: ArrayLike<number>): void;
  tone(): Tone;
}
