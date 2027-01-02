import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Dot, Face, Fold, Go, Line, Link, Lines, Many, None, Note, Page, Sheet, Tag, Tile, useCompact } from "../../kit/simple";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong, tell } from "../../kit/ui";
import { Access, CodeSheet, LockedNote } from "./Account";
import { fullName, useClasses, useDo, type Klass, type Locked, type Pupil, type Slot, type StartCode, type Subject, type Teaching } from "./office";

type Staff = Pupil & { email: string; roles: string[] };
interface Lists {
  subjects: Subject[];
  classes: Klass[];
  teaching: Teaching[];
}
const unique = (list: string[]) => [...new Set(list)];

/** Canvas "SmTeachers": the teachers under their subject, each with the classes. */
export function Teachers() {
  const { t } = useTexts(), small = useCompact();
  const staff = useCall<Staff[]>("/masters/people/staff"), teaching = useCall<Teaching[]>("/masters/teaching"), subjects = useCall<Subject[]>("/masters/subjects"), classes = useClasses(), locked = useCall<Locked[]>("/people/locked");
  const [open, setOpen] = useState(""), [made, setMade] = useState<StartCode>();
  const all = [staff, teaching, subjects, classes, locked], again = () => all.forEach((x) => x.again()), error = all.find((x) => x.error && !x.data)?.error;
  if (error) return <Wrong error={error} again={again} />;
  if (!staff.data || !teaching.data || !subjects.data || !classes.data) return <Busy />;
  const lists: Lists = { subjects: subjects.data, classes: classes.data, teaching: teaching.data };
  const teachers = staff.data.filter((p) => p.roles.includes("teacher"));
  const first = (p: Staff) => lists.teaching.find((x) => x.person_id === p.id)?.subject_id ?? "";
  const groups = [...lists.subjects.map((s) => ({ id: s.id, name: s.name })), { id: "", name: "" }].map((g) => ({ ...g, people: teachers.filter((p) => first(p) === g.id) })).filter((g) => g.people.length);
  const one = teachers.find((p) => p.id === open);
  const close = () => setOpen("");
  return (
    <Page title={t("sm.teachers")} act={<Btn kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("sm.tea.add")}</Btn>}>
      {groups.length ? (
        <div className="sm-tea">
          {groups.map((g) => (
            <section key={g.id} aria-label={g.name ? subjectName(t, g.name) : t("sm.tea.no_subject")}>
              <h2 className="sf-h2 sf-row">{g.name && <Dot subject={g.name} />}<span dir="auto">{g.name ? subjectName(t, g.name) : t("sm.tea.no_subject")}</span></h2>
              {g.people.map((p) => {
                const where = unique(lists.teaching.filter((x) => x.person_id === p.id).map((x) => x.class_name)).join(comma()) || t("sm.tea.no_class"), shut = locked.data?.some((l) => l.id === p.id);
                return (
                  <Tile key={p.id} mid={!small} className={small ? "sm-tea__line" : "sm-tea__one"} onClick={() => setOpen(p.id)}>
                    <Face name={fullName(p)} size={small ? 48 : 64} />
                    <span className="sm-tea__who"><b className="sf-big" dir="auto">{fullName(p)}</b><span className="sf-quiet" dir="auto">{where}</span></span>
                    {shut && <Tag kind="bad" icon="lock">{t("sm.tea.locked")}</Tag>}
                    {small && <Go />}
                  </Tile>
                );
              })}
            </section>
          ))}
        </div>
      ) : <None icon="teacher" title={t("sm.tea.none")} />}
      {open === "new" && <NewTeacher lists={lists} onClose={close} done={(m) => (close(), again(), setMade(m))} />}
      {one && <OneTeacher key={one.id} person={one} lists={lists} locked={locked.data?.find((l) => l.id === one.id)} onClose={close} again={again} onCode={(m) => (close(), setMade(m))} />}
      {made && <CodeSheet made={made} title={t("sm.acc.first")} onClose={() => setMade(undefined)} />}
    </Page>
  );
}

function What({ lists, chosen, set }: { lists: Lists; chosen: { s: string[]; k: string[] }; set: (c: { s: string[]; k: string[] }) => void }) {
  const { t } = useTexts();
  return (
    <>
      <div className="sf-col sm-field"><b>{t("sm.tea.teaches")}</b><Many label={t("sm.tea.teaches")} value={chosen.s} options={lists.subjects.map((s) => ({ value: s.id, label: subjectName(t, s.name) }))} set={(s) => set({ ...chosen, s })} /></div>
      <div className="sf-col sm-field"><b>{t("sm.tea.in_classes")}</b><Many label={t("sm.tea.in_classes")} value={chosen.k} options={lists.classes.map((k) => ({ value: k.id, label: k.name }))} set={(k) => set({ ...chosen, k })} /></div>
    </>
  );
}

