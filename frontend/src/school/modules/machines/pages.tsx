import { useEffect, useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { BarChart, Busy, Button, Card, Check, Dialog, Empty, Notice, PageHead, Pager, Pill, Progress, Table, Tabs, tell, TextInput, Wrong } from "../../kit/ui";
import "./machines.css";

/** Module 15, task 15.1: "Servers and GPUs", for UAvatar's own admin. It only looks; the service never starts, stops or changes a machine from here. */
type StateWord = "works" | "slow" | "down" | "not_set_up";
interface Thing {
  what: string;
  group: "school" | "module1" | "gpu" | "pc";
  state: StateWord;
  why: string;
  since: string;
  checked_at: string;
  numbers: Record<string, unknown>;
}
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
  this_month?: boolean;
  spent?: number;
  left?: number | null;
  share?: number | null;
  open?: number;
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
  alarms: { open: number; unread: number; urgent: number };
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
  read_at: string | null;
  read_by: string | null;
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
  step: string;
  began: string | null;
  seconds: number | null;
  limit: number;
  over: boolean;
}
type TabId = "services" | "gpus" | "pc" | "money" | "alarms";

const KIND: Record<StateWord, "good" | "warning" | "bad" | "info"> = { works: "good", slow: "warning", down: "bad", not_set_up: "info" };
const num = (v: unknown) => (typeof v === "number" ? v : 0);

function useWhen() {
  const { date } = useTexts();
  return (at: string) => date(at, { dateStyle: "medium", timeStyle: "short" });
}

function StatePill({ state }: { state: StateWord }) {
  const { t } = useTexts();
  return <Pill kind={KIND[state]}>{t(`machines.state.${state}`)}</Pill>;
}

const PLACE_KIND: Record<string, "good" | "warning" | "info"> = { running: "warning", connected: "good", not_connected: "info" };
/** A place for GPUs says honestly: not connected, connected or running. Running costs money, so it is never green. */
function PlacePill({ place }: { place: string }) {
  const { t } = useTexts();
  return <Pill kind={PLACE_KIND[place] ?? "info"}>{t(`machines.place_state.${place}`)}</Pill>;
}

function Servers() {
  const { t } = useTexts();
  const when = useWhen();
  const { data, error, again } = useCall<State>("/machines/state");
  const [shown, setShown] = useState<State>();
  const [tab, setTab] = useState<TabId>("services");
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const [alarmsTurn, setAlarmsTurn] = useState(0);
  const state = shown ?? data;

  useEffect(() => setShown(data), [data]);
  // a look every minute while the page is open, every two seconds while Modal's lists are being looked at
  useEffect(() => {
    const every = window.setInterval(again, state?.proof.running ? 2000 : 60000);
    return () => window.clearInterval(every);
  }, [again, state?.proof.running]);

  const check = (proof = false) => {
    setBusy(true);
    setWrong(undefined);
    call<State>("POST", "/machines/check", { proof })
      .then((s) => (setShown(s), setAlarmsTurn((n) => n + 1), proof || tell(t("machines.checked"))), setWrong)
      .finally(() => setBusy(false));
  };

  if (!state) return error ? <Wrong error={error} again={again} /> : <Busy />;
  const things = state.things;
  const attention = things.filter((x) => x.state === "slow" || x.state === "down").length;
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
          <span>{t("machines.looks_only")}</span> <span>{state.checked_at ? t("machines.last_look", { at: when(state.checked_at) }) : t("machines.never")}</span>
        </p>
      </div>
      <Wrong error={wrong} />
      <div className="mc-stats" role="list">
        <Stat n={things.filter((x) => x.state === "works").length} label={t("machines.stat.works")} />
        <Stat n={attention} label={t("machines.stat.attention")} kind={attention ? "warning" : undefined} />
        <Stat n={state.alarms.open} label={t("machines.stat.alarms")} kind={state.alarms.urgent ? "bad" : undefined} />
        <Stat n={state.alarms.unread} label={t("machines.stat.unread")} />
      </div>
      {state.alarms.urgent > 0 && tab !== "alarms" && (
        <Notice kind="bad" title={state.alarms.urgent === 1 ? t("machines.urgent_one") : t("machines.urgent", { n: state.alarms.urgent })}>
          <Button small onClick={() => setTab("alarms")}>{t("machines.show_alarms")}</Button>
        </Notice>
      )}
      <Tabs<TabId>
        label={t("machines.tabs")}
        at={tab}
        onAt={setTab}
        tabs={[
          { id: "services", label: t("machines.tab.services"), panel: <Services state={state} /> },
          { id: "gpus", label: t("machines.tab.gpus"), panel: <Gpus state={state} busy={busy} look={() => check(true)} /> },
          { id: "pc", label: t("machines.tab.pc"), panel: <ThisPc things={things.filter((x) => x.group === "pc")} /> },
          { id: "money", label: t("machines.tab.money"), panel: <MoneyCard money={state.money} /> },
          { id: "alarms", label: `${t("machines.tab.alarms")}${state.alarms.open ? ` (${state.alarms.open})` : ""}`, panel: <AlarmList turn={alarmsTurn} changed={changed} /> },
        ]}
      />
    </>
  );
}

