import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Ask, Badge, Btn, Chips, Dot, Line, Lines, None, Note, OnOff, Quiet, Sheet, Steps } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { useDate } from "./days";
import { fullName, useDo, useRoomName, type Klass, type Pupil, type Room, type Subject } from "./office";

type Staff = Pupil & { roles: string[] };
type Win = "" | "class" | "subjects" | "year";

/** What a school sets up now and then: a new class, its subjects with their topics, and the next school year. One button on the page of the students opens it. */
export function SetUp({ classes, onClose, again }: { classes: Klass[]; onClose: () => void; again: () => void }) {
  const { t } = useTexts(), [win, setWin] = useState<Win>("");
  if (win === "class") return <ClassForm classes={classes} onClose={() => setWin("")} done={() => (again(), onClose())} />;
  if (win === "subjects") return <Subjects grades={[...new Set(classes.map((k) => k.grade))]} onClose={() => setWin("")} />;
  if (win === "year") return <NewYear onClose={() => setWin("")} done={() => (again(), onClose())} />;
  return (
    <Sheet title={t("sm.set")} onClose={onClose} foot={<Btn onClick={onClose}>{t("kit.close")}</Btn>}>
      <Lines>
        <Line lead={<Badge icon="users" />} name={t("sm.set.class")} sub={t("sm.set.class_sub")} onClick={() => setWin("class")} />
        <Line lead={<Badge icon="book" />} name={t("sm.set.subjects")} sub={t("sm.set.subjects_sub")} onClick={() => setWin("subjects")} />
        <Line lead={<Badge icon="up" />} name={t("sm.set.year")} sub={t("sm.set.year_sub")} onClick={() => setWin("year")} />
      </Lines>
    </Sheet>
  );
}

/** A new class, or what is known about one: name, grade, who is in charge, and its room. */
export function ClassForm({ klass, classes, onClose, done }: { klass?: Klass; classes: Klass[]; onClose: () => void; done: (gone?: boolean) => void }) {
  const { t } = useTexts(), roomName = useRoomName(), { busy, wrong, run } = useDo();
  const staff = useCall<Staff[]>("/masters/people/staff"), rooms = useCall<Room[]>("/masters/rooms"), years = useCall<{ years: { id: string; name: string; now: boolean; starts_on: string }[]; today: string }>("/masters/calendar");
  const mine = rooms.data?.find((r) => r.class_id === klass?.id && klass);
  const [name, setName] = useState(klass?.name ?? ""), [grade, setGrade] = useState(String(klass?.grade ?? "")), [who, setWho] = useState(klass?.in_charge ?? ""), [room, setRoom] = useState<string>(), [gone, setGone] = useState(false);
  const year = klass?.year_id ?? classes[0]?.year_id ?? (years.data?.years.find((y) => y.now) ?? years.data?.years.find((y) => y.starts_on > years.data!.today))?.id, place = room ?? mine?.id ?? "";
  const put = (r: Room, class_id: string | null) => call("PATCH", `/masters/rooms/${r.id}`, { name: r.name, class_id, seats: r.seats, things: r.things });
  const save = () => run(async () => {
    const body = { name, grade: Number(grade), year_id: year, in_charge: who || null }, made = klass ? klass.id : (await call<{ id: string }>("POST", "/masters/classes", body)).id;
    if (klass) await call("PATCH", `/masters/classes/${klass.id}`, body);
    if (place !== (mine?.id ?? "")) {
      if (mine) await put(mine, null);
      const next = rooms.data?.find((r) => r.id === place);
      if (next) await put(next, made);
    }
  }).then((ok) => ok && (tell(t(klass ? "kit.saved" : "sm.set.class_made", { name })), done()));
  if (gone && klass) return <Ask title={t("sm.set.class_gone_ask", { name: klass.name })} yes={t("sm.set.class_gone")} onClose={() => setGone(false)} onYes={() => run(() => call("DELETE", `/masters/classes/${klass.id}`)).then((ok) => (setGone(false), ok && done(true)))}>{t("sm.set.class_gone_sub")}</Ask>;
  return (
    <Sheet title={klass ? t("sm.class", { name: klass.name }) : t("sm.set.class")} onClose={onClose} busy={busy}
      foot={<>{klass && !klass.students && <Btn kind="warn" onClick={() => setGone(true)}>{t("sm.set.class_gone")}</Btn>}<Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!name.trim() || grade === "" || !year} onClick={save}>{t("kit.save")}</Btn></>}>
      <Wrong error={wrong ?? staff.error ?? rooms.error} />
      {years.data && !year && <Note kind="warn" icon="calendar" title={t("sm.set.no_year")} />}
      <div className="sm-plan-own">
        <TextInput label={t("sm.set.class_name")} value={name} maxLength={20} data-first onChange={(e) => (setName(e.target.value), !klass && setGrade(/^\d+/.exec(e.target.value)?.[0] ?? grade))} />
        <Select label={t("sm.set.grade")} value={grade} onChange={(e) => setGrade(e.target.value)} options={[{ value: "", label: t("sm.choose") }, ...Array.from({ length: 13 }, (_, i) => ({ value: String(i), label: String(i) }))]} />
      </div>
      <Select label={t("sm.set.in_charge")} optional value={who} onChange={(e) => setWho(e.target.value)} options={[{ value: "", label: t("sm.set.nobody") }, ...(staff.data ?? []).filter((p) => p.roles.includes("teacher") && !p.left_on).map((p) => ({ value: p.id, label: fullName(p) }))]} />
      <Select label={t("sm.set.room")} optional value={place} onChange={(e) => setRoom(e.target.value)} options={[{ value: "", label: t("sm.les.no_room") }, ...(rooms.data ?? []).filter((r) => !r.class_id || r.id === mine?.id).map((r) => ({ value: r.id, label: roomName(r) }))]} />
    </Sheet>
  );
}

