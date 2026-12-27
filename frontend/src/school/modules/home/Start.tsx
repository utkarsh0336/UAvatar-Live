import { useEffect, useState, type CSSProperties, type ReactNode } from "react";
import { useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Extra, Icon, Notice, Pill, Table, Wrong, type Column } from "../../kit/ui";
import { pageFor, usePercent, useSoft } from "./common";
import { TeacherCard } from "./Teacher";

interface Figure {
  key: string;
  n: number;
  of: number | null;
}
interface Lesson {
  day: string;
  at: string;
  minutes: number;
  class_name: string;
  subject: string;
  teacher: string;
  now: "done" | "now" | "later";
}
interface Step {
  key: string;
  path: string;
  module: number;
  n: number | null;
}
type Row = Record<string, string | number | boolean | null>;
interface StartPage {
  who: "platform" | "office" | "principal" | "teacher" | "student" | "parent" | "trustee";
  name: string;
  school: string;
  practice: boolean;
  today: string;
  clock: string;
  numbers: Figure[];
  lessons: Lesson[];
  next: Lesson | null;
  steps: Step[];
  tables: { kind: string; rows: Row[] }[];
  hidden?: number; // groups left out for the trustee because they are too small
  may_use: boolean;
}

const PERCENT = new Set(["attendance", "right", "my_right", "their_right"]);
const ICON = { lessons: "play", steps: "sparkle" } as const;

/** 17.1: what matters today for this person, with the numbers of the service and the next step in one click. */
export function Start({ me }: { me: Me }) {
  const { t, date, simple } = useTexts();
  const { data, error, again } = useCall<StartPage>("/home/start");
  const watches = data?.who === "platform"; // UAvatar's admin leaves this page open: a new alarm of the servers has to come onto it by itself
  useEffect(() => {
    if (!watches) return;
    const every = window.setInterval(() => document.visibilityState === "visible" && again(), 60_000);
    return () => window.clearInterval(every);
  }, [watches, again]);
  const [goodAt, setGoodAt] = useState("");
  useEffect(() => (data ? setGoodAt(new Date().toISOString()) : undefined), [data]);
  // one lost refresh takes nothing away: what is there stays, with the time of the last good answer
  if (error && (!data || error.status === 401 || error.status === 403)) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const hour = Number(data.clock.slice(0, 2));
  const greeting = hour < 12 ? "home.hello.morning" : hour < 18 ? "home.hello.afternoon" : "home.hello.evening";
  const first = data.steps.map((s) => ({ s, page: pageFor(s.path, me) })).find((x) => x.page);
  const numbers = (
    <dl className="ho-facts" aria-label={t("home.numbers")}>
      {data.numbers.map((n, i) => (
        <div key={n.key} style={{ "--i": i } as CSSProperties}>
          <dt>{t(`home.n.${n.key}`)}</dt>
          <dd>
            <Value n={n} />
          </dd>
          {PERCENT.has(n.key) && n.of !== null && <dd className="ho-facts__of">{t(n.key === "attendance" ? "home.of.places" : "home.of.answers", { of: n.of })}</dd>}
        </div>
      ))}
    </dl>
  );

  return (
    <div className="ho">
      {error && goodAt && <p className="ho-old" role="status">{t("home.not_fresh", { at: date(goodAt, { timeStyle: "short" }) })}</p>}
      <section className="ho-hero" aria-labelledby="ho-hello">
        <div className="ho-hero__lines" aria-hidden="true" />
        <div className="ho-hero__glow" aria-hidden="true" />
        <div className="ho-hero__text">
          <p className="ho-eyebrow">
            {date(`${data.today}T12:00:00`, { weekday: "long", day: "numeric", month: "long" })} · <span dir="auto">{data.school}</span>
          </p>
          <h1 id="ho-hello" className="ho-display">
            <Named text={t(greeting, { name: "\u0001" })} name={data.name} />
          </h1>
          <p className="ho-lead">{t(`home.lead.${data.who}`)}</p>
          <div className="ho-hero__do">
            {first && (
              <a className="uav-btn uav-btn--primary" href={wayTo(first.s, first.page!)}>
                {t(`home.step.${first.s.key}`, { n: first.s.n ?? 0 })}
                <span className="ks-flip" aria-hidden="true">→</span>
              </a>
            )}
            {!simple && <a className="uav-btn uav-btn--secondary" href={link("/home/modules")}>{t("home.modules.title")}</a>}
          </div>
          {data.practice && <p className="ho-print"><Pill kind="warning">{t("home.practice")}</Pill></p>}
        </div>
        <div className="ho-hero__side">
          <TeacherCard who={data.who} />
        </div>
      </section>

      {/* simple mode (module 8): the lessons and the next steps first; the numbers and tables wait under one line at the end */}
      {!simple && numbers}

      {data.who === "trustee" && <Notice title={t("home.trustee_only")} />}
      {!!data.hidden && <Notice title={t("home.small_hidden", { n: data.hidden })} />}
      {data.who === "student" && !data.may_use && <Notice kind="warning" title={t("home.not_yet")} />}

      <div className="ho-two">
        {data.who !== "platform" && data.who !== "trustee" && (
          <Panel icon={ICON.lessons} title={t("home.today")}>
            <Today page={data} />
          </Panel>
        )}
        <Panel icon={ICON.steps} title={t("home.next_steps")}>
          <ol className="ho-steps">
            {data.steps.map((s) => (
              <li key={s.key}>
                <StepLink step={s} me={me} />
              </li>
            ))}
          </ol>
        </Panel>
      </div>

      <Extra title={t("home.numbers_more")}>
        {simple && numbers}
        {data.tables.map((table) => (
          <Card key={table.kind} title={t(`home.table.${table.kind}`)}>
            <Rows kind={table.kind} rows={table.rows} />
          </Card>
        ))}
      </Extra>
    </div>
  );
}

