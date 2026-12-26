/**
 * The service of the Avatar Trainer on this PC (trainer/service), behind the path /trainer of the Vite server. This is the only file that talks to it.
 * The types come from its contract: `python -m trainer contract` makes contract.ts from trainer/contract/openapi.json.
 */
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { components } from "./contract";

type Contract = components["schemas"];
export type Avatar = Contract["Avatar"];
export type Short = Contract["Short"];
export type State = Contract["State"];
export type Phase = Contract["Phase"];
export type Photo = Contract["Photo"];
export type Upload = Contract["Upload"];
export type Result = Contract["Result"];
export type Clip = Contract["Clip"];
export type Step = Contract["Step"];
export type Part = Contract["Part"];
export type PartId = Contract["PartId"];
export type Cost = Contract["Cost"];
export type Place = Contract["Place"];
export type PlaceId = Contract["PlaceId"];
export type Event = Contract["Event"];
export type Lesson = Contract["Lesson"];
export type LessonStep = Contract["LessonStep"];
export type Problem = Contract["Problem"];

const BASE = "/trainer";

/** The service said no, with one sentence and one button for the page. Status 0: it did not answer at all. */
class Refused extends Error {
  status: number;
  problem: Problem;
  constructor(status: number, problem: Problem) {
    super(problem.say);
    this.status = status;
    this.problem = problem;
  }
}
const SILENT = "The service on this PC does not answer.";
const BROKEN = "The connection broke off during the upload. What you don't see on this page has to be added again.";

async function ask<T>(verb: string, path: string, send?: object): Promise<T> {
  const form = send instanceof FormData;
  const answer = await fetch(BASE + path, { method: verb, body: form ? send : send && JSON.stringify(send), headers: send && !form ? { "Content-Type": "application/json" } : undefined }).catch(() => null);
  if (answer?.status === 204) return undefined as T;
  const json = answer?.headers.get("Content-Type")?.startsWith("application/json") ? await answer.json().catch(() => null) : null;
  if (answer?.ok && json) return json;
  const files = form && [...send.values()].some((v) => v instanceof File);
  throw json?.say ? new Refused(answer!.status, json) : new Refused(0, { say: files ? BROKEN : SILENT, do: "", button: "" });
}
function form(fields: Record<string, string | boolean | File | undefined>) {
  const data = new FormData();
  for (const [name, value] of Object.entries(fields)) if (value !== undefined) data.append(name, value instanceof File ? value : String(value));
  return data;
}

/* ---------- Calls. Every answer goes to the open page at once. ---------- */

const known = new Map<string, Avatar>();
const readers = new Set<() => void>();
const listen = (tell: () => void) => (readers.add(tell), () => void readers.delete(tell));
/** An answer that was on its way for longer never takes the place of a newer one. */
function keep(avatar: Avatar): Avatar {
  const old = known.get(avatar.id);
  if (!old || Date.parse(avatar.changed) >= Date.parse(old.changed)) {
    known.set(avatar.id, avatar);
    readers.forEach((tell) => tell());
  }
  return avatar;
}
const read = (id: string) => ask<Avatar>("GET", `/avatars/${id}`);
const post = async (id: string, what: string, send?: object) => keep(await ask<Avatar>("POST", `/avatars/${id}/${what}`, send));

/** The empty drafts that this window made: only these are used again. Two windows that start a new avatar at the same time never share one. */
const MADE_HERE = "uavatar-trainer-made-here";
const madeHere = (): string[] => {
  try {
    return JSON.parse(sessionStorage.getItem(MADE_HERE) ?? "[]");
  } catch {
    return [];
  }
};

