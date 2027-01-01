import { useEffect, useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Bars, Btn, Cards, Columns, Face, Fold, Line, Lines, None, OneFold, Page, Quiet, Sheet, Tile } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Busy, Select, tell, TextInput, Wrong } from "../../kit/ui";
import { fetchFile } from "../safety/offers";
import { Plan, useDuePlans } from "./Plan";
import { ClassTabs, Helps, percent, shortNames, Tint, useClass, type ClassReport, type Counted, type Pupil } from "./parts";

interface Known extends Counted {
  code: string;
  name: string;
  level: number | null;
  word: "sure" | "on_the_way" | "more_practice" | "too_few";
}
interface Report {
  student: { id: string; name: string; classes: string };
  totals: Counted & { held: number; present: number; hands: number; questions: number };
  subjects: (Counted & { id: string; name: string; topics: Known[] })[];
  weeks: { week: string; share: number | null }[];
}

/** Canvas "TeStudents": a class with initials and one word about its topics, never about the person. */
export function Students() {
  const { t } = useTexts(), k = useClass(), [one, setOne] = useState<Pupil>();
  const { data, error, again } = useCall<ClassReport>(k.open ? `/reports/class/${k.open.id}` : "");
  const due = useDuePlans(k.open?.id);
  const pupils = data?.class.id === k.open?.id ? data?.students.filter((s) => !s.left_on) : undefined, names = shortNames((pupils ?? []).map((p) => p.name));
  return (
    <Page title={t("te.students")} sub={t("te.students.sub")} act={<ClassTabs classes={k.classes} value={k.open?.id ?? ""} set={k.set} />}>
      <Wrong error={k.error ?? error} again={() => (k.again(), again())} />
      {!pupils && !error && !k.error && (k.ready && !k.open ? <None icon="users" title={t("te.students.none")} /> : <Busy />)}
      {pupils && (
        <Cards n={4} phone={2} gap={12} grow least={72} label={t("te.students")}>
          {pupils.map((p, i) => (
            <Tile key={p.id} onClick={() => setOne(p)} className="te-pupil">
              <Face name={p.name} size={52} />
              <span className="te-now__t"><b dir="auto">{names[i]}</b><small data-kind={due.has(p.id) || p.more_practice ? "warn" : p.sure ? "good" : undefined}>{due.has(p.id) ? t("te.level.plan_due") : p.more_practice ? t("te.students.practise", { n: p.more_practice }) : p.sure ? t("te.students.sure", { n: p.sure }) : t("te.students.on_the_way")}</small></span>
            </Tile>
          ))}
        </Cards>
      )}
      {one && k.open && <One p={one} klass={k.open} mine={k.mine} onClose={() => setOne(undefined)} />}
    </Page>
  );
}

/** Canvas "TeStudentOne": what goes well, what is hard and what helps; the numbers one press deeper. */
function One({ p, klass, mine, onClose }: { p: Pupil; klass: { id: string; name: string }; mine: (subject: string) => boolean; onClose: () => void }) {
  const { t, language } = useTexts(), { data, error, again } = useCall<Report>(`/reports/student/${p.id}`), [help, setHelp] = useState(false), homework = useCall<{ students: { id: string; given: number; done: number }[] }>(`/learning/done?class_id=${klass.id}`).data?.students.find((s) => s.id === p.id), [report, setReport] = useState(false), [plan, setPlan] = useState(false);
  const subjects = data?.subjects ?? [], own = subjects.filter((s) => mine(s.name)), topics = own.flatMap((s) => s.topics).filter((x) => x.level !== null).sort((a, b) => b.level! - a.level!);
  const well = topics.find((x) => x.word !== "more_practice"), hard = topics.filter((x) => x.word === "more_practice").pop();
  if (report && data) return <ForParents data={data} well={well?.name ?? t(topics.length ? "te.students.none_well" : "te.students.too_few")} hard={hard?.name} subject={own[0]?.name ?? ""} back={() => setReport(false)} onClose={onClose} />;
  if (plan) return <Plan id={p.id} name={p.name} back={() => setPlan(false)} onClose={onClose} />;
  const bar = (x: Counted & { name: string }) => ({ name: x.name, value: 100 * (x.share ?? 0), text: percent(x.share, language) });
  return (
    <Sheet width={640} lead={<Face name={p.name} size={52} />} title={p.name} sub={t("te.class_n", { name: klass.name })} onClose={onClose}
      foot={<><Btn icon="plus" href={`/te/quizzes?new=1&class=${klass.id}&student=${p.id}${hard ? `&topic=${hard.code}` : ""}`}>{t("te.students.exercises")}</Btn><Btn kind="primary" icon="file" disabled={!data} onClick={() => setReport(true)}>{t("te.students.report")}</Btn></>}>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <>
          <div className="te-tints">
            <Tint kind="good" icon="check" label={t("te.students.well")}>{well?.name ?? t(topics.length ? "te.students.none_well" : "te.students.too_few")}</Tint>
            <Tint kind="warn" icon="flag" label={t("te.students.hard")}>{hard?.name ?? t("te.students.nothing_hard")}</Tint>
            <Tint kind="acc" icon="help" label={t("te.live.helps")}>{help ? <Helps klass={klass.id} person={p.id} /> : <button type="button" className="te-look" onClick={() => setHelp(true)}>{t("te.live.helps_look")}</button>}</Tint>
          </div>
          <OneFold>
            <Lines>
              {own.map((s) => <Fold key={s.id} icon="chart" label={subjectName(t, s.name)} value={t("te.students.right", { share: percent(s.share, language) })}><Bars wide="9.5rem" label={t("te.right")} rows={s.topics.map(bar)} /></Fold>)}
              <Fold icon="book" label={t("te.students.all")} value={t("te.students.subjects", { n: subjects.length })}><Bars wide="9.5rem" label={t("te.right")} rows={subjects.map((s) => ({ ...bar(s), name: subjectName(t, s.name) }))} />{data.weeks.length > 1 && <Columns label={t("te.students.weeks")} rows={data.weeks.slice(-4).map((w, i, all) => ({ name: i === all.length - 1 ? t("te.students.this_week") : new Intl.RelativeTimeFormat(language).format(i - all.length + 1, "week"), value: 100 * (w.share ?? 0), text: percent(w.share, language) }))} />}</Fold>
              <Fold icon="hand" label={t("te.students.part")} value={t("te.students.here", { n: data.totals.present, of: data.totals.held })}><Quiet>{t("te.students.hands", { n: data.totals.hands })}, {t("te.live.asked", { n: data.totals.questions })}</Quiet></Fold>
              {!!homework?.given && <Fold icon="quiz" label={t("te.level.homework")} value={t("te.level.done_of", { n: homework.done, of: homework.given })} />}
              <Line icon="flag" name={t("te.level.plan")} onClick={() => setPlan(true)} />
              <Note id={p.id} />
            </Lines>
          </OneFold>
          <Btn kind="ghost" href={`/reports/student/${p.id}`}>{t("te.students.whole")}</Btn>
        </>
      )}
    </Sheet>
  );
}

