import { useEffect, useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import { link, newTab } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { LANGUAGES as ALL } from "../../kit/texts-core";
import { Busy, Button, Card, Check, Dialog, Empty, keepMath, Notice, PageHead, Pager, Pill, Select, Table, Tabs, TextInput, Wrong, pageCount, pageOf, tell } from "../../kit/ui";
import { Answered, Board, clock, named, number, PICTURES, Picture, RightAnswer, Said, subjectName, type Given, type Item, type Kind, type Marked, type Names } from "./parts";

/** Only a teacher makes, opens, marks and gives: the school office sees the same pages without these buttons (the service refuses them anyway). */
type Me = { roles: string[] };
const teaches = (me: Me) => me.roles.includes("teacher");

/** The pages of the teacher: quizzes, one quiz (questions, in class, marks), the question bank and question papers. */
export interface Topic {
  id: string;
  code: string;
  names: Names;
  grade: number;
  subject_id: string;
  subject: string;
}
interface Choices {
  classes: { id: string; name: string; grade: number }[];
  subjects: { id: string; code: string; name: string }[];
  topics: Topic[];
  lessons: { id: string; class_id: string; class_name: string; title: string; state: string }[];
  on: boolean;
}
export interface QuizRow {
  id: string;
  title: string;
  class_id: string;
  class_name: string;
  subject: string;
  language: string;
  place: "class" | "home";
  state: "ready" | "open" | "closed";
  minutes: number | null;
  due_at: string | null;
  shown: number;
  questions: number;
  marks: number;
  made_at: string;
  opened_at: string | null;
  closed_at: string | null;
  released_at: string | null;
  session_id: string | null;
  practice: boolean;
  students: number;
  answered: number;
  waiting: number;
  started: boolean;
  sent: boolean;
  points: number | null;
  /** of the student who asks: his own time is minutes times this; null: no time limit for him (module 8) */
  more_time: number | null;
}
interface QuizOut extends QuizRow {
  items: Item[];
}
interface AnswerRow {
  id: string;
  person_id: string;
  question_id: string;
  n: number;
  given: Given;
  way: string;
  at: string;
  more_time?: boolean | null; // it counts only thanks to the more time of module 8; said only to a teacher of the class
  mark: Marked;
  before: Marked[];
}
interface Marks {
  quiz: QuizRow;
  items: Item[];
  students: { id: string; name: string; answered: number; points: number; out_of: number; waiting: number; sent: boolean }[];
  answers: AnswerRow[];
}
const LANGUAGES = ALL.map((l) => l.code);

export function QuizState({ q }: { q: QuizRow }) {
  const { t } = useTexts();
  if (q.released_at) return <Pill kind="good">{t("learning.state.released")}</Pill>;
  if (q.state === "closed" && q.waiting) return <Pill kind="warning">{t("learning.state.to_mark")}</Pill>;
  return <Pill kind={q.state === "open" ? "good" : "info"}>{t(`learning.state.${q.state}`)}</Pill>;
}

// --- quizzes --------------------------------------------------------------------------------------------------------------------------------------------------

export function Quizzes({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<QuizRow[]>("/learning/quizzes");
  const { data: choices } = useCall<Choices>("/learning/choices");
  const off = choices?.on === false;
  const [making, setMaking] = useState(false);
  return (
    <>
      <PageHead title={t("learning.title")} text={t("learning.about")}>
        {teaches(me) && !off && <Button kind="primary" icon="plus" onClick={() => setMaking(true)}>{t("learning.new_quiz")}</Button>}
      </PageHead>
      {off && <Notice kind="warning" title={t("learning.off")} />}
      <Notice title={t("learning.practice")} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("learning.quizzes_n", { n: data.length })}>
          <Table
            title={t("learning.title")}
            rows={data}
            rowKey={(q) => q.id}
            columns={[
              { title: t("learning.quiz.title"), cell: (q) => <a href={link(`/learning/quiz/${q.id}`)} className="ln-link"><Said text={q.title} lang={q.language} /></a> },
              { title: t("learning.quiz.class"), cell: (q) => q.class_name },
              { title: t("learning.quiz.place"), cell: (q) => t(`learning.place.${q.place}`) },
              { title: t("learning.quiz.state"), cell: (q) => <QuizState q={q} /> },
              { title: t("learning.quiz.answered"), number: true, cell: (q) => t("learning.n_of", { n: q.answered, of: q.students }) },
              { title: t("learning.quiz.made"), cell: (q) => date(q.made_at) },
            ]}
          />
        </Card>
      )}
      <Dialog open={making && teaches(me)} title={t("learning.new_quiz")} onClose={() => setMaking(false)}>
        {making && teaches(me) && <NewQuiz cancel={() => setMaking(false)} />}
      </Dialog>
    </>
  );
}

