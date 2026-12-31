import type { Line } from "./Written";

/** A lesson in writing, as GET /st/things gives it. */
export interface Thing {
  id: string;
  title: string;
  subject: string;
  language: string;
  direction: "ltr" | "rtl";
  teacher: string;
  day: string;
  steps: Line[];
}
/** What a student keeps for days without internet: only the words of a lesson, in this browser, for this person. No sound, no picture, no answer. */
const place = (uid: string) => `uav-st-things-${uid}`;
export function keptThings(uid: string): Thing[] {
  try {
    return JSON.parse(localStorage.getItem(place(uid)) ?? "[]") as Thing[];
  } catch {
    return [];
  }
}
function put(uid: string, things: Thing[]): boolean {
  try {
    localStorage.setItem(place(uid), JSON.stringify(things));
    return true;
  } catch {
    return false; // the browser keeps nothing, or it is full
  }
}
export const keepThing = (uid: string, thing: Thing) => put(uid, [thing, ...keptThings(uid).filter((x) => x.id !== thing.id)]);
export const dropThing = (uid: string, id: string) => put(uid, keptThings(uid).filter((x) => x.id !== id));