const USUAL = ["Mathematics", "English", "Hebrew", "Arabic", "Science", "History"];
type Known = Subject & { topics: number; teachers: number };
interface Topic { id: string; subject_id: string; grade: number; code: string; name: string; place: number }

function Subjects({ grades, onClose }: { grades: number[]; onClose: () => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), { data, error, again } = useCall<Known[]>("/masters/subjects");
  const [one, setOne] = useState<Known>(), [adds, setAdds] = useState(false), [name, setName] = useState(""), usual = USUAL.filter((n) => !data?.some((s) => s.name === n));
  const add = (n: string) => run(() => call("POST", "/masters/subjects", { name: n })).then((ok) => ok && (tell(t("sm.set.subject_made", { name: subjectName(t, n) })), setName(""), setAdds(false), again()));
  if (one) return <Topics subject={one} grades={grades} onClose={() => (setOne(undefined), again())} />;
  if (adds)
    return (
      <Sheet title={t("sm.set.subject_new")} onClose={() => setAdds(false)} busy={busy} foot={<><Btn onClick={() => setAdds(false)}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!name.trim()} onClick={() => add(name)}>{t("kit.save")}</Btn></>}>
        <Wrong error={wrong} />
        {usual.length > 0 && <Chips label={t("sm.set.subject_new")} value={name} set={setName} options={usual.map((n) => ({ value: n, label: subjectName(t, n) }))} />}
        <TextInput label={t("sm.set.subject_name")} value={usual.includes(name) ? subjectName(t, name) : name} maxLength={80} onChange={(e) => setName(e.target.value)} />
      </Sheet>
    );
  return (
    <Sheet title={t("sm.set.subjects")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.back")}</Btn><Btn kind="primary" icon="plus" onClick={() => setAdds(true)}>{t("sm.set.subject_new")}</Btn></>}>
      <Wrong error={wrong ?? error} again={again} />
      {!data ? !error && <Busy /> : data.length ? <Lines>{data.map((s) => <Line key={s.id} lead={<Dot subject={s.name} />} name={subjectName(t, s.name)} sub={t("sm.set.topics_n", { n: s.topics })} onClick={() => setOne(s)} />)}</Lines> : <None icon="book" title={t("sm.set.no_subjects")} />}
    </Sheet>
  );
}

