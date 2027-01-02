import { useState, type ReactNode } from "react";
import { call, Refused, standIn, useCall } from "../../kit/api";
import type { Me, Page, Role } from "../../kit/pages";
import { link } from "../../kit/router";
import { subjectName, useTexts } from "../../kit/texts";
import { BarChart, Busy, Button, Card, Empty, Icon, Notice, PageHead, Pill, Select, Table, Tabs, TextInput, tell, Wrong } from "../../kit/ui";
import { EveningPage } from "./Evening";
import { Signs } from "./offers";
import "./reports.css";

/** Module 6: what was really learned, counted from the events (tasks 6.1 and 6.2), and the report of the day up to the trustee (UTemplates, 6.4). */
type Word = "sure" | "on_the_way" | "more_practice" | "too_few";
interface Rules {
  last: number;
  too_few: number;
  explain: number;
  reached: number;
  smallest_group: number;
}
interface Tally {
  answers: number;
  right: number;
  wrong: number;
  /** without a mark: `waiting` for the teacher in this app, `paper` where no page here could give one */
  waiting: number;
  paper: number;
  share: number | null;
}
interface Week extends Tally {
  week: string;
}
interface Topic extends Tally {
  code: string;
  name: string;
  subject: string;
  students: number;
  sure: number;
  on_the_way: number;
  more_practice: number;
  too_few: number;
  explain_again: boolean;
  reached: boolean;
}
interface Lesson extends Tally {
  id: string;
  day: string;
  class: string;
  subject: string;
  lesson: string;
  teacher?: string;
  present: number | boolean;
  enrolled?: number;
}
interface Mine {
  practice: boolean;
  rules: Rules;
  students: { id: string; name: string; classes: string }[];
  classes: { id: string; name: string; grade: number; in_charge: boolean; students: number }[];
  subjects: { id: string; name: string }[];
  school: boolean;
  trustee: boolean;
  days: Level[];
}
type Level = "teacher" | "class" | "school" | "trustee";
/** What a report says about itself: the time zone of the school, when it was made, and the period (dates of the school, or null). */
interface Stamp {
  zone: string;
  made: string;
  made_local: string;
  since: string | null;
  until: string | null;
}

const LEVEL_WORD: Record<Word, "good" | "info" | "warning"> = { sure: "good", on_the_way: "info", more_practice: "warning", too_few: "info" };

/** The numbers of the page: 12, 75 %, in the digits of the language. */
function useNumbers() {
  const { language } = useTexts();
  return {
    n: (value: number) => new Intl.NumberFormat(language).format(value),
    pct: (share: number | null | undefined) => (share === null || share === undefined ? "–" : new Intl.NumberFormat(language, { style: "percent" }).format(share)),
  };
}

/** A topic's name in the language of the page when the texts know it; else as module 5 named it. */
function useTopic() {
  const { t } = useTexts();
  return (code: string, name: string) => {
    const known = [`reports.topic.${code}`, `home.topic.${code}`].find((key) => t(key) !== key);
    return known ? t(known) : name;
  };
}

/** A date of the school (2026-12-26) as the language writes it. A day has no hour: it is read as it stands, on every clock of the world. */
function useDay() {
  const { date } = useTexts();
  return (iso: string, form: Intl.DateTimeFormatOptions = { dateStyle: "medium" }) => date(`${iso.slice(0, 10)}T00:00:00Z`, { ...form, timeZone: "UTC" });
}

/** The time of a report: everything, the last four weeks, or the last week. */
function usePeriod() {
  const { t, language } = useTexts();
  const [period, setPeriod] = useState("all");
  const since = period === "all" ? "" : new Date(Date.now() - (period === "4w" ? 28 : 7) * 86400000).toISOString().slice(0, 10);
  // the language too: the service names subjects and topics in the language of the page, as module 5 does
  return { period, setPeriod, query: `${since ? `since=${since}&` : ""}language=${language}`, label: t(`reports.period.${period}`) };
}

/** On paper: what the report covers, on which level, and when it was made, at the clock of the school. The file for Excel says the same in its first lines. */
function Made({ stamp, period, level }: { stamp: Stamp; period?: string; level?: Level }) {
  const { t, date } = useTexts();
  const day = useDay();
  const end = stamp.until ?? stamp.made_local.slice(0, 10);
  const range = stamp.since && stamp.since === end ? day(end) : stamp.since ? t("reports.from_to", { from: day(stamp.since), to: day(end) }) : t("reports.all_until", { to: day(end) });
  return (
    <p className="rp-made">
      {level && <>{t("reports.level_word")}: <b>{t(`reports.level.${level}`)}</b> · </>}
      {t("reports.period")}: <b>{period ? `${period} (${range})` : range}</b> · {t("reports.made_at", { at: date(stamp.made, { dateStyle: "medium", timeStyle: "short", timeZone: stamp.zone }) })}
    </p>
  );
}

