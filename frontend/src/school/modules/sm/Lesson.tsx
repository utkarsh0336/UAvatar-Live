import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Badge, Btn, Chips, Line, Lines, Note, Quiet, Sheet } from "../../kit/simple";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Select, TextInput, Wrong, tell } from "../../kit/ui";
import { AwaySheet } from "./Away";
import { freeDates, happens, plus, useDate, type DayLesson, type Days } from "./days";
import { hour, until, useClasses, useDo, useRoomName, useWeekday, type Room, type Slot } from "./office";

/** What can be told about one lesson: one of the timetable on its date, or one that runs without standing there. */
export interface Shown {
  class_name: string;
  subject: string;
  teacher: string;
  at: string;
  minutes: number;
  day: string;
  title?: string | null;
  state: "done" | "live" | "now" | "later";
  row?: DayLesson;
}
type How = "once" | "always";

/** Canvas "SmPlanOne", the same window on the dashboard and in the schedule. It speaks of one date; what counts for every week is asked for. */
export function LessonSheet({ lesson, onClose, changed }: { lesson: Shown; onClose: () => void; changed?: () => void }) {
  const { t } = useTexts(), date = useDate(), weekday = useWeekday(), roomName = useRoomName();
  const slots = useCall<Slot[]>("/masters/slots"), rooms = useCall<Room[]>("/masters/rooms"), classes = useClasses();
  const near = useCall<Days>(`/masters/days?since=${lesson.day}&until=${plus(lesson.day, 20)}`);
  const [step, setStep] = useState<"" | "move" | "cancel" | "away">(""), { busy, wrong, run } = useDo();
  const row = lesson.row ?? near.data?.lessons.find((l) => happens(l) && l.class_name === lesson.class_name && l.day === lesson.day && l.at === lesson.at), slot = slots.data?.find((s) => s.id === row?.slot_id);
  const room = rooms.data?.find((r) => r.class_name === lesson.class_name), klass = classes.data?.find((k) => k.name === lesson.class_name);
  const subject = subjectName(t, lesson.subject), live = lesson.state === "live", on = !row || happens(row), over = !!near.data && lesson.day < near.data.today;
  const done = (say: string) => (tell(say), changed?.(), onClose());
  const back = () => run(() => call("PUT", `/masters/slots/${row!.slot_id}/days/${row!.state === "moved" ? row!.other_day : row!.day}`, { what: "usual" })).then((ok) => ok && done(t("sm.les.back_done")));
  if (row && slot && near.data && step === "move") return <Move row={row} slot={slot} slots={slots.data!} days={near.data} onClose={onClose} done={() => done(t("sm.les.moved"))} />;
  if (row && slot && step === "cancel") return <Cancel row={row} slot={slot} onClose={() => setStep("")} done={done} />;
  if (row?.person_id && near.data && step === "away") return <AwaySheet given={{ person: row.person_id, day: row.day }} today={near.data.today} onClose={onClose} changed={() => changed?.()} />;
  const changedOne = row && (row.state === "cancelled" || row.state === "gone" || row.state === "moved");
  return (
    <Sheet title={lesson.title || subject} sub={lesson.title ? subject : undefined} onClose={onClose} busy={busy}
      foot={live ? <Btn kind="soft" icon="calendar" href="/sm/plan">{t("sm.les.plan")}</Btn> : !slot || over ? undefined
        : <>{changedOne && <Btn kind={on ? "line" : "primary"} icon="undo" busy={busy} onClick={back}>{t("sm.les.back")}</Btn>}{on && <><Btn kind="warn" onClick={() => setStep("cancel")}>{t("sm.les.cancel")}</Btn>{!changedOne && <Btn kind="primary" icon="calendar" onClick={() => setStep("move")}>{t("sm.les.move")}</Btn>}</>}</>}>
      {live && <Note icon="live" title={t("sm.running")}>{lesson.teacher && t("sm.les.with", { name: lesson.teacher })}</Note>}
      {row && !on && <Note kind="warn" icon="calendar" title={row.state === "gone" ? t("sm.les.gone", { day: date(row.other_day!), at: row.other_at }) : t(`sm.les.off.${row.state}`)} />}
      {row?.state === "moved" && <Note icon="calendar" title={t("sm.les.was", { day: date(row.other_day!), at: row.other_at })} />}
      <Wrong error={wrong} />
      <Lines label={t("sm.les.this")}>
        <Line lead={<Badge icon="users" />} name={t("sm.class", { name: lesson.class_name })} sub={klass && t("sm.students_n", { n: klass.students })} />
        <Line lead={<Badge icon="clock" />} name={date(lesson.day)} sub={live ? t("sm.les.since", { at: lesson.at }) : `${slot && row?.state !== "moved" ? `${t("sm.les.every", { day: weekday(slot.weekday) })}, ` : ""}${t("sm.les.from_to", { from: lesson.at, to: until(lesson.at, lesson.minutes) })}`} />
        <Line lead={<Badge icon="room" />} name={room ? roomName(room) : t("sm.les.no_room")} />
        {lesson.teacher && <Line lead={<Badge icon="teacher" />} name={lesson.teacher} sub={row?.state === "cover" ? t("sm.les.instead", { name: row.instead_of }) : undefined}
          right={row && !live && !over && (row.state === "usual" || row.state === "moved") && row.person_id ? <Btn small onClick={() => setStep("away")}>{t("sm.les.somebody")}</Btn> : undefined} />}
        {lesson.state === "done" && on && <Line lead={<Badge icon="chart" />} name={t("sm.les.how")} href="/sm/reports" />}
      </Lines>
    </Sheet>
  );
}

