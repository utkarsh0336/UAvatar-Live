import { useId, useMemo, useState, type ReactNode } from "react";
import type { IconName } from "../../../components/Icon";
import { call, Refused, useCall } from "../../kit/api";
import { link } from "../../kit/router";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Icon, Notice, PageHead, Pager, Pill, Table, TextInput, Wrong, type Column } from "../../kit/ui";
import { pageCount, pageOf } from "../../kit/parts";
import { API, Form, fullName, LANGS, Sure, useLookups, type Field, type Group, type Lookups, type Person, type Row } from "./parts";

type T = ReturnType<typeof useTexts>["t"];
type When = ReturnType<typeof useTexts>["date"];
export type ListKey = "years" | "subjects" | "curriculum" | "classes" | "students" | "parents" | "staff" | "devices" | "avatars";

interface Def {
  icon: IconName;
  /** Where the rows come from, and where a new one goes. */
  read: string;
  write: string;
  columns: (t: T, date: When) => Column<Row>[];
  fields?: (t: T, look: Lookups) => Field[];
  needs?: Parameters<typeof useLookups>[0];
  /** A row as the form wants it. */
  start?: (row: Row) => Record<string, unknown>;
  search: (row: Row) => string;
  remove?: (row: Row) => string;
  people?: string;
  extra?: (row: Row, t: T, again: () => void, wrong: (e: Refused) => void) => ReactNode;
  /** After a new row: open it. */
  then?: (id: string) => string;
}

const LANGUAGE = (t: T) => LANGS.map((l) => ({ value: l, label: t(`masters.language.${l}`) }));
const GRADE: Field = { name: "grade", kind: "number", label: "", min: 0, max: 13 };
const p = (row: Row) => row as unknown as Person;
const g = (row: Row) => row as unknown as Group;
const name = (row: Row) => <b dir="auto">{fullName(p(row))}</b>;
const id = (row: Row) => <span className="ms-id">{String(row.uid)}</span>;
const personFields = (t: T): Field[] => [
  { name: "given_name", kind: "text", label: t("masters.field.given_name") },
  { name: "family_name", kind: "text", label: t("masters.field.family_name"), optional: true },
];

