import { useState } from "react";
import { useCall } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import type { Me } from "../../kit/pages";
import { Badge, Btn, Cards, Ic, Line, Lines, Link, None, Note, Page, Sheet, Tile } from "../../kit/simple";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { Subject, waits, type Quiz } from "./parts";

interface Topic {
  code: string;
  name: string;
  share: number | null;
  word: "sure" | "on_the_way" | "more_practice" | "too_few";
}
interface Own {
  rules: { too_few: number };
  subjects: { id: string; name: string; answers: number; share: number | null; topics: Topic[] }[];
  lessons: { id: string; day: string; subject: string; share: number | null }[];
}
/** The learning plan as the teacher approved it (school/modules/reports/plan.py): steps with their numbers then and now. */
interface MyPlan {
  subject: string;
  teacher: string;
  look_at: string;
  steps: { kind: "practise" | "revise" | "catch_up" | "go_on" | "own"; name: string; text: string; now_right: number; now_of: number }[];
}
type Named = Topic & { subject: string };

/** What has been reached in a subject, in one word. Never a mark of a person, never beside another student. */
function reached(share: number | null, answers: number, few: number): { word: string; icon: IcName; good: boolean } {
  if (share === null || answers < few) return { word: "begun", icon: "play", good: false };
  return share >= 0.8 ? { word: "very_good", icon: "star", good: true } : share >= 0.6 ? { word: "good", icon: "ok", good: true } : { word: "growing", icon: "up", good: false };
}
const wellOf = (topics: Named[]) => topics.filter((x) => x.word === "sure").sort((a, b) => (b.share ?? 0) - (a.share ?? 0));
const nextOf = (topics: Named[]) => [...topics.filter((x) => x.word === "more_practice"), ...topics.filter((x) => x.word === "on_the_way")];

/** Canvas "StProgress": what goes well, what to practise next, and each subject in one word. */
export function MyProgress({ me }: { me: Me }) {
  const { t, language } = useTexts();
  const who = useCall<{ students: { id: string; uid: string }[] }>("/reports/mine"), own = who.data?.students.find((s) => s.uid === me.uid);
  const { data, error, again } = useCall<Own>(own ? `/reports/student/${own.id}?language=${language}` : ""), quizzes = useCall<Quiz[]>("/learning/quizzes"), plans = useCall<{ plans: MyPlan[] }>(own ? `/reports/student/${own.id}/plan?language=${language}` : "").data?.plans ?? [], [plan, setPlan] = useState(false);
  const [seen, setSeen] = useState("");
  const page = (inside: React.ReactNode) => <Page title={t("st.progress.title")}>{inside}</Page>;
  if (who.error && !who.data) return page(<Wrong error={who.error} again={who.again} />);
  if (who.data && !own) return page(<div className="st-room"><None icon="chart" title={t("st.progress.none")}>{t("st.progress.none_more")}</None></div>);
  if (!data) return page(error ? <Wrong error={error} again={again} /> : <Busy />);
  const topics = data.subjects.flatMap((s) => s.topics.map((x) => ({ ...x, subject: s.name }))), well = wellOf(topics).slice(0, 3), next = nextOf(topics).slice(0, 3), open = (quizzes.data ?? []).some(waits);
  if (!data.subjects.length) return page(<div className="st-room"><None icon="chart" title={t("st.progress.none")}>{t("st.progress.none_more")}</None></div>);
  const list = (all: Named[], icon: IcName, kind: "good" | "acc") => <ul className="st-goes">{all.map((x) => <li key={x.code}><Badge icon={icon} kind={kind} size={48} /><b dir="auto">{x.name}</b></li>)}</ul>;
  const one = data.subjects.find((s) => s.id === seen);
  return page(
    <>
      <Cards n={2} grow gap={20}>
        <section className="sf-card st-pane"><h2>{t("st.progress.well")}</h2>{well.length ? list(well, "ok", "good") : <p className="sf-quiet">{t("st.progress.well_none")}</p>}</section>
        <section className="sf-card st-pane">
          <h2>{t("st.progress.next")}</h2>
          {plans.length > 0 && <Link onClick={() => setPlan(true)}>{t("st.level.plan")}</Link>}
          {next.length ? list(next, "target", "acc") : <p className="sf-quiet">{t("st.progress.next_none")}</p>}
          <Btn kind="primary" round large wide href={open ? "/st/quizzes" : "/st/things"}>{t(open ? "st.progress.practise" : "st.progress.read")}</Btn>
        </section>
      </Cards>
      <Cards n={Math.min(4, data.subjects.length)} phone={2} gap={14}>
        {data.subjects.map((s) => {
          const { word, icon, good } = reached(s.share, s.answers, data.rules.too_few);
          return (
            <Tile key={s.id} className="st-sub" onClick={() => setSeen(s.id)}>
              <Subject name={s.name} />
              <span className="st-bar" aria-hidden="true">{word !== "begun" && <span style={{ width: `${Math.round((s.share ?? 0) * 100)}%` }} />}</span>
              <span className="st-word" data-good={good || undefined}><Ic name={icon} size={18} weight={2.3} />{t(`st.word.${word}`)}</span>
            </Tile>
          );
        })}
      </Cards>
      {one && <OneSubject subject={one} lessons={data.lessons} onClose={() => setSeen("")} />}
      {plan && <PlanSheet plans={plans} onClose={() => setPlan(false)} />}
    </>,
  );
}

