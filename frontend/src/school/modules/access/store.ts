import { useSyncExternalStore } from "react";
import { call } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { setSimpleWords } from "../../kit/texts";
import { tell } from "../../kit/ui";

/**
 * Module 8: the help each person chose (school/modules/access). It is applied to the whole page at once, through <html>:
 *   data-text-size="1.25" | "1.5" | "2"   the text, and with it every space, grows (all sizes of the website are in rem)
 *   data-contrast                         high contrast in the colours of the website
 *   data-simple                           simple mode: simpler words where a module gives them, fewer things, larger buttons, no movement
 *   data-more-time="1.5" | "2" | "none"   more time: the kit's messages stay longer; other modules may read it, the service has access.time_for
 *   data-speech="0.85" | "0.7"            slower speech, for a page that plays his voice
 * A copy stays in this browser, so that the page has it before the first picture, also on the sign-in page. In a school the service keeps it:
 * it follows the person to every device. Signed out, the copy of a person's account is wiped: the next one on a shared computer starts plain.
 */
export interface Captions {
  on: boolean;
  size: number;
  colour: "light" | "yellow" | "dark";
  place: "bottom" | "top";
  sounds: boolean;
  read: boolean;
}
export interface Settings {
  captions: Captions;
  text_size: number;
  contrast: boolean;
  /** null: no time limit */
  more_time: number | null;
  speech: number;
  simple: boolean;
  answer_by: ("voice" | "text" | "picture")[];
}
export interface Mine {
  settings: Settings;
  saved: boolean;
  kept: "account" | "browser";
}
export const STANDARD: Settings = {
  captions: { on: true, size: 1, colour: "light", place: "bottom", sounds: true, read: false },
  text_size: 1,
  contrast: false,
  more_time: 1,
  speech: 1,
  simple: false,
  answer_by: ["voice", "text", "picture"],
};
export const SIZES = [1, 1.25, 1.5, 2];
export const TIMES: (number | null)[] = [1, 1.5, 2, null];

/** account: the copy of what the service keeps for the person signed in; device: chosen in this browser without an account (sign-in page, UAvatar's own people). */
type From = "account" | "device";
interface State {
  settings: Settings;
  from: From;
  /** account: the person signed in belongs to a school, the service keeps his choice; browser: it stays in this browser */
  kept: "account" | "browser";
  /** the service has a row of his: "Back to the standard" deletes it */
  saved: boolean;
  /** true while a change waits to be sent */
  sending: boolean;
}
const KEPT = "uav-school-access";

const fresh = (): Settings => structuredClone(STANDARD);
/** Takes only what it knows from a copy in the browser: an old or broken copy never breaks the page. */
export function tidy(raw: unknown): Settings {
  const s = (raw && typeof raw === "object" ? raw : {}) as Partial<Settings>;
  const c = (s.captions && typeof s.captions === "object" ? s.captions : {}) as Partial<Captions>;
  const pick = <T,>(value: unknown, allowed: readonly T[], otherwise: T): T => (allowed.includes(value as T) ? (value as T) : otherwise);
  const yes = (value: unknown, otherwise: boolean) => (typeof value === "boolean" ? value : otherwise);
  const ways = Array.isArray(s.answer_by) ? s.answer_by.filter((w) => ["voice", "text", "picture"].includes(w)) : [];
  return {
    captions: { on: yes(c.on, true), size: pick(c.size, SIZES, 1), colour: pick(c.colour, ["light", "yellow", "dark"] as const, "light"), place: pick(c.place, ["bottom", "top"] as const, "bottom"),
      sounds: yes(c.sounds, true), read: yes(c.read, false) },
    text_size: pick(s.text_size, SIZES, 1),
    contrast: yes(s.contrast, false),
    more_time: pick(s.more_time, TIMES, 1),
    speech: pick(s.speech, [0.7, 0.85, 1], 1),
    simple: yes(s.simple, false),
    answer_by: ways.length ? [...new Set(ways)] : [...STANDARD.answer_by],
  };
}
export const same = (a: Settings, b: Settings) => JSON.stringify(tidy(a)) === JSON.stringify(tidy(b));