function TopicChecks({ topics, chosen, setChosen }: { topics: Topic[]; chosen: string[]; setChosen: (c: string[]) => void }) {
  const { t, language } = useTexts();
  return (
    <fieldset className="ln-checks">
      <legend className="uav-field__label">{t("learning.topics")}</legend>
      {topics.map((p) => <Check key={p.id} label={`${named(p.names, language)} · ${subjectName(t, p.subject)}`} checked={chosen.includes(p.id)} onChange={() => setChosen(chosen.includes(p.id) ? chosen.filter((c) => c !== p.id) : [...chosen, p.id])} />)}
    </fieldset>
  );
}
function LevelChecks({ chosen, setChosen }: { chosen: number[]; setChosen: (c: number[]) => void }) {
  const { t } = useTexts();
  return (
    <fieldset className="ln-checks ln-checks--row">
      <legend className="uav-field__label">{t("learning.levels")}</legend>
      {[1, 2, 3].map((l) => <Check key={l} label={t(`learning.level.${l}`)} checked={chosen.includes(l)} onChange={() => setChosen(chosen.includes(l) ? chosen.filter((c) => c !== l) : [...chosen, l].sort())} />)}
    </fieldset>
  );
}

function NewQuiz({ cancel }: { cancel: () => void }) {
  const { t, language } = useTexts();
  const { data, error } = useCall<Choices>("/learning/choices");
  const [topics, setTopics] = useState<string[]>([]);
  const [levels, setLevels] = useState([1, 2, 3]);
  const [place, setPlace] = useState<"home" | "class">("home");
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  useEffect(() => void (data && !topics.length && setTopics(data.topics.map((p) => p.id))), [data]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!data) return error ? <Wrong error={error} /> : <Busy />;
  if (!data.classes.length) return <Empty title={t("learning.no_classes")} />;
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    call<QuizOut>("POST", "/learning/quizzes", {
      class_id: f.class_id, title: f.title, place, language: f.language, count: Number(f.count), topics, levels,
      minutes: f.minutes ? Number(f.minutes) : null, due_at: place === "home" && f.due ? new Date(`${f.due}T23:59:00`).toISOString() : null, session_id: place === "class" && f.session_id ? f.session_id : null,
    }).then((q) => (tell(t("learning.made")), (window.location.hash = `/learning/quiz/${q.id}`)), setWrong).finally(() => setBusy(false));
  };
  return (
    <form className="ks-form" onSubmit={send}>
      <TextInput label={t("learning.quiz.title")} name="title" maxLength={120} defaultValue={t("learning.default_title")} data-first />
      <div className="ln-two">
        <Select label={t("learning.quiz.class")} name="class_id" options={data.classes.map((c) => ({ value: c.id, label: c.name }))} />
        <Select label={t("learning.quiz.place")} name="place" value={place} onChange={(e) => setPlace(e.target.value as "home" | "class")} options={[{ value: "home", label: t("learning.place.home") }, { value: "class", label: t("learning.place.class") }]} />
        <Select label={t("learning.quiz.language")} name="language" defaultValue={language} options={LANGUAGES.map((l) => ({ value: l, label: t(`learning.language.${l}`) }))} />
        <TextInput label={t("learning.quiz.count")} name="count" type="number" min={1} max={50} defaultValue={10} />
        <TextInput label={t("learning.quiz.minutes")} name="minutes" type="number" min={1} max={240} optional hint={t("learning.quiz.minutes_hint")} />
        {place === "home" && <TextInput label={t("learning.quiz.due")} name="due" type="date" optional />}
        {place === "class" && <Select label={t("learning.quiz.lesson")} name="session_id" hint={t("learning.quiz.lesson_hint")} options={[{ value: "", label: t("learning.quiz.no_lesson") }, ...data.lessons.map((l) => ({ value: l.id, label: `${l.class_name} · ${l.title}` }))]} />}
      </div>
      <TopicChecks topics={data.topics} chosen={topics} setChosen={setTopics} />
      <LevelChecks chosen={levels} setChosen={setLevels} />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit" disabled={busy || !topics.length || !levels.length}>{t("learning.make")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

// --- one quiz -------------------------------------------------------------------------------------------------------------------------------------------------

export function Quiz({ params, me }: { params: Record<string, string>; me: Me }) {
  const { t, date } = useTexts();
  const { data: q, error, again } = useCall<QuizOut>(`/learning/quizzes/${params.id}`);
  const [wrong, setWrong] = useState<Refused>();
  const [tab, setTab] = useState<"questions" | "class" | "marks">("questions");
  const [busy, setBusy] = useState(false);
  const [releasing, setReleasing] = useState(false);
  // in class: the numbers of answers come every few seconds
  useEffect(() => {
    if (q?.state !== "open") return;
    const i = setInterval(again, 4000);
    return () => clearInterval(i);
  }, [q?.state, again]);
  useEffect(() => void (q && q.place === "class" && q.state === "open" && setTab("class")), [q?.place, q?.state]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!q) return error ? <><PageHead title={t("learning.quiz.one")} /><Wrong error={error} again={again} /></> : <Busy />;
  const act = (what: string, more: Record<string, unknown> = {}) => {
    setBusy(true);
    setWrong(undefined);
    call<QuizOut>("POST", `/learning/quizzes/${q.id}/do`, { what, ...more }).then(() => (again(), tell(t(`learning.done.${what}`))), setWrong).finally(() => setBusy(false));
  };
  const remove = () => call("DELETE", `/learning/quizzes/${q.id}`).then(() => (window.location.hash = "/learning"), setWrong);
  const tabs = [
    { id: "questions" as const, label: t("learning.tab.questions"), panel: <Questions q={q} /> },
    ...(q.place === "class" && q.state !== "ready" ? [{ id: "class" as const, label: t("learning.tab.class"), panel: <InClass q={q} act={act} busy={busy} teacher={teaches(me)} /> }] : []),
    ...(q.state !== "ready" ? [{ id: "marks" as const, label: t("learning.tab.marks"), panel: <MarksPanel q={q} changed={again} teacher={teaches(me)} /> }] : []),
  ];
  return (
    <>
      <PageHead title={q.title} text={`${q.class_name} · ${t(`learning.place.${q.place}`)} · ${t("learning.questions_n", { n: q.questions })} · ${t("learning.marks_n", { n: q.marks })}`}>
        {teaches(me) && q.state === "ready" && <Button kind="primary" icon="play" disabled={busy} onClick={() => act("open")}>{t(q.place === "class" ? "learning.do.open_class" : "learning.do.open_home")}</Button>}
        {teaches(me) && q.state === "ready" && <Button kind="danger" onClick={remove}>{t("kit.delete")}</Button>}
        {teaches(me) && q.state === "open" && <Button kind={q.place === "class" ? "secondary" : "primary"} disabled={busy} onClick={() => act("close")}>{t("learning.do.close")}</Button>}
        {teaches(me) && q.state === "closed" && !q.released_at && <Button kind="primary" icon="check" onClick={() => (setWrong(undefined), setReleasing(true))}>{t("learning.do.release")}</Button>}
      </PageHead>
      <div className="ln-facts">
        <QuizState q={q} />
        {q.minutes && <span>{t("learning.minutes_n", { n: q.minutes })}</span>}
        {q.due_at && <span>{t("learning.due", { date: date(q.due_at) })}</span>}
        <span>{t("learning.answered_n", { n: q.answered, of: q.students })}</span>
        {q.released_at && <span>{t("learning.released_on", { date: date(q.released_at) })}</span>}
      </div>
      {q.practice && <Notice title={t("learning.practice")} />}
      {teaches(me) && q.state === "closed" && !q.released_at && <Notice kind="info" title={t("learning.yes_first")} />}
      <Wrong error={wrong} />
      <Tabs label={t("learning.quiz.one")} tabs={tabs} at={tabs.some((x) => x.id === tab) ? tab : "questions"} onAt={setTab} />
      <Dialog open={releasing && teaches(me)} title={t("learning.release.title")} onClose={() => setReleasing(false)}>
        {releasing && teaches(me) && <Release q={q} done={() => (setReleasing(false), again(), tell(t("learning.done.release")))} toMarks={() => (setReleasing(false), setTab("marks"))} />}
      </Dialog>
    </>
  );
}

function Questions({ q }: { q: QuizOut }) {
  const { t, language } = useTexts();
  return (
    <ol className="ln-list">
      {q.items.map((i) => (
        <li key={i.id} className="ln-item">
          <div className="ln-item__top">
            <b className="ln-q__n">{t("learning.play.n", { n: i.n })}</b>
            <Pill>{t(`learning.kind.${i.kind}`)}</Pill>
            <span className="ln-muted">{named(i.topic, language)} · {t(`learning.level.${i.level}`)} · {t("learning.marks_n", { n: i.marks })}</span>
          </div>
          <Said as="p" text={i.text} lang={q.language} />
          {i.kind === "picture" && <div className="ln-pics">{(i.body.options ?? []).map((o) => <Picture key={o} name={o} size={56} />)}</div>}
          <div className="ln-key"><span className="ln-muted">{t("learning.key")}</span> <RightAnswer item={i} lang={q.language} /></div>
          {q.state !== "ready" && <p className="ln-muted">{t("learning.right_of", { n: i.right ?? 0, of: i.answers ?? 0 })}</p>}
          {i.source && <p className="ln-muted" dir="auto">{t("learning.source")}: {i.source}</p>}
        </li>
      ))}
    </ol>
  );
}

/** In class: the question that the class sees now, large enough for the big screen, and the buttons to go on. */
function InClass({ q, act, busy, teacher }: { q: QuizOut; act: (what: string, more?: Record<string, unknown>) => void; busy: boolean; teacher: boolean }) {
  const { t, language } = useTexts();
  const { data } = useCall<Choices>("/learning/choices");
  const now = q.items.find((i) => i.n === q.shown);
  const lessons = (data?.lessons ?? []).filter((l) => l.class_id === q.class_id);
  return (
    <div className="ln-panel">
      {teacher && q.state === "open" && (
        <div className="ks-row">
          <Button kind="primary" icon="arrowRight" className="ln-next" disabled={busy || q.shown >= q.questions} onClick={() => act("next")}>{t("learning.do.next")}</Button>
          {q.items.map((i) => <Button key={i.id} small kind={i.n === q.shown ? "primary" : "ghost"} aria-pressed={i.n === q.shown} aria-label={t("learning.play.n", { n: i.n })} onClick={() => act("show", { n: i.n })}>{number(i.n, language)}</Button>)}
        </div>
      )}
      {q.session_id ? <Notice kind="good" title={t("learning.class.sent")} /> : (
        <Notice kind="info" title={t("learning.class.no_lesson")}>
          {teacher && lessons.length > 0 && q.state === "open" && <div className="ks-row">{lessons.map((l) => <Button key={l.id} small onClick={() => act("show", { n: q.shown || 1, session_id: l.id })}>{t("learning.class.send_to", { title: l.title || l.class_name })}</Button>)}</div>}
        </Notice>
      )}
      {q.state === "open" && <p><a className="ln-link" href={link(`/learning/board/${q.id}`)} {...newTab}>{t("learning.class.big_screen")}</a></p>}
      {now && <Board question={{ quiz: q.id, id: now.id, n: now.n, of: q.questions, kind: now.kind, text: now.text, body: now.body, language: q.language, marks: now.marks }} answers={now.answers ?? 0} students={q.students} />}
    </div>
  );
}

const HOW_KIND = { key: "good", sum: "good", teacher: "good", rubric: "warning", nobody: "warning", late: "warning" } as const;
export function MarkPill({ m }: { m: Marked }) {
  const { t } = useTexts();
  return <Pill kind={HOW_KIND[m.how]}>{t(`learning.how.${m.how}`)}</Pill>;
}

function MarksPanel({ q, changed, teacher }: { q: QuizOut; changed: () => void; teacher: boolean }) {
  const { t, language, date } = useTexts();
  const { data, error, again } = useCall<Marks>(`/learning/quizzes/${q.id}/marks`);
  const [only, setOnly] = useState(true);
  const [editing, setEditing] = useState<AnswerRow | null>(null);
  const [wrong, setWrong] = useState<Refused>();
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  const names = Object.fromEntries(data.students.map((s) => [s.id, s.name]));
  const items = Object.fromEntries(data.items.map((i) => [i.id, i]));
  const shown = data.answers.filter((a) => !only || !a.mark.final);
  const yes = (a: AnswerRow, points = a.mark.points, note = "") =>
    call<AnswerRow>("POST", `/learning/answers/${a.id}/mark`, { points, note }).then(() => (again(), changed(), setEditing(null), tell(t("learning.done.mark"))), setWrong);
  return (
    <div className="ln-panel">
      <Card title={t("learning.marks.students")}>
        <Table
          title={t("learning.marks.students")}
          rows={data.students}
          rowKey={(s) => s.id}
          columns={[
            { title: t("learning.marks.name"), cell: (s) => s.name },
            { title: t("learning.marks.answered"), number: true, cell: (s) => t("learning.n_of", { n: s.answered, of: data.items.length }) },
            { title: t("learning.marks.points"), number: true, cell: (s) => (s.answered ? t("learning.n_of", { n: s.points, of: s.out_of }) : "–") },
            { title: t("learning.marks.waiting"), cell: (s) => (s.waiting ? <Pill kind="warning">{t("learning.marks.waiting_n", { n: s.waiting })}</Pill> : s.answered ? <Pill kind="good">{t("learning.marks.all_seen")}</Pill> : "–") },
          ]}
        />
      </Card>
      {teacher && q.state === "open" && <Notice kind="info" title={t("learning.marks.close_first")} />}
      <Card title={t("learning.marks.answers")}>
        <Check label={t("learning.marks.only_waiting")} checked={only} onChange={(e) => setOnly(e.target.checked)} />
        <Wrong error={wrong} />
        {!shown.length && <Empty title={only ? t("learning.marks.none_waiting") : t("kit.nothing")} />}
        <ul className="ln-list">
          {shown.map((a) => {
            const item = items[a.question_id];
            return (
              <li key={a.id} className="ln-item">
                <div className="ln-item__top">
                  <b>{names[a.person_id]}</b>
                  <span className="ln-muted">{t("learning.play.n", { n: a.n })} · {named(item.topic, language)}</span>
                  <MarkPill m={a.mark} />
                  {a.way === "voice" && <Pill>{t("learning.way.voice")}</Pill>}
                  {a.more_time && <Pill>{t("learning.marks.more_time")}</Pill>}
                </div>
                <Said as="p" text={item.text} lang={q.language} />
                <div className="ln-answer"><Answered item={item} given={a.given} found={a.mark.why.found} lang={q.language} /></div>
                {a.mark.how === "rubric" && <RubricSays m={a.mark} item={item} lang={q.language} />}
                <MachineSays m={a.mark} />
                <p><b>{t("learning.n_of", { n: a.mark.points, of: a.mark.out_of })}</b> {a.mark.note && <span dir="auto">· {a.mark.note}</span>}</p>
                {a.before.length > 0 && <p className="ln-muted">{t("learning.marks.before")}: {a.before.map((b) => `${t("learning.n_of", { n: b.points, of: b.out_of })} (${t(`learning.how.${b.how}`)}${b.by ? `, ${b.by}` : ""}, ${date(b.at)})`).join(" · ")}</p>}
                {teacher && q.state === "closed" && (
                  <div className="ks-row">
                    {!a.mark.final && <Button kind="primary" small icon="check" onClick={() => void yes(a)}>{t("learning.marks.yes", { n: a.mark.points })}</Button>}
                    <Button small onClick={() => setEditing(a)}>{t(a.mark.final ? "learning.marks.correct" : "learning.marks.change")}</Button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </Card>
      <Dialog open={!!editing} title={t("learning.marks.give")} onClose={() => setEditing(null)}>
        {editing && (
          <form className="ks-form" onSubmit={(e) => (e.preventDefault(), void yes(editing, Number(new FormData(e.currentTarget).get("points")), String(new FormData(e.currentTarget).get("note") ?? "")))}>
            <p>{names[editing.person_id]} · {t("learning.play.n", { n: editing.n })}</p>
            <TextInput label={t("learning.marks.points_of", { of: editing.mark.out_of })} name="points" type="number" min={0} max={editing.mark.out_of} step={0.5} defaultValue={editing.mark.points} data-first />
            <TextInput label={t("learning.marks.note")} name="note" maxLength={300} optional hint={t("learning.marks.note_hint")} />
            <div className="ks-row">
              <Button kind="primary" type="submit">{t("kit.save")}</Button>
              <Button onClick={() => setEditing(null)}>{t("kit.cancel")}</Button>
            </div>
          </form>
        )}
      </Dialog>
    </div>
  );
}

/** What the machine did with an answer: the number as it read it, why it could not read it, or that the answer came late. */
function MachineSays({ m }: { m: Marked }) {
  const { t } = useTexts();
  const late = m.why.late;
  return (
    <>
      {m.why.read && m.how !== "rubric" && m.why.wanted !== undefined && (
        <p className="ln-muted">{t("learning.marks.read_as")} <bdi dir="ltr" className="ks-formula">{m.why.read}</bdi> · {t("learning.marks.wanted")} <bdi dir="ltr" className="ks-formula">{m.why.wanted}</bdi></p>
      )}
      {m.why.reason === "person" && <Notice kind="warning" title={t("learning.marks.why.person")} />}
      {m.how === "nobody" && m.why.reason !== "person" && <p className="ln-muted">{t(`learning.marks.why.${m.why.reason ?? "unreadable"}`)}</p>}
      {m.why.turned && m.why.turned.length > 0 && <p className="ln-muted">{t("learning.marks.turned", { n: m.why.turned.length })}</p>}
      {late && (
        <Notice kind="warning" title={t(`learning.late.${late.reason}`)}>
          {late.arrived !== undefined && <p>{t("learning.late.times", { made: clock(late.made), allowed: clock(late.allowed), arrived: clock(late.arrived) })}</p>}
          <p>{t("learning.late.decide")}</p>
        </Notice>
      )}
    </>
  );
}

/** "Give the marks": first every calculated mark with the answer as it was written, so that no mark goes out that no person looked at (PDF 8.3). */
const RELEASE_PAGE = 8;
function Release({ q, done, toMarks }: { q: QuizOut; done: () => void; toMarks: () => void }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<Marks>(`/learning/quizzes/${q.id}/marks`);
  const [wrong, setWrong] = useState<Refused>();
  const [page, setPage] = useState(1);
  const [looked, setLooked] = useState<number[]>([1]); // the pages of calculated marks that were on the screen
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  const names = Object.fromEntries(data.students.map((s) => [s.id, s.name]));
  const items = Object.fromEntries(data.items.map((i) => [i.id, i]));
  const calculated = data.answers.filter((a) => a.mark.how === "sum");
  const waiting = data.answers.filter((a) => !a.mark.final).length;
  const written = data.answers.every((a) => a.mark.final || items[a.question_id]?.kind === "text");
  const pages = pageCount(calculated.length, RELEASE_PAGE);
  const open = (p: number) => (setPage(p), setLooked((l) => (l.includes(p) ? l : [...l, p])));
  // the yes counts only for what was shown: the marks of the pages looked at go out, and the button opens once every page was on the screen
  const shown = calculated.filter((_, i) => looked.includes(Math.floor(i / RELEASE_PAGE) + 1));
  const left = pages - looked.filter((p) => p <= pages).length;
  const give = () => call("POST", `/learning/quizzes/${q.id}/release`, { seen: shown.map((a) => a.id) }).then(done, setWrong);
  return (
    <div className="ks-form">
      {waiting > 0 && (
        <Notice kind="warning" title={t(written ? "learning.release.wait_written" : "learning.release.wait", { n: waiting })}>
          <Button onClick={toMarks}>{t("learning.release.to_marks")}</Button>
        </Notice>
      )}
      <p>{calculated.length ? t("learning.release.look", { n: calculated.length }) : t("learning.release.none")}</p>
      {calculated.length > 0 && (
        <>
          <div className="ln-scroll" role="region" aria-label={t("learning.release.calculated")} tabIndex={0}>
          <Table
            title={t("learning.release.calculated")}
            rows={pageOf(calculated, page, RELEASE_PAGE)}
            rowKey={(a) => a.id}
            columns={[
              { title: t("learning.marks.name"), cell: (a) => <span className="ln-cell">{names[a.person_id]}<span className="ln-muted">{t("learning.play.n", { n: a.n })}</span></span> },
              { title: t("learning.release.written"), cell: (a) => <Answered item={items[a.question_id]} given={a.given} lang={q.language} /> },
              { title: t("learning.marks.read_as"), cell: (a) => <bdi dir="ltr" className="ks-formula">{a.mark.why.read || "–"}</bdi> },
              { title: t("learning.marks.points"), number: true, cell: (a) => <span className="ln-nowrap">{t("learning.n_of", { n: a.mark.points, of: a.mark.out_of })}</span> },
            ]}
          />
          </div>
          <Pager page={page} pages={pages} onPage={open} />
          {left > 0 && <p className="ln-muted" role="status">{t("learning.release.pages_left", { n: left })}</p>}
        </>
      )}
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" icon="check" disabled={waiting > 0 || left > 0} onClick={() => void give()}>{calculated.length ? t("learning.release.yes_n", { n: shown.length }) : t("learning.do.release")}</Button>
      </div>
    </div>
  );
}

function RubricSays({ m, item, lang }: { m: Marked; item: Item; lang: string }) {
  const { t } = useTexts();
  const ideas = item.key?.ideas ?? [];
  return (
    <ul className="ln-rubric">
      {ideas.map((idea, i) => {
        const found = m.why.found?.find((f) => f.idea === i);
        return (
          <li key={i} className={found ? "ln-rubric--found" : ""}>
            <Pill kind={found ? "good" : "info"}>{t(found ? "learning.rubric.found" : "learning.rubric.missing")}</Pill>
            <span className="ln-rubric__text"><Said text={idea.says} lang={lang} />{found && <span className="ln-muted" dir="auto" lang={lang}>“{found.words}”</span>}</span>
          </li>
        );
      })}
    </ul>
  );
}

// --- the question bank ----------------------------------------------------------------------------------------------------------------------------------------

interface BankRow extends Item {
  topic_id: string;
  language: string;
  state: "draft" | "approved" | "withdrawn";
  made_how: "person" | "machine" | "practice";
  made_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  used: number;
}
const STATE_KIND = { draft: "warning", approved: "good", withdrawn: "info" } as const;

const BANK_PAGE = 10;
export function Bank({ me }: { me: { roles: string[] } }) {
  const { t, language } = useTexts();
  const [filter, setFilter] = useState({ topic_id: "", level: "", language: language as string, state: "" });
  const [page, setPage] = useState(1);
  const query = new URLSearchParams(Object.entries(filter).filter(([, v]) => v)).toString();
  const { data, error, again } = useCall<BankRow[]>(`/learning/questions?${query}`);
  const { data: choices } = useCall<Choices>("/learning/choices");
  const [writing, setWriting] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const teacher = me.roles.includes("teacher");
  const act = (q: BankRow, what: "approve" | "withdraw" | "delete") =>
    (what === "delete" ? call("DELETE", `/learning/questions/${q.id}`) : call("POST", `/learning/questions/${q.id}/${what}`)).then(() => (again(), tell(t(`learning.done.${what}`))), setWrong);
  const set = (k: keyof typeof filter) => (e: { target: { value: string } }) => (setFilter({ ...filter, [k]: e.target.value }), setPage(1));
  const pages = pageCount(data?.length ?? 0, BANK_PAGE);
  return (
    <>
      <PageHead title={t("learning.bank.title")} text={t("learning.bank.about")}>
        {teacher && <Button kind="primary" icon="plus" onClick={() => setWriting(true)}>{t("learning.bank.new")}</Button>}
      </PageHead>
      <Notice title={t("learning.practice")} />
      <div className="ln-filters">
        <Select label={t("learning.topic")} value={filter.topic_id} onChange={set("topic_id")} options={[{ value: "", label: t("learning.all") }, ...(choices?.topics ?? []).map((p) => ({ value: p.id, label: named(p.names, language) }))]} />
        <Select label={t("learning.level")} value={filter.level} onChange={set("level")} options={[{ value: "", label: t("learning.all") }, ...[1, 2, 3].map((l) => ({ value: String(l), label: t(`learning.level.${l}`) }))]} />
        <Select label={t("learning.quiz.language")} value={filter.language} onChange={set("language")} options={[{ value: "", label: t("learning.all") }, ...LANGUAGES.map((l) => ({ value: l, label: t(`learning.language.${l}`) }))]} />
        <Select label={t("learning.quiz.state")} value={filter.state} onChange={set("state")} options={[{ value: "", label: t("learning.all") }, ...(["draft", "approved", "withdrawn"] as const).map((s) => ({ value: s, label: t(`learning.qstate.${s}`) }))]} />
      </div>
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("learning.questions_n", { n: data.length })}>
          <Table
            title={t("learning.bank.title")}
            rows={pageOf(data, Math.min(page, pages), BANK_PAGE)}
            rowKey={(q) => q.id}
            columns={[
              { title: t("learning.bank.question"), cell: (q) => <span className="ln-cell"><Said text={q.text} lang={q.language} /><span className="ln-muted">{named(q.topic, language)} · {t(`learning.level.${q.level}`)} · {t(`learning.language.${q.language}`)}</span></span> },
              { title: t("learning.bank.kind"), cell: (q) => t(`learning.kind.${q.kind}`) },
              { title: t("learning.bank.made"), cell: (q) => <span className="ln-cell">{t(`learning.made_how.${q.made_how}`)}{q.made_by && q.made_how !== "practice" && <bdi className="ln-muted">{q.made_by}</bdi>}</span> },
              { title: t("learning.quiz.state"), cell: (q) => <Pill kind={STATE_KIND[q.state]}>{t(`learning.qstate.${q.state}`)}</Pill> },
              ...(teacher ? [{ title: t("learning.bank.do"), cell: (q: BankRow) => (
                <span className="ks-row">
                  {q.state === "draft" && <Button small kind="ghost" onClick={() => void act(q, "approve")}>{t("learning.bank.approve")}</Button>}
                  {q.state === "draft" && <Button small kind="ghost" onClick={() => void act(q, "delete")}>{t("kit.delete")}</Button>}
                  {q.state === "approved" && <Button small kind="ghost" onClick={() => void act(q, "withdraw")}>{t("learning.bank.withdraw")}</Button>}
                </span>
              ) }] : []),
            ]}
          />
          <Pager page={Math.min(page, pages)} pages={pages} onPage={setPage} />
        </Card>
      )}
      <Dialog open={writing} title={t("learning.bank.new")} onClose={() => setWriting(false)}>
        {writing && choices && <Write topics={choices.topics} done={() => (setWriting(false), again(), tell(t("learning.bank.saved")))} cancel={() => setWriting(false)} />}
      </Dialog>
    </>
  );
}

const lines = (s: string) => s.split("\n").map((l) => l.trim()).filter(Boolean);
/** A new question as a draft. Each kind asks for what it needs; the service checks it again and says plainly what is missing. */
/** Digits as a teacher may type them: 0-9, Arabic-Indic ٠-٩ and Eastern ۰-۹. */
const digits = (text: string) => text.replace(/[\u0660-\u0669]/g, (d) => String(d.charCodeAt(0) - 0x0660)).replace(/[\u06F0-\u06F9]/g, (d) => String(d.charCodeAt(0) - 0x06f0));
/** The two sides of a pair. "→" (or "->") stands between them; without it the one "=": "x + 3 = 10 → 7" keeps its equation whole. Undefined: not clear. */
function sides(line: string): [string, string] | undefined {
  const arrow = line.split(/\s*(?:→|->|⟶|←)\s*/);
  if (arrow.length === 2) return arrow[0].trim() && arrow[1].trim() ? [arrow[0].trim(), arrow[1].trim()] : undefined;
  if (arrow.length > 2) return undefined;
  const equal = line.split("=");
  return equal.length === 2 && equal[0].trim() && equal[1].trim() ? [equal[0].trim(), equal[1].trim()] : undefined;
}

function Write({ topics, done, cancel }: { topics: Topic[]; done: () => void; cancel: () => void }) {
  const { t, language } = useTexts();
  const [kind, setKind] = useState<Kind>("one");
  const [pictures, setPictures] = useState<string[]>(["balance_left", "balance_level", "balance_right"]);
  const [wrong, setWrong] = useState<Refused>();
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const rights = digits(f.right ?? "").split(/[\s,،;]+/).filter(Boolean).map((n) => Number(n) - 1);
    let body = {}, key = {};
    if (kind === "one" || kind === "many") (body = { options: lines(f.options) }), (key = { right: kind === "many" ? rights : rights[0] });
    if (kind === "picture") (body = { options: pictures }), (key = { right: rights[0] });
    if (kind === "number") key = { value: f.value, ...(f.within ? { within: Number(f.within) } : {}) };
    if (kind === "text") key = { ideas: lines(f.ideas).map((l) => { const [says, words = ""] = l.split(/[:：]/); return { says: says.trim(), words: words.split(/[,،;]/).map((w) => w.trim()).filter(Boolean) }; }) };
    if (kind === "match") {
      // never lose a part of a pair without a word: a line that is not clear is refused with its number and how to write it
      const written = lines(f.pairs);
      const unclear = written.findIndex((l) => !sides(l));
      if (unclear >= 0) return setWrong(new Refused(400, { say: keepMath(t("learning.bank.pair_unclear", { n: unclear + 1, line: written[unclear] })), do: keepMath(t("learning.bank.pairs_hint")), code: "pair_unclear", field: "pairs" }));
      const pairs = written.map((l) => sides(l)!);
      const right = [...pairs.map((p) => p[1])].sort();
      body = { left: pairs.map((p) => p[0]), right };
      key = { pairs: pairs.map((p) => right.indexOf(p[1])) };
    }
    setWrong(undefined);
    call("POST", "/learning/questions", { topic_id: f.topic_id, kind, level: Number(f.level), language: f.language, text: f.text, marks: Number(f.marks || 1), source: f.source, body, key }).then(done, setWrong);
  };
  return (
    <form className="ks-form" onSubmit={send}>
      <div className="ln-two">
        <Select label={t("learning.topic")} name="topic_id" options={topics.map((p) => ({ value: p.id, label: named(p.names, language) }))} />
        <Select label={t("learning.bank.kind")} name="kind" value={kind} onChange={(e) => setKind(e.target.value as Kind)} options={(["one", "many", "number", "text", "match", "picture"] as const).map((k) => ({ value: k, label: t(`learning.kind.${k}`) }))} />
        <Select label={t("learning.level")} name="level" options={[1, 2, 3].map((l) => ({ value: String(l), label: t(`learning.level.${l}`) }))} />
        <Select label={t("learning.quiz.language")} name="language" defaultValue={language} options={LANGUAGES.map((l) => ({ value: l, label: t(`learning.language.${l}`) }))} />
      </div>
      <TextInput label={t("learning.bank.question")} name="text" maxLength={1000} data-first />
      {(kind === "one" || kind === "many") && <Area label={t("learning.bank.options")} name="options" hint={t("learning.bank.options_hint")} />}
      {kind === "picture" && (
        <fieldset className="ln-checks ln-checks--row">
          <legend className="uav-field__label">{t("learning.bank.pictures")}</legend>
          {PICTURES.map((p) => <Check key={p} label={<span className="ln-pick"><Picture name={p} size={32} />{t(`learning.picture.${p}`)}</span>} checked={pictures.includes(p)} onChange={() => setPictures(pictures.includes(p) ? pictures.filter((x) => x !== p) : [...pictures, p])} />)}
        </fieldset>
      )}
      {(kind === "one" || kind === "many" || kind === "picture") && <TextInput label={t("learning.bank.right")} name="right" hint={keepMath(t(kind === "many" ? "learning.bank.right_many" : "learning.bank.right_one"))} inputMode="numeric" />}
      {kind === "number" && (
        <div className="ln-two">
          <TextInput label={t("learning.bank.value")} name="value" dir="ltr" hint={keepMath(t("learning.bank.value_hint"))} />
          <TextInput label={t("learning.bank.within")} name="within" type="number" step="any" min={0} optional />
        </div>
      )}
      {kind === "text" && <Area label={t("learning.bank.ideas")} name="ideas" hint={t("learning.bank.ideas_hint")} />}
      {kind === "match" && <Area label={t("learning.bank.pairs")} name="pairs" hint={t("learning.bank.pairs_hint")} />}
      <div className="ln-two">
        {kind !== "text" && <TextInput label={t("learning.bank.marks")} name="marks" type="number" min={0.5} max={100} step={0.5} defaultValue={1} />}
        <TextInput label={t("learning.source")} name="source" maxLength={300} optional hint={t("learning.bank.source_hint")} />
      </div>
      <Notice kind="info" title={t("learning.bank.draft_note")} />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit">{t("learning.bank.save")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

function Area({ label, name, hint }: { label: string; name: string; hint: string }) {
  return (
    <div className="uav-field">
      <label className="uav-field__label" htmlFor={`ln-${name}`}>{label}</label>
      <textarea id={`ln-${name}`} name={name} className="uav-input ln-area" dir="auto" required aria-describedby={`ln-${name}-hint`} />
      <p id={`ln-${name}-hint`} className="uav-field__hint">{keepMath(hint)}</p>
    </div>
  );
}

// --- question papers ------------------------------------------------------------------------------------------------------------------------------------------

export interface PaperRow {
  id: string;
  title: string;
  language: string;
  subject: string;
  questions: number;
  marks: number;
  made_by: string | null;
  made_at: string;
}

export function Papers({ me }: { me: { roles: string[] } }) {
  const { t, date, language } = useTexts();
  const { data, error, again } = useCall<PaperRow[]>("/learning/papers");
  const { data: choices } = useCall<Choices>("/learning/choices");
  const [topics, setTopics] = useState<string[]>([]);
  const [levels, setLevels] = useState([1, 2, 3]);
  const [wrong, setWrong] = useState<Refused>();
  const teacher = me.roles.includes("teacher");
  useEffect(() => void (choices && !topics.length && setTopics(choices.topics.map((p) => p.id))), [choices]); // eslint-disable-line react-hooks/exhaustive-deps
  const make = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    call<PaperRow>("POST", "/learning/papers", { title: f.title, language: f.language, marks: Number(f.marks), topics, levels }).then((p) => (tell(t("learning.paper.made")), (window.location.hash = `/learning/paper/${p.id}`)), setWrong);
  };
  return (
    <>
      <PageHead title={t("learning.papers.title")} text={t("learning.papers.about")} />
      {teacher && choices && (
        <Card title={t("learning.papers.new")}>
          <form className="ks-form ln-wide" onSubmit={make}>
            <div className="ln-two">
              <TextInput label={t("learning.quiz.title")} name="title" maxLength={120} defaultValue={t("learning.papers.default_title")} />
              <Select label={t("learning.quiz.language")} name="language" defaultValue={language} options={LANGUAGES.map((l) => ({ value: l, label: t(`learning.language.${l}`) }))} />
              <TextInput label={t("learning.papers.marks")} name="marks" type="number" min={1} max={200} defaultValue={20} hint={t("learning.papers.marks_hint")} />
            </div>
            <TopicChecks topics={choices.topics} chosen={topics} setChosen={setTopics} />
            <LevelChecks chosen={levels} setChosen={setLevels} />
            <Wrong error={wrong} />
            <div className="ks-row"><Button kind="primary" type="submit" icon="plus" disabled={!topics.length || !levels.length}>{t("learning.papers.make")}</Button></div>
          </form>
        </Card>
      )}
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("learning.papers_n", { n: data.length })}>
          <Table
            title={t("learning.papers.title")}
            rows={data}
            rowKey={(p) => p.id}
            columns={[
              { title: t("learning.quiz.title"), cell: (p) => <a className="ln-link" href={link(`/learning/paper/${p.id}`)}><Said text={p.title} lang={p.language} /></a> },
              { title: t("learning.quiz.language"), cell: (p) => t(`learning.language.${p.language}`) },
              { title: t("learning.papers.questions"), number: true, cell: (p) => t("learning.questions_n", { n: p.questions }) },
              { title: t("learning.papers.marks"), number: true, cell: (p) => t("learning.marks_n", { n: p.marks }) },
              { title: t("learning.quiz.made"), cell: (p) => <>{date(p.made_at)}{p.made_by && <> · <bdi>{p.made_by}</bdi></>}</> },
            ]}
          />
        </Card>
      )}
    </>
  );
}
