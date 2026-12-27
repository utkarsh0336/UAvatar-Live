import { useState, type FormEvent, type ReactNode } from "react";
import { call, Refused, upload, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Check, Dialog, Empty, FileDrop, Icon, Notice, PageHead, Pager, pageCount, pageOf, Pill, Progress, Select, Table, TextInput, tell, Wrong } from "../../kit/ui";
import { chosenSchool, download, MOST_BYTES, SCOPES, tryCall, type Account, type Fault, type Key, type Lists as ListFacts, type MadeKey, type Overview, type Preview, type School, type Scope } from "./parts";
import "./links.css";

/** Module 11 (PDF section 14): keys for other programs with their description, student lists in and out (OneRoster 1.2 and Excel), Google and Microsoft prepared. */

const isAdmin = (me: Me) => me.roles.includes("platform_admin") && !me.roles.includes("school_admin");
const refused = (e: unknown) => (e instanceof Refused ? e : new Refused(0, { say: String(e), do: "", code: "mistake" }));

/** The four parts of this module, as a row of links at the top of each page. */
function Nav({ me, at }: { me: Me; at: string }) {
  const { t } = useTexts();
  const parts = [
    { path: "/links", label: t("links.nav.start") },
    { path: "/links/keys", label: t("links.nav.keys") },
    { path: "/links/docs", label: t("links.nav.docs") },
    ...(isAdmin(me) ? [] : [{ path: "/links/lists", label: t("links.nav.lists") }, { path: "/links/accounts", label: t("links.nav.accounts") }]),
  ];
  return (
    <nav className="lk-nav" aria-label={t("links.title")}>
      {parts.map((p) => (
        <a key={p.path} href={link(p.path)} aria-current={p.path === at ? "page" : undefined}>
          {p.label}
        </a>
      ))}
    </nav>
  );
}

/** UAvatar's admin chooses the school first; the office of a school always works for its own. */
function useSchool(me: Me) {
  const admin = isAdmin(me);
  const schools = useCall<School[]>(admin ? "/links/schools" : "");
  const [own, setOwn] = useState(chosenSchool.get());
  const id = admin ? (schools.data?.some((s) => s.id === own) ? own : schools.data?.[0]?.id ?? "") : "";
  const choose = (value: string) => (chosenSchool.set(value), setOwn(value));
  return { admin, id, query: admin ? (id ? `?school=${id}` : "") : "", ready: !admin || !!id, schools, choose };
}

function SchoolChoice({ s }: { s: ReturnType<typeof useSchool> }) {
  const { t } = useTexts();
  if (!s.admin) return null;
  if (!s.schools.data) return s.schools.error ? <Wrong error={s.schools.error} again={s.schools.again} /> : <Busy />;
  return (
    <div className="lk-school">
      <Select label={t("links.school")} value={s.id} onChange={(e) => s.choose(e.target.value)} options={s.schools.data.map((x) => ({ value: x.id, label: x.name }))} />
    </div>
  );
}

// ---- the start page of this part

function Start({ me }: { me: Me }) {
  const { t } = useTexts();
  const s = useSchool(me);
  const { data, error, again } = useCall<Overview>(s.ready ? `/links/overview${s.query}` : "");
  const tile = (path: string, icon: Parameters<typeof Icon>[0]["name"], title: string, text: string, state: ReactNode) => (
    <a className="ks-card ks-card--link lk-tile" href={link(path)}>
      <span className="lk-tile__icon"><Icon name={icon} size={26} /></span>
      <b className="lk-tile__title">{title}</b>
      <span className="uav-muted">{text}</span>
      <span className="lk-tile__state">{state}</span>
    </a>
  );
  return (
    <>
      <Nav me={me} at="/links" />
      <PageHead title={t("links.title")} text={t("links.about")} />
      <SchoolChoice s={s} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <div className="lk-tiles">
          {tile("/links/keys", "shield", t("links.keys.title"), t("links.start.keys"), <Pill kind={data.keys_active ? "good" : "info"}>{t("links.start.keys_active", { n: data.keys_active })}</Pill>)}
          {tile("/links/docs", "code", t("links.docs.title"), t("links.start.docs"), <Pill>{t("links.start.docs_calls", { n: CALLS.length })}</Pill>)}
          {!s.admin && tile("/links/lists", "upload", t("links.lists.title"), t("links.start.lists"), <Pill>{t("links.start.students", { n: data.students })}</Pill>)}
          {!s.admin && tile("/links/accounts", "compass", t("links.accounts.title"), t("links.start.accounts"), <Pill kind="warning">{t("links.account_needed")}</Pill>)}
        </div>
      )}
      <Card title={t("links.start.next_title")}>
        <ul className="lk-later">
          <li>{t("links.start.next_sign_in")}</li>
          <li>{t("links.start.next_lti")}</li>
        </ul>
      </Card>
    </>
  );
}

