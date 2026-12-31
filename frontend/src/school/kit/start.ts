import { createContext, useContext, useMemo } from "react";
import { useCall } from "./api";

/** What GET /home/start says (school/modules/home/api.py): what matters today for the person who asks. The first page of every role and the bell use it. */
export interface Figure {
  key: string;
  n: number;
  of: number | null;
}
export interface TodayLesson {
  day: string;
  at: string;
  minutes: number;
  class_name: string;
  subject: string;
  teacher: string;
  now: "done" | "now" | "later";
}
/** Something to do; with `n` it waits for this person and stands in the bell. */
export interface Todo {
  key: string;
  path: string;
  module: number;
  n: number | null;
}
export interface StartPage {
  who: "platform" | "office" | "principal" | "teacher" | "student" | "parent" | "trustee";
  name: string;
  school: string;
  practice: boolean;
  today: string;
  clock: string;
  numbers: Figure[];
  lessons: TodayLesson[];
  next: TodayLesson | null;
  steps: Todo[];
  tables: { kind: string; rows: Record<string, string | number | boolean | null>[] }[];
  hidden?: number;
  may_use: boolean;
}
export function useStart() {
  const start = useCall<StartPage>("/home/start"), sees = useContext(Sees), { data } = start;
  return { ...start, data: useMemo(() => data && { ...data, steps: data.steps.filter((s) => sees(s.path)) }, [data, sees]) };
}
/** Does this address stand in the menu that UMaster gave this person? The frame answers it for every page. */
export const Sees = createContext<(path: string) => boolean>(() => true);
/** The number with this key, 0 if the service does not send it. */
export const figure = (page: StartPage, key: string) => page.numbers.find((n) => n.key === key)?.n ?? 0;