/** One date or every week: the question before a change. */
function Which({ row, slot, value, set }: { row: DayLesson; slot: Slot; value: How; set: (v: How) => void }) {
  const { t } = useTexts(), date = useDate(), weekday = useWeekday();
  return <Chips label={t("sm.les.which")} value={value} set={set} options={[{ value: "once", label: t("sm.les.once", { day: date(row.day) }) }, { value: "always", label: t("sm.les.every", { day: weekday(slot.weekday) }) }]} />;
}

function Cancel({ row, slot, onClose, done }: { row: DayLesson; slot: Slot; onClose: () => void; done: (say: string) => void }) {
  const { t } = useTexts(), date = useDate(), weekday = useWeekday(), { busy, wrong, run } = useDo(), [how, setHow] = useState<How>("once");
  const moved = row.state === "moved", off = () => (how === "always" ? call("DELETE", `/masters/slots/${slot.id}`) : call("PUT", `/masters/slots/${slot.id}/days/${moved ? row.other_day : row.day}`, { what: "cancel" }));
  return (
    <Sheet title={t("sm.les.cancel_ask", { name: row.class_name, subject: subjectName(t, row.subject) })} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose} data-first>{t("sm.les.keep")}</Btn><Btn kind="danger" busy={busy} onClick={() => void run(off).then((ok) => ok && done(t(how === "always" ? "sm.les.cancelled" : "sm.les.cancelled_once", { day: date(row.day) })))}>{t("sm.les.cancel")}</Btn></>}>
      <Wrong error={wrong} />
      <Which row={row} slot={slot} value={how} set={setHow} />
      <Quiet>{how === "always" ? t("sm.les.cancel_what", { day: weekday(slot.weekday) }) : t("sm.les.cancel_once")}</Quiet>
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
export function When({ value, set, free, days, since }: { value: string; set: (v: string) => void; free: string[]; days: number[]; since?: string }) {
  const { t } = useTexts(), weekday = useWeekday(), date = useDate(), [own, setOwn] = useState(!free.length);
  const [day, at] = value.split(" ");
  const options = [...free.slice(0, 7).map((x) => ({ value: x, label: since ? `${date(x.slice(0, 10), "short")}${comma()}${x.slice(11)}` : `${weekday(Number(x[0]), "short")} ${x.slice(2)}` })), { value: "own", label: t("sm.plan.other_time") }];
  return (
    <div className="sf-col">
      {free.length > 0 && <Chips label={t("sm.plan.when")} value={own ? "own" : value} options={options} set={(v) => (v === "own" ? (setOwn(true), set("")) : (setOwn(false), set(v)))} />}
      {own && (
        <div className="sm-plan-own">
          {since ? <TextInput label={t("sm.plan.day")} type="date" min={since} value={day || ""} onChange={(e) => set(`${e.target.value} ${at ?? ""}`)} />
            : <Select label={t("sm.plan.day")} value={day || ""} onChange={(e) => set(`${e.target.value} ${at ?? ""}`)} options={[{ value: "", label: t("sm.choose") }, ...days.map((d) => ({ value: String(d), label: weekday(d) }))]} />}
          <TextInput label={t("sm.plan.at")} type="time" value={at ?? ""} onChange={(e) => set(`${day ?? ""} ${e.target.value}`)} />
        </div>
      )}
    </div>
  );
}
export const isWhen = (v: string) => /^(\d|\d{4}-\d\d-\d\d) \d\d:\d\d$/.test(v);
/** The days of the school's week: those that have lessons, and the five usual ones when there are none yet. */
export const schoolDays = (slots: Slot[]) => {
  const used = [...new Set(slots.map((s) => s.weekday))];
  return (used.length ? used : [1, 2, 3, 4, 5]).sort((a, b) => (used.includes(7) ? (a % 7) - (b % 7) : a - b));
};

