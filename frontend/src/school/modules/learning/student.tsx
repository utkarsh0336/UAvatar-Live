import { useCallback, useEffect, useRef, useState } from "react";
import { call, Refused, useCall } from "../../kit/api";
import { link } from "../../kit/router";
import { nextTab } from "../../kit/parts";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Empty, Extra, Notice, PageHead, Pill, Progress, Wrong, tell } from "../../kit/ui";
import { Answered, named, number, Question, ready, Said, type Given, type Item, type Marked, type Way } from "./parts";
import type { QuizRow } from "./teacher";
import { MarkPill } from "./teacher";

/** The pages of a student: my quizzes, answering one, and the marks once the teacher has given them. */
interface Mine {
  quiz: QuizRow;
  items: Item[];
  answers: Record<string, { given: Given; way: Way }>;
  until: string | null;
  started_at: string | null;
  more_time: number | null; // null: no time limit for this student (module 8)
  now: string;
}
interface Result {
  quiz: QuizRow;
  items: Item[];
  answers: Record<string, { given: Given; way: string }>;
  marks: Record<string, Marked>;
  points: number;
  out_of: number;
}
interface Outgoing {
  id: string;
  question_id: string;
  way: Way;
  given: Given;
  made_after?: number; // seconds since the start the service gave, when the student saved it
  language?: string;
}
/** An answer that the service did not take: it stays on this device and the page says so, never dropped without a word. */
interface Refusal {
  id: string;
  question_id: string;
  code: string;
  say: string;
}

export function MyQuizzes() {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<QuizRow[]>("/learning/quizzes");
  return (
    <>
      <PageHead title={t("learning.mine.title")} text={t("learning.mine.about")} />
      {data?.some((q) => q.practice) && <Notice title={t("learning.practice")} />}
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && !data.length && <Empty title={t("learning.mine.none")} />}
      <div className="ln-cards">
        {data?.map((q) => {
          const marks = q.released_at && q.points !== null;
          return (
            <article key={q.id} className="ks-card ln-quiz">
              <div className="ln-item__top">
                <Pill kind={q.state === "open" ? "good" : "info"}>{t(q.state === "open" ? (q.place === "class" ? "learning.mine.now_class" : "learning.mine.open") : "learning.state.closed")}</Pill>
                {q.sent && <Pill kind="good">{t("learning.mine.sent")}</Pill>}
              </div>
              <h2><Said text={q.title} lang={q.language} /></h2>
              <p className="ln-muted">
                {t("learning.questions_n", { n: q.questions })}
                {q.minutes ? ` · ${q.more_time === null ? t("learning.no_clock") : t("learning.minutes_n", { n: Math.round(q.minutes * q.more_time) })}` : ""}
                {q.due_at ? ` · ${t("learning.due", { date: date(q.due_at) })}` : ""}
              </p>
              {marks ? <p className="ln-score">{t("learning.n_of", { n: q.points!, of: q.marks })}</p> : q.state === "closed" || q.sent ? <p className="ln-muted">{t("learning.mine.wait_marks")}</p> : null}
              <div className="ks-row">
                {marks && <a className="uav-btn uav-btn--primary" href={link(`/learning/result/${q.id}`)}>{t("learning.mine.see_marks")}</a>}
                {q.state === "open" && !q.sent && <a className="uav-btn uav-btn--primary" href={link(`/learning/play/${q.id}`)}>{t(q.started ? "learning.mine.go_on" : "learning.mine.start")}</a>}
              </div>
            </article>
          );
        })}
      </div>
    </>
  );
}

const KEPT = (quiz: string) => `uav-learning-${quiz}`;
/** What this device keeps of a quiz until the service has it: the answers being written, and the ones not yet sent. A reload loses nothing. */
function kept(quiz: string): { drafts: Record<string, { given: Given; way: Way }>; outbox: Outgoing[]; refused: Refusal[]; late: string[] } {
  try {
    return { drafts: {}, outbox: [], refused: [], late: [], ...JSON.parse(localStorage.getItem(KEPT(quiz)) ?? "{}") };
  } catch {
    return { drafts: {}, outbox: [], refused: [], late: [] };
  }
}
function keep(quiz: string, value: ReturnType<typeof kept>) {
  try {
    localStorage.setItem(KEPT(quiz), JSON.stringify(value));
  } catch {
    // a browser that keeps nothing: the answers go at once or are typed again
  }
}