function Stat({ n, label, kind }: { n: number; label: string; kind?: "warning" | "bad" }) {
  const { language } = useTexts();
  return (
    <div className={`mc-stat${kind ? ` mc-stat--${kind}` : ""}`} role="listitem">
      <b>{new Intl.NumberFormat(language).format(n)}</b>
      <span>{label}</span>
    </div>
  );
}

function Services({ state }: { state: State }) {
  const { t, language } = useTexts();
  const when = useWhen();
  const percent = (share: number) => new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 1 }).format(share);
  const known = new Map(state.availability.map((a) => [a.what, a]));
  const groups = (["school", "module1"] as const).map((g) => ({ g, rows: state.things.filter((x) => x.group === g) }));
  const bars = state.things.filter((x) => known.get(x.what)?.share != null && x.group !== "pc").map((x) => ({ label: t(`machines.what.${x.what}`), value: Math.round(known.get(x.what)!.share! * 1000) / 10 }));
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
              { title: t("machines.col.state"), cell: (x) => <StatePill state={x.state} /> },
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
      {ms !== undefined && <span className="mc-quiet"> {t("machines.ms", { n: new Intl.NumberFormat(language).format(ms) })}</span>}
    </span>
  );
}

function Gpus({ state, busy, look }: { state: State; busy: boolean; look: () => void }) {
  const { t } = useTexts();
  const when = useWhen();
  const gpu = state.things.filter((x) => x.group === "gpu");
  const modal = gpu.find((x) => x.what === "modal");
  const trainer = state.things.find((x) => x.what === "trainer");
  const places = (trainer?.numbers.places as { id: string; ready: boolean; running: number }[] | undefined) ?? [];
  const last = state.proof.last;
  return (
    <div className="mc-panel">
      <div className="mc-places">
        {gpu.map((x) => (
          <Card key={x.what} title={t(`machines.what.${x.what}`)}>
            <div className="mc-place__top">
              <PlacePill place={String(x.numbers.place ?? "not_connected")} />
              {(x.state === "down" || x.state === "slow") && <StatePill state={x.state} />}
              <span className="mc-quiet">{t("machines.col.since")}: {when(x.since)}</span>
            </div>
            <p className="mc-quiet">{t(`machines.gpu.about.${x.what}`)}</p>
            <p>
              <Means thing={x} />
            </p>
            {x.why && <p className="mc-do">{t(`machines.do.${x.why}`)}</p>}
            {x.what === "graphics" && x.state !== "not_set_up" && typeof x.numbers.name === "string" && (
              <p>{t("machines.gpu.card", { name: x.numbers.name, percent: num(x.numbers.percent), used: num(x.numbers.used_gb), total: num(x.numbers.total_gb) })}</p>
            )}
          </Card>
        ))}
      </div>
      {modal && modal.state !== "not_set_up" && <Runs runs={(modal.numbers.runs as Run[] | undefined) ?? []} />}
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
          <Button icon="signal" onClick={look} disabled={busy || state.proof.running}>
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
            <li key={`${r.step}${i}`}>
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
    if (x.what === "disk") return <Progress label={t("machines.pc.disk", { free: one(num(n.free_gb)), total: one(num(n.total_gb)) })} value={1 - num(n.free_share)} />;
    return <Progress label={t("machines.pc.processor", { cores: num(n.cores) })} value={num(n.percent) / 100} />;
  };
  return (
    <div className="mc-panel">
      <p className="mc-quiet">{t("machines.pc.about")}</p>
      <div className="mc-places">
        {things.map((x) => (
          <Card key={x.what} title={t(`machines.what.${x.what}`)}>
            <div className="mc-place__top">
              <StatePill state={x.state} />
              <span className="mc-quiet">{t("machines.col.since")}: {when(x.since)}</span>
            </div>
            {bar(x)}
            <p>{x.why ? t(`machines.why.${x.why}`) : t("machines.why.ok")}</p>
            {x.why && <p className="mc-do">{t(`machines.do.${x.why}`)}</p>}
          </Card>
        ))}
      </div>
    </div>
  );
}