export const LISTS: Record<ListKey, Def> = {
  years: {
    icon: "again",
    read: `${API}/years`,
    write: `${API}/years`,
    columns: (t, date) => [
      { title: t("masters.col.name"), cell: (r) => <span><b>{String(r.name)}</b> {Boolean(r.now) && <Pill kind="good">{t("masters.now")}</Pill>}</span> },
      { title: t("masters.field.starts_on"), cell: (r) => date(String(r.starts_on)) },
      { title: t("masters.field.ends_on"), cell: (r) => date(String(r.ends_on)) },
      { title: t("masters.col.classes"), cell: (r) => String(r.classes), number: true },
    ],
    fields: (t) => [
      { name: "name", kind: "text", label: t("masters.field.name"), hint: "2027-2028" },
      { name: "starts_on", kind: "date", label: t("masters.field.starts_on") },
      { name: "ends_on", kind: "date", label: t("masters.field.ends_on") },
    ],
    search: (r) => String(r.name),
    remove: (r) => String(r.name),
  },
  subjects: {
    icon: "menu",
    read: `${API}/subjects`,
    write: `${API}/subjects`,
    columns: (t) => [
      { title: t("masters.col.name"), cell: (r) => <b dir="auto">{String(r.name)}</b> },
      { title: t("masters.field.code"), cell: (r) => <span className="ms-id">{String(r.code)}</span> },
      { title: t("masters.col.topics"), cell: (r) => String(r.topics), number: true },
      { title: t("masters.col.teachers"), cell: (r) => String(r.teachers), number: true },
    ],
    fields: (t) => [
      { name: "name", kind: "text", label: t("masters.field.name") },
      { name: "code", kind: "text", label: t("masters.field.code"), hint: t("masters.field.code_hint") },
    ],
    search: (r) => `${r.name} ${r.code}`,
    remove: (r) => String(r.name),
  },
  curriculum: {
    icon: "check",
    read: `${API}/topics`,
    write: `${API}/topics`,
    needs: { subjects: true },
    columns: (t) => [
      { title: t("masters.field.subject"), cell: (r) => <span dir="auto">{subjectName(t, String(r.subject))}</span> },
      { title: t("masters.field.grade"), cell: (r) => String(r.grade), number: true },
      { title: t("masters.field.place"), cell: (r) => String(r.place), number: true },
      { title: t("masters.col.name"), cell: (r) => <b dir="auto">{String(r.name)}</b> },
    ],
    fields: (t, look) => [
      { name: "subject_id", kind: "select", label: t("masters.field.subject"), options: look.subjects },
      { ...GRADE, label: t("masters.field.grade") },
      { name: "name", kind: "text", label: t("masters.field.name") },
      { name: "code", kind: "text", label: t("masters.field.topic_code"), hint: t("masters.field.topic_code_hint") },
      { name: "place", kind: "number", label: t("masters.field.place"), min: 0, max: 999 },
    ],
    search: (r) => `${r.subject} ${r.name} ${r.code} ${r.grade}`,
    remove: (r) => String(r.name),
  },
  classes: {
    icon: "layout",
    read: `${API}/classes`,
    write: `${API}/classes`,
    needs: { years: true, staff: true },
    columns: (t) => [
      { title: t("masters.col.name"), cell: (r) => <a className="ms-link" href={link(`/masters/classes/${r.id}`)}>{String(r.name)}</a> },
      { title: t("masters.field.year"), cell: (r) => String(r.year) },
      { title: t("masters.field.grade"), cell: (r) => String(r.grade), number: true },
      { title: t("masters.field.in_charge"), cell: (r) => (g(r).in_charge_name ? <span dir="auto">{g(r).in_charge_name}</span> : <Pill kind="warning">{t("masters.none")}</Pill>) },
      { title: t("masters.col.students"), cell: (r) => String(r.students), number: true },
      { title: t("masters.col.subjects"), cell: (r) => <span className="ms-pills">{g(r).subjects.map((s) => <Pill key={s}>{subjectName(t, s)}</Pill>)}</span> },
    ],
    fields: (t, look) => [
      { name: "name", kind: "text", label: t("masters.field.name"), hint: "8A" },
      { ...GRADE, label: t("masters.field.grade") },
      { name: "year_id", kind: "select", label: t("masters.field.year"), options: look.years },
      { name: "in_charge", kind: "select", label: t("masters.field.in_charge"), options: look.staff, optional: true },
    ],
    search: (r) => `${r.name} ${r.year} ${r.in_charge_name ?? ""} ${r.uid}`,
    remove: (r) => String(r.name),
    then: (id) => `/masters/classes/${id}`,
  },
  students: {
    icon: "user",
    read: `${API}/people/students`,
    write: `${API}/people/students`,
    people: "student",
    needs: { classes: true },
    columns: (t) => [
      { title: t("masters.col.name"), cell: name },
      { title: t("masters.col.id"), cell: id },
      { title: t("masters.field.class"), cell: (r) => (p(r).class_name ? <a className="ms-link" href={link(`/masters/classes/${p(r).class_id}`)}>{p(r).class_name}</a> : <Pill kind="warning">{t("masters.none")}</Pill>) },
      { title: t("masters.field.language"), cell: (r) => t(`masters.language.${p(r).language}`) },
      { title: t("masters.col.guardians"), cell: (r) => <span dir="auto">{p(r).guardians.map((x) => x.name).join(", ") || "–"}</span> },
    ],
    fields: (t, look) => [
      ...personFields(t),
      { name: "class_id", kind: "select", label: t("masters.field.class"), options: look.classes, optional: true },
      { name: "shown_name", kind: "text", label: t("masters.field.shown_name"), hint: t("masters.field.shown_name_hint"), optional: true },
      { name: "language", kind: "select", label: t("masters.field.language"), options: LANGUAGE(t) },
      { name: "seat", kind: "text", label: t("masters.field.seat"), optional: true },
      { name: "email", kind: "email", label: t("masters.field.email"), optional: true },
      { name: "since", kind: "date", label: t("masters.field.since"), optional: true },
    ],
    search: (r) => `${fullName(p(r))} ${r.uid} ${r.class_name ?? ""} ${r.email ?? ""}`,
  },
  parents: {
    icon: "smile",
    read: `${API}/people/parents`,
    write: `${API}/people/parents`,
    people: "guardian",
    needs: { students: true },
    columns: (t) => [
      { title: t("masters.col.name"), cell: (r) => <span>{name(r)} {p(r).position === "trustee" && <Pill>{t("masters.position.trustee")}</Pill>}</span> },
      { title: t("masters.col.id"), cell: id },
      { title: t("masters.field.children"), cell: (r) => <span dir="auto">{p(r).children.map((x) => x.name).join(", ") || "–"}</span> },
      { title: t("masters.field.language"), cell: (r) => t(`masters.language.${p(r).language}`) },
      { title: t("masters.field.email"), cell: (r) => <span dir="ltr">{p(r).email ?? "–"}</span> },
    ],
    fields: (t, look) => [
      ...personFields(t),
      { name: "children", kind: "children", label: t("masters.field.children"), hint: t("masters.field.children_hint"), students: look.students },
      { name: "language", kind: "select", label: t("masters.field.language"), options: LANGUAGE(t) },
      { name: "email", kind: "email", label: t("masters.field.email"), optional: true },
      { name: "trustee", kind: "check", label: t("masters.field.trustee") },
    ],
    start: (r) => ({ ...r, trustee: p(r).position === "trustee" }),
    search: (r) => `${fullName(p(r))} ${r.uid} ${r.email ?? ""} ${p(r).children.map((x) => x.name).join(" ")}`,
  },
  staff: {
    icon: "shield",
    read: `${API}/people/staff`,
    write: `${API}/people/staff`,
    people: "staff",
    columns: (t) => [
      { title: t("masters.col.name"), cell: name },
      { title: t("masters.col.id"), cell: id },
      { title: t("masters.field.rights"), cell: (r) => <span className="ms-pills">{p(r).roles.map((x) => <Pill key={x}>{t(`masters.rights.${x}`)}</Pill>)}{p(r).position && <Pill kind="good">{t(`masters.position.${p(r).position}`)}</Pill>}</span> },
      { title: t("masters.field.job_title"), cell: (r) => <span dir="auto">{p(r).job_title || "–"}</span> },
      { title: t("masters.field.email"), cell: (r) => <span dir="ltr">{p(r).email ?? "–"}</span> },
      { title: t("masters.col.leads"), cell: (r) => p(r).in_charge_of.join(", ") || "–" },
    ],
    fields: (t) => [
      ...personFields(t),
      { name: "email", kind: "email", label: t("masters.field.email") },
      { name: "rights", kind: "select", label: t("masters.field.rights"), options: ["teacher", "school_admin"].map((v) => ({ value: v, label: t(`masters.rights.${v}`) })) },
      { name: "position", kind: "select", label: t("masters.field.position"), options: ["", "class_in_charge", "principal", "office"].map((v) => ({ value: v, label: t(`masters.position.${v || "none"}`) })) },
      { name: "also_teaches", kind: "check", label: t("masters.field.also_teaches") },
      { name: "language", kind: "select", label: t("masters.field.language"), options: LANGUAGE(t) },
      { name: "job_title", kind: "text", label: t("masters.field.job_title"), optional: true },
      { name: "phone", kind: "tel", label: t("masters.field.phone"), optional: true },
      { name: "started_on", kind: "date", label: t("masters.field.started_on"), optional: true },
    ],
    start: (r) => ({ ...r, rights: p(r).roles.includes("school_admin") ? "school_admin" : "teacher", also_teaches: p(r).roles.length > 1 }),
    search: (r) => `${fullName(p(r))} ${r.uid} ${r.email ?? ""} ${r.job_title ?? ""}`,
  },
  devices: {
    icon: "browser",
    read: `${API}/devices`,
    write: `${API}/devices`,
    columns: (t, date) => [
      { title: t("masters.col.name"), cell: (r) => <span><b dir="auto">{String(r.name)}</b> {Boolean(r.blocked) && <Pill kind="bad">{t("masters.is_blocked")}</Pill>}</span> },
      { title: t("masters.col.id"), cell: id },
      { title: t("masters.field.kind"), cell: (r) => t(`masters.kind.${r.kind}`) },
      { title: t("masters.col.last_seen"), cell: (r) => (r.last_seen ? date(String(r.last_seen), { dateStyle: "medium", timeStyle: "short" }) : t("masters.never")) },
    ],
    fields: (t) => [
      { name: "name", kind: "text", label: t("masters.field.name"), hint: t("masters.field.device_hint") },
      { name: "kind", kind: "select", label: t("masters.field.kind"), options: ["classroom", "student", "box"].map((v) => ({ value: v, label: t(`masters.kind.${v}`) })) },
      { name: "blocked", kind: "check", label: t("masters.field.blocked") },
    ],
    search: (r) => `${r.name} ${r.uid}`,
    extra: (r, t, again, wrong) => (
      <Button kind="ghost" small onClick={() => call("PATCH", `${API}/devices/${r.id}`, { name: r.name, kind: r.kind, blocked: !r.blocked }).then(again, wrong)}>
        {t(r.blocked ? "masters.unblock" : "masters.block")}
      </Button>
    ),
  },
  avatars: {
    icon: "voice",
    read: `${API}/avatars`,
    write: `${API}/avatars`,
    columns: (t) => [
      { title: t("masters.col.name"), cell: (r) => <span><b dir="auto">{String(r.name)}</b> <Pill kind={r.active ? "good" : "warning"}>{t(r.active ? "masters.in_use" : "masters.not_in_use")}</Pill></span> },
      { title: t("masters.col.id"), cell: id },
      { title: t("masters.field.languages"), cell: (r) => (r.languages as string[]).map((l) => t(`masters.language.${l}`)).join(", ") },
      { title: t("masters.col.made_by"), cell: (r) => <span dir="auto">{(r.made_by_name as string) ?? t("masters.uavatar")}</span> },
      { title: t("masters.col.knows"), cell: (r) => <Knows sets={r.knows as { name: string }[] | null} /> },
    ],
    fields: (t) => [
      { name: "name", kind: "text", label: t("masters.field.name") },
      { name: "trainer_id", kind: "text", label: t("masters.field.trainer_id"), hint: t("masters.field.trainer_id_hint"), onlyNew: true },
      { name: "languages", kind: "languages", label: t("masters.field.languages") },
      { name: "active", kind: "check", label: t("masters.field.active") },
    ],
    start: (r) => r,
    search: (r) => `${r.name} ${r.uid} ${r.trainer_id}`,
    extra: (r, t, again, wrong) => (
      <Button kind="ghost" small onClick={() => call("PATCH", `${API}/avatars/${r.id}`, { name: r.name, trainer_id: r.trainer_id, languages: r.languages, active: !r.active }).then(again, wrong)}>
        {t(r.active ? "masters.stop_using" : "masters.use")}
      </Button>
    ),
  },
};

