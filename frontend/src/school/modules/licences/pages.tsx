import { useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { BarChart, Busy, Button, Card, Check, Dialog, Empty, Icon, Notice, PageHead, Pill, Progress, Select, Table, Tabs, TextInput, Wrong, ltr, tell } from "../../kit/ui";
import "./licences.css";

/**
 * Module 12. UAvatar's admin: all schools with their licence, use, health and switches; plans; invoices; the log of this page.
 * The administrator of a school: the own licence, to read. Prices live only in the database; on a PC every amount is practice, in XTS, the code kept for tests.
 */
type State = "none" | "future" | "active" | "ending" | "ended";
interface Licence {
  id: string;
  school_id: string;
  plan_id: string;
  plan_code: string;
  plan_name: string;
  functions: string[];
  hours_month: number | null;
  starts_on: string;
  ends_on: string;
  ended_on: string | null;
  seats: number;
  note: string;
  state: State;
  open_until: string;
}
interface Usage {
  students: number;
  teachers: number;
  classes: number;
  sessions: number;
  minutes: number;
  last_session: string | null;
}
interface School {
  id: string;
  uid: string;
  name: string;
  country: string;
  state: string;
  licence: Licence | null;
  usage: Usage;
  health: string;
  switches_on: number;
  open_invoices: number;
}
interface Plan {
  id: string;
  code: string;
  name: string;
  price: string;
  currency: string;
  functions: string[];
  hours_month: number | null;
  active: boolean;
  schools: number;
}
interface Switch {
  key: string;
  module: number;
  in_plan: boolean;
  guarded: boolean;
  on: boolean;
  allowed_by_plan: boolean;
  waits_for_owner: boolean;
  changed_at: string | null;
}
interface Line {
  kind: "plan" | "extra";
  text: string;
  plan: string;
  seats: number;
  months: number;
  unit: string;
  amount: string;
}
interface Invoice {
  id: string;
  number: string;
  school_id: string;
  school: string;
  licence_id: string;
  issued_on: string;
  period_from: string;
  period_to: string;
  currency: string;
  lines: Line[];
  total: string;
  practice: boolean;
  paid_on: string | null;
  paid_note: string;
  state: "open" | "paid";
  today: string;
}
interface Logged {
  n: number;
  at: string;
  who: string;
  what: string;
  target: string;
  detail: Record<string, unknown>;
  time_zone: string | null;
}
interface Overview {
  schools: School[];
  practice: boolean;
  keep_days: number;
  keep_days_decided: boolean;
  switches: number;
}
interface OneSchool {
  school: School;
  licences: Licence[];
  months: { month: string; sessions: number; minutes: number }[];
  switches: Switch[];
  invoices: Invoice[];
  keep_days: number;
  keep_days_decided: boolean;
  today: string;
}
interface Mine {
  school: string;
  licence: Licence | null;
  students: number;
  minutes: number;
  switches: Switch[];
  invoices: Invoice[];
  practice: boolean;
  keep_days: number;
  keep_days_decided: boolean;
}

const FUNCTIONS = ["quizzes", "reports", "offline", "assistant", "camera", "api"];
const STATE_KIND: Record<State, "good" | "warning" | "bad" | "info"> = { active: "good", ending: "warning", ended: "bad", future: "info", none: "info" };
const HEALTH_KIND: Record<string, "good" | "warning" | "bad" | "info"> = { good: "good", warning: "warning", bad: "bad" };

function useMoney() {
  const { language, t } = useTexts();
  return (value: string | number, currency: string) => {
    if (currency === "XTS") return t("licences.money.practice", { amount: new Intl.NumberFormat(language, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(Number(value)) });
    try {
      return new Intl.NumberFormat(language, { style: "currency", currency }).format(Number(value));
    } catch {
      return `${Number(value).toFixed(2)} ${currency}`;
    }
  };
}

/** "Plan B" (the practice name) in the language of the page; another name with its code. Always kept together. */
function usePlan() {
  const { t } = useTexts();
  return (code: string, name: string) => (name === `Plan ${code}` ? t("licences.plan.called", { code: ltr(code) }) : ltr(`${code} · ${name}`));
}
/** The few words the practice data writes into the database, in the language of the page. */
const PRACTICE: Record<string, string> = { "Practice amount, not a price": "licences.practice.line", "Practice: marked by hand": "licences.practice.marked", "Practice licence": "licences.practice.licence" };
function useSaid() {
  const { t } = useTexts();
  return (text: string) => (PRACTICE[text] ? t(PRACTICE[text]) : text);
}

function StatePill({ state }: { state: State }) {
  const { t } = useTexts();
  return <Pill kind={STATE_KIND[state]}>{t(`licences.state.${state}`)}</Pill>;
}

function Stat({ value, label }: { value: string | number; label: string }) {
  const { language } = useTexts();
  return (
    <div className={`lc-stat ${typeof value === "string" ? "lc-stat--word" : ""}`} role="listitem">
      <b>{typeof value === "number" ? new Intl.NumberFormat(language).format(value) : value}</b>
      <span>{label}</span>
    </div>
  );
}

function Period({ from, to }: { from: string; to: string }) {
  const { date } = useTexts();
  return <span className="lc-number">{`${date(from)} – ${date(to)}`}</span>;
}

/** The form of a plan: new, or a change of one that exists. */
/** While a form sends, its button is busy: a second click sends nothing. */
function useSending() {
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const sending = (work: Promise<unknown>, ok: () => void) => {
    if (busy) return;
    setBusy(true);
    setWrong(undefined);
    work.then(() => (setBusy(false), ok()), (error: Refused) => (setBusy(false), setWrong(error)));
  };
  return { busy, wrong, sending };
}

function PlanForm({ plan, done, cancel }: { plan?: Plan; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const { busy, wrong, sending } = useSending();
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const hours = String(form.get("hours_month") ?? "").trim();
    const body = { code: String(form.get("code")).trim().toUpperCase(), name: form.get("name"), price: String(form.get("price")).replace(",", "."), currency: String(form.get("currency")).trim().toUpperCase(), functions: form.getAll("functions"), hours_month: hours ? Number(hours) : null, active: form.get("active") === "on" };
    sending(plan ? call("PUT", `/licences/plans/${plan.id}`, body) : call("POST", "/licences/plans", body), () => (tell(t("kit.saved")), done()));
  };
  return (
    <form className="ks-form" onSubmit={send}>
      <TextInput label={t("licences.plan.code")} name="code" defaultValue={plan?.code} maxLength={20} pattern="[A-Za-z0-9][A-Za-z0-9_\-]{0,19}" hint={t("licences.plan.code_hint")} data-first />
      <TextInput label={t("licences.plan.name")} name="name" defaultValue={plan?.name} maxLength={80} />
      <TextInput label={t("licences.plan.price")} name="price" inputMode="decimal" defaultValue={plan?.price ?? "0"} pattern="[0-9]+([.,][0-9]{1,2})?" hint={t("licences.plan.price_hint")} />
      <TextInput label={t("licences.plan.currency")} name="currency" defaultValue={plan?.currency ?? "XTS"} maxLength={3} pattern="[A-Za-z]{3}" hint={t("licences.plan.currency_hint")} />
      <TextInput label={t("licences.plan.hours")} name="hours_month" type="number" min={1} max={744} defaultValue={plan?.hours_month ?? ""} optional hint={t("licences.plan.hours_hint")} />
      <fieldset className="lc-functions">
        <legend>{t("licences.plan.functions")}</legend>
        {FUNCTIONS.map((f) => <Check key={f} name="functions" value={f} defaultChecked={plan?.functions.includes(f)} label={t(`licences.switch.${f}`)} />)}
      </fieldset>
      <Check name="active" defaultChecked={plan?.active ?? true} label={t("licences.plan.active")} />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit" busy={busy}>{t("kit.save")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

function Plans({ changed }: { changed: () => void }) {
  const { t } = useTexts();
  const money = useMoney();
  const { data, error, again } = useCall<Plan[]>("/licences/plans");
  const planName = usePlan();
  const [open, setOpen] = useState<Plan | "new">();
  const done = () => (setOpen(undefined), again(), changed());
  return (
    <>
      <div className="ks-row">
        <Button kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("licences.plan.new")}</Button>
      </div>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Table
          title={t("licences.tab.plans")}
          rows={data}
          rowKey={(p) => p.id}
          columns={[
            { title: t("licences.plan.code"), cell: (p) => <b>{p.code}</b> },
            { title: t("licences.plan.name"), cell: (p) => <span dir="auto" className="lc-number">{planName(p.code, p.name)}</span> },
            { title: t("licences.plan.price_short"), cell: (p) => <span className="lc-number">{money(p.price, p.currency)}</span>, number: true },
            { title: t("licences.plan.functions"), cell: (p) => <span className="lc-pills">{p.functions.length ? p.functions.map((f) => <Pill key={f}>{t(`licences.switch.${f}`)}</Pill>) : t("licences.plan.lessons_only")}</span> },
            { title: t("licences.plan.hours_short"), cell: (p) => <span className="lc-number">{p.hours_month === null ? t("licences.plan.no_limit") : t("licences.hours", { n: p.hours_month })}</span>, number: true },
            { title: t("licences.plan.schools"), cell: (p) => p.schools, number: true },
            { title: t("licences.plan.state"), cell: (p) => <Pill kind={p.active ? "good" : "info"}>{t(p.active ? "licences.plan.on" : "licences.plan.off")}</Pill> },
            { title: t("licences.do"), cell: (p) => <Button kind="ghost" small onClick={() => setOpen(p)}>{t("licences.change")}</Button> },
          ]}
        />
      )}
      <Dialog open={!!open} title={open === "new" ? t("licences.plan.new") : t("licences.plan.change", { code: open?.code ?? "" })} onClose={() => setOpen(undefined)}>
        {open && <PlanForm key={open === "new" ? "new" : open.id} plan={open === "new" ? undefined : open} done={done} cancel={() => setOpen(undefined)} />}
      </Dialog>
    </>
  );
}

function PaidForm({ invoice, done, cancel }: { invoice: Invoice; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const { busy, wrong, sending } = useSending();
  const correct = invoice.state === "paid";
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    sending(call(correct ? "PUT" : "POST", `/licences/invoices/${invoice.id}/paid`, { paid_on: form.get("paid_on"), note: form.get("note") }), () => (tell(t("kit.saved")), done()));
  };
  return (
    <form className="ks-form" onSubmit={send}>
      <p>{t(correct ? "licences.invoice.correct_about" : "licences.invoice.paid_about")}</p>
      <TextInput label={t("licences.invoice.paid_on")} name="paid_on" type="date" defaultValue={invoice.paid_on ?? invoice.today} min={invoice.issued_on} max={invoice.today} hint={t("licences.invoice.paid_on_hint")} data-first />
      <TextInput label={t("licences.invoice.paid_note")} name="note" maxLength={200} defaultValue={invoice.paid_note} optional hint={t("licences.invoice.paid_note_hint")} />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit" busy={busy}>{t(correct ? "licences.invoice.correct" : "licences.invoice.mark_paid")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

/** The invoices of all schools, or of one. `admin`: UAvatar may mark them as paid. */
function Invoices({ rows, admin, changed, school = true }: { rows: Invoice[]; admin: boolean; changed?: () => void; school?: boolean }) {
  const { t, date } = useTexts();
  const money = useMoney();
  const [paying, setPaying] = useState<Invoice>();
  if (!rows.length) return <Empty title={t("licences.invoice.none")} />;
  return (
    <>
      <Table
        title={t("licences.tab.invoices")}
        rows={rows}
        rowKey={(i) => i.id}
        columns={[
          { title: t("licences.invoice.number"), cell: (i) => <span className="lc-cell"><a href={link(`/licences/invoice/${i.id}`)} className="lc-number">{i.number}</a>{i.practice && <span className="lc-muted">{t("licences.invoice.practice_short")}</span>}</span> },
          ...(school ? [{ title: t("licences.school"), cell: (i: Invoice) => <span dir="auto">{i.school}</span> }] : []),
          { title: t("licences.invoice.issued"), cell: (i) => date(i.issued_on) },
          { title: t("licences.invoice.period"), cell: (i) => <Period from={i.period_from} to={i.period_to} /> },
          { title: t("licences.invoice.total"), cell: (i) => <span className="lc-number">{money(i.total, i.currency)}</span>, number: true },
          { title: t("licences.invoice.state"), cell: (i) => <Pill kind={i.state === "paid" ? "good" : "warning"}>{i.state === "paid" && i.paid_on ? t("licences.invoice.paid_at", { date: date(i.paid_on) }) : t("licences.invoice.open")}</Pill> },
          {
            title: t("licences.do"),
            cell: (i) => (
              <span className="lc-actions">
                <a className="uav-btn uav-btn--ghost ks-btn--small" href={link(`/licences/invoice/${i.id}`)}>{t("licences.invoice.show")}</a>
                {admin && <Button kind="ghost" small onClick={() => setPaying(i)}>{t(i.state === "open" ? "licences.invoice.mark_paid" : "licences.invoice.correct")}</Button>}
              </span>
            ),
          },
        ]}
      />
      <Dialog open={!!paying} title={t(paying?.state === "paid" ? "licences.invoice.correct_title" : "licences.invoice.mark_paid_title", { number: ltr(paying?.number ?? "") })} onClose={() => setPaying(undefined)}>
        {paying && <PaidForm key={paying.id} invoice={paying} done={() => (setPaying(undefined), changed?.())} cancel={() => setPaying(undefined)} />}
      </Dialog>
    </>
  );
}

function AllInvoices({ changed }: { changed: () => void }) {
  const { data, error, again } = useCall<Invoice[]>("/licences/invoices");
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  return <Invoices rows={data} admin changed={() => (again(), changed())} />;
}

const WHAT = (what: string) => `licences.log.${what.replace(".", "_")}`;
function Log() {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Logged[]>("/licences/log");
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  if (!data.length) return <Empty title={t("licences.log.none")} />;
  const day = (v: unknown) => date(String(v));
  const detail = (d: Record<string, unknown>) =>
    [
      d.key && t(`licences.switch.${d.key}`),
      d.plan_was ? t("licences.log.plan_moved", { from: ltr(String(d.plan_was)), to: ltr(String(d.plan)) }) : d.plan && !String(d.plan).includes("-") && `${t("licences.plan.one")} ${d.plan}`,
      d.number && `${t("licences.invoice.one")} ${ltr(String(d.number))}`,
      d.seats_was ? t("licences.log.seats_moved", { from: Number(d.seats_was), to: Number(d.seats) }) : d.seats && t("licences.seats_n", { n: Number(d.seats) }),
      d.end_was ? t("licences.log.end_moved", { from: day(d.end_was), to: day(d.end) }) : d.starts_on && d.ends_on && `${day(d.starts_on)} – ${day(d.ends_on)}`,
      d.reopened && t("licences.log.reopened"),
      d.paid_was ? t("licences.log.paid_moved", { from: day(d.paid_was), to: day(d.paid_on) }) : d.paid_on && t("licences.invoice.paid_at", { date: day(d.paid_on) }),
      d.code,
    ]
      .filter(Boolean)
      .join(" · ");
  return (
    <Table
      title={t("licences.tab.log")}
      rows={data}
      rowKey={(e) => String(e.n)}
      columns={[
        { title: t("licences.log.when"), cell: (e) => <span className="lc-number">{date(e.at, { dateStyle: "medium", timeStyle: "short", timeZone: e.time_zone ?? undefined })}</span> },
        { title: t("licences.log.who"), cell: (e) => <span dir="auto">{e.who}</span> },
        { title: t("licences.log.what"), cell: (e) => t(WHAT(e.what)) },
        { title: t("licences.log.target"), cell: (e) => <span dir="auto">{e.target}</span> },
        { title: t("licences.log.detail"), cell: (e) => <span dir="auto">{detail(e.detail) || "–"}</span> },
      ]}
    />
  );
}

function Schools({ rows, switches }: { rows: School[]; switches: number }) {
  const { t, date } = useTexts();
  const planName = usePlan();
  if (!rows.length) return <Empty />;
  return (
    <Table
      title={t("licences.tab.schools")}
      rows={rows}
      rowKey={(s) => s.id}
      columns={[
        { title: t("licences.school"), cell: (s) => <span className="lc-cell"><a href={link(`/licences/school/${s.id}`)} dir="auto">{s.name}</a><span className="lc-muted lc-number">{s.uid}</span></span> },
        { title: t("licences.plan.one"), cell: (s) => (s.licence ? <span dir="auto" className="lc-number">{planName(s.licence.plan_code, s.licence.plan_name)}</span> : "–") },
        { title: t("licences.until"), cell: (s) => <span className="lc-cell"><StatePill state={s.licence?.state ?? "none"} />{s.licence && <span className="lc-muted">{date(s.licence.ended_on ?? s.licence.ends_on)}</span>}</span> },
        { title: t("licences.seats"), cell: (s) => <span className="lc-number">{s.licence ? t("licences.of", { a: s.usage.students, b: s.licence.seats }) : s.usage.students}</span>, number: true },
        { title: t("licences.lessons_month"), cell: (s) => s.usage.sessions, number: true },
        { title: t("licences.health"), cell: (s) => <Pill kind={HEALTH_KIND[s.health] ?? "info"}>{t(`licences.health.${s.health}`)}</Pill> },
        { title: t("licences.switched_on"), cell: (s) => <span className="lc-number">{t("licences.of", { a: s.switches_on, b: switches })}</span>, number: true },
        { title: t("licences.do"), cell: (s) => <a className="uav-btn uav-btn--ghost ks-btn--small" href={link(`/licences/school/${s.id}`)}>{t("licences.open")}</a> },
      ]}
    />
  );
}

/** UAvatar's own page: all schools side by side. */
function Platform() {
  const { t } = useTexts();
  const { data, error, again } = useCall<Overview>("/licences/overview");
  const [tab, setTab] = useState<"schools" | "plans" | "invoices" | "log">("schools");
  const schools = data?.schools ?? [];
  const running = schools.filter((s) => s.licence && ["active", "ending"].includes(s.licence.state));
  const seats = running.reduce((n, s) => n + (s.licence?.seats ?? 0), 0);
  return (
    <>
      <div className="lc-head">
        <span className="uav-eyebrow">{t("licences.eyebrow")}</span>
        <PageHead title={t("licences.title")} text={t("licences.about")} />
        {data?.practice && <Notice title={t("licences.practice.title")}>{t("licences.practice.text")}</Notice>}
      </div>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <>
          <div className="lc-stats" role="list">
            <Stat value={schools.length} label={t("licences.stat.schools")} />
            <Stat value={running.length} label={t("licences.stat.running")} />
            <Stat value={t("licences.of", { a: running.reduce((n, s) => n + s.usage.students, 0), b: seats })} label={t("licences.stat.seats")} />
            <Stat value={schools.reduce((n, s) => n + s.usage.sessions, 0)} label={t("licences.stat.lessons")} />
            <Stat value={schools.reduce((n, s) => n + s.open_invoices, 0)} label={t("licences.stat.open_invoices")} />
          </div>
          <Tabs
            label={t("licences.title")}
            at={tab}
            onAt={setTab}
            tabs={[
              { id: "schools", label: t("licences.tab.schools"), panel: <Schools rows={schools} switches={data.switches} /> },
              { id: "plans", label: t("licences.tab.plans"), panel: tab === "plans" && <Plans changed={again} /> },
              { id: "invoices", label: t("licences.tab.invoices"), panel: tab === "invoices" && <AllInvoices changed={again} /> },
              { id: "log", label: t("licences.tab.log"), panel: tab === "log" && <Log /> },
            ]}
          />
        </>
      )}
    </>
  );
}

function LicenceForm({ school, today, licence, done, cancel }: { school: string; today: string; licence?: Licence; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const { data: plans } = useCall<Plan[]>("/licences/plans");
  const { busy, wrong, sending } = useSending();
  const planName = usePlan();
  if (!plans) return <Busy />;
  const active = plans.filter((p) => p.active || p.id === licence?.plan_id);
  if (!active.length) return <Notice kind="warning" title={t("licences.licence.no_plans")} />;
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.currentTarget));
    if (!licence) return sending(call("POST", "/licences/licences", { ...form, school_id: school, seats: Number(form.seats) }), () => (tell(t("kit.saved")), done()));
    // only what was changed: other seats never touch the end, and an end that stays as it is does not open a licence that was ended by hand
    const body = {
      ...(form.plan_id !== licence.plan_id && { plan_id: form.plan_id }),
      ...(form.ends_on !== (licence.ended_on ?? licence.ends_on) && { ends_on: form.ends_on }),
      ...(Number(form.seats) !== licence.seats && { seats: Number(form.seats) }),
    };
    if (!Object.keys(body).length) return done();
    sending(call("PATCH", `/licences/licences/${licence.id}`, body), () => (tell(t("kit.saved")), done()));
  };
  return (
    <form className="ks-form" onSubmit={send}>
      <Select label={t("licences.plan.one")} name="plan_id" defaultValue={licence?.plan_id} options={active.map((p) => ({ value: p.id, label: planName(p.code, p.name) }))} data-first />
      {!licence && <TextInput label={t("licences.licence.from")} name="starts_on" type="date" defaultValue={today} />}
      <TextInput label={t("licences.licence.until")} name="ends_on" type="date" defaultValue={licence ? licence.ended_on ?? licence.ends_on : undefined} hint={licence?.ended_on ? t("licences.licence.reopen_hint") : undefined} />
      <TextInput label={t("licences.seats")} name="seats" type="number" min={1} max={1000000} defaultValue={licence?.seats ?? 30} hint={t("licences.licence.seats_hint")} />
      {!licence && <TextInput label={t("licences.licence.note")} name="note" maxLength={300} optional />}
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit" busy={busy}>{t("kit.save")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

function InvoiceForm({ licence, done, cancel }: { licence: Licence; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const planName = usePlan();
  const { busy, wrong, sending } = useSending();
  const send = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = String(form.get("text") ?? "").trim(), amount = String(form.get("amount") ?? "").trim().replace(",", ".");
    const body = { licence_id: licence.id, period_from: form.get("period_from"), period_to: form.get("period_to"), extra: text && amount ? [{ text, amount }] : [] };
    sending(call("POST", "/licences/invoices", body), () => (tell(t("licences.invoice.issued_told")), done()));
  };
  return (
    <form className="ks-form" onSubmit={send}>
      <p>{t("licences.invoice.new_about", { plan: planName(licence.plan_code, licence.plan_name), seats: licence.seats })}</p>
      <TextInput label={t("licences.invoice.from")} name="period_from" type="date" defaultValue={licence.starts_on} data-first />
      <TextInput label={t("licences.invoice.to")} name="period_to" type="date" defaultValue={licence.ended_on ?? licence.ends_on} />
      <TextInput label={t("licences.invoice.extra_text")} name="text" maxLength={120} optional hint={t("licences.invoice.extra_hint")} />
      <TextInput label={t("licences.invoice.extra_amount")} name="amount" inputMode="decimal" pattern="[0-9]+([.,][0-9]{1,2})?" optional />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit" busy={busy}>{t("licences.invoice.issue")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

function Switches({ rows, school, changed }: { rows: Switch[]; school?: string; changed?: () => void }) {
  const { t, date } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const flip = (s: Switch) => call("PUT", `/licences/schools/${school}/switches/${s.key}`, { on: !s.on }).then(() => (setWrong(undefined), tell(t(s.on ? "licences.switch.told_off" : "licences.switch.told_on", { name: t(`licences.switch.${s.key}`) })), changed?.()), setWrong);
  return (
    <>
      <Wrong error={wrong} />
      <ul className="lc-switches">
        {rows.map((s) => (
          <li key={s.key}>
            <div>
              <b>{t(`licences.switch.${s.key}`)}</b>
              <span className="lc-muted">{t(`licences.switch.${s.key}.about`)}</span>
              {!s.allowed_by_plan && <span className="lc-muted">{t("licences.switch.not_in_plan")}</span>}
              {school && s.waits_for_owner && <span className="lc-muted">{t("licences.switch.waits_for_owner")}</span>}
              {s.changed_at && <span className="lc-muted">{t("licences.switch.changed", { date: date(s.changed_at) })}</span>}
            </div>
            <span className="lc-actions">
              <Pill kind={s.on ? "good" : "info"}>{t(s.on ? "licences.switch.is_on" : "licences.switch.is_off")}</Pill>
              {school && (
                <Button small kind={s.on ? "secondary" : "primary"} disabled={!s.on && (!s.allowed_by_plan || s.waits_for_owner)} onClick={() => flip(s)} aria-label={t(s.on ? "licences.switch.off_named" : "licences.switch.on_named", { name: t(`licences.switch.${s.key}`) })}>
                  {t(s.on ? "licences.switch.off" : "licences.switch.on")}
                </Button>
              )}
            </span>
          </li>
        ))}
      </ul>
    </>
  );
}

/** How long old data stays open: the owner decides it. Until then the page says that its number is the practice stand-in, never a fact. */
function Facts({ licence, keep, decided }: { licence: Licence; keep: number; decided: boolean }) {
  const { t, date } = useTexts();
  const planName = usePlan();
  return (
    <dl className="lc-facts">
      <dt>{t("licences.plan.one")}</dt>
      <dd dir="auto">{planName(licence.plan_code, licence.plan_name)}</dd>
      <dt>{t("licences.licence.time")}</dt>
      <dd><Period from={licence.starts_on} to={licence.ended_on ?? licence.ends_on} /></dd>
      <dt>{t("licences.licence.state")}</dt>
      <dd><StatePill state={licence.state} /></dd>
      <dt>{t("licences.seats")}</dt>
      <dd className="lc-number">{licence.seats}</dd>
      <dt>{t("licences.plan.hours_short")}</dt>
      <dd>{licence.hours_month === null ? t("licences.plan.no_limit") : t("licences.hours", { n: licence.hours_month })}</dd>
      {licence.state === "ended" && (
        <>
          <dt>{t("licences.licence.open_until")}</dt>
          <dd>{t(decided ? "licences.licence.open_until_text" : "licences.licence.open_until_stand_in", { date: date(licence.open_until), n: keep })}</dd>
        </>
      )}
    </dl>
  );
}

/** One school: its licence and history, its use month by month, its switches and its invoices. */
function OneSchoolPage({ params }: { params: Record<string, string> }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<OneSchool>(`/licences/schools/${params.id}`);
  const [open, setOpen] = useState<"new" | "change" | "end">();
  const [billing, setBilling] = useState<Licence>();
  const [wrong, setWrong] = useState<Refused>();
  const planName = usePlan();
  const said = useSaid();
  const close = () => (setOpen(undefined), setBilling(undefined));
  const done = () => (close(), again());
  if (error || !data) return error ? (<><a className="lc-back" href={link("/licences")}><Icon name="compass" size={18} />{t("licences.back")}</a><Wrong error={error} again={again} /></>) : <Busy />;
  const { school, licences } = data;
  const now = school.licence;
  const running = now && ["active", "ending"].includes(now.state);
  const month = (m: string) => new Intl.DateTimeFormat(document.documentElement.lang, { month: "short", year: "numeric" }).format(new Date(`${m}T00:00:00`));
  const end = () => call("PATCH", `/licences/licences/${now!.id}`, { end_today: true }).then(() => (tell(t("licences.licence.ended_told")), done()), setWrong);
  return (
    <>
      <div className="lc-head">
        <a className="lc-back" href={link("/licences")}><Icon name="compass" size={18} />{t("licences.back")}</a>
        <PageHead title={school.name} text={t("licences.school_about", { uid: ltr(school.uid), country: school.country })}>
          {now && <Button kind="primary" icon="plus" onClick={() => setBilling(now)}>{t("licences.invoice.new")}</Button>}
        </PageHead>
      </div>
      <div className="lc-stats" role="list">
        <Stat value={school.usage.students} label={t("licences.stat.students")} />
        <Stat value={school.usage.teachers} label={t("licences.stat.teachers")} />
        <Stat value={school.usage.classes} label={t("licences.stat.classes")} />
        <Stat value={school.usage.sessions} label={t("licences.lessons_month")} />
        <Stat value={t("licences.hours", { n: Math.round(school.usage.minutes / 6) / 10 })} label={t("licences.stat.hours_month")} />
        <Stat value={t(`licences.health.${school.health}`)} label={t("licences.health")} />
      </div>
      <Wrong error={wrong} />
      <div className="lc-two">
        <Card title={t("licences.licence.title")}>
          {now ? <Facts licence={now} keep={data.keep_days} decided={data.keep_days_decided} /> : <Notice kind="warning" title={t("licences.licence.none")}>{t("licences.licence.none_text")}</Notice>}
          {now && now.state === "ended" && <Notice kind="bad" title={t("licences.licence.ended_title")}>{t("licences.licence.ended_text")}</Notice>}
          {now && now.state === "ending" && <Notice kind="warning" title={t("licences.licence.ending_title")}>{t("licences.licence.ending_text")}</Notice>}
          <div className="lc-actions">
            {now && <Button icon="again" onClick={() => setOpen("change")}>{t("licences.licence.change")}</Button>}
            <Button icon="plus" onClick={() => setOpen("new")}>{t("licences.licence.new")}</Button>
            {running && <Button kind="danger" onClick={() => setOpen("end")}>{t("licences.licence.end")}</Button>}
          </div>
        </Card>
        <Card title={t("licences.use.title")}>
          <BarChart title={t("licences.use.chart")} rows={data.months.map((m) => ({ label: month(m.month), value: m.sessions }))} label={t("licences.use.month")} value={t("licences.use.lessons")} />
          <p className="lc-muted">{school.usage.last_session ? t("licences.use.last", { date: date(school.usage.last_session) }) : t("licences.use.never")}</p>
          <p className="lc-muted">{t("licences.use.counts_only")}</p>
        </Card>
      </div>
      <Card title={t("licences.switch.title")}>
        <p className="lc-muted">{t("licences.switch.about")}</p>
        <Switches rows={data.switches} school={school.id} changed={again} />
      </Card>
      <Card title={t("licences.tab.invoices")}>
        <Invoices rows={data.invoices} admin school={false} changed={again} />
      </Card>
      <Card title={t("licences.licence.history")}>
        <Table
          title={t("licences.licence.history")}
          rows={licences}
          rowKey={(l) => l.id}
          columns={[
            { title: t("licences.plan.one"), cell: (l) => <span dir="auto" className="lc-number">{planName(l.plan_code, l.plan_name)}</span> },
            { title: t("licences.licence.time"), cell: (l) => <Period from={l.starts_on} to={l.ended_on ?? l.ends_on} /> },
            { title: t("licences.seats"), cell: (l) => l.seats, number: true },
            { title: t("licences.licence.state"), cell: (l) => <StatePill state={l.state} /> },
            { title: t("licences.licence.note"), cell: (l) => <span dir="auto">{l.note ? said(l.note) : "–"}</span> },
            { title: t("licences.do"), cell: (l) => <Button kind="ghost" small onClick={() => setBilling(l)}>{t("licences.invoice.this")}</Button> },
          ]}
        />
      </Card>
      <Dialog open={open === "new" || open === "change"} title={t(open === "change" ? "licences.licence.change" : "licences.licence.new")} onClose={close}>
        {(open === "new" || open === "change") && <LicenceForm key={open} school={school.id} today={data.today} licence={open === "change" ? now ?? undefined : undefined} done={done} cancel={close} />}
      </Dialog>
      <Dialog open={open === "end"} title={t("licences.licence.end_title")} onClose={close}>
        <p>{t(data.keep_days_decided ? "licences.licence.end_text" : "licences.licence.end_text_stand_in", { n: data.keep_days })}</p>
        <div className="ks-row">
          <Button kind="danger" onClick={end}>{t("licences.licence.end")}</Button>
          <Button onClick={close} data-first>{t("kit.cancel")}</Button>
        </div>
      </Dialog>
      <Dialog open={!!billing} title={t("licences.invoice.new")} onClose={close}>
        {billing && <InvoiceForm key={billing.id} licence={billing} done={done} cancel={close} />}
      </Dialog>
    </>
  );
}

/** One invoice, ready for paper. Until module 6 makes PDFs, the browser prints it (and can save it as PDF). */
function InvoicePage({ params, me }: { params: Record<string, string>; me: Me }) {
  const { t, date } = useTexts();
  const money = useMoney();
  const { data, error, again } = useCall<Invoice>(`/licences/invoices/${params.id}`);
  const platform = me.roles.includes("platform_admin");
  const back = platform ? "/licences" : "/licences/mine";
  const backText = t(platform ? "licences.back" : "licences.back_mine");
  const planName = usePlan();
  const said = useSaid();
  if (error || !data) return error ? (<><a className="lc-back" href={link(back)}><Icon name="compass" size={18} />{backText}</a><Wrong error={error} again={again} /></>) : <Busy />;
  const [code, ...name] = (data.lines.find((l) => l.kind === "plan")?.plan ?? "").split(" ");
  const line = (l: Line) =>
    l.kind === "plan" ? t("licences.invoice.plan_line", { plan: planName(code, name.join(" ")), seats: t("licences.seats_n", { n: l.seats }), months: t("licences.months_n", { n: l.months }) }) : said(l.text);
  return (
    <>
      <div className="lc-head lc-noprint">
        <a className="lc-back" href={link(platform ? `/licences/school/${data.school_id}` : back)}><Icon name="compass" size={18} />{t(platform ? "licences.back_school" : "licences.back_mine", { school: data.school })}</a>
        <PageHead title={t("licences.invoice.title", { number: ltr(data.number) })} text={t("licences.invoice.print_about")}>
          <Button kind="primary" onClick={() => window.print()}>{t("licences.invoice.print")}</Button>
        </PageHead>
      </div>
      <section className="ks-card lc-invoice">
          {data.practice && <Notice kind="warning" title={t("licences.invoice.practice_title")}>{t("licences.invoice.practice_text")}</Notice>}
          <div className="lc-invoice__top">
            <div>
              <h2>{t("licences.invoice.title", { number: ltr(data.number) })}</h2>
              <p className="lc-muted">{t("licences.invoice.from_us")}</p>
            </div>
            <dl className="lc-facts">
              <dt>{t("licences.invoice.to_school")}</dt>
              <dd dir="auto">{data.school}</dd>
              <dt>{t("licences.invoice.issued")}</dt>
              <dd>{date(data.issued_on)}</dd>
              <dt>{t("licences.invoice.period")}</dt>
              <dd><Period from={data.period_from} to={data.period_to} /></dd>
              <dt>{t("licences.invoice.state")}</dt>
              <dd>{data.paid_on ? t("licences.invoice.paid_at", { date: date(data.paid_on) }) : t("licences.invoice.open")}</dd>
            </dl>
          </div>
          <Table
            title={t("licences.invoice.lines")}
            rows={data.lines.map((l, i) => ({ ...l, i }))}
            rowKey={(l) => String(l.i)}
            columns={[
              { title: t("licences.invoice.what"), cell: (l) => <span dir="auto">{line(l)}</span> },
              { title: t("licences.invoice.unit"), cell: (l) => (l.kind === "plan" ? <span className="lc-number">{money(l.unit, data.currency)}</span> : "–"), number: true },
              { title: t("licences.invoice.amount"), cell: (l) => <span className="lc-number">{money(l.amount, data.currency)}</span>, number: true },
            ]}
          />
          <div className="lc-total">
            <span>{t("licences.invoice.total")}</span>
            <span className="lc-number">{money(data.total, data.currency)}</span>
          </div>
          {data.paid_note && <p className="lc-muted" dir="auto">{said(data.paid_note)}</p>}
          <p className="lc-muted">{t(data.paid_on && !data.practice ? "licences.invoice.no_company" : "licences.invoice.numbers")}</p>
      </section>
    </>
  );
}

/** The administrator of a school: the own licence, to read. */
function MyLicence() {
  const { t } = useTexts();
  const { data, error, again } = useCall<Mine>("/licences/mine");
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  const l = data.licence;
  return (
    <>
      <div className="lc-head">
        <PageHead title={t("licences.mine.title")} text={t("licences.mine.about", { school: data.school })} />
        {data.practice && <Notice title={t("licences.practice.title")}>{t("licences.mine.practice")}</Notice>}
      </div>
      {l?.state === "ended" && <Notice kind="bad" title={t("licences.licence.ended_title")}>{t("licences.mine.ended_text")}</Notice>}
      {l?.state === "ending" && <Notice kind="warning" title={t("licences.licence.ending_title")}>{t("licences.mine.ending_text")}</Notice>}
      <div className="lc-two">
        <Card title={t("licences.licence.title")}>
          {l ? <Facts licence={l} keep={data.keep_days} decided={data.keep_days_decided} /> : <Notice title={t("licences.mine.none")}>{t("licences.mine.none_text")}</Notice>}
        </Card>
        <Card title={t("licences.mine.use")}>
          {l ? <Progress label={t("licences.seats")} value={data.students} max={l.seats} hint={t("licences.mine.seats_used", { a: data.students, b: l.seats })} /> : <p>{t("licences.mine.students", { n: data.students })}</p>}
          {l && l.hours_month !== null ? (
            <Progress label={t("licences.stat.hours_month")} value={data.minutes} max={l.hours_month * 60} hint={t("licences.mine.hours_used", { a: Math.round(data.minutes / 6) / 10, b: l.hours_month })} />
          ) : (
            <p>{t("licences.mine.hours_free", { a: Math.round(data.minutes / 6) / 10 })}</p>
          )}
        </Card>
      </div>
      <Card title={t("licences.mine.switches")}>
        <p className="lc-muted">{t("licences.mine.switches_about")}</p>
        <Switches rows={data.switches} />
      </Card>
      <Card title={t("licences.tab.invoices")}>
        <Invoices rows={data.invoices} admin={false} school={false} />
      </Card>
    </>
  );
}

export const pages: Page[] = [
  { path: "/licences", title: "licences.title", roles: ["platform_admin"], menu: { order: 120, icon: "layout" }, view: Platform },
  { path: "/licences/school/:id", title: "licences.school_title", roles: ["platform_admin"], view: OneSchoolPage },
  { path: "/licences/invoice/:id", title: "licences.invoice.page", roles: ["platform_admin", "school_admin"], view: InvoicePage },
  { path: "/licences/mine", title: "licences.mine.title", roles: ["school_admin"], menu: { order: 121, icon: "layout" }, view: MyLicence },
];
