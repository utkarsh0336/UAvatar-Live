import { useCallback, useEffect, useRef, useState } from "react";
import { call, Refused, standIn } from "../../kit/api";

/** What the service of the studio gives (school/modules/studio/api.py). The pictures, voices and clips lie in module 1 and come through the school. */
export type State = "draft" | "checking" | "first_yes" | "training" | "second_yes" | "ready" | "stopped" | "failed";
export type Language = "en" | "he" | "ar";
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
  checks: { name: string; ok: boolean | null; say: string }[];
}
export interface Detail extends Mine {
  avatar_id: string;
  look: "man" | "woman";
  voice_words: string;
  voice: string;
  first_yes: boolean;
  consent_at: string | null;
  rented: boolean;
  seconds_left: number | null;
  working: string[];
  problem: string;
  photos: Photo[];
  pictures: Made[];
  voices: Voice[];
  poses: Made[];
  clips: Made[];
  expressions: Made[];
  sound: string;
  parts: { id: string; word: string; state: string }[];
  lessons: { name: string; subject: string; grade: number | null; language: string; version: string }[];
  request: { id: string; place: string; state: "waiting" | "yes" | "no" | "withdrawn"; asked_at: string; answer: string } | null;
  stand_in: boolean;
}
export interface Upload {
  file: string;
  ok: boolean;
  problem: string;
}
export const RUNNING: State[] = ["checking", "training"];

/** A form with files, with its progress: the kit's call() sends only JSON. 0 to 1 goes to `progress` while it is sent. */
export function send<T>(path: string, form: FormData, progress?: (part: number) => void): Promise<T> {
  return new Promise((done, failed) => {
    const x = new XMLHttpRequest();
    x.open("POST", `/school-api${path}`);
    if (standIn.get()) x.setRequestHeader("X-Stand-In", standIn.get());
    x.upload.onprogress = (e) => e.lengthComputable && progress?.(e.loaded / e.total);
    x.onerror = () => failed(new Refused(0, { say: "There is no connection.", do: "", code: "no_line" }));
    x.onload = () => {
      let json: unknown = null;
      try {
        json = JSON.parse(x.responseText);
      } catch {
        // not JSON: said below
      }
      if (x.status >= 200 && x.status < 300) done(json as T);
      else failed(new Refused(x.status, (json as Refused["problem"]) ?? { say: `The service answers ${x.status}.`, do: "", code: "mistake" }));
    };
    x.send(form);
  });
}

/** One avatar, loaded again every two seconds while module 1 works on it. `set` takes the answer of an action. */
export function useAvatar(id: string) {
  const [data, setData] = useState<Detail>();
  const [error, setError] = useState<Refused>();
  const turn = useRef(0);
  const load = useCallback(() => {
    const mine = ++turn.current;
    call<Detail>("GET", `/studio/avatars/${id}`).then(
      (d) => mine === turn.current && (setData(d), setError(undefined)),
      (e: Refused) => mine === turn.current && setError(e),
    );
  }, [id]);
  useEffect(load, [load]);
  const busy = data && RUNNING.includes(data.state);
  useEffect(() => {
    if (!busy) return;
    const every = window.setInterval(load, 2000);
    return () => window.clearInterval(every);
  }, [busy, load]);
  const set = useCallback((d: Detail) => (turn.current++, setData(d), setError(undefined)), []);
  return { data, error, load, set };
}

/** A file of the own avatar as an address for <img>, <audio> and <video>: it is fetched with the person who asks, as every call. Paths of module 1 never change, so each is fetched once. */
const kept = new Map<string, Promise<string>>();
export function fileOf(avatar: string, path: string): Promise<string> {
  const key = `${avatar}/${path}`;
  if (!kept.has(key)) {
    const got = fetch(`/school-api/studio/avatars/${avatar}/files/${path}`, { headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {}, credentials: "same-origin" }).then((r) => {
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
export function useFile(avatar: string, path: string): string | undefined {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    let here = true;
    setUrl(undefined);
    if (path) fileOf(avatar, path).then((u) => here && setUrl(u), () => undefined);
    return () => void (here = false);
  }, [avatar, path]);
  return url;
}
