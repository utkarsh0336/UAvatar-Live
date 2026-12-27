import { useState, type FormEvent } from "react";
import { call, Refused, standIn, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import type { Language } from "../../kit/texts-core";
import { Busy, Button, Card, Empty, Notice, PageHead, Pager, Pill, Select, Table, TextInput, tell, Wrong } from "../../kit/ui";
import "./safety.css";

/** Module 14 (PDF 9): what we store and why, when it goes, and the audit log. Every text of the data map comes from the service in all three languages. */
type Words = Record<string, string>;
interface MapTable { name: string; where: string; keep: string; days: number | null; columns: { name: string; kind: string }[] }
interface MapFile { id: string; what: Words; where: string; keep: string; days: number | null }
interface Group { id: string; title: Words; whose: Words; why: Words; who: Words; tables: MapTable[]; files: MapFile[] }
interface DataMap { groups: Group[]; data_kinds: Record<string, Words>; where: Record<string, Words>; keep: Record<string, Words & { days: number | null }> }

/** "core.person" without the dot, so that it reads as a name and not as a key of a text: "person · core". */
const tableName = (name: string) => {
  const [schema, table] = name.split(".");
  return `${table.replace(/_/g, " ")} · ${schema}`;
};
const pick = (words: Words | undefined, language: Language) => (words ? words[language] || words.en : "");

function WhatWeStore() {
  const { t, language } = useTexts();
  const { data, error, again } = useCall<DataMap>("/safety/map");
  const [open, setOpen] = useState<string>("");
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  return (
    <>
      <PageHead title={t("safety.map.title")} text={t("safety.map.about")} />
      <Notice kind="warning" title={t("safety.map.proposal")}>
        <p>{t("safety.map.proposal_text")}</p>
      </Notice>
      <nav className="sf-jump" aria-label={t("safety.map.groups")}>
        {data.groups.map((g) => <a key={g.id} href={`#sf-${g.id}`} onClick={(e) => (e.preventDefault(), document.getElementById(`sf-${g.id}`)?.scrollIntoView({ behavior: "smooth" }))}>{pick(g.title, language)}</a>)}
      </nav>
      {data.groups.map((g) => (
        <section key={g.id} id={`sf-${g.id}`} className="ks-card sf-group" aria-labelledby={`sf-${g.id}-title`}>
          <h2 id={`sf-${g.id}-title`}>{pick(g.title, language)}</h2>
          <dl className="sf-facts">
            <div><dt>{t("safety.map.whose")}</dt><dd>{pick(g.whose, language)}</dd></div>
            <div><dt>{t("safety.map.why")}</dt><dd>{pick(g.why, language)}</dd></div>
            <div><dt>{t("safety.map.who")}</dt><dd>{pick(g.who, language)}</dd></div>
          </dl>
          {g.tables.length > 0 && (
            <Table
              title={pick(g.title, language)}
              rows={g.tables}
              rowKey={(r) => r.name}
              columns={[
                { title: t("safety.map.place"), cell: (r) => <span dir="ltr" className="sf-mono">{tableName(r.name)}</span> },
                { title: t("safety.map.kinds"), cell: (r) => <span className="sf-kinds">{[...new Set(r.columns.map((c) => c.kind))].filter((k) => k !== "key" && k !== "time").map((k) => <Pill key={k}>{pick(data.data_kinds[k], language)}</Pill>)}</span> },
                { title: t("safety.map.how_long"), cell: (r) => pick(data.keep[r.keep], language) },
                { title: t("safety.map.columns"), cell: (r) => (
                  <Button kind="ghost" small aria-expanded={open === r.name} onClick={() => setOpen(open === r.name ? "" : r.name)}>
                    {t("safety.map.columns_n", { n: r.columns.length })}
                  </Button>
                ) },
              ]}
            />
          )}
          {g.tables.filter((r) => r.name === open).map((r) => (
            <div key={r.name} className="sf-columns">
              <h3><span dir="ltr">{tableName(r.name)}</span></h3>
              <ul>
                {r.columns.map((c) => <li key={c.name}><span dir="ltr" className="sf-mono">{c.name.replace(/_/g, " ")}</span><span>{pick(data.data_kinds[c.kind], language)}</span></li>)}
              </ul>
              <p className="sf-where">{pick(data.where[r.where], language)}</p>
            </div>
          ))}
          {g.files.map((f) => (
            <div key={f.id} className="sf-file">
              <b>{pick(f.what, language)}</b>
              <span>{pick(data.where[f.where], language)}</span>
              <span>{pick(data.keep[f.keep], language)}</span>
            </div>
          ))}
          {g.tables.length > 0 && <p className="sf-where">{pick(data.where[g.tables[0].where], language)}</p>}
        </section>
      ))}
    </>
  );
}

interface DueRow { table: string; group: string; keep: string; days: number; rows: number; deletes: boolean }
interface SchoolDue { school_id: string; school: string; rows: DueRow[]; total: number; checks: { at: string; dry: boolean; by_uid: string; total: number }[] }
interface Due { practice: boolean; schools: SchoolDue[]; platform: DueRow[] }

function WhenDataGoes() {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Due>("/safety/due");
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const check = () => {
    setBusy(true);
    call<Due>("POST", "/safety/due").then(() => (setWrong(undefined), tell(t("safety.due.checked")), again()), setWrong).finally(() => setBusy(false));
  };
  const rows = (list: DueRow[], title: string) => (
    <Table
      title={title}
      rows={list}
      rowKey={(r) => r.table}
      columns={[
        { title: t("safety.map.place"), cell: (r) => <span dir="ltr" className="sf-mono">{tableName(r.table)}</span> },
        { title: t("safety.due.after"), cell: (r) => t("safety.due.days", { n: r.days }), number: true },
        { title: t("safety.due.rows"), cell: (r) => r.rows, number: true },
        { title: t("safety.due.then"), cell: (r) => (r.deletes ? <Pill kind="good">{t("safety.due.goes")}</Pill> : <Pill kind="warning">{t("safety.due.kept")}</Pill>) },
      ]}
    />
  );
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  return (
    <>
      <PageHead title={t("safety.due.title")} text={t("safety.due.about")}>
        <Button kind="primary" icon="again" onClick={check} disabled={busy}>{t("safety.due.check")}</Button>
      </PageHead>
      <Notice kind="info" title={t("safety.due.dry")}>
        <p>{t("safety.due.dry_text")}</p>
      </Notice>
      <Wrong error={wrong} />
      {data.schools.map((s) => (
        <Card key={s.school_id} title={s.school}>
          <p className="sf-lead">{s.total ? t("safety.due.total", { n: s.total }) : t("safety.due.none")}</p>
          {rows(s.rows, s.school)}
          <h3 className="sf-small-head">{t("safety.due.last")}</h3>
          {s.checks.length ? (
            <ul className="sf-checks">
              {s.checks.map((c) => <li key={c.at}>{date(c.at, { dateStyle: "medium", timeStyle: "short" })} · {c.dry ? t("safety.due.was_dry") : t("safety.due.was_real")} · {t("safety.due.total", { n: c.total })}</li>)}
            </ul>
          ) : <Empty title={t("safety.due.never")} />}
        </Card>
      ))}
      {data.platform.length > 0 && <Card title={t("safety.due.uavatar")}>{rows(data.platform, t("safety.due.uavatar"))}</Card>}
    </>
  );
}

interface Line { n: number; at: string; who: string; who_uid: string; what: string; target: string; detail: Record<string, unknown> }
interface Log { place: string; places: { id: string; name: string }[]; lines: Line[]; total: number; page: number; pages: number; whats: string[]; whole: boolean }
interface Filter { place: string; what: string; who: string; text: string; since: string; until: string }
const EMPTY: Filter = { place: "", what: "", who: "", text: "", since: "", until: "" };
const query = (f: Filter, page = 1) => new URLSearchParams(Object.entries({ ...f, page: String(page) }).filter(([, v]) => v)).toString();

/** A file from the service, with the person that the practice pages stand for. */
async function download(path: string) {
  const answer = await fetch(`/school-api${path}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} });
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
  const name = /filename="([^"]+)"/.exec(answer.headers.get("content-disposition") ?? "")?.[1] ?? "audit-log.csv";
  const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await answer.blob()), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

function AuditLog({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const [filter, setFilter] = useState<Filter>(EMPTY);
  const [page, setPage] = useState(1);
  const { data, error, again } = useCall<Log>(`/safety/log?${query(filter, page)}`);
  const [wrong, setWrong] = useState<Refused>();
  const uavatar = me.roles.includes("platform_admin");
  const what = (kind: string) => {
    const said = t(`safety.what.${kind}`);
    return said === `safety.what.${kind}` ? kind.replace(".", " · ").replace(/_/g, " ") : said;
  };
  const part = (word: string) => {
    const said = t(`safety.part.${word}`);
    return said === `safety.part.${word}` ? word : said;
  };
  const search = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as unknown as Filter;
    setFilter({ ...EMPTY, ...f });
    setPage(1);
  };
  const exported = () => download(`/safety/log/export?${query(filter)}`).then(() => (setWrong(undefined), tell(t("safety.log.exported"))), setWrong);
  return (
    <>
      <PageHead title={t("safety.log.title")} text={t(uavatar ? "safety.log.about_uavatar" : "safety.log.about")}>
        <Button icon="upload" onClick={exported} disabled={!data?.total}>{t("safety.log.export")}</Button>
      </PageHead>
      <Card title={t("safety.log.filter")}>
        <form className="sf-filters" onSubmit={search} onReset={() => (setFilter(EMPTY), setPage(1))}>
          {data && data.places.length > 1 && <Select label={t("safety.log.place")} name="place" defaultValue={data.place} options={data.places.map((p) => ({ value: p.id, label: p.name }))} />}
          <Select label={t("safety.log.what")} name="what" defaultValue={filter.what} options={[{ value: "", label: t("safety.log.all") }, ...[...new Set((data?.whats ?? []).map((w) => `${w.split(".")[0]}.`))].map((w) => ({ value: w, label: t("safety.log.all_of", { part: part(w.slice(0, -1)) }) })), ...(data?.whats ?? []).map((w) => ({ value: w, label: what(w) }))]} />
          <TextInput label={t("safety.log.who")} name="who" defaultValue={filter.who} maxLength={120} optional hint={t("safety.log.who_hint")} />
          <TextInput label={t("safety.log.text")} name="text" defaultValue={filter.text} maxLength={200} optional />
          <TextInput label={t("safety.log.since")} name="since" type="date" defaultValue={filter.since} optional />
          <TextInput label={t("safety.log.until")} name="until" type="date" defaultValue={filter.until} optional />
          <div className="ks-row sf-filters__do">
            <Button kind="primary" type="submit" icon="compass">{t("kit.search")}</Button>
            <Button type="reset">{t("safety.log.reset")}</Button>
          </div>
        </form>
      </Card>
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("kit.entries", { n: data.total })}>
          {data.whole ? <Notice kind="good" title={t("safety.log.whole")}><p>{t("safety.log.whole_text")}</p></Notice> : <Notice kind="bad" title={t("safety.log.broken")} />}
          <Table
            title={t("safety.log.title")}
            rows={data.lines}
            rowKey={(l) => String(l.n)}
            columns={[
              { title: t("safety.log.when"), cell: (l) => date(l.at, { dateStyle: "medium", timeStyle: "medium" }) },
              { title: t("safety.log.person"), cell: (l) => (l.who ? <span><span dir="auto">{l.who}</span> <small dir="ltr" className="sf-mono">{l.who_uid}</small></span> : <span className="sf-muted">{t("safety.log.system")}</span>) },
              { title: t("safety.log.what"), cell: (l) => <span className="sf-what">{what(l.what)}{l.detail.practice === "yes" && <Pill kind="warning">{t("safety.log.practice")}</Pill>}</span> },
              { title: t("safety.log.target"), cell: (l) => <span dir="auto" className="sf-mono sf-break">{l.target}</span> },
              { title: t("safety.log.detail"), cell: (l) => <span dir="auto" className="sf-detail">{Object.entries(l.detail).filter(([k]) => k !== "practice").map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ")}</span> },
            ]}
          />
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </Card>
      )}
    </>
  );
}

const EVERYONE: Page["roles"] = ["student", "teacher", "school_admin", "guardian", "platform_admin"];
export const pages: Page[] = [
  { path: "/safety/map", title: "safety.map.title", roles: EVERYONE, menu: { order: 140, icon: "shield" }, view: WhatWeStore },
  { path: "/safety/log", title: "safety.log.title", roles: ["school_admin", "platform_admin"], menu: { order: 141, icon: "layout" }, view: AuditLog },
  { path: "/safety/deletion", title: "safety.due.title", roles: ["school_admin", "platform_admin"], menu: { order: 142, icon: "again" }, view: WhenDataGoes },
];