/** Sends the file for Excel of a report to the browser, in the language of the page. */
async function download(path: string) {
  const answer = await fetch(`/school-api${path}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} }).catch(() => {
    throw new Refused(0, { say: "There is no connection.", do: "", code: "no_line" });
  });
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
  const name = decodeURIComponent(answer.headers.get("Content-Disposition")?.match(/filename\*=UTF-8''([^;]+)/)?.[1] ?? "report.xlsx");
  const address = URL.createObjectURL(await answer.blob());
  const a = Object.assign(document.createElement("a"), { href: address, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(address), 2000);
}

/** Excel, print and the time: the same three buttons above every report. */
function Tools({ excel, period }: { excel: string; period?: ReturnType<typeof usePeriod> }) {
  const { t, language } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const fetchIt = () => {
    setBusy(true);
    setWrong(undefined);
    download(`${excel}${excel.includes("?") ? "&" : "?"}language=${language}`)
      .then(() => tell(t("reports.excel_done")), setWrong)
      .finally(() => setBusy(false));
  };
  return (
    <div className="rp-tools rp-no-print">
      {period && (
        <Select label={t("reports.period")} value={period.period} onChange={(e) => period.setPeriod(e.target.value)} options={[
          { value: "all", label: t("reports.period.all") },
          { value: "4w", label: t("reports.period.4w") },
          { value: "1w", label: t("reports.period.1w") },
        ]} />
      )}
      <div className="ks-row">
        <Button onClick={fetchIt} disabled={busy} aria-busy={busy}>{busy ? t("reports.excel_busy") : t("reports.excel")}</Button>
        <Button onClick={() => window.print()}>{t("reports.print")}</Button>
      </div>
      <Wrong error={wrong} />
    </div>
  );
}

function Practice({ shown }: { shown: boolean }) {
  const { t } = useTexts();
  return shown ? <Notice title={t("reports.practice")}>{t("reports.practice_more")}</Notice> : null;
}

function Rule({ rules }: { rules: Rules }) {
  const { t } = useTexts();
  return <p className="rp-rule"><Icon name="info" size={18} /> {t("reports.rule", { last: rules.last, few: rules.too_few })}</p>;
}

function Stats({ items }: { items: { label: string; value: string; hint?: string }[] }) {
  return (
    <div className="rp-stats">
      {items.map((x) => (
        <div key={x.label} className="rp-stat">
          <b>{x.value}</b>
          <span>{x.label}</span>
          {x.hint && <small>{x.hint}</small>}
        </div>
      ))}
    </div>
  );
}

function Level({ word }: { word: Word }) {
  const { t } = useTexts();
  return <Pill kind={LEVEL_WORD[word]}>{t(`reports.word.${word}`)}</Pill>;
}

function Weeks({ weeks, title }: { weeks: Week[]; title?: string }) {
  const { t } = useTexts();
  const day = useDay();
  if (!weeks.length) return null;
  return (
    <Card title={title ?? t("reports.over_time")}>
      <p className="uav-muted">{t("reports.over_time_about")}</p>
      <BarChart title={t("reports.share_by_week")} label={t("reports.week")} value={t("reports.share")} percent
        rows={weeks.filter((w) => w.share !== null).map((w) => ({ label: t("reports.week_of", { day: day(w.week, { day: "numeric", month: "short" }) }), value: Math.round((w.share ?? 0) * 100) }))} />
    </Card>
  );
}

/** Topics of a class, a subject or the school: what needs another explanation, which goals are reached, and how many students stand where. */
function Topics({ topics }: { topics: Topic[] }) {
  const { t } = useTexts();
  const { n, pct } = useNumbers();
  const topic = useTopic();
  const again = topics.filter((x) => x.explain_again), reached = topics.filter((x) => x.reached);
  return (
    <>
      <div className="rp-two">
        <Card title={t("reports.explain_again")}>
          {again.length ? <ul className="rp-list">{again.map((x) => <li key={x.code}><Pill kind="warning">{pct(x.share)}</Pill> <span dir="auto">{topic(x.code, x.name)}</span></li>)}</ul> : <p className="uav-muted">{t("reports.explain_none")}</p>}
        </Card>
        <Card title={t("reports.reached")}>
          {reached.length ? <ul className="rp-list">{reached.map((x) => <li key={x.code}><Pill kind="good">{pct(x.share)}</Pill> <span dir="auto">{topic(x.code, x.name)}</span></li>)}</ul> : <p className="uav-muted">{t("reports.reached_none")}</p>}
        </Card>
      </div>
      <Card title={t("reports.topics")}>
        <Table title={t("reports.topics")} rows={topics} rowKey={(x) => x.subject + x.code} columns={[
          { title: t("reports.topic"), cell: (x) => <span dir="auto">{topic(x.code, x.name)}</span> },
          { title: t("reports.subject"), cell: (x) => <span dir="auto">{x.subject ? subjectName(t, x.subject) : t("reports.no_subject")}</span> },
          { title: t("reports.answers"), cell: (x) => n(x.answers), number: true },
          { title: t("reports.share"), cell: (x) => pct(x.share), number: true },
          { title: t("reports.word.sure"), cell: (x) => n(x.sure), number: true },
          { title: t("reports.word.on_the_way"), cell: (x) => n(x.on_the_way), number: true },
          { title: t("reports.word.more_practice"), cell: (x) => n(x.more_practice), number: true },
          { title: t("reports.word.too_few"), cell: (x) => n(x.too_few), number: true },
        ]} />
      </Card>
    </>
  );
}

/** The lessons, and under them the answers outside a lesson: quizzes at home that a teacher gave the class, and in a student's own report
 * the practice he did for himself. Lessons, home and own practice together are the total at the top. */
function Lessons({ lessons, own, home, alone }: { lessons: Lesson[]; own?: boolean; home?: Tally; alone?: Tally }) {
  const { t } = useTexts();
  const date = useDay();
  const { n, pct } = useNumbers();
  const outside = [...(home?.answers ? [{ id: "home", say: t("reports.at_home"), ...home }] : []), ...(alone?.answers ? [{ id: "own", say: t("reports.own_practice"), ...alone }] : [])];
  const rows: (Lesson & { say?: string })[] = [...lessons.slice(0, 40), ...outside.map((x) => ({ ...x, day: "", class: "", subject: "", lesson: "", present: false }))];
  return (
    <Card title={t("reports.lessons")}>
      <p className="uav-muted">{t("reports.lessons_about")}</p>
      <Table title={t("reports.lessons")} rows={rows} rowKey={(x) => x.id} columns={[
        { title: t("reports.date"), cell: (x) => (x.say ? <strong>{x.say}</strong> : date(x.day)) },
        { title: t("reports.subject"), cell: (x) => (x.say ? "–" : <span dir="auto">{subjectName(t, x.subject)}</span>) },
        { title: t("reports.lesson"), cell: (x) => (x.say ? "–" : <span dir="auto">{x.lesson || "–"}</span>) },
        own
          ? { title: t("reports.there"), cell: (x) => (x.say ? "–" : x.present ? <Pill kind="good">{t("reports.yes")}</Pill> : <Pill kind="warning">{t("reports.no")}</Pill>) }
          : { title: t("reports.present"), cell: (x) => (x.say ? "–" : t("reports.of", { a: n(Number(x.present)), b: n(x.enrolled ?? 0) })), number: true },
        { title: t("reports.answers"), cell: (x) => n(x.answers), number: true },
        { title: t("reports.share"), cell: (x) => pct(x.share), number: true },
      ]} />
      {lessons.length > 40 && <p className="uav-muted">{t("reports.lessons_more", { n: lessons.length - 40 })}</p>}
    </Card>
  );
}

/** A parent who is no trustee: the page says so and asks the service nothing. */
function NoRight({ title }: { title: string }) {
  const { t } = useTexts();
  return (
    <>
      <PageHead title={title} />
      <Notice kind="warning" title={t("kit.no_right")}>
        <a className="uav-btn uav-btn--secondary" href={link("/reports")}>{t("reports.back")}</a>
      </Notice>
    </>
  );
}

function Loading({ error, again }: { error?: Refused; again: () => void }) {
  return error ? <Wrong error={error} again={again} /> : <Busy />;
}

/** The start of "Reports": a student sees his own report at once; everybody else chooses. */
function Start({ me }: { me: Me }) {
  const { t, language } = useTexts();
  const { data, error, again } = useCall<Mine>(`/reports/mine?language=${language}`);
  if (!data) return <><PageHead title={t("reports.title")} /><Loading error={error} again={again} /></>;
  if (me.roles.includes("student") && data.students.length === 1) return <StudentReport id={data.students[0].id} />;
  const cards: { href: string; title: string; text: string; icon: "user" | "layout" | "compass" | "shield" | "check" | "chat" }[] = [
    ...data.students.map((s) => ({ href: `/reports/student/${s.id}`, title: s.name, text: s.classes ? t("reports.card.child", { classes: s.classes }) : t("reports.card.child_plain"), icon: "user" as const })),
    ...data.classes.map((k) => ({ href: `/reports/class/${k.id}`, title: t("reports.card.class", { name: k.name }), text: k.in_charge ? t("reports.card.in_charge", { n: k.students }) : t("reports.card.students", { n: k.students }), icon: "layout" as const })),
    ...data.subjects.map((s) => ({ href: `/reports/subject/${s.id}`, title: subjectName(t, s.name), text: t("reports.card.subject"), icon: "compass" as const })),
    ...(data.school ? [{ href: "/reports/school", title: t("reports.school_title"), text: t("reports.card.school"), icon: "check" as const }] : []),
    ...(data.trustee ? [{ href: "/reports/trustee", title: t("reports.trustee_title"), text: t("reports.card.trustee", { min: data.rules.smallest_group }), icon: "shield" as const }] : []),
    ...(data.days.length ? [{ href: `${me.roles.some((r) => r === "teacher" || r === "school_admin") ? "/reports/day" : "/reports/today"}?level=${data.days[0]}`, title: t("reports.day_title"), text: t(`reports.card.day.${data.days[0]}`), icon: "chat" as const }] : []),
    ...(me.roles.includes("teacher") ? [{ href: "/reports/evening", title: t("reports.mine.title"), text: t("reports.mine.about"), icon: "check" as const }] : []),
  ];
  return (
    <>
      <PageHead title={t("reports.title")} text={t("reports.about")} />
      <Practice shown={data.practice} />
      {cards.length ? (
        <div className="ks-cards">
          {cards.map((c) => (
            <a key={c.href} className="ks-card ks-card--link rp-card" href={link(c.href)}>
              <Icon name={c.icon} />
              <b dir="auto">{c.title}</b>
              <span className="uav-muted">{c.text}</span>
            </a>
          ))}
        </div>
      ) : (
        <Empty title={t("reports.nothing")}>{t("reports.nothing_more")}</Empty>
      )}
      <Rule rules={data.rules} />
    </>
  );
}

interface StudentData {
  practice: boolean;
  rules: Rules;
  period: Stamp;
  student: { id: string; name: string; classes: string; left_on: string | null };
  /** homework null: nothing was given, so no number */
  totals: Tally & { held: number; present: number; hands: number; questions: number; homework: number | null; homework_given: number | null; homework_done: number | null };
  subjects: (Tally & { id: string | null; name: string; topics: (Tally & { code: string; name: string; level: number | null; word: Word })[] })[];
  lessons: Lesson[];
  home: Tally;
  own: Tally;
  weeks: Week[];
}

function StudentReport({ id }: { id: string }) {
  const { t } = useTexts();
  const day = useDay();
  const { n, pct } = useNumbers();
  const topic = useTopic();
  const period = usePeriod();
  const { data, error, again } = useCall<StudentData>(`/reports/student/${id}${period.query ? `?${period.query}` : ""}`);
  if (!data) return <><PageHead title={t("reports.student_title")} /><Loading error={error} again={again} /></>;
  const s = data.totals;
  return (
    <>
      <PageHead title={data.student.name} text={`${t("reports.student_about", { classes: data.student.classes || "–" })}${data.student.left_on ? ` ${t("reports.left_on", { day: day(data.student.left_on) })}` : ""}`} />
      <Made stamp={data.period} period={period.label} />
      <Practice shown={data.practice} />
      <Tools excel={`/reports/excel/student?id=${id}${period.query ? `&${period.query}` : ""}`} period={period} />
      <Stats items={[
        { label: t("reports.answers"), value: n(s.answers), hint: t("reports.right_wrong", { right: n(s.right), wrong: n(s.wrong) }) },
        { label: t("reports.share"), value: pct(s.share), hint: [s.waiting && t("reports.waiting", { n: s.waiting }), s.paper && t("reports.paper", { n: s.paper })].filter(Boolean).join(" · ") || undefined },
        { label: t("reports.present"), value: t("reports.of", { a: n(s.present), b: n(s.held) }), hint: t("reports.lessons_held") },
        { label: t("reports.taking_part"), value: n(s.hands + s.questions), hint: t("reports.hands_questions", { hands: n(s.hands), questions: n(s.questions) }) },
        ...(s.homework_given ? [{ label: t("reports.homework"), value: t("reports.of", { a: n(s.homework_done ?? 0), b: n(s.homework_given) }) }] : s.homework === null ? [] : [{ label: t("reports.homework"), value: n(s.homework) }]),
      ]} />
      <Rule rules={data.rules} />
      <LearningPlans id={id} />
      {data.subjects.length ? data.subjects.map((sub) => (
        <Card key={sub.id ?? "none"} title={t("reports.subject_named", { name: sub.name || t("reports.no_subject") })}>
          <Table title={sub.name} rows={sub.topics} rowKey={(x) => x.code} columns={[
            { title: t("reports.topic"), cell: (x) => <span dir="auto">{topic(x.code, x.name)}</span> },
            { title: t("reports.level"), cell: (x) => <Level word={x.word} /> },
            { title: t("reports.level_pct"), cell: (x) => pct(x.level), number: true },
            { title: t("reports.answers"), cell: (x) => n(x.answers), number: true },
            { title: t("reports.right"), cell: (x) => n(x.right), number: true },
            { title: t("reports.wrong"), cell: (x) => n(x.wrong), number: true },
          ]} />
        </Card>
      )) : <Empty title={t("reports.no_answers")}>{t("reports.no_answers_more")}</Empty>}
      <Weeks weeks={data.weeks} />
      {(data.lessons.length > 0 || data.home.answers > 0 || data.own.answers > 0) && <Lessons lessons={data.lessons} own home={data.home} alone={data.own} />}
    </>
  );
}

interface Plans {
  plans: { subject: string; teacher: string; look_at: string; steps: { kind: string; name: string; text: string; right: number; of: number; now_right: number; now_of: number }[] }[];
}
/** The learning plan as the teacher approved it: the parents and the student read the same. Without one there is nothing here. */
function LearningPlans({ id }: { id: string }) {
  const { t, language } = useTexts();
  const day = useDay();
  const { n } = useNumbers();
  const { data } = useCall<Plans>(`/reports/student/${id}/plan?language=${language}`);
  return (
    <>
      {data?.plans.map((p) => (
        <Card key={p.subject} title={`${t("reports.plan")}: ${p.subject}`}>
          <p className="uav-muted">{t("reports.plan_by", { teacher: p.teacher || "–", date: day(p.look_at) })}</p>
          <ul className="rp-list">
            {p.steps.map((s, i) => (
              <li key={i}><span dir="auto">{s.kind === "own" ? s.text : t(`reports.plan.${s.kind}`, { topic: s.name })}{s.kind !== "own" && s.text && `. ${s.text}`}</span>{s.kind !== "own" && s.kind !== "catch_up" && s.of > 0 && <small className="uav-muted"> {t("reports.plan.numbers", { a: n(s.right), b: n(s.of), c: n(s.now_right), d: n(s.now_of) })}</small>}</li>
            ))}
          </ul>
        </Card>
      ))}
    </>
  );
}

interface ClassData {
  practice: boolean;
  rules: Rules;
  period: Stamp;
  class: { id: string; name: string; grade: number; in_charge: string; students: number };
  totals: Tally & { held: number; present: number; expected: number; hands: number; questions: number; homework: number | null };
  topics: Topic[];
  students: (Tally & { id: string; name: string; left_on: string | null; present: number; held: number; hands: number; questions: number; homework: number; sure: number; more_practice: number })[];
  lessons: Lesson[];
  home: Tally;
  weeks: Week[];
}

function ClassReport({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const day = useDay();
  const { n, pct } = useNumbers();
  const period = usePeriod();
  const { data, error, again } = useCall<ClassData>(`/reports/class/${params.id}${period.query ? `?${period.query}` : ""}`);
  if (!data) return <><PageHead title={t("reports.class_title")} /><Loading error={error} again={again} /></>;
  const s = data.totals;
  return (
    <>
      <PageHead title={t("reports.card.class", { name: data.class.name })} text={t("reports.class_about", { n: data.class.students, who: data.class.in_charge || "–" })} />
      <Made stamp={data.period} period={period.label} />
      <Practice shown={data.practice} />
      <Tools excel={`/reports/excel/class?id=${params.id}${period.query ? `&${period.query}` : ""}`} period={period} />
      <Stats items={[
        { label: t("reports.answers"), value: n(s.answers), hint: t("reports.right_wrong", { right: n(s.right), wrong: n(s.wrong) }) },
        { label: t("reports.share"), value: pct(s.share) },
        { label: t("reports.attendance"), value: pct(s.expected ? s.present / s.expected : null), hint: t("reports.lessons_n", { n: s.held }) },
        { label: t("reports.taking_part"), value: n(s.hands + s.questions), hint: t("reports.hands_questions", { hands: n(s.hands), questions: n(s.questions) }) },
        ...(s.homework === null ? [] : [{ label: t("reports.homework"), value: n(s.homework) }]),
      ]} />
      <Rule rules={data.rules} />
      <Topics topics={data.topics} />
      <ClassGoals id={params.id} />
      <Card title={t("reports.students")}>
        <p className="uav-muted">{t("reports.students_about")}</p>
        <Table title={t("reports.students")} rows={data.students} rowKey={(x) => x.id} columns={[
          { title: t("reports.name"), cell: (x) => <><a href={link(`/reports/student/${x.id}`)} dir="auto">{x.name}</a>{x.left_on && <small className="uav-muted rp-left"> {t("reports.left_on", { day: day(x.left_on) })}</small>}</> },
          { title: t("reports.present"), cell: (x) => t("reports.of", { a: n(x.present), b: n(x.held) }), number: true },
          { title: t("reports.answers"), cell: (x) => n(x.answers), number: true },
          { title: t("reports.share"), cell: (x) => pct(x.share), number: true },
          { title: t("reports.taking_part"), cell: (x) => n(x.hands + x.questions), number: true },
          { title: t("reports.topics_sure"), cell: (x) => n(x.sure), number: true },
          { title: t("reports.topics_practice"), cell: (x) => n(x.more_practice), number: true },
        ]} />
      </Card>
      <Weeks weeks={data.weeks} />
      <Lessons lessons={data.lessons} home={data.home} />
    </>
  );
}

interface Goals {
  id: string;
  subject: string;
  reached: number;
  topics: { code: string; name: string; state: "reached" | "begun" | "open"; share: number | null }[];
}
/** Which topics of the curriculum the class has reached, begun, and not yet. */
function ClassGoals({ id }: { id: string }) {
  const { t, language } = useTexts();
  const { n } = useNumbers();
  const { data } = useCall<Goals[]>(`/reports/class/${id}/goals?language=${language}`);
  if (!data?.length) return null;
  return (
    <Card title={t("reports.goals")}>
      {data.map((g) => (
        <section key={g.id}>
          <p><strong>{t("reports.goals_of", { subject: g.subject, a: n(g.reached), b: n(g.topics.length) })}</strong></p>
          <ul className="rp-list">{g.topics.map((x) => <li key={x.code}><Pill kind={x.state === "reached" ? "good" : x.state === "begun" ? "info" : "warning"}>{t(`reports.goal.${x.state}`)}</Pill> <span dir="auto">{x.name}</span></li>)}</ul>
        </section>
      ))}
    </Card>
  );
}

interface SubjectData {
  practice: boolean;
  rules: Rules;
  period: Stamp;
  subject: { id: string; name: string };
  totals: Tally & { held: number };
  classes: (Tally & { id: string; name: string; students: number; held: number; present: number; expected: number })[];
  topics: Topic[];
  weeks: Week[];
}

function SubjectReport({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const { n, pct } = useNumbers();
  const period = usePeriod();
  const { data, error, again } = useCall<SubjectData>(`/reports/subject/${params.id}${period.query ? `?${period.query}` : ""}`);
  if (!data) return <><PageHead title={t("reports.subject_title")} /><Loading error={error} again={again} /></>;
  return (
    <>
      <PageHead title={subjectName(t, data.subject.name)} text={t("reports.subject_about")} />
      <Made stamp={data.period} period={period.label} />
      <Practice shown={data.practice} />
      <Tools excel={`/reports/excel/subject?id=${params.id}${period.query ? `&${period.query}` : ""}`} period={period} />
      <Stats items={[
        { label: t("reports.answers"), value: n(data.totals.answers), hint: t("reports.right_wrong", { right: n(data.totals.right), wrong: n(data.totals.wrong) }) },
        { label: t("reports.share"), value: pct(data.totals.share) },
        { label: t("reports.lessons_held"), value: n(data.totals.held) },
      ]} />
      <Card title={t("reports.classes")}>
        <BarChart title={t("reports.share_by_class")} label={t("reports.class")} value={t("reports.share")} percent rows={data.classes.map((k) => ({ label: k.name, value: Math.round((k.share ?? 0) * 100) }))} />
        <Table title={t("reports.classes")} rows={data.classes} rowKey={(k) => k.id} columns={[
          { title: t("reports.class"), cell: (k) => <a href={link(`/reports/class/${k.id}`)}>{k.name}</a> },
          { title: t("reports.students"), cell: (k) => n(k.students), number: true },
          { title: t("reports.attendance"), cell: (k) => pct(k.expected ? k.present / k.expected : null), number: true },
          { title: t("reports.answers"), cell: (k) => n(k.answers), number: true },
          { title: t("reports.share"), cell: (k) => pct(k.share), number: true },
        ]} />
      </Card>
      <Topics topics={data.topics} />
      <Weeks weeks={data.weeks} />
    </>
  );
}

interface SchoolData {
  practice: boolean;
  rules: Rules;
  period: Stamp;
  school: string;
  totals: Tally & { students: number; held: number; present: number; expected: number };
  classes: (Tally & { id: string; name: string; grade: number; students: number; held: number; present: number; expected: number; explain_again: number; reached: number })[];
  subjects: (Tally & { id: string | null; name: string; students: number })[];
  topics: Topic[];
  weeks: Week[];
}

function SchoolReport() {
  const { t } = useTexts();
  const { n, pct } = useNumbers();
  const period = usePeriod();
  const { data, error, again } = useCall<SchoolData>(`/reports/school${period.query ? `?${period.query}` : ""}`);
  if (!data) return <><PageHead title={t("reports.school_title")} /><Loading error={error} again={again} /></>;
  const s = data.totals;
  return (
    <>
      <PageHead title={t("reports.school_title")} text={t("reports.school_about", { name: data.school })}>
        <a className="uav-btn uav-btn--secondary rp-no-print" href={link("/reports/trustee")}>{t("reports.see_trustee")}</a>
      </PageHead>
      <Made stamp={data.period} period={period.label} />
      <Practice shown={data.practice} />
      <Tools excel={`/reports/excel/school${period.query ? `?${period.query}` : ""}`} period={period} />
      <Stats items={[
        { label: t("reports.students"), value: n(s.students) },
        { label: t("reports.answers"), value: n(s.answers), hint: t("reports.right_wrong", { right: n(s.right), wrong: n(s.wrong) }) },
        { label: t("reports.share"), value: pct(s.share) },
        { label: t("reports.attendance"), value: pct(s.expected ? s.present / s.expected : null), hint: t("reports.lessons_n", { n: s.held }) },
      ]} />
      <div className="rp-no-print"><Signs /></div>
      <Card title={t("reports.classes")}>
        <BarChart title={t("reports.share_by_class")} label={t("reports.class")} value={t("reports.share")} percent rows={data.classes.map((k) => ({ label: k.name, value: Math.round((k.share ?? 0) * 100) }))} />
        <Table title={t("reports.classes")} rows={data.classes} rowKey={(k) => k.id} columns={[
          { title: t("reports.class"), cell: (k) => <a href={link(`/reports/class/${k.id}`)}>{k.name}</a> },
          { title: t("reports.students"), cell: (k) => n(k.students), number: true },
          { title: t("reports.attendance"), cell: (k) => pct(k.expected ? k.present / k.expected : null), number: true },
          { title: t("reports.answers"), cell: (k) => n(k.answers), number: true },
          { title: t("reports.share"), cell: (k) => pct(k.share), number: true },
          { title: t("reports.explain_again"), cell: (k) => n(k.explain_again), number: true },
          { title: t("reports.reached"), cell: (k) => n(k.reached), number: true },
        ]} />
      </Card>
      <Card title={t("reports.subjects")}>
        <Table title={t("reports.subjects")} rows={data.subjects} rowKey={(x) => x.id ?? "none"} columns={[
          { title: t("reports.subject"), cell: (x) => <span dir="auto">{x.name ? subjectName(t, x.name) : t("reports.no_subject")}</span> },
          { title: t("reports.students"), cell: (x) => n(x.students), number: true },
          { title: t("reports.answers"), cell: (x) => n(x.answers), number: true },
          { title: t("reports.share"), cell: (x) => pct(x.share), number: true },
        ]} />
      </Card>
      <Topics topics={data.topics} />
      <Weeks weeks={data.weeks} />
    </>
  );
}

type Hidden = { shown: false };
type Shown = { shown: true; counted: number; answers: number; right: number; wrong: number; share: number | null; present: number; expected: number; attendance: number | null };
interface TrusteeData {
  practice: boolean;
  rules: Rules;
  period: Stamp;
  school: string;
  totals: { students: number; held: number } & (Hidden | Shown);
  classes: ({ name: string; grade: number; students: number; held: number } & (Hidden | Shown))[];
  subjects: ({ name: string; held: number } & (Hidden | Shown))[];
  weeks: Week[];
  topics: { code: string; name: string; subject: string; share: number | null; explain_again: boolean; reached: boolean }[];
}

/** Totals only: never a name, never a group of fewer than ten students (task 6.4). */
function TrusteeReport({ me }: { me: Me }) {
  const { t } = useTexts();
  const { n, pct } = useNumbers();
  const period = usePeriod();
  const topic = useTopic();
  const allowed = me.roles.includes("school_admin") || me.positions.includes("trustee");
  const { data, error, again } = useCall<TrusteeData>(allowed ? `/reports/trustee${period.query ? `?${period.query}` : ""}` : "");
  if (!allowed) return <NoRight title={t("reports.trustee_title")} />;
  if (!data) return <><PageHead title={t("reports.trustee_title")} /><Loading error={error} again={again} /></>;
  const hidden = <Pill>{t("reports.hidden", { min: data.rules.smallest_group })}</Pill>;
  const s = data.totals;
  return (
    <>
      <PageHead title={t("reports.trustee_title")} text={t("reports.trustee_about", { name: data.school, min: data.rules.smallest_group })} />
      <Made stamp={data.period} period={period.label} />
      <Practice shown={data.practice} />
      <Tools excel={`/reports/excel/trustee${period.query ? `?${period.query}` : ""}`} period={period} />
      {s.shown ? (
        <Stats items={[
          { label: t("reports.students"), value: n(s.students) },
          { label: t("reports.answers"), value: n(s.answers), hint: t("reports.right_wrong", { right: n(s.right), wrong: n(s.wrong) }) },
          { label: t("reports.share"), value: pct(s.share) },
          { label: t("reports.attendance"), value: pct(s.attendance), hint: t("reports.counted_n", { count: n(s.counted), all: n(s.held) }) },
        ]} />
      ) : <Notice title={t("reports.hidden_all", { min: data.rules.smallest_group })} />}
      <p className="rp-rule"><Icon name="shield" size={18} /> {t("reports.trustee_rule", { min: data.rules.smallest_group })}</p>
      <Card title={t("reports.classes")}>
        <Table title={t("reports.classes")} rows={data.classes} rowKey={(k) => k.name} columns={[
          { title: t("reports.class"), cell: (k) => k.name },
          { title: t("reports.students"), cell: (k) => n(k.students), number: true },
          { title: t("reports.lessons_held"), cell: (k) => n(k.held), number: true },
          { title: t("reports.answers"), cell: (k) => (k.shown ? n(k.answers) : hidden), number: true },
          { title: t("reports.share"), cell: (k) => (k.shown ? pct(k.share) : "–"), number: true },
        ]} />
      </Card>
      <Card title={t("reports.subjects")}>
        <Table title={t("reports.subjects")} rows={data.subjects} rowKey={(x) => x.name} columns={[
          { title: t("reports.subject"), cell: (x) => <span dir="auto">{x.name ? subjectName(t, x.name) : t("reports.no_subject")}</span> },
          { title: t("reports.lessons_held"), cell: (x) => n(x.held), number: true },
          { title: t("reports.answers"), cell: (x) => (x.shown ? n(x.answers) : hidden), number: true },
          { title: t("reports.share"), cell: (x) => (x.shown ? pct(x.share) : "–"), number: true },
        ]} />
      </Card>
      {data.topics.length > 0 && (
        <Card title={t("reports.topics")}>
          <Table title={t("reports.topics")} rows={data.topics} rowKey={(x) => x.subject + x.name} columns={[
            { title: t("reports.topic"), cell: (x) => <span dir="auto">{topic(x.code, x.name)}</span> },
            { title: t("reports.share"), cell: (x) => pct(x.share), number: true },
            { title: t("reports.state"), cell: (x) => (x.explain_again ? <Pill kind="warning">{t("reports.explain_again")}</Pill> : x.reached ? <Pill kind="good">{t("reports.reached")}</Pill> : <Pill>{t("reports.word.on_the_way")}</Pill>) },
          ]} />
        </Card>
      )}
      <Weeks weeks={data.weeks} />
    </>
  );
}

interface DayTotals {
  lessons: number;
  enrolled?: number;
  expected?: number;
  present: number;
  answers: number;
  right: number;
  wrong: number;
  waiting: number;
  share: number | null;
  hands: number;
  questions: number;
  shown?: boolean;
}
interface DayData {
  practice: boolean;
  rules: Rules;
  period: Stamp;
  latest: string;
  day: string;
  level: Level;
  levels: Level[];
  totals: DayTotals;
  classes: (Partial<DayTotals> & { id?: string; name: string; shown?: boolean; explain_again?: { code: string; name: string }[] })[];
  lessons?: (DayTotals & { id: string; class: string; subject: string; lesson: string; teacher: string; starts: string; minutes: number; explain_again: { code: string; name: string }[]; missing?: string[] })[];
  sent: { mine: { at: string; note: string } | null; below: { name: string; at: string; note?: string; by_itself?: boolean }[]; waiting_for: string[] };
}

/** The report of the day (UTemplates): the teacher, the class in charge, the principal, the trustee. Each level adds up the one below. */
function DayReport({ me }: { me: Me }) {
  const { t, language } = useTexts();
  const date = useDay();
  const { n, pct } = useNumbers();
  const query = new URLSearchParams(window.location.hash.split("?")[1]);
  const fallback: Level = me.roles.includes("teacher") ? "teacher" : me.roles.includes("school_admin") ? "school" : "trustee";
  const [level, setLevel] = useState<Level>((query.get("level") as Level) || fallback);
  const [on, setOn] = useState(query.get("on") ?? "");
  const allowed = me.roles.some((r) => r === "teacher" || r === "school_admin") || me.positions.includes("trustee");
  const { data, error, again } = useCall<DayData>(allowed ? `/reports/day?level=${level}${on ? `&on=${on}` : ""}&language=${language}` : "");
  const topic = useTopic();
  if (!allowed) return <NoRight title={t("reports.day_title")} />;
  const body = (d: DayData): ReactNode => {
    const s = d.totals;
    return (
      <div className="rp-day">
        {s.shown === false ? <Notice title={t("reports.hidden_all", { min: d.rules.smallest_group })} /> : (
          <Stats items={[
            { label: t("reports.lessons"), value: n(s.lessons) },
            { label: t("reports.present"), value: t("reports.of", { a: n(s.present), b: n(s.enrolled ?? s.expected ?? 0) }) },
            { label: t("reports.answers"), value: n(s.answers), hint: t("reports.right_wrong", { right: n(s.right), wrong: n(s.wrong) }) },
            { label: t("reports.share"), value: pct(s.share) },
            ...(d.level !== "trustee" ? [{ label: t("reports.taking_part"), value: n(s.hands + s.questions), hint: t("reports.hands_questions", { hands: n(s.hands), questions: n(s.questions) }) }] : []),
          ]} />
        )}
        {!s.lessons && <Empty title={t("reports.day_empty")}>{t("reports.day_empty_more")}</Empty>}
        {d.level !== "teacher" && d.classes.length > 0 && (
          <Card title={t("reports.classes")}>
            <Table title={t("reports.classes")} rows={d.classes} rowKey={(k) => k.name} columns={[
              { title: t("reports.class"), cell: (k) => k.name },
              { title: t("reports.lessons"), cell: (k) => n(k.lessons ?? 0), number: true },
              { title: t("reports.present"), cell: (k) => (k.shown === false ? <Pill>{t("reports.hidden", { min: d.rules.smallest_group })}</Pill> : <span className="rp-nowrap">{t("reports.of", { a: n(k.present ?? 0), b: n(k.enrolled ?? k.expected ?? 0) })}</span>), number: true },
              { title: t("reports.answers"), cell: (k) => (k.shown === false ? "–" : n(k.answers ?? 0)), number: true },
              { title: t("reports.share"), cell: (k) => (k.shown === false ? "–" : pct(k.share)), number: true },
              ...(d.level !== "trustee" ? [{ title: t("reports.explain_again"), cell: (k: DayData["classes"][number]) => (k.explain_again?.length ? k.explain_again.map((e) => topic(e.code, e.name)).join(", ") : "–") }] : []),
            ]} />
          </Card>
        )}
        {d.lessons && d.lessons.length > 0 && (
          <Card title={t("reports.lessons")}>
            <Table title={t("reports.lessons")} rows={d.lessons} rowKey={(x) => x.id} columns={[
              { title: t("reports.time"), cell: (x) => <span className="rp-nowrap">{t("reports.time_of", { at: x.starts, n: x.minutes })}</span> },
              { title: t("reports.class"), cell: (x) => x.class },
              { title: t("reports.lesson"), cell: (x) => <span dir="auto" className="rp-lesson">{x.lesson || subjectName(t, x.subject)}</span> },
              ...(d.level !== "teacher" ? [{ title: t("reports.teacher"), cell: (x: NonNullable<DayData["lessons"]>[number]) => <span dir="auto" className="rp-nowrap">{x.teacher}</span> }] : []),
              { title: t("reports.present"), cell: (x) => <span className="rp-nowrap">{t("reports.of", { a: n(x.present), b: n(x.enrolled ?? 0) })}</span>, number: true },
              { title: t("reports.share"), cell: (x) => pct(x.share), number: true },
              { title: t("reports.taking_part"), cell: (x) => n(x.hands + x.questions), number: true },
              { title: t("reports.explain_again"), cell: (x) => (x.explain_again.length ? x.explain_again.map((e) => topic(e.code, e.name)).join(", ") : "–") },
              ...(d.level !== "school" ? [{ title: t("reports.missing"), cell: (x: NonNullable<DayData["lessons"]>[number]) => (x.missing?.length ? <span dir="auto" className="rp-names">{x.missing.map((m) => <span key={m} className="rp-nowrap">{m}</span>)}</span> : t("reports.all_there")) }] : []),
            ]} />
          </Card>
        )}
        <Send data={d} done={again} />
      </div>
    );
  };
  const tabs = (data?.levels ?? [level]).map((l) => ({ id: l, label: t(`reports.level.${l}`), panel: data && data.level === l ? body(data) : l === level ? <Loading error={error} again={again} /> : null }));
  return (
    <>
      <PageHead title={t("reports.day_title")} text={t("reports.day_about")} />
      {data && <Practice shown={data.practice} />}
      <div className="rp-tools rp-no-print">
        <TextInput label={t("reports.date")} type="date" value={on || data?.day || ""} max={data?.latest} onChange={(e) => setOn(e.target.value)} />
        {data && <Tools excel={`/reports/excel/day?level=${level}&on=${data.day}`} />}
      </div>
      {data && <p className="rp-when"><b>{date(data.day, { dateStyle: "full" })}</b></p>}
      {data && <Made stamp={data.period} level={data.level} />}
      {error && !data ? <Wrong error={error} again={again} /> : <Tabs label={t("reports.day_title")} at={level} onAt={setLevel} tabs={tabs} />}
      {data && <p className="uav-muted rp-time">{t("reports.day_time")}</p>}
    </>
  );
}

const UP: Record<Level, string> = { teacher: "reports.send.teacher", class: "reports.send.class", school: "reports.send.school", trustee: "" };

/** Sends the report of the day one level up, with a note for the level above. The principal's report goes to the trustee without a note: he sees totals only. */
let toldAt = 0; // one message "sent" at a time, also when the button is pressed twice

function Send({ data, done }: { data: DayData; done: () => void }) {
  const { t, date, language } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const [note, setNote] = useState(data.sent.mine?.note ?? "");
  const at = (x: string) => date(x, { dateStyle: "short", timeStyle: "short", timeZone: data.period.zone }); // the clock of the school
  const send = () =>
    call("POST", `/reports/day/send?language=${language}`, { on: data.day, level: data.level, note }).then(() => {
      if (Date.now() - toldAt > 6000) tell(t("reports.sent"));
      toldAt = Date.now();
      done();
    }, setWrong);
  return (
    <>
      {data.sent.below.length > 0 && (
        <Card title={t(`reports.below.${data.level}`)}>
          <ul className="rp-list">
            {data.sent.below.map((b) => (
              <li key={b.name + b.at}>
                <Pill kind="good">{t("reports.sent_at", { at: at(b.at) })}</Pill> <b dir="auto">{b.name}</b>{b.by_itself && <small className="uav-muted"> {t("reports.by_itself")}</small>}
                {b.note && <p dir="auto" className="rp-note">{b.note}</p>}
              </li>
            ))}
          </ul>
        </Card>
      )}
      {data.sent.waiting_for.length > 0 && <Notice kind="warning" title={t("reports.waiting_for", { names: data.sent.waiting_for.join(", ") })} />}
      {data.level !== "trustee" && data.totals.lessons > 0 && (
        <Card title={t(UP[data.level])}>
          {data.sent.mine && <p><Pill kind="good">{t("reports.sent_at", { at: at(data.sent.mine.at) })}</Pill></p>}
          <form className="ks-form rp-no-print" onSubmit={(e) => (e.preventDefault(), send())}>
            {data.level !== "school" ? (
              <TextInput label={t("reports.note")} hint={t("reports.note_hint")} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} optional />
            ) : (
              <p className="uav-muted">{t("reports.no_note_up")}</p>
            )}
            <Wrong error={wrong} />
            <div className="ks-row">
              <Button kind="primary" type="submit" icon="check">{data.sent.mine ? t("reports.send_again") : t("reports.send")}</Button>
            </div>
          </form>
        </Card>
      )}
    </>
  );
}

function StudentPage({ params }: { params: Record<string, string> }) {
  return <StudentReport id={params.id} />;
}

const READERS: Role[] = ["student", "guardian", "teacher", "school_admin"];
export const pages: Page[] = [
  { path: "/reports", title: "reports.title", roles: READERS, menu: { order: 60, icon: "check" }, view: Start },
  { path: "/reports/day", title: "reports.day_title", roles: ["teacher", "school_admin"], menu: { order: 61, icon: "chat" }, view: DayReport },
  { path: "/reports/evening", title: "reports.mine.title", roles: ["teacher"], view: EveningPage },
  { path: "/reports/student/:id", title: "reports.student_title", roles: ["student", "guardian", "teacher", "school_admin"], view: StudentPage },
  { path: "/reports/class/:id", title: "reports.class_title", roles: ["teacher", "school_admin"], view: ClassReport },
  { path: "/reports/subject/:id", title: "reports.subject_title", roles: ["teacher", "school_admin"], view: SubjectReport },
  { path: "/reports/school", title: "reports.school_title", roles: ["school_admin"], view: SchoolReport },
  { path: "/reports/trustee", title: "reports.trustee_title", roles: ["guardian", "school_admin"], view: TrusteeReport },
  { path: "/reports/today", title: "reports.day_title", roles: ["guardian"], view: DayReport },
];
