import { useId, useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Offered } from "../../kit/offers";
import type { Me } from "../../kit/pages";
import { go } from "../../kit/router";
import { Badge, Btn, Cards, Fold, Line, Lines, Need, None, Note, OneFold, Page, Sheet, Tag } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { Answered } from "./Answer";
import { Blocks, Subject, useDay, waits, type Quiz } from "./parts";
import { Art } from "./pictures";
import type { OwnQuiz, Paper } from "./paper";

/** Canvas "StQuiz": what can be answered now, large; what the teacher reads and what is done, one line each. */
export function Quizzes({ me }: { me: Me }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<OwnQuiz[]>("/learning/quizzes");
  const [open, setOpen] = useState<"" | "read" | "done">(""), [all, setAll] = useState(false);
  if (!data) return <Page title={t("st.quizzes.title")}>{error ? <Wrong error={error} again={again} /> : <Busy />}</Page>;
  const inClass = data.filter((q) => q.place === "class" && q.state === "open"), now = [...inClass, ...data.filter(waits)], read = data.filter((q) => q.sent && !q.released_at), done = data.filter((q) => q.released_at && q.points !== null);
  return (
    <Page title={t("st.quizzes.title")}>
      {now.length ? (
        <Cards n={now.length < 3 ? 2 : 3} grow gap={20}>
          {now.slice(0, all ? undefined : 3).map((q, i) => <QuizCard key={q.id} quiz={q} main={!i} />)}
          {now.length === 1 && done[0] && <DoneCard quiz={done[0]} />}
        </Cards>
      ) : <div className="st-room"><None icon="ok" title={t("st.quizzes.none")}>{t("st.quizzes.none_more")}</None></div>}
      {now.length > 3 && !all && <Btn kind="ghost" onClick={() => setAll(true)}>{t("st.all")}</Btn>}
      {(read.length > 0 || done.length > 0) && (
        <Cards n={read.length && done.length ? 2 : 1} gap={14}>
          {read.length > 0 && <Need icon="pen" kind="info" text={t("st.quizzes.read", { n: read.length })} act={t("st.look.open")} onClick={() => setOpen("read")} />}
          {done.length > 0 && <Need icon="ok" kind="good" text={t("st.quizzes.done", { n: done.length })} act={t("st.look.open")} onClick={() => setOpen("done")} />}
        </Cards>
      )}
      <Offered name="box.Ahead" me={me} />
      {open === "read" && (
        <Sheet title={t("st.reads.title")} sub={t("st.reads.sub")} width={560} foot={<Btn onClick={() => setOpen("")}>{t("kit.close")}</Btn>} onClose={() => setOpen("")}>
          {read.length === 1 ? <><h3 className="st-h3" dir="auto">{read[0].title}</h3><Own quiz={read[0]} /></> : <OneFold><Lines>{read.map((q) => <Fold key={q.id} icon="pen" label={subjectName(t, q.subject)} value={q.title}><Own quiz={q} /></Fold>)}</Lines></OneFold>}
        </Sheet>
      )}
      {open === "done" && (
        <Sheet title={t("st.done.title")} sub={t("st.done.sub")} width={560} foot={<Btn onClick={() => setOpen("")}>{t("kit.close")}</Btn>} onClose={() => setOpen("")}>
          <Lines>{done.map((q) => <Line key={q.id} lead={<Badge icon="ok" kind="good" size={42} />} name={q.title} sub={subjectName(t, q.subject)} right={<b className="st-of">{t("st.of", { a: q.points!, b: q.marks })}</b>} href={`/st/quizzes/${q.id}`} />)}</Lines>
        </Sheet>
      )}
    </Page>
  );
}

function QuizCard({ quiz: q, main }: { quiz: OwnQuiz; main: boolean }) {
  const { t, language } = useTexts(), why = q.why[0], id = useId();
  const day = useDay();
  const started = useCall<Paper>(q.started ? `/learning/quizzes/${q.id}/play` : ""), [wrong, setWrong] = useState<Refused>();
  const n = started.data ? Object.keys(started.data.answers).length : 0, today = new Date().toLocaleDateString("sv");
  const until = q.due_at ? `, ${t("st.until", { when: day(q.due_at, today) })}` : "", there = `/st/quizzes/${q.id}`;
  // with a time limit the page says so first; without one it begins at once
  const begin = () => (q.started || q.place === "class" || q.minutes ? go(there) : void call("POST", `/learning/quizzes/${q.id}/start`).then(() => go(there), (no: Refused) => (no.status === 0 ? go(there) : setWrong(no)))); // without a line the first answer starts it in the school (module 19)
  return (
    <section className="sf-card sf-card--none st-quiz" aria-label={q.title}>
      <Art subject={q.subject} />
      <div className="st-quiz__in">
        <div>
          <Subject name={q.subject} />
          <h2 dir="auto" id={id}>{q.title}</h2>
          <p className="sf-quiet">{q.place === "class" ? t("st.quizzes.in_class") : n ? t("st.quizzes.so_far", { a: n, b: q.questions }) : t("st.quizzes.questions", { n: q.questions })}{until}</p>
          {why && <p className="sf-quiet">{t("st.level.why", { topic: why.names[language] || why.names.en, n: why.right, of: why.of })}</p>}
          {q.reminded_at && !q.sent && <Tag kind="warn" icon="bell">{t("st.level.reminded")}</Tag>}
        </div>
        {q.place === "home" && <Blocks n={q.questions} done={n} now={n} label={t("st.quizzes.so_far", { a: n, b: q.questions })} />}
        <Wrong error={wrong} />
        <Btn kind={main ? "primary" : "soft"} round large wide id={`${id}do`} aria-labelledby={`${id}do ${id}`} onClick={begin}>{t(n >= q.questions ? "st.play.hand_in" : q.started ? "st.go_on" : "st.start")}</Btn>
      </div>
    </section>
  );
}

/** Beside a single open quiz: the newest one that came back. */
function DoneCard({ quiz: q }: { quiz: Quiz }) {
  const { t } = useTexts();
  return (
    <section className="sf-card sf-card--none st-quiz" aria-label={q.title}>
      <span className="st-art st-art--done"><Badge icon="ok" kind="good" size={104} /></span>
      <div className="st-quiz__in">
        <div><Subject name={q.subject} /><h2 dir="auto">{q.title}</h2><p className="sf-quiet">{t("st.quizzes.back")}</p></div>
        <Btn kind="soft" round large wide href={`/st/quizzes/${q.id}`}>{t("st.quizzes.see")}</Btn>
      </div>
    </section>
  );
}

/** What the student has answered. It is handed in, so nothing can be added any more. */
function Own({ quiz }: { quiz: Quiz }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<Paper>(`/learning/quizzes/${quiz.id}/play`);
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  const answered = data.items.filter((i) => data.answers[i.id]);
  if (!answered.length) return <Note kind="info" title={t("st.reads.none")} />;
  return <ul className="st-own">{answered.map((i) => <li key={i.id}><small dir="auto">{i.text}</small><Answered item={i} given={data.answers[i.id].given} /></li>)}</ul>;
}
