import { useMemo, useState } from "react";
import { call, upload, useCall, type Refused } from "../../kit/api";
import { Badge, Bars, Btn, Cards, Face, Find, Fold, Go, Line, Lines, Link, Need, None, Note, OneFold, Page, Quiet, Sheet, Tile, Views, colourOf, useCompact } from "../../kit/simple";
import { go } from "../../kit/router";
import { useStart } from "../../kit/start";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, FileDrop, Progress, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { Access, CodeSheet, LockedNote } from "./Account";
import { ClassForm, SetUp } from "./School";
import { download, fullName, useDo, type Klass, type Locked, type Pupil, type StartCode } from "./office";

type Listed = Pupil & { class_id: string | null; class_name: string | null };
const NONE = "none"; // the address of those who are in no class yet
const SHOWN = 8; // lines of a search before "type more letters"

/** Canvas "SmStudents": the classes first; whoever looks for one student types the name. */
export function Students() {
  const { t } = useTexts(), small = useCompact();
  const classes = useCall<Klass[]>("/masters/classes"), start = useStart(), [find, setFind] = useState(""), people = useCall<Listed[]>(find.trim() ? "/masters/people/students" : "");
  const [open, setOpen] = useState<"" | "add" | "ways" | "set">(""), [one, setOne] = useState<Listed>(), [year, setYear] = useState("");
  const found = useMemo(() => {
    const words = find.trim().toLowerCase().split(/\s+/);
    return people.data?.filter((p) => words.every((w) => `${p.given_name} ${p.family_name} ${p.uid}`.toLowerCase().includes(w))) ?? [];
  }, [people.data, find]);
  const again = () => (classes.again(), start.again(), people.again());
  if (classes.error && !classes.data) return <Wrong error={classes.error} again={classes.again} />;
  if (!classes.data) return <Busy />;
  const without = start.data?.steps.find((s) => s.key === "without_class")?.n ?? 0;
  const now = classes.data.filter((k) => k.now), years = [...new Map(classes.data.map((k) => [k.year_id, k.year])).entries()].reverse(), shown = year ? classes.data.filter((k) => k.year_id === year) : now, other = !!year && !shown.some((k) => k.now);
  return (
    <Page title={t("sm.students")} act={<Btn kind="primary" icon="plus" onClick={() => setOpen("add")}>{t("sm.stu.add")}</Btn>}>
      <div className="sf-row"><Find label={t("sm.stu.find")} value={find} set={setFind} />{!small && <Btn icon="qr" onClick={() => setOpen("ways")}>{t("sm.stu.ways")}</Btn>}<Btn icon="sliders" label={small ? t("sm.set") : undefined} onClick={() => setOpen("set")}>{small ? null : t("sm.set")}</Btn></div>
      {years.length > 1 && !find.trim() && <Views label={t("sm.up.name")} value={year || now[0]?.year_id || years[0][0]} set={setYear} options={years.map(([value, label]) => ({ value, label }))} />}
      {find.trim() ? (
        people.error ? <Wrong error={people.error} again={people.again} /> : !people.data ? <Busy /> : !found.length ? <None icon="search" title={t("sm.stu.nobody")} /> : (
          <>
            <Lines label={t("sm.stu.found")}>
              {found.slice(0, SHOWN).map((p) => <Line key={p.id} lead={<Face name={fullName(p)} />} name={fullName(p)} sub={p.class_name ? t("sm.class", { name: p.class_name }) : t("sm.stu.no_class")} onClick={() => setOne(p)} />)}
            </Lines>
            {found.length > SHOWN && <Quiet>{t("sm.stu.more_letters", { n: found.length - SHOWN })}</Quiet>}
          </>
        )
      ) : shown.length ? (
        <Cards n={4} phone={2} grow least={small ? 0 : 200}>
          {shown.map((k) => <Tile key={k.id} mid className="sm-class" href={`/sm/students/${k.id}`}><b dir="auto">{k.name}</b><span className="sf-quiet">{t("sm.students_n", { n: k.students })}</span></Tile>)}
          {without > 0 && !other && <Tile mid dash className="sm-class" href={`/sm/students/${NONE}`}><b>{without}</b><span className="sf-quiet">{t("sm.stu.no_class")}</span></Tile>}
        </Cards>
      ) : <None icon="users" title={t("sm.stu.no_classes")} act={<Btn kind="primary" icon="plus" onClick={() => setOpen("set")}>{t("sm.set.class")}</Btn>} />}
      {open === "set" && <SetUp classes={now} onClose={() => setOpen("")} again={again} />}
      {small && <Need icon="qr" text={t("sm.stu.ways_title")} act={t("sm.act.look")} onClick={() => setOpen("ways")} />}
      {open === "ways" && <Ways onClose={() => setOpen("")} />}
      {open === "add" && <Add classes={now} onClose={() => setOpen("")} again={again} />}
      {one && <OneStudent key={one.id} pupil={one} klass={classes.data.find((k) => k.id === one.class_id)} classes={now} onClose={() => setOne(undefined)} again={again} />}
    </Page>
  );
}