function Move({ row, slot, slots, days, onClose, done }: { row: DayLesson; slot: Slot; slots: Slot[]; days: Days; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), date = useDate(), { busy, wrong, run } = useDo(), [how, setHow] = useState<How>("once"), [when, setWhen] = useState("");
  const now = useCall<Days>(`/masters/days?since=${days.today}&until=${plus(days.today, 13)}`), once = how === "once";
  const free = once ? freeDates(now.data ?? { ...days, lessons: [] }, slots, row).sort((a, b) => far(a, row) - far(b, row)).slice(0, 7).sort() : freeTimes(slots, slot.class_id, slot.person_id, slot.id).filter((x) => x !== `${slot.weekday} ${hour(slot.starts)}`);
  const [day, at] = when.split(" ");
  const save = () => run(() => (once ? call("PUT", `/masters/slots/${slot.id}/days/${row.day}`, { what: "move", to_day: day, starts: at })
    : call("PATCH", `/masters/slots/${slot.id}`, { class_id: slot.class_id, subject_id: slot.subject_id, person_id: slot.person_id, weekday: Number(day), starts: at, minutes: slot.minutes }))).then((ok) => ok && done());
  return (
    <Sheet title={t("sm.les.move_to", { name: slot.class_name, subject: subjectName(t, slot.subject) })} sub={t("sm.les.now_at", { day: date(row.day), at: row.at })} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!isWhen(when)} onClick={save}>{t("sm.les.move")}</Btn></>}>
      <Wrong error={wrong ?? now.error} />
      <Which row={row} slot={slot} value={how} set={(v) => (setHow(v), setWhen(""))} />
      {(!once || now.data) && !free.length && <Quiet>{t("sm.plan.none_free")}</Quiet>}
      {(!once || now.data) && <When key={how} value={when} set={setWhen} free={free} days={schoolDays(slots)} since={once ? days.today : undefined} />}
    </Sheet>
  );
}
/** How far a free hour is from the lesson: the near ones are offered first. */
const far = (x: string, row: DayLesson) => Math.abs(Date.parse(`${x.replace(" ", "T")}:00`) - Date.parse(`${row.day}T${row.at}:00`));
