import { useCallback, useEffect, useState, type ReactNode } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { go, link, useAddress } from "../../kit/router";
import { Badge, Btn, Ic, Line, Lines, Quiet, Sheet, Views, type IcName } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, tell, Wrong } from "../../kit/ui";
import type { Session } from "../classroom/offers";

/** What the service of the classroom says (school/modules/classroom/api.py). */
export interface Group {
  id: string;
  name: string;
  grade: number;
  students: number;
}
export interface LessonRow {
  id: string;
  name: string;
  grade: number;
  subject: string;
  language: string;
}
export interface Today {
  classes: Group[];
  lessons: LessonRow[];
  avatars: { id: string; name: string }[];
  sessions: Session[];
}
/** An hour of the teacher's timetable in the next days, with the lesson that is planned for it, if there is one. */
export interface Slot {
  day: string;
  at: string;
  until: string;
  class_id: string;
  class_name: string;
  subject: string;
  session_id: string | null;
  lesson_title: string;
}
export interface Ahead {
  slots: Slot[];
  faces: { class_id: string; names: string[] }[];
  taught: { lesson_id: string; class_id: string; day: string }[];
}
export const runs = (s: Session) => s.state === "running" || s.state === "paused" || s.state === "taken_over";

/** "Today", "Tomorrow", else the day of the week; further away than a week with its date. */
export function useDay() {
  const { language, date } = useTexts();
  return useCallback((day: string, today = new Date().toLocaleDateString("sv")) => {
    const at = new Date(`${day.slice(0, 10)}T12:00:00`), away = Math.round((at.getTime() - new Date(`${today}T12:00:00`).getTime()) / 864e5);
    const word = Math.abs(away) < 2 ? new Intl.RelativeTimeFormat(language, { numeric: "auto" }).format(away, "day") : date(at, away > 0 && away < 7 ? { weekday: "long" } : { day: "numeric", month: "long" });
    return word.charAt(0).toUpperCase() + word.slice(1);
  }, [language, date]);
}
/** What stands behind the ? of the address: "/te/setup?class=…&topic=…". */
export const useAsked = () => new URLSearchParams(useAddress().split("?")[1]);
export const percent = (share: number | null | undefined, language: string) => (share == null ? "–" : new Intl.NumberFormat(language, { style: "percent" }).format(share));
/** "Ahmad", and "Bashir N." when two have the same first name. */
export function shortNames(names: string[]): string[] {
  const first = names.map((n) => n.split(" ")[0]);
  return names.map((n, i) => (first.filter((f) => f === first[i]).length > 1 && n.includes(" ") ? `${first[i]} ${[...n.split(" ")[1]][0]}.` : first[i]));
}

/** The tabs of the teacher's classes. */
export function ClassTabs({ classes, value, set }: { classes: { id: string; name: string }[]; value: string; set: (id: string) => void }) {
  const { t } = useTexts();
  return classes.length > 1 ? <Views label={t("te.class")} value={value} options={classes.map((k) => ({ value: k.id, label: k.name }))} set={set} /> : null;
}
/** One thing is finished: a large sign, one sentence, what comes next. */
export function Finished({ icon = "check", title, children, act }: { icon?: IcName; title: ReactNode; children?: ReactNode; act?: ReactNode }) {
  return <div className="te-finished" role="status"><Badge icon={icon} kind="good" size={72} /><h2>{title}</h2>{children && <Quiet>{children}</Quiet>}{act && <div className="sf-row sf-row--wrap">{act}</div>}</div>;
}
/** A coloured field with one word about somebody. */
export const Tint = ({ kind, icon, label, children }: { kind: "good" | "warn" | "acc"; icon: IcName; label: string; children: ReactNode }) => <div className={`te-tint te-tint--${kind}`}><span><Ic name={icon} size={18} weight={2.2} />{label}</span><b dir="auto">{children}</b></div>;
export const Figure = ({ value, text }: { value: ReactNode; text: string }) => <div className="te-figure"><b>{value}</b><span>{text}</span></div>;

/** The big screen in a tab of its own. It is opened in the very click (later the browser would stop it) and gets its address as soon as the lesson is there. */
export function bigScreen() {
  const tab = window.open("", "_blank");
  return {
    show: (session: string) => tab && (tab.location.href = `${location.origin}${location.pathname}${link(`/classroom/screen/${session}`)}`),
    drop: () => tab?.close(),
  };
}

