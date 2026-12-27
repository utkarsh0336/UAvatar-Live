import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Page } from "../../kit/pages";
import { useAddress } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { BarChart, Busy, Button, Card, Check, Dialog, Empty, Notice, PageHead, Pager, Pill, Progress, Table, Tabs, tell, TextInput, Wrong } from "../../kit/ui";
import { TAB_OF, apart, ASK_EVERY, GIVE_UP_AFTER, heardGood, heardNothing, lineOf, shown, tabIn, troubles, unsure, type Heard, type Line, type StateWord, type TabId, type Thing, type Trouble } from "./fresh";
import "./machines.css";

/**
 * Module 15, task 15.1: "Servers and GPUs", for UAvatar's own admin. It only looks; the service never starts, stops or changes a machine from here.
 * "Works" stands only where something was asked a short while ago and answered, with the time of that answer; the page forgets old answers by itself (fresh.ts).
 */
interface Availability {
  what: string;
  checks: number;
  good: number;
  days: number;
  share: number | null;
}
interface Money {
  there: boolean;
  practice: boolean;
  why?: string;
  month?: string;
  /** The work, the storage until now and what is still to come: together `spent`, as module 1 counts against its limit. */
  work?: number;
  storage?: number | null;
  storage_to_come?: number | null;
  spent?: number;
  left?: number | null;
  share?: number | null;
  open?: number;
  bill_at?: string | null;
}
interface Proof {
  at: string;
  nothing_runs: boolean | null;
  apps?: number;
  containers?: number;
  practice?: boolean;
  why?: string;
}
interface State {
  checked_at: string | null;
  things: Thing[];
  availability: Availability[];
  money: Money;
  proof: { running: boolean; practice?: boolean; last: Proof | null };
  alarms: { open: number; over: number; urgent: number };
  stand_in: boolean;
}
interface Alarm {
  id: string;
  uid: string;
  kind: string;
  about: string;
  level: "warn" | "urgent";
  why: string;
  practice: boolean;
  raised_at: string;
  cleared_at: string | null;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  note: string;
}
interface Alarms {
  alarms: Alarm[];
  page: number;
  pages: number;
  total: number;
}
interface Run {
  id: string;
  step: string;
  began: string | null;
  seconds: number | null;
  limit: number;
  over: boolean;
}
const KIND: Record<StateWord, "good" | "warning" | "bad" | "info"> = { works: "good", slow: "warning", down: "bad", off: "info", not_checked: "info", not_set_up: "info" };
const num = (v: unknown) => (typeof v === "number" ? v : 0);

function useWhen() {
  const { date } = useTexts();
  return (at: string) => date(at, { dateStyle: "medium", timeStyle: "short" });
}

/** The time of an answer to the second; of another day with its date. */
function useClock() {
  const { date } = useTexts();
  return (at: string) => date(at, new Date(at).toDateString() === new Date().toDateString() ? { timeStyle: "medium" } : { dateStyle: "medium", timeStyle: "short" });
}

/** The state, and beside it when the thing really answered the last time. */
function StateOf({ thing }: { thing: Thing }) {
  const { t } = useTexts();
  const clock = useClock();
  const good = thing.state === "works" || thing.state === "slow";
  return (
    <span className="mc-state">
      <StatePill state={thing.state} what={thing.what} />
      {thing.answered_at && <span className="mc-quiet">{t(thing.group === "pc" ? "machines.measured" : good ? "machines.answered" : "machines.last_answer", { at: clock(thing.answered_at) })}</span>}
    </span>
  );
}

function StatePill({ state, what = "" }: { state: StateWord; what?: string }) {
  const { t } = useTexts();
  const own = what === "memory" || what === "disk" ? "fill" : what === "processor" ? "load" : ""; // memory is full, not "down"
  if (own && (state === "works" || state === "slow" || state === "down")) return <Pill kind={KIND[state]}>{t(`machines.${own}.${state}`)}</Pill>;
  return <Pill kind={KIND[state]}>{t(`machines.state.${state}`)}</Pill>;
}

