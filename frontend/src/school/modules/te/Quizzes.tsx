import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Ask, Badge, Bars, Btn, Cards, Chips, Face, Fold, Ic, Line, Lines, Link, Many, None, Note, OneFold, OnOff, Page, Quiet, Sheet, Tag, Tile, type IcName } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { LANGUAGES, type Language } from "../../kit/texts-core";
import { Busy, tell, TextInput, Wrong } from "../../kit/ui";
import { ClassTabs, Figure, Finished, percent, useAsked, useClass, type ClassReport } from "./parts";

/** What the service of the quizzes says (school/modules/learning/api.py). */
interface Quiz {
  id: string;
  title: string;
  class_id: string;
  class_name: string;
  language: string;
  place: "home" | "class";
  state: "ready" | "open" | "closed";
  due_at: string | null;
  released_at: string | null;
  kind: "quiz" | "own" | "revision";
  questions: number;
  students: number;
  answered: number;
  waiting: number;
}
type Kind = "one" | "many" | "number" | "text" | "match" | "picture";
interface Item {
  id: string;
  kind: Kind;
  text: string;
  language?: string;
  topic_id?: string;
  body: { options?: string[]; left?: string[]; right?: string[] };
  key: { right?: number | number[]; value?: string; pairs?: number[]; ideas?: { says: string }[] };
  answers: number;
  right: number;
}
interface Given {
  choice?: number;
  choices?: number[];
  value?: string;
  text?: string;
  pairs?: number[];
}
interface Answer {
  id: string;
  person_id: string;
  question_id: string;
  given: Given;
  mark: { points: number; out_of: number; how: string; final: boolean; why: { missing?: number[] }; note: string };
}
interface Marks {
  quiz: Quiz;
  items: Item[];
  students: { id: string; name: string; answered: number; sent: boolean }[];
  answers: Answer[];
}
interface Choices {
  classes: { id: string; name: string }[];
  topics: { id: string; code: string; names: Record<string, string>; subject: string }[];
  lessons: { id: string; class_id: string }[];
}

/** An answer, or the right one, in words. */
function useWritten() {
  const { t } = useTexts();
  return (item: Item, g: Given | Item["key"]) => {
    const option = (i: number) => (item.kind === "picture" ? t(`learning.picture.${item.body.options?.[i]}`) : item.body.options?.[i] ?? "");
    const picked = "choice" in g && g.choice !== undefined ? [g.choice] : "choices" in g && g.choices ? g.choices : "right" in g && g.right !== undefined ? [g.right].flat() : undefined;
    if (picked) return picked.map(option).join(comma());
    if (g.pairs) return g.pairs.map((to, i) => `${item.body.left?.[i]} → ${item.body.right?.[to]}`).join(comma());
    if ("ideas" in g && g.ideas) return g.ideas.map((x) => x.says).join(". ");
    return g.value ?? ("text" in g ? g.text : "") ?? "";
  };
}