/** What an avatar knows: only shown. The knowledge admin of UAvatar decides it (CONTRACTS.md, section 5). */
function Knows({ sets }: { sets: { name: string }[] | null }) {
  const { t } = useTexts();
  return (
    <span className="ms-knows" title={t("masters.knows.locked")}>
      <Icon name="shield" size={16} />
      <span>{sets === null ? t("masters.knows.later") : sets.length ? sets.map((s) => s.name).join(", ") : t("masters.knows.nothing")}</span>
    </span>
  );
}

const PAGE = 100;

/** One page for each list: search, the table, a form for new and changed rows, and for people "has left" instead of deleting. */
export function ListPage({ list }: { list: ListKey }) {
  const { t, date } = useTexts();
  const def = LISTS[list];
  const [left, setLeft] = useState(false);
  const { data, error, again } = useCall<Row[]>(`${def.read}${def.people && left ? "?left=true" : ""}`);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [form, setForm] = useState<Row | "new">();
  const [gone, setGone] = useState<Row>();
  const [remove, setRemove] = useState<Row>();
  const [said, setSaid] = useState("");
  const [wrong, setWrong] = useState<Refused>();
  const rows = useMemo(() => (data ?? []).filter((r) => def.search(r).toLowerCase().includes(query.trim().toLowerCase())), [data, query, def]);
  const fail = (e: Refused) => (setSaid(""), setWrong(e));
  const ok = (text: string) => (setWrong(undefined), setSaid(text), again());

  const actions: Column<Row> = {
    title: t("masters.actions"),
    cell: (r) => (
      <span className="ms-actions">
        {def.fields && !(def.people && left) && <Button kind="ghost" small onClick={() => setForm(r)}>{t("masters.change")}</Button>}
        {def.extra?.(r, t, () => ok(t("masters.saved")), fail)}
        {def.people && !left && <Button kind="ghost" small onClick={() => setGone(r)}>{t("masters.left.mark")}</Button>}
        {def.people && left && <Button kind="ghost" small onClick={() => call("POST", `${API}/people/${r.id}/left`, { on: null }).then(() => ok(t("masters.saved")), fail)}>{t("masters.back")}</Button>}
        {def.remove && <Button kind="ghost" small onClick={() => setRemove(r)}>{t("kit.delete")}</Button>}
      </span>
    ),
  };
  const columns = [...def.columns(t, date), ...(def.people && left ? [{ title: t("masters.col.left_on"), cell: (r: Row) => date(String(r.left_on)) }] : []), actions];

  return (
    <>
      <a className="ms-back" href={link("/masters")}><Icon name="arrowLeft" size={18} /> {t("masters.back_to")}</a>
      <PageHead title={t(`masters.list.${list}`)} text={t(`masters.list.${list}.about`)}>
        {def.fields && <Button kind="primary" icon="plus" onClick={() => setForm("new")}>{t("masters.new")}</Button>}
        {def.people && <Button onClick={() => (setLeft(!left), setPage(1))}>{t(left ? "masters.left.hide" : "masters.left.show")}</Button>}
      </PageHead>
      {said && <Notice kind="good" title={said} />}
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={rows.length === data.length ? t("masters.count", { n: data.length }) : t("masters.shown", { shown: String(rows.length), all: String(data.length) })}>
          <Search label={t("masters.search")} value={query} change={(v) => (setQuery(v), setPage(1))} />
          <Table title={t(`masters.list.${list}`)} rows={pageOf(rows, page, PAGE)} rowKey={(r) => r.id} columns={columns} />
          <Pager page={page} pages={pageCount(rows.length, PAGE)} onPage={setPage} />
        </Card>
      )}
      <Dialog open={!!form} title={form === "new" ? `${t("masters.new")}: ${t(`masters.list.${list}`)}` : t("masters.change")} onClose={() => setForm(undefined)}>
        {form && def.fields && <ListForm list={list} row={form === "new" ? undefined : form} done={(saved) => {
          setForm(undefined);
          ok(t(saved.state === "same" ? "masters.same" : "masters.saved"));
          if (def.then && form === "new") window.location.hash = def.then(saved.id);
        }} cancel={() => setForm(undefined)} />}
      </Dialog>
      <Dialog open={!!gone} title={gone ? t("masters.left.title", { name: fullName(p(gone)) }) : ""} onClose={() => setGone(undefined)}>
        {gone && <Leave row={gone} done={() => (setGone(undefined), ok(t("masters.saved")))} cancel={() => setGone(undefined)} />}
      </Dialog>
      <Sure open={!!remove} title={remove ? t("masters.sure_delete", { name: def.remove!(remove) }) : ""} no={() => setRemove(undefined)}
            yes={() => { const r = remove!; setRemove(undefined); call("DELETE", `${def.write}/${r.id}`).then(() => ok(t("masters.deleted")), fail); }} />
    </>
  );
}

