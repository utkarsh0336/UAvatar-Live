import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Ask, Badge, Btn, Line, Lines, None, Quiet, Sheet, Views } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong, tell } from "../../kit/ui";
import { useDate } from "./days";
import { useDo } from "./office";

interface Term { name: string; starts_on: string; ends_on: string }
interface Free { id: string; name: string; from_on: string; until_on: string }
export interface SchoolYear { id: string; name: string; starts_on: string; ends_on: string; now: boolean; classes: number; terms: Term[] }
export interface Calendar { today: string; years: SchoolYear[]; free: Free[] }

/** Holidays and terms: on these days there are no lessons, and no page speaks of one. */
export function YearSheet({ onClose, changed }: { onClose: () => void; changed: () => void }) {
  const { t } = useTexts(), date = useDate(), { busy, wrong, run } = useDo(), { data, error, again } = useCall<Calendar>("/masters/calendar");
  const [view, setView] = useState<"free" | "terms">("free"), [step, setStep] = useState<"" | "free" | "terms">(""), [gone, setGone] = useState<Free>();
  const year = data?.years.find((y) => y.now) ?? data?.years.find((y) => y.starts_on > data.today) ?? data?.years.at(-1);
  const fresh = (say: string) => (tell(say), setStep(""), again(), changed()), span = (from: string, to: string) => (from === to ? date(from) : t("sm.days_from", { from: date(from, "month"), to: date(to, "month") }));
  if (gone) return <Ask title={t("sm.year.gone_ask", { name: gone.name })} yes={t("sm.year.gone")} onClose={() => setGone(undefined)} onYes={() => run(() => call("DELETE", `/masters/free/${gone.id}`)).then((ok) => (setGone(undefined), ok && fresh(t("sm.year.gone_done"))))}>{t("sm.year.gone_sub")}</Ask>;
  if (step === "free") return <NewFree today={data!.today} onClose={() => setStep("")} done={() => fresh(t("sm.year.added"))} />;
  if (step === "terms" && year) return <Terms year={year} onClose={() => setStep("")} done={() => fresh(t("kit.saved"))} />;
  return (
    <Sheet title={t("sm.year")} sub={year?.name} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.close")}</Btn>{year && (view === "free" ? <Btn kind="primary" icon="plus" onClick={() => setStep("free")}>{t("sm.year.add")}</Btn> : <Btn kind="primary" icon="pen" onClick={() => setStep("terms")}>{t("sm.year.terms_set")}</Btn>)}</>}>
      <Wrong error={wrong ?? error} again={again} />
      {!data ? !error && <Busy /> : (
        <>
          <Views label={t("sm.year")} value={view} set={setView} options={[{ value: "free", label: t("sm.year.holidays") }, { value: "terms", label: t("sm.year.terms") }]} />
          {view === "free" ? (data.free.length ? <Lines>{data.free.map((f) => <Line key={f.id} lead={<Badge icon="calendar" />} name={f.name} sub={span(f.from_on, f.until_on)} right={<Btn small kind="ghost" icon="bin" label={t("sm.year.gone_ask", { name: f.name })} onClick={() => setGone(f)} />} />)}</Lines> : <None icon="calendar" title={t("sm.year.none")} />)
            : year?.terms.length ? <Lines>{year.terms.map((x) => <Line key={x.starts_on} lead={<Badge icon="flag" />} name={x.name} sub={span(x.starts_on, x.ends_on)} />)}</Lines> : <Quiet>{t("sm.year.no_terms")}</Quiet>}
        </>
      )}
    </Sheet>
  );
}

function NewFree({ today, onClose, done }: { today: string; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [name, setName] = useState(""), [from, setFrom] = useState(today), [until, setUntil] = useState(today);
  return (
    <Sheet title={t("sm.year.add")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!name.trim() || !from || until < from} onClick={() => run(() => call("POST", "/masters/free", { name, from_on: from, until_on: until })).then((ok) => ok && done())}>{t("kit.save")}</Btn></>}>
      <Wrong error={wrong} />
      <TextInput label={t("sm.year.name")} value={name} maxLength={60} data-first onChange={(e) => setName(e.target.value)} />
      <div className="sm-plan-own">
        <TextInput label={t("sm.from")} type="date" value={from} onChange={(e) => (setFrom(e.target.value), until < e.target.value && setUntil(e.target.value))} />
        <TextInput label={t("sm.until")} type="date" min={from} value={until} onChange={(e) => setUntil(e.target.value)} />
      </div>
    </Sheet>
  );
}

function Terms({ year, onClose, done }: { year: SchoolYear; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [rows, setRows] = useState<Term[]>(year.terms.length ? year.terms : [{ name: t("sm.year.term_n", { n: 1 }), starts_on: year.starts_on, ends_on: year.ends_on }]);
  const set = (i: number, part: Partial<Term>) => setRows(rows.map((r, n) => (n === i ? { ...r, ...part } : r)));
  return (
    <Sheet title={t("sm.year.terms_set")} sub={year.name} width={620} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={rows.some((r) => !r.name.trim() || !r.starts_on || !r.ends_on)} onClick={() => run(() => call("PUT", `/masters/years/${year.id}/terms`, rows)).then((ok) => ok && done())}>{t("kit.save")}</Btn></>}>
      <Wrong error={wrong} />
      {rows.map((r, i) => (
        <div key={i} className="sm-term" role="group" aria-label={r.name}>
          <TextInput label={t("sm.year.term")} value={r.name} maxLength={40} onChange={(e) => set(i, { name: e.target.value })} />
          <TextInput label={t("sm.from")} type="date" min={year.starts_on} max={year.ends_on} value={r.starts_on} onChange={(e) => set(i, { starts_on: e.target.value })} />
          <TextInput label={t("sm.until")} type="date" min={year.starts_on} max={year.ends_on} value={r.ends_on} onChange={(e) => set(i, { ends_on: e.target.value })} />
          <Btn kind="ghost" icon="bin" label={t("sm.year.term_gone", { name: r.name })} onClick={() => setRows(rows.filter((_, n) => n !== i))} />
        </div>
      ))}
      {rows.length < 4 && <div><Btn small icon="plus" onClick={() => setRows([...rows, { name: t("sm.year.term_n", { n: rows.length + 1 }), starts_on: "", ends_on: year.ends_on }])}>{t("sm.year.term_add")}</Btn></div>}
      <Quiet>{t("sm.year.between")}</Quiet>
    </Sheet>
  );
}