// ---- keys

function scopeName(t: (k: string) => string, scope: Scope) {
  return t(`links.scope.${scope.replace(".", "_")}`);
}

function Keys({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const s = useSchool(me);
  const { data, error, again } = useCall<Key[]>(s.ready ? `/links/keys${s.query}` : "");
  const [making, setMaking] = useState(false);
  const [made, setMade] = useState<MadeKey>();
  const [ending, setEnding] = useState<Key>();
  const [wrong, setWrong] = useState<Refused>();
  const when = (at: string | null) => (at ? date(at, { dateStyle: "medium", timeStyle: "short" }) : t("links.keys.never"));
  const stateOf = (k: Key) =>
    k.state === "active" ? <Pill kind="good">{t("links.keys.state_active")}</Pill> : k.state === "ended" ? <Pill>{t("links.keys.state_ended")}</Pill> : <Pill kind="bad">{t(k.revoked_why === "in_address" ? "links.keys.state_in_address" : "links.keys.state_revoked")}</Pill>;
  const revoke = (k: Key) =>
    call<Key>("POST", `/links/keys/${k.id}/revoke${s.query}`).then(
      () => (setEnding(undefined), setWrong(undefined), tell(t("links.keys.revoked", { name: k.name })), again()),
      (e) => (setEnding(undefined), setWrong(refused(e))),
    );

  return (
    <>
      <Nav me={me} at="/links/keys" />
      <PageHead title={t("links.keys.title")} text={t("links.keys.about")}>
        <Button kind="primary" icon="plus" disabled={!s.ready} onClick={() => setMaking(true)}>{t("links.keys.new")}</Button>
      </PageHead>
      <SchoolChoice s={s} />
      <Notice title={t("links.keys.safe_title")}>
        <p>{t("links.keys.safe")}</p>
      </Notice>
      <Wrong error={wrong ?? error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("kit.entries", { n: data.length })}>
          {data.length ? (
            <Table
              title={t("links.keys.title")}
              rows={data}
              rowKey={(k) => k.id}
              columns={[
                { title: t("links.keys.name"), cell: (k) => (<span className="lk-keyname"><b dir="auto">{k.name}</b><code dir="ltr">{k.prefix}…</code>{k.practice && <Pill kind="info">{t("links.practice")}</Pill>}</span>) },
                { title: t("links.keys.rights"), cell: (k) => <span className="lk-scopes">{k.scopes.map((x) => <span key={x} className="lk-scope">{scopeName(t, x)}</span>)}</span> },
                { title: t("links.keys.made"), cell: (k) => (<span className="lk-two"><span dir="auto">{k.made_by_name}</span><span className="uav-muted uav-small">{date(k.made_at)}</span></span>) },
                { title: t("links.keys.until"), cell: (k) => date(k.expires_at) },
                { title: t("links.keys.last_use"), cell: (k) => when(k.last_used_at) },
                { title: t("links.keys.uses"), cell: (k) => k.uses.toLocaleString(), number: true },
                { title: t("links.keys.limit"), cell: (k) => t("links.keys.per_minute", { n: k.per_minute }), number: true },
                { title: t("links.keys.state"), cell: stateOf },
                { title: t("links.keys.do"), cell: (k) => (k.state === "active" ? <Button small kind="ghost" onClick={() => setEnding(k)}>{t("links.keys.revoke")}</Button> : <span className="uav-muted uav-small">{k.revoked_by_name || "—"}</span>) },
              ]}
            />
          ) : (
            <Empty title={t("links.keys.none")}>
              <Button kind="primary" icon="plus" onClick={() => setMaking(true)}>{t("links.keys.new")}</Button>
            </Empty>
          )}
        </Card>
      )}
      <Dialog open={making} title={t("links.keys.new")} onClose={() => setMaking(false)}>
        {making && <NewKey query={s.query} done={(k) => (setMaking(false), setMade(k), again())} cancel={() => setMaking(false)} />}
      </Dialog>
      <Dialog open={!!made} title={t("links.keys.once_title")} onClose={() => setMade(undefined)}>
        {made && <ShownOnce made={made} close={() => setMade(undefined)} />}
      </Dialog>
      <Dialog open={!!ending} title={t("links.keys.revoke_title")} onClose={() => setEnding(undefined)}>
        {ending && (
          <div className="lk-step">
            <p>{t("links.keys.revoke_sure", { name: ending.name })}</p>
            <div className="ks-row">
              <Button kind="danger" onClick={() => revoke(ending)}>{t("links.keys.revoke")}</Button>
              <Button onClick={() => setEnding(undefined)}>{t("kit.cancel")}</Button>
            </div>
          </div>
        )}
      </Dialog>
    </>
  );
}