export function Play({ params }: { params: Record<string, string> }) {
  const { t, language } = useTexts();
  const { data, error, again } = useCall<Mine>(`/learning/quizzes/${params.id}/play`);
  const [at, setAt] = useState(0);
  const [drafts, setDrafts] = useState(() => kept(params.id).drafts);
  const [waiting, setWaiting] = useState(() => kept(params.id).outbox);
  const [refused, setRefused] = useState(() => kept(params.id).refused);
  const [late, setLate] = useState(() => kept(params.id).late);
  const [wrong, setWrong] = useState<Refused>();
  const [handing, setHanding] = useState(false);
  const [tick, setTick] = useState(Date.now());
  const offset = useRef(0);
  const q = data?.quiz;
  useEffect(() => void (data && (offset.current = new Date(data.now).getTime() - Date.now())), [data]);
  useEffect(() => keep(params.id, { drafts, outbox: waiting, refused, late }), [params.id, drafts, waiting, refused, late]);
  // in class the teacher shows the next question: the page looks every three seconds
  useEffect(() => {
    if (q?.place !== "class" || q.state !== "open") return;
    const i = setInterval(again, 3000);
    return () => clearInterval(i);
  }, [q?.place, q?.state, again]);
  useEffect(() => {
    const i = setInterval(() => setTick(Date.now()), 1000);
    return () => clearInterval(i);
  }, []);
  // more time chosen while the quiz runs (module 8): the service has it now, so the clock is asked for again
  useEffect(() => {
    window.addEventListener("uav-access-saved", again);
    return () => window.removeEventListener("uav-access-saved", again);
  }, [again]);
  // the newest question that the teacher showed comes into view by itself
  const shown = data?.items.length ?? 0;
  useEffect(() => void (q?.place === "class" && shown && setAt(shown - 1)), [q?.place, shown]);

  const flush = useCallback(async (list: Outgoing[]) => {
    for (const one of list) {
      try {
        const saved = await call<{ late: boolean }>("POST", `/learning/quizzes/${params.id}/answers`, one);
        setWaiting((w) => w.filter((x) => x.id !== one.id));
        if (saved?.late) setLate((l) => (l.includes(one.id) ? l : [...l, one.id]));
      } catch (e) {
        const r = e as Refused;
        if (r.status === 0) return; // no line: it stays on this device and goes later
        // refused: it stays on this device, and the page says which and why, so that the student can show it to the teacher
        setWaiting((w) => w.filter((x) => x.id !== one.id));
        setRefused((l) => [...l.filter((x) => x.id !== one.id), { id: one.id, question_id: one.question_id, code: r.problem.code ?? "", say: r.problem.say ?? "" }]);
      }
    }
    again();
  }, [params.id, again]);
  useEffect(() => {
    if (waiting.length) void flush(waiting);
    const back = () => void flush(kept(params.id).outbox);
    window.addEventListener("online", back);
    return () => window.removeEventListener("online", back);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (!data || !q) return error ? <><PageHead title={t("learning.play.title")} /><Wrong error={error} again={again} /></> : <Busy />;
  const left = data.until ? new Date(data.until).getTime() - (tick + offset.current) : null;
  const over = left !== null && left <= 0;
  // never more minutes than he has: the clocks of the device and the service differ by a second, and "11 minutes left" of ten would be wrong
  const whole = data.until && data.started_at ? Math.round((new Date(data.until).getTime() - new Date(data.started_at).getTime()) / 60000) : Infinity;
  const begin = () => call<Mine>("POST", `/learning/quizzes/${q.id}/start`).then(again, setWrong);
  const handIn = () => call<Mine>("POST", `/learning/quizzes/${q.id}/send`).then(() => (setHanding(false), tell(t("learning.play.handed_in")), again()), setWrong);

  if (q.place === "home" && !q.started && q.state === "open") {
    return (
      <>
        <PageHead title={q.title} text={q.class_name} />
        {q.practice && <Notice title={t("learning.practice")} />}
        <Card title={t("learning.play.before")}>
          <ul className="ln-facts-list">
            <li>{t("learning.questions_n", { n: q.questions })}</li>
            {q.minutes && (data.more_time === null ? <li>{t("learning.play.no_limit")}</li> : <li>{t("learning.play.time", { n: Math.round(q.minutes * data.more_time) })}{data.more_time > 1 && ` ${t("learning.play.more_time")}`}</li>)}
            <li>{t("learning.play.no_marks_yet")}</li>
          </ul>
          <Wrong error={wrong} />
          <div className="ks-row"><Button kind="primary" icon="play" onClick={() => void begin()}>{t("learning.mine.start")}</Button></div>
        </Card>
      </>
    );
  }
  const item = data.items[Math.min(at, data.items.length - 1)];
  const sent = (id: string) => !!data.answers[id] || waiting.some((w) => w.question_id === id);
  const done = data.items.filter((i) => sent(i.id)).length;
  const closed = q.state !== "open" || q.sent || over;
  const draft = item ? (data.answers[item.id] ?? drafts[item.id] ?? { given: {}, way: "text" as Way }) : null;
  const save = () => {
    if (!item || !draft) return;
    const since = data.started_at ? (Date.now() + offset.current - new Date(data.started_at).getTime()) / 1000 : undefined;
    const one: Outgoing = { id: crypto.randomUUID(), question_id: item.id, way: draft.way, given: draft.given, language, made_after: since !== undefined ? Math.max(0, Math.round(since * 10) / 10) : undefined };
    setWaiting((w) => [...w, one]);
    void flush([one]).then(() => {
      tell(t("learning.play.saved"));
      const next = data.items.findIndex((i, n) => n > at && !sent(i.id));
      if (next >= 0) setAt(next);
    });
  };
  return (
    <>
      <PageHead title={q.title} text={`${q.class_name} · ${t(`learning.place.${q.place}`)}`}>
        {!closed && q.place === "home" && <Button kind={done === q.questions ? "primary" : "secondary"} icon="check" onClick={() => setHanding(true)}>{t("learning.play.hand_in")}</Button>}
      </PageHead>
      {q.practice && <Notice title={t("learning.practice")} />}
      <div className="ln-play">
        <Progress label={t("learning.play.answered", { n: done, of: q.questions })} value={done} max={q.questions} />
        {left !== null && !closed && <p className={`ln-time ${left < 120000 ? "ln-time--short" : ""}`} role="timer" aria-live={left < 120000 ? "polite" : "off"}>{t("learning.play.left", { n: Math.max(1, Math.min(whole, Math.ceil(left / 60000))) })}</p>}
        {q.minutes && left === null && !closed && q.place === "home" && <p className="ln-time">{t("learning.no_clock")}</p>}
        {over && <Notice kind="warning" title={t("learning.play.over")} />}
        {q.sent && <Notice kind="good" title={t("learning.play.handed_in")}><p>{t("learning.play.no_marks_yet")}</p><a className="uav-btn uav-btn--secondary" href={link("/learning/mine")}>{t("learning.play.back")}</a></Notice>}
        {q.state === "closed" && !q.sent && <Notice kind="info" title={t("learning.play.closed")} />}
        {waiting.length > 0 && <Notice kind="warning" title={t("learning.play.on_device", { n: waiting.length })} />}
        {late.length > 0 && <Notice kind="info" title={t("learning.play.late", { n: late.length })} />}
        {refused.length > 0 && (
          <Notice kind="warning" title={t("learning.play.refused", { n: refused.length })}>
            <ul>{refused.map((r) => <li key={r.id}>{t("learning.play.n", { n: data.items.find((i) => i.id === r.question_id)?.n ?? 0 })}: {t(`problem.${r.code}`) === `problem.${r.code}` ? r.say : t(`problem.${r.code}`)}</li>)}</ul>
          </Notice>
        )}
        {q.place === "class" && q.state === "open" && <Notice kind="info" title={t("learning.play.in_class")} />}
        <Extra title={t("learning.play.questions")}>
        {/* one stop for the Tab key: the arrows go from question to question (in the direction of the eye), Home and End to the first and last */}
        <nav className="ln-dots" aria-label={t("learning.play.questions")} onKeyDown={(e) => {
          const next = nextTab(at, e.key, data.items.length, getComputedStyle(e.currentTarget).direction === "rtl");
          if (next === undefined) return;
          e.preventDefault();
          setAt(next);
          (e.currentTarget.querySelectorAll("button")[next] as HTMLButtonElement | undefined)?.focus();
        }}>
          {data.items.map((i, n) => (
            <button key={i.id} type="button" tabIndex={n === at ? 0 : -1} className={`ln-dot ${sent(i.id) ? "ln-dot--done" : ""}`} aria-current={n === at ? "step" : undefined} aria-label={`${t("learning.play.n", { n: i.n })}${sent(i.id) ? `, ${t("learning.play.is_saved")}` : ""}`} onClick={() => setAt(n)}>
              {number(i.n, language)}
            </button>
          ))}
        </nav>
        </Extra>
        {item && draft && (
          <Card>
            <Question item={item} of={q.questions} lang={q.language} given={draft.given} way={draft.way} locked={sent(item.id) || closed}
              onGiven={(g) => setDrafts((d) => ({ ...d, [item.id]: { way: d[item.id]?.way ?? "text", given: g } }))}
              onWay={(w) => setDrafts((d) => ({ ...d, [item.id]: { given: d[item.id]?.given ?? {}, way: w } }))} />
            <Wrong error={wrong} />
            <div className="ks-row ln-steps">
              {at > 0 && <Button onClick={() => setAt(at - 1)}>{t("learning.play.previous")}</Button>}
              {!sent(item.id) && !closed && <Button kind="primary" icon="check" disabled={!ready(item.kind, draft.given, item)} onClick={save}>{t("learning.play.save")}</Button>}
              {sent(item.id) && <Pill kind="good">{t("learning.play.is_saved")}</Pill>}
              {at < data.items.length - 1 && <Button onClick={() => setAt(at + 1)}>{t("learning.play.next")}</Button>}
            </div>
          </Card>
        )}
        {!item && <Empty title={t("learning.play.wait_teacher")} />}
        <p className="ln-muted">{t("learning.play.marks_later")}</p>
      </div>
      <Dialog open={handing} title={t("learning.play.hand_in")} onClose={() => setHanding(false)}>
        <p>{done < q.questions ? t("learning.play.not_all", { n: q.questions - done }) : t("learning.play.all")}</p>
        <div className="ks-row">
          <Button kind="primary" onClick={() => void handIn()} data-first>{t("learning.play.hand_in")}</Button>
          <Button onClick={() => setHanding(false)}>{t("kit.cancel")}</Button>
        </div>
      </Dialog>
    </>
  );
}

export function ResultPage({ params }: { params: Record<string, string> }) {
  const { t, language } = useTexts();
  const { data, error, again } = useCall<Result>(`/learning/quizzes/${params.id}/result`);
  if (!data) return error ? <><PageHead title={t("learning.result.title")} /><Wrong error={error} again={again} /></> : <Busy />;
  const q = data.quiz;
  return (
    <>
      <PageHead title={q.title} text={t("learning.result.title")} />
      {q.practice && <Notice title={t("learning.practice")} />}
      <div className="ln-total">
        <span className="ln-score">{t("learning.n_of", { n: data.points, of: data.out_of })}</span>
        <span className="ln-muted">{t("learning.result.by_teacher")}</span>
      </div>
      <ol className="ln-list">
        {data.items.map((i) => {
          const given = data.answers[i.id], m = data.marks[i.id];
          return (
            <li key={i.id} className="ln-item">
              <div className="ln-item__top">
                <b className="ln-q__n">{t("learning.play.n", { n: i.n })}</b>
                <span className="ln-muted">{named(i.topic, language)}</span>
                {m ? <><Pill kind={m.correct ? "good" : m.points > 0 ? "warning" : "info"}>{t("learning.n_of", { n: m.points, of: m.out_of })}</Pill><MarkPill m={m} /></> : <Pill>{t("learning.result.none")}</Pill>}
              </div>
              <Said as="p" text={i.text} lang={q.language} />
              {given && <div className="ln-answer"><span className="ln-muted">{t("learning.result.yours")}</span> <Answered item={i} given={given.given} found={m?.why.found} lang={q.language} /></div>}
              {m?.note && <p dir="auto">{t("learning.result.note")}: {m.note}</p>}
            </li>
          );
        })}
      </ol>
    </>
  );
}
