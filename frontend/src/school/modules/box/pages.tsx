import { useEffect, useState, type ReactNode } from "react";
import { useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Formula, Notice, PageHead, Pill, Table, tell, Wrong } from "../../kit/ui";
import { flush, forget, keep, mine, practise, start, useLine, type Line } from "./line";
import type { Kept } from "./outbox";
import type { Mode } from "./watch";
import "./box.css";

const KIND: Record<Mode, "good" | "warning" | "bad"> = { online: "good", weak: "warning", offline: "bad" };

/** The line of this device in large: the mode, one sentence of what works now, and the measurements. `who`: teacher or you (a student). */
function Now({ line, who }: { line: Line; who: "teacher" | "you" }) {
  const { t, language, date } = useTexts();
  return (
    <section className={`box-now box-now--${line.mode}`} aria-labelledby="box-now">
      <div className="box-now__head">
        <span className="box-now__dot" aria-hidden="true" />
        <h2 id="box-now">{t(`box.mode.${line.mode}`)}</h2>
        <span className="box-now__since">{t("box.since", { time: date(new Date(line.since), { timeStyle: "short" }) })}</span>
      </div>
      <p className="box-now__works">{t(`box.${who}.${line.mode}`)}</p>
      <dl className="box-now__measures">
        <div><dt>{t("box.measure.rtt")}</dt><dd>{line.ms === undefined || line.mode === "offline" ? "–" : t("box.ms", { ms: line.ms })}</dd></div>
        <div><dt>{t("box.measure.loss")}</dt><dd>{new Intl.NumberFormat(language, { style: "percent" }).format(line.loss)}</dd></div>
        <div><dt>{t("box.measure.speed")}</dt><dd>{line.kbps === undefined || line.mode === "offline" ? "–" : t("box.kbps", { kbps: line.kbps })}</dd></div>
      </dl>
    </section>
  );
}

/** What waits on this device, with "Send now". */
function Waiting({ line }: { line: Line }) {
  const { t, date } = useTexts();
  return (
    <Card title={t("box.device.title")}>
      <p className="box-big" role="status">
        {line.waiting ? t("box.device.waiting", { n: line.waiting }) : t("box.device.empty")}
        {line.last && ` ${t("box.device.last", { time: date(new Date(line.last), { timeStyle: "medium" }) })}`}
      </p>
      {line.signIn && <Notice kind="warning" title={t("box.device.sign_in")} />}
      {line.others > 0 && <p className="box-muted">{t("box.device.others", { n: line.others })}</p>}
      {!line.lasting && <Notice kind="warning" title={t("box.device.not_lasting")} />}
      <div className="ks-row">
        <Button icon="again" disabled={!line.waiting || line.sending || line.mode === "offline" || line.practice === "cut"} onClick={() => void flush()}>
          {line.sending ? t("box.device.sending") : t("box.device.send")}
        </Button>
      </div>
    </Card>
  );
}

/** Practice only: this tab acts as if the line were cut or slow. Nothing is really cut. */
function Practise({ line }: { line: Line }) {
  const { t } = useTexts();
  if (!import.meta.env.DEV) return null;
  return (
    <Card title={t("box.practice.title")}>
      <p className="box-muted">{t("box.practice.about")}</p>
      <div className="ks-row" role="group" aria-label={t("box.practice.title")}>
        {(["cut", "slow", ""] as const).map((what) => (
          <Button key={what || "normal"} small kind={line.practice === what ? "primary" : "secondary"} aria-pressed={line.practice === what} onClick={() => practise(what)}>
            {t(`box.practice.${what || "normal"}`)}
          </Button>
        ))}
      </div>
    </Card>
  );
}

// ---- the teacher: has everything arrived, and what works now

interface Sync {
  who: string;
  device: string;
  mode: Mode;
  sent: number;
  saved: number;
  had: number;
  later: number;
  refused: number;
  waiting: number;
  at: string;
}
interface Running {
  id: string;
  class_name: string;
  state: string;
  mode: Mode;
  answers: number;
  late: number;
}
interface Change {
  who: string;
  class_name: string | null;
  mode: Mode;
  was: Mode | null;
  rtt_ms: number | null;
  made_at: string;
  came_at: string;
  clock_ok: boolean;
}
interface Overview {
  waiting: number;
  last: string | null;
  lessons: Running[];
  rounds: Sync[];
  changes: Change[];
}

