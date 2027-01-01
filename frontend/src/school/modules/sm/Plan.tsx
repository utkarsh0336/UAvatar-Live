import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Chips, Dot, Ic, Link, None, Page, Quiet, Sheet, Tag, useCompact } from "../../kit/simple";
import { useStart, type TodayLesson } from "../../kit/start";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Select, Wrong, tell } from "../../kit/ui";
import { AwaySheet } from "./Away";
import { happens, plus, useDate, type DayLesson, type Days } from "./days";
import { LessonSheet, When, freeTimes, isWhen, schoolDays, type Shown } from "./Lesson";
import { YearSheet } from "./Year";
import { hour, minutes, until, useClasses, useDo, weekdayOf, type Klass, type Slot, type Subject, type Teaching } from "./office";

type Hour = TodayLesson & { title?: string | null; live?: boolean };
const LARGE = 3; // so many lessons of one hour stand as large cards; more stand as lines, so that the whole day fits on the screen

/** Canvas "SmPlan": the lessons of one day under their hours, or the whole week of one class. The timetable comes back every week; what stands here are the real dates, with what is different on them. */
export function Plan() {
  const { t } = useTexts(), small = useCompact(), date = useDate();
  const slots = useCall<Slot[]>("/masters/slots"), classes = useClasses(), start = useStart();
  const [weeks, setWeeks] = useState(0), [picked, setPicked] = useState(0), [klass, setKlass] = useState(""), [open, setOpen] = useState<Shown>(), [add, setAdd] = useState<{ klass: string; when: string }>(), [win, setWin] = useState<"" | "away" | "year">("");
  // the week that is shown: this one, or the next when its school days are over
  const now = start.data?.today, used = schoolDays(slots.data ?? []), sunday = used.includes(7), place7 = (d: string) => { const n = weekdayOf(d); return sunday ? n % 7 : n - 1; };
  const over = now ? used.every((d) => (sunday ? d % 7 : d - 1) < place7(now)) : false, first = now ? plus(now, 7 * (weeks + (over ? 1 : 0)) - place7(now)) : "", dayOf = (d: number) => plus(first, sunday ? d % 7 : d - 1);
  const held = useCall<Days>(now && slots.data ? `/masters/days?since=${first}&until=${plus(first, 6)}` : "");
  const error = [slots, classes, start, held].find((x) => x.error && !x.data)?.error, again = () => (slots.again(), start.again(), held.again());
  if (error) return <Wrong error={error} again={() => (again(), classes.again())} />;
  if (!slots.data || !classes.data || !start.data || !now || !held.data) return <Busy />;
  const real = held.data, days = schoolDays(slots.data).concat([...new Set(real.lessons.map((l) => weekdayOf(l.day)))].filter((d) => !used.includes(d))), here = days.map(dayOf), today = here.includes(now) ? weekdayOf(now) : 0;
  const day = picked || today || (here.find((d) => d > now) ? days[here.findIndex((d) => d > now)] : days[0]), hours = [...new Set([...slots.data.map((s) => hour(s.starts)), ...real.lessons.map((l) => l.at)])].sort();
  const running = [...((start.data as { around?: Hour[] }).around ?? []).filter((l) => l.live), ...(start.data.lessons as Hour[])];
  const shown = (l: DayLesson): Shown => {
    const own = l.day === now ? running.find((x) => x.class_name === l.class_name && x.subject === l.subject && (x.live ? Math.abs(minutes(x.at) - minutes(l.at)) < l.minutes : x.at === l.at)) : undefined, clock = start.data!.clock;
    const state = l.day < now ? "done" : l.day > now ? "later" : own?.live ? "live" : until(l.at, l.minutes) <= clock ? "done" : l.at <= clock ? "now" : "later";
    return { class_name: l.class_name, subject: l.subject, teacher: l.teacher, at: l.at, minutes: l.minutes, day: l.day, title: own?.title, state, row: l };
  };
  const place = new Map(classes.data.map((k, i) => [k.id, i])); // 7A before 10A, as the lists have them
  const mine = real.lessons.filter((l) => l.state !== "free" && (!klass || l.class_id === klass)).sort((a, b) => a.at.localeCompare(b.at) || place.get(a.class_id)! - place.get(b.class_id)!), week = !!klass && !small;
  const free = (d: number) => real.free.find((f) => f.day === dayOf(d)), closed = !week && free(day);
  // one day: a column for each hour; the week of a class: a column for each day
  const columns = week
    ? days.map((d) => ({ key: String(d), name: d === today ? t("sm.plan.today") : date(dayOf(d), "short"), lessons: mine.filter((l) => l.day === dayOf(d)), free: hours.find((h) => !mine.some((l) => l.day === dayOf(d) && l.at === h)), day: d, off: free(d) }))
    : hours.map((h) => ({ key: h, name: h, lessons: mine.filter((l) => l.day === dayOf(day) && l.at === h), free: h, day, off: undefined }));
  const room = (c: (typeof columns)[number]) => !c.off && (week ? !!c.free : c.lessons.length < (klass ? 1 : classes.data!.length));
  const off = (f: { name: string }) => (f.name ? f.name : t("sm.year.between_short"));
  return (
    <Page title={t("sm.plan")} act={<><Btn kind="soft" icon="teacher" onClick={() => setWin("away")}>{t("sm.away")}</Btn><Btn kind="primary" icon="plus" onClick={() => setAdd({ klass, when: "" })}>{t("sm.plan.add")}</Btn></>}>
      <div className="sm-plan__top">
        <div className="sm-week">
          <Btn kind="ghost" icon="prev" small label={t("sm.plan.before")} disabled={weeks < -3} onClick={() => (setWeeks(weeks - 1), setPicked(0))} />
          <b aria-live="polite">{t("sm.days_from", { from: date(here[0], "month"), to: date(here.at(-1)!, "month") })}</b>
          <Btn kind="ghost" icon="next" small label={t("sm.plan.after")} disabled={weeks > 50} onClick={() => (setWeeks(weeks + 1), setPicked(0))} />
        </div>
        <Link icon="flag" onClick={() => setWin("year")}>{t("sm.year")}</Link>
        <select className="uav-input uav-select-input" aria-label={t("sm.stu.class")} value={klass} onChange={(e) => setKlass(e.target.value)}>
          <option value="">{t("sm.plan.all")}</option>
          {classes.data.map((k) => <option key={k.id} value={k.id}>{t("sm.class", { name: k.name })}</option>)}
        </select>
      </div>
      {!week && days.length > 0 && <Chips label={t("sm.plan.day")} value={String(day)} options={days.map((d) => ({ value: String(d), label: d === today ? t("sm.plan.today") : date(dayOf(d), "short") }))} set={(v) => setPicked(Number(v))} />}
      {closed ? <None icon="flag" title={off(closed)} act={<Btn onClick={() => setWin("year")}>{t("sm.year")}</Btn>} /> : columns.length ? (
        <div className="sm-plan">
          {columns.map((c) => (
            <section key={c.key} className="sm-plan__col" aria-label={c.name}>
              <h2 className="sf-h2">{c.name}</h2>
              {c.off && <p className="sm-plan__free">{off(c.off)}</p>}
              {c.lessons.map((one) => {
                const l = shown(one), subject = subjectName(t, one.subject), large = week || c.lessons.length <= LARGE, on = happens(one);
                return (
                  <button key={one.slot_id + one.day + one.at} type="button" className={`sf-tap sm-plan__one${large ? " is-large" : ""}${on ? "" : " is-off"}`} onClick={() => setOpen(l)}>
                    <b dir="auto">{week ? l.at : one.class_name}</b>
                    <span className="sm-plan__what" dir="auto">{large && l.title && <strong>{l.title}</strong>}<span><Dot subject={one.subject} />{subject}</span>{!on ? <small>{t(one.state === "gone" ? "sm.plan.gone" : "sm.plan.off")}</small> : one.state === "moved" ? <small>{t("sm.plan.moved")}</small> : one.state === "cover" && <small>{one.teacher}</small>}</span>
                    {!on ? null : l.state === "live" ? <Tag kind="live">{t("sm.live")}</Tag>
                      : l.state === "done" ? <span className="sm-plan__done"><Ic name="check" size={18} weight={2.4} /><span className="ks-hidden">{t("sm.plan.over")}</span></span> : (one.state === "moved" || one.state === "cover") && <span className="sm-plan__new"><Ic name={one.state === "moved" ? "calendar" : "teacher"} size={18} /></span>}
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
      {win === "away" && <AwaySheet today={now} onClose={() => setWin("")} changed={again} />}
      {win === "year" && <YearSheet onClose={() => setWin("")} changed={again} />}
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
