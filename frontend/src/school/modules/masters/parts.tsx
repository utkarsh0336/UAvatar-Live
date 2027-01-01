import { useId, useState, type FormEvent, type ReactNode } from "react";
import { call, Refused, standIn, useCall } from "../../kit/api";
import { subjectName, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Button, Check, Dialog, Notice, Select, TextInput, Wrong } from "../../kit/ui";

/** What the service of UMaster gives: school/modules/masters/api.py */
export interface Row {
  id: string;
  [key: string]: unknown;
}
export interface Option {
  value: string;
  label: string;
}
export interface Person extends Row {
  uid: string;
  kind: string;
  given_name: string;
  family_name: string;
  shown_name: string;
  language: string;
  email: string | null;
  since: string;
  left_on: string | null;
  roles: string[];
  position: string;
  class_id: string | null;
  class_name: string | null;
  seat: string | null;
  job_title: string | null;
  phone: string | null;
  started_on: string | null;
  children: { id: string; uid: string; name: string }[];
  guardians: { id: string; uid: string; name: string }[];
  in_charge_of: string[];
}
export interface Group extends Row {
  uid: string;
  name: string;
  grade: number;
  year_id: string;
  year: string;
  in_charge: string | null;
  in_charge_name: string | null;
  students: number;
  slots: number;
  subjects: string[];
}
export interface Slot extends Row {
  class_id: string;
  class_name: string;
  subject_id: string;
  subject: string;
  person_id: string | null;
  teacher: string | null;
  weekday: number;
  starts: string;
  minutes: number;
}

export const API = "/masters";
export const fullName = (p: { given_name: string; family_name: string }) => `${p.given_name} ${p.family_name}`.trim();
export const LANGS = LANGUAGES.map((l) => l.code);
const MAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** The lists that a form chooses from. They load only when a form needs them. */
export function useLookups(want: { years?: boolean; classes?: boolean; subjects?: boolean; staff?: boolean; students?: boolean }) {
  const { t } = useTexts();
  const years = useCall<Row[]>(want.years ? `${API}/years` : "");
  const classes = useCall<Group[]>(want.classes ? `${API}/classes` : "");
  const subjects = useCall<Row[]>(want.subjects ? `${API}/subjects` : "");
  const staff = useCall<Person[]>(want.staff ? `${API}/people/staff` : "");
  const students = useCall<Person[]>(want.students ? `${API}/people/students` : "");
  const all = { years, classes, subjects, staff, students };
  const missing = Object.entries(want).filter(([, on]) => on).map(([k]) => all[k as keyof typeof all]);
  return {
    ready: missing.every((m) => m.data),
    error: missing.find((m) => m.error)?.error,
    years: (years.data ?? []).map((y) => ({ value: y.id, label: String(y.name) })),
    classes: (classes.data ?? []).map((k) => ({ value: k.id, label: `${k.name} · ${k.year}` })),
    subjects: (subjects.data ?? []).map((s) => ({ value: s.id, label: subjectName(t, String(s.name)) })),
    teachers: (staff.data ?? []).filter((p) => p.roles.includes("teacher")).map((p) => ({ value: p.id, label: fullName(p) })),
    staff: (staff.data ?? []).map((p) => ({ value: p.id, label: fullName(p) })),
    students: (students.data ?? []).map((p) => ({ value: p.id, label: `${fullName(p)} · ${p.class_name ?? "–"} · ${p.uid}` })),
  };
}
export type Lookups = ReturnType<typeof useLookups>;

export type Field =
  | { name: string; kind: "text" | "email" | "date" | "time" | "number" | "tel"; label: string; optional?: boolean; hint?: string; min?: number; max?: number; onlyNew?: boolean }
  | { name: string; kind: "select"; label: string; options: Option[]; optional?: boolean; hint?: string }
  | { name: string; kind: "check"; label: string }
  | { name: string; kind: "languages"; label: string }
  | { name: string; kind: "children"; label: string; hint?: string; students: Option[] };

