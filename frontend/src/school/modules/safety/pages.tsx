import { useRef, useState, type FormEvent } from "react";
import { call, Refused, standIn, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { go, link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Empty, Notice as Told, PageHead, Pager, Pill, Select, Table, Tabs, tell, TextInput, Wrong } from "../../kit/ui";
import { Notice } from "./Notice";
import "./safety.css";

/** Module 14 (PDF 9): the audit log with what is unusual on top, how long data stays with the clean-up, and what we store.
 * Every word of the data map comes from the service in all three languages; so do the details of a line, in the language of the page (school/modules/safety/words.py):
 * the file that somebody saves says the same as the page. */
type Words = Record<string, string>;

/** The words of this module: a sentence of the data map in the user's language, the name of an action and of a part, who did something. */
function useWords() {
  const { t, language, date } = useTexts();
  const known = (key: string, otherwise: string) => {
    const said = t(key);
    return said === key ? otherwise : said;
  };
  const plain = (word: string) => word.replace(/[._]/g, " ");
  return {
    t, language, date,
    pick: (words: Words | null | undefined) => (words ? words[language] || words.en : ""),
    what: (kind: string) => known(`safety.what.${kind}`, plain(kind)),
    part: (module: string) => known(`safety.part.${module}`, plain(module)),
    /** Who did it: his name, or what is known about somebody who has none here. */
    doer: (l: { who: string; by: By }) => (l.by ? t(l.by === "key" && !l.who ? "safety.by.unknown" : `safety.by.${l.by}`, { name: l.who }) : l.who),
  };
}

// ---- what happened

type By = "" | "itself" | "key" | "uavatar" | "deleted" | "unknown"; // "": a person of this list, with his name
interface Line { n: number; at: string; who: string; who_uid: string; by: By; module: string; what: string; target: string; target_name: string; about: string; said: { key: string; value: string }[]; hidden: number; practice: boolean }
interface Log { whose: string; zone: string; lines: Line[]; total: number; page: number; pages: number; modules: Record<string, string[]> }
interface Unusual { kind: string; day: string; n: number; last: string; who: string; who_uid: string; by: By; address: string; calls: string[]; module: string; what: string; practice: boolean }
interface Filter { module: string; what: string; who: string; text: string; since: string; until: string }
const EMPTY: Filter = { module: "", what: "", who: "", text: "", since: "", until: "" };
const query = (f: Filter, page = 1) => new URLSearchParams(Object.entries({ ...f, page: String(page) }).filter(([, v]) => v)).toString();

/** A file from the service, with the person that the practice pages stand for. */
async function download(path: string) {
  const answer = await fetch(`/school-api${path}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} });
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
  const name = /filename="([^"]+)"/.exec(answer.headers.get("content-disposition") ?? "")?.[1] ?? "audit-log.csv";
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(await answer.blob()), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
}

const HEAVY = new Set(["refused", "wrong_sign_ins", "wrong_from_address"]);

/** On top of the log: what somebody should look at, and whether the log itself is whole. */
function WorthALook({ show }: { show: (f: Filter) => void }) {
  const { t, date, what, doer } = useWords();
  const { data, error, again } = useCall<Unusual[]>("/safety/log/unusual");
  const { data: chain } = useCall<{ whole: boolean; lines: number }>("/safety/log/check");
  const day = (d: string) => date(`${d}T12:00:00`, { dateStyle: "medium" });
  return (
    <Card title={t("safety.look.title")}>
      {chain && !chain.whole && <Told kind="bad" title={t("safety.log.broken")}><p>{t("safety.log.broken_text")}</p></Told>}
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && data.length === 0 && chain?.whole !== false && <p className="sf-calm">{t("safety.look.nothing")}</p>}
      {data && data.length > 0 && (
        <ul className="sf-look">
          {data.map((u, i) => (
            <li key={`${u.kind}${u.by}${u.who}${u.who_uid}${u.address}${u.day}`}>
              <div className="sf-look__say">
                <b id={`look-${i}`}>{t(`safety.look.${u.kind}`, { n: u.n })}</b>
                <span className="sf-look__who">
                  {u.address ? <bdi dir="ltr">{u.address}</bdi> : <bdi>{doer(u)}</bdi>} · {day(u.day)}
                  {u.what && !HEAVY.has(u.kind) && <> · {what(u.what)}</>}
                </span>
                <p className="sf-look__means">{t(`safety.look.${u.kind}.means`)}</p>
                {u.calls.length > 0 && <small className="sf-look__calls">{t("safety.look.calls")} {u.calls.map((c) => <bdi key={c} dir="ltr" className="sf-mono">{c.replace(/\{[^}]*\}/g, "…")}</bdi>)}</small>}
              </div>
              <div className="sf-look__do">
                <Pill kind={HEAVY.has(u.kind) ? "bad" : "warning"}>{t(HEAVY.has(u.kind) ? "safety.look.check" : "safety.look.read")}</Pill>
                {u.practice && <Pill>{t("safety.log.practice")}</Pill>}
                {u.module && <Button small aria-describedby={`look-${i}`} onClick={() => show({ ...EMPTY, module: u.module, what: u.what, who: u.who_uid, since: u.day, until: u.day })}>{t("safety.look.show")}</Button>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {chain?.whole && <p className="sf-calm">{t("safety.log.whole", { n: chain.lines })}</p>}
    </Card>
  );
}

function WhatHappened() {
  const { t, language, date, what, part, doer } = useWords();
  const [filter, setFilter] = useState<Filter>(EMPTY);
  const [page, setPage] = useState(1);
  const [module, setModule] = useState("");
  const lines = useRef<HTMLElement>(null);
  const [form, setForm] = useState(0); // a new number: the fields show the filter that somebody else set
  const { data, error, again } = useCall<Log>(`/safety/log?${query(filter, page)}&language=${language}`);
  const [wrong, setWrong] = useState<Refused>();
  const use = (f: Filter) => (setFilter(f), setPage(1), setModule(f.module), setForm((n) => n + 1), setWrong(undefined));
  const search = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setFilter({ ...EMPTY, ...(Object.fromEntries(new FormData(e.currentTarget)) as unknown as Filter) });
    setPage(1);
  };
  const exported = () => download(`/safety/log/export?${query(filter)}&language=${language}`).then(() => (setWrong(undefined), tell(t("safety.log.exported"))), setWrong);
  const filtered = Object.values(filter).some(Boolean);
  const actions = data ? (module ? data.modules[module] ?? [] : Object.values(data.modules).flat()) : [];
  return (
    <>
      <WorthALook show={(f) => (use(f), lines.current?.scrollIntoView({ behavior: "smooth" }), lines.current?.focus({ preventScroll: true }))} />
      <section ref={lines} tabIndex={-1} className="ks-card sy-log" aria-labelledby="sf-lines-title">
        <div className="sy-head">
          <h2 id="sf-lines-title">{t("safety.log.title")}</h2>
          <Button icon="upload" onClick={exported} disabled={!data?.total}>{t("safety.log.export")}</Button>
        </div>
        <form key={form} className="sf-filters" onSubmit={search} onReset={() => use(EMPTY)}>
          <Select label={t("safety.log.part")} name="module" value={module} onChange={(e) => setModule(e.target.value)} options={[{ value: "", label: t("safety.log.all") }, ...Object.keys(data?.modules ?? {}).map((m) => ({ value: m, label: part(m) }))]} />
          <Select key={module} label={t("safety.log.what")} name="what" defaultValue={actions.includes(filter.what) ? filter.what : ""} options={[{ value: "", label: t("safety.log.all") }, ...actions.map((w) => ({ value: w, label: what(w) }))]} />
          <TextInput label={t("safety.log.who")} name="who" defaultValue={filter.who} maxLength={120} optional hint={t("safety.log.who_hint")} />
          <TextInput label={t("safety.log.text")} name="text" defaultValue={filter.text} maxLength={200} optional hint={t("safety.log.text_hint")} />
          <TextInput label={t("safety.log.since")} name="since" type="date" defaultValue={filter.since} optional />
          <TextInput label={t("safety.log.until")} name="until" type="date" defaultValue={filter.until} optional />
          <div className="ks-row sf-filters__do">
            <Button kind="primary" type="submit">{t("kit.search")}</Button>
            <Button type="reset">{t("safety.log.reset")}</Button>
          </div>
        </form>
        <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
        {!data && !error && <Busy />}
        {data && (
          <>
            <p className="sy-count" role="status">{t(filtered ? "safety.log.found" : "safety.log.lines", { n: data.total })}</p>
            {data.lines.length === 0 ? <Empty title={t("safety.log.none")} /> : (
              <Table
                title={t("safety.log.title")}
                rows={data.lines}
                rowKey={(l) => String(l.n)}
                columns={[
                  { title: t("safety.log.when"), cell: (l) => <span className="sf-when">{date(l.at, { dateStyle: "medium", timeStyle: "short", timeZone: data.zone })}</span> },
                  { title: t("safety.log.person"), cell: (l) => (l.by ? <span className="sf-muted">{doer(l)}</span> : <span className="sf-two"><bdi>{l.who}</bdi><small dir="ltr" className="sf-mono">{l.who_uid}</small></span>) },
                  { title: t("safety.log.what"), cell: (l) => <span className="sf-two"><b>{what(l.what)}</b><small>{part(l.module)}{l.practice && <> · {t("safety.log.practice")}</>}</small></span> },
                  { title: t("safety.log.target"), cell: (l) => <bdi className="sf-break">{l.about}</bdi> },
                  { title: t("safety.log.detail"), cell: (l) => (
                    <span className="sf-detail">
                      {l.said.map((d) => <span key={d.key}>{d.key}: <bdi>{d.value}</bdi></span>)}
                      {l.hidden > 0 && <em>{t("safety.log.hidden", { n: l.hidden })}</em>}
                    </span>
                  ) },
                ]}
              />
            )}
            <Pager page={data.page} pages={data.pages} onPage={setPage} />
          </>
        )}
      </section>
    </>
  );
}

// ---- how long data stays

interface KeepRule { kind: string; name: Words; note: Words; days: number; proposal: number; least: number; most: number; fixed: boolean; tables: Words[] }
interface Keep { whose: string; practice: boolean; zone: string; rules: KeepRule[]; by_itself: { what: Words; how: Words }[]; last: { at: string; who: string; by: By; total: number }[] }
interface Going { what: Words; kind: Words; days: number; rows: number; oldest: string | null; along: { what: Words; rows: number }[]; people: { uid: string; name: string }[]; stuck: number }
interface Look { at: string; mark: string; total: number; zone: string; going: Going[] }

function Rule({ rule, onSaved }: { rule: KeepRule; onSaved: (k: Keep) => void }) {
  const { t, pick } = useWords();
  const [days, setDays] = useState(String(rule.days));
  const [wrong, setWrong] = useState<Refused>();
  const save = (n: number) => call<Keep>("PUT", `/safety/keep/${rule.kind}`, { days: n }).then((k) => (setWrong(undefined), setDays(String(n)), onSaved(k), tell(t("safety.keep.saved"))), setWrong);
  return (
    <li className="sf-rule">
      <div className="sf-rule__what">
        <h3 id={`keep-${rule.kind}`}>{pick(rule.name)}</h3>
        <p>{pick(rule.note)}</p>
        <details>
          <summary>{t("safety.keep.holds", { n: rule.tables.length })}</summary>
          <ul>{rule.tables.map((w) => <li key={w.en}>{pick(w)}</li>)}</ul>
        </details>
      </div>
      {rule.fixed ? (
        <div className="sf-rule__days"><b>{t("safety.keep.days", { n: rule.days })}</b><Pill>{t("safety.keep.fixed")}</Pill></div>
      ) : (
        <form className="sf-rule__days" onSubmit={(e) => (e.preventDefault(), void save(Number(days)))}>
          <TextInput label={t("safety.keep.label")} type="number" inputMode="numeric" min={rule.least} max={rule.most} value={days} onChange={(e) => setDays(e.target.value)} hint={t("safety.keep.between", { least: rule.least, most: rule.most })} />
          <div className="ks-row">
            <Button type="submit" kind="primary" small disabled={!days || Number(days) === rule.days} aria-describedby={`keep-${rule.kind}`}>{t("kit.save")}</Button>
            {rule.days !== rule.proposal && <Button small onClick={() => save(rule.proposal)}>{t("safety.keep.proposal", { n: rule.proposal })}</Button>}
          </div>
          <Wrong error={wrong} />
        </form>
      )}
    </li>
  );
}

function CleanUp({ onDone }: { onDone: () => void }) {
  const { t, pick, date } = useWords();
  const [look, setLook] = useState<Look>();
  const [sure, setSure] = useState(false);
  const [done, setDone] = useState<number>();
  const [busy, setBusy] = useState(false); // while it deletes nobody can close the question: that would stop nothing
  const [wrong, setWrong] = useState<Refused>();
  const see = () => (setDone(undefined), call<Look>("GET", "/safety/clean-up").then((l) => (setWrong(undefined), setLook(l)), setWrong));
  const yes = () => {
    const at = look!;
    setBusy(true);
    return call<{ total: number }>("POST", "/safety/clean-up", { at: at.at, mark: at.mark }).then(
      (d) => (setDone(d.total), setLook(undefined), setSure(false), setWrong(undefined), onDone()),
      (e: Refused) => (setWrong(e), setLook(undefined), setSure(false)),
    ).finally(() => setBusy(false));
  };
  return (
    <Card title={t("safety.clean.title")}>
      <p>{t("safety.clean.about")}</p>
      <div className="ks-row"><Button kind="primary" onClick={see}>{t(look ? "safety.clean.look_again" : "safety.clean.look")}</Button></div>
      <Wrong error={wrong} />
      {done !== undefined && <Told kind="good" title={t("safety.clean.done", { n: done })}><p>{t("safety.clean.done_text")}</p></Told>}
      {look && look.going.length === 0 && <Told kind="good" title={t("safety.clean.nothing")} />}
      {look && look.going.length > 0 && (
        <>
          <p className="sy-count" role="status">{t("safety.clean.would", { n: look.total })}</p>
          <Table
            title={t("safety.clean.title")}
            rows={look.going}
            rowKey={(g) => g.what.en}
            columns={[
              { title: t("safety.clean.what"), cell: (g) => <span className="sf-two"><b>{pick(g.what)}</b><small>{pick(g.kind)}</small></span> },
              { title: t("safety.clean.after"), cell: (g) => t("safety.keep.days", { n: g.days }) },
              { title: t("safety.clean.oldest"), cell: (g) => (g.oldest ? date(g.oldest, { dateStyle: "medium", timeZone: look.zone }) : "") },
              { title: t("safety.clean.rows"), cell: (g) => g.rows, number: true },
              { title: t("safety.clean.along"), cell: (g) => (
                <span className="sf-detail">
                  {g.along.map((a) => <span key={a.what.en}>{pick(a.what)}: {a.rows}</span>)}
                  {g.stuck > 0 && <em>{t("safety.clean.stuck", { n: g.stuck })}</em>}
                  {!g.along.length && !g.stuck && <span>{t("safety.clean.alone")}</span>}
                </span>
              ) },
            ]}
          />
          {look.going.filter((g) => g.people.length > 0).map((g) => (
            <div key={g.what.en} className="sf-people">
              <b>{t("safety.clean.people")}</b>
              <ul>
                {g.people.map((p) => <li key={p.uid}><bdi>{p.name}</bdi> <small dir="ltr" className="sf-mono">{p.uid}</small></li>)}
                {g.rows > g.people.length && <li>{t("safety.clean.more", { n: g.rows - g.people.length })}</li>}
              </ul>
            </div>
          ))}
          {look.total > 0 && <div className="ks-row"><Button kind="danger" onClick={() => setSure(true)}>{t("safety.clean.delete", { n: look.total })}</Button></div>}
        </>
      )}
      {look && (
        <Dialog open={sure} title={t("safety.clean.sure", { n: look.total })} busy={busy} onClose={() => setSure(false)}>
          <div className="sf-sure">
            <p>{t("safety.clean.sure_text")}</p>
            <div className="ks-row">
              <Button kind="danger" onClick={yes}>{t("safety.clean.yes")}</Button>
              <Button data-first disabled={busy} onClick={() => setSure(false)}>{t("kit.cancel")}</Button>
            </div>
          </div>
        </Dialog>
      )}
    </Card>
  );
}

function HowLong() {
  const { t, pick, date, doer } = useWords();
  const { data, error, again } = useCall<Keep>("/safety/keep");
  const [saved, setSaved] = useState<Keep>();
  const keep = saved ?? data;
  if (!keep) return error ? <Wrong error={error} again={again} /> : <Busy />;
  return (
    <>
      <Told kind="warning" title={t("safety.map.proposal")}><p>{t("safety.map.proposal_text")}</p></Told>
      <CleanUp onDone={() => (setSaved(undefined), again())} />
      <Card title={t("safety.keep.title")}>
        <p>{t("safety.keep.about")}</p>
        <ul className="sf-rules">{keep.rules.map((r) => <Rule key={`${r.kind}${r.days}`} rule={r} onSaved={setSaved} />)}</ul>
      </Card>
      <Card title={t("safety.keep.last")}>
        {keep.last.length ? (
          <ul className="sf-list">{keep.last.map((c) => <li key={c.at}><b>{date(c.at, { dateStyle: "medium", timeStyle: "short", timeZone: keep.zone })}</b><span>{t("safety.clean.done", { n: c.total })}</span><bdi className="sf-muted">{doer(c)}</bdi></li>)}</ul>
        ) : <p className="sf-calm">{t("safety.keep.never")}</p>}
        <p className="sf-calm">{t("safety.keep.by_hand")}</p>
      </Card>
      {keep.by_itself.length > 0 && (
        <Card title={t("safety.keep.itself")}>
          <ul className="sf-list">{keep.by_itself.map((o) => <li key={o.what.en}><b>{pick(o.what)}</b><span>{pick(o.how)}</span></li>)}</ul>
        </Card>
      )}
    </>
  );
}

function Safety({ me, at }: { me: Me; at: "log" | "keep" }) {
  const { t } = useTexts();
  const uavatar = me.roles.includes("platform_admin");
  return (
    <>
      <PageHead title={t("safety.title")} text={t(uavatar ? "safety.about_uavatar" : "safety.about")}>
        <a className="uav-btn uav-btn--secondary" href={link("/safety/map")}>{t("safety.map.title")}</a>
      </PageHead>
      <Tabs<"log" | "keep"> label={t("safety.title")} at={at} onAt={(id) => go(id === "log" ? "/safety" : "/safety/keep")} tabs={[
        { id: "log", label: t("safety.tab.log"), panel: at === "log" && <WhatHappened /> },
        { id: "keep", label: t("safety.tab.keep"), panel: at === "keep" && <HowLong /> },
      ]} />
    </>
  );
}

// ---- what we store

interface MapTable { name: string; what: Words; where: string; keep: string; days: number | null; self: Words | null; readers: string[]; columns: { name: string; kind: string }[] }
interface MapFile { id: string; what: Words; where: string; keep: string; self: Words | null }
interface Group { id: string; title: Words; whose: Words; why: Words; who: Words; tables: MapTable[]; files: MapFile[] }
interface DataMap { whose: string; groups: Group[]; data_kinds: Record<string, Words>; where: Record<string, Words>; keep: Record<string, { name: Words; note: Words }> }

function WhatWeStore({ me }: { me: Me }) {
  const { t, pick } = useWords();
  const { data, error, again } = useCall<DataMap>("/safety/map");
  if (!data) return error ? <Wrong error={error} again={again} /> : <Busy />;
  const exact = me.roles.includes("school_admin") || me.roles.includes("platform_admin"); // names of tables and columns help only the office and UAvatar
  const stays = (r: MapTable) => (r.days === null ? pick(data.keep[r.keep].name) : t("safety.keep.days", { n: r.days }));
  return (
    <>
      <PageHead title={t("safety.map.title")} text={t("safety.map.about")} />
      <Told kind="warning" title={t("safety.map.proposal")}><p>{t("safety.map.proposal_text")}</p></Told>
      <nav className="sf-jump" aria-label={t("safety.map.groups")}>
        {data.groups.map((g) => <a key={g.id} href={`#sf-${g.id}`} onClick={(e) => (e.preventDefault(), document.getElementById(`sf-${g.id}`)?.scrollIntoView({ behavior: "smooth" }))}>{pick(g.title)}</a>)}
      </nav>
      {data.groups.map((g) => (
        <section key={g.id} id={`sf-${g.id}`} className="ks-card sf-group" aria-labelledby={`sf-${g.id}-title`}>
          <h2 id={`sf-${g.id}-title`}>{pick(g.title)}</h2>
          <dl className="sf-facts">
            <div><dt>{t("safety.map.whose")}</dt><dd>{pick(g.whose)}</dd></div>
            <div><dt>{t("safety.map.why")}</dt><dd>{pick(g.why)}</dd></div>
            <div><dt>{t("safety.map.who")}</dt><dd>{pick(g.who)}</dd></div>
            {g.tables.length > 0 && <div><dt>{t("safety.map.how_long")}</dt><dd>{[...new Set(g.tables.map(stays))].join(" · ")}</dd></div>}
          </dl>
          {g.tables.length > 0 && (
            <details className="sf-all" open={exact && window.innerWidth > 720}>
              <summary>{t("safety.map.all", { n: g.tables.length })}</summary>
              <Table
                title={pick(g.title)}
                rows={g.tables}
                rowKey={(r) => r.name}
                columns={[
                  { title: t("safety.map.what"), cell: (r) => <b>{pick(r.what)}</b> },
                  { title: t("safety.map.kinds"), cell: (r) => <span className="sf-kinds">{[...new Set(r.columns.map((c) => c.kind))].filter((k) => k !== "key" && k !== "time").map((k) => <span key={k}>{pick(data.data_kinds[k])}</span>)}</span> },
                  { title: t("safety.map.how_long"), cell: (r) => <span className="sf-two"><span>{stays(r)}</span>{r.self && <small>{pick(r.self)}</small>}</span> },
                  ...(exact ? [{ title: t("safety.map.exact"), cell: (r: MapTable) => (
                    <details className="sf-exact">
                      <summary>{t("safety.map.columns_n", { n: r.columns.length })}</summary>
                      <p><bdi dir="ltr" className="sf-mono">{r.name}</bdi></p>
                      <p>{t("safety.map.reads")} {r.readers.length ? r.readers.map((w) => t(`safety.reads.${w}`)).join(", ") : t("safety.reads.nobody")}</p>
                      <ul>{r.columns.map((c) => <li key={c.name}><bdi dir="ltr" className="sf-mono">{c.name}</bdi> <span>{pick(data.data_kinds[c.kind])}</span></li>)}</ul>
                    </details>
                  ) }] : []),
                ]}
              />
            </details>
          )}
          {g.files.length > 0 && (
            <ul className="sf-list">
              {g.files.map((f) => <li key={f.id}><b>{pick(f.what)}</b><span>{pick(f.self) || pick(data.keep[f.keep].name)}</span><span className="sf-muted">{pick(data.where[f.where])}</span></li>)}
            </ul>
          )}
          {g.tables.length > 0 && <p className="sf-calm">{t("safety.map.where")} {pick(data.where[g.tables[0].where])}</p>}
        </section>
      ))}
    </>
  );
}

const OFFICE: Page["roles"] = ["school_admin", "platform_admin"];
const EVERYONE: Page["roles"] = ["student", "teacher", "school_admin", "guardian", "platform_admin"];
export const pages: Page[] = [
  { path: "/safety", title: "safety.title", roles: OFFICE, menu: { order: 140, icon: "shield" }, view: ({ me }) => <Safety me={me} at="log" /> },
  { path: "/safety/keep", title: "safety.tab.keep", roles: OFFICE, view: ({ me }) => <Safety me={me} at="keep" /> },
  { path: "/safety/map", title: "safety.map.title", roles: EVERYONE, menu: { order: 141, icon: "layout" }, view: WhatWeStore },
  { path: "/safety/notice", title: "safety.notice", roles: EVERYONE, view: Notice },
];
