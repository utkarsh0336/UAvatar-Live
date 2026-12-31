import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Ask, Badge, Btn, Chips, Line, Lines, Note, Sheet } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { Select, TextInput, Wrong, tell } from "../../kit/ui";
import { hour, until, useDo, useRoomName, useWeekday, type Klass, type Room, type Slot } from "./office";

/** What can be told about one lesson: an hour of the timetable, or one that runs without standing there. */
export interface Shown {
  class_name: string;
  subject: string;
  teacher: string;
  at: string;
  minutes: number;
  weekday: number;
  title?: string | null;
  state: "done" | "live" | "now" | "later";
}

/** Canvas "SmPlanOne", the same window on the dashboard and in the schedule. */
export function LessonSheet({ lesson, onClose, changed }: { lesson: Shown; onClose: () => void; changed?: () => void }) {
  const { t } = useTexts(), weekday = useWeekday(), roomName = useRoomName();
  const slots = useCall<Slot[]>("/masters/slots"), rooms = useCall<Room[]>("/masters/rooms"), classes = useCall<Klass[]>("/masters/classes");
  const [step, setStep] = useState<"" | "move" | "cancel">(""), { busy, wrong, run } = useDo();
  const slot = slots.data?.find((s) => s.class_name === lesson.class_name && s.weekday === lesson.weekday && hour(s.starts) === lesson.at);
  const room = rooms.data?.find((r) => r.class_name === lesson.class_name), klass = classes.data?.find((k) => k.name === lesson.class_name);
  const subject = subjectName(t, lesson.subject), live = lesson.state === "live";
  const done = (say: string) => (tell(say), changed?.(), onClose());
  if (slot && step === "move") return <Move slot={slot} slots={slots.data!} onClose={onClose} done={() => done(t("sm.les.moved"))} />;
  if (slot && step === "cancel")
    return (
      <Ask title={t("sm.les.cancel_ask", { name: lesson.class_name, subject })} yes={t("sm.les.cancel")} no={t("sm.les.keep")} onClose={() => setStep("")}
        onYes={() => run(() => call("DELETE", `/masters/slots/${slot.id}`)).then((ok) => ok && done(t("sm.les.cancelled")))}>
        {t("sm.les.cancel_what", { day: weekday(slot.weekday) })}
      </Ask>
    );
  return (
    <Sheet title={lesson.title || subject} sub={lesson.title ? subject : undefined} onClose={onClose} busy={busy}
      foot={live ? <Btn kind="soft" icon="calendar" href="/sm/plan">{t("sm.les.plan")}</Btn> : slot && <><Btn kind="warn" onClick={() => setStep("cancel")}>{t("sm.les.cancel")}</Btn><Btn kind="primary" icon="calendar" onClick={() => setStep("move")}>{t("sm.les.move")}</Btn></>}>
      {live && <Note icon="live" title={t("sm.running")}>{lesson.teacher && t("sm.les.with", { name: lesson.teacher })}</Note>}
      <Wrong error={wrong} />
      <Lines label={t("sm.les.this")}>
        <Line lead={<Badge icon="users" />} name={t("sm.class", { name: lesson.class_name })} sub={klass && t("sm.students_n", { n: klass.students })} />
        <Line lead={<Badge icon="clock" />} name={live ? t("sm.les.since", { at: lesson.at }) : t("sm.les.every", { day: weekday(lesson.weekday) })} sub={live ? undefined : t("sm.les.from_to", { from: lesson.at, to: until(lesson.at, lesson.minutes) })} />
        <Line lead={<Badge icon="room" />} name={room ? roomName(room) : t("sm.les.no_room")} />
        {lesson.teacher && <Line lead={<Badge icon="teacher" />} name={lesson.teacher} />}
        {lesson.state === "done" && <Line lead={<Badge icon="chart" />} name={t("sm.les.how")} href="/sm/reports" />}
      </Lines>
    </Sheet>
  );
}

/** The usual hours of the school in which neither the class nor the teacher has a lesson: "4 10:15". */
export function freeTimes(slots: Slot[], class_id: string, person_id: string | null, but?: string): string[] {
  const busy = new Set(slots.filter((s) => s.id !== but && (s.class_id === class_id || (person_id && s.person_id === person_id))).map((s) => `${s.weekday} ${hour(s.starts)}`));
  const days = [...new Set(slots.map((s) => s.weekday))], hours = [...new Set(slots.map((s) => hour(s.starts)))].sort();
  return days.sort((a, b) => (a % 7) - (b % 7)).flatMap((d) => hours.map((h) => `${d} ${h}`)).filter((x) => !busy.has(x));
}

/** The free hours as chips, and behind the last one any other hour. */
export function When({ value, set, free, days }: { value: string; set: (v: string) => void; free: string[]; days: number[] }) {
  const { t } = useTexts(), weekday = useWeekday(), [own, setOwn] = useState(!free.length);
  const [day, at] = value.split(" ");
  const options = [...free.slice(0, 7).map((x) => ({ value: x, label: `${weekday(Number(x[0]), "short")} ${x.slice(2)}` })), { value: "own", label: t("sm.plan.other_time") }];
  return (
    <div className="sf-col">
      {free.length > 0 && <Chips label={t("sm.plan.when")} value={own ? "own" : value} options={options} set={(v) => (v === "own" ? (setOwn(true), set("")) : (setOwn(false), set(v)))} />}
      {own && (
        <div className="sm-plan-own">
          <Select label={t("sm.plan.day")} value={day || ""} onChange={(e) => set(`${e.target.value} ${at ?? ""}`)} options={[{ value: "", label: t("sm.choose") }, ...days.map((d) => ({ value: String(d), label: weekday(d) }))]} />
          <TextInput label={t("sm.plan.at")} type="time" value={at ?? ""} onChange={(e) => set(`${day ?? ""} ${e.target.value}`)} />
        </div>
      )}
    </div>
  );
}
export const isWhen = (v: string) => /^\d \d\d:\d\d$/.test(v);
/** The days of the school's week: those that have lessons, and the five usual ones when there are none yet. */
export const schoolDays = (slots: Slot[]) => {
  const used = [...new Set(slots.map((s) => s.weekday))];
  return (used.length ? used : [1, 2, 3, 4, 5]).sort((a, b) => (used.includes(7) ? (a % 7) - (b % 7) : a - b));
};

function Move({ slot, slots, onClose, done }: { slot: Slot; slots: Slot[]; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), weekday = useWeekday(), { busy, wrong, run } = useDo(), [when, setWhen] = useState("");
  const free = freeTimes(slots, slot.class_id, slot.person_id, slot.id).filter((x) => x !== `${slot.weekday} ${hour(slot.starts)}`);
  const save = () => run(() => call("PATCH", `/masters/slots/${slot.id}`, { class_id: slot.class_id, subject_id: slot.subject_id, person_id: slot.person_id, weekday: Number(when[0]), starts: when.slice(2), minutes: slot.minutes })).then((ok) => ok && done());
  return (
    <Sheet title={t("sm.les.move_to", { name: slot.class_name, subject: subjectName(t, slot.subject) })} sub={t("sm.les.now_at", { day: weekday(slot.weekday), at: hour(slot.starts) })} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!isWhen(when)} onClick={save}>{t("sm.les.move")}</Btn></>}>
      <Wrong error={wrong} />
      {!free.length && <p className="sf-quiet">{t("sm.plan.none_free")}</p>}
      <When value={when} set={setWhen} free={free} days={schoolDays(slots)} />
    </Sheet>
  );
}
