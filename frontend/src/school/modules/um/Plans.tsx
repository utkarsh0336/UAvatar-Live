import { useState, type FormEvent } from "react";
import { call, useCall } from "../../kit/api";
import { go } from "../../kit/router";
import { Badge, Btn, Cards, Chips, Fold, Line, Lines, Link, Many, Need, None, Note, OnOff, Page, Part, Quiet, Say, Sheet, Tag, useCompact, Views } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong } from "../../kit/ui";
import { daysTo, endOf, Thing, useDo, type Overview, type Plan } from "./bits";

const FUNCTIONS = ["quizzes", "reports", "offline", "assistant", "camera", "api", "avatars"];
type Row = Overview["schools"][number];

/** Canvas "UmPlans": the plans, and the licence of every school. One school's licence is a page of its own address: /um/plans/<school>. */
export function Plans({ params }: { params: Record<string, string> }) {
  const { t, date, language } = useTexts(), phone = useCompact(), n = (v: number) => new Intl.NumberFormat(language).format(v);
  const plans = useCall<Plan[]>("/licences/plans"), money = useCall<Overview>("/licences/overview"), [view, setView] = useState<"plans" | "licences">(params.id ? "licences" : "plans"), [open, setOpen] = useState<Plan | "new">();
  const wrong = plans.error ?? money.error;
  if (wrong && !(plans.data && money.data)) return <Wrong error={wrong} again={() => (plans.again(), money.again())} />;
  if (!plans.data || !money.data) return <Busy />;
  const day = (d: string, year = false) => date(`${d}T12:00:00`, { day: "numeric", month: "long", ...(year && { year: "numeric" }) }), fresh = () => (plans.again(), money.again());
  // the first to end on top; a school without a licence first of all
  const rows = [...money.data.schools].sort((a, b) => (a.licence ? endOf(a.licence) : "").localeCompare(b.licence ? endOf(b.licence) : "") || a.name.localeCompare(b.name));
  const left = (s: Row) => (s.licence ? s.licence.seats - s.usage.students : 0), bills = rows.reduce((sum, s) => sum + s.open_invoices, 0), to = (s: Row) => `/um/plans/${s.id}`;
  const needs = [
    ...rows.filter((s) => !s.licence).map((s) => <Need key={s.id} icon="card" kind="warn" text={t("um.p.none", { school: s.name })} act={t("um.p.give")} href={to(s)} />),
    ...rows.filter((s) => s.licence?.state === "ended").map((s) => <Need key={s.id} icon="pause" kind="off" text={t("um.p.ended", { school: s.name })} act={t("um.p.start")} href={to(s)} />),
    ...rows.filter((s) => s.licence?.state === "ending").map((s) => <Need key={s.id} icon="clock" kind="warn" text={t("um.p.ends", { school: s.name, day: day(endOf(s.licence!)) })} act={t("um.act.renew")} href={to(s)} />),
    ...rows.filter((s) => s.licence?.state === "active" && left(s) <= 5).map((s) => <Need key={s.id} icon="users" kind="warn" text={t("um.p.left", { school: s.name, n: Math.max(0, left(s)) })} act={t("um.p.more")} href={to(s)} />),
    ...(bills ? [<Need key="bills" icon="file" text={t("um.p.bills", { n: bills })} act={t("um.act.look")} href="/licences" />] : []),
  ];
  const one = rows.find((s) => s.id === params.id), hours = (p: Plan) => (p.hours_month ? n(p.hours_month) : "∞");
  const views = <Views label={t("um.p.views")} value={view} set={(v) => (setView(v), params.id && go("/um/plans"))} options={[{ value: "plans", label: t("um.p.plans") }, { value: "licences", label: t("um.p.licences") }]} />;
  const add = view === "plans" && <Btn kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("um.p.new")}</Btn>;
  return (
    <Page title={t("um.plans")} act={phone ? add : <>{views}{add}</>}>
      {phone && views}
      {view === "plans" ? <>
        {plans.data.length ? (
          <Cards n={Math.min(4, Math.max(3, plans.data.length))} grow>
            {plans.data.map((p) => phone
              ? <Thing key={p.id} icon="card" kind={p.active ? "acc" : "off"} name={p.name} sub={!p.active ? t("um.p.off") : `${p.hours_month ? t("um.p.hours_n", { n: p.hours_month }) : t("um.p.hours_all")}${comma()}${t("um.p.functions_n", { n: p.functions.length })}`} onClick={() => setOpen(p)} />
              : <Thing key={p.id} top={() => null} name={p.name} onClick={() => setOpen(p)} sub={p.active ? undefined : t("um.p.off")}
                  foot={<><span className="um-figures"><span><b>{hours(p)}</b>{t("um.p.hours")}</span><span><b>{n(p.functions.length)}</b>{t("um.p.functions")}</span></span><Quiet>{t("um.p.schools", { n: p.schools })}</Quiet></>} />)}
          </Cards>
        ) : <None icon="card" title={t("um.p.no_plans")} act={<Btn kind="primary" icon="plus" onClick={() => setOpen("new")}>{t("um.p.new")}</Btn>} />}
        <Part title={t("um.needs")} right={<Link href="/licences">{t("um.p.books")}</Link>}>{needs.length ? <Cards n={3} gap={12}>{needs.slice(0, 6)}</Cards> : <Note kind="good" title={t("um.p.fine")} />}</Part>
      </> : (
        <Part>
          <div className="sf-card um-list">
            <Lines label={t("um.p.licences")}>
              {rows.map((s) => {
                const l = s.licence, more = !l ? <Tag kind="warn" icon="alert">{t("um.p.no_licence")}</Tag> : l.state === "ended" ? <Tag kind="bad" icon="no">{t("um.p.over")}</Tag> : l.state === "ending" ? <Tag kind="warn" icon="alert">{daysTo(endOf(l)) > 0 ? t("um.p.days", { n: daysTo(endOf(l)) }) : t("um.end.tonight")}</Tag> : null;
                return phone ? <Line key={s.id} name={s.name} sub={l ? `${l.plan_name}${comma()}${day(endOf(l), true)}` : undefined} right={more} href={to(s)} />
                  : <Line key={s.id} name={s.name} href={to(s)} right={<span className="um-cells"><span dir="auto">{l?.plan_name}</span><span>{l && day(endOf(l), true)}</span><span>{more}</span></span>} />;
              })}
            </Lines>
          </div>
          <Link href="/licences">{t("um.p.books")}</Link>
        </Part>
      )}
      {open && <OnePlan plan={open === "new" ? undefined : open} onClose={() => setOpen(undefined)} saved={() => (setOpen(undefined), fresh())} />}
      {one && <Renew key={one.id} row={one} plans={plans.data} onClose={() => go("/um/plans")} saved={() => (go("/um/plans"), fresh())} />}
    </Page>
  );
}