const FIRST = 6;
/** Canvas "TeQuiz": what waits for a mark, and the quizzes. */
export function Quizzes() {
  const { t } = useTexts(), asked = useAsked(), rows = useCall<Quiz[]>("/learning/quizzes");
  const [open, setOpen] = useState<Quiz>(), [marking, setMarking] = useState<Quiz>(), [making, setMaking] = useState(asked.has("new")), [own, setOwn] = useState(asked.has("own")), [all, setAll] = useState(false);
  if (rows.error) return <Wrong error={rows.error} again={rows.again} />;
  if (!rows.data) return <Busy />;
  const quizzes = rows.data.map((q) => (q.kind === "own" ? { ...q, title: t("te.level.own") } : q)), first = quizzes.find((q) => q.waiting && q.state === "closed"), waiting = quizzes.filter((q) => q.state === "closed").reduce((n, q) => n + q.waiting, 0), shown = all ? quizzes : quizzes.slice(0, FIRST);
  return (
    <Page title={t("te.quizzes")} act={<Btn kind="primary" icon="plus" onClick={() => setMaking(true)}>{t("te.quiz.new")}</Btn>}>
      {first && <Note kind="warn" icon="quiz" title={t("te.need.mark", { n: waiting })} act={<Btn kind="primary" onClick={() => setMarking(first)}>{t("te.quiz.mark_them")}</Btn>}><bdi>{first.title}</bdi>, <bdi>{first.class_name}</bdi></Note>}
      {!quizzes.length && <div className="te-fill"><None icon="quiz" title={t("te.quiz.none")}>{t("te.quiz.none_sub")}</None></div>}
      {quizzes.length > 0 && <div className={shown.length > 2 ? "te-full" : undefined}><Cards n={3} grow={shown.length > 2} least={170}>{shown.map((q) => <QuizCard key={q.id} q={q} onClick={() => setOpen(q)} />)}</Cards></div>}
      <div className="sf-row sf-row--wrap">{quizzes.length > shown.length && <Btn icon="down" onClick={() => setAll(true)}>{t("te.show_all", { n: quizzes.length })}</Btn>}<Link onClick={() => setOwn(true)}>{t("te.level.own")}</Link><Link href="/learning/bank">{t("te.quiz.bank")}</Link><Link href="/learning/papers">{t("te.quiz.papers")}</Link><Link href="/links/rooms">{t("links.rooms.title")}</Link></div>
      {open && <One q={quizzes.find((q) => q.id === open.id) ?? open} onClose={() => setOpen(undefined)} again={rows.again} mark={(q) => (setOpen(undefined), setMarking(q))} />}
      {marking && <MarkAll q={marking} onClose={() => (setMarking(undefined), rows.again())} />}
      {making && <Make klass={asked.get("class") ?? ""} topic={asked.get("topic") ?? ""} student={asked.get("student") ?? ""} onClose={() => setMaking(false)} made={rows.again} />}
      {own && <OwnExercises onClose={() => setOwn(false)} made={rows.again} />}
    </Page>
  );
}

function QuizCard({ q, onClick }: { q: Quiz; onClick: () => void }) {
  const { t } = useTexts();
  const live = q.state === "open" && q.place === "class", draft = q.state === "ready", marked = q.state === "closed" && !q.waiting;
  const icon: IcName = live ? "live" : draft ? "pen" : q.state === "open" ? "clock" : marked ? "check" : "quiz";
  const line = live ? t("te.quiz.live") : draft ? t(q.place === "class" ? "te.quiz.ready_class" : "te.quiz.ready_home") : q.released_at ? t("te.quiz.given") : marked ? t("te.quiz.to_give") : t("te.quiz.answered", { n: q.answered, of: q.students });
  return (
    <Tile onClick={onClick} className="te-quiz">
      <Badge icon={icon} size={52} kind={draft ? "off" : "acc"} />
      <span className="te-now__t"><b dir="auto">{q.title}</b><small>{q.class_name}, {line}</small></span>
      {q.state !== "ready" && !live && !q.released_at && <span className="te-bar" aria-hidden="true"><span style={{ width: `${(100 * q.answered) / Math.max(1, q.students)}%` }} /></span>}
    </Tile>
  );
}

