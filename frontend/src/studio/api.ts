/**
 * The service of the Avatar Trainer on this PC (trainer/service), behind the path /trainer of the Vite server.
 * This is the only file that talks to it. The types follow trainer/service/first_contract.json.
 */
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

const BASE = "/trainer";

export type State = "draft" | "checking" | "first_yes" | "training" | "second_yes" | "ready" | "stopped" | "failed";
/** One result: a picture, a voice or a clip. */
export interface Item {
  id: string;
  state: "missing" | "open" | "running" | "done" | "failed";
  /** For fileUrl(), or "" while there is none. */
  file: string;
  /** A stand-in of practice mode, not a real result. */
  practice: boolean;
  tries: number;
  /** Why it was made again, or "". */
  again: string;
  problem: string;
}
export interface Picture extends Item {
  text: string;
  from: "you" | "module";
}
export interface Voice extends Item {
  name: string;
  about: string;
}
export interface Clip extends Item {
  name: string;
  group: string;
}
export interface Step {
  id: string;
  name: string;
  state: "waiting" | "running" | "done";
  done: number;
  total: number;
}
export interface Run {
  for: "check" | "training";
  place: string;
  gpus: number;
  limit_inr: number | null;
  seconds: number;
  seconds_left: number;
  inr: number;
  /** Practice mode: the time and the rupees are examples, nothing is charged. */
  example: boolean;
}
export interface Avatar {
  id: string;
  name: string;
  person: "ai" | "real";
  look: "man" | "woman";
  state: State;
  /** Why it was stopped or failed. */
  reason: string;
  go_on: { call: "check" | "train"; say: string } | null;
  voice_words: string;
  /** The voice that I chose, or "". */
  voice: string;
  /** The signed form of a real person is there. */
  consent: boolean;
  practice: boolean;
  face: string;
  yes: { first: boolean; second: boolean };
  /** Parts of the present phase that still have to be made. */
  open: number;
  percent: number;
  steps: Step[];
  run: Run | null;
  /** What was really charged so far, without practice. */
  inr: number;
  pictures: Picture[];
  voices: Voice[];
  movements: Clip[];
  expressions: Clip[];
  notes: { at: string; kind: "info" | "again" | "lost"; say: string }[];
}
export type Short = Pick<Avatar, "id" | "name" | "state" | "practice" | "face" | "percent">;
export interface Estimate {
  gpus: number;
  seconds: number;
  inr: number;
}
export interface Place {
  id: string;
  name: string;
  ready: boolean;
  why: string;
  note: string;
  example: boolean;
  inr_per_hour: number;
  most_gpus: number;
  needs_limit: boolean;
  /** Step 2 of the avatar that was asked for, and its open training on 1 to 8 graphics cards. */
  check: Estimate | null;
  estimates: Estimate[];
}
export type Part = "pictures" | "voices" | "look" | "movements" | "expressions" | "voice" | "writing" | "questions";

/** The service said no; the message is for the page. Status 0: it does not answer at all. */
class Refused extends Error {
  status: number;
  constructor(status: number, say: string) {
    super(say);
    this.status = status;
  }
}
async function ask<T>(verb: string, path: string, send?: object): Promise<T> {
  const form = send instanceof FormData;
  const answer = await fetch(BASE + path, { method: verb, body: form ? send : send && JSON.stringify(send), headers: send && !form ? { "Content-Type": "application/json" } : undefined }).catch(() => null);
  if (answer?.status === 204) return undefined as T;
  const json = answer?.headers.get("Content-Type")?.startsWith("application/json") ? await answer.json() : null;
  if (answer?.ok && json) return json;
  throw json ? new Refused(answer!.status, json.error) : new Refused(0, "The service does not answer.");
}
function form(files: Record<string, File | Blob>, fields: Record<string, string> = {}) {
  const data = new FormData();
  Object.entries(fields).forEach(([name, value]) => data.append(name, value));
  Object.entries(files).forEach(([name, file]) => data.append(name, file, file instanceof File ? file.name : `${name}.png`));
  return data;
}

/* ---------- Calls. Every answer goes to the open page at once. ---------- */

