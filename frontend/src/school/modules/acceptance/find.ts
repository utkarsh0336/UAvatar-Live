/** The search and the words of "What is done", without the page, so that find.test.ts can try them. */
export type State = "works" | "first" | "practice" | "open" | "unknown";
export interface Line {
  no: number;
  section: string;
  wanted: string;
  before: string;
  tasks: string[];
  modules: number[];
  plan: string;
  state: State;
  said: string;
  evidence: string;
}

const MODULE = /^m0?(\d{1,2})$/;
const NUMBER = /^[a-z]?\d+(\.\d+)*$/;
const escaped = (w: string) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * Every word that stands in a line is found. A number counts as a whole: 4.2 finds neither 14.2 nor 4.25, but a section finds its parts too (A1 finds A1.3).
 * M05 finds the lines of module 5 and the lines that name it.
 */
export function fits(l: Line, word: string): boolean {
  const w = word.trim().toLowerCase();
  if (!w) return true;
  const words = [l.no, l.section, l.wanted, l.said, l.before, l.plan, l.evidence, ...l.tasks].join(" ").toLowerCase();
  const module = MODULE.exec(w);
  if (module) return l.modules.includes(Number(module[1])) || words.includes(w);
  if (!NUMBER.test(w)) return words.includes(w);
  if (l.section.toLowerCase().split(/[\s,;]+/).some((s) => s === w || s.startsWith(`${w}.`))) return true;
  return new RegExp(`(?<![\\p{L}\\d]|\\d[.,])${escaped(w)}(?![\\p{L}\\d]|[.,]\\d)`, "u").test(words);
}

/** The lines a person looks for: a state, and a word. */
export const choose = (lines: Line[], state: State | "all", word: string) => lines.filter((l) => (state === "all" || l.state === state) && fits(l, word));

/** The words of the list of 26 December that the page says in its own language (`acceptance.was.<key>`). Any other word stays as it stands in the table. */
const WAS: Record<string, string> = { done: "done", works: "done", partly: "partly", open: "open", "not planned": "not_planned", "other people": "other_people", document: "document" };
export const was = (before: string): string | null => WAS[before.trim().toLowerCase()] ?? null;

/** "7, 12, 30": at most ten numbers, then how many more. */
export const some = (numbers: number[], number: (n: number) => string) => numbers.slice(0, 10).map(number).join(", ") + (numbers.length > 10 ? ` … (+${number(numbers.length - 10)})` : "");