/** An hour of the timetable: what is planned for it, and what can be done with it. */
export function SlotSheet({ slot, today, students, onClose, changed }: { slot?: Slot; today: string; students?: number; onClose: () => void; changed: () => void }) {
  const { t } = useTexts(), day = useDay();
  const [shown, setShown] = useState(slot); // it keeps its words while it closes
  useEffect(() => void (slot && setShown(slot)), [slot]);
  if (!shown) return null;
  const s = slot ?? shown, to = `/te/setup?class=${s.class_id}&day=${s.day}&at=${s.at}`;
  const start = () => {
    bigScreen().show(s.session_id!);
    go(`/te/live?id=${s.session_id}`);
  };
  const back = () => call("POST", `/classroom/sessions/${s.session_id}/do`, { what: "end" }).then(() => (tell(t("te.taken_back"), "good"), changed(), onClose()), (e: Refused) => tell(t(`problem.${e.problem.code}`)));
  const foot = s.session_id ? <><Btn icon="bin" kind="warn" onClick={back}>{t("te.take_back")}</Btn><Btn icon="pen" href={`${to}&instead=${s.session_id}`}>{t("te.change")}</Btn><Btn kind="primary" icon="play" onClick={start}>{t("te.start_now")}</Btn></>
    : <Btn kind="primary" icon="steps" href={to}>{t("te.choose_lesson")}</Btn>;
  return (
    <Sheet open={!!slot} title={s.lesson_title || t("te.no_lesson_yet")} sub={subjectName(t, s.subject)} onClose={onClose} foot={foot}>
      <Lines>
        <Line lead={<Badge icon="users" />} name={t("te.class_n", { name: s.class_name })} sub={students === undefined ? undefined : t("te.students_n", { n: students })} />
        <Line lead={<Badge icon="clock" />} name={day(s.day, today)} sub={s.until ? t("te.from_to", { from: s.at, to: s.until }) : s.at} />
        {s.session_id && <Line lead={<Badge icon="ok" kind="good" />} name={t("te.planned")} sub={t("te.planned_sub")} />}
      </Lines>
    </Sheet>
  );
}

interface Look {
  id: string;
  settings: { captions: { on: boolean }; text_size: number; contrast: boolean; more_time: number | null; speech: number; simple: boolean };
  saved: boolean;
}
/** What helps this student (module 8). It is loaded only when the teacher opens it, and the service writes down that somebody looked. */
export function Helps({ klass, person }: { klass: string; person: string }) {
  const { t } = useTexts(), { data, error, again } = useCall<Look[]>(`/access/classes/${klass}`), s = data?.find((l) => l.id === person);
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const c = s?.settings, words = s?.saved && c ? [c.captions.on && "captions", c.text_size > 1 && "large", c.contrast && "contrast", c.more_time !== 1 && "time", c.speech < 1 && "slow", c.simple && "simple"].filter(Boolean) : [];
  return words.length ? <ul className="te-words">{words.map((w) => <li key={String(w)}>{t(`te.helps.${w}`)}</li>)}</ul> : <Quiet>{t("te.helps.nothing")}</Quiet>;
}

/** What the reports say about a topic (school/modules/reports). */
export interface Counted {
  answers: number;
  right: number;
  wrong: number;
  share: number | null;
}
export interface Topic extends Counted {
  code: string;
  name: string;
  subject: string;
  explain_again: boolean;
  reached: boolean;
}
export interface Pupil extends Counted {
  id: string;
  name: string;
  left_on: string | null;
  sure: number;
  more_practice: number;
}
export interface ClassReport {
  period: { made_local: string };
  class: { id: string; name: string; students: number };
  topics: Topic[];
  students: Pupil[];
}
/** The classes of the teacher and the one that is open: from the address, else the first. */
export function useClass() {
  const asked = useAsked().get("class"), { data, error, again } = useCall<{ classes: { id: string; name: string; in_charge: boolean }[] }>("/reports/mine"), ahead = useCall<Ahead>("/classroom/ahead").data;
  const [own, setOwn] = useState(asked ?? ""), classes = data?.classes ?? [], open = classes.find((k) => k.id === own) ?? classes[0];
  const next = ahead?.slots.filter((s) => s.class_id === open?.id) ?? [], subjects = new Set(next.map((s) => s.subject));
  return { classes, open, set: setOwn, error, again, ready: !!data && !!ahead, next: next.find((s) => !s.session_id) ?? next[0], /** Whether the teacher gives this subject here; without a timetable every subject counts. */ mine: (subject: string) => !subjects.size || subjects.has(subject) };
}
