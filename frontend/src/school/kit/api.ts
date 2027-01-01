import { useCallback, useEffect, useState } from "react";

/** What the service says when it says no: school/problems.py. `code` has a text of its own in every language: "problem.<code>". */
export interface Problem {
  say: string;
  do: string;
  code: string;
  /** Which field of a form it is about, if one (wrong_input and the own checks of a module). */
  field?: string;
  /** So many seconds until it is worth trying again, where the service knows it: a text may say `{n}` minutes. */
  wait?: number;
}
export class Refused extends Error {
  constructor(
    readonly status: number,
    readonly problem: Problem,
  ) {
    super(problem.say);
  }
}
const STAND_IN = "uav-school-stand-in";
/** Only on a PC: the person that the practice pages stand for (school/demo.py). */
export const standIn = {
  get: () => sessionStorage.getItem(STAND_IN) ?? "",
  set: (name: string) => (name ? sessionStorage.setItem(STAND_IN, name) : sessionStorage.removeItem(STAND_IN)),
};

const noLine = () => new Refused(0, { say: "There is no connection.", do: "", code: "no_line" });
/** `await call<Quiz[]>("GET", "/quizzes/list")`. Throws Refused. `seconds`: it gives up after so long (as without a connection), for a call that something waits for. */
export async function call<T = unknown>(method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE", path: string, body?: unknown, { seconds }: { seconds?: number } = {}): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(`/school-api${path}`, {
      method,
      credentials: "same-origin",
      signal: seconds ? AbortSignal.timeout(seconds * 1000) : undefined,
      headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw noLine();
  }
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
  if (answer.status === 204) return undefined as T;
  return (await answer.json().catch(() => Promise.reject(noLine()))) as T; // the line broke, or the time was over, in the middle of the answer
}

/**
 * Sends files with a form, and says how far it is: `await upload<Checked[]>("/languages/files", files, { progress: setShare })`.
 * `progress` gets a share from 0 to 1. The files go as `files` (or `name`), the other fields beside them. Throws Refused.
 */
export function upload<T = unknown>(path: string, files: File[], { fields = {}, name = "files", progress, signal }: { fields?: Record<string, string>; name?: string; progress?: (share: number) => void; signal?: AbortSignal } = {}): Promise<T> {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) form.append(key, value);
  for (const file of files) form.append(name, file, file.name);
  return new Promise<T>((done, failed) => {
    const send = new XMLHttpRequest();
    send.open("POST", `/school-api${path}`);
    send.withCredentials = true;
    if (standIn.get()) send.setRequestHeader("X-Stand-In", standIn.get());
    send.upload.onprogress = (e) => e.lengthComputable && progress?.(e.loaded / e.total);
    // A service that refuses a sending at its door closes the line before the browser has sent everything: one empty call asks why.
    send.onerror = () =>
      fetch(`/school-api${path}`, { method: "POST", credentials: "include", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} })
        .then(async (r) => failed(new Refused(r.status === 401 || r.status === 403 ? r.status : 413, r.status === 401 || r.status === 403 ? await r.json() : { say: "This is more than the service takes at once.", do: "", code: "body_too_large" })))
        .catch(() => failed(new Refused(0, { say: "There is no connection.", do: "", code: "no_line" })));
    // stopped with an AbortController: the files that were on the way are not taken
    send.onabort = () => failed(new Refused(0, { say: "Sending was stopped.", do: "", code: "stopped" }));
    if (signal?.aborted) return failed(new Refused(0, { say: "Sending was stopped.", do: "", code: "stopped" }));
    signal?.addEventListener("abort", () => send.abort(), { once: true });
    send.onload = () => {
      let answer: unknown;
      try {
        answer = send.status === 204 ? undefined : JSON.parse(send.responseText);
      } catch {
        answer = { say: `The service answers ${send.status}.`, do: "", code: "mistake" };
      }
      if (send.status >= 200 && send.status < 300) return (progress?.(1), done(answer as T));
      failed(new Refused(send.status, answer as Problem));
    };
    send.send(form);
  });
}

/** Loads when the page opens: `const { data, error, again } = useCall<Quiz[]>("/quizzes/list")`. An empty path loads nothing. */
export function useCall<T>(path: string) {
  const [state, setState] = useState<{ data?: T; error?: Refused }>({});
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!path) return;
    let here = true;
    call<T>("GET", path).then(
      (data) => here && setState({ data }),
      (error: Refused) => here && setState((s) => ({ ...s, error })),
    );
    return () => void (here = false);
  }, [path, turn]);
  return { ...state, again: useCallback(() => setTurn((n) => n + 1), []) };
}

/** Before signing out: a module that still has something on its way to the service puts a promise into the event "uav-leaving" (module 8: the help just chosen). */
export async function leaving(): Promise<void> {
  const waits: Promise<unknown>[] = [];
  window.dispatchEvent(new CustomEvent("uav-leaving", { detail: waits }));
  await Promise.allSettled(waits);
}

/** Many calls for the same list at once (thirty hands in a class): one load at a time, and one more after the last call. */
export function oneByOne(load: () => Promise<unknown>): () => void {
  let busy = false, again = false;
  const go = async () => {
    if (busy) return void (again = true);
    busy = true;
    do {
      again = false;
      await load().catch(() => undefined);
    } while (again);
    busy = false;
  };
  return () => void go();
}
