import { useCallback, useEffect, useRef, useState } from "react";
import { call, Refused, useCall } from "../../kit/api";
import { MINE } from "../../kit/leave";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { nextTab } from "../../kit/parts";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Empty, Extra, Notice, PageHead, Pill, Progress, Wrong, tell } from "../../kit/ui";
import { keep, mine, onKept } from "../box/offers";
import { Answered, named, number, Question, ready, Said, type Given, type Item, type Marked, type Way } from "./parts";
import type { QuizRow } from "./teacher";
import { MarkPill } from "./teacher";

/** The pages of a student: my quizzes, answering one, and the marks once the teacher has given them. */
interface Mine {
  quiz: QuizRow;
  items: Item[];
  answers: Record<string, { given: Given; way: Way; late?: boolean }>;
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

type Drafts = Record<string, { given: Given; way: Way }>;
/** What is being written on this device, for this student only: two students at one PC never see each other's words. What is saved goes into the box of module 9. */
const DRAFTS = (uid: string, quiz: string) => `uav-learning-${uid}-${quiz}`;
function draftsOf(uid: string, quiz: string): Drafts {
  try {
    return JSON.parse(localStorage.getItem(DRAFTS(uid, quiz)) ?? "{}");
  } catch {
    return {};
  }
}

/** The questions as this tab last had them from the service: a reload without a line still shows them. They go when the student signs out. */
function remembered(uid: string, quiz: string): { uid: string; said: Mine; offset: number } | undefined {
  try {
    const had = JSON.parse(sessionStorage.getItem(`${MINE}quiz-${quiz}`) ?? "null");
    return had?.uid === uid ? had : undefined;
  } catch {
    return undefined;
  }
}

export function Play({ params, me }: { params: Record<string, string>; me: Me }) {
  const { t, language } = useTexts();
  const { data: said, error, again } = useCall<Mine>(`/learning/quizzes/${params.id}/play`);
  const [had] = useState(() => remembered(me.uid, params.id));
  const data = said ?? (error?.status === 0 || (error?.status ?? 0) >= 500 ? had?.said : undefined);
  const [at, setAt] = useState(0);
  const [drafts, setDrafts] = useState(() => draftsOf(me.uid, params.id));
  const [waiting, setWaiting] = useState<string[]>([]); // the questions whose answers still wait on this device
  const [refused, setRefused] = useState<Refusal[]>([]);
  const [given, setGiven] = useState<string[]>([]); // answered on this page: also in the moment between this device and the list of the service
  const [wrong, setWrong] = useState<Refused>();
  const [handing, setHanding] = useState(false);
  const [tick, setTick] = useState(Date.now());
  const offset = useRef(had?.offset ?? 0);
  const q = data?.quiz;
  useEffect(() => {
    if (!said) return;
    offset.current = new Date(said.now).getTime() - Date.now();
    try {
      sessionStorage.setItem(`${MINE}quiz-${params.id}`, JSON.stringify({ uid: me.uid, said, offset: offset.current }));
    } catch {
      // then a reload without a line shows no questions; what was answered is kept all the same
    }
  }, [said, me.uid, params.id]);
  // without a line at the first asking: it is asked again, also when the line is back
  useEffect(() => {
    if (!error || (error.status !== 0 && error.status < 500)) return;
    const i = setTimeout(again, 5000);
    return () => clearTimeout(i);
  }, [error, again]);
  // what the school has is no draft any more: it goes from the device, and all of it when the quiz is over (module 9: other students use this PC)
  useEffect(() => {
    const open = Object.fromEntries(Object.entries(drafts).filter(([id]) => !said?.answers[id])), over = said && (said.quiz.sent || said.quiz.state === "closed");
    try {
      if (over || !Object.keys(open).length) localStorage.removeItem(DRAFTS(me.uid, params.id));
      else localStorage.setItem(DRAFTS(me.uid, params.id), JSON.stringify(open));
    } catch {
      // a browser that keeps nothing: what is only being written is typed again after a reload
    }
  }, [me.uid, params.id, drafts, said]);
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

  // Module 9 keeps every answer on this device until the service has it, with the id made here, and sends it to the call of this module, also from another page.
  const path = `/learning/quizzes/${params.id}/answers`;
  const look = useCallback(async () => {
    const here = (await mine(me.uid, "learning")).filter((k) => k.call === path);
    setWaiting(here.filter((k) => !k.refused).map((k) => k.question));
    setRefused(here.filter((k) => k.refused).map((k) => ({ id: k.id, question_id: k.question, code: k.refused!, say: k.say ?? "" })));
  }, [me.uid, path]);
  useEffect(() => {
    void look();
    return onKept(() => void look());
  }, [look]);
  // something of this quiz has left the device: the service says what it has
  const before = useRef(0);
  useEffect(() => {
    if (waiting.length < before.current) again();
    before.current = waiting.length;
  }, [waiting.length, again]);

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
  const sent = (id: string) => !!data.answers[id] || waiting.includes(id) || (given.includes(id) && !refused.some((r) => r.question_id === id));
  const late = Object.values(data.answers).filter((a) => a.late).length;
  const done = data.items.filter((i) => sent(i.id)).length;
  const closed = q.state !== "open" || q.sent || over;
  const draft = item ? (data.answers[item.id] ?? drafts[item.id] ?? { given: {}, way: "text" as Way }) : null;
  const save = async () => {
    if (!item || !draft) return;
    const since = data.started_at ? (Date.now() + offset.current - new Date(data.started_at).getTime()) / 1000 : undefined;
    await keep(me, {
      to: "learning", call: path, question: item.id,
      answer: { question_id: item.id, way: draft.way, given: draft.given, language, ...(since !== undefined && { made_after: Math.max(0, Math.round(since * 10) / 10) }) },
    });
    setGiven((g) => [...g, item.id]);
    await look();
    tell(t("learning.play.saved"));
    const next = data.items.findIndex((i, n) => n > at && i.id !== item.id && !sent(i.id));
    if (next >= 0) setAt(next);
  };
  return (
    <>
      <PageHead title={q.title} text={`${q.class_name} · ${t(`learning.place.${q.place}`)}`}>
        {!closed && q.place === "home" && <Button kind={done === q.questions ? "primary" : "secondary"} icon="check" disabled={waiting.length > 0} title={waiting.length ? t("learning.play.on_device", { n: waiting.length }) : undefined} onClick={() => setHanding(true)}>{t("learning.play.hand_in")}</Button>}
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
        {late > 0 && <Notice kind="info" title={t("learning.play.late", { n: late })} />}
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
              {!sent(item.id) && !closed && <Button kind="primary" icon="check" disabled={!ready(item.kind, draft.given, item)} onClick={() => void save()}>{t("learning.play.save")}</Button>}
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
