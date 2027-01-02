import { useState } from "react";
import { call, Refused, upload, useCall } from "../../kit/api";
import type { Page, Role } from "../../kit/pages";
import { go, link } from "../../kit/router";
import { subjectName, useTexts } from "../../kit/texts";
import { pageCount, pageOf } from "../../kit/parts";
import { Busy, Button, Card, Dialog, Empty, FileDrop, Icon, Notice, PageHead, Pager, Pill, Progress, Select, Table, Wrong, type Column } from "../../kit/ui";
import { LISTS, ListForm, ListPage, type ListKey } from "./lists";
import { API, dayName, download, Form, fullName, hhmm, LANGS, Sure, until, useLookups, zoneName, zoneOptions, type Field, type Group, type Person, type Slot } from "./parts";
import "./masters.css";

interface Summary {
  school: { uid: string; name: string; country: string; language: string; time_zone: string };
  counts: Record<string, number>;
  practice: boolean;
}

const ORDER: (ListKey | "timetable")[] = ["years", "subjects", "curriculum", "classes", "timetable", "students", "parents", "staff", "devices", "avatars"];
const COUNTED: Record<string, string> = { curriculum: "topics", timetable: "slots" };

/** UMaster: every list of the school at a glance, the school itself, and the way to bring a whole school from Excel. */
function Overview() {
  const { t, language } = useTexts();
  const { data, error, again } = useCall<Summary>(`${API}/summary`);
  const [change, setChange] = useState(false);
  const [said, setSaid] = useState("");
  const [wrong, setWrong] = useState<Refused>();
  if (error) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const file = (path: string, name: string) => download(`${API}/excel/${path}?language=${language}`, name).catch(setWrong);
  return (
    <>
      <p className="uav-eyebrow ms-eyebrow">{t("masters.eyebrow")} · {t("masters.title")}</p>
      <PageHead title={t("masters.headline")} text={t("masters.about")}>
        <Button kind="primary" icon="upload" onClick={() => go("/masters/excel")}>{t("masters.excel.open")}</Button>
      </PageHead>
      {data.practice && <Notice title={t("masters.practice")} />}
      {said && <Notice kind="good" title={said} />}
      <Wrong error={wrong} />
      <section className="ks-card ms-school" aria-labelledby="ms-school">
        <div>
          <h2 id="ms-school">{t("masters.school")}</h2>
          <p className="ms-school__name"><bdi>{data.school.name}</bdi></p>
          <dl className="ms-facts">
            <div><dt>{t("masters.school.id")}</dt><dd className="ms-id">{data.school.uid}</dd></div>
            <div><dt>{t("masters.school.language")}</dt><dd>{t(`masters.language.${data.school.language}`)}</dd></div>
            <div><dt>{t("masters.school.zone")}</dt><dd>{zoneName(data.school.time_zone, language)}</dd></div>
            <div><dt>{t("masters.school.country")}</dt><dd>{new Intl.DisplayNames(language, { type: "region" }).of(data.school.country)}</dd></div>
          </dl>
        </div>
        <Button onClick={() => setChange(true)}>{t("masters.school_change")}</Button>
      </section>
      <h2 className="ms-h2">{t("masters.lists")}</h2>
      <div className="ms-cards">
        {ORDER.map((list) => (
          <a key={list} className="ks-card ks-card--link ms-card" href={link(`/masters/${list}`)}>
            <span className="ms-card__top">
              <Icon name={list === "timetable" ? "play" : LISTS[list].icon} size={24} />
              <span className="ms-card__count">{new Intl.NumberFormat(language).format(data.counts[COUNTED[list] ?? list] ?? 0)}</span>
            </span>
            <b>{t(`masters.list.${list}`)}</b>
            <span className="ms-card__about">{t(`masters.list.${list}.about`)}</span>
          </a>
        ))}
      </div>
      <Card title={t("masters.excel")}>
        <p className="ms-muted">{t("masters.excel.about")}</p>
        <div className="ks-row">
          <Button kind="primary" icon="upload" onClick={() => go("/masters/excel")}>{t("masters.excel.open")}</Button>
          <Button onClick={() => file("template", "umaster-template.xlsx")}>{t("masters.excel.template")}</Button>
          <Button onClick={() => file("export", "umaster.xlsx")}>{t("masters.excel.export")}</Button>
        </div>
      </Card>
      <Dialog open={change} title={t("masters.school_change")} onClose={() => setChange(false)}>
        {change && <SchoolForm start={data.school} done={(state) => (setChange(false), setSaid(t(state === "same" ? "masters.same" : "masters.saved")), again())} cancel={() => setChange(false)} />}
      </Dialog>
    </>
  );
}