/** A note that only its author can read. */
function Note({ id }: { id: string }) {
  const { t } = useTexts(), { data } = useCall<{ text: string }>(`/reports/student/${id}/note`), [text, setText] = useState<string>(), [kept, setKept] = useState<string>(), [wrong, setWrong] = useState<Refused>();
  const now = kept ?? data?.text ?? "";
  const save = () => call<{ text: string }>("PUT", `/reports/student/${id}/note`, { text: text ?? now }).then((n) => (setKept(n.text), setText(undefined), setWrong(undefined), tell(t("te.quiz.is_kept"), "good")), setWrong);
  return (
    <Fold icon="pen" label={t("te.students.note")} value={now || t("te.students.note_only")}>
      <div className="te-say"><TextInput label={t("te.students.note")} hint={t("te.students.note_hint")} value={text ?? now} onChange={(e) => setText(e.target.value)} maxLength={500} dir="auto" /><Wrong error={wrong} /><Btn kind="soft" icon="check" disabled={text === undefined || text.trim() === now} onClick={save}>{t("te.save")}</Btn></div>
    </Fold>
  );
}

/** Canvas "TeStudentReport": the teacher reads it before it goes to anybody. */
function ForParents({ data, well, hard, subject, back, onClose }: { data: Report; well: string; hard?: string; subject: string; back: () => void; onClose: () => void }) {
  const { t, language, date } = useTexts(), [lang, setLang] = useState<string>(language), [wrong, setWrong] = useState<Refused>();
  useEffect(() => setLang(language), [language]);
  const save = () => fetchFile(`/reports/excel/student?id=${data.student.id}&language=${lang}`).then(() => tell(t("te.downloaded"), "good"), setWrong);
  return (
    <Sheet title={t("te.students.report")} sub={t("te.students.report_sub")} onClose={onClose} foot={<><Btn kind="ghost" onClick={back}>{t("kit.back")}</Btn><Btn kind="primary" icon="download" onClick={save}>{t("te.download")}</Btn></>}>
      <article className="te-paper">
        <h3 dir="auto">{data.student.name}</h3><Quiet>{subjectName(t, subject)}, {date(new Date(), { month: "long", year: "numeric" })}</Quiet>
        <dl><dt data-kind="good">{t("te.students.well")}</dt><dd dir="auto">{well}</dd><dt data-kind="warn">{t("te.students.we_practise")}</dt><dd dir="auto">{hard ?? t("te.students.nothing_hard")}</dd><dt>{t("te.students.part")}</dt><dd>{t("te.students.here", { n: data.totals.present, of: data.totals.held })}</dd></dl>
      </article>
      <Select label={t("te.students.language")} value={lang} onChange={(e) => setLang(e.target.value)} options={LANGUAGES.map((l) => ({ value: l.code, label: l.name }))} />
      <Quiet>{t("te.students.parents_see")}</Quiet>
      <Wrong error={wrong} />
    </Sheet>
  );
}