const PLACE_KIND: Record<string, "good" | "warning" | "bad" | "info"> = { may_run: "bad", running: "warning", connected: "good", set_up: "info", not_connected: "info" };
/** A place for GPUs says honestly: not connected, set up, connected (it was asked and answered), running or "may still run". Running costs money, so it is never green. */
function PlacePill({ thing }: { thing: Thing }) {
  const { t } = useTexts();
  const place = String(thing.numbers.place ?? "not_connected");
  if (thing.state === "not_checked" && ["no_line", "no_database", "old_look"].includes(thing.why)) return <StatePill state="not_checked" />;
  return <Pill kind={PLACE_KIND[place] ?? "info"}>{t(`machines.place_state.${place}`)}</Pill>;
}

/** Asks the service again and again while the page is open, and remembers when it answered the last time. */
function useHeard() {
  const [state, setState] = useState<State>();
  const [heard, setHeard] = useState<Heard>();
  const [error, setError] = useState<Refused>(); // before the first answer, or when this person has no right any more
  const [now, setNow] = useState(() => Date.now());
  const waiting = useRef(0), asked = useRef(0), turn = useRef(0);
  const good = useCallback((s: State) => (setState(s), setHeard(heardGood(s.things, Date.now())), setError(undefined), setNow(Date.now())), []);
  const bad = useCallback((e: Refused) => {
    setNow(Date.now());
    setHeard((h) => h && heardNothing(h, e.problem.code, Date.now()));
    setError(e);
  }, []);
  const again = useCallback(() => {
    // one question at a time; one that gets no answer at all (a frozen service) is given up after a while, and its late answer does not count any more
    if (waiting.current && Date.now() - asked.current < GIVE_UP_AFTER) return;
    const mine = (waiting.current = ++turn.current);
    asked.current = Date.now();
    const still = () => waiting.current === mine && ((waiting.current = 0), true);
    call<State>("GET", "/machines/state").then((s) => still() && good(s), (e: Refused) => still() && bad(e));
  }, [good, bad]);
  const running = !!state?.proof.running, silent = !!heard?.failed || !heard;
  useEffect(() => {
    again();
    const seen = () => document.visibilityState === "visible" && (setNow(Date.now()), again()); // a laptop that slept
    document.addEventListener("visibilitychange", seen);
    return () => document.removeEventListener("visibilitychange", seen);
  }, [again]);
  useEffect(() => {
    const every = running ? 2000 : silent ? 5000 : ASK_EVERY;
    const clock = window.setInterval(() => {
      setNow(Date.now());
      if (Date.now() - asked.current >= every - 100) again();
    }, running ? 2000 : 5000);
    return () => window.clearInterval(clock);
  }, [again, running, silent]);
  return { state, heard, error, now, again, good, bad };
}

