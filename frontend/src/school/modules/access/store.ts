import { useSyncExternalStore } from "react";
import { call } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { setSimpleWords } from "../../kit/texts";
import { tell } from "../../kit/ui";
import { keeper, type Mine, type Part, type Settings } from "./help";

/**
 * Module 8: the help each person chose, on the whole page at once, through <html>:
 *   data-text-size="1.25" | "1.5" | "2"   the text, and with it every space, grows (all sizes of the website are in rem)
 *   data-contrast                         high contrast in the colours of the website
 *   data-simple                           simple mode: simpler words where a module gives them, fewer things, larger buttons, no movement
 *   data-more-time="1.5" | "2" | "none"   more time: the kit's messages stay longer; other modules may read it, the service has access.time_for
 *   data-captions="off" | "large"         no captions; or captions of 150 % and more: a small stage writes them under his picture, not over it
 *   data-captions-place="top"             captions above, also while he says nothing
 *   data-speech="0.85" | "0.7"            slower speech, for a page that plays his voice
 * and, each time the service has taken a change, the event "uav-access-saved" on window (a quiz that runs asks for its clock again).
 * How it is kept, and that it never reaches the next person on the same computer: help.ts.
 */
export { SIZES, SPEEDS, STANDARD, TIMES, same, type Captions, type Part, type Settings } from "./help";

/** Onto the page, at once. */
function show(s: Settings) {
  const root = document.documentElement.dataset;
  const set = (name: string, value: string | null) => (value === null ? delete root[name] : (root[name] = value));
  set("textSize", s.text_size === 1 ? null : String(s.text_size));
  set("contrast", s.contrast ? "" : null);
  set("simple", s.simple ? "" : null);
  set("moreTime", s.more_time === 1 ? null : s.more_time === null ? "none" : String(s.more_time));
  set("captions", !s.captions.on ? "off" : s.captions.size >= 1.5 ? "large" : null);
  set("captionsPlace", s.captions.place === "top" ? "top" : null);
  set("speech", s.speech === 1 ? null : String(s.speech));
  setSimpleWords(s.simple);
}

/** The words of the message after saving, in the language of the panel that was used last. */
let words: { saved: string; failed: string } | undefined, quiet: ReturnType<typeof setTimeout> | undefined;
const kept = keeper({
  call: (method, uid, body) => {
    const who = encodeURIComponent(uid);
    return method === "GET" ? call<Mine>("GET", "/access/mine") : method === "PATCH" ? call<Mine>("PATCH", `/access/mine?who=${who}`, body) : call<Mine>("DELETE", `/access/mine?who=${who}`);
  },
  tab: () => sessionStorage,
  browser: () => localStorage,
  show,
  told: (done) => {
    if (done) window.dispatchEvent(new Event("uav-access-saved"));
    clearTimeout(quiet);
    if (words) quiet = setTimeout(() => (words && tell(done ? words.saved : words.failed, done ? "good" : "bad"), (words = undefined)), done ? 500 : 0); // one message for several quick changes
  },
});
window.addEventListener("online", () => kept.line());
window.addEventListener("uav-leaving", (e) => (e as CustomEvent<Promise<unknown>[]>).detail.push(kept.leaves()));
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && kept.look());
for (const sign of ["pointerdown", "keydown"]) window.addEventListener(sign, () => kept.used(), { passive: true });

export const useAccess = () => useSyncExternalStore(kept.listen, kept.now);
/** The header says who sits here; undefined: the sign-in page, nobody is signed in. */
export const load = (me: Me | undefined) => kept.sits(me?.uid ?? null);
/** A change: only what is new. On the page at once, in the service as soon as it answers. */
export function change(part: Part, said: { saved: string; failed: string }) {
  words = said;
  kept.change(part);
}
/** Back to the standard: in a school his row is deleted in the service. */
export function standard(said: { saved: string; failed: string }) {
  words = said;
  kept.standard();
}
