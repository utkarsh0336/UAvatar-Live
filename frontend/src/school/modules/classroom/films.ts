/** Which film of him belongs to a second of the lesson. Worked out from the lesson alone, without a browser (films.test.ts). */
import type { Filmed, Script, Step } from "./live";

/** The camera is fixed for the whole lesson: no cuts, no second camera, no zoom (the owner, 29 December 2026). So only films of him beside the board are shown, none of head and chest. */
const beside = (script: Script): Filmed[] => (script.films ?? []).filter((f) => !f.near);
export interface Seen {
  film: Filmed;
  second: number;
}
/** The next film begins in the middle of the pause before its sentence, but at most so long before it. */
const EARLY = 0.25;
/** So long the last picture of a film may stay. */
const STAYS = 0.6;

/**
 * What is seen of a lesson in which module 1 has filmed him: his films where he speaks to the class. null: he is seen as without films, where he writes and where
 * nobody filmed him. He never leaves the picture.
 */
export function seenAt(script: Script, t: number): Seen | null {
  const { steps } = script, films = beside(script), i = steps.filter((s) => s.start <= t).length - 1, step = steps[i], next = steps[i + 1];
  if (!films.length || !step) return null;
  const of = (s: Step, second: number): Seen | null => {
    const film = films.find((f) => f.id === s.film);
    return film && second <= film.seconds + STAYS ? { film, second: Math.min(second, film.seconds) } : null;
  };
  if (next?.say && next.film !== step.film && next.start - t <= Math.min(EARLY, (next.start - step.start - step.seconds) / 2)) return of(next, (next.film_at ?? 0) + t - next.start);
  if (!step.say && i > 0 && steps[i - 1].film) return of(steps[i - 1], (steps[i - 1].film_at ?? 0) + t - steps[i - 1].start); // without words (a new page): he goes on looking at the class
  return step.say ? of(step, (step.film_at ?? 0) + t - step.start) : null;
}

/** The same for a sentence of an answer: its film, found by the words. */
export function seenSaying(script: Script, text: string, second: number): Seen | null {
  for (const film of beside(script))
    for (const s of film.sentences)
      if (s.text.trim() === text.trim() && film.what === "speak") return { film, second: Math.min(film.seconds, s.at + second) };
  return null;
}

/** The films that begin in the next seconds, each with the second at which it does: they are made ready before their time. */
export function filmsSoon(script: Script, t: number, seconds = 12): { film: Filmed; second: number }[] {
  const out: { film: Filmed; second: number }[] = [];
  for (const s of script.steps) {
    const film = beside(script).find((f) => f.id === s.film);
    if (film && s.start > t - 0.01 && s.start < t + seconds && !out.some((o) => o.film === film)) out.push({ film, second: Math.max(0, (s.film_at ?? 0) - 0.18) });
  }
  return out;
}