function Servers() {
  const { t } = useTexts();
  const when = useWhen(), clock = useClock();
  const { state, heard, error, now, again, good, bad } = useHeard();
  const address = useAddress();
  const [tab, setTab] = useState<TabId>(() => tabIn(address));
  useEffect(() => setTab(tabIn(address)), [address]);
  // the address follows without a "hashchange": the page stays where it is and the focus stays on the tab
  const show = (id: TabId) => (setTab(id), window.history.replaceState(null, "", `#/machines?tab=${id}`));
  const tabs = useRef<HTMLDivElement>(null);
  const lead = (id: TabId) => (show(id), requestAnimationFrame(() => (tabs.current?.querySelector<HTMLElement>("[aria-selected=true]")?.focus(), tabs.current?.scrollIntoView({ block: "nearest" }))));
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<{ error: Refused; at: number }>();
  const [alarmsTurn, setAlarmsTurn] = useState(0);
  // what a click was told goes away by itself once the service has answered again and there was time to read it
  useEffect(() => setWrong((w) => (w && heard && !heard.failed && heard.goodAt - w.at > 10_000 ? undefined : w)), [heard]);
  const count = `${state?.alarms.open}/${state?.alarms.over}/${state?.alarms.urgent}/${!!heard?.failed}`;
  useEffect(() => setAlarmsTurn((n) => n + 1), [count]); // a new alarm comes into the open list too

  const check = (proof = false) => {
    setBusy(true);
    setWrong(undefined);
    call<State>("POST", "/machines/check", { proof })
      .then(
        (s) => (good(s), setAlarmsTurn((n) => n + 1), proof || tell(t("machines.checked"))),
        (e: Refused) => (setWrong({ error: e, at: Date.now() }), (e.status === 0 || e.status >= 500) && bad(e)),
      )
      .finally(() => setBusy(false));
  };

  if (error && (!state || !heard || error.status === 401 || error.status === 403)) return <Wrong error={error} again={again} />;
  if (!state || !heard) return <Busy />;
  const line = lineOf(heard, now), things = shown(heard, now);
  const many = (...words: StateWord[]) => things.filter((x) => words.includes(x.state)).length;
  const wrongs = troubles(things, state.money), fresh = line === "fresh";
  const in_ = (id: TabId) => wrongs.filter((x) => x.tab === id).length;
  const named = (id: TabId, n = in_(id)) => (fresh && n ? t("machines.tab_count", { tab: t(`machines.tab.${id}`), n }) : t(`machines.tab.${id}`));
  const first = (...words: StateWord[]) => TAB_OF[things.find((x) => words.includes(x.state))?.group ?? "school"];
  const changed = () => (again(), setAlarmsTurn((n) => n + 1));

  return (
    <>
      <div className="mc-head">
        <span className="uav-eyebrow">{t("machines.eyebrow")}</span>
        <PageHead title={t("machines.title")} text={t("machines.about")}>
          <Button kind="primary" icon="again" onClick={() => check()} disabled={busy} aria-busy={busy}>
            {busy ? t("machines.checking") : t("machines.check")}
          </Button>
        </PageHead>
        <p className="mc-quiet">
          <span>{t("machines.looks_only")}</span> <span>{state.checked_at ? t("machines.last_look", { at: clock(state.checked_at) }) : t("machines.never")}</span>
        </p>
      </div>
      {line !== "fresh" && (
        <Notice kind="bad" title={t(`machines.${line}.title`, { at: clock(new Date(line === "silent" ? heard.goodAt : heard.failed!.since).toISOString()) })}>
          <p>{t(`machines.${line}.text`)}</p>
        </Notice>
      )}
      {fresh && <Summary wrongs={wrongs} old={unsure(things)} show={lead} />}
      {fresh && <Wrong error={wrong?.error} />}
      <ul className="mc-stats">
        <Stat n={many("works")} label={t("machines.stat.works")} go={() => lead("services")} />
        <Stat n={wrongs.length} label={t("machines.stat.attention")} kind={wrongs.length ? "warning" : undefined} go={() => lead(wrongs[0]?.tab ?? "services")} />
        <Stat n={many("not_checked")} label={t("machines.stat.not_checked")} go={() => lead(first("not_checked"))} />
        <Stat n={fresh ? state.alarms.open : undefined} label={t("machines.stat.alarms")} kind={fresh && state.alarms.urgent ? "bad" : undefined} go={() => lead("alarms")} />
      </ul>
      <div ref={tabs}>
      <Tabs<TabId>
        label={t("machines.tabs")}
        at={tab}
        onAt={show}
        tabs={[
          { id: "services", label: named("services"), panel: <Services things={things} availability={state.availability} /> },
          { id: "gpus", label: named("gpus"), panel: <Gpus things={things} state={state} line={line} busy={busy} look={() => check(true)} /> },
          { id: "pc", label: named("pc"), panel: <ThisPc things={things.filter((x) => x.group === "pc")} /> },
          { id: "money", label: named("money"), panel: <MoneyCard money={state.money} ledger={things.find((x) => x.what === "ledger")} at={when(new Date(heard.goodAt).toISOString())} /> },
          { id: "alarms", label: named("alarms", state.alarms.open), panel: <AlarmList turn={alarmsTurn} changed={changed} standIn={state.stand_in} over={state.alarms.over} /> },
        ]}
      />
      </div>
    </>
  );
}

