import { useCallback, useEffect, useState } from "react";

/** What the service says when it says no: school/problems.py. `code` has a text of its own in every language: "problem.<code>". */
export interface Problem {
  say: string;
  do: string;
  code: string;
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

/** `await call<Quiz[]>("GET", "/quizzes/list")`. Throws Refused. */
export async function call<T = unknown>(method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE", path: string, body?: unknown): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(`/school-api${path}`, {
      method,
      credentials: "same-origin",
      headers: { ...(body !== undefined && { "Content-Type": "application/json" }), ...(standIn.get() && { "X-Stand-In": standIn.get() }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Refused(0, { say: "There is no connection.", do: "", code: "no_line" });
  }
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
  return (answer.status === 204 ? undefined : await answer.json()) as T;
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