/** The topics of one subject, grade by grade, in the order in which they are taught. */
function Topics({ subject, grades, onClose }: { subject: Known; grades: number[]; onClose: () => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), { data, error, again } = useCall<Topic[]>(`/masters/topics?subject_id=${subject.id}`);
  const all = [...new Set([...grades, ...(data ?? []).map((x) => x.grade)])].sort((a, b) => a - b), [picked, setGrade] = useState<string>(), grade = picked ?? String(data?.[0]?.grade ?? all[0] ?? ""), [name, setName] = useState(""), [gone, setGone] = useState<Topic | "subject">();
  const list = (data ?? []).filter((x) => String(x.grade) === grade), title = subjectName(t, subject.name);
  const add = () => run(() => call("POST", "/masters/topics", { subject_id: subject.id, grade: Number(grade), name })).then((ok) => ok && (setName(""), again()));
  if (gone) return <Ask title={t("sm.year.gone_ask", { name: gone === "subject" ? title : gone.name })} yes={t("sm.year.gone")} onClose={() => setGone(undefined)}
    onYes={() => run(() => call("DELETE", gone === "subject" ? `/masters/subjects/${subject.id}` : `/masters/topics/${gone.id}`)).then((ok) => (setGone(undefined), ok && (gone === "subject" ? onClose() : again())))}>{t("sm.set.topic_gone_sub")}</Ask>;
  return (
    <Sheet title={title} sub={t("sm.set.topics_sub")} onClose={onClose} busy={busy} foot={<>{data && !data.length && !subject.teachers && <Btn kind="warn" onClick={() => setGone("subject")}>{t("sm.set.subject_gone")}</Btn>}<Btn kind="primary" onClick={onClose}>{t("kit.back")}</Btn></>}>
      <Wrong error={wrong ?? error} again={again} />
      {all.length > 1 && <Chips label={t("sm.set.grade")} value={grade} set={setGrade} options={all.map((g) => ({ value: String(g), label: t("sm.set.grade_n", { n: g }) }))} />}
      {!data ? !error && <Busy /> : list.length ? <Lines>{list.map((x) => <Line key={x.id} name={x.name} right={<Btn small kind="ghost" icon="bin" label={t("sm.year.gone_ask", { name: x.name })} onClick={() => setGone(x)} />} />)}</Lines> : <Quiet>{t("sm.set.no_topics")}</Quiet>}
      {grade !== "" && (
        <form className="sm-add" onSubmit={(e) => (e.preventDefault(), void add())}>
          <TextInput label={t("sm.set.topic_new")} value={name} maxLength={160} onChange={(e) => setName(e.target.value)} />
          <Btn type="submit" icon="plus" busy={busy} disabled={!name.trim()}>{t("sm.set.topic_add")}</Btn>
        </form>
      )}
    </Sheet>
  );
}

interface Up { year: string; name: string; starts_on: string; ends_on: string; twice: boolean; back: string | null; classes: { id: string; name: string; grade: number; students: number; teacher: string; new_name: string; new_grade: number; leaves: boolean }[] }