/** One sentence that says whether all is well, for a reader who is no technician; under it what to do, with the way there. */
function Summary({ wrongs, old, show }: { wrongs: Trouble[]; old: boolean; show: (id: TabId) => void }) {
  const { t } = useTexts();
  if (!wrongs.length) return <Notice kind={old ? "info" : "good"} title={t(old ? "machines.sum.old" : "machines.sum.well")} />;
  // what the reason itself does not name is named before it
  const says = (x: Trouble) => (["pc", "money"].includes(x.tab) || x.what === "pages" || x.what === "database" ? t(`machines.why.${x.why}`) : `${t(`machines.what.${x.what}`)}: ${t(`machines.why.${x.why}`)}`);
  const line = (x: Trouble) => (
    <span className="mc-sum">
      <span>{t(`machines.do.${x.why}`)}</span>
      <Button small onClick={() => show(x.tab)}>
        {t("machines.sum.show")}
        <span className="ks-hidden">: {says(x)}</span>
      </Button>
    </span>
  );
  const kind = wrongs[0].bad ? "bad" : "warning";
  if (wrongs.length === 1) return <Notice kind={kind} title={`${t("machines.sum.look", { n: 1 })} ${says(wrongs[0])}`}>{line(wrongs[0])}</Notice>;
  return (
    <Notice kind={kind} title={t("machines.sum.look", { n: wrongs.length })}>
      <ul className="mc-wrongs">
        {wrongs.map((x) => (
          <li key={x.what}>
            <b>{says(x)}</b> {line(x)}
          </li>
        ))}
      </ul>
    </Notice>
  );
}

/** A figure that leads to the tab where it comes from. */
function Stat({ n, label, kind, go }: { n?: number; label: string; kind?: "warning" | "bad"; go: () => void }) {
  const { language } = useTexts();
  return (
    <li>
      <button type="button" className={`mc-stat${kind ? ` mc-stat--${kind}` : ""}`} onClick={go}>
        <b>{n === undefined ? "–" : new Intl.NumberFormat(language).format(n)}</b>
        <span>{label}</span>
      </button>
    </li>
  );
}

function Services({ things, availability }: { things: Thing[]; availability: Availability[] }) {
  const { t, language } = useTexts();
  const when = useWhen();
  const percent = (share: number) => new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 1 }).format(share);
  const known = new Map(availability.map((a) => [a.what, a]));
  const groups = (["school", "module1"] as const).map((g) => ({ g, rows: things.filter((x) => x.group === g) }));
  const bars = things.filter((x) => known.get(x.what)?.share != null && x.group !== "pc").map((x) => ({ label: t(`machines.what.${x.what}`), value: Math.round(known.get(x.what)!.share! * 1000) / 10 }));
  return (
    <div className="mc-panel">
      {groups.map(({ g, rows }) => (
        <Card key={g} title={t(`machines.group.${g}`)}>
          <Table
            title={t(`machines.group.${g}`)}
            rows={rows}
            rowKey={(x) => x.what}
            columns={[
              { title: t("machines.col.what"), cell: (x) => <b>{t(`machines.what.${x.what}`)}</b> },
              { title: t("machines.col.state"), cell: (x) => <StateOf thing={x} /> },
              { title: t("machines.col.since"), cell: (x) => when(x.since) },
              { title: t("machines.col.means"), cell: (x) => <Means thing={x} /> },
              { title: t("machines.col.do"), cell: (x) => (x.why ? t(`machines.do.${x.why}`) : t("machines.nothing_to_do")) },
              {
                title: t("machines.available"),
                number: true,
                cell: (x) => {
                  const a = known.get(x.what);
                  return a?.share != null ? t("machines.available_cell", { share: percent(a.share), checks: new Intl.NumberFormat(language).format(a.checks) }) : "–";
                },
              },
            ]}
          />
        </Card>
      ))}
      {bars.length > 0 && (
        <Card title={t("machines.available")}>
          <BarChart title={t("machines.available")} rows={bars} label={t("machines.col.what")} value={t("machines.percent")} />
          <p className="mc-quiet">{t("machines.available_note")}</p>
        </Card>
      )}
    </div>
  );
}