/** Canvas "SmClass": the students of one class, or those who are in none. */
export function ClassPage({ params }: { params: Record<string, string> }) {
  const { t } = useTexts(), small = useCompact(), none = params.id === NONE;
  const classes = useCall<Klass[]>("/masters/classes"), group = useCall<{ students_list: Pupil[] }>(none ? "" : `/masters/classes/${params.id}`), people = useCall<Listed[]>(none ? "/masters/people/students" : "");
  const [add, setAdd] = useState(false), [one, setOne] = useState(""), [about, setAbout] = useState(false);
  const list: Pupil[] | undefined = none ? people.data?.filter((p) => !p.class_id) : group.data?.students_list.filter((p) => !p.left_on), error = [classes, group, people].find((x) => x.error && !x.data)?.error;
  const again = () => (classes.again(), group.again(), people.again());
  if (error) return <Wrong error={error} again={again} />;
  if (!classes.data || !list) return <Busy />;
  const klass = classes.data.find((k) => k.id === params.id), pupil = list.find((p) => p.id === one);
  const sorted = [...list].sort((a, b) => fullName(a).localeCompare(fullName(b)));
  return (
    <Page title={klass ? t("sm.class", { name: klass.name }) : t("sm.stu.no_class")} back="/sm/students" act={<>{klass && <Btn icon="pen" label={small ? t("sm.set.about") : undefined} onClick={() => setAbout(true)}>{small ? null : t("sm.set.about")}</Btn>}<Btn kind="primary" icon="plus" onClick={() => setAdd(true)}>{t("sm.stu.add")}</Btn></>}>
      {sorted.length ? (
        <Cards n={5} grow gap={small ? 10 : undefined}>
          {sorted.map((p) => (
            <Tile key={p.id} mid={!small} className={small ? "sm-tea__line" : "sm-class__one"} onClick={() => setOne(p.id)}>
              <Face name={fullName(p)} size={small ? 44 : 52} /><b className="sf-big" dir="auto">{fullName(p)}</b>{small && <Go />}
            </Tile>
          ))}
        </Cards>
      ) : <None icon="users" title={t(none ? "sm.stu.all_in_class" : "sm.stu.empty_class")} />}
      {about && klass && <ClassForm klass={klass} classes={classes.data} onClose={() => setAbout(false)} done={(gone) => (setAbout(false), gone ? go("/sm/students") : again())} />}
      {add && <Add classes={classes.data.filter((k) => k.year_id === (klass?.year_id ?? k.year_id))} klass={klass?.id} onClose={() => setAdd(false)} again={again} />}
      {pupil && <OneStudent key={pupil.id} pupil={pupil} klass={klass} classes={classes.data} onClose={() => setOne("")} again={again} />}
    </Page>
  );
}

interface Report {
  totals: { share: number | null; right: number; wrong: number };
  subjects: { id: string; name: string; share: number | null; topics: { code: string; name: string; word: string }[] }[];
}

