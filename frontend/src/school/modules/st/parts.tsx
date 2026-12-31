import { useCallback } from "react";
import { Dot, SUBJECTS } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { Said } from "../classroom/offers";

/** A quiz as GET /learning/quizzes says it to a student. */
export interface Quiz {
  id: string;
  title: string;
  subject: string;
  language: string;
  place: "home" | "class";
  state: "ready" | "open" | "closed";
  minutes: number | null;
  due_at: string | null;
  questions: number;
  marks: number;
  released_at: string | null;
  started: boolean;
  sent: boolean;
  points: number | null;
  more_time: number | null;
}
/** What a student can still answer: at home, open, not handed in. */
export const waits = (q: Quiz) => q.place === "home" && q.state === "open" && !q.sent;

/** The colour and the name of a subject, and what belongs to it: "Mathematics, until 11:00". `only`: this instead of its name, where the name stands above already. */
export function Subject({ name, more, only }: { name: string; more?: string; only?: string }) {
  const { t } = useTexts();
  const plain = Object.keys(SUBJECTS).find((s) => subjectName(t, s) === name) ?? name; // a report names it in the language of the page; its colour stays the same
  return <span className="st-subject"><Dot subject={plain} /><span dir="auto">{only ?? subjectName(t, name)}{more && <>, {more}</>}</span></span>;
}

/** "Today", "Tomorrow", else the day of the week; a day further away than a week with its date. */
export function useDay() {
  const { language, date } = useTexts();
  return useCallback((day: string, today: string) => {
    const at = new Date(`${day.slice(0, 10)}T12:00:00`), away = Math.round((at.getTime() - new Date(`${today.slice(0, 10)}T12:00:00`).getTime()) / 864e5);
    const word = Math.abs(away) < 2 ? new Intl.RelativeTimeFormat(language, { numeric: "auto" }).format(away, "day") : date(at, away > 0 && away < 7 ? { weekday: "long" } : { day: "numeric", month: "long" });
    return word.charAt(0).toUpperCase() + word.slice(1);
  }, [language, date]);
}

/** Small fields: how far something is. `now`: the one where the student stands. */
export function Blocks({ n, done, now, label }: { n: number; done: number | boolean[]; now?: number; label: string }) {
  return <span className="st-blocks" role="img" aria-label={label}>{Array.from({ length: n }, (_, i) => <i key={i} data-done={(typeof done === "number" ? i < done : done[i]) || undefined} data-now={i === now || undefined} />)}</span>;
}

/** One line of the board, in the writing of the board. */
export const Chalk = ({ text, gold }: { text: string; gold?: boolean }) => <p className={`st-chalk${gold ? " is-gold" : ""}`} dir="auto"><Said text={text} /></p>;

/** "08:15" and 45 minutes give "09:00". */
export function endOf(at: string, minutes: number) {
  const [h, m] = at.split(":").map(Number), end = h * 60 + m + minutes;
  return `${String(Math.floor(end / 60) % 24).padStart(2, "0")}:${String(end % 60).padStart(2, "0")}`;
}
