/** What the newer parts of the kit decide, without a browser: so that kit.test.ts can try it. The parts themselves are in ui.tsx. */

/** Mathematics, a number with its unit, a code: left to right also inside Hebrew and Arabic. For plain strings (a title, an option); in a page use <Formula>. */
export const ltr = (text: string) => `\u2066${text}\u2069`;

const RIGHT_TO_LEFT = /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/;
/** The direction of one line on a board: a time under Hebrew or Arabic words stands at their side. All other lines, also arithmetic without a letter, go by their own first letter. */
export const boardDir = (line: string, all: string[]): "rtl" | "auto" => (/^\d{1,2}:\d{2}$/.test(line) && all.some((l) => RIGHT_TO_LEFT.test(l)) ? "rtl" : "auto");
/** An address that only the PC itself can open: no phone in the room reaches it. */
export const onlyHere = (host: string) => /^(localhost|.+\.localhost|127(\.\d+){3}|\[::1\])$/.test(host);
const MATH_RUN = /(?:(?<=^|[\s(])[-−])?[0-9A-Za-z(√π∑∫][0-9A-Za-z\s+\-−±×÷·*/=<>≤≥≠≈^()[\].,:'²³√π∑∫%°]*/g;
const MOST_READ = 100_000; // a caption is never longer; a longer text comes back as it is
const END_OF_SENTENCE = /^[\s.,:]$/;
const BETWEEN = /(?<=[^\s:.][:.])(\s+)/; // "2: x = 4", "x = 4. 2x = 9"; not 3 : 5, 12:30 or 2.5
const WORDS = /(?!sin|cos|tan|log|max|min|lim)[A-Za-z]{3}/; // English words and names stay whole with their colon: "Prealgebra 2e: Whole numbers"

/** "by 2: x = 4" is two pieces: the colon and the full stop between them belong to the sentence, and the eye reads them in its direction. */
function pieces(run: string): string {
  const parts = run.split(BETWEEN); // a piece, a space, a piece ...
  let out = "", now = parts[0], words = WORDS.test(now);
  for (let i = 2; i < parts.length; i += 2) {
    const next = WORDS.test(parts[i]);
    if (words || next) now += parts[i - 1] + parts[i];
    else (out += whole(now) + parts[i - 1], now = parts[i]);
    words = next;
  }
  return out + whole(now);
}

function whole(run: string): string {
  // one pass over the run: how many brackets open and close; then the ends are cut, each sign looked at once
  let opened = 0, closed = 0, start = 0, end = run.length;
  for (const sign of run) (sign === "(" || sign === "[" ? opened++ : sign === ")" || sign === "]" ? closed++ : 0);
  for (;;) {
    const last = run[end - 1];
    if (end > start && END_OF_SENTENCE.test(last)) end--; // the full stop at the end belongs to the sentence
    else if (end > start && (last === ")" || last === "]") && closed > opened) (end--, closed--); // so does a bracket that it opened
    else break;
  }
  while (start < end && run[start] === "(" && opened > closed) (start++, opened--);
  const math = run.slice(start, end);
  if (!/[0-9A-Za-z]/.test(math)) return run; // a bracket alone belongs to the sentence
  return run.slice(0, start) + ltr(math.replace(/ /g, "\u00a0")) + run.slice(end); // and never over two lines
}

/**
 * Mathematics inside a sentence of Hebrew or Arabic (a caption, a sentence of the teacher, a title, a text from data):
 * every piece of mathematics stays whole and left to right, the words around it follow their language.
 * `keepMath(t("lesson.caption"))` or `keepMath(line.text)`: in a page, in a title or aria-label, in a caption track.
 * A text without Hebrew or Arabic letters comes back as it is. A sentence that you write yourself in JSX: <Formula>.
 */
export function keepMath(text: string): string {
  if (text.length > MOST_READ || !RIGHT_TO_LEFT.test(text)) return text;
  return text.replace(MATH_RUN, (run) => (/[:.]\s/.test(run) ? pieces(run) : whole(run)));
}

/** Tabs: the arrow keys follow the eye. From right to left, the arrow to the left goes to the next tab. */
export function nextTab(now: number, key: string, count: number, rtl: boolean): number | undefined {
  const step = { ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1 }[key];
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return step === undefined ? undefined : (now + step + count) % count;
}

/** Long lists. Pages count from 1. */
export const pageCount = (total: number, size: number) => Math.max(1, Math.ceil(total / Math.max(1, size)));
export const pageOf = <T>(rows: T[], page: number, size: number) => rows.slice((page - 1) * size, page * size);
/** The numbers that a pager shows: always the first, the last and the neighbours of the page, "…" for the rest. */
export function pageNumbers(page: number, pages: number): (number | "…")[] {
  const shown = [...new Set([1, page - 1, page, page + 1, pages])].filter((p) => p >= 1 && p <= pages).sort((a, b) => a - b);
  return shown.flatMap((p, i) => (i && p - shown[i - 1] === 2 ? [p - 1, p] : i && p - shown[i - 1] > 2 ? ["…" as const, p] : [p]));
}

/** Progress: always between 0 and 1. Without a value it is "busy", without a known end. */
export const share = (value: number, max = 1) => (max > 0 && Number.isFinite(value) ? Math.min(1, Math.max(0, value / max)) : 0);

export interface Picked {
  name: string;
  size: number;
  type: string;
}
export interface FileRules {
  /** ".pdf", ".docx" or "image/*". Nothing: every kind. */
  accept?: string[];
  /** How many at most. */
  max?: number;
  /** Bytes, for each file. */
  maxBytes?: number;
  /** Bytes, all files together (what the call takes, see takes_files in school/limits.py). */
  maxTotal?: number;
}
export type FileFault = { name: string; why: "kind" | "size" } | { name: ""; why: "many" | "total" };
/** Which of the chosen files may go, and why the others may not. The service checks them again. */
export function checkFiles<F extends Picked>(files: F[], { accept = [], max = Infinity, maxBytes = Infinity, maxTotal = Infinity }: FileRules): { ok: F[]; faults: FileFault[] } {
  const fits = (f: Picked) =>
    !accept.length ||
    accept.some((a) => {
      const rule = a.toLowerCase();
      if (rule.startsWith(".")) return f.name.toLowerCase().endsWith(rule);
      if (rule.endsWith("/*")) return f.type.toLowerCase().startsWith(rule.slice(0, -1));
      return f.type.toLowerCase() === rule;
    });
  const ok: F[] = [], faults: FileFault[] = [];
  for (const f of files) {
    if (!fits(f)) faults.push({ name: f.name, why: "kind" });
    else if (f.size > maxBytes) faults.push({ name: f.name, why: "size" });
    else ok.push(f);
  }
  // too many, or too large together: nothing goes, so that nobody wonders which of them went
  if (ok.length > max) return { ok: [], faults: [...faults, { name: "", why: "many" }] };
  if (ok.reduce((all, f) => all + f.size, 0) > maxTotal) return { ok: [], faults: [...faults, { name: "", why: "total" }] };
  return { ok, faults };
}
/**
 * 1572864 → "1.5 MB", in the numbers of the language. 1 MB = 1024 × 1024 bytes, as in the service (school/limits.py), so the numbers on a page
 * and in its answers are the same. Never smaller than kB, so that one table has one way of writing; Arabic in its short letters (ك.ب، م.ب).
 */
export function bytes(n: number, language = "en"): string {
  const [value, unit] = n >= 1024 ** 2 ? [n / 1024 ** 2, 2] : n >= 1024 ? [n / 1024, 1] : [n, 0];
  const words = UNITS[language as keyof typeof UNITS] ?? UNITS.en;
  const name = unit === 0 && n === 1 && language === "en" ? "byte" : words[unit];
  return `${new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(value)}\u00a0${name}`;
}
/** One spelling for each language, whatever the browser knows: bytes, kB, MB. */
const UNITS = { en: ["bytes", "kB", "MB"], he: ["בתים", "kB", "MB"], ar: ["بايت", "ك.ب", "م.ب"] } as const;

/** Charts: the end of the scale is a round number a little above the largest value, with two to five steps to it. */
export function scale(values: number[]): { end: number; ticks: number[] } {
  const top = Math.max(0, ...values.filter(Number.isFinite));
  if (top === 0) return { end: 1, ticks: [0, 1] };
  const rough = top / 5, power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough)!;
  const end = +(Math.ceil(top / step) * step).toPrecision(12);
  return { end, ticks: Array.from({ length: Math.round(end / step) + 1 }, (_, i) => +(i * step).toPrecision(12)) };
}

/** The short messages after saving: one place for the whole page, each stays some seconds and then goes by itself. */
export interface Message {
  id: number;
  text: string;
  kind: "good" | "bad";
}
/** More time (module 8, PDF A1.4): the factor the person chose, kept on <html data-more-time>; "none": a message stays until it is closed. */
export const moreTime = (): number | null => {
  const chosen = globalThis.document?.documentElement.dataset.moreTime;
  return chosen === "none" ? null : Number(chosen) || 1;
};
export function messages(stay = 5000, longer = moreTime) {
  let shown: Message[] = [], last = 0;
  const listeners = new Set<() => void>();
  const change = (next: Message[]) => ((shown = next), listeners.forEach((l) => l()));
  const close = (id: number) => change(shown.filter((m) => m.id !== id));
  return {
    /** A mistake stays twice as long: it is read more slowly. With more time longer still, or until it is closed. At most three at a time, and never the same twice:
     * with "no time limit" five times "Saved." would stand there until somebody closes each of them. */
    tell(text: string, kind: Message["kind"] = "good") {
      const id = ++last;
      change([...shown.filter((m) => m.text !== text || m.kind !== kind), { id, text, kind }].slice(-3));
      const factor = longer();
      if (factor !== null) setTimeout(() => close(id), (kind === "bad" ? stay * 2 : stay) * factor);
      return id;
    },
    close,
    now: () => shown,
    listen: (l: () => void) => (listeners.add(l), () => void listeners.delete(l)),
  };
}

/** Whether a person may see a page (kit/App.tsx). `me` undefined: a visitor who is not signed in, who sees only open pages. */
export const allowed = (page: { roles: readonly string[]; open?: boolean }, me?: { roles: readonly string[] }) => !!page.open || (!!me && page.roles.some((r) => me.roles.includes(r)));
/** Whether the menu and the start page offer it to him. `menu.not`: open by address, but not offered to these roles, for example the demo class to a student. */
export const inMenu = (page: { roles: readonly string[]; open?: boolean; menu?: { not?: readonly string[] } }, me: { roles: readonly string[] }) =>
  !!page.menu && allowed(page, me) && !page.menu.not?.some((r) => me.roles.includes(r));