/** What the teacher and the student have agreed on, step by step. */
function PlanSheet({ plans, onClose }: { plans: MyPlan[]; onClose: () => void }) {
  const { t, date } = useTexts();
  return (
    <Sheet title={t("st.level.plan")} sub={plans[0].teacher && t("st.level.plan_sub", { teacher: plans[0].teacher })} width={560} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>} onClose={onClose}>
      {plans.map((p) => (
        <section key={p.subject} className="st-choice">
          <Subject name={p.subject} />
          <Lines>{p.steps.map((s, i) => <Line key={i} lead={<Badge icon={s.kind === "catch_up" ? "book" : s.kind === "go_on" ? "up" : "target"} size={42} />} name={s.kind === "own" ? s.text : t(`st.level.step.${s.kind}`, { topic: s.name })} sub={[s.kind !== "own" && s.text, s.now_of > 0 && t("st.level.right_of", { n: s.now_right, of: s.now_of })].filter(Boolean).join(". ")} />)}</Lines>
          <p className="sf-quiet">{t("st.level.plan_until", { date: date(`${p.look_at}T12:00:00`, { day: "numeric", month: "long" }) })}</p>
        </section>
      ))}
    </Sheet>
  );
}

/** Canvas "StProgressOne". */
function OneSubject({ subject: s, lessons, onClose }: { subject: Own["subjects"][number]; lessons: Own["lessons"]; onClose: () => void }) {
  const { t, date, language } = useTexts();
  const topics = s.topics.map((x) => ({ ...x, subject: s.name })), well = wellOf(topics)[0], next = nextOf(topics)[0];
  const said = useCall<{ approved: { text: string; source: string[] } | null }>(next ? `/reports/explanation?topic=${next.code}&language=${language}` : "").data?.approved; // read and approved by the teacher
  const points = lessons.filter((l) => l.subject === s.name && l.share !== null).map((l) => ({ day: l.day, share: l.share! })).reverse().slice(-12);
  return (
    <Sheet title={subjectName(t, s.name)} sub={t("st.progress.who")} width={560} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>} onClose={onClose}>
      {well && <Note kind="good" title={well.name}>{t("st.progress.this_well")}</Note>}
      {points.length > 1 && <div className="st-choice"><small>{t("st.progress.right")}</small><Curve points={points} label={t("st.progress.right")} say={(p) => `${date(p.day, { day: "numeric", month: "long" })}: ${Math.round(p.share * 100)} %`} /></div>}
      {next && <Note kind="acc" icon="target" title={next.name}>{t("st.progress.this_next")}</Note>}
      {said && <Note kind="info" icon="book" title={t("st.level.another")}><span dir="auto">{said.text}{said.source[0] && ` (${said.source[0]})`}</span></Note>}
      {!well && !next && points.length < 2 && <Note kind="info" title={t("st.progress.short")} />}
    </Sheet>
  );
}

/** The share of right answers from lesson to lesson. Time runs from left to right in every language, as on the other charts of the platform. */
function Curve({ points, label, say }: { points: { day: string; share: number }[]; label: string; say: (p: { day: string; share: number }) => string }) {
  const { date } = useTexts();
  const x = (i: number) => 52 + (i * 446) / (points.length - 1), y = (share: number) => 14 + (1 - share) * 160, line = points.map((p, i) => `${x(i)} ${y(p.share)}`).join("L"), last = points.length - 1;
  return (
    <svg className="st-curve" viewBox="0 0 510 208" role="img" aria-label={`${label}. ${points.map(say).join(comma())}`}>
      {[0, 0.5, 1].map((v) => <g key={v}><path d={`M52 ${y(v)}H498`} className="st-curve__grid" /><text x="44" y={y(v) + 5} textAnchor="end">{v * 100} %</text></g>)}
      <path d={`M${line}L${x(last)} ${y(0)}L${x(0)} ${y(0)}Z`} className="st-curve__area" />
      <path d={`M${line}`} className="st-curve__line" />
      <circle cx={x(last)} cy={y(points[last].share)} r="5" className="st-curve__dot" />
      <text x={x(0)} y="202">{date(points[0].day, { day: "numeric", month: "short" })}</text>
      <text x={x(last)} y="202" textAnchor="end">{date(points[last].day, { day: "numeric", month: "short" })}</text>
    </svg>
  );
}