const FIRST = 6;

/** The greeting with the name in the violet of the website's headings. */
function Named({ text, name }: { text: string; name: string }) {
  const [before, after = ""] = text.split("\u0001");
  return (
    <>
      {before}
      <span className="ho-accent">{name}</span>
      {after}
    </>
  );
}

function Value({ n }: { n: Figure }) {
  const { t } = useTexts();
  const percent = usePercent();
  if (PERCENT.has(n.key)) {
    return <>{n.of ? percent(n.n) : "–"}</>;
  }
  if (n.of !== null) return <>{t("home.n_of", { n: n.n, of: n.of })}</>;
  return <>{t("home.number", { n: n.n })}</>;
}

function Panel({ icon, title, children }: { icon: "play" | "sparkle"; title: string; children: ReactNode }) {
  return (
    <section className="ho-panel">
      <h2>
        <span className="ho-panel__icon" aria-hidden="true"><Icon name={icon} size={18} /></span>
        {title}
      </h2>
      {children}
    </section>
  );
}

function Today({ page }: { page: StartPage }) {
  const { t, date, simple } = useTexts();
  const lessons = simple ? page.lessons.filter((l) => l.now !== "done") : page.lessons; // simple mode: only what still comes
  const soft = useSoft();
  const subject = (name: string) => soft(`home.subject.${name}`, name);
  if (!page.lessons.length && !page.next) return <p className="ho-quiet">{t("home.no_lessons")}</p>;
  return (
    <>
      {lessons.length > 0 ? (
        <ol className="ho-day">
          {lessons.map((l, i) => (
            <li key={i} className={`ho-day__lesson ho-day__lesson--${l.now}`}>
              <time className="ho-day__at">{l.at}</time>
              <div>
                <b>{subject(l.subject)}</b>
                <span>{[l.class_name, page.who === "teacher" ? "" : l.teacher].filter(Boolean).join(" · ")}</span>
              </div>
              <Pill kind={l.now === "now" ? "good" : "info"}>{t(`home.lesson.${l.now}`)}</Pill>
            </li>
          ))}
        </ol>
      ) : (
        <p className="ho-quiet">{t(page.lessons.length ? "home.none_left" : "home.none_today")}</p>
      )}
      {page.next && (
        <p className="ho-next">
          <span>{t("home.next_lesson")}</span>
          <b>
            {date(`${page.next.day}T12:00:00`, { weekday: "long" })} {page.next.at} · {subject(page.next.subject)} · {page.next.class_name}
          </b>
        </p>
      )}
    </>
  );
}

/** The page of this person, with the part of it that the step names: /machines?tab=alarms. */
const wayTo = (step: Step, page: { path: string }) => link(page.path + (step.path.includes("?") ? step.path.slice(step.path.indexOf("?")) : ""));