/** Only what is new is added and only what was taken away goes: somebody who teaches mathematics in 8A and science in 8B keeps exactly that. */
function changes(rows: Teaching[], was: { s: string[]; k: string[] }, now: { s: string[]; k: string[] }) {
  const gone = rows.filter((r) => !now.s.includes(r.subject_id) || !now.k.includes(r.class_id));
  const add = now.s.flatMap((s) => now.k.map((k) => ({ subject_id: s, class_id: k }))).filter((x) => !was.s.includes(x.subject_id) || !was.k.includes(x.class_id));
  return { gone, add };
}

/** Canvas "SmTeacherOne" and "SmTeacherLocked". */
function OneTeacher({ person, lists, locked, onClose, again, onCode }: { person: Staff; lists: Lists; locked?: Locked; onClose: () => void; again: () => void; onCode: (made: StartCode) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), slots = useCall<Slot[]>(`/masters/slots?person_id=${person.id}`);
  const rows = lists.teaching.filter((x) => x.person_id === person.id), was = { s: unique(rows.map((r) => r.subject_id)), k: unique(rows.map((r) => r.class_id)) };
  const [chosen, setChosen] = useState(was), { gone, add } = changes(rows, was, chosen), name = fullName(person);
  const planned = slots.data?.filter((s) => gone.some((g) => g.class_id === s.class_id && g.subject_id === s.subject_id)).length ?? 0;
  const save = () => run(async () => {
    for (const g of gone) await call("DELETE", `/masters/teaching/${g.id}`);
    for (const a of add) await call("POST", "/masters/teaching", { ...a, person_id: person.id });
  }).then((ok) => (again(), ok && (tell(t("kit.saved")), onClose())));
  return (
    <Sheet title={name} sub={unique(rows.map((r) => subjectName(t, r.subject))).join(comma()) || undefined} lead={<Face name={name} size={52} />} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!gone.length && !add.length} onClick={save}>{t("kit.save")}</Btn></>}>
      {locked && <LockedNote locked={locked} done={() => (again(), onClose())} />}
      <Wrong error={wrong} />
      <What lists={lists} chosen={chosen} set={setChosen} />
      {planned > 0 && <Note kind="warn" title={t("sm.tea.planned", { n: planned })} act={<Link href="/sm/plan">{t("sm.les.plan")}</Link>} />}
      <Lines>
        <Line icon="key" name={t("sm.tea.signs_in")} sub={person.email} />
        <Fold icon="gear" label={t("sm.more")} value={t("sm.acc.title")}>
          <Access person={person.id} name={name} onCode={onCode} onGone={() => (again(), onClose())} />
          <Link href="/masters/staff">{t("sm.all_details")}</Link>
        </Fold>
      </Lines>
    </Sheet>
  );
}

/** Canvas "SmTeacherNew". */
function NewTeacher({ lists, onClose, done }: { lists: Lists; onClose: () => void; done: (made: StartCode) => void }) {
  const { t, language } = useTexts(), { busy, wrong, run } = useDo();
  const [name, setName] = useState(""), [email, setEmail] = useState(""), [chosen, setChosen] = useState<{ s: string[]; k: string[] }>({ s: [], k: [] });
  const twice = wrong?.problem.code === "maybe_twice", form = "sm-new-teacher";
  const save = () => run(async () => {
    const [given_name, ...rest] = name.trim().split(/\s+/);
    const { id } = await call<{ id: string }>("POST", "/masters/people/staff", { given_name, family_name: rest.join(" "), email, language, rights: "teacher", confirmed: twice });
    for (const s of chosen.s) for (const k of chosen.k) await call("POST", "/masters/teaching", { class_id: k, subject_id: s, person_id: id });
    done(await call<StartCode>("POST", `/people/accounts/${id}/start`));
  });
  return (
    <Sheet title={t("sm.tea.add")} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form={form} busy={busy}>{t(twice ? "sm.stu.other_person" : "sm.tea.add")}</Btn></>}>
      <form id={form} className="sf-col sm-form" onSubmit={(e) => (e.preventDefault(), save())}>
        <Wrong error={wrong} fields={{ email: t("sm.tea.email"), given_name: t("sm.name") }} />
        <TextInput label={t("sm.name")} value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" maxLength={120} data-first />
        <TextInput label={t("sm.tea.email")} hint={t("sm.tea.email_hint")} type="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="off" />
        <What lists={lists} chosen={chosen} set={setChosen} />
      </form>
    </Sheet>
  );
}
