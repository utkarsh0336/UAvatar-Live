import { type ReactNode, useEffect, useRef, useState } from "react";
import { MINE } from "../../kit/leave";
import type { Me, Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { pageCount, pageOf } from "../../kit/parts";
import { Busy, Button, Card, type Column, Formula, Icon, Notice, PageHead, Pager, Pill, Table, tell, Wrong } from "../../kit/ui";
import { useAsked } from "./ask";
import { flush, forget, keep, mine, onKept, practise, refusals, useLine, type Line } from "./line";
import type { Kept } from "./outbox";
import { State } from "./State";
import { asksFor, nextShown, RECENT, stateOf, type Questions, type Shown } from "./view";
import type { Mode } from "./watch";
import "./box.css";

const KIND: Record<Mode, "good" | "warning" | "bad"> = { online: "good", weak: "warning", offline: "bad" };
/** The mode in words. What was only practised says so, and is never red: nobody takes it for an outage. */
function ModePill({ mode, practice }: { mode: Mode; practice?: boolean }) {
  const { t } = useTexts();
  return practice ? <Pill kind="info">{t("box.practice.as", { mode: t(`box.mode.${mode}`) })}</Pill> : <Pill kind={KIND[mode]}>{t(`box.mode.${mode}`)}</Pill>;
}

/** The line of this device in large: the mode and one sentence of what works now; for a teacher the measurements, for a student (`children`) what waits here. */
function Now({ line, who, children }: { line: Line; who: "teacher" | "you"; children?: ReactNode }) {
  const { t, language, date } = useTexts();
  const mode = t(`box.mode.${line.mode}`), away = line.mode === "offline";
  return (
    <section className={`box-now box-now--${line.mode} ${line.practice ? "box-now--practice" : ""}`} aria-labelledby="box-now">
      <div className="box-now__head">
        <span className="box-now__dot" aria-hidden="true" />
        <h2 id="box-now">{line.practice ? t("box.practice.as", { mode }) : mode}</h2>
        <span className="box-now__since">{line.checking ? t("box.checking") : t("box.since", { time: date(new Date(line.since), { timeStyle: "short" }) })}</span>
      </div>
      <p className="box-now__works">{line.practice ? t(`box.practice.${who}.${line.practice}`) : t(`box.${who}.${line.mode}`)}</p>
      {line.practice && <p className="box-muted">{t("box.practice.only")} {t("box.practice.until", { time: date(new Date(line.until), { timeStyle: "short" }) })}</p>}
      {children ?? <dl className="box-now__measures">
        <div><dt>{t("box.measure.rtt")}</dt><dd>{line.ms === undefined || away ? "–" : t("box.ms", { ms: line.ms })}</dd></div>
        <div><dt>{t("box.measure.loss")}</dt><dd>{away ? "–" : new Intl.NumberFormat(language, { style: "percent" }).format(line.loss)}</dd></div>
        <div><dt>{t("box.measure.speed")}</dt><dd>{line.kbps === undefined || away ? "–" : t("box.kbps", { kbps: line.kbps })}</dd></div>
      </dl>}
    </section>
  );
}

/** What waits on this device, with "Send now"; when it has arrived, that stands in the same place and stays; and what was not taken, with its reason. */
function Held({ line, me }: { line: Line; me: Me }) {
  const { t, date } = useTexts();
  const [no, setNo] = useState<Kept[]>([]), place = useRef<HTMLDivElement>(null);
  const came = line.arrived?.at;
  useEffect(() => { // who pressed the button here sees the answer to it, also when the page was scrolled down
    if (came && place.current && place.current === document.activeElement) place.current.scrollIntoView({ block: "nearest" });
  }, [came]);
  const today = (at: number) => date(new Date(at), new Date(at).toDateString() === new Date().toDateString() ? { timeStyle: "short" } : { dateStyle: "short", timeStyle: "short" });
  useEffect(() => {
    const look = () => void refusals(me.uid).then(setNo);
    look();
    return onKept(look);
  }, [me.uid]);
  const why = (k: Kept) => {
    for (const key of [`box.refused.${k.refused}`, `problem.${k.refused}`]) if (t(key) !== key) return t(key);
    return k.say || t("box.refused.id_taken");
  };
  const what = (k: Kept) => (k.to === "box" ? t("box.answers.number", { n: Number(k.question.split("-")[1]) || 0 }) : k.to === "line" ? t("box.changes.title") : t("box.device.quiz"));
  return (
    <div className="box-held">
      <div className="box-held__now" role="status" ref={place} tabIndex={-1}>
        {line.waiting ? (
          <p className="box-big">{t("box.device.waiting", { n: line.waiting })}</p>
        ) : line.arrived ? (
          <p className="box-big box-big--good"><Icon name="check" size={22} />{t("box.device.arrived", { n: line.arrived.n, time: today(line.arrived.at) })}</p>
        ) : (
          <p className="box-muted">{t("box.device.empty")} {line.last && t("box.device.last", { time: today(line.last) })}</p>
        )}
      </div>
      {line.signIn && <Notice kind="warning" title={t("box.device.sign_in")} />}
      {line.others > 0 && <p className="box-muted">{t("box.device.others", { n: line.others })}</p>}
      {!line.lasting && <Notice kind="warning" title={t("box.device.not_lasting")} />}
      {line.waiting > 0 && (
        <div className="ks-row">
          {line.practice === "cut" ? (
            <Button kind="primary" icon="again" onClick={() => (place.current?.focus(), practise(""))}>{t("box.device.back_send")}</Button>
          ) : line.mode === "offline" ? (
            <p className="box-muted">{t("box.device.by_itself")}</p>
          ) : (
            <Button icon="again" busy={line.sending} onClick={() => flush({ all: true })}>{line.sending ? t("box.device.sending") : t("box.device.send")}</Button>
          )}
        </div>
      )}
      {no.length > 0 && (
        <>
          <h3 className="box-no__title">{t("box.device.refused", { n: no.length })}</h3>
          <ul className="box-list">
            {no.map((k) => (
              <li key={k.id}>
                <span><b>{what(k)}</b>: {why(k)}</span>
                <Button small kind="ghost" onClick={() => forget(k.id)}>{t("box.answer.forget")}</Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

/** Practice only: this person's pages in this browser act as if the line were cut or slow. Nothing is really cut. */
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
  practice: boolean;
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
  ended_at: string | null;
  mode: Mode;
  answers: number;
  late: number;
}
interface Change {
  who: string;
  class_name: string | null;
  mode: Mode;
  was: Mode | null;
  practice: boolean;
  late: boolean;
  rtt_ms: number | null;
  made_at: string;
  came_at: string;
  clock_ok: boolean;
}
interface Device {
  who: string;
  state: "here" | "away" | "closed";
  since: string;
  waiting: number;
  refused: number;
  practice: boolean;
}
interface Overview {
  since: string;
  lesson: string | null;
  earlier: Device[];
  known: boolean;
  waiting: number;
  here: number;
  closed: number;
  closed_at: string | null;
  away: number;
  devices: Device[];
  last: string | null;
  lessons: Running[];
  rounds: Sync[];
  changes: Change[];
}

/** What works in which mode (docs/school/papers/MODES.md). The last one: no internet, and a classroom box in the room. */
const WORKS: { what: string; in: Record<Mode | "box", ["good" | "warning" | "bad" | "info", string]> }[] = [
  { what: "begin", in: { online: ["good", "works"], weak: ["warning", "slower"], offline: ["bad", "needs_line"], box: ["good", "works"] } },
  { what: "lesson", in: { online: ["good", "works"], weak: ["good", "works"], offline: ["info", "goes_on"], box: ["good", "works"] } },
  { what: "voice", in: { online: ["good", "works"], weak: ["good", "works"], offline: ["info", "goes_on"], box: ["good", "works"] } },
  { what: "answers", in: { online: ["good", "at_once"], weak: ["good", "kept"], offline: ["good", "kept"], box: ["good", "at_once"] } },
  { what: "ai", in: { online: ["good", "works"], weak: ["warning", "slower"], offline: ["info", "kept"], box: ["info", "prepared_only"] } },
  { what: "teacher", in: { online: ["info", "prepared"], weak: ["warning", "slower"], offline: ["bad", "needs_line"], box: ["bad", "needs_line"] } },
  { what: "log", in: { online: ["good", "works"], weak: ["good", "works"], offline: ["warning", "afterwards"], box: ["warning", "afterwards"] } },
];

/**
 * Has everything arrived? The service knows only what each device has said. So a device that went silent is named, with the time of its last word, and what it holds is
 * "not known yet"; "all saved" stands here only when every device that was open has said so, and never while this page itself has no line.
 */
function Arrived({ data, old, offline }: { data: Overview; old: boolean; offline: boolean }) {
  const { t, date } = useTexts();
  const [page, setPage] = useState(1);
  const pages = pageCount(data.devices.length, 4), at = Math.min(page, pages);
  const time = (at: string, exact = false) => {
    const today = new Date(at).toDateString() === new Date().toDateString();
    return date(at, today ? { timeStyle: exact ? "medium" : "short" } : { dateStyle: "short", timeStyle: "short" });
  };
  if (offline || old) return <Notice kind="warning" title={t(offline ? "box.sync.offline" : "box.sync.old")} />;
  const line = (d: Device) => {
    const values = { who: `\u2068${d.who}\u2069`, time: time(d.since), n: d.waiting }; // the name in the direction of its own letters
    if (d.state === "away") return t(d.practice ? "box.sync.away_practice" : "box.sync.away", { who: values.who, time: values.time });
    if (d.waiting) return t(d.state === "closed" ? "box.sync.closed_waiting" : "box.sync.here_waiting", values);
    return t("box.sync.refused", { ...values, n: d.refused });
  };
  return (
    <>
      <p className={`box-big ${!data.known ? "box-big--unknown" : data.last && !data.waiting ? "box-big--good" : ""}`} role="status">
        {data.known && data.last && !data.waiting && <Icon name="check" size={22} />}
        {!data.known ? t("box.sync.unknown", { n: data.away }) : data.waiting ? t("box.sync.waiting", { n: data.waiting }) : data.closed_at ? t("box.sync.reached", { n: data.closed, time: time(data.closed_at) }) : t(data.last ? "box.sync.all" : "box.sync.never", { time: time(data.since) })}
      </p>
      {data.devices.length > 0 && (
        <>
          <ul className="box-list">
            {pageOf(data.devices, at, 4).map((d, i) => <li key={i} className={d.state === "away" ? "box-list__away" : ""}>{line(d)}</li>)}
          </ul>
          <Pager page={at} pages={pages} onPage={setPage} label={t("box.sync.title")} />
        </>
      )}
      {data.last && (
        <p className="box-muted">
          {data.here > 0 && `${t("box.sync.here", { n: data.here })} `}
          {data.closed > 0 && (!data.known || data.waiting > 0) && `${t("box.sync.closed", { n: data.closed })} `}
          {t("box.sync.last", { time: time(data.last, true) })}
        </p>
      )}
      {data.earlier.length > 0 && (
        <details className="box-earlier">
          <summary>{t("box.sync.earlier", { n: data.earlier.length, time: time(data.since) })}</summary>
          <ul className="box-list">{data.earlier.map((d, i) => <li key={i}>{line(d)}</li>)}</ul>
        </details>
      )}
    </>
  );
}

/** A log is long: eight rows at a time, the newest first. */
function Log<T>({ title, rows, columns, rowKey }: { title: string; rows: T[]; columns: Column<T>[]; rowKey: (row: T) => string }) {
  const [page, setPage] = useState(1);
  const pages = pageCount(rows.length, 8), at = Math.min(page, pages);
  return (
    <>
      <Table title={title} rows={pageOf(rows, at, 8)} rowKey={rowKey} columns={columns} />
      <Pager page={at} pages={pages} onPage={setPage} label={title} />
    </>
  );
}

function Connection({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const line = useLine(), offline = line.mode === "offline";
  const { data, error, old, again } = useAsked<Overview>("/box/overview", 5000, !offline);
  const time = (at: string) => date(at, { dateStyle: "short", timeStyle: "short" });

  return (
    <>
      <PageHead title={t("box.title")} text={t("box.about")} />
      <Now line={line} who="teacher" />
      <div className="box-two">
        <Card title={t("box.sync.title")}>
          {data ? <Arrived data={data} old={old} offline={offline} /> : offline ? <Notice kind="warning" title={t("box.sync.offline")} /> : error ? <Wrong error={error} again={again} /> : <Busy />}
        </Card>
        <Card title={t("box.device.title")}><Held line={line} me={me} /></Card>
      </div>
      {data && (
        <Card title={t("box.lessons.title")}>
          {data.lessons.length ? (
            <Log
              title={t("box.lessons.title")}
              rows={data.lessons}
              rowKey={(l) => l.id}
              columns={[
                { title: t("box.lessons.class"), cell: (l) => <b>{l.class_name}</b> },
                { title: t("box.lessons.state"), cell: (l) => (l.ended_at ? t("box.lessons.ended", { time: date(l.ended_at, { timeStyle: "short" }) }) : t("box.lessons.running")) },
                { title: t("box.lessons.line"), cell: (l) => <ModePill mode={l.mode} /> },
                { title: t("box.lessons.answers"), cell: (l) => l.answers, number: true },
                { title: t("box.lessons.late"), cell: (l) => l.late, number: true },
              ]}
            />
          ) : (
            <p className="box-muted">{t("box.lessons.none")}</p>
          )}
        </Card>
      )}
      <State me={me} />
      <Practise line={line} />
      <Card title={t("box.works.title")}>
        <p className="box-muted">{t("box.works.about")}</p>
        <Table
          title={t("box.works.title")}
          rows={WORKS}
          rowKey={(w) => w.what}
          columns={[
            { title: t("box.works.what"), cell: (w) => <b>{t(`box.works.${w.what}`)}</b> },
            ...(["online", "weak", "offline", "box"] as const).map((m) => ({
              title: t(m === "box" ? "box.works.with_box" : `box.mode.${m}`),
              cell: (w: (typeof WORKS)[number]) => <Pill kind={w.in[m][0]}>{t(`box.state.${w.in[m][1]}`)}</Pill>,
            })),
          ]}
        />
      </Card>
      {data && (
        <>
          <Card title={t("box.changes.title")}>
            <p className="box-muted">{t("box.changes.about")}</p>
            {data.changes.length ? (
              <Log
                title={t("box.changes.title")}
                rows={data.changes}
                rowKey={(c) => `${c.made_at}${c.who}${c.mode}${c.practice}`}
                columns={[
                  { title: t("box.changes.when"), cell: (c) => <>{time(c.made_at)}{!c.clock_ok && <span className="box-muted"> {t("box.changes.clock")}</span>}</> },
                  { title: t("box.changes.who"), cell: (c) => <span dir="auto">{c.class_name ? `${c.who} · ${c.class_name}` : c.who}</span> },
                  { title: t("box.changes.now"), cell: (c) => <ModePill mode={c.mode} practice={c.practice} /> },
                  { title: t("box.changes.rtt"), cell: (c) => (c.rtt_ms === null ? "–" : t("box.ms", { ms: c.rtt_ms })), number: true },
                  { title: t("box.changes.came"), cell: (c) => (c.late ? <Pill kind="info">{t("box.changes.later", { time: time(c.came_at) })}</Pill> : t("box.changes.at_once")) },
                ]}
              />
            ) : (
              <p className="box-muted">{t("box.changes.none")}</p>
            )}
          </Card>
          <Card title={t("box.rounds.title")}>
            <p className="box-muted">{t("box.rounds.about")}</p>
            {data.rounds.length ? (
              <Log
                title={t("box.rounds.title")}
                rows={data.rounds}
                rowKey={(r) => `${r.at}${r.device}`}
                columns={[
                  { title: t("box.rounds.when"), cell: (r) => time(r.at) },
                  { title: t("box.rounds.who"), cell: (r) => <span dir="auto">{r.who}</span> },
                  { title: t("box.rounds.line"), cell: (r) => <ModePill mode={r.mode} practice={r.practice} /> },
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
        </>
      )}
    </>
  );
}

// ---- the student: answer, also without line

/** The words of the practice questions and their choices: mathematics stays left to right in every language. */
const SUMS: Record<string, { sum?: string; choices: string[] }> = {
  "box-1": { sum: "x + 5 = 12", choices: ["x = 7", "x = 17", "x = 5"] },
  "box-2": { sum: "3x = 18", choices: ["x = 6", "x = 15", "x = 21"] },
  "box-3": { sum: "2x + 3 = 11", choices: ["x = 4", "x = 7", "x = 8"] },
  "box-4": { sum: "5x − 4 = 21", choices: ["x = 5", "x = 3.4", "x = 25"] },
  "box-5": { choices: ["same", "left", "right"] },
  "box-6": { sum: "x − 7 = 2", choices: ["x = 9", "x = 5", "x = −5"] },
};
const PILL = { saved: ["good", "saved"], after: ["info", "after"], waits: ["warning", "waits"], on_way: ["info", "on_way"] } as const;

/** What this tab remembers: the last answer of the service and the lesson on the page, so that a reload without a line still shows them. It goes at the sign-out. */
interface Memory {
  uid: string;
  last: Questions | null;
  shown: Shown | null;
  /** lessons that have ended and that the student put aside */
  done: string[];
  /** without a lesson: what arrived before this moment is an earlier try */
  since: number;
}
const MEMORY = `${MINE}box-questions`;
function remembered(uid: string): Memory {
  try {
    const kept = JSON.parse(sessionStorage.getItem(MEMORY) ?? "null") as Memory | null;
    if (kept?.uid === uid) return kept;
  } catch {
    // nothing that this page wrote
  }
  return { uid, last: null, shown: null, done: [], since: Date.now() - RECENT };
}

function Answers({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const line = useLine(), offline = line.mode === "offline";
  const [memory, setMemory] = useState(() => remembered(me.uid));
  const [here, setHere] = useState<Kept[]>([]);
  const [given, setGiven] = useState<{ id: string; question: string; choice: number }[]>([]);
  const { shown, last } = memory;
  const ask = asksFor(shown, last, here, memory.done, Date.now());
  const { data: fresh, error, again } = useAsked<Questions>(`/box/questions${ask ? `?shown=${ask}` : ""}`, 5000, !offline);
  useEffect(() => void (fresh && setMemory((m) => ({ ...m, last: fresh, shown: nextShown(m.shown, fresh) }))), [fresh]);
  useEffect(() => {
    try {
      sessionStorage.setItem(MEMORY, JSON.stringify(memory));
    } catch {
      // then a reload without a line shows no questions; what was answered is kept all the same
    }
  }, [memory]);
  useEffect(() => {
    const look = () => void mine(me.uid).then(setHere);
    look();
    return onKept(look);
  }, [me.uid]);
  const running = shown && !shown.over ? shown.id : null, before = useRef<string | null | undefined>(last ? running : undefined);
  useEffect(() => { // the page was open before the lesson: it says so wherever the student looks, also far down on a phone
    if (last && before.current !== undefined && running && before.current !== running) tell(t("box.answers.lesson", { name: shown!.class_name }), "good");
    if (last) before.current = running;
  }, [last, running, shown, t]);
  useEffect(again, [line.last, again]); // something was sent: it is asked at once what has arrived

  const answer = async (question: string, choice: number) => {
    const kept = await keep(me, { to: "box", question, answer: { choice }, session_id: shown && !shown.over ? shown.id : null });
    setGiven((g) => [...g, { id: kept.id, question, choice }]); // only now: it is written on this device
    if (line.mode !== "online") tell(t(offline ? "box.answer.kept" : "box.answer.kept_weak"));
  };
  // measured with the clock of the service, which wrote came_at: the clock of the device may be wrong
  const tryAgain = () => setMemory((m) => ({ ...m, since: Math.max(m.since, ...(m.last?.mine ?? []).map((a) => new Date(a.came_at).getTime())) }));
  const tried = !shown && !!last?.mine.some((a) => !a.session_id && new Date(a.came_at).getTime() > memory.since);
  const goOn = () => setMemory((m) => ({ ...m, shown: null, done: m.shown ? [...m.done, m.shown.id] : m.done }));

  return (
    <>
      {shown && !shown.over && <Notice kind="good" title={t("box.answers.lesson", { name: shown.class_name })} />}
      {shown?.over && (
        <Notice kind="info" title={shown.ended_at ? t("box.answers.over_at", { name: shown.class_name, time: date(shown.ended_at, { timeStyle: "short" }) }) : t("box.answers.over", { name: shown.class_name })}>
          <p>{t("box.answers.over_more")}</p>
          <Button small onClick={goOn}>{t("box.answers.go_on")}</Button>
        </Notice>
      )}
      <PageHead title={t("box.answers.title")} text={t("box.answers.about")} />
      <div className="box-two box-two--even">
        <Now line={line} who="you"><Held line={line} me={me} /></Now>
        <Practise line={line} />
      </div>
      <p className="box-muted">{t("box.answers.practice")}</p>
      {!last && !error && !offline && <Busy />}
      {!last && offline && <Notice kind="warning" title={t("box.answers.no_questions")} />}
      {!last && !offline && error && <Wrong error={error} again={again} />}
      {last && (
        <ol className="box-questions">
          {last.questions.map((q, i) => {
            const now = stateOf(q.code, shown, last.mine, here, given, memory.since), sum = SUMS[q.code];
            return (
              <li key={q.code} className="ks-card box-question">
                <div className="box-question__head">
                  <h2>{t("box.answers.number", { n: i + 1 })}</h2>
                  {now.is === "refused" ? (
                    <Pill kind="bad">{t(`box.refused.${now.piece.refused}`)}</Pill>
                  ) : now.is === "open" ? (
                    shown?.over && <Pill>{t("box.answer.none")}</Pill>
                  ) : (
                    <Pill kind={PILL[now.is][0]}>{t(`box.answer.${PILL[now.is][1]}`)}</Pill>
                  )}
                </div>
                <p className="box-question__ask">
                  {t(`box.q.${q.code}`)} {sum?.sum && <Formula>{sum.sum}</Formula>}
                </p>
                <div className="box-choices" role="group" aria-label={t("box.answers.number", { n: i + 1 })}>
                  {Array.from({ length: q.choices }, (_, c) => {
                    const words = sum?.sum ? <Formula>{sum.choices[c]}</Formula> : t(`box.q.${q.code}.${sum?.choices[c]}`);
                    return (
                      <button key={c} type="button" className="box-choice" aria-pressed={now.is !== "open" && now.choice === c} aria-disabled={now.is !== "open" || shown?.over || undefined}
                        onClick={() => void (now.is === "open" && !shown?.over && answer(q.code, c))}>
                        {words}
                      </button>
                    );
                  })}
                </div>
                {now.is === "refused" && (
                  <div className="ks-row">
                    <Button small kind="ghost" onClick={() => forget(now.piece.id)}>{t("box.answer.forget")}</Button>
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      )}
      {tried && <div className="ks-row"><Button icon="again" onClick={tryAgain}>{t("box.answers.again")}</Button></div>}
    </>
  );
}

export const pages: Page[] = [
  { path: "/box", title: "box.title", roles: ["teacher", "school_admin"], menu: { order: 90, icon: "signal" }, view: Connection },
  { path: "/box/answers", title: "box.answers.title", roles: ["student"], menu: { order: 90, icon: "signal" }, view: Answers },
];