function Means({ thing }: { thing: Thing }) {
  const { t, language } = useTexts();
  const ms = typeof thing.numbers.ms === "number" ? thing.numbers.ms : undefined;
  return (
    <span className="mc-means">
      {thing.why ? t(`machines.why.${thing.why}`) : t("machines.why.ok")}
      {ms !== undefined && (thing.state === "works" || thing.state === "slow") && <span className="mc-quiet"> {t("machines.ms", { n: new Intl.NumberFormat(language).format(ms) })}</span>}
    </span>
  );
}

function Gpus({ things, state, line, busy, look }: { things: Thing[]; state: State; line: Line; busy: boolean; look: () => void }) {
  const { t } = useTexts();
  const when = useWhen();
  const gpu = things.filter((x) => x.group === "gpu");
  const modal = gpu.find((x) => x.what === "modal");
  const trainer = things.find((x) => x.what === "trainer" && (x.state === "works" || x.state === "slow")); // only what it says now
  const places = (trainer?.numbers.places as { id: string; ready: boolean; running: number }[] | undefined) ?? [];
  const last = state.proof.last;
  return (
    <div className="mc-panel">
      <div className="mc-places">
        {gpu.map((x) => (
          <Card key={x.what} title={t(`machines.what.${x.what}`)}>
            <div className="mc-place__top">
              <PlacePill thing={x} />
              {x.practice && <Pill>{t("machines.alarm.practice")}</Pill>}
              {(x.state === "down" || x.state === "slow") && <StatePill state={x.state} />}
              {x.answered_at && <span className="mc-quiet">{t(x.state === "works" || x.state === "slow" ? "machines.answered" : "machines.last_answer", { at: when(x.answered_at) })}</span>}
            </div>
            <p className="mc-quiet">{t(`machines.gpu.about.${x.what}`)}</p>
            <p>
              <Means thing={x} />
            </p>
            {x.why && <Todo why={x.why} />}
            {x.what === "graphics" && (x.state === "works" || x.state === "slow") && typeof x.numbers.name === "string" && (
              <p>{t("machines.gpu.card", { name: apart(x.numbers.name), percent: num(x.numbers.percent), used: num(x.numbers.used_gb), total: num(x.numbers.total_gb) })}</p>
            )}
          </Card>
        ))}
      </div>
      {modal && line === "fresh" && modal.state !== "not_set_up" && <Runs runs={(modal.numbers.runs as Run[] | undefined) ?? []} />}
      <Card title={t("machines.gpu.proof")}>
        <p className="mc-quiet">{t("machines.gpu.proof_about")}</p>
        {state.proof.running ? (
          <Progress label={t("machines.gpu.proof_running")} />
        ) : last ? (
          <div className="mc-place__top">
            <Pill kind={last.nothing_runs === true ? "good" : last.nothing_runs === false ? "bad" : "warning"}>
              {last.nothing_runs === true
                ? t("machines.gpu.nothing_runs", { at: when(last.at.replace(" ", "T")) })
                : last.nothing_runs === false
                  ? t("machines.gpu.something_runs", { apps: num(last.apps), containers: num(last.containers), at: when(last.at.replace(" ", "T")) })
                  : t("machines.gpu.proof_failed", { at: when(last.at.replace(" ", "T")) })}
            </Pill>
            {last.practice && <Pill>{t("machines.gpu.practice_proof")}</Pill>}
          </div>
        ) : (
          <p>{t("machines.gpu.proof_never")}</p>
        )}
        <div>
          <Button icon="signal" onClick={look} disabled={busy || state.proof.running || line !== "fresh"}>
            {t("machines.gpu.proof_ask")}
          </Button>
        </div>
      </Card>
      <Card title={t("machines.gpu.places")}>
        {places.length ? (
          <Table
            title={t("machines.gpu.places")}
            rows={places}
            rowKey={(p) => p.id}
            columns={[
              { title: t("machines.gpu.place"), cell: (p) => t(`machines.place.${p.id}`) },
              { title: t("machines.gpu.ready"), cell: (p) => <Pill kind={p.ready ? "good" : "info"}>{p.ready ? t("machines.gpu.yes") : t("machines.gpu.no")}</Pill> },
              { title: t("machines.gpu.at_work"), number: true, cell: (p) => p.running },
            ]}
          />
        ) : (
          <Empty title={t("machines.gpu.trainer_off")} />
        )}
      </Card>
    </div>
  );
}