const ENOUGH = 5; // a question that fewer have answered is not called the hardest
/** Canvas "TeQuizOne": how one quiz stands, and the next thing that can be done with it. */
function One({ q, onClose, again, mark }: { q: Quiz; onClose: () => void; again: () => void; mark: (q: Quiz) => void }) {
  const { t, language, date } = useTexts(), { data, error, again: load } = useCall<Marks>(`/learning/quizzes/${q.id}/marks`), lessons = useCall<Choices>("/learning/choices").data?.lessons;
  const [wrong, setWrong] = useState<Refused>(), [closing, setClosing] = useState(false), [giving, setGiving] = useState(false);
  const act = (body: object, said: string) => call("POST", `/learning/quizzes/${q.id}/do`, body).then(() => (tell(t(said), "good"), again(), load(), onClose()), setWrong);
  const back = () => call("DELETE", `/learning/quizzes/${q.id}`).then(() => (tell(t("te.taken_back"), "good"), again(), onClose()), setWrong);
  const lesson = lessons?.find((l) => l.class_id === q.class_id);
  // only what has its mark counts: an answer that waits for the teacher is not wrong
  const items = (data?.items ?? []).map((i) => { const mine = data!.answers.filter((a) => a.question_id === i.id && a.mark.final); return { ...i, answers: mine.length, right: mine.filter((a) => a.mark.points === a.mark.out_of).length }; }), answers = items.reduce((n, i) => n + i.answers, 0), hard = items.filter((i) => i.answers >= ENOUGH).sort((a, b) => a.right / a.answers - b.right / b.answers)[0];
  const missing = (data?.students ?? []).filter((s) => (q.place === "home" ? !s.sent : !s.answered));
  const remind = () => call<{ reminded: number }>("POST", `/learning/quizzes/${q.id}/remind`).then((r) => (setWrong(undefined), tell(t("te.level.is_reminded", { n: r.reminded }), "good")), setWrong);
  const line = q.state === "ready" ? t(q.place === "class" ? "te.quiz.ready_class" : "te.quiz.ready_home") : q.state === "open" ? (q.place === "class" ? t("te.quiz.live") : q.due_at ? t("te.quiz.until", { date: date(q.due_at, { day: "numeric", month: "long" }) }) : t("te.quiz.open")) : q.released_at ? t("te.quiz.given") : t("te.quiz.closed");
  if (giving && data) return <Give data={data} onClose={onClose} done={() => (again(), onClose())} />;
  const foot = q.state === "ready" ? <><Btn kind="warn" icon="bin" onClick={back}>{t("te.take_back")}</Btn>{q.place === "home" ? <Btn kind="primary" icon="check" onClick={() => act({ what: "open" }, "te.quiz.is_given")}>{t("te.quiz.give")}</Btn> : lesson ? <Btn kind="primary" icon="live" onClick={() => act({ what: "open", session_id: lesson.id }, "te.live.ask_done")}>{t("te.live.ask")}</Btn> : null}</>
    : q.state === "open" ? <Btn icon="stop" onClick={() => setClosing(true)}>{t("te.live.quiz_close")}</Btn>
    : q.waiting ? <Btn kind="primary" icon="pen" onClick={() => mark(q)}>{t("te.quiz.mark_them")}</Btn>
    : !q.released_at && q.answered ? <Btn kind="primary" icon="check" onClick={() => setGiving(true)}>{t("te.quiz.give_marks", { name: q.class_name })}</Btn> : <Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>;
  return (
    <>
      <Sheet open={!closing} title={q.title} sub={`${q.class_name}. ${line}`} onClose={() => closing || onClose()} foot={foot}>
        <Wrong error={wrong ?? error} />
        {!data && !error && <Busy />}
        {data && (
          <>
            {q.state !== "ready" && <div className="te-figures"><Figure value={t("te.of", { n: q.answered, of: q.students })} text={t("te.quiz.have_answered")} /><Figure value={percent(answers ? items.reduce((n, i) => n + i.right, 0) / answers : null, language)} text={t("te.right")} /></div>}
            <Lines>
              {hard && hard.right < hard.answers && <Line lead={<Badge icon="flag" kind="warn" />} name={t("te.quiz.hardest", { text: hard.text })} sub={t("te.quiz.right_of", { n: hard.right, of: hard.answers })} />}
              {q.state !== "ready" && missing.length > 0 && <Fold icon="users" label={t("te.quiz.missing")} value={t("te.students_n", { n: missing.length })}><ul className="te-words te-words--calm">{missing.map((s) => <li key={s.id} dir="auto">{s.name}</li>)}</ul>{q.state === "open" && q.place === "home" && <div className="sf-row"><Btn kind="soft" icon="bell" onClick={remind}>{t("te.level.remind")}</Btn></div>}</Fold>}
              <Fold icon="chart" label={t("te.quiz.all")} value={t("te.questions_n", { n: q.questions })}>
                {answers ? <Bars wide="9.5rem" label={t("te.right")} rows={items.map((i) => ({ name: i.text, value: i.answers ? (100 * i.right) / i.answers : 0, text: t("te.of", { n: i.right, of: i.answers }) }))} /> : <ol className="te-list">{items.map((i) => <li key={i.id} dir="auto">{i.text}</li>)}</ol>}
              </Fold>
            </Lines>
            <Btn kind="ghost" href={`/learning/quiz/${q.id}`}>{t("te.quiz.whole")}</Btn>
          </>
        )}
      </Sheet>
      <Ask open={closing} title={t("te.live.close_ask")} yes={t("te.live.quiz_close")} onYes={() => act({ what: "close" }, "te.quiz.is_closed")} onClose={() => setClosing(false)}>{t("te.live.close_text")}</Ask>
    </>
  );
}