function StepLink({ step, me }: { step: Step; me: Me }) {
  const { t } = useTexts();
  const page = pageFor(step.path, me);
  const body = (
    <>
      <span className="ho-step__text">
        <b>{t(`home.step.${step.key}`, { n: step.n ?? 0 })}</b>
        <span className={page ? "ks-more" : undefined}>{page ? t(page.title) : me.roles.includes("platform_admin") ? t("home.waits_for", { module: step.module }) : t("home.waits_later")}</span>
      </span>
      {step.n !== null && <span className="ho-step__n">{t("home.number", { n: step.n })}</span>}
    </>
  );
  if (!page) {
    return (
      <div className="ho-step ho-step--waits">
        {body}
        <Pill>{t("home.state.building")}</Pill>
      </div>
    );
  }
  return (
    <a className="ho-step" href={wayTo(step, page)}>
      {body}
      <span className="ho-step__go ks-flip" aria-hidden="true">→</span>
    </a>
  );
}

function Rows({ kind, rows }: { kind: string; rows: Row[] }) {
  const { t, date, language } = useTexts();
  const country = (code: string) => {
    try {
      return new Intl.DisplayNames([language], { type: "region" }).of(code) ?? code;
    } catch {
      return code;
    }
  };
  const [all, setAll] = useState(false);
  const percent = usePercent();
  const soft = useSoft();
  const num = (key: string, title: string): Column<Row> => ({ title: t(title), number: true, cell: (r) => t("home.number", { n: Number(r[key] ?? 0) }) });
  const pc = (key: string, title: string): Column<Row> => ({ title: t(title), number: true, cell: (r) => percent(r[key] as number | null) });
  const when = (key: string): Column<Row> => ({ title: t("home.col.last"), cell: (r) => (r[key] ? date(String(r[key])) : "–") });
  const text = (key: string, title: string): Column<Row> => ({ title: t(title), cell: (r) => <span dir="auto">{String(r[key] ?? "")}</span> });
  const topic: Column<Row> = { title: t("home.col.topic"), cell: (r) => soft(`home.topic.${r.topic}`, String(r.topic)) };
  const columns: Record<string, Column<Row>[]> = {
    classes: [text("name", "home.col.class"), num("students", "home.col.students"), num("sessions", "home.col.sessions"), pc("attendance", "home.col.attendance"), pc("right", "home.col.right"), when("last")],
    office_classes: [text("name", "home.col.class"), num("grade", "home.col.grade"), text("in_charge", "home.col.in_charge"), num("students", "home.col.students"),
      { title: t("home.col.room"), cell: (r) => (r.room ? <span className="ho-room"><span dir="auto">{String(r.room)}</span> <Pill kind={r.room_seen ? "good" : "warning"}>{t(r.room_seen ? "home.room.seen" : "home.room.away")}</Pill></span> : "–") }],
    topics: [topic, num("marked", "home.col.answers"), pc("right", "home.col.right")],
    my_topics: [topic, num("marked", "home.col.answers"), pc("right", "home.col.right")],
    children: [text("name", "home.col.child"), text("class_name", "home.col.class"), { title: t("home.col.came"), number: true, cell: (r) => t("home.n_of", { n: Number(r.came), of: Number(r.held) }) },
      pc("right", "home.col.right"), num("asked", "home.col.asked")],
    subjects: [{ title: t("home.col.subject"), cell: (r) => soft(`home.subject.${r.name}`, String(r.name)) }, num("sessions", "home.col.sessions"), num("marked", "home.col.answers"), pc("right", "home.col.right")],
    grades: [{ title: t("home.col.grade"), cell: (r) => t("home.grade", { n: Number(r.grade) }) }, num("classes", "home.col.classes"), num("students", "home.col.students"),
      num("sessions", "home.col.sessions"), pc("attendance", "home.col.attendance"), pc("right", "home.col.right")],
    schools: [{ title: t("home.col.school"), cell: (r) => <span className="ho-room"><span dir="auto">{String(r.name)}</span> {r.built_here ? <Pill kind="warning">{t("home.practice_school")}</Pill> : null}</span> },
      { title: t("home.col.country"), cell: (r) => country(String(r.country ?? "")) }, num("students", "home.col.students"), num("teachers", "home.col.teachers"), num("classes", "home.col.classes"), num("sessions", "home.col.sessions"), when("last")],
  };
  const shown = all || rows.length <= FIRST + 2 ? rows : rows.slice(0, FIRST);
  return (
    <>
      <Table title={t(`home.table.${kind}`)} rows={shown} rowKey={(r) => String(r.id ?? r.topic ?? r.name ?? r.grade)} columns={columns[kind] ?? []} />
      {shown.length < rows.length && (
        <div className="ho-more">
          <Button small onClick={() => setAll(true)}>{t("home.show_all", { n: rows.length })}</Button>
        </div>
      )}
    </>
  );
}