/** A new avatar. An empty draft that this window made before is used again. */
export async function create(there: Short[] = []) {
  const mine = madeHere();
  for (const { id } of there.filter((a) => mine.includes(a.id) && a.state === "draft" && !a.name && !a.face)) {
    const a = await read(id).catch(() => undefined); // another window may have deleted it
    if (a && !a.photos.length && !a.consent && a.person === "ai") return keep(a);
  }
  const made = await ask<Avatar>("POST", "/avatars", form({ name: "" }));
  sessionStorage.setItem(MADE_HERE, JSON.stringify([...mine.slice(-20), made.id]));
  return keep(made);
}
export type About = Partial<Pick<Avatar, "name" | "person" | "look" | "voice_words">> & { rented?: boolean; consent?: File };
export const change = async (id: string, about: About) => keep(await ask<Avatar>("PATCH", `/avatars/${id}`, form(about)));
/** Everything of it goes. The name has to be typed. */
export async function remove(id: string, name: string) {
  await ask<void>("DELETE", `/avatars/${id}`, { name });
  known.delete(id);
}

/** Every file gets an answer of its own: its place, and what is wrong with it. One photo for one `place` replaces what is there; "": the service finds the places. */
export async function addPhotos(id: string, files: File[], place = "") {
  const data = form({ place });
  files.forEach((file) => data.append("files", file));
  const came = await ask<Upload[]>("POST", `/avatars/${id}/photos`, data);
  keep(await read(id));
  return came;
}
export const movePhoto = async (id: string, photo: string, place: string) => keep(await ask<Avatar>("PATCH", `/avatars/${id}/photos/${photo}`, { place }));
export const deletePhoto = async (id: string, photo: string) => keep(await ask<Avatar>("DELETE", `/avatars/${id}/photos/${photo}`));
/** The photos of the sample avatar on this PC, for trying things out. */
export async function samplePhotos(sample: string, places: readonly string[]): Promise<File[]> {
  const wanted = (await read(sample)).pictures.filter((p) => p.file && places.includes(p.id));
  return Promise.all(wanted.map(async (p) => new File([await (await fetch(fileUrl(sample, p.file))).blob()], `${p.id}.png`)));
}

/** Where a run works, on how many graphics cards, and where it stops by itself. */
export interface How {
  place: PlaceId;
  gpus: number;
  limit_inr: number | null;
}
/** Step 2: the missing pictures and four voices. */
export const makePictures = (id: string, { place, limit_inr }: How) => post(id, "check", { place, limit_inr });
export const train = (id: string, how: How) => post(id, "train", how);
export const goOn = (id: string, how: How) => post(id, "go-on", how);
export const stop = (id: string) => post(id, "stop");
export const firstYes = (id: string, voice: string) => post(id, "approve", { which: "first", voice });
export const secondYes = (id: string) => post(id, "approve", { which: "second" });
/** My word on a part, or on single items of it. "again" only marks them: the next run makes them. */
export const judge = (id: string, part: PartId, word: Part["word"], items: string[] = [], wrong = "") => post(id, "verdict", { part, word, items, wrong, start: false });
/** My word on one picture or pose, for example "poses/ready". "again" only marks it, beside what is marked already. */
export const lookAt = (id: string, item: string, word: Result["word"], wrong = "") => post(id, "look", { item, word, wrong });

export const fileUrl = (id: string, file: string) => file && `${BASE}/avatars/${id}/files/${file}`;

/* ---------- What the pages follow ---------- */

/**
 * One avatar, live. `link` is "lost" while the service does not answer: the page keeps on trying, and then shows how things stand.
 * "gone": the avatar was deleted, here or in another window. `news`: the last sentences of the service, the newest last.
 */
