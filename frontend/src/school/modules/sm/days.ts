import { useCallback } from "react";
import { useTexts } from "../../kit/texts";
import { hour, minutes, until, type Slot } from "./office";

/** One lesson on one date, as it really takes place (school/modules/masters/days.py). */
export interface DayLesson {
  day: string;
  at: string;
  minutes: number;
  slot_id: string;
  class_id: string;
  class_name: string;
  subject_id: string;
  subject: string;
  person_id: string | null;
  teacher: string;
  instead_of: string;
  state: "usual" | "moved" | "cover" | "gone" | "cancelled" | "away" | "free";
  other_day: string | null;
  other_at: string;
}
export interface Days {
  today: string;
  clock: string;
  lessons: DayLesson[];
  free: { day: string; name: string }[];
}
export const happens = (l: DayLesson) => l.state === "usual" || l.state === "moved" || l.state === "cover";

/** "2027-01-04" and so many days later. At noon, so that the change to summer time never skips a day. */
export const plus = (day: string, n: number) => {
  const d = new Date(`${day}T12:00:00`);
  d.setDate(d.getDate() + n);
  return d.toLocaleDateString("sv");
};
/** "Mon 4 January"; short: "Mon 4". */
export function useDate() {
  const { date } = useTexts();
  return useCallback((day: string, style: "short" | "long" | "month" = "long") => date(new Date(`${day}T12:00:00`), style === "short" ? { weekday: "short", day: "numeric" } : style === "month" ? { day: "numeric", month: "long" } : { weekday: "long", day: "numeric", month: "long" }), [date]);
}
/** The hours at which lessons begin, and one more after the last of them: where the whole day is full, a moved lesson goes there. */
function usualHours(slots: Slot[], long: number): string[] {
  const hours = [...new Set(slots.map((s) => hour(s.starts)))].sort(), last = hours.at(-1), end = last ? Math.max(...slots.filter((s) => hour(s.starts) === last).map((s) => minutes(last) + s.minutes)) + 10 : 24 * 60;
  return end + long > 20 * 60 ? hours : [...hours, until("00:00", end)];
}
/** The usual hours of the school on the next days in which neither the class nor the teacher has a lesson: "2027-01-05 10:15". */
export function freeDates(days: Days, slots: Slot[], lesson: DayLesson): string[] {
  const hours = usualHours(slots, lesson.minutes), used = new Set(slots.map((s) => s.weekday)), out: string[] = [];
  const taken = days.lessons.filter((l) => happens(l) && !(l.slot_id === lesson.slot_id && (l.other_day ?? l.day) === (lesson.other_day ?? lesson.day)) && (l.class_id === lesson.class_id || (lesson.person_id && l.person_id === lesson.person_id)));
  for (let n = 0; n < 14; n++) {
    const day = plus(days.today, n);
    if (!used.has(new Date(`${day}T12:00:00`).getDay() || 7) || days.free.some((f) => f.day === day)) continue;
    for (const h of hours) {
      if ((day === days.today && h <= days.clock) || (day === lesson.day && h === lesson.at)) continue;
      if (!taken.some((l) => l.day === day && minutes(l.at) < minutes(h) + lesson.minutes && minutes(h) < minutes(l.at) + l.minutes)) out.push(`${day} ${h}`);
    }
  }
  return out;
}