function NewKey({ query, done, cancel }: { query: string; done: (k: MadeKey) => void; cancel: () => void }) {
  const { t } = useTexts();
  const [scopes, setScopes] = useState<Scope[]>(["classes.read", "students.read"]);
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (!scopes.length) return setWrong(new Refused(0, { say: t("links.keys.no_scope"), do: "", code: "" }));
    setBusy(true);
    call<MadeKey>("POST", `/links/keys${query}`, { name: String(f.get("name") ?? ""), scopes, days: Number(f.get("days")), per_minute: Number(f.get("per_minute")) }).then(done, (x) => (setBusy(false), setWrong(refused(x))));
  };
  return (
    <form className="ks-form lk-step" onSubmit={submit}>
      <TextInput label={t("links.keys.name")} name="name" maxLength={80} hint={t("links.keys.name_hint")} autoComplete="off" />
      <fieldset className="lk-rights">
        <legend className="uav-field__label">{t("links.keys.rights")}</legend>
        {SCOPES.map((x) => (
          <Check key={x} checked={scopes.includes(x)} onChange={(e) => setScopes((now) => (e.target.checked ? [...now, x] : now.filter((y) => y !== x)))}
            label={<span className="lk-two"><b>{scopeName(t, x)}</b><span className="uav-muted uav-small">{t(`links.scope.${x.replace(".", "_")}_about`)}</span></span>} />
        ))}
      </fieldset>
      <div className="lk-pair">
        <Select label={t("links.keys.valid_for")} name="days" defaultValue="90" options={[30, 90, 180, 365].map((d) => ({ value: String(d), label: t("links.keys.days", { n: d }) }))} />
        <Select label={t("links.keys.limit")} name="per_minute" defaultValue="60" options={[10, 60, 120, 600].map((n) => ({ value: String(n), label: t("links.keys.per_minute", { n }) }))} />
      </div>
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit" disabled={busy}>{t("links.keys.make")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

/** The key, this one time: copy it, try it, then it is gone from every screen. */
function ShownOnce({ made, close }: { made: MadeKey; close: () => void }) {
  const { t } = useTexts();
  const [copied, setCopied] = useState(false);
  const [tried, setTried] = useState<{ status: number; body: string }>();
  const copy = () => navigator.clipboard?.writeText(made.key).then(() => setCopied(true), () => setCopied(false));
  const tryIt = () => tryCall(made.scopes.includes("classes.read") ? "/classes" : "/school", made.key).then(setTried);
  const n = tried?.status === 200 ? (JSON.parse(tried.body) as unknown[]).length : 0;
  return (
    <div className="lk-step">
      <Notice kind="warning" title={t("links.keys.once")} />
      <code className="lk-secret" dir="ltr" aria-label={t("links.keys.the_key")}>{made.key}</code>
      <div className="ks-row">
        <Button kind="primary" icon="check" onClick={copy}>{copied ? t("links.keys.copied") : t("links.keys.copy")}</Button>
        {made.scopes.includes("classes.read") && <Button icon="play" onClick={tryIt}>{t("links.keys.try")}</Button>}
        <Button onClick={close}>{t("links.keys.done")}</Button>
      </div>
      {tried && (tried.status === 200 ? <Notice kind="good" title={t("links.keys.works", { n })} /> : <Notice kind="bad" title={t("links.docs.status", { status: tried.status })} />)}
      <p className="uav-muted uav-small">{t("links.keys.once_where")}</p>
    </div>
  );
}

// ---- the description of the interface

interface Described {
  id: string;
  path: string;
  scope: Scope;
  example: string;
}
const CALLS: Described[] = [
  { id: "school", path: "/school", scope: "classes.read", example: '{\n  "id": "H-…",\n  "name": "Haifa Practice School",\n  "country": "IL",\n  "language": "he"\n}' },
  { id: "classes", path: "/classes", scope: "classes.read", example: '[\n  { "id": "C-…", "name": "8A", "grade": 8, "year": "2026-2027", "students": 8 }\n]' },
  { id: "class", path: "/classes/{id}", scope: "classes.read", example: '{ "id": "C-…", "name": "8A", "grade": 8, "year": "2026-2027", "students": 8 }' },
  { id: "students", path: "/classes/{id}/students", scope: "students.read", example: '[\n  { "id": "S-…", "outside_id": "S-…", "given_name": "Noam", "family_name": "Peretz", "seat": "A1" }\n]' },
  { id: "teachers", path: "/classes/{id}/teachers", scope: "teachers.read", example: '[\n  { "id": "T-…", "name": "Dana Levi", "subject": "Mathematics" }\n]' },
  { id: "oneroster", path: "/oneroster.zip", scope: "oneroster.read", example: "manifest.csv, academicSessions.csv, orgs.csv, courses.csv, classes.csv, users.csv, roles.csv, enrollments.csv" },
];
const ANSWERS = [
  { status: 400, code: "key_in_address" },
  { status: 401, code: "key_missing" },
  { status: 401, code: "key_wrong" },
  { status: 403, code: "key_scope" },
  { status: 404, code: "no_class" },
  { status: 429, code: "key_limit" },
];

function Docs({ me }: { me: Me }) {
  const { t } = useTexts();
  const s = useSchool(me);
  const { data } = useCall<Overview>(s.ready ? `/links/overview${s.query}` : "");
  const base = `${data?.address ?? "http://127.0.0.1:8911"}/links/v1`;
  const example = data?.example_class || "C-XXXX-XXXX";
  const curl = (c: Described) => `curl -H "Authorization: Bearer $UAVATAR_KEY" \\\n  ${base}${c.path.replace("{id}", example)}${c.id === "oneroster" ? " -o oneroster.zip" : ""}`;
  return (
    <>
      <Nav me={me} at="/links/docs" />
      <PageHead title={t("links.docs.title")} text={t("links.docs.about")} />
      <Card title={t("links.docs.how_title")}>
        <ol className="lk-how">
          <li>{t("links.docs.how_key")}</li>
          <li>
            {t("links.docs.how_header")}
            <pre className="lk-code" dir="ltr">{"Authorization: Bearer uak_…"}</pre>
          </li>
          <li>
            {t("links.docs.how_base")}
            <pre className="lk-code" dir="ltr">{base}</pre>
          </li>
          <li>{t("links.docs.how_never")}</li>
          <li>{t("links.docs.how_limit")}</li>
        </ol>
      </Card>
      {CALLS.map((c) => (
        <Card key={c.id}>
          <div className="lk-call">
            <h2 className="lk-call__head">
              <span className="lk-method">GET</span>
              <code dir="ltr">{`/links/v1/${c.path.slice(1)}`}</code>
            </h2>
            <p>{t(`links.docs.call_${c.id}`)}</p>
            <p className="lk-needs">
              {t("links.docs.needs")} <span className="lk-scope">{scopeName(t, c.scope)}</span> <code dir="ltr">{c.scope}</code>
            </p>
            <div className="lk-examples">
              <div>
                <span className="uav-muted uav-small">{t("links.docs.example")}</span>
                <pre className="lk-code" dir="ltr">{curl(c)}</pre>
              </div>
              <div>
                <span className="uav-muted uav-small">{t(c.id === "oneroster" ? "links.docs.files" : "links.docs.shape")}</span>
                <pre className="lk-code" dir="ltr">{c.example}</pre>
              </div>
            </div>
          </div>
        </Card>
      ))}
      <Card title={t("links.docs.answers_title")}>
        <Table
          title={t("links.docs.answers_title")}
          rows={ANSWERS}
          rowKey={(a) => a.code}
          columns={[
            { title: t("links.docs.answer_status"), cell: (a) => <code dir="ltr">{a.status}</code> },
            { title: t("links.docs.answer_code"), cell: (a) => <code dir="ltr">{a.code}</code> },
            { title: t("links.docs.answer_means"), cell: (a) => t(`links.docs.answer_${a.code}`) },
          ]}
        />
      </Card>
      <TryIt example={example} />
    </>
  );
}

/** Try a call here with a key, as another program would: the key goes only into this one call and is kept nowhere. */
function TryIt({ example }: { example: string }) {
  const { t } = useTexts();
  const [key, setKey] = useState("");
  const [which, setWhich] = useState("classes");
  const [answer, setAnswer] = useState<{ status: number; body: string }>();
  const [busy, setBusy] = useState(false);
  const chosen = CALLS.find((c) => c.id === which)!;
  const send = (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    tryCall(chosen.path.replace("{id}", example), key).then((a) => (setBusy(false), setAnswer(a)));
  };
  return (
    <Card title={t("links.docs.try_title")}>
      <p className="uav-muted">{t("links.docs.try_about")}</p>
      <form className="ks-form lk-try" onSubmit={send}>
        <TextInput label={t("links.keys.the_key")} type="password" value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" spellCheck={false} dir="ltr" />
        <Select label={t("links.docs.try_call")} value={which} onChange={(e) => setWhich(e.target.value)} options={CALLS.map((c) => ({ value: c.id, label: `GET /links/v1${c.path.replace("{id}", example)}` }))} />
        <div className="ks-row">
          <Button kind="primary" type="submit" icon="play" disabled={busy || !key.trim()}>{t("links.docs.try_send")}</Button>
        </div>
      </form>
      {answer && (
        <div className="lk-answer" aria-live="polite">
          {answer.status === 0 ? <Notice kind="bad" title={t("problem.no_line")} /> : <Pill kind={answer.status < 300 ? "good" : "bad"}>{t("links.docs.status", { status: answer.status })}</Pill>}
          {answer.body && <pre className="lk-code lk-code--answer" dir="ltr">{answer.body}</pre>}
        </div>
      )}
    </Card>
  );
}

// ---- student lists in and out

function Lists({ me }: { me: Me }) {
  const { t, date, language } = useTexts();
  const facts = useCall<ListFacts>("/links/lists");
  const [wrong, setWrong] = useState<Refused>();
  const [file, setFile] = useState<File>();
  const [share, setShare] = useState<number>();
  const [preview, setPreview] = useState<Preview>();
  const [done, setDone] = useState<Preview["counts"]>();
  const [page, setPage] = useState(1);
  const busy = share !== undefined;
  const check = (f: File) => {
    setFile(f), setPreview(undefined), setDone(undefined), setWrong(undefined), setPage(1), setShare(0);
    upload("/links/lists/preview", [f], { name: "file", progress: setShare }).then(
      (p) => (setShare(undefined), setPreview(p as Preview)),
      (e) => (setShare(undefined), setWrong(refused(e))),
    );
  };
  const bring = () => {
    if (!file || !preview) return;
    setShare(0);
    upload("/links/lists/import", [file], { name: "file", fields: { plan: preview.plan }, progress: setShare }).then(
      (a) => (setShare(undefined), setDone((a as { counts: Preview["counts"] }).counts), setPreview(undefined), setFile(undefined), tell(t("kit.saved")), facts.again()),
      (e) => (setShare(undefined), setWrong(refused(e))),
    );
  };
  const out = (path: string, name: string) => download(path, name).catch((e) => setWrong(refused(e)));
  const f = facts.data;

  return (
    <>
      <Nav me={me} at="/links/lists" />
      <PageHead title={t("links.lists.title")} text={t("links.lists.about")} />
      <Wrong error={facts.error} again={facts.again} />
      {!f && !facts.error && <Busy />}
      {f && (
        <div className="lk-facts">
          <Fact label={t("links.lists.students")} value={f.students} />
          <Fact label={t("links.lists.classes")} value={f.classes} />
          <Fact label={t("links.lists.years")} value={f.years} note={f.current_year} />
          <Fact label={t("links.lists.linked")} value={f.linked} note={t("links.lists.linked_note")} />
          <Fact label={t("links.lists.last_import")} value={f.last_import ? date(f.last_import, { dateStyle: "medium", timeStyle: "short" }) : t("links.keys.never")} />
        </div>
      )}
      <div className="lk-sides">
        <Card title={t("links.lists.out_title")}>
          <p className="uav-muted">{t("links.lists.out_about")}</p>
          <div className="lk-out">
            <div className="lk-out__one">
              <b>{t("links.lists.oneroster")}</b>
              <span className="uav-muted uav-small">{t("links.lists.oneroster_about")}</span>
              <Button icon="upload" className="lk-turn" onClick={() => out("/links/lists/oneroster.zip", "oneroster.zip")}>{t("links.lists.oneroster_get")}</Button>
            </div>
            <div className="lk-out__one">
              <b>{t("links.lists.excel")}</b>
              <span className="uav-muted uav-small">{t("links.lists.excel_about")}</span>
              <Button icon="upload" className="lk-turn" onClick={() => out(`/links/lists/students.xlsx?language=${language}`, "students.xlsx")}>{t("links.lists.excel_get")}</Button>
            </div>
          </div>
        </Card>
        <Card title={t("links.lists.in_title")}>
          <p className="uav-muted">{t("links.lists.in_about")}</p>
          <FileDrop label={t("links.lists.choose")} hint={t("links.lists.choose_hint")} accept={[".zip", ".xlsx"]} max={1} maxTotal={MOST_BYTES} disabled={busy} onFiles={(files) => files[0] && check(files[0])} />
          {busy && <Progress label={preview ? t("links.lists.saving") : t("links.lists.checking")} value={share && share < 1 ? share : undefined} />}
        </Card>
      </div>
      <Wrong error={wrong} />
      {done && (
        <Notice kind="good" title={t("links.lists.done")}>
          <p>{t("links.lists.done_counts", { new: done.new, changed: done.changed, back: done.back, moved: done.moved })}</p>
        </Notice>
      )}
      {preview && file && (
        <Card title={t("links.lists.preview_title", { name: file.name })}>
          <p className="uav-muted uav-small">
            {t(preview.kind === "oneroster" ? "links.lists.read_oneroster" : "links.lists.read_excel", { where: preview.where })}
            {preview.source && <> {t("links.lists.source", { name: preview.source })}</>}
          </p>
          {preview.faults.length ? (
            <>
              <Notice kind="bad" title={t("links.lists.faults", { n: preview.faults.length + preview.more_faults })}>
                <p>{t("links.lists.faults_about")}</p>
              </Notice>
              <Table
                title={t("links.lists.faults_title")}
                rows={pageOf(preview.faults, page, 25)}
                rowKey={(x) => `${x.where}-${x.row}-${x.column}-${x.code}-${x.value}`}
                columns={[
                  { title: t("links.lists.where"), cell: (x) => <span dir="auto">{x.where}</span> },
                  { title: t("links.lists.row"), cell: (x) => (x.row ? x.row : "—"), number: true },
                  { title: t("links.lists.column"), cell: (x) => <span dir="auto">{x.column || "—"}</span> },
                  { title: t("links.lists.what"), cell: (x) => <FaultText fault={x} /> },
                ]}
              />
              {preview.faults.length > 25 && <Pager page={page} pages={pageCount(preview.faults.length, 25)} onPage={setPage} />}
              <div className="ks-row">
                <Button onClick={() => (setPreview(undefined), setFile(undefined))}>{t("links.lists.another")}</Button>
              </div>
            </>
          ) : (
            <Plan preview={preview} busy={busy} bring={bring} again={() => (setPreview(undefined), setFile(undefined))} />
          )}
        </Card>
      )}
    </>
  );
}

function Fact({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <div className="lk-fact">
      <span className="uav-muted uav-small">{label}</span>
      <b>{value}</b>
      {note && <span className="uav-muted uav-small" dir="auto">{note}</span>}
    </div>
  );
}

function FaultText({ fault }: { fault: Fault }) {
  const { t } = useTexts();
  const own = `links.fault.${fault.code}`, said = t(own, { value: fault.value, where: fault.where, column: fault.column, row: fault.row });
  return <span dir="auto">{said === own ? fault.say : said}</span>;
}

function Plan({ preview, busy, bring, again }: { preview: Preview; busy: boolean; bring: () => void; again: () => void }) {
  const { t } = useTexts();
  const c = preview.counts;
  const nothing = !c.new && !c.changed && !c.back && !c.moved && !c.classes && !c.years;
  const named = (p: { given: string; family: string }) => <span dir="auto">{`${p.given} ${p.family}`.trim()}</span>;
  return (
    <div className="lk-step">
      <div className="lk-counts">
        <Pill kind={c.new ? "good" : "info"}>{t("links.lists.count_new", { n: c.new })}</Pill>
        <Pill kind={c.changed ? "warning" : "info"}>{t("links.lists.count_changed", { n: c.changed })}</Pill>
        <Pill kind={c.back ? "warning" : "info"}>{t("links.lists.count_back", { n: c.back })}</Pill>
        <Pill kind={c.moved ? "warning" : "info"}>{t("links.lists.count_moved", { n: c.moved })}</Pill>
        <Pill>{t("links.lists.count_same", { n: c.same })}</Pill>
        {!!c.classes && <Pill kind="good">{t("links.lists.count_classes", { n: c.classes })}</Pill>}
        {!!c.years && <Pill kind="good">{t("links.lists.count_years", { n: c.years })}</Pill>}
      </div>
      {!!c.not_in_file && <p className="uav-muted uav-small">{t("links.lists.not_in_file", { n: c.not_in_file })}</p>}
      {!!c.others && <p className="uav-muted uav-small">{t("links.lists.others", { n: c.others })}</p>}
      {!!preview.new.length && (
        <details className="lk-more" open={preview.new.length <= 10}>
          <summary>{t("links.lists.list_new", { n: c.new })}</summary>
          <Table title={t("links.lists.list_new", { n: c.new })} rows={preview.new.slice(0, 100)} rowKey={(p) => `${p.sid}-${p.given}-${p.family}-${p.classes.join()}`}
            columns={[{ title: t("links.lists.name"), cell: named }, { title: t("links.lists.class"), cell: (p) => <span dir="auto">{p.classes.join(", ") || "—"}</span> }]} />
        </details>
      )}
      {!!preview.changed.length && (
        <details className="lk-more" open={preview.changed.length <= 10}>
          <summary>{t("links.lists.list_changed", { n: c.changed })}</summary>
          <Table title={t("links.lists.list_changed", { n: c.changed })} rows={preview.changed.slice(0, 100)} rowKey={(p) => `${p.before.given}-${p.before.family}-${p.given}`}
            columns={[{ title: t("links.lists.before"), cell: (p) => named(p.before) }, { title: t("links.lists.after"), cell: named }]} />
        </details>
      )}
      {!!preview.back.length && (
        <details className="lk-more" open>
          <summary>{t("links.lists.list_back", { n: c.back })}</summary>
          <ul className="lk-names">{preview.back.map((p, i) => <li key={i}>{named(p)}</li>)}</ul>
        </details>
      )}
      {!!preview.classes.length && <p className="uav-small">{t("links.lists.new_classes", { names: preview.classes.map((k) => k.name).join(", ") })}</p>}
      {nothing ? (
        <Notice kind="good" title={t("links.lists.nothing")} />
      ) : (
        <Notice title={t("links.lists.all_or_nothing")} />
      )}
      <div className="ks-row">
        {!nothing && <Button kind="primary" icon="check" disabled={busy} onClick={bring}>{t("links.lists.bring")}</Button>}
        <Button onClick={again}>{t("links.lists.another")}</Button>
      </div>
    </div>
  );
}

// ---- Google and Microsoft, prepared

function Accounts({ me }: { me: Me }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<Account[]>("/links/accounts");
  return (
    <>
      <Nav me={me} at="/links/accounts" />
      <PageHead title={t("links.accounts.title")} text={t("links.accounts.about")} />
      <Notice kind="warning" title={t("links.account_needed")}>
        <p>{t("links.accounts.needed")}</p>
      </Notice>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <div className="lk-sides">
          {data.map((a) => <Provider key={a.provider} account={a} saved={again} />)}
        </div>
      )}
      <Card title={t("links.accounts.owner_title")}>
        <ol className="lk-how">
          <li>{t("links.accounts.owner_1")}</li>
          <li>{t("links.accounts.owner_2")}</li>
          <li>{t("links.accounts.owner_3")}</li>
          <li>{t("links.accounts.owner_4")}</li>
        </ol>
      </Card>
    </>
  );
}