export function useAvatar(id: string) {
  const avatar = useSyncExternalStore(listen, () => known.get(id));
  const [link, setLink] = useState<"" | "lost" | "gone">("");
  const [news, setNews] = useState<Event[]>([]);
  useEffect(() => {
    setLink("");
    setNews([]);
    if (!id) return;
    let events: EventSource, timer = 0, over = false, first = true, wanted = false, busy = false;
    const refresh = async () => {
      const now = await read(id);
      if (over) return;
      if (first) known.delete(id); // what this page still knows from earlier may come from another time
      first = false;
      keep(now);
    };
    /** After an event: at most twice a second, and one question after the other. */
    const look = async () => {
      wanted = true;
      if (busy) return;
      busy = true;
      while (wanted && !over) {
        wanted = false;
        await refresh().catch(() => undefined); // the events notice a lost connection themselves
        await new Promise((r) => setTimeout(r, 500));
      }
      busy = false;
    };
    const connect = () => {
      events = new EventSource(`${BASE}/avatars/${id}/events`);
      events.onmessage = ({ data }) => {
        const event: Event = JSON.parse(data);
        if (event.kind === "gone") {
          events.close();
          known.delete(id);
          return setLink("gone");
        }
        setLink("");
        if (event.say) setNews((old) => (old.some((e) => e.id === event.id) ? old : [...old, event].slice(-20)));
        void look();
      };
      events.onerror = async () => {
        events.close(); // the browser itself does not try again after every kind of error
        const why = await refresh().then(() => 200, (e: Refused) => e.status);
        if (over) return;
        setLink(why === 404 ? "gone" : why === 200 ? "" : "lost");
        if (why !== 404) timer = window.setTimeout(connect, 1000);
      };
    };
    connect();
    return () => {
      over = true;
      events.close();
      clearTimeout(timer);
    };
  }, [id]);
  return { avatar, link, news };
}

/** All avatars of this PC, asked for again every two seconds. `list` is empty until the first answer. */
export function useAvatars() {
  const [found, setFound] = useState<{ list?: Short[]; lost: boolean }>({ lost: false });
  useEffect(() => {
    let timer = 0, over = false;
    const look = async () => {
      const list = await ask<Short[]>("GET", "/avatars").catch(() => undefined);
      if (over) return;
      setFound((now) => ({ list: list ?? now.list, lost: !list }));
      timer = window.setTimeout(look, 2000);
    };
    void look();
    return () => {
      over = true;
      clearTimeout(timer);
    };
  }, []);
  return found;
}

/** One answer of the service, asked for again when `when` changes. undefined: there is none, or it is on its way. */
function useAnswer<T>(path: string, when = "") {
  const [answer, setAnswer] = useState<T>();
  useEffect(() => {
    let timer = 0, over = false;
    const look = () =>
      ask<T>("GET", path).then(
        (a) => over || setAnswer(a),
        (e: Refused) => {
          if (!over && !e.status) timer = window.setTimeout(look, 1000); // the service did not answer: it may come back
        },
      );
    if (path) void look();
    return () => {
      over = true;
      clearTimeout(timer);
    };
  }, [path, when]);
  return answer;
}
/** Where jobs can run: price, ready or why not, and time and cost of the open work of this avatar. */
export const usePlaces = ({ id, changed }: Avatar) => useAnswer<Place[]>(`/places?avatar=${id}`, changed);
/** The sample lesson of an avatar, and the address of its sounds. */
export function useLesson({ id, others }: Avatar) {
  const { file = "", practice = false } = others.find((r) => r.id === "lesson") ?? {};
  const lesson = useAnswer<Lesson>(file && `/avatars/${id}/files/${file}`);
  return lesson && { ...lesson, practice, url: (sound: string) => fileUrl(id, file.replace(/[^/]+$/, sound)) };
}

/**
 * For the buttons: runs calls, and keeps what the service says when it refuses. `once` does nothing while a call is on its way: for what a second press must not do again.
 * Such a button gets `aria-disabled` meanwhile, not `disabled`: with that it would lose the focus, and the Tab key would hang on it until the answer comes.
 */
export function useCall() {
  const [problem, setProblem] = useState<Problem | null>(null);
  const [busy, setBusy] = useState(false);
  const on = useRef(0);
  const run = useCallback(async (act: () => Promise<unknown>) => {
    on.current++;
    setBusy(true);
    setProblem(null);
    try {
      await act();
    } catch (e) {
      setProblem(e instanceof Refused ? e.problem : { say: `This page has a mistake: ${(e as Error).message}`, do: "", button: "" });
    } finally {
      setBusy(--on.current > 0);
    }
  }, []);
  const once = useCallback(async (act: () => Promise<unknown>) => {
    if (!on.current) await run(act);
  }, [run]);
  return { problem, busy, run, once };
}