/** The form of one list, with what it chooses from. */
export function ListForm({ list, row, start, done, cancel }: { list: ListKey; row?: Row; start?: Record<string, unknown>; done: (saved: { id: string; state: string }) => void; cancel: () => void }) {
  const { t } = useTexts();
  const def = LISTS[list];
  const look = useLookups(def.needs ?? {});
  const school = useCall<{ language: string }>(row ? "" : `${API}/school`);  // a new person speaks the language of the school at first
  if (look.error) return <Wrong error={look.error} />;
  if (!look.ready || (!row && !school.data && !school.error)) return <Busy />;
  const spoken = school.data?.language ?? "en";
  const values = row ? (def.start ?? ((r: Row) => r))(row) : { language: spoken, languages: [spoken], active: true, ...start };
  return (
    <Form fields={def.fields!(t, look)} start={values} kind={def.people} cancel={cancel} done={done}
          save={(body) => call(row ? "PATCH" : "POST", row ? `${def.write}/${row.id}` : def.write, body)} />
  );
}

function Leave({ row, done, cancel }: { row: Row; done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const today = new Date().toISOString().slice(0, 10);
  return (
    <form className="ks-form" onSubmit={(e) => (e.preventDefault(), call("POST", `${API}/people/${row.id}/left`, { on: new FormData(e.currentTarget).get("on") }).then(done, setWrong))}>
      <p>{t("masters.left.about")}</p>
      <TextInput label={t("masters.field.left_on")} name="on" type="date" defaultValue={today} data-first />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit">{t("kit.save")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

/** A search field: it narrows the list while one types. */
function Search({ label, value, change }: { label: string; value: string; change: (value: string) => void }) {
  const id = useId();
  return (
    <div className="uav-field ms-search">
      <label className="uav-field__label" htmlFor={id}>{label}</label>
      <input id={id} className="uav-input" type="search" dir="auto" value={value} onChange={(e) => change(e.target.value)} />
    </div>
  );
}