/** Canvas "SmStudentOne": five short lines, and what is behind each. The office sees what the quizzes say, never what helps the student: that is between the student and the teachers. */
function OneStudent({ pupil, klass, classes, onClose, again }: { pupil: Pupil; klass?: Klass; classes: Klass[]; onClose: () => void; again: () => void }) {
  const { t, language } = useTexts(), { busy, wrong, run } = useDo(), name = fullName(pupil);
  const report = useCall<Report>(`/reports/student/${pupil.id}?language=${language}`), locked = useCall<Locked[]>("/people/locked"), shut = locked.data?.find((l) => l.id === pupil.id);
  const [where, setWhere] = useState(klass?.id ?? ""), [made, setMade] = useState<StartCode>();
  const percent = (n: number) => new Intl.NumberFormat(language, { style: "percent" }).format(n);
  const hard = report.data?.subjects.flatMap((s) => s.topics.filter((x) => x.word === "more_practice").map((x) => ({ ...x, subject: s.name }))) ?? [], known = report.data?.subjects.filter((s) => s.share !== null) ?? [];
  const wait = report.error ? t("sm.stu.no_report") : "…";
  const save = () => run(() => call("POST", `/masters/classes/${where}/students`, { person_id: pupil.id, seat: "" })).then((ok) => ok && (tell(t("kit.saved")), again(), onClose()));
  if (made) return <CodeSheet made={made} title={t("sm.acc.first")} onClose={onClose} />;
  return (
    <Sheet title={name} sub={klass && (pupil.seat ? t("sm.stu.class_seat", { name: klass.name, seat: pupil.seat }) : t("sm.class", { name: klass.name }))} lead={<Face name={name} size={52} />} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!where || where === klass?.id} onClick={save}>{t("kit.save")}</Btn></>}>
      {shut && <LockedNote locked={shut} done={() => (locked.again(), again())} />}
      <Wrong error={wrong} />
      <OneFold>
        <Lines>
          <Fold icon="chart" label={t("sm.stu.level")} value={!report.data ? wait : report.data.totals.share === null ? t("sm.stu.no_answers") : t("sm.stu.right", { share: percent(report.data.totals.share) })}>
            {known.length > 0 && <Bars label={t("sm.stu.level")} wide="7em" rows={known.map((s) => ({ name: subjectName(t, s.name), value: (s.share ?? 0) * 100, text: percent(s.share ?? 0), colour: colourOf(s.name) }))} />}
            <Link href={`/reports/student/${pupil.id}`}>{t("sm.stu.report")}</Link>
          </Fold>
          <Fold icon="target" label={t("sm.stu.hard")} value={!report.data ? wait : hard.length ? hard.slice(0, 2).map((x) => x.name).join(comma()) : t("sm.stu.nothing_hard")}>
            {hard.length > 2 ? <Lines>{hard.slice(0, 8).map((x) => <Line key={x.code} name={x.name} sub={subjectName(t, x.subject)} />)}</Lines> : undefined}
          </Fold>
          <Fold icon="help" label={t("sm.stu.helps")} value={t("sm.stu.helps_who")}><Quiet>{t("sm.stu.helps_why")}</Quiet></Fold>
          <Fold icon="room" label={t("sm.stu.account")} value={klass ? t("sm.class", { name: klass.name }) : t("sm.stu.no_class")}>
            <Select label={t("sm.stu.class")} value={where} onChange={(e) => setWhere(e.target.value)} options={[...(klass ? [] : [{ value: "", label: t("sm.choose") }]), ...classes.map((k) => ({ value: k.id, label: k.name }))]} />
            <p className="sf-quiet">{t("sm.stu.id")} <bdi dir="ltr">{pupil.uid}</bdi></p>
            <Access person={pupil.id} name={name} onCode={setMade} onGone={() => (again(), onClose())} />
            <Link href="/masters/students">{t("sm.all_details")}</Link>
          </Fold>
        </Lines>
      </OneFold>
    </Sheet>
  );
}

/** Canvas "SmStudentWays". The service knows these three ways and all are always there; there is nothing to switch, so the page shows no switch. */
function Ways({ onClose }: { onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Sheet title={t("sm.stu.ways_title")} sub={t("sm.stu.ways_all")} onClose={onClose} foot={<Btn onClick={onClose}>{t("kit.close")}</Btn>}>
      <Lines>
        <Line icon="seat" name={t("sm.stu.way_seat")} sub={t("sm.stu.way_seat_how")} />
        <Line icon="qr" name={t("sm.stu.way_login")} sub={t("sm.stu.way_login_how")} />
        <Line icon="teacher" name={t("sm.stu.way_teacher")} sub={t("sm.stu.way_teacher_how")} />
      </Lines>
      <Quiet>{t("sm.stu.no_face")}</Quiet>
    </Sheet>
  );
}

/** Canvas "SmStudentAdd", and what each of its two fields opens. */
function Add({ classes, klass, onClose, again }: { classes: Klass[]; klass?: string; onClose: () => void; again: () => void }) {
  const { t } = useTexts(), [way, setWay] = useState<"" | "one" | "list">("");
  if (way === "one") return <NewStudent classes={classes} klass={klass} onClose={onClose} again={again} />;
  if (way === "list") return <WholeList onClose={onClose} again={again} />;
  return (
    <Sheet title={t("sm.stu.add")} onClose={onClose}>
      <Cards n={2} phone={1}>
        <Tile mid onClick={() => setWay("one")}><Badge icon="users" size={56} /><b className="sf-big">{t("sm.stu.one")}</b><span className="sf-quiet">{t("sm.stu.one_how")}</span></Tile>
        <Tile mid onClick={() => setWay("list")}><Badge icon="file" size={56} /><b className="sf-big">{t("sm.stu.list")}</b><span className="sf-quiet">{t("sm.stu.list_how")}</span></Tile>
      </Cards>
    </Sheet>
  );
}