const WORKS: { what: string; in: Record<Mode, ["good" | "warning" | "bad" | "info", string]> }[] = [
  { what: "answers", in: { online: ["good", "at_once"], weak: ["good", "kept"], offline: ["good", "kept"] } },
  { what: "log", in: { online: ["good", "works"], weak: ["good", "works"], offline: ["warning", "afterwards"] } },
  { what: "lesson", in: { online: ["good", "works"], weak: ["warning", "slower"], offline: ["info", "building"] } },
  { what: "teacher", in: { online: ["good", "works"], weak: ["warning", "slower"], offline: ["bad", "needs_line"] } },
  { what: "ai", in: { online: ["good", "works"], weak: ["warning", "slower"], offline: ["info", "building"] } },
];

function Connection() {
  const { t, date } = useTexts();
  const line = useLine();
  const [turn, setTurn] = useState(0);
  const { data, error, again } = useCall<Overview>(`/box/overview?${turn}`);
  useEffect(() => {
    const every = setInterval(() => setTurn((n) => n + 1), 10_000);
    return () => clearInterval(every);
  }, []);
  useEffect(() => setTurn((n) => n + 1), [line.mode, line.last]);
  const time = (at: string) => date(at, { dateStyle: "short", timeStyle: "short" });
  const late = (c: Change) => new Date(c.came_at).getTime() - new Date(c.made_at).getTime() > 60_000;

  return (
    <>
      <PageHead title={t("box.title")} text={t("box.about")} />
      <Now line={line} who="teacher" />
      <div className="box-two">
        <Card title={t("box.sync.title")}>
          {!data && !error && <Busy />}
          {error && line.mode !== "offline" && <Wrong error={error} again={again} />}
          {error && line.mode === "offline" && <Notice kind="warning" title={t("box.sync.offline")} />}
          {data && (
            <p className="box-big" role="status">
              {data.waiting ? t("box.sync.waiting", { n: data.waiting }) : t("box.sync.all")}{" "}
              {data.last ? t("box.sync.last", { time: time(data.last) }) : t("box.sync.never")}
            </p>
          )}
        </Card>
        <Waiting line={line} />
      </div>
      <Card title={t("box.works.title")}>
        <p className="box-muted">{t("box.works.about")}</p>
        <Table
          title={t("box.works.title")}
          rows={WORKS}
          rowKey={(w) => w.what}
          columns={[
            { title: t("box.works.what"), cell: (w) => <b>{t(`box.works.${w.what}`)}</b> },
            ...(["online", "weak", "offline"] as const).map((m) => ({
              title: t(`box.mode.${m}`),
              cell: (w: (typeof WORKS)[number]) => <Pill kind={w.in[m][0]}>{t(`box.state.${w.in[m][1]}`)}</Pill>,
            })),
          ]}
        />
      </Card>
      {data && (
        <>
          <Card title={t("box.lessons.title")}>
            {data.lessons.length ? (
              <Table
                title={t("box.lessons.title")}
                rows={data.lessons}
                rowKey={(l) => l.id}
                columns={[
                  { title: t("box.lessons.class"), cell: (l) => <b>{l.class_name}</b> },
                  { title: t("box.lessons.line"), cell: (l) => <Pill kind={KIND[l.mode]}>{t(`box.mode.${l.mode}`)}</Pill> },
                  { title: t("box.lessons.answers"), cell: (l) => l.answers, number: true },
                  { title: t("box.lessons.late"), cell: (l) => l.late, number: true },
                ]}
              />
            ) : (
              <p className="box-muted">{t("box.lessons.none")}</p>
            )}
          </Card>
          <Card title={t("box.rounds.title")}>
            <p className="box-muted">{t("box.rounds.about")}</p>
            {data.rounds.length ? (
              <Table
                title={t("box.rounds.title")}
                rows={data.rounds}
                rowKey={(r) => `${r.at}${r.device}`}
                columns={[
                  { title: t("box.rounds.when"), cell: (r) => time(r.at) },
                  { title: t("box.rounds.who"), cell: (r) => <span dir="auto">{r.who}</span> },
                  { title: t("box.rounds.line"), cell: (r) => <Pill kind={KIND[r.mode]}>{t(`box.mode.${r.mode}`)}</Pill> },
                  { title: t("box.rounds.saved"), cell: (r) => r.saved, number: true },
                  { title: t("box.rounds.had"), cell: (r) => r.had, number: true },
                  { title: t("box.rounds.waiting"), cell: (r) => r.waiting, number: true },
                  { title: t("box.rounds.refused"), cell: (r) => (r.refused ? <Pill kind="bad">{r.refused}</Pill> : 0), number: true },
                ]}
              />
            ) : (
              <p className="box-muted">{t("box.rounds.none")}</p>
            )}
          </Card>
          <Card title={t("box.changes.title")}>
            {data.changes.length ? (
              <Table
                title={t("box.changes.title")}
                rows={data.changes}
                rowKey={(c) => `${c.made_at}${c.who}${c.mode}`}
                columns={[
                  { title: t("box.changes.when"), cell: (c) => (c.clock_ok ? time(c.made_at) : t("box.changes.clock")) },
                  { title: t("box.changes.who"), cell: (c) => <span dir="auto">{c.class_name ? `${c.who} · ${c.class_name}` : c.who}</span> },
                  { title: t("box.changes.now"), cell: (c) => <Pill kind={KIND[c.mode]}>{t(`box.mode.${c.mode}`)}</Pill> },
                  { title: t("box.changes.rtt"), cell: (c) => (c.rtt_ms === null ? "–" : t("box.ms", { ms: c.rtt_ms })), number: true },
                  { title: t("box.changes.came"), cell: (c) => (late(c) ? <Pill kind="info">{t("box.changes.later", { time: time(c.came_at) })}</Pill> : t("box.changes.at_once")) },
                ]}
              />
            ) : (
              <p className="box-muted">{t("box.changes.none")}</p>
            )}
          </Card>
        </>
      )}
      <Practise line={line} />
    </>
  );
}