/** One form for every list: the fields say what is asked, the service checks it again and says no in plain words. */
export function Form({ fields, start = {}, save, done, cancel, kind }: {
  fields: Field[];
  start?: Record<string, unknown>;
  save: (body: Record<string, unknown>) => Promise<{ id: string; state: string }>;
  done: (saved: { id: string; state: string }) => void;
  cancel: () => void;
  /** For people: who may be the same person is shown before saving. */
  kind?: string;
}) {
  const { t } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const [faults, setFaults] = useState<Record<string, string>>({});
  const [twins, setTwins] = useState<{ body: Record<string, unknown>; rows: Person[] }>();
  const [children, setChildren] = useState<string[]>(((start.children as { id: string }[]) ?? []).map((c) => c.id));
  const [busy, setBusy] = useState(false);
  const fresh = !start.id;
  const labels = Object.fromEntries(fields.map((f) => [f.name, f.label]));
  /** What to write in this field, in the language of the page; never the words of the service's checks. */
  const howTo = (name: string) => {
    const own = `masters.wrong.${name}`, text = t(own);
    return text === own ? t("masters.wrong.any") : text;
  };

  const send = (body: Record<string, unknown>) => {
    setBusy(true);
    setWrong(undefined);
    save(body).then(done, async (no: Refused) => {
      setBusy(false);
      if (no.problem.code === "maybe_twice" && kind) {
        const q = new URLSearchParams({ kind, given_name: String(body.given_name ?? ""), family_name: String(body.family_name ?? "") });
        const rows = await call<Person[]>("GET", `${API}/alike?${q}`).catch(() => []);
        setTwins({ body, rows });
        return;
      }
      const field = no.problem.field;
      if (field && field in labels) {
        const own = `problem.${no.problem.code}`, text = t(own);
        setFaults({ [field]: no.problem.code === "wrong_input" || text === own ? howTo(field) : text });
      }
      setWrong(no);
    });
  };
  /** Every field that is still missing or not right is marked at once, in the language of the page (not the bubble of the browser). */
  const check = (body: Record<string, unknown>) => {
    const found: Record<string, string> = {};
    for (const f of fields) {
      const v = body[f.name], empty = v === "" || v === null || v === undefined;
      const optional = "optional" in f && !!f.optional, fixed = "onlyNew" in f && f.onlyNew && !fresh;
      const blankAllowed = f.kind === "select" && f.options.some((o) => o.value === "");
      if (f.kind === "languages" && Array.isArray(v) && !v.length) found[f.name] = t("problem.no_language");
      else if (["check", "languages", "children"].includes(f.kind) || optional || fixed || blankAllowed) {
        if (f.kind === "email" && !empty && !MAIL.test(String(v))) found[f.name] = howTo("email");
      } else if (empty) found[f.name] = t("masters.missing");
      else if (f.kind === "email" && !MAIL.test(String(v))) found[f.name] = howTo("email");
      if (f.kind === "number" && !empty && !found[f.name] && (Number.isNaN(Number(v)) || (f.min !== undefined && Number(v) < f.min) || (f.max !== undefined && Number(v) > f.max)))
        found[f.name] = howTo(f.name);
    }
    return found;
  };
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form), body: Record<string, unknown> = {};
    for (const f of fields) {
      const raw = data.get(f.name);
      if (f.kind === "check") body[f.name] = data.has(f.name);
      else if (f.kind === "languages") body[f.name] = data.getAll(f.name);
      else if (f.kind === "children") body[f.name] = children;
      else if (f.kind === "number") body[f.name] = raw === "" || raw === null ? null : Number(raw);
      else if ((f.kind === "date" || (f.kind === "select" && f.optional)) && !raw) body[f.name] = null;
      else body[f.name] = raw ?? "";
    }
    const found = check(body);
    setFaults(found);
    const firstWrong = fields.find((f) => found[f.name]);
    if (firstWrong) {
      setWrong(undefined);
      (form.querySelector(`[name="${firstWrong.name}"]`) as HTMLElement | null)?.focus();
      return;
    }
    send(body);
  };
  const mended = (e: FormEvent<HTMLFormElement>) => {
    const name = (e.target as HTMLInputElement).name;
    if (name && faults[name]) setFaults(({ [name]: _, ...rest }) => rest);
  };

  if (twins)
    return (
      <div className="ks-form">
        <Notice kind="warning" title={t("masters.twice.title")}>
          <ul className="ms-list">
            {twins.rows.map((p) => (
              <li key={p.id}><b dir="auto">{fullName(p)}</b> · <span className="ms-id">{p.uid}</span>{p.class_name && ` · ${p.class_name}`}{p.left_on && ` · ${t("masters.left")}`}</li>
            ))}
          </ul>
        </Notice>
        <div className="ks-row">
          <Button kind="primary" onClick={() => send({ ...twins.body, confirmed: true })} disabled={busy}>{t("masters.twice.save")}</Button>
          <Button onClick={() => setTwins(undefined)} data-first>{t("kit.cancel")}</Button>
        </div>
      </div>
    );

  return (
    <form className="ks-form" onSubmit={submit} onChange={mended} noValidate>
      {fields.map((f, i) => {
        const value = start[f.name];
        const first = i === 0 ? { "data-first": true } : {};
        if (f.kind === "check") return <Check key={f.name} name={f.name} label={f.label} defaultChecked={Boolean(value)} {...first} />;
        if (f.kind === "languages") return <Languages key={f.name} label={f.label} name={f.name} start={(value as string[]) ?? ["en"]} error={faults[f.name]} />;
        if (f.kind === "children") return <Children key={f.name} label={f.label} hint={f.hint} options={f.students} chosen={children} change={setChildren} />;
        if (f.kind === "select")
          return <Select key={f.name} name={f.name} label={f.label} hint={f.hint} optional={f.optional} error={faults[f.name]} defaultValue={value == null ? "" : String(value)}
                         options={[...(f.optional ? [{ value: "", label: t("masters.none") }] : []), ...f.options]} {...first} />;
        if (f.onlyNew && !fresh) return <TextInput key={f.name} name={f.name} label={f.label} hint={f.hint} defaultValue={String(value ?? "")} readOnly optional />;
        return (
          <TextInput key={f.name} name={f.name} type={f.kind} label={f.label} hint={f.hint} optional={f.optional} min={f.min} max={f.max} error={faults[f.name]}
                     defaultValue={value == null ? "" : String(f.kind === "time" ? String(value).slice(0, 5) : value)} dir={f.kind === "email" || f.kind === "tel" ? "ltr" : "auto"} {...first} />
        );
      })}
      {Object.keys(faults).length > 0 && !wrong && <Notice kind="bad" title={t("masters.form.check")} />}
      <Wrong error={wrong} fields={labels} />
      <div className="ks-row">
        <Button kind="primary" type="submit" disabled={busy}>{t("kit.save")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

function Languages({ label, name, start, error }: { label: string; name: string; start: string[]; error?: string }) {
  const { t } = useTexts();
  const id = useId();
  return (
    <fieldset className="ms-fieldset" aria-describedby={error ? `${id}-error` : undefined}>
      <legend className="uav-field__label">{label}</legend>
      <div className="ks-row">{LANGS.map((l) => <Check key={l} name={name} value={l} label={t(`masters.language.${l}`)} defaultChecked={start.includes(l)} />)}</div>
      {error && <p id={`${id}-error`} className="uav-field__error" role="alert">{error}</p>}
    </fieldset>
  );
}

/** Children of a parent: type a name, choose the student from the list of the school. */
function Children({ label, hint, options, chosen, change }: { label: string; hint?: string; options: Option[]; chosen: string[]; change: (ids: string[]) => void }) {
  const { t } = useTexts();
  const list = useId();
  const [typed, setTyped] = useState("");
  const pick = (text: string) => {
    const found = options.find((o) => o.label === text);
    if (found && !chosen.includes(found.value)) change([...chosen, found.value]);
    setTyped(found ? "" : text);
  };
  return (
    <div className="ms-children">
      <TextInput label={label} hint={hint} optional list={list} value={typed} onChange={(e) => pick(e.target.value)} autoComplete="off" />
      <datalist id={list}>{options.filter((o) => !chosen.includes(o.value)).map((o) => <option key={o.value} value={o.label} />)}</datalist>
      {chosen.length > 0 && (
        <ul className="ms-chips">
          {chosen.map((id) => (
            <li key={id}>
              <span dir="auto">{options.find((o) => o.value === id)?.label ?? id}</span>
              <Button kind="ghost" small icon="close" aria-label={`${t("kit.delete")}: ${options.find((o) => o.value === id)?.label ?? id}`} onClick={() => change(chosen.filter((c) => c !== id))} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** A question before something that cannot be undone. The safe answer has the focus. */
export function Sure({ open, title, yes, no, children, yesLabel }: { open: boolean; title: string; yes: () => void; no: () => void; children?: ReactNode; yesLabel?: string }) {
  const { t } = useTexts();
  return (
    <Dialog open={open} title={title} onClose={no}>
      {children}
      <div className="ks-row">
        <Button kind="danger" onClick={yes}>{yesLabel ?? t("kit.delete")}</Button>
        <Button onClick={no} data-first>{t("masters.keep")}</Button>
      </div>
    </Dialog>
  );
}

const headers = () => (standIn.get() ? { "X-Stand-In": standIn.get() } : {}) as Record<string, string>;
async function failed(answer: Response): Promise<never> {
  throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
}

/** A file from the service, saved by the browser under its own name. */
export async function download(path: string, name: string): Promise<void> {
  let answer: Response;
  try {
    answer = await fetch(`/school-api${path}`, { credentials: "same-origin", headers: headers() });
  } catch {
    throw new Refused(0, { say: "There is no connection.", do: "", code: "no_line" });
  }
  if (!answer.ok) return failed(answer);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await answer.blob());
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 4000);
}

/** The days of a week in the language of the user: 1 is Monday, 7 is Sunday. */
export function dayName(language: string, day: number, form: "long" | "short" = "long") {
  return new Intl.DateTimeFormat(language, { weekday: form, timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, day)));
}
export const hhmm = (time: string) => time.slice(0, 5);
export function until(time: string, minutes: number) {
  const [h, m] = time.split(":").map(Number), end = h * 60 + m + minutes;
  return `${String(Math.floor(end / 60)).padStart(2, "0")}:${String(end % 60).padStart(2, "0")}`;
}

/** A time zone in the words of the page: "שעון ישראל · GMT+2" instead of Asia/Jerusalem. */
export function zoneName(zone: string, language: string): string {
  const part = (style: "longGeneric" | "shortOffset") => {
    try {
      return new Intl.DateTimeFormat(language, { timeZone: zone, timeZoneName: style }).formatToParts(new Date()).find((p) => p.type === "timeZoneName")?.value ?? "";
    } catch {
      return "";
    }
  };
  const name = part("longGeneric"), offset = part("shortOffset");
  return name && offset && name !== offset ? `${name} · ${offset}` : name || offset || zone;
}

/** The time zones to choose from, each name once (many places share one), the one of the school always among them. */
export function zoneOptions(zones: string[], language: string, keep: string): Option[] {
  const seen = new Map<string, string>();
  for (const z of [keep, ...zones]) {
    const label = zoneName(z, language);
    if (!seen.has(label)) seen.set(label, z);
  }
  return [...seen].map(([label, value]) => ({ value, label })).sort((a, b) => a.label.localeCompare(b.label, language));
}