/** The next school year in two steps: when it is, and what becomes of each class. Nothing is saved before the last button. */
function NewYear({ onClose, done }: { onClose: () => void; done: () => void }) {
  const { t } = useTexts(), { data, error, again } = useCall<Up>("/masters/up"), { busy, wrong, run } = useDo();
  const undo = () => run(() => call("DELETE", `/masters/up/${data!.back}`)).then((ok) => ok && (tell(t("sm.up.back_done")), again()));
  if (data && !data.twice && data.classes.length) return <UpForm key={data.name} look={data} onClose={onClose} done={done} />;
  return (
    <Sheet title={t("sm.set.year")} onClose={onClose} busy={busy} foot={<>{data?.back && <Btn kind="warn" busy={busy} onClick={undo}>{t("sm.up.back")}</Btn>}<Btn kind="primary" onClick={onClose}>{t("kit.back")}</Btn></>}>
      <Wrong error={wrong ?? error} again={again} />
      {!data ? !error && <Busy /> : data.twice ? <Note kind="good" icon="calendar" title={t("sm.up.there")}>{data.back && t("sm.up.there_sub")}</Note> : <None icon="users" title={t("sm.stu.no_classes")} />}
    </Sheet>
  );
}
function UpForm({ look, onClose, done }: { look: Up; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), date = useDate(), { busy, wrong, run } = useDo(), [at, setAt] = useState(0), [f, setF] = useState({ name: look.name, starts_on: look.starts_on, ends_on: look.ends_on }), [take, setTake] = useState(true), [rows, setRows] = useState(look.classes);
  const set = (id: string, part: Partial<Up["classes"][number]>) => setRows(rows.map((r) => (r.id === id ? { ...r, ...part } : r))), go = rows.filter((r) => !r.leaves);
  const save = () => run(() => call("POST", "/masters/up", { ...f, take, classes: rows.map((r) => ({ id: r.id, name: r.new_name, leaves: r.leaves })) })).then((ok) => ok && (tell(t("sm.up.done", { name: f.name })), done()));
  return (
    <Sheet title={t("sm.set.year")} sub={t("sm.up.sub", { name: look.year })} width={620} onClose={onClose} busy={busy}
      foot={<><Btn onClick={() => (at ? setAt(0) : onClose())}>{t("kit.back")}</Btn>{at ? <Btn kind="primary" busy={busy} disabled={!go.length || go.some((r) => !r.new_name.trim())} onClick={save}>{t("sm.up.go", { name: f.name })}</Btn> : <Btn kind="primary" disabled={!f.name.trim() || !f.starts_on || f.ends_on <= f.starts_on} onClick={() => setAt(1)}>{t("sm.up.look")}</Btn>}</>}>
      <Steps label={t("sm.set.year")} at={at} steps={[t("sm.up.when"), t("sm.up.classes")]} />
      <Wrong error={wrong} />
      {at === 0 ? (
        <>
          <TextInput label={t("sm.up.name")} value={f.name} maxLength={40} data-first onChange={(e) => setF({ ...f, name: e.target.value })} />
          <div className="sm-plan-own">
            <TextInput label={t("sm.from")} type="date" value={f.starts_on} onChange={(e) => setF({ ...f, starts_on: e.target.value })} />
            <TextInput label={t("sm.until")} type="date" min={f.starts_on} value={f.ends_on} onChange={(e) => setF({ ...f, ends_on: e.target.value })} />
          </div>
          <OnOff icon="calendar" name={t("sm.up.take")} sub={t("sm.up.take_sub")} on={take} set={setTake} />
        </>
      ) : (
        <>
          <ul className="sm-up">
            {rows.map((r) => (
              <li key={r.id}>
                <b dir="auto">{r.name}</b><span className="sf-quiet">{t("sm.students_n", { n: r.students })}</span>
                {r.leaves ? <span>{t("sm.up.leaves")}</span> : <input className="uav-input" aria-label={t("sm.up.new_name", { name: r.name })} value={r.new_name} maxLength={20} dir="auto" onChange={(e) => set(r.id, { new_name: e.target.value })} />}
                <Btn small kind="ghost" onClick={() => set(r.id, { leaves: !r.leaves })}>{t(r.leaves ? "sm.up.goes" : "sm.up.ends")}</Btn>
              </li>
            ))}
          </ul>
          <Quiet>{t("sm.up.stays", { name: look.year, day: date(f.starts_on) })}</Quiet>
        </>
      )}
    </Sheet>
  );
}