/** Canvas "SmStudentNew". */
function NewStudent({ classes, klass, onClose, again }: { classes: Klass[]; klass?: string; onClose: () => void; again: () => void }) {
  const { t, language } = useTexts(), { busy, wrong, run } = useDo(), [name, setName] = useState(""), [where, setWhere] = useState(klass ?? ""), [made, setMade] = useState<StartCode>();
  const twice = wrong?.problem.code === "maybe_twice", form = "sm-new-student";
  const save = () => run(async () => {
    const [given_name, ...rest] = name.trim().split(/\s+/);
    const { id } = await call<{ id: string }>("POST", "/masters/people/students", { given_name, family_name: rest.join(" "), language, class_id: where, confirmed: twice });
    again();
    setMade(await call<StartCode>("POST", `/people/accounts/${id}/start`));
  });
  if (made) return <CodeSheet made={made} title={t("sm.acc.first")} onClose={onClose} />;
  return (
    <Sheet title={t("sm.stu.one")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form={form} busy={busy}>{t(twice ? "sm.stu.other_person" : "sm.stu.new")}</Btn></>}>
      <form id={form} className="sf-col sm-form" onSubmit={(e) => (e.preventDefault(), save())}>
        <Wrong error={wrong} fields={{ given_name: t("sm.name") }} />
        <TextInput label={t("sm.name")} value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" maxLength={120} data-first />
        <Select label={t("sm.stu.class")} required value={where} onChange={(e) => setWhere(e.target.value)} options={[{ value: "", label: t("sm.choose") }, ...classes.map((k) => ({ value: k.id, label: k.name }))]} />
        <Quiet>{t("sm.stu.helps_self")}</Quiet>
      </form>
    </Sheet>
  );
}

/** What the reading of a list says (school/modules/links/api.py, POST /links/lists/preview). */
interface Preview {
  plan: string;
  ready: boolean;
  nothing: boolean;
  counts: { new: number; changed: number; back: number; moved: number; classes: number };
  open: number;
  faults: { where: string; row: number; say: string }[];
  more_faults: number;
}
const LISTS = [".xlsx", ".zip"], MOST = 5 * 1024 * 1024;

/** Canvas "SmStudentImport": the file is read first and nothing is saved; then all of it, or nothing. */
function WholeList({ onClose, again }: { onClose: () => void; again: () => void }) {
  const { t, language } = useTexts(), { busy, wrong, run } = useDo(), [file, setFile] = useState<File>(), [seen, setSeen] = useState<Preview>(), [share, setShare] = useState(0), [failed, setFailed] = useState<Refused>();
  const read = (f: File) => (setFile(f), setSeen(undefined), run(async () => setSeen(await upload<Preview>("/links/lists/preview", [f], { name: "file", fields: { answers: "{}" }, progress: setShare }))));
  const save = () => run(() => upload("/links/lists/import", [file!], { name: "file", fields: { plan: seen!.plan, answers: "{}" }, progress: setShare })).then((ok) => ok && (tell(t("kit.saved")), again(), onClose()));
  const n = seen?.counts, faults = seen ? seen.faults.length + seen.more_faults : 0;
  return (
    <Sheet title={t("sm.stu.list")} sub={file?.name} onClose={onClose} busy={busy}
      foot={seen?.ready && !seen.nothing && <><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} onClick={save}>{n?.new ? t("sm.stu.add_n", { n: n.new }) : t("sm.stu.take_over")}</Btn></>}>
      <Wrong error={wrong ?? failed} />
      {busy && <Progress label={t("sm.stu.reading")} value={share} />}
      {seen && n && !busy && (
        <>
          {faults > 0 && <Note kind="bad" title={t("sm.stu.faults", { n: faults })}>{seen.faults.slice(0, 3).map((f) => f.say).join(" ")}</Note>}
          {!faults && seen.nothing && <Note kind="info" title={t("sm.stu.list_same")} />}
          {!faults && !seen.nothing && <Note kind="good" title={t("sm.stu.list_new", { n: n.new })}>{[n.changed && t("sm.stu.list_changed", { n: n.changed }), n.moved && t("sm.stu.list_moved", { n: n.moved }), n.classes && t("sm.stu.list_classes", { n: n.classes })].filter(Boolean).join(" · ")}</Note>}
          {seen.open > 0 && <Note kind="warn" title={t("sm.stu.list_asks", { n: seen.open })} act={<Link href="/links/lists">{t("sm.stu.list_answer")}</Link>} />}
        </>
      )}
      {(!seen || faults > 0) && !busy && <FileDrop label={t("sm.stu.file")} hint={t("sm.stu.file_hint")} accept={LISTS} max={1} maxBytes={MOST} onFiles={([f]) => f && read(f)} />}
      {!seen && !busy && <Link icon="download" onClick={() => download(`/links/lists/students.xlsx?language=${language}`, "students.xlsx").catch(setFailed)}>{t("sm.stu.file_get")}</Link>}
    </Sheet>
  );
}
