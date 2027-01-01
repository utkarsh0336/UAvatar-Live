import { useCallback, useMemo, useState } from "react";
import { Refused, standIn, useCall } from "../../kit/api";
import { useTexts } from "../../kit/texts";

/** What the lists of the school say (school/modules/masters/api.py and rooms.py). */
export interface Klass {
  id: string;
  name: string;
  grade: number;
  year_id: string;
  in_charge: string | null;
  students: number;
  year: string;
  /** Of the school year that runs, or of the next one when none runs. */
  now: boolean;
}
/** The classes of the school year that runs: last year's and next year's stand only on the page of the students. */
export function useClasses() {
  const all = useCall<Klass[]>("/masters/classes"), data = useMemo(() => all.data?.filter((k) => k.now), [all.data]);
  return { ...all, data };
}
export interface Pupil {
  id: string;
  uid: string;
  given_name: string;
  family_name: string;
  shown_name: string;
  seat: string;
  left_on: string | null;
}
export interface Subject {
  id: string;
  code: string;
  name: string;
}
export interface Teaching {
  id: string;
  class_id: string;
  class_name: string;
  subject_id: string;
  subject: string;
  person_id: string;
  teacher: string;
}
export interface Slot {
  id: string;
  class_id: string;
  class_name: string;
  subject_id: string;
  subject: string;
  person_id: string | null;
  teacher: string | null;
  weekday: number;
  starts: string;
  minutes: number;
}
export interface Room {
  id: string;
  name: string;
  blocked: boolean;
  last_seen: string | null;
  on: boolean;
  class_id: string | null;
  class_name: string;
  seats: number | null;
  things: Thing[] | null;
  waiting: boolean;
}
export type Thing = "board" | "speakers" | "mic" | "camera";
export const THINGS: Thing[] = ["board", "mic", "speakers", "camera"];
/** Somebody who has to wait after too many wrong tries (GET /people/locked). */
export interface Locked {
  id: string;
  name: string;
  kind: "student" | "staff" | "guardian";
  wait: number;
}
/** A start code: it is shown once and works once (POST /people/accounts/{id}/start). */
export interface StartCode {
  name: string;
  login: string;
  code: string;
  until: string;
}

/** One change at a time: `busy` while it is on its way, `wrong` when the service said no. */
export function useDo() {
  const [busy, setBusy] = useState(false), [wrong, setWrong] = useState<Refused>();
  const run = useCallback(async (work: () => Promise<unknown>) => {
    setBusy(true);
    setWrong(undefined);
    try {
      await work();
      return true;
    } catch (e) {
      if (!(e instanceof Refused)) throw e;
      setWrong(e);
      return false;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, wrong, run };
}
export const fullName = (p: { given_name: string; family_name: string }) => `${p.given_name} ${p.family_name}`.trim();
/** "08:15" out of "08:15:00". */
export const hour = (starts: string) => starts.slice(0, 5);
/** Minutes since midnight. */
export const minutes = (at: string) => Number(at.slice(0, 2)) * 60 + Number(at.slice(3, 5));
export const until = (starts: string, long: number) => {
  const all = minutes(starts) + long;
  return `${String(Math.floor(all / 60)).padStart(2, "0")}:${String(all % 60).padStart(2, "0")}`;
};
/** Monday is 1, as in the service; 1 January 2024 was one. */
export function useWeekday() {
  const { date } = useTexts();
  return useCallback((day: number, style: "long" | "short" = "long") => date(new Date(2024, 0, day, 12), { weekday: style }), [date]);
}
export const weekdayOf = (day: string) => new Date(`${day}T12:00:00`).getDay() || 7;
/** "101 · 8A" is room 101 of class 8A: the class stands beside it anyway. A name that is only a number becomes "Room 101". */
export function useRoomName() {
  const { t } = useTexts();
  return useCallback((r: Pick<Room, "name" | "class_name">, short = false) => {
    const [first, ...rest] = r.name.split(" · "), name = rest.length && rest.join(" · ") === r.class_name ? first : r.name;
    return /^\d+$/.test(name) && !short ? t("sm.room.number", { name }) : name;
  }, [t]);
}
/** A file of the service, with the stand-in of the practice pages; a plain link could not send it. */
export async function download(path: string, name: string): Promise<void> {
  const answer = await fetch(`/school-api${path}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} }).catch(() => undefined);
  if (!answer?.ok) throw new Refused(answer?.status ?? 0, (await answer?.json().catch(() => undefined)) ?? { say: "There is no connection.", do: "", code: "no_line" });
  const address = URL.createObjectURL(await answer.blob()), a = Object.assign(document.createElement("a"), { href: address, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(address), 2000);
}
