/** What the page of the student shows of a lesson and of each answer. Pure, so that node --test can try it. */
import type { Kept } from "./outbox.ts";

export interface Lesson {
  id: string;
  class_name: string;
  ended_at: string | null;
}
export interface Arrived {
  id: string;
  session_id: string | null;
  question: string;
  choice: number;
  came_at: string;
  /** given after the end of this lesson: kept, but not counted in it */
  after: string | null;
}
export interface Questions {
  lesson: Lesson | null;
  ended: Lesson | null;
  questions: { code: string; choices: number }[];
  mine: Arrived[];
}
/** The lesson on the page. over: it has ended, and its answers stay to be seen until the student goes on without it. */
export interface Shown {
  id: string;
  class_name: string;
  over: boolean;
  ended_at: string | null;
}

export const RECENT = 10 * 60_000;
/**
 * The lesson that the page asks about: the one it shows, or one that has not been shown although answers belong to it. That happens when the page was opened before
 * the lesson and the line was cut meanwhile: the service put the answers into the lesson by their time.
 */
export function asksFor(shown: Shown | null, last: Questions | null, here: Kept[], done: string[], now: number): string | null {
  if (shown) return shown.id;
  const waits = here.find((k) => k.session_id && !k.refused && !done.includes(k.session_id));
  if (waits) return waits.session_id;
  const newest = last?.mine[0];
  return newest?.session_id && !done.includes(newest.session_id) && now - new Date(newest.came_at).getTime() < RECENT ? newest.session_id : null;
}

/** What the service said now changes the lesson on the page: a lesson that runs is shown at once, one that has ended stays as ended. */
export function nextShown(shown: Shown | null, said: Questions): Shown | null {
  if (said.lesson) return { id: said.lesson.id, class_name: said.lesson.class_name, over: false, ended_at: null };
  if (said.ended) return { id: said.ended.id, class_name: said.ended.class_name, over: true, ended_at: said.ended.ended_at };
  return shown && { ...shown, over: true };
}

export type State =
  | { is: "saved" | "after" | "waits" | "on_way"; choice: number }
  | { is: "refused"; choice: number; piece: Kept }
  | { is: "open" };
/** `since`: without a lesson, what arrived before this moment is an earlier try and no longer stands on the page. One question: saved in the school, kept on this device, refused, on its way, or still open. */
export function stateOf(question: string, shown: Shown | null, arrived: Arrived[], here: Kept[], given: { id: string; question: string; choice: number }[], since = 0): State {
  const lesson = shown?.id ?? null, of = arrived.filter((a) => a.question === question && (shown || new Date(a.came_at).getTime() > since));
  const there = of.find((a) => a.session_id === lesson);
  if (there) return { is: "saved", choice: there.choice };
  // an answer that the page kept before it knew of the lesson waits too: the service will say to which lesson it belongs
  const waits = here.find((k) => k.question === question && !k.refused && (k.session_id === lesson || !k.session_id));
  if (waits) return { is: "waits", choice: waits.answer.choice as number };
  const after = lesson && of.find((a) => a.after === lesson);
  if (after) return { is: "after", choice: after.choice };
  const no = here.find((k) => k.question === question && !!k.refused && k.session_id === lesson);
  if (no) return { is: "refused", choice: no.answer.choice as number, piece: no };
  // between the moment the device lets it go and the moment the list of the service shows it
  const way = given.find((g) => g.question === question && !arrived.some((a) => a.id === g.id) && !here.some((k) => k.id === g.id));
  return way ? { is: "on_way", choice: way.choice } : { is: "open" };
}
