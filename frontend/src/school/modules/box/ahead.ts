/**
 * What a student reads and answers at home, loaded before (task 9.4): the list of quizzes, the questions of the open ones, and the lessons in writing. It lies in the same store as the
 * open lesson (lesson.ts), for this person only, and goes with it at the sign-out. public/school-sw.js answers from it when the service cannot be reached; the answers wait in the outbox.
 * A quiz with a time limit is not among them: its clock is started by the school.
 */
import { AT, keyOf, STORE } from "./lesson.ts";

const LISTS = ["/learning/quizzes", "/st/things", "/classroom/mine"], CALLS = "/school-api";
interface Open {
  id: string;
  state: string;
  place: string;
  minutes?: number | null;
  sent?: boolean;
}
/** Which quizzes can be answered without a line: open, for at home, not handed in, and without a time limit. */
export const quizzesAhead = (all: Open[]) => all.filter((q) => q.state === "open" && q.place === "home" && !q.minutes && !q.sent).map((q) => `/learning/quizzes/${q.id}/play`);

export interface Ahead {
  quizzes: number;
  lessons: number;
}
/** Loads it. undefined: this browser keeps nothing, or the line broke; what was here before stays. */
export async function loadAhead(as: string): Promise<Ahead | undefined> {
  if (typeof caches === "undefined") return;
  const store = await caches.open(STORE), headers: HeadersInit = as ? { "X-Stand-In": as } : {};
  const one = async (path: string) => {
    const said = await fetch(CALLS + path, { headers, priority: "low" } as RequestInit);
    if (!said.ok) throw new Error(String(said.status));
    const text = await said.text();
    await store.put(keyOf(CALLS + path, as), new Response(text, { headers: { "content-type": "application/json", [AT]: String(Date.now()) } }));
    return JSON.parse(text) as unknown;
  };
  try {
    const [quizzes, lessons] = await Promise.all(LISTS.map(one)), want = quizzesAhead(quizzes as Open[]);
    for (const path of want) await one(path);
    for (const key of await store.keys()) { // a quiz that is over goes
      const { pathname, searchParams } = new URL(key.url);
      if (/\/learning\/quizzes\/[^/]+\/play$/.test(pathname) && (searchParams.get("as") ?? "") === as && !want.includes(pathname.slice(CALLS.length))) await store.delete(key);
    }
    return { quizzes: want.length, lessons: (lessons as unknown[]).length };
  } catch {
    return undefined;
  }
}