function OnePlan({ plan: p, onClose, saved }: { plan?: Plan; onClose: () => void; saved: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo();
  const [name, setName] = useState(p?.name ?? ""), [hours, setHours] = useState(p?.hours_month ? String(p.hours_month) : ""), [functions, setFunctions] = useState(p?.functions ?? []), [price, setPrice] = useState(p?.price ?? ""), [active, setActive] = useState(p?.active ?? true);
  // the short name in the invoices: made of the name, never asked for
  const code = p?.code ?? (name.normalize("NFKD").toUpperCase().replace(/[^A-Z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 20) || `PLAN-${Date.now().toString(36).toUpperCase()}`);
  const save = (e: FormEvent) => (e.preventDefault(), void run(() => call(p ? "PUT" : "POST", p ? `/licences/plans/${p.id}` : "/licences/plans", { code, name, price: price || "0", currency: p?.currency ?? "XTS", functions, hours_month: hours ? Number(hours) : null, active }), t(p ? "um.saved" : "um.p.made", { plan: name })).then((ok) => ok && saved()));
  return (
    <Sheet title={p?.name ?? t("um.p.new")} sub={p && t("um.p.schools", { n: p.schools })} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" type="submit" form="um-plan" busy={busy}>{t(p ? "um.save" : "um.p.make")}</Btn></>}>
      {no && <Wrong error={no} />}
      <form id="um-plan" className="um-form" onSubmit={save}>
        <div className="um-pair">
          <TextInput label={t("um.f.plan")} value={name} maxLength={80} data-first onChange={(e) => setName(e.target.value)} />
          <TextInput label={t("um.p.hours_field")} type="number" inputMode="numeric" min={1} max={744} optional placeholder={t("um.p.hours_all")} value={hours} onChange={(e) => setHours(e.target.value)} />
        </div>
        <div className="um-ask"><b>{t("um.p.can")}</b><Many label={t("um.p.can")} value={functions} set={setFunctions} options={FUNCTIONS.map((f) => ({ value: f, label: t(`um.can.${f}`) }))} /></div>
        <Lines>
          <Fold icon="card" label={t("um.p.price")} value={price ? `${price} ${p?.currency ?? "XTS"}` : t("um.p.price_open")}><TextInput label={t("um.p.price_field")} type="number" inputMode="decimal" min={0} step="0.01" optional value={price} onChange={(e) => setPrice(e.target.value)} /></Fold>
          {p && <OnOff icon="power" name={t("um.p.offered")} sub={t("um.p.offered_sub")} on={active} set={setActive} />}
        </Lines>
      </form>
    </Sheet>
  );
}

/** These see the class, cost money or open a door: UMaster switches them on by hand, never with the plan. */
const BY_HAND = ["camera", "api"];
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function Renew({ row: s, plans, onClose, saved }: { row: Row; plans: Plan[]; onClose: () => void; saved: () => void }) {
  const { t, date } = useTexts(), l = s.licence, over = !l || l.state === "ended" || l.state === "none", { busy, no, run } = useDo();
  const base = over ? new Date() : new Date(`${endOf(l)}T12:00:00`), year = iso(new Date(base.getFullYear() + 1, base.getMonth(), base.getDate())), half = iso(new Date(base.getFullYear(), base.getMonth() + 6, base.getDate()));
  const [plan, setPlan] = useState(l?.plan_id), [seats, setSeats] = useState(l ? String(l.seats) : ""), [ends, setEnds] = useState(over ? year : endOf(l)), [other, setOther] = useState(false);
  const day = (d: string) => date(`${d}T12:00:00`, { day: "numeric", month: "long", year: "numeric" }), few = Number(seats) < s.usage.students, chosen = plans.find((p) => p.id === plan), lost = l ? (plans.find((p) => p.id === l.plan_id)?.functions ?? []).filter((f) => chosen && !chosen.functions.includes(f)) : [];
  const dates = [...new Set([...(over ? [] : [endOf(l)]), half, year])];
  // What of the plan is switched on for this school. A school that gets its first plan starts with everything that needs no second thought.
  const one = useCall<{ switches: { key: string; on: boolean }[] }>(`/licences/schools/${s.id}`), was = one.data?.switches.filter((x) => x.on).map((x) => x.key) ?? [], [picked, setPicked] = useState<string[]>();
  const can = FUNCTIONS.filter((f) => chosen?.functions.includes(f)), on = (picked ?? (l ? was : can.filter((f) => !BY_HAND.includes(f)))).filter((f) => can.includes(f));
  const switches = async () => { for (const f of can) if (on.includes(f) !== was.includes(f)) await call("PUT", `/licences/schools/${s.id}/switches/${f}`, { on: on.includes(f) }); };
  const save = () => void run(async () => (await (over ? call("POST", "/licences/licences", { school_id: s.id, plan_id: plan, starts_on: iso(new Date()), ends_on: ends, seats: Number(seats) })
    : call("PATCH", `/licences/licences/${l.id}`, { plan_id: plan, seats: Number(seats), ends_on: ends })), await switches()), t("um.r.done", { school: s.name, day: day(ends) })).then((ok) => ok && saved());
  return (
    <Sheet title={s.name} sub={l ? t(over ? "um.r.ended" : "um.r.now", { plan: l.plan_name, day: day(endOf(l)) }) : t("um.p.no_licence")} lead={<Badge icon="card" size={52} />} width={600} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" busy={busy} disabled={!plan || !(Number(seats) > 0) || !ends || !one.data} onClick={save}>{t(over ? "um.r.start" : "um.save")}</Btn></>}>
      {(no || one.error) && <Wrong error={no ?? one.error} again={no ? undefined : one.again} />}
      <div className="um-ask"><b>{t("um.r.plan")}</b><Chips label={t("um.r.plan")} value={plan} set={setPlan} options={plans.filter((p) => p.active || p.id === l?.plan_id).map((p) => ({ value: p.id, label: p.name }))} />
        {lost.length > 0 && <Say kind="warn">{t("um.r.without", { what: lost.map((f) => t(`um.can.${f}`)).join(comma()) })}</Say>}</div>
      <TextInput label={t("um.f.seats")} type="number" inputMode="numeric" min={1} max={1000000} value={seats} onChange={(e) => setSeats(e.target.value)} hint={t("um.r.used", { n: s.usage.students })} />
      {seats && few && <Say kind="warn">{t("um.r.few")}</Say>}
      <div className="um-ask"><b>{t("um.r.until")}</b><Chips label={t("um.r.until")} value={other ? "other" : ends} set={(d) => (d === "other" ? setOther(true) : (setOther(false), setEnds(d)))} options={[...dates.map((d) => ({ value: d, label: day(d) })), { value: "other", label: t("um.r.another") }]} />
        {other && <TextInput label={t("um.r.day")} type="date" value={ends} min={iso(new Date())} onChange={(e) => setEnds(e.target.value)} />}</div>
      {can.length > 0 && one.data && <Lines><Fold icon="sliders" label={t("um.r.on")} value={t("um.r.on_n", { n: on.length, of: can.length })}><Many label={t("um.r.on")} value={on} set={setPicked} options={can.map((f) => ({ value: f, label: t(`um.can.${f}`) }))} /></Fold></Lines>}
    </Sheet>
  );
}
