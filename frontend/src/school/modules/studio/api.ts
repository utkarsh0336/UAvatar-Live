import { useCallback, useEffect, useRef, useState } from "react";
import { call, Refused, standIn } from "../../kit/api";
import type { Language } from "../../kit/texts-core";

/** What the service of the studio gives (school/modules/studio/api.py). The pictures, voices and clips lie in module 1 and come through the school. */
export type State = "draft" | "checking" | "first_yes" | "training" | "second_yes" | "ready" | "stopped" | "failed";
export type { Language };
export interface Mine {
  id: string;
  name: string;
  language: Language;
  speed: number;
  person: "ai" | "real";
  state: State;
  percent: number;
  face: string;
  practice: boolean;
  created_at: string;
  waiting: boolean;
  /** Empty while the Avatar Trainer does not run: only module 1 knows it. */
  look: "man" | "woman" | "";
}
export interface Shelf {
  avatars: Mine[];
  trainer: boolean;
  practice: boolean;
}
export interface Made {
  id: string;
  name: string;
  file: string;
  preview: string;
  practice: boolean;
}
export interface Voice extends Made {
  about: string;
  says: string;
}
export interface Photo {
  id: string;
  place: string;
  file: string;
  problem: string;
  /** What is wrong, as problem.<code> in the language of the person; problem is module 1's English sentence and never shown. */
  code: string;
  n: number | null;
  /** Did the checks that make a photo good really run? */
  checked: boolean;
  checks: { name: string; ok: boolean | null; say: string }[];
}
export interface Detail extends Mine {
  /** False: the Avatar Trainer (module 1) does not run. Then this holds only what the school itself knows; the pictures, voices and movements come back with it. */
  trainer: boolean;
  /** Its row among the avatars of the school. null: an avatar of UAvatar itself, which is in no school yet. */
  avatar_id: string | null;
  /** Only for an avatar of UAvatar itself: its name in the knowledge admin (module 4), to attach lessons to it. */
  known_as: string;
  voice_words: string;
  clothes: string;
  voice: string;
  first_yes: boolean;
  consent_at: string | null;
  rented: boolean;
  seconds_left: number | null;
  working: string[];
  problem: string;
  /** Why module 1 stopped, as a code: the page says it in the language of the person. */
  stopped: { code: string; done: number | null; of: number | null } | null;
  photos: Photo[];
  pictures: Made[];
  voices: Voice[];
  poses: Made[];
  clips: Made[];
  expressions: Made[];
  sound: string;
  parts: { id: string; word: string; state: string }[];
  lessons: { name: string; subject: string; grade: number | null; language: string; version: string }[];
  request: { id: string; place: string; state: "waiting" | "yes" | "no" | "withdrawn"; asked_at: string; answer: string; open: boolean; used_up: boolean } | null;
  stand_in: boolean;
  /** Can a class or a lesson choose it? */
  in_use: boolean;
  may_use: boolean;
}
export interface Upload {
  file: string;
  ok: boolean;
  /** Stored, perhaps with a problem: then it is red in the list of photos, not "not taken". */
  taken: boolean;
  problem: string;
  code: string;
  n: number | null;
}
export const RUNNING: State[] = ["checking", "training"];

/** Asks again and again while `on`, as long as the page is open: module 1 works on something, or it is not running and may come back. */
export function useAgain(on: boolean | undefined, again: () => void, ms: number) {
  useEffect(() => {
    if (!on) return;
    const every = window.setInterval(again, ms);
    return () => window.clearInterval(every);
  }, [on, again, ms]);
}
export const AWAY = 10_000; // how often a page looks whether the Avatar Trainer is back

/** One avatar, loaded again every two seconds while module 1 works on it. `set` takes the answer of an action. */
export function useAvatar(id: string) {
  const [data, setData] = useState<Detail>();
  const [error, setError] = useState<Refused>();
  const turn = useRef(0), known = useRef(false);
  const load = useCallback(() => {
    const mine = ++turn.current;
    // The first time it asks the own list: an avatar of somebody else is then simply not there, without a refused call in the console.
    const first = known.current ? Promise.resolve() : call<Shelf>("GET", "/studio/avatars").then((s) => {
      if (!s.avatars.some((a) => a.id === id)) throw new Refused(404, { say: "This avatar does not exist.", do: "", code: "no_avatar" });
      known.current = true;
    });
    first.then(() => call<Detail>("GET", `/studio/avatars/${id}`)).then(
      (d) => mine === turn.current && (setData(d), setError(undefined)),
      (e: Refused) => mine === turn.current && setError(e),
    );
  }, [id]);
  useEffect(load, [load]);
  useAgain(data?.trainer && RUNNING.includes(data.state), load, 2000);
  useAgain(data && !data.trainer, load, AWAY);
  const set = useCallback((d: Detail) => (turn.current++, setData(d), setError(undefined)), []);
  return { data, error, load, set };
}

/** A file of the own avatar as an address for <img>, <audio> and <video>: it is fetched with the person who asks, as every call. Paths of module 1 never change, so each is fetched once. */
const kept = new Map<string, Promise<string>>();
export type From = "avatars" | "queue" | "example";
export function fileOf(avatar: string, path: string, from: From = "avatars"): Promise<string> {
  const key = `${avatar}/${path}`;
  if (!kept.has(key)) {
    const got = fetch(from === "example" ? `/school-api/studio/example/files/${path}` : `/school-api/studio/${from}/${avatar}/files/${path}`, { headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {}, credentials: "same-origin" }).then((r) => {
      if (!r.ok) throw new Error(String(r.status));
      return r.blob().then((b) => URL.createObjectURL(b));
    });
    got.catch(() => kept.delete(key));
    kept.set(key, got);
  }
  return kept.get(key)!;
}
export function forget(avatar: string) {
  for (const [key, url] of kept) if (key.startsWith(`${avatar}/`)) (kept.delete(key), url.then(URL.revokeObjectURL, () => undefined));
}
export function useFile(avatar: string, path: string, from: From = "avatars"): string | undefined {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    let here = true;
    setUrl(undefined);
    if (path) fileOf(avatar, path, from).then((u) => here && setUrl(u), () => undefined);
    return () => void (here = false);
  }, [avatar, path, from]);
  return url;
}

/** Module 1's example avatar, Eitan: an adult made by AI that everybody who may make avatars sees. */
export interface Example {
  /** False: the Avatar Trainer (module 1) does not run. */
  trainer: boolean;
  /** False: there is no example to show now, and everything below is empty. */
  there: boolean;
  id: string;
  name: string;
  face: string;
  photos: { id: string; place: string; file: string }[];
  pictures: Made[];
  clips: Made[];
  sound: string;
  movements: number;
  made: number;
  passed: number;
  again: number;
}

/** Module 1's names are English. One clip stands for its group, and that need not be the first of it: "listen_3" is called as "listen_1" is. */
export const clipName = (t: (key: string) => string, clip: Made) =>
  [clip.id, clip.id.replace(/_\d+$/, "_1")].map((id) => [`studio.clip.${id}`, t(`studio.clip.${id}`)]).find(([key, said]) => key !== said)?.[1] ?? clip.name;