function read(): State {
  const plain: State = { settings: fresh(), from: "device", kept: "browser", saved: false, sending: false };
  try {
    const copy = JSON.parse(localStorage.getItem(KEPT) ?? "null");
    if (copy) return { ...plain, settings: tidy(copy.settings), from: copy.from === "account" ? "account" : "device" };
  } catch {
    // a browser that keeps nothing, or a broken copy
  }
  return plain;
}

let state = read();
const listeners = new Set<() => void>();

/** Onto the page, at once. */
function apply(s: Settings) {
  const root = document.documentElement.dataset;
  const set = (name: string, value: string | null) => (value === null ? delete root[name] : (root[name] = value));
  set("textSize", s.text_size === 1 ? null : String(s.text_size));
  set("contrast", s.contrast ? "" : null);
  set("simple", s.simple ? "" : null);
  set("moreTime", s.more_time === 1 ? null : s.more_time === null ? "none" : String(s.more_time));
  set("speech", s.speech === 1 ? null : String(s.speech));
  setSimpleWords(s.simple);
}
function keep() {
  try {
    if (state.from === "device" && same(state.settings, STANDARD)) localStorage.removeItem(KEPT);
    else localStorage.setItem(KEPT, JSON.stringify({ settings: state.settings, from: state.from }));
  } catch {
    // then it holds until the page is closed
  }
}
function put(next: Partial<State>) {
  state = { ...state, ...next };
  apply(state.settings);
  keep();
  listeners.forEach((l) => l());
}
apply(state.settings); // before the first picture of the page

export const useAccess = () => useSyncExternalStore((l) => (listeners.add(l), () => void listeners.delete(l)), () => state);
/** The help chosen now, for a page that needs it outside React. */
export const access = () => state.settings;

/** The copy of another account is wiped: the next person on a shared computer starts plain. One chosen on this device stays. */
const wipe = (): Partial<State> => (state.from === "account" ? { settings: fresh(), from: "device" } : {});
let waiting: ReturnType<typeof setTimeout> | undefined;
let asked = "";

/** The header asks once for every person (undefined: the sign-in page, nobody is signed in). The service's copy wins. */
export async function load(me: Me | undefined) {
  if (!me) {
    asked = "";
    put({ kept: "browser", saved: false, ...wipe() });
    return;
  }
  if (asked === me.uid) return;
  asked = me.uid;
  try {
    const mine = await call<Mine>("GET", "/access/mine");
    if (asked !== me.uid) return; // another person in the meantime
    if (mine.kept === "account" && mine.saved) put({ settings: tidy(mine.settings), from: "account", kept: "account", saved: true });
    else put({ kept: mine.kept, saved: false, ...wipe() });
  } catch {
    asked = ""; // asked again on the next page; until then the copy of this browser holds
  }
}

/** A change: on the page at once, in the service a moment later (one call for several quick changes). */
export function change(next: Settings, said?: { saved: string; failed: string }) {
  const account = state.kept === "account";
  put({ settings: tidy(next), from: account ? "account" : "device", sending: account });
  if (!account) return;
  clearTimeout(waiting);
  waiting = setTimeout(() => {
    const sent = state.settings;
    call<Mine>("PUT", "/access/mine", sent).then(
      () => {
        put({ saved: true, ...(same(sent, state.settings) && { sending: false }) });
        if (said) tell(said.saved);
      },
      () => {
        put({ sending: false });
        if (said) tell(said.failed, "bad");
      },
    );
  }, 500);
}

/** Back to the standard: in a school his row is deleted in the service. */
export async function standard() {
  clearTimeout(waiting);
  const account = state.kept === "account";
  put({ settings: fresh(), from: "device", sending: false });
  if (account) {
    await call<Mine>("DELETE", "/access/mine");
    put({ saved: false });
  }
}