/** Canvas "TeQuizMark": one written answer after the other. The AI proposes, only the press of the teacher is a mark. */
function MarkAll({ q, onClose }: { q: Quiz; onClose: () => void }) {
  const { t } = useTexts(), written = useWritten(), { data, error, again } = useCall<Marks>(`/learning/quizzes/${q.id}/marks`);
  const [queue, setQueue] = useState<string[]>(), [at, setAt] = useState(0), [points, setPoints] = useState<number>(), [note, setNote] = useState(""), [wrong, setWrong] = useState<Refused>(), [giving, setGiving] = useState(false);
  useEffect(() => void (data && !queue && setQueue(data.answers.filter((a) => !a.mark.final).map((a) => a.id))), [data, queue]);
  const a = data?.answers.find((x) => x.id === queue?.[at]), item = data?.items.find((i) => i.id === a?.question_id), who = data?.students.find((s) => s.id === a?.person_id)?.name ?? "";
  // an answer that has its mark already (the teacher went back) shows it; one without shows no choice: the teacher decides
  useEffect(() => (setPoints(a?.mark.final ? a.mark.points : undefined), setNote(a?.mark.note ?? "")), [a]);
  if (giving && data) return <Give data={data} onClose={onClose} done={onClose} />;
  const done = queue && at >= queue.length;
  const next = () => call("POST", `/learning/answers/${a!.id}/mark`, { points, note }).then(() => (setWrong(undefined), setAt(at + 1), again()), setWrong);
  const most = a?.mark.out_of ?? 0, choices = Array.from({ length: Math.floor(most) + 1 }, (_, i) => Math.floor(most) - i);
  const word = (p: number) => t(p === most ? "te.mark.right" : p === 0 ? "te.mark.not_yet" : p === 1 && most > 2 ? "te.mark.start" : "te.mark.partly");
  const lacks = (a?.mark.why.missing ?? []).map((i) => item?.key.ideas?.[i]?.says).filter(Boolean);
  return (
    <Sheet title={t(done ? "te.mark.all" : "te.mark.title")} sub={a ? `${t("te.of", { n: at + 1, of: queue!.length })}${comma()}${t("te.mark.points", { n: most })}` : `${q.title}${comma()}${q.class_name}`} onClose={onClose}
      foot={a ? <>{at > 0 && <Btn kind="ghost" onClick={() => setAt(at - 1)}>{t("kit.back")}</Btn>}<Btn kind="primary" after="right" disabled={points === undefined} onClick={next}>{t("te.live.q_next")}</Btn></>
        : done && <><Btn onClick={onClose}>{t("te.live.later")}</Btn><Btn kind="primary" icon="check" onClick={() => setGiving(true)}>{t("te.quiz.give_marks", { name: q.class_name })}</Btn></>}>
      <Wrong error={wrong ?? error} />
      {!data && !error && <Busy />}
      {done && <Finished title={t("te.mark.thanks")}>{t("te.mark.see")}</Finished>}
      {a && item && (
        <>
          <div className="te-who"><Face name={who} size={48} /><span className="te-now__t"><b dir="auto">{who}</b><small dir="auto">{item.text}</small></span></div>
          <p className="te-would" dir="auto">{written(item, a.given) || t("te.mark.empty")}</p>
          <p className="te-proposal"><Ic name="sparkle" size={20} /><span><b>{t("te.mark.proposes", { n: a.mark.points })}</b> {lacks.length > 0 && <span dir="auto">{t("te.mark.missing", { what: lacks.join(comma()) })}</span>}</span></p>
          <div className="te-marks" role="group" aria-label={t("te.mark.title")}>{choices.map((p) => <button key={p} type="button" aria-pressed={points === p} onClick={() => setPoints(p)}><b>{p}</b>{word(p)}</button>)}</div>
          <Lines key={a.id}><Fold icon="chat" label={t("te.mark.word")} value={note ? <span dir="auto">{note}</span> : t("te.mark.word_none")}><TextInput label={t("te.mark.word")} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} dir="auto" /></Fold></Lines>
        </>
      )}
    </Sheet>
  );
}