function Runs({ runs }: { runs: Run[] }) {
  const { t } = useTexts();
  const when = useWhen();
  const minutes = (s: number | null) => Math.round((s ?? 0) / 60);
  return (
    <Card title={t("machines.gpu.runs")}>
      {runs.length ? (
        <ul className="mc-list">
          {runs.map((r, i) => (
            <li key={`${r.id}${i}`}>
              <Pill kind={r.over ? "bad" : "info"}>{r.step}</Pill>
              <span>
                {r.over
                  ? t("machines.gpu.run_over", { step: r.step, at: r.began ? when(r.began) : "–", limit: minutes(r.limit) })
                  : t("machines.gpu.run", { step: r.step, at: r.began ? when(r.began) : "–", minutes: minutes(r.seconds), limit: minutes(r.limit) })}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p>{t("machines.gpu.none")}</p>
      )}
    </Card>
  );
}

function ThisPc({ things }: { things: Thing[] }) {
  const { t, language } = useTexts();
  const when = useWhen();
  const one = (n: number) => new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(n);
  const bar = (x: Thing) => {
    const n = x.numbers;
    if (x.what === "memory") return <Progress label={t("machines.pc.memory", { used: one(num(n.total_gb) - num(n.free_gb)), total: one(num(n.total_gb)) })} value={1 - num(n.free_share)} />;
    if (x.what === "disk") return <Progress label={t("machines.pc.disk", { used: one(num(n.total_gb) - num(n.free_gb)), total: one(num(n.total_gb)) })} value={1 - num(n.free_share)} />;
    return <Progress label={t("machines.pc.processor", { cores: num(n.cores), threads: num(n.threads) || num(n.cores) })} value={num(n.percent) / 100} />;
  };
  return (
    <div className="mc-panel">
      <p className="mc-quiet">{t("machines.pc.about")}</p>
      <div className="mc-places">
        {things.map((x) => (
          <Card key={x.what} title={t(`machines.what.${x.what}`)}>
            <div className="mc-place__top">
              <StateOf thing={x} />
              <span className="mc-quiet">{t("machines.col.since")}: {when(x.since)}</span>
            </div>
            {(x.state === "works" || x.state === "slow" || x.state === "down") && bar(x)}
            <p>{x.why ? t(`machines.why.${x.why}`) : t("machines.pc.fine")}</p>
            {x.why && <Todo why={x.why} />}
          </Card>
        ))}
      </div>
    </div>
  );
}

/** One sum: the one that module 1 counts against its limit, with its parts by name. */
function MoneyCard({ money, ledger, at }: { money: Money; ledger?: Thing; at: string }) {
  const { t, language, date } = useTexts();
  const when = useWhen();
  const dollars = (n: number) => {
    const said = new Intl.NumberFormat(language, { style: "currency", currency: "USD" }).format(n);
    return language === "ar" ? <bdi dir="ltr">{said.replace(/[\u200e\u200f\u061c]/g, "")}</bdi> : said; // else the browser tears "34.00 US$" apart
  };
  const month = money.month ? date(`${money.month}-15T12:00:00`, { month: "long", year: "numeric" }) : "";
  const parts = ([["work", money.work], ["storage", money.storage], ["storage_to_come", money.storage_to_come]] as const).filter(([, n]) => n != null);
  return (
    <div className="mc-panel">
      {money.practice && (
        <Notice kind="info" title={t("machines.money.practice")}>
          <p>{t("machines.money.practice_about")}</p>
        </Notice>
      )}
      <Card title={money.there ? t("machines.money.title", { month }) : t("machines.money.title_plain")}>
        {!money.there ? (
          money.why === "ledger_broken" ? (
            <Notice kind="bad" title={t("machines.why.ledger_broken")}>
              <p>{t("machines.do.ledger_broken")}</p>
            </Notice>
          ) : (
            <Empty title={t(`machines.money.${money.why ?? "no_ledger"}`, { month })} />
          )
        ) : (
          <>
            <dl className="mc-money">
              <div>
                <dt>{t("machines.money.spent")}</dt>
                <dd className="ks-number">{dollars(money.spent ?? 0)}</dd>
              </div>
              {money.left != null && (
                <div>
                  <dt>{t("machines.money.left")}</dt>
                  <dd className="ks-number">{dollars(money.left)}</dd>
                </div>
              )}
            </dl>
            {money.left != null && (
              <p className="mc-quiet">
                {t("machines.money.limit")}: {dollars((money.spent ?? 0) + money.left)}
              </p>
            )}
            {money.share != null && <Progress label={t("machines.money.used")} value={money.share} />}
            <dl className="mc-parts">
              {parts.map(([key, n]) => (
                <div key={key}>
                  <dt>{t(`machines.money.${key}`)}</dt>
                  <dd className="ks-number">{dollars(n!)}</dd>
                </div>
              ))}
            </dl>
            {(money.why === "no_walls" || money.why === "no_storage_price") && <Notice kind="warning" title={t(`machines.money.${money.why}`)} />}
            {(money.why === "near" || money.why === "very_near") && (
              <Notice kind={money.why === "very_near" ? "bad" : "warning"} title={t(`machines.why.${money.why}`)}>
                <p>{t(`machines.do.${money.why}`)}</p>
              </Notice>
            )}
            {!!money.open && <p>{t("machines.money.open", { n: money.open })}</p>}
          </>
        )}
        {money.practice ? (
          <p className="mc-quiet">{t("machines.money.about_practice")}</p>
        ) : (
          <>
            <p className="mc-quiet">{t("machines.money.as_of", { at })} {ledger?.state === "works" ? t("machines.money.about") : ""}</p>
            {money.there && <p className="mc-quiet">{money.bill_at ? t("machines.money.bill_at", { at: when(money.bill_at.replace(" ", "T")) }) : t("machines.money.bill_never")}</p>}
          </>
        )}
      </Card>
    </div>
  );
}

function AlarmList({ turn, changed, standIn, over }: { turn: number; changed: () => void; standIn: boolean; over: number }) {
  const { t } = useTexts();
  const when = useWhen();
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(false);
  const { data, error, again } = useCall<Alarms>(`/machines/alarms?page=${page}&only_open=${open}`);
  const [answering, setAnswering] = useState<Alarm>();
  const [wrong, setWrong] = useState<Refused>();
  useEffect(() => again(), [turn, again]);
  const top = useRef<HTMLDivElement>(null);
  const after = (say: string) => (again(), changed(), tell(say), requestAnimationFrame(() => top.current?.focus())); // the button is gone: the focus goes to the list
  const allOver = () => call("POST", "/machines/alarms/over/seen").then(() => after(t("machines.alarm.all_over_done")), setWrong);
  return (
    <div className="mc-panel">
      <p>{t("machines.alarm.what")}</p>
      <p className="mc-quiet">{t("machines.alarm.kept")}</p>
      {standIn && <p className="mc-quiet">{t("machines.alarm.real_only")}</p>}
      <div className="mc-list__do" ref={top} tabIndex={-1}>
        <Check label={t("machines.alarm.only_open")} checked={open} onChange={(e) => (setOpen(e.currentTarget.checked), setPage(1))} />
        {over > 0 && <Button small onClick={allOver}>{t("machines.alarm.all_over")}</Button>}
      </div>
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
      {!data && !error && <Busy />}
      {data && !data.alarms.length && <Empty title={open ? t("machines.alarm.none_open") : t("machines.alarm.none")} />}
      {data && data.alarms.length > 0 && (
        <>
          <p className="mc-quiet">{t("machines.alarm.count", { n: data.total })}</p>
          <ul className="mc-alarms">
            {data.alarms.map((a) => (
              <li key={a.id} className={`mc-alarm${a.acknowledged_at || a.cleared_at ? " mc-alarm--done" : ""}`}>
                <div className="mc-alarm__top">
                  {a.cleared_at ? <span className="ks-pill mc-over">{t("machines.alarm.over_pill")}</span> : <Pill kind={a.level === "urgent" ? "bad" : "warning"}>{t(`machines.alarm.${a.level}`)}</Pill>}
                  {a.practice && <Pill>{t("machines.alarm.practice")}</Pill>}
                  <h3>{t(`machines.alarm.${a.kind}`, { what: t(`machines.what.${a.about}`) })}</h3>
                </div>
                {a.why && a.kind !== "memory" && a.kind !== "disk" && <p>{t(`machines.why.${a.why}`)}</p>}
                {!a.cleared_at && a.why && <Todo why={a.why} />}
                <p className="mc-quiet">
                  {t("machines.alarm.number", { uid: apart(a.uid) })} · {t("machines.alarm.raised", { at: when(a.raised_at) })} · {a.cleared_at ? t("machines.alarm.over", { at: when(a.cleared_at) }) : t("machines.alarm.still")}
                </p>
                {a.acknowledged_at && <p className="mc-quiet">{t("machines.alarm.done_by", { name: apart(a.acknowledged_by ?? ""), at: when(a.acknowledged_at) })}</p>}
                {a.note && <blockquote dir="auto">{a.note}</blockquote>}
                {!a.acknowledged_at && (
                  <div className="mc-actions">
                    <Button small onClick={() => setAnswering(a)}>{t("machines.alarm.acknowledge")}</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </>
      )}
      <Dialog open={!!answering} title={t("machines.alarm.acknowledge")} onClose={() => setAnswering(undefined)}>
        {answering && <Acknowledge alarm={answering} done={() => (setAnswering(undefined), after(t("machines.alarm.done")))} cancel={() => setAnswering(undefined)} />}
      </Dialog>
    </div>
  );
}

/** What the reader can do about it, always under its own title. */
function Todo({ why }: { why: string }) {
  const { t } = useTexts();
  return (
    <p className="mc-do">
      <b>{t("machines.todo")}</b> {t(`machines.do.${why}`)}
    </p>
  );
}

function Acknowledge({ alarm, done, cancel }: { alarm: Alarm; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const note = String(new FormData(e.currentTarget).get("note") ?? "");
    call("POST", `/machines/alarms/${alarm.id}/acknowledge`, { note }).then(done, setWrong);
  };
  return (
    <form className="ks-form" onSubmit={send}>
      <p>
        <b>{t(`machines.alarm.${alarm.kind}`, { what: t(`machines.what.${alarm.about}`) })}</b>
      </p>
      {alarm.why && <p>{t(`machines.why.${alarm.why}`)}</p>}
      {!alarm.cleared_at && alarm.why && <Todo why={alarm.why} />}
      <TextInput label={t("machines.alarm.note")} name="note" maxLength={500} hint={t("machines.alarm.note_hint")} optional data-first />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit">{t("machines.alarm.acknowledge")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

export const pages: Page[] = [{ path: "/machines", title: "machines.title", roles: ["platform_admin"], menu: { order: 150, icon: "signal" }, view: Servers }];
