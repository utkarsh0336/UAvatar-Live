import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Chips, Dot, Ic, None, Page, Quiet, Sheet, Tag, useCompact } from "../../kit/simple";
import { useStart, type TodayLesson } from "../../kit/start";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Select, Wrong, tell } from "../../kit/ui";
import { LessonSheet, When, freeTimes, isWhen, schoolDays, type Shown } from "./Lesson";
import { hour, minutes, until, useDo, useWeekday, weekdayOf, type Klass, type Slot, type Subject, type Teaching } from "./office";

type Hour = TodayLesson & { title?: string | null; live?: boolean };
const LARGE = 3; // so many lessons of one hour stand as large cards; more stand as lines, so that the whole day fits on the screen

/** Canvas "SmPlan": the lessons of one day under their hours, or the whole week of one class. The timetable of the service is that of a week: it comes back every week. */
export function Plan() {
  const { t } = useTexts(), small = useCompact(), weekday = useWeekday();
  const slots = useCall<Slot[]>("/masters/slots"), classes = useCall<Klass[]>("/masters/classes"), start = useStart();
  const [picked, setPicked] = useState(0), [klass, setKlass] = useState(""), [open, setOpen] = useState<Shown>(), [add, setAdd] = useState<{ klass: string; when: string }>();
  const error = [slots, classes, start].find((x) => x.error && !x.data)?.error, again = () => (slots.again(), start.again());
  if (error) return <Wrong error={error} again={() => (again(), classes.again())} />;
  if (!slots.data || !classes.data || !start.data) return <Busy />;
  const days = schoolDays(slots.data), today = weekdayOf(start.data.today), day = picked || (days.includes(today) ? today : days[0]), hours = [...new Set(slots.data.map((s) => hour(s.starts)))].sort();
  const held = [...((start.data as { around?: Hour[] }).around ?? []).filter((l) => l.live), ...(start.data.lessons as Hour[])];
  const shown = (s: Slot): Shown => {
    const real = s.weekday === today ? held.find((l) => l.class_name === s.class_name && l.subject === s.subject && (l.live ? Math.abs(minutes(l.at) - minutes(s.starts)) < s.minutes : l.at === hour(s.starts))) : undefined, clock = start.data!.clock;
    const state = s.weekday !== today ? "later" : real?.live ? "live" : until(s.starts, s.minutes) <= clock ? "done" : hour(s.starts) <= clock ? "now" : "later";
    return { class_name: s.class_name, subject: s.subject, teacher: s.teacher ?? "", at: hour(s.starts), minutes: s.minutes, weekday: s.weekday, title: real?.title, state };
  };
  const place = new Map(classes.data.map((k, i) => [k.id, i])); // 7A before 10A, as the lists have them
  const mine = slots.data.filter((s) => !klass || s.class_id === klass).sort((a, b) => a.starts.localeCompare(b.starts) || place.get(a.class_id)! - place.get(b.class_id)!), week = !!klass && !small;
  // one day: a column for each hour; the week of a class: a column for each day
  const columns = week
    ? days.map((d) => ({ key: String(d), name: d === today ? t("sm.plan.today") : weekday(d), slots: mine.filter((s) => s.weekday === d), free: hours.find((h) => !mine.some((s) => s.weekday === d && hour(s.starts) === h)), day: d }))
    : hours.map((h) => ({ key: h, name: h, slots: mine.filter((s) => s.weekday === day && hour(s.starts) === h), free: h, day }));
  const room = (c: (typeof columns)[number]) => (week ? !!c.free : c.slots.length < (klass ? 1 : classes.data!.length));
  return (
    <Page title={t("sm.plan")} act={<Btn kind="primary" icon="plus" onClick={() => setAdd({ klass, when: "" })}>{t("sm.plan.add")}</Btn>}>
      <div className="sm-plan__top">
        {!week && <Chips label={t("sm.plan.day")} value={String(day)} options={days.map((d) => ({ value: String(d), label: d === today ? t("sm.plan.today") : weekday(d, small ? "short" : "long") }))} set={(v) => setPicked(Number(v))} />}
        <select className="uav-input uav-select-input" aria-label={t("sm.stu.class")} value={klass} onChange={(e) => setKlass(e.target.value)}>
          <option value="">{t("sm.plan.all")}</option>
          {classes.data.map((k) => <option key={k.id} value={k.id}>{t("sm.class", { name: k.name })}</option>)}
        </select>
      </div>
      {columns.length ? (
        <div className="sm-plan">
          {columns.map((c) => (
            <section key={c.key} className="sm-plan__col" aria-label={c.name}>
              <h2 className="sf-h2">{c.name}</h2>
              {c.slots.map((s) => {
                const l = shown(s), subject = subjectName(t, s.subject), large = week || c.slots.length <= LARGE;
                return (
                  <button key={s.id} type="button" className={`sf-tap sm-plan__one${large ? " is-large" : ""}`} onClick={() => setOpen(l)}>
                    <b dir="auto">{week ? l.at : s.class_name}</b>
                    <span className="sm-plan__what" dir="auto">{large && l.title && <strong>{l.title}</strong>}<span><Dot subject={s.subject} />{subject}</span></span>
                    {l.state === "live" ? <Tag kind="live">{t("sm.live")}</Tag> : l.state === "done" && <span className="sm-plan__done"><Ic name="check" size={18} weight={2.4} /><span className="ks-hidden">{t("sm.plan.over")}</span></span>}
                  </button>
                );
              })}
              {room(c) && <button type="button" className="sf-tap sm-plan__one sm-plan__add" onClick={() => setAdd({ klass, when: `${c.day} ${c.free}` })}><Ic name="plus" size={18} />{t("sm.plan.lesson")}</button>}
            </section>
          ))}
        </div>
      ) : <None icon="calendar" title={t("sm.plan.none")} act={<Btn kind="primary" icon="plus" onClick={() => setAdd({ klass: "", when: "" })}>{t("sm.plan.add")}</Btn>} />}
      {open && <LessonSheet lesson={open} onClose={() => setOpen(undefined)} changed={again} />}
      {add && <NewLesson given={add} slots={slots.data} classes={classes.data} onClose={() => setAdd(undefined)} done={() => (setAdd(undefined), again(), tell(t("sm.plan.added")))} />}
    </Page>
  );
}