// ---- the student: answer, also without line

interface Questions {
  lesson: { id: string; class_name: string } | null;
  questions: { code: string; choices: number }[];
  mine: { id: string; session_id: string | null; question: string; choice: number; came_at: string }[];
}
/** The words of the practice questions and their choices: mathematics stays left to right in every language. */
const SUMS: Record<string, { sum?: string; choices: string[] }> = {
  "box-1": { sum: "x + 5 = 12", choices: ["x = 7", "x = 17", "x = 5"] },
  "box-2": { sum: "3x = 18", choices: ["x = 6", "x = 15", "x = 21"] },
  "box-3": { sum: "2x + 3 = 11", choices: ["x = 4", "x = 7", "x = 8"] },
  "box-4": { sum: "5x − 4 = 21", choices: ["x = 5", "x = 3.4", "x = 25"] },
  "box-5": { choices: ["same", "left", "right"] },
  "box-6": { sum: "x − 7 = 2", choices: ["x = 9", "x = 5", "x = −5"] },
};

function Answers({ me }: { me: Me }) {
  const { t } = useTexts();
  const line = useLine();
  const [turn, setTurn] = useState(0);
  const { data: fresh, error } = useCall<Questions>(`/box/questions?${turn}`);
  const [here, setHere] = useState<Kept[]>([]);
  const memory = `uav-school-box-questions-${me.uid}`;
  // the questions stay usable while the line is gone: the last ones that came are kept in this tab
  const data = fresh ?? (() => {
    try {
      return JSON.parse(sessionStorage.getItem(memory) ?? "null") as Questions | null;
    } catch {
      return null;
    }
  })();
  useEffect(() => void (fresh && sessionStorage.setItem(memory, JSON.stringify(fresh))), [fresh, memory]);
  useEffect(() => start({ uid: me.uid, roles: me.roles }), [me]);
  useEffect(() => void mine(me.uid).then(setHere), [me.uid, line.waiting, line.refused]);
  useEffect(() => setTurn((n) => n + 1), [line.last]);

  const lesson = data?.lesson ?? null;
  // answered in this tab: between the moment the device lets it go and the moment the list of the service shows it, it stays answered
  const [given, setGiven] = useState<Record<string, number>>({});
  const answer = async (question: string, choice: number) => {
    setGiven((g) => ({ ...g, [`${lesson?.id ?? ""}${question}`]: choice }));
    await keep(me, { to: "box", question, answer: { choice }, session_id: lesson?.id ?? null });
    tell(t(line.mode === "online" ? "box.answer.kept_online" : "box.answer.kept"));
  };
  const stateOf = (code: string): { choice: number; pill: ReactNode; refused?: Kept } | undefined => {
    const there = data?.mine.find((m) => m.question === code && m.session_id === (lesson?.id ?? null));
    const waits = here.find((k) => k.question === code && (k.session_id ?? null) === (lesson?.id ?? null));
    if (there) return { choice: there.choice, pill: <Pill kind="good">{t("box.answer.saved")}</Pill> };
    if (waits?.refused) return { choice: waits.answer.choice as number, refused: waits, pill: <Pill kind="bad">{t(`box.refused.${waits.refused}`)}</Pill> };
    if (waits) return { choice: waits.answer.choice as number, pill: <Pill kind="warning">{t("box.answer.waits")}</Pill> };
    const choice = given[`${lesson?.id ?? ""}${code}`];
    return choice === undefined ? undefined : { choice, pill: <Pill kind="info">{t("box.answer.on_way")}</Pill> };
  };

  return (
    <>
      <PageHead title={t("box.answers.title")} text={t("box.answers.about")} />
      <Notice title={t("box.answers.practice")} />
      <Now line={line} who="you" />
      {line.waiting > 0 || line.others > 0 || line.signIn || !line.lasting ? <Waiting line={line} /> : null}
      {lesson && <Notice kind="good" title={t("box.answers.lesson", { name: lesson.class_name })} />}
      <Practise line={line} />
      {!data && !error && <Busy />}
      {!data && error && <Wrong error={error} again={() => setTurn((n) => n + 1)} />}
      {data && (
        <ol className="box-questions">
          {data.questions.map((q, i) => {
            const now = stateOf(q.code), sum = SUMS[q.code];
            return (
              <li key={q.code} className="ks-card box-question">
                <div className="box-question__head">
                  <h2>{t("box.answers.number", { n: i + 1 })}</h2>
                  {now?.pill}
                </div>
                <p className="box-question__ask">
                  {t(`box.q.${q.code}`)} {sum?.sum && <Formula>{sum.sum}</Formula>}
                </p>
                <div className="box-choices" role="group" aria-label={t("box.answers.number", { n: i + 1 })}>
                  {Array.from({ length: q.choices }, (_, c) => {
                    const words = sum?.sum ? <Formula>{sum.choices[c]}</Formula> : t(`box.q.${q.code}.${sum?.choices[c]}`);
                    return (
                      <button key={c} type="button" className="box-choice" aria-pressed={now?.choice === c} disabled={!!now} onClick={() => void answer(q.code, c)}>
                        {words}
                      </button>
                    );
                  })}
                </div>
                {now?.refused && (
                  <div className="ks-row">
                    <Button small kind="ghost" onClick={() => now.refused && void forget(now.refused.id).then(() => setGiven(({ [`${lesson?.id ?? ""}${q.code}`]: _, ...rest }) => rest))}>
                      {t("box.answer.forget")}
                    </Button>
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </>
  );
}

export const pages: Page[] = [
  { path: "/box", title: "box.title", roles: ["teacher", "school_admin"], menu: { order: 90, icon: "signal" }, view: Connection },
  { path: "/box/answers", title: "box.answers.title", roles: ["student"], menu: { order: 90, icon: "signal" }, view: Answers },
];