function SchoolForm({ start, done, cancel }: { start: Summary["school"]; done: (state: string) => void; cancel: () => void }) {
  const { t, language } = useTexts();
  const zones = useCall<string[]>(`${API}/zones`);
  if (zones.error) return <Wrong error={zones.error} />;
  if (!zones.data) return <Busy />;
  const fields: Field[] = [
    { name: "name", kind: "text", label: t("masters.school.name") },
    { name: "language", kind: "select", label: t("masters.school.language"), options: LANGS.map((l) => ({ value: l, label: t(`masters.language.${l}`) })) },
    { name: "time_zone", kind: "select", label: t("masters.school.zone"), options: zoneOptions(zones.data, language, start.time_zone) },
  ];
  return <Form fields={fields} start={start} cancel={cancel} done={(s) => done(s.state)} save={(body) => call<{ state: string }>("PATCH", `${API}/school`, body).then((s) => ({ id: "", state: s.state }))} />;
}

interface ClassDetail extends Group {
  students_list: (Person & { seat: string })[];
  teaching: { id: string; subject: string; teacher: string }[];
  timetable: Slot[];
}

/** One class: its class teacher, its students, the teachers of its subjects and its week. Here an administrator adds a class with a teacher and three students. */
function ClassPage({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<ClassDetail>(`${API}/classes/${params.id}`);
  const [open, setOpen] = useState<"change" | "student" | "add" | "teacher" | "lesson">();
  const [lesson, setLesson] = useState<Slot>();
  const [said, setSaid] = useState("");
  const [wrong, setWrong] = useState<Refused>();
  const [out, setOut] = useState<Person>();
  if (error && error.status === 404)  // a link to a class that is not there: trying again cannot help
    return <><Back /><Wrong error={error} /><Button onClick={() => go("/masters/classes")}>{t("masters.back_classes")}</Button></>;
  if (error) return <><Back /><Wrong error={error} again={again} /></>;
  if (!data) return <Busy />;
  const ok = (text = t("masters.saved")) => (setOpen(undefined), setLesson(undefined), setWrong(undefined), setSaid(text), again());
  const fail = (e: Refused) => (setSaid(""), setWrong(e));
  const here = data.students_list.filter((s) => !s.left_on);
  return (
    <>
      <Back />
      <PageHead title={t("masters.class.title", { name: data.name })} text={t("masters.class.about", { grade: String(data.grade), year: data.year })}>
        <Button onClick={() => setOpen("change")}>{t("masters.change")}</Button>
      </PageHead>
      <p className="ms-lead">
        <Icon name="user" size={20} /> {data.in_charge_name ? t("masters.class.lead", { name: data.in_charge_name }) : t("masters.class.no_lead")} · <span className="ms-id">{data.uid}</span>
      </p>
      {said && <Notice kind="good" title={said} />}
      <Wrong error={wrong} />
      <Card title={`${t("masters.class.students")} · ${new Intl.NumberFormat().format(here.length)}`}>
        <div className="ks-row">
          <Button kind="primary" icon="plus" onClick={() => setOpen("student")}>{t("masters.class.new_student")}</Button>
          <Button onClick={() => setOpen("add")}>{t("masters.class.add_student")}</Button>
        </div>
        {here.length ? (
          <Table title={t("masters.class.students")} rows={here} rowKey={(s) => s.id} columns={[
            { title: t("masters.col.name"), cell: (s) => <b dir="auto">{fullName(s)}</b> },
            { title: t("masters.col.id"), cell: (s) => <span className="ms-id">{s.uid}</span> },
            { title: t("masters.field.seat"), cell: (s) => s.seat || "–" },
            { title: t("masters.actions"), cell: (s) => <Button kind="ghost" small onClick={() => setOut(s)}>{t("masters.class.remove")}</Button> },
          ]} />
        ) : <Empty title={t("masters.class.empty_students")} />}
      </Card>
      <Card title={t("masters.class.teachers")}>
        <div className="ks-row"><Button icon="plus" onClick={() => setOpen("teacher")}>{t("masters.class.assign")}</Button></div>
        {data.teaching.length ? (
          <Table title={t("masters.class.teachers")} rows={data.teaching} rowKey={(x) => x.id} columns={[
            { title: t("masters.field.subject"), cell: (x) => <b dir="auto">{subjectName(t, x.subject)}</b> },
            { title: t("masters.field.teacher"), cell: (x) => <span dir="auto">{x.teacher}</span> },
            { title: t("masters.actions"), cell: (x) => <Button kind="ghost" small onClick={() => call("DELETE", `${API}/teaching/${x.id}`).then(() => ok(t("masters.deleted")), fail)}>{t("kit.delete")}</Button> },
          ]} />
        ) : <Empty title={t("masters.class.empty_teachers")} />}
      </Card>
      <Card title={t("masters.class.week")}>
        <div className="ks-row"><Button icon="plus" onClick={() => setOpen("lesson")}>{t("masters.class.new_lesson")}</Button></div>
        <Week slots={data.timetable} edit={setLesson} />
      </Card>
      <Dialog open={open === "change"} title={t("masters.change")} onClose={() => setOpen(undefined)}>
        {open === "change" && <ListForm list="classes" row={data} done={(s) => ok(t(s.state === "same" ? "masters.same" : "masters.saved"))} cancel={() => setOpen(undefined)} />}
      </Dialog>
      <Dialog open={open === "student"} title={t("masters.class.new_student")} onClose={() => setOpen(undefined)}>
        {open === "student" && <ListForm list="students" start={{ class_id: data.id }} done={() => ok()} cancel={() => setOpen(undefined)} />}
      </Dialog>
      <Dialog open={open === "add"} title={t("masters.class.add_student")} onClose={() => setOpen(undefined)}>
        {open === "add" && <AddStudent group={data} done={() => ok()} cancel={() => setOpen(undefined)} />}
      </Dialog>
      <Dialog open={open === "teacher"} title={t("masters.class.assign")} onClose={() => setOpen(undefined)}>
        {open === "teacher" && <Assign group={data} done={() => ok()} cancel={() => setOpen(undefined)} />}
      </Dialog>
      <Dialog open={open === "lesson" || !!lesson} title={lesson ? t("masters.change") : t("masters.class.new_lesson")} onClose={() => (setOpen(undefined), setLesson(undefined))}>
        {(open === "lesson" || lesson) && <LessonForm classId={data.id} row={lesson} done={(text) => ok(text)} cancel={() => (setOpen(undefined), setLesson(undefined))} />}
      </Dialog>
      <Sure open={!!out} title={out ? t("masters.class.sure_remove", { name: fullName(out) }) : ""} yesLabel={t("masters.class.remove")} no={() => setOut(undefined)}
            yes={() => { const s = out!; setOut(undefined); call("DELETE", `${API}/classes/${data.id}/students/${s.id}`).then(() => ok(), fail); }} />
    </>
  );
}

function Back() {
  const { t } = useTexts();
  return <a className="ms-back" href={link("/masters/classes")}><Icon name="arrowLeft" size={18} /> {t("masters.list.classes")}</a>;
}

function AddStudent({ group, done, cancel }: { group: ClassDetail; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const look = useLookups({ students: true });
  const ids = new Set(group.students_list.map((s) => s.id));
  if (look.error) return <Wrong error={look.error} />;
  if (!look.ready) return <Busy />;
  return <Form fields={[{ name: "person_id", kind: "select", label: t("masters.field.student"), options: look.students.filter((s) => !ids.has(s.value)) }, { name: "seat", kind: "text", label: t("masters.field.seat"), optional: true }]}
               cancel={cancel} done={done} save={(body) => call<{ changed: boolean }>("POST", `${API}/classes/${group.id}/students`, body).then(() => ({ id: "", state: "changed" }))} />;
}

function Assign({ group, done, cancel }: { group: ClassDetail; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const look = useLookups({ subjects: true, staff: true });
  if (look.error) return <Wrong error={look.error} />;
  if (!look.ready) return <Busy />;
  return <Form fields={[{ name: "subject_id", kind: "select", label: t("masters.field.subject"), options: look.subjects }, { name: "person_id", kind: "select", label: t("masters.field.teacher"), options: look.teachers }]}
               cancel={cancel} done={done} save={(body) => call("POST", `${API}/teaching`, { ...body, class_id: group.id })} />;
}

function LessonForm({ classId, row, done, cancel }: { classId: string; row?: Slot; done: (text: string) => void; cancel: () => void }) {
  const { t, language } = useTexts();
  const look = useLookups({ subjects: true, staff: true });
  const [sure, setSure] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  if (look.error) return <Wrong error={look.error} />;
  if (!look.ready) return <Busy />;
  const fields: Field[] = [
    { name: "subject_id", kind: "select", label: t("masters.field.subject"), options: look.subjects },
    { name: "person_id", kind: "select", label: t("masters.field.teacher"), options: look.teachers, optional: true },
    { name: "weekday", kind: "select", label: t("masters.field.day"), options: [7, 1, 2, 3, 4, 5, 6].map((d) => ({ value: String(d), label: dayName(language, d) })) },
    { name: "starts", kind: "time", label: t("masters.field.starts") },
    { name: "minutes", kind: "number", label: t("masters.field.minutes"), min: 5, max: 240 },
  ];
  return (
    <>
      <Form fields={fields} start={row ?? { minutes: 45, starts: "08:00", weekday: 7 }} cancel={cancel} done={(s) => done(t(s.state === "same" ? "masters.same" : "masters.saved"))}
            save={(body) => call(row ? "PATCH" : "POST", row ? `${API}/slots/${row.id}` : `${API}/slots`, { ...body, weekday: Number(body.weekday), class_id: classId })} />
      {row && (
        <div className="ms-danger-zone">
          <Wrong error={wrong} />
          <Button kind="ghost" onClick={() => setSure(true)}>{t("kit.delete")}</Button>
          <Sure open={sure} title={t("masters.sure_delete", { name: `${subjectName(t, row.subject)} · ${dayName(language, row.weekday)} ${hhmm(row.starts)}` })} no={() => setSure(false)}
                yes={() => call("DELETE", `${API}/slots/${row.id}`).then(() => done(t("masters.deleted")), (e: Refused) => (setSure(false), setWrong(e)))} />
        </div>
      )}
    </>
  );
}

/** A week: one column for each day with lessons, the lessons in their order. On a phone the days stand one below the other. */
function Week({ slots, edit, showClass = false }: { slots: Slot[]; edit: (slot: Slot) => void; showClass?: boolean }) {
  const { t, language } = useTexts();
  if (!slots.length) return <Empty title={t("masters.week.empty")} />;
  const days = [7, 1, 2, 3, 4, 5, 6].filter((d) => slots.some((s) => s.weekday === d));
  return (
    <div className="ms-week">
      {days.map((day) => (
        <section key={day} className="ms-day" aria-label={dayName(language, day)}>
          <h2 id={`ms-day-${day}`}>{dayName(language, day)}</h2>
          <ol>
            {slots.filter((s) => s.weekday === day).sort((a, b) => a.starts.localeCompare(b.starts)).map((s) => (
              <li key={s.id}>
                <button type="button" className="ms-lesson" aria-describedby={`ms-day-${day}`} onClick={() => edit(s)}>
                  <span className="ms-lesson__time">{t("masters.week.until", { from: hhmm(s.starts), to: until(s.starts, s.minutes) })}</span>
                  <b dir="auto">{subjectName(t, s.subject)}</b>
                  <span dir="auto">{s.teacher ?? "–"}{showClass && ` · ${s.class_name}`}</span>
                </button>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  );
}

/** The timetable of one class, chosen from all classes. */
function Timetable() {
  const { t } = useTexts();
  const classes = useCall<Group[]>(`${API}/classes`);
  const [chosen, setChosen] = useState("");
  const group = chosen || classes.data?.[0]?.id || "";
  const slots = useCall<Slot[]>(group ? `${API}/slots?class_id=${group}` : "");
  const [open, setOpen] = useState<Slot | "new">();
  const [said, setSaid] = useState("");
  if (classes.error) return <Wrong error={classes.error} again={classes.again} />;
  if (!classes.data) return <Busy />;
  return (
    <>
      <a className="ms-back" href={link("/masters")}><Icon name="arrowLeft" size={18} /> {t("masters.back_to")}</a>
      <PageHead title={t("masters.list.timetable")} text={t("masters.list.timetable.about")}>
        {group && <Button kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("masters.class.new_lesson")}</Button>}
      </PageHead>
      {said && <Notice kind="good" title={said} />}
      {classes.data.length ? (
        <Card>
          <div className="ms-search">
            <Select label={t("masters.week.choose")} value={group} onChange={(e) => (setChosen(e.target.value), setSaid(""))} options={classes.data.map((k) => ({ value: k.id, label: `${k.name} · ${k.year}` }))} />
          </div>
          <Wrong error={slots.error} again={slots.again} />
          {slots.data ? <Week slots={slots.data} edit={setOpen} /> : !slots.error && <Busy />}
        </Card>
      ) : <Empty title={t("kit.nothing")} />}
      <Dialog open={!!open} title={open === "new" ? t("masters.class.new_lesson") : t("masters.change")} onClose={() => setOpen(undefined)}>
        {open && <LessonForm classId={group} row={open === "new" ? undefined : open} done={(text) => (setOpen(undefined), setSaid(text), slots.again())} cancel={() => setOpen(undefined)} />}
      </Dialog>
    </>
  );
}

interface Fault {
  sheet: string;
  row: number;
  column: string | null;
  code: string;
  say: string;
  values: Record<string, string>;
}
interface Checked {
  sheets: { sheet: string; rows: number; new: number; changed: number; same: number; faults: number }[];
  faults: Fault[];
  warnings: Fault[];
  saved: boolean;
}

/** A whole school from one Excel file: choose it, see the preview with every fault by sheet and row, then save everything or nothing. */
function ExcelPage() {
  const { t, language } = useTexts();
  const summary = useCall<Summary>(`${API}/summary`);
  const [file, setFile] = useState<File>();
  const [result, setResult] = useState<Checked>();
  const [phase, setPhase] = useState<"idle" | "checking" | "saving" | "saved">("idle");
  const [wrong, setWrong] = useState<Refused>();
  const [sent, setSent] = useState(0);
  const [stop, setStop] = useState<AbortController>();
  const [stopped, setStopped] = useState(false);

  const send = (path: "check" | "save", chosen: File, then: (r: Checked) => void) => {
    const line = new AbortController();
    setSent(0), setStop(line), setWrong(undefined), setStopped(false);
    upload<Checked>(`${API}/excel/${path}`, [chosen], { name: "file", progress: setSent, signal: line.signal })
      .then(then, (e: Refused) => (e.problem.code === "stopped" ? setStopped(true) : setWrong(e), setPhase("idle")))
      .finally(() => setStop(undefined));
  };
  const check = (chosen?: File) => {
    if (!chosen) return;
    setFile(chosen), setResult(undefined), setPhase("checking");
    send("check", chosen, (r) => (setResult(r), setPhase("idle")));
  };
  const save = () => (setPhase("saving"), send("save", file!, (r) => (setResult(r), setPhase("saved"))));
  const file2 = (path: string, name: string) => download(`${API}/excel/${path}?language=${language}`, name).catch(setWrong);
  const total = (k: "new" | "changed") => result?.sheets.reduce((n, s) => n + s[k], 0) ?? 0;

  return (
    <>
      <a className="ms-back" href={link("/masters")}><Icon name="arrowLeft" size={18} /> {t("masters.back_to")}</a>
      <PageHead title={t("masters.excel")} text={t("masters.excel.about")} />
      <div className="ks-row">
        <Button onClick={() => file2("template", "umaster-template.xlsx")}>{t("masters.excel.template")}</Button>
        {summary.data?.practice && <Button onClick={() => file2("practice", "umaster-practice-school.xlsx")}>{t("masters.excel.practice")}</Button>}
      </div>
      <FileDrop label={t("masters.excel.choose")} hint={t("masters.excel.only")} accept={[".xlsx"]} max={1} maxTotal={MOST_BYTES} disabled={phase === "checking" || phase === "saving"} onFiles={(files) => check(files[0])} />
      {(phase === "checking" || phase === "saving") && (
        <div className="ms-sending" role="status">
          <Progress label={t(phase === "checking" ? "masters.excel.checking" : "masters.excel.saving")} value={sent < 1 ? sent : undefined} />
          {stop && sent < 1 && <Button onClick={() => stop.abort()}>{t("masters.excel.stop")}</Button>}
        </div>
      )}
      <Wrong error={wrong} />
      {stopped && phase === "idle" && <Notice kind="info" title={t("masters.excel.stopped")} />}
      {phase === "saved" && (
        <Notice kind="good" title={t("masters.excel.done", { new: String(total("new")), changed: String(total("changed")) })}>
          <Button small onClick={() => go("/masters")}>{t("masters.back_to")}</Button>
        </Notice>
      )}
      {result && phase !== "saved" && file && <Preview result={result} name={file.name} save={save} again={() => (setFile(undefined), setResult(undefined))} busy={phase !== "idle"} />}
    </>
  );
}

/** Every fault of a file, a hundred on each page: none is left out without a word. */
function Faults({ title, rows, columns }: { title: string; rows: Fault[]; columns: Column<Fault>[] }) {
  const { t, language } = useTexts();
  const [page, setPage] = useState(1);
  const size = 100, number = (n: number) => new Intl.NumberFormat(language).format(n);
  const pages = pageCount(rows.length, size);
  return (
    <>
      {pages > 1 && <p className="ms-muted" role="status">{t("masters.excel.part", { from: number((page - 1) * size + 1), to: number(Math.min(page * size, rows.length)), all: number(rows.length) })}</p>}
      <Table title={title} rows={pageOf(rows, page, size)} rowKey={(f) => `${f.sheet}-${f.row}-${f.column}-${f.code}-${f.values.title ?? ""}`} columns={columns} />
      <Pager page={page} pages={pages} onPage={setPage} />
    </>
  );
}

function Preview({ result, name, save, again, busy }: { result: Checked; name: string; save: () => void; again: () => void; busy: boolean }) {
  const { t } = useTexts();
  const say = (f: Fault) => {
    for (const key of [...(f.code === "wrong_value" && f.column ? [`masters.wrong.${f.column}`] : []), `masters.fault.${f.code}`, `problem.${f.code}`]) {
      const text = t(key, f.values);
      if (text !== key) return text;
    }
    return f.say;
  };
  const column = (c: string | null) => (c ? t(c === "uid" ? "masters.col.id" : `masters.field.${c}`) : "–");
  const faultColumns = [
    { title: t("masters.excel.sheet"), cell: (f: Fault) => (f.sheet ? t(`masters.sheet.${f.sheet}`) : <bdi>{f.values.title}</bdi>) },
    { title: t("masters.excel.row"), cell: (f: Fault) => String(f.row), number: true },
    { title: t("masters.excel.column"), cell: (f: Fault) => column(f.column) },
    { title: t("masters.excel.what"), cell: (f: Fault) => <span dir="auto">{say(f)}</span> },
  ];
  const bad = new Set(result.faults.map((f) => `${f.sheet}${f.row}`)).size;
  return (
    <>
      <Card title={t("masters.excel.preview", { file: name })}>
        {bad ? <Notice kind="bad" title={t("masters.excel.not_ready", { n: bad })} /> : <Notice kind="good" title={t("masters.excel.ready")} />}
        <Table title={t("masters.excel.preview", { file: name })} rows={result.sheets} rowKey={(s) => s.sheet} columns={[
          { title: t("masters.excel.sheet"), cell: (s) => <b>{t(`masters.sheet.${s.sheet}`)}</b> },
          { title: t("masters.excel.rows"), cell: (s) => String(s.rows), number: true },
          { title: t("masters.excel.new"), cell: (s) => String(s.new), number: true },
          { title: t("masters.excel.changed"), cell: (s) => String(s.changed), number: true },
          { title: t("masters.excel.unchanged"), cell: (s) => String(s.same), number: true },
          { title: t("masters.excel.faults"), cell: (s) => (s.faults ? <Pill kind="bad">{String(s.faults)}</Pill> : <Pill kind="good">0</Pill>), number: true },
        ]} />
        <div className="ks-row">
          <Button kind="primary" onClick={save} disabled={busy || !!result.faults.length}>{t("masters.excel.save")}</Button>
          <Button onClick={again}>{t("masters.excel.another")}</Button>
        </div>
      </Card>
      {result.faults.length > 0 && (
        <Card title={t("masters.excel.faults_title")}>
          <Faults title={t("masters.excel.faults_title")} rows={result.faults} columns={faultColumns} />
        </Card>
      )}
      {result.warnings.length > 0 && (
        <Card title={t("masters.excel.warnings")}>
          <Faults title={t("masters.excel.warnings")} rows={result.warnings} columns={faultColumns} />
        </Card>
      )}
    </>
  );
}

const ADMIN: Role[] = ["school_admin"];
/** As much as the service takes in one Excel file (MOST_MB in excel.py; 1 MB = 1024 × 1024 bytes). */
const MOST_BYTES = 5 * 1024 * 1024;

const LIST_PAGES = (Object.keys(LISTS) as ListKey[]).map((list): Page => ({ path: `/masters/${list}`, title: `masters.list.${list}`, roles: ADMIN, view: () => <ListPage list={list} /> }));

/** Only the school's office sees UMaster: a teacher sees no list that he may not change. The service checks it again on every call. */
export const pages: Page[] = [
  { path: "/masters", title: "masters.title", roles: ADMIN, menu: { order: 32, icon: "layout" }, view: Overview },
  ...LIST_PAGES,
  { path: "/masters/classes/:id", title: "masters.list.classes", roles: ADMIN, view: ClassPage },
  { path: "/masters/timetable", title: "masters.list.timetable", roles: ADMIN, view: Timetable },
  { path: "/masters/excel", title: "masters.excel", roles: ADMIN, view: ExcelPage },
];