function MoneyCard({ money }: { money: Money }) {
  const { t, language } = useTexts();
  const dollars = (n: number) => new Intl.NumberFormat(language, { style: "currency", currency: "USD" }).format(n);
  return (
    <div className="mc-panel">
      {money.practice && (
        <Notice kind="info" title={t("machines.money.practice")}>
          <p>{t("machines.money.practice_about")}</p>
        </Notice>
      )}
      <Card title={t("machines.money.title")}>
        {!money.there ? (
          <Empty title={t("machines.money.no_ledger")} />
        ) : (
          <>
            <div className="mc-money">
              <div>
                <span>{t("machines.money.spent")}</span>
                <b className="ks-number">{dollars(money.spent ?? 0)}</b>
              </div>
              {money.left != null && (
                <div>
                  <span>{t("machines.money.left")}</span>
                  <b className="ks-number">{dollars(money.left)}</b>
                </div>
              )}
            </div>
            {money.share != null && <Progress label={t("machines.money.used")} value={money.share} />}
            {money.why === "no_walls" && <Notice kind="warning" title={t("machines.money.no_walls")} />}
            {(money.why === "near" || money.why === "very_near") && (
              <Notice kind={money.why === "very_near" ? "bad" : "warning"} title={t(`machines.why.${money.why}`)}>
                <p>{t(`machines.do.${money.why}`)}</p>
              </Notice>
            )}
            {!money.this_month && money.month && <p>{t("machines.money.other_month", { month: money.month })}</p>}
            {!!money.open && <p>{t("machines.money.open", { n: money.open })}</p>}
          </>
        )}
        <p className="mc-quiet">{t("machines.money.about")}</p>
      </Card>
    </div>
  );
}

function AlarmList({ turn, changed }: { turn: number; changed: () => void }) {
  const { t } = useTexts();
  const when = useWhen();
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(false);
  const { data, error, again } = useCall<Alarms>(`/machines/alarms?page=${page}&only_open=${open}`);
  const [answering, setAnswering] = useState<Alarm>();
  const [wrong, setWrong] = useState<Refused>();
  useEffect(() => again(), [turn, again]);
  const read = (a: Alarm) => call("POST", `/machines/alarms/${a.id}/read`).then(() => (again(), changed()), setWrong);
  return (
    <div className="mc-panel">
      <p>{t("machines.alarm.what")}</p>
      <p className="mc-quiet">{t("machines.alarm.kept")}</p>
      <Check label={t("machines.alarm.only_open")} checked={open} onChange={(e) => (setOpen(e.currentTarget.checked), setPage(1))} />
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
      {!data && !error && <Busy />}
      {data && !data.alarms.length && <Empty title={open ? t("machines.alarm.none_open") : t("machines.alarm.none")} />}
      {data && data.alarms.length > 0 && (
        <>
          <p className="mc-quiet">{t("machines.alarm.count", { n: data.total })}</p>
          <ul className="mc-alarms">
            {data.alarms.map((a) => (
              <li key={a.id} className={`mc-alarm${a.acknowledged_at ? " mc-alarm--done" : ""}`}>
                <div className="mc-alarm__top">
                  <Pill kind={a.acknowledged_at ? "info" : a.level === "urgent" ? "bad" : "warning"}>{t(`machines.alarm.${a.level}`)}</Pill>
                  {a.practice && <Pill>{t("machines.alarm.practice")}</Pill>}
                  <h3>{t(`machines.alarm.${a.kind}`, { what: t(`machines.what.${a.about}`) })}</h3>
                </div>
                <p>{a.why ? t(`machines.why.${a.why}`) : ""}</p>
                <p className="mc-quiet">
                  {t("machines.alarm.number", { uid: a.uid })} · {t("machines.alarm.raised", { at: when(a.raised_at) })} · {a.cleared_at ? t("machines.alarm.over", { at: when(a.cleared_at) }) : t("machines.alarm.still")}
                </p>
                {a.read_at && a.read_by && !a.acknowledged_at && <p className="mc-quiet">{t("machines.alarm.read_by", { name: a.read_by, at: when(a.read_at) })}</p>}
                {a.acknowledged_at && <p className="mc-quiet">{t("machines.alarm.done_by", { name: a.acknowledged_by ?? "", at: when(a.acknowledged_at) })}</p>}
                {a.note && <blockquote dir="auto">{a.note}</blockquote>}
                {!a.acknowledged_at && (
                  <div className="mc-actions">
                    {!a.read_at && <Button small kind="ghost" onClick={() => read(a)}>{t("machines.alarm.read")}</Button>}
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
        {answering && <Acknowledge alarm={answering} done={() => (setAnswering(undefined), again(), changed(), tell(t("machines.alarm.done")))} cancel={() => setAnswering(undefined)} />}
      </Dialog>
    </div>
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
      <p>{t(`machines.alarm.${alarm.kind}`, { what: t(`machines.what.${alarm.about}`) })}</p>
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