function Provider({ account, saved }: { account: Account; saved: () => void }) {
  const { t, date } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const p = account.provider;
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setBusy(true);
    call<Account>("PUT", `/links/accounts/${p}`, {
      domain: String(f.get("domain") ?? ""), tenant: String(f.get("tenant") ?? ""), client_id: String(f.get("client_id") ?? ""),
      sign_in: f.get("sign_in") === "on", rosters: f.get("rosters") === "on", classes: f.get("classes") === "on",
    }).then(() => (setBusy(false), setWrong(undefined), tell(t("kit.saved")), saved()), (x) => (setBusy(false), setWrong(refused(x))));
  };
  return (
    <Card>
      <div className="lk-provider">
        <div className="lk-provider__head">
          <h2>{t(`links.accounts.${p}`)}</h2>
          <Pill kind="warning">{t("links.account_needed")}</Pill>
        </div>
        <p className="uav-muted uav-small">{t(`links.accounts.${p}_about`)}</p>
        <form className="ks-form" onSubmit={submit}>
          <TextInput label={t("links.accounts.domain")} name="domain" defaultValue={account.domain} placeholder="school.example.org" dir="ltr" autoComplete="off" optional hint={t("links.accounts.domain_hint")} />
          {p === "microsoft" && <TextInput label={t("links.accounts.tenant")} name="tenant" defaultValue={account.tenant} placeholder="00000000-0000-0000-0000-000000000000" dir="ltr" autoComplete="off" optional />}
          <TextInput label={t("links.accounts.client_id")} name="client_id" defaultValue={account.client_id} dir="ltr" autoComplete="off" optional hint={t(`links.accounts.client_hint_${p}`)} />
          <fieldset className="lk-rights">
            <legend className="uav-field__label">{t("links.accounts.use_for")}</legend>
            <Check name="sign_in" defaultChecked={account.sign_in} label={t("links.accounts.sign_in")} />
            <Check name="rosters" defaultChecked={account.rosters} label={t("links.accounts.rosters")} />
            <Check name="classes" defaultChecked={account.classes} label={t(`links.accounts.classes_${p}`)} />
          </fieldset>
          <div className="lk-redirect">
            <span className="uav-muted uav-small">{t("links.accounts.redirect")}</span>
            <code dir="ltr">{account.redirect}</code>
          </div>
          <Wrong error={wrong} />
          <div className="ks-row">
            <Button kind="primary" type="submit" disabled={busy}>{t("links.accounts.save")}</Button>
            <Button disabled aria-describedby={`lk-test-${p}`}>{t("links.accounts.test")}</Button>
          </div>
          <p id={`lk-test-${p}`} className="uav-muted uav-small">{t("links.accounts.test_later")}</p>
          {account.saved_at && <p className="uav-muted uav-small">{t("links.accounts.saved_by", { name: account.saved_by_name, date: date(account.saved_at) })}</p>}
        </form>
      </div>
    </Card>
  );
}

const STAFF: Page["roles"] = ["school_admin", "platform_admin"];
export const pages: Page[] = [
  { path: "/links", title: "links.title", roles: STAFF, menu: { order: 110, icon: "code" }, view: Start },
  { path: "/links/keys", title: "links.keys.title", roles: STAFF, view: Keys },
  { path: "/links/docs", title: "links.docs.title", roles: STAFF, view: Docs },
  { path: "/links/lists", title: "links.lists.title", roles: ["school_admin"], view: Lists },
  { path: "/links/accounts", title: "links.accounts.title", roles: ["school_admin"], view: Accounts },
];
