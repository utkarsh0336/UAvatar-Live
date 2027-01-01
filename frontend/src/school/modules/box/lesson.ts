/**
 * A class on this device (task 9.4): the lesson with its steps, its board, his voice, his pictures, clips and films, loaded while the line is there. So a class that is open
 * goes on with his voice when the line is cut, and a page that is loaded again in the cut comes back at the right second.
 *
 * It lies in the Cache of the browser under the addresses of the service, and public/school-sw.js answers from it when the service cannot be reached. Nothing of a student
 * is in it but "this person has joined". It goes at the sign-out, and when somebody else signs in on this device.
 */
import type { Script, Session } from "../classroom/live";

export const STORE = "uav-school-class-1", AT = "x-uav-at", BASE = "/school-api/classroom/sessions";
/** The same address for two practice stand-ins in one browser is two things. */
export const keyOf = (path: string, as: string) => `${path}${as ? `?as=${encodeURIComponent(as)}` : ""}`;
const OWNER = "/uav-class-owner";

/** Every file that the screens may need, first what is needed most: his voice, then his pictures, then his movements, then the films. */
export function filesOf(script: Pick<Script, "steps" | "films" | "still" | "not_sure" | "teacher">): string[] {
  const clips = Object.entries(script.teacher.clips), poses = Object.values(script.teacher.poses);
  const all = [
    ...script.steps.map((s) => s.audio), script.not_sure.audio, ...poses, ...clips.map(([, file]) => file),
    ...clips.filter(([id]) => /^write/.test(id)).map(([, file]) => file.replace(/[^/]+$/, "clip.json")), // where his hand is in the film of his writing
    ...(script.films ?? []).map((f) => f.file),
  ];
  return [...new Set(all.filter(Boolean))];
}

const there = () => typeof caches !== "undefined";
async function open() {
  return there() ? caches.open(STORE).catch(() => undefined) : undefined;
}
const answer = (body: BodyInit, type: string) => new Response(body, { headers: { "content-type": type, [AT]: String(Date.now()) } });

/** Whose lessons lie here: another person's go before anything else is kept. */
export async function belongsTo(uid: string, as: string) {
  const store = await open(), owner = await store?.match(keyOf(OWNER, as));
  if (!store || (owner && (await owner.text()) === uid)) return;
  await wipe(as);
  await store.put(keyOf(OWNER, as), answer(uid, "text/plain")).catch(() => undefined);
}
export async function wipe(as: string) {
  const store = await open();
  for (const key of (await store?.keys()) ?? []) if ((new URL(key.url).searchParams.get("as") ?? "") === as) await store!.delete(key);
}

/** The lesson as it stands at this moment, with its clock: what a page that is loaded again in a cut begins with. */
export async function remember(session: Session, as: string) {
  const store = await open();
  await store?.put(keyOf(`${BASE}/${session.id}`, as), answer(JSON.stringify(session), "application/json")).catch(() => undefined);
}

export interface Loaded {
  have: number;
  of: number;
}
/**
 * Loads the lesson with all its files, one after the other, so that the class that runs is not disturbed. `go()` says whether it may go on (no line, a weak line, the page was left).
 * What is there already is not loaded again. A file that the service does not have is left out: the screens do without it online too.
 */
export async function load(session: string, script: Script, as: string, go: () => boolean, tell: (l: Loaded) => void): Promise<Loaded> {
  const store = await open(), files = filesOf(script), done: Loaded = { have: 0, of: files.length };
  if (!store) return done;
  const headers: HeadersInit = as ? { "X-Stand-In": as } : {};
  await store.put(keyOf(`${BASE}/${session}/script`, as), answer(JSON.stringify(script), "application/json")).catch(() => undefined);
  for (const file of files) {
    const path = `${BASE}/${session}/teacher/${file}`, key = keyOf(path, as);
    if (!(await store.match(key).catch(() => undefined))) {
      if (!go()) return done;
      try {
        const got = await fetch(path, { headers, priority: "low" } as RequestInit);
        if (got.ok) await store.put(key, answer(await got.blob(), got.headers.get("content-type") ?? "application/octet-stream"));
        else if (got.status !== 404) return done;
      } catch {
        return done; // the line, or the disk of the browser: what is here stays
      }
    }
    done.have++;
    tell({ ...done });
  }
  return done;
}