/** Canvas "SmPlanNew". */
function NewLesson({ given, slots, classes, onClose, done }: { given: { klass: string; when: string }; slots: Slot[]; classes: Klass[]; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo();
  const subjects = useCall<Subject[]>("/masters/subjects"), teaching = useCall<Teaching[]>("/masters/teaching");
  const [klass, setKlass] = useState(given.klass), [subject, setSubject] = useState(""), [person, setPerson] = useState(""), [when, setWhen] = useState(given.when);
  const rows = teaching.data?.filter((x) => x.subject_id === subject) ?? [], here = rows.filter((x) => x.class_id === klass), few = [...new Map((here.length ? here : rows).map((x) => [x.person_id, x.teacher])).entries()];
  const who = here.length === 1 ? here[0].person_id : person, free = klass ? freeTimes(slots, klass, who || null) : [];
  const usual = [...slots].sort((a, b) => slots.filter((s) => s.minutes === b.minutes).length - slots.filter((s) => s.minutes === a.minutes).length)[0]?.minutes ?? 45;
  const save = () => run(() => call("POST", "/masters/slots", { class_id: klass, subject_id: subject, person_id: who || null, weekday: Number(when[0]), starts: when.slice(2), minutes: usual })).then((ok) => ok && done());
  const choose = (set: (v: string) => void) => (v: string) => (set(v), setPerson(""));
  return (
    <Sheet title={t("sm.plan.add")} sub={t("sm.plan.weekly", { n: usual })} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!klass || !subject || !isWhen(when)} onClick={save}>{t("sm.plan.put")}</Btn></>}>
      <Wrong error={wrong ?? subjects.error ?? teaching.error} />
      <Select label={t("sm.stu.class")} value={klass} onChange={(e) => choose(setKlass)(e.target.value)} options={[{ value: "", label: t("sm.choose") }, ...classes.map((k) => ({ value: k.id, label: k.name }))]} />
      <div className="sf-col sm-field"><b>{t("sm.plan.subject")}</b><Chips label={t("sm.plan.subject")} value={subject} options={(subjects.data ?? []).map((s) => ({ value: s.id, label: subjectName(t, s.name) }))} set={choose(setSubject)} /></div>
      {klass && subject && (here.length === 1 ? <Quiet>{t("sm.plan.teacher_is", { name: here[0].teacher })}</Quiet> : (
        <Select label={t("sm.plan.teacher")} value={person} onChange={(e) => setPerson(e.target.value)} options={[{ value: "", label: t(few.length ? "sm.choose" : "sm.plan.no_teacher") }, ...few.map(([value, label]) => ({ value, label }))]} />
      ))}
      {klass && <div className="sf-col sm-field"><b>{t("sm.plan.when")}</b><When key={klass} value={when} set={setWhen} free={given.when && !free.includes(given.when) ? free : [...new Set([given.when, ...free].filter(Boolean))]} days={schoolDays(slots)} /></div>}
      <Quiet>{t("sm.plan.topic")}</Quiet>
    </Sheet>
  );
}