/** Before the class sees its marks the teacher has seen every mark that was calculated, with the answer as it was written: the button waits for the end of the list. */
function Give({ data, onClose, done }: { data: Marks; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), written = useWritten(), end = useRef<HTMLSpanElement>(null);
  const sums = useMemo(() => data.answers.filter((a) => a.mark.how === "sum"), [data]);
  const [seen, setSeen] = useState(!sums.length), [wrong, setWrong] = useState<Refused>();
  const names = new Map(data.students.map((s) => [s.id, s.name]));
  useEffect(() => {
    if (!end.current) return;
    const look = new IntersectionObserver((all) => all.some((e) => e.isIntersecting) && setSeen(true));
    look.observe(end.current);
    return () => look.disconnect();
  }, []);
  const give = () => call("POST", `/learning/quizzes/${data.quiz.id}/release`, { seen: sums.map((a) => a.id) }).then(() => (tell(t("te.quiz.are_given"), "good"), done()), setWrong);
  return (
    <Sheet title={t("te.quiz.give_marks", { name: data.quiz.class_name })} sub={data.quiz.title} onClose={onClose} foot={<><Btn onClick={onClose}>{t("te.live.later")}</Btn><Btn kind="primary" icon="check" disabled={!seen} onClick={give}>{t("te.quiz.give_marks", { name: data.quiz.class_name })}</Btn></>}>
      <Wrong error={wrong} />
      <Quiet>{sums.length ? t("te.quiz.calculated") : t("te.quiz.see_own")}</Quiet>
      {data.items.filter((i) => sums.some((a) => a.question_id === i.id)).map((i) => (
        <section key={i.id} className="te-sums"><h3 dir="auto">{i.text} <span className="sf-quiet">{t("te.answer", { answer: written(i, i.key) })}</span></h3>
          <ul>{sums.filter((a) => a.question_id === i.id).map((a) => <li key={a.id}><span dir="auto">{names.get(a.person_id)}</span><b dir="auto">{written(i, a.given)}</b><Tag kind={a.mark.points === a.mark.out_of ? "good" : "warn"}>{t(a.mark.points === a.mark.out_of ? "te.mark.right" : "te.mark.not_yet")}</Tag></li>)}</ul>
        </section>
      ))}
      <span ref={end} />
    </Sheet>
  );
}