const known = new Map<string, Avatar>();
const readers = new Set<() => void>();
const listen = (tell: () => void) => (readers.add(tell), () => void readers.delete(tell));
function keep(avatar: Avatar): Avatar {
  known.set(avatar.id, avatar);
  readers.forEach((tell) => tell());
  return avatar;
}
const post = async (id: string, what: string, send?: object) => keep(await ask<Avatar>("POST", `/avatars/${id}/${what}`, send));

export const create = async () => keep(await ask<Avatar>("POST", "/avatars", {}));
export const change = async (id: string, about: Partial<Pick<Avatar, "name" | "person" | "look" | "voice_words">>, consent?: File) =>
  keep(await ask<Avatar>("PATCH", `/avatars/${id}`, consent ? form({ consent }, about) : about));
export async function remove(id: string) {
  await ask<void>("DELETE", `/avatars/${id}`);
  known.delete(id);
}
export const addPhotos = (id: string, photos: Record<string, File | Blob>) => post(id, "photos", form(photos));
export const leaveOut = (id: string, place: string) => post(id, "photos", { leave_out: [place] });
/** Step 2: the missing pictures and four voices. */
export const makePictures = (id: string, place: string, limit_inr: number | null) => post(id, "check", { place, limit_inr });
export const firstYes = (id: string, voice: string) => post(id, "approve", { which: "first", voice });
export const secondYes = (id: string) => post(id, "approve", { which: "second" });
export const train = (id: string, place: string, gpus: number, limit_inr: number | null) => post(id, "train", { place, gpus, limit_inr });
/** Marks a part, or one item of it. The next run makes it again. */
export const again = (id: string, part: Part, item?: string, wrong?: string) => post(id, "again", { part, item, wrong });
export const stop = (id: string) => post(id, "stop");
export const fileUrl = (id: string, file: string) => file && `${BASE}/avatars/${id}/files/${file}`;

/** The eight photos of the sample avatar on this PC, for trying things out. */
export async function samplePhotos(places: readonly { id: string }[]): Promise<Record<string, Blob>> {
  const sample = await ask<Avatar>("GET", "/avatars/eitan");
  const files = sample.pictures.filter((p) => p.file && places.some((x) => x.id === p.id));
  return Object.fromEntries(await Promise.all(files.map(async (p) => [p.id, await (await fetch(fileUrl("eitan", p.file))).blob()])));
}

/* ---------- What the pages follow ---------- */

/** One avatar, live. "lost": the service does not answer now, and the page keeps on trying. "gone": the avatar was deleted. */
export function useAvatar(id: string) {
  const avatar = useSyncExternalStore(listen, () => known.get(id));
  const [link, setLink] = useState<"" | "lost" | "gone">("");
  useEffect(() => {
    if (!id) return setLink("");
    let events: EventSource, again = 0, over = false;
    const connect = () => {
      events = new EventSource(`${BASE}/avatars/${id}/events`);
      events.addEventListener("avatar", (e) => {
        setLink("");
        keep(JSON.parse(e.data));
      });
      events.addEventListener("gone", () => {
        events.close();
        known.delete(id);
        setLink("gone");
      });
      events.onerror = async () => {
        events.close(); // the browser itself does not try again after every kind of error
        const why = await ask("GET", `/avatars/${id}`).then(() => 200, (e: Refused) => e.status);
        if (over) return;
        setLink(why === 404 ? "gone" : why === 200 ? "" : "lost");
        if (why !== 404) again = window.setTimeout(connect, 1000);
      };
    };
    connect();
    return () => {
      over = true;
      events.close();
      clearTimeout(again);
    };
  }, [id]);
  return { avatar, link };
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

/** Prices, and time and cost of the open work of this avatar. */
export function usePlaces({ id, state, open }: Avatar) {
  const [places, setPlaces] = useState<Place[]>([]);
  useEffect(() => {
    let over = false;
    ask<Place[]>("GET", `/places?avatar=${id}`).then((p) => over || setPlaces(p), () => undefined);
    return () => void (over = true);
  }, [id, state, open]);
  return places;
}

/** For the buttons: runs calls, and keeps what the service says when it refuses. */
export function useCall() {
  const [say, setSay] = useState("");
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (act: () => Promise<unknown>) => {
    setBusy(true);
    setSay("");
    try {
      await act();
    } catch (e) {
      setSay((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, []);
  return { say, busy, run };
}