const MOST = 6, DUE = [1, 3, 7];
/** Canvas "TeQuizNew": where, about what, then one question after the other out of the approved ones; at last for whom. */
function Make({ klass, topic, student, onClose, made }: { klass: string; topic: string; student: string; onClose: () => void; made: () => void }) {
  const { t, language } = useTexts(), choices = useCall<Choices>("/learning/choices"), bank = useCall<(Item & { language: string; topic_id: string })[]>("/learning/questions?state=approved");
  const [place, setPlace] = useState<"home" | "class" | undefined>(student ? "home" : undefined), [topics, setTopics] = useState<string[]>(), [lang, setLang] = useState<string>(), [step, setStep] = useState<"what" | "questions" | "who">("what");
  const [taken, setTaken] = useState<string[]>([]), [left, setLeft] = useState<string[]>([]), [who, setWho] = useState(klass), [due, setDue] = useState("7"), [some_, setSome] = useState<string[]>(student ? student.split(",") : []), [own, setOwn] = useState(false), [wrong, setWrong] = useState<Refused>();
  const written = useWritten(), name = (x: { names: Record<string, string> }) => x.names[language] || x.names.en;
  const picked = topics ?? choices.data?.topics.filter((x) => x.code === topic).map((x) => x.id) ?? [];
  const about = (bank.data ?? []).filter((q) => picked.includes(q.topic_id)), languages = LANGUAGES.filter((l) => about.some((q) => q.language === l.code)), spoken = lang ?? (languages.some((l) => l.code === language) ? language : languages[0]?.code);
  const pool = about.filter((q) => q.language === spoken), rest = pool.filter((q) => !taken.includes(q.id) && !left.includes(q.id)), now = rest[0], most = Math.min(MOST, pool.length);
  const some = (choices.data?.topics ?? []).filter((x) => (bank.data ?? []).some((q) => q.topic_id === x.id));
  const take = () => (setTaken([...taken, now.id]), (taken.length + 1 >= most || rest.length === 1) && setStep("who"));
  const title = (choices.data?.topics ?? []).filter((x) => picked.includes(x.id)).map(name).join(comma()).slice(0, 120), lesson = choices.data?.lessons.find((l) => l.class_id === who);
  const follow = own && place === "home", count = follow ? Math.min(5, pool.length) : taken.length;
  const save = async (give: boolean) => {
    const end = new Date();
    end.setDate(end.getDate() + Number(due));
    end.setHours(23, 59, 0, 0);
    try {
      const q = await call<Quiz>("POST", "/learning/quizzes", { class_id: who, title, place, language: spoken, question_ids: follow ? [] : taken, topics: follow ? picked : [], follow, count, students: place === "home" ? some_ : [], due_at: place === "home" ? end.toISOString() : null });
      if (give) await call("POST", `/learning/quizzes/${q.id}/do`, { what: "open", ...(place === "class" && { session_id: lesson!.id }) });
      tell(t(give ? (place === "class" ? "te.live.ask_done" : "te.quiz.is_given") : "te.quiz.is_kept"), "good");
      made();
      onClose();
    } catch (e) {
      setWrong(e as Refused);
    }
  };
  const foot: ReactNode = step === "what" ? <Btn kind="primary" after="right" disabled={!place || !pool.length} onClick={() => (setTaken([]), setLeft([]), setStep(follow ? "who" : "questions"))}>{t(follow ? "te.level.to_whom" : "te.quiz.to_questions")}</Btn>
    : step === "questions" ? <>{taken.length > 0 && <Btn kind="ghost" onClick={() => setStep("who")}>{t("te.quiz.enough")}</Btn>}<Btn icon="repeat" disabled={rest.length < 2} onClick={() => setLeft([...left, now.id])}>{t("te.quiz.another")}</Btn><Btn kind="primary" icon="check" disabled={!now} onClick={take}>{t("te.quiz.take")}</Btn></>
    : <><Btn disabled={!who} onClick={() => save(false)}>{t("te.quiz.keep")}</Btn>{(place === "home" || lesson) && <Btn kind="primary" icon="check" disabled={!who} onClick={() => save(true)}>{t(place === "home" ? "te.quiz.give" : "te.live.ask")}</Btn>}</>;
  const error = choices.error ?? bank.error;
  return (
    <Sheet title={t(step === "what" ? "te.quiz.new" : step === "questions" ? "te.quiz.good" : "te.quiz.who")} sub={step === "questions" ? t("te.quiz.n_of", { n: Math.min(taken.length + 1, most), of: most }) : step === "who" ? `${title}${comma()}${t("te.questions_n", { n: count })}` : undefined} onClose={onClose} foot={foot}>
      <Wrong error={wrong ?? error} />
      {!error && (!choices.data || !bank.data) && <Busy />}
      {step === "what" && choices.data && bank.data && (
        <>
          <Chips label={t("te.quiz.where")} value={place ?? ""} options={[{ value: "home", label: t("te.quiz.home"), icon: "home" }, { value: "class", label: t("te.quiz.class"), icon: "users" }]} set={(v) => setPlace(v as "home")} />
          {some.length ? <div className="te-field"><b>{t("te.quiz.about")}</b><Many label={t("te.quiz.about")} value={picked} options={some.map((x) => ({ value: x.id, label: name(x) }))} set={setTopics} /></div> : <None icon="quiz" title={t("te.quiz.no_questions")} act={<Btn href="/learning/bank">{t("te.quiz.bank")}</Btn>} />}
          {languages.length > 1 && <div className="te-field"><b>{t("te.quiz.language")}</b><Chips<Language> label={t("te.quiz.language")} value={spoken as Language} options={languages.map((l) => ({ value: l.code, label: <span lang={l.code}>{l.name}</span> }))} set={setLang} /></div>}
          {place === "home" && <OnOff icon="flag" name={t("te.level.follow")} sub={t("te.level.follow_sub")} on={own} set={setOwn} />}
          <Quiet>{t("te.quiz.approved")}</Quiet>
        </>
      )}
      {step === "questions" && now && <><p className="te-chalk" dir="auto">{now.text}</p>{now.body.options && <ul className="te-words te-words--calm">{now.body.options.map((o) => <li key={o} dir="auto">{now.kind === "picture" ? t(`learning.picture.${o}`) : o}</li>)}</ul>}<Quiet><span dir="auto">{t("te.answer", { answer: written(now, now.key) })}</span></Quiet></>}
      {step === "who" && (
        <>
          <Chips label={t("te.class")} value={who} options={(choices.data?.classes ?? []).map((k) => ({ value: k.id, label: k.name }))} set={(k) => (setWho(k), setSome([]))} />
          {place === "home" && who && <Whom key={who} klass={who} some={some_} set={setSome} />}
          {place === "home" ? <div className="te-field"><b>{t("te.quiz.until_when")}</b><Chips label={t("te.quiz.until_when")} value={due} options={DUE.map((d) => ({ value: String(d), label: t("te.quiz.in_days", { n: d }) }))} set={setDue} /></div> : <Quiet>{t(lesson ? "te.quiz.in_lesson" : "te.quiz.for_lesson", { name: t("kit.ai_teacher") })}</Quiet>}
        </>
      )}
    </Sheet>
  );
}

/** For the whole class, or only for these students of it. */
function Whom({ klass, some, set }: { klass: string; some: string[]; set: (ids: string[]) => void }) {
  const { t } = useTexts(), { data, error, again } = useCall<ClassReport>(`/reports/class/${klass}`), here = data?.students.filter((s) => !s.left_on) ?? [], names = here.filter((s) => some.includes(s.id)).map((s) => s.name);
  return (
    <Lines>
      <Fold icon="users" label={t("te.level.whom")} value={!some.length ? t("te.level.whole") : names.length && names.length < 3 ? names.join(comma()) : t("te.students_n", { n: some.length })}>
        <Wrong error={error} again={again} />
        {!data && !error && <Busy />}
        <Many label={t("te.level.whom")} value={some} options={here.map((s) => ({ value: s.id, label: s.name }))} set={set} />
      </Fold>
    </Lines>
  );
}

/** What one student would get, and the numbers it comes from (school/modules/learning/own.py). */
interface OwnRow {
  id: string;
  name: string;
  state: "new" | "on" | "off";
  ready: "ready" | "too_few" | "open" | "full" | "no_questions";
  questions: number;
  minutes: number;
  why: { topic: string; names: Record<string, string>; right: number; of: number; n: number }[];
}
interface OwnPage {
  class_id: string;
  subject_id: string;
  subjects: { id: string; name: string }[];
  due: string;
  limit: number;
  students: OwnRow[];
}
/** Own exercises: the teacher sees for each student what and why, and says yes once. Nobody is put in an order: the names stand as in the register. */
function OwnExercises({ onClose, made }: { onClose: () => void; made: () => void }) {
  const { t, language, date } = useTexts(), k = useClass(), [subject, setSubject] = useState(""), [all, setAll] = useState(false);
  const { data, error, again } = useCall<OwnPage>(k.open ? `/learning/own?class_id=${k.open.id}${subject && `&subject_id=${subject}`}` : ""), [wrong, setWrong] = useState<Refused>();
  const page = data?.class_id === k.open?.id ? data : undefined, ready = page?.students.filter((s) => s.questions > 0) ?? [];
  const give = () => call("POST", "/learning/own", { class_id: page!.class_id, subject_id: page!.subject_id, students: ready.map((s) => s.id), due: page!.due }).then(() => (tell(t("te.level.given"), "good"), made(), onClose()), setWrong);
  const turn = (s: OwnRow, on: boolean) => call("PUT", "/learning/own/student", { class_id: page!.class_id, subject_id: page!.subject_id, person_id: s.id, on }).then(() => (setWrong(undefined), again()), setWrong);
  const says = (s: OwnRow) => (s.questions ? `${t("te.questions_n", { n: s.questions })}${comma()}${t("te.level.time", { n: s.minutes })}` : t(`te.level.state.${s.state === "off" ? "off" : s.ready}`));
  return (
    <Sheet title={t("te.level.own")} sub={t("te.level.own_sub")} width={640} onClose={onClose} foot={page && !ready.length ? <Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn> : <><Btn onClick={onClose}>{t("te.live.later")}</Btn><Btn kind="primary" icon="check" disabled={!ready.length} onClick={give}>{t("te.level.give", { n: ready.length })}</Btn></>}>
      <div className="sf-row sf-row--wrap"><ClassTabs classes={k.classes} value={k.open?.id ?? ""} set={(id) => (setSubject(""), k.set(id))} />{page && page.subjects.length > 1 && <Chips label={t("te.quiz.about")} value={page.subject_id} options={page.subjects.map((s) => ({ value: s.id, label: s.name }))} set={setSubject} />}</div>
      <Wrong error={wrong ?? error ?? k.error} />
      {!page && !error && !k.error && <Busy />}
      {page && (
        <>
          <Quiet>{t("te.level.until", { date: date(page.due, { weekday: "long", day: "numeric", month: "long" }), n: page.limit })} {t("te.level.goes_on")}</Quiet>
          <OneFold>
            <Lines label={t("te.students")}>
              {page.students.slice(0, all ? undefined : 6).map((s) => (
                <Fold key={s.id} icon={s.state === "off" ? "stop" : s.questions ? "book" : "clock"} label={says(s)} value={s.name}>
                  {s.why.length > 0 && <ul className="te-words te-words--calm">{s.why.map((w) => <li key={w.topic}><span dir="auto">{w.names[language] || w.names.en}</span>: {t("te.questions_n", { n: w.n })}. {t("te.level.right_of", { n: w.right, of: w.of })}</li>)}</ul>}
                  <OnOff name={t("te.level.for_him", { name: s.name.split(" ")[0] })} on={s.state !== "off"} set={(on) => void turn(s, on)} />
                </Fold>
              ))}
            </Lines>
          </OneFold>
          {!all && page.students.length > 6 && <div><Btn icon="down" onClick={() => setAll(true)}>{t("te.show_all", { n: page.students.length })}</Btn></div>}
        </>
      )}
    </Sheet>
  );
}
