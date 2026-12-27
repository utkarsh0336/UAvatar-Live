import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { go, link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Check, Dialog, Empty, Icon, Notice, PageHead, Pill, Select, Table, Tabs, TextInput, tell, Wrong } from "../../kit/ui";
import { Lists } from "./lists";
import { Nav, isAdmin, refused } from "./nav";
import { CALLS, chosenSchool, example, NO_KEY, SCOPES, SHELLS, tryCall, type Account, type Interface, type Key, type MadeKey, type Overview, type School, type Scope, type Shell, type Tried } from "./parts";
import "./links.css";

/** Module 11 (PDF section 14): keys for other programs with their description, student lists in and out (OneRoster 1.2 and Excel), Google and Microsoft prepared. */

/** UAvatar's admin chooses the school first; the office of a school always works for its own. */
function useSchool(me: Me) {
  const admin = isAdmin(me);
  const schools = useCall<School[]>(admin ? "/links/schools" : "");
  const [own, setOwn] = useState(chosenSchool.get());
  const first = schools.data?.find((s) => s.interface === "on") ?? schools.data?.[0]; // until he chooses: a school with which the examples work
  const id = admin ? (schools.data?.some((s) => s.id === own) ? own : first?.id ?? "") : "";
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

/** Why other programs cannot read this school, in plain words, and who can change it. Nothing while they can. */
function NoInterface({ s, state }: { s: ReturnType<typeof useSchool>; state?: Interface }) {
  const { t } = useTexts();
  if (!state || state === "on") return null;
  return (
    <Notice kind="warning" title={t(`links.interface.${state}`)}>
      <p>{t(s.admin ? "links.interface.admin_does" : "links.interface.office_does")}</p>
      <a className="uav-btn uav-btn--secondary ks-btn--small" href={link(s.admin ? `/licences/school/${s.id}` : "/licences/mine")}>{t(s.admin ? "links.interface.open_licence" : "links.interface.open_mine")}</a>
    </Notice>
  );
}

// ---- the start page of this part

function Tile({ path, icon, title, text, children }: { path: string; icon: Parameters<typeof Icon>[0]["name"]; title: string; text: string; children: ReactNode }) {
  return (
    <a className="ks-card ks-card--link lk-tile" href={link(path)}>
      <span className="lk-tile__icon"><Icon name={icon} size={26} /></span>
      <b className="lk-tile__title">{title}</b>
      <span className="uav-muted">{text}</span>
      <span className="lk-tile__state">{children}</span>
    </a>
  );
}

function Start({ me }: { me: Me }) {
  return isAdmin(me) ? <StartAdmin me={me} /> : <StartSchool me={me} />;
}

function StartSchool({ me }: { me: Me }) {
  const { t } = useTexts();
  const s = useSchool(me);
  const { data, error, again } = useCall<Overview>("/links/overview");
  return (
    <>
      <Nav me={me} at="/links" />
      <PageHead title={t("links.title")} text={t("links.about")} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <>
          <NoInterface s={s} state={data.interface} />
          <div className="lk-tiles">
            <Tile path="/links/lists" icon="upload" title={t("links.lists.title")} text={t("links.start.lists")}><Pill>{t("links.start.students", { n: data.students })}</Pill></Tile>
            <Tile path="/links/accounts" icon="compass" title={t("links.accounts.title")} text={t("links.start.accounts")}><Pill kind="warning">{t("links.accounts.building_short")}</Pill></Tile>
          </div>
          <h2 className="lk-part">{t("links.start.computers")}</h2>
          <div className="lk-tiles">
            <Tile path="/links/keys" icon="shield" title={t("links.keys.title")} text={t("links.start.keys")}>
              {data.interface === "on" ? <Pill kind={data.keys_active ? "good" : "info"}>{t("links.start.keys_active", { n: data.keys_active })}</Pill> : <Pill kind="warning">{t("links.interface.short_no")}</Pill>}
            </Tile>
            <Tile path="/links/docs" icon="code" title={t("links.docs.title")} text={t("links.start.docs")}><Pill>{t("links.start.docs_calls", { n: CALLS.length })}</Pill></Tile>
          </div>
        </>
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

/** For UAvatar's admin, who has no school of his own: which schools other programs may read, and what is his to do. Numbers only. */
function StartAdmin({ me }: { me: Me }) {
  const { t, date, language } = useTexts();
  const { data, error, again } = useCall<School[]>("/links/schools");
  const ways = useCall<Pick<Account, "provider" | "redirect">[]>("/links/ways-back").data;
  const keysOf = (s: School) => (chosenSchool.set(s.id), go("/links/keys"));
  return (
    <>
      <Nav me={me} at="/links" />
      <PageHead title={t("links.admin.title")} text={t("links.admin.about")} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("links.admin.schools", { n: data.length })}>
          <Table
            title={t("links.admin.title")}
            rows={data}
            rowKey={(s) => s.id}
            columns={[
              { title: t("links.school"), cell: (s) => <b dir="auto">{s.name}</b> },
              { title: t("links.admin.interface"), cell: (s) => <a href={link(`/licences/school/${s.id}`)}><Pill kind={s.interface === "on" ? "good" : "warning"}>{t(`links.interface.short_${s.interface}`)}</Pill></a> },
              { title: t("links.admin.keys_active"), cell: (s) => new Intl.NumberFormat(language).format(s.keys_active), number: true },
              { title: t("links.keys.last_use"), cell: (s) => (s.last_used_at ? date(s.last_used_at, { dateStyle: "medium", timeStyle: "short", timeZone: s.zone }) : t("links.keys.never")) },
              { title: t("links.admin.linked"), cell: (s) => t(s.linked ? "links.admin.yes" : "links.admin.no") },
              { title: t("links.keys.do"), cell: (s) => <Button small kind="ghost" onClick={() => keysOf(s)} aria-label={t("links.admin.keys_of", { name: s.name })}>{t("links.nav.keys")}</Button> },
            ]}
          />
          <p className="uav-muted uav-small">{t("links.admin.lists")}</p>
        </Card>
      )}
      <div className="lk-tiles">
        <Tile path="/links/docs" icon="code" title={t("links.docs.title")} text={t("links.start.docs")}><Pill>{t("links.start.docs_calls", { n: CALLS.length })}</Pill></Tile>
      </div>
      <Card>
        <details className="lk-more">
          <summary>{t("links.accounts.owner_title")}</summary>
          <Notice kind="warning" title={t("links.account_needed")}><p>{t("links.admin.needed")}</p></Notice>
          <OwnerSteps />
          {ways?.map((w) => <WayBack key={w.provider} {...w} named />)}
        </details>
      </Card>
    </>
  );
}

// ---- keys

function scopeName(t: (k: string) => string, scope: Scope) {
  return t(`links.scope.${scope.replace(".", "_")}`);
}

function Keys({ me }: { me: Me }) {
  const { t, date, language } = useTexts();
  const s = useSchool(me);
  const { data, error, again } = useCall<Key[]>(s.ready ? `/links/keys${s.query}` : "");
  const overview = useCall<Overview>(s.ready ? `/links/overview${s.query}` : "").data;
  const may = overview?.interface === "on"; // a key that would not work is not made: first the page says why
  const [making, setMaking] = useState(false);
  const [made, setMade] = useState<MadeKey>();
  const [ending, setEnding] = useState<Key>();
  const [wrong, setWrong] = useState<Refused>();
  const day = (at: string, k: Key) => date(at, { dateStyle: "medium", timeZone: k.zone }); // by the clock of the school, wherever somebody looks at it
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
        <Button kind="primary" icon="plus" disabled={!may} onClick={() => setMaking(true)}>{t("links.keys.new")}</Button>
      </PageHead>
      <SchoolChoice s={s} />
      <NoInterface s={s} state={overview?.interface} />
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
                { title: t("links.keys.made"), cell: (k) => (<span className="lk-two"><span dir="auto">{k.made_by_name}</span><span className="uav-muted uav-small">{day(k.made_at, k)}</span></span>) },
                { title: t("links.keys.until"), cell: (k) => day(k.expires_at, k) },
                { title: t("links.keys.last_use"), cell: (k) => (k.last_used_at ? date(k.last_used_at, { dateStyle: "medium", timeStyle: "short", timeZone: k.zone }) : t("links.keys.never")) },
                { title: t("links.keys.uses"), cell: (k) => new Intl.NumberFormat(language).format(k.uses), number: true },
                { title: t("links.keys.limit"), cell: (k) => t("links.keys.per_minute", { n: k.per_minute }), number: true },
                { title: t("links.keys.state"), cell: (k) => <span className="lk-state">{stateOf(k)}</span> },
                { title: t("links.keys.do"), cell: (k) => (k.state === "active" ? <Button small kind="ghost" onClick={() => setEnding(k)}>{t("links.keys.revoke")}</Button> : <span className="uav-muted uav-small">{k.revoked_by_name || "—"}</span>) },
              ]}
            />
          ) : (
            <Empty title={t("links.keys.none")}>
              {may && <Button kind="primary" icon="plus" onClick={() => setMaking(true)}>{t("links.keys.new")}</Button>}
            </Empty>
          )}
        </Card>
      )}
      <Dialog open={making} title={t("links.keys.new")} onClose={() => setMaking(false)}>
        {making && <NewKey query={s.query} done={(k) => (setMaking(false), setMade(k), again())} cancel={() => setMaking(false)} />}
      </Dialog>
      {made && <Held title={t("links.keys.once_title")}><ShownOnce made={made} overview={overview} close={() => setMade(undefined)} /></Held>}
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
      <Wrong error={wrong} fields={{ name: t("links.keys.name") }} />
      <div className="ks-row">
        <Button kind="primary" type="submit" disabled={busy}>{t("links.keys.make")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

/** A window that only its own button closes: Esc, a click beside it and a lost focus would lose a key that is shown once. It has no X. */
function Held({ title, children }: { title: string; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null), heading = useId();
  const show = () => {
    const dialog = box.current;
    if (!dialog || dialog.open) return;
    dialog.showModal();
    dialog.querySelector<HTMLElement>("[data-first]")?.focus();
  };
  useEffect(() => {
    const dialog = box.current;
    show();
    return () => dialog?.close();
  }, []);
  return (
    <dialog ref={box} className="uav-dialog" aria-labelledby={heading} closedby="none" onCancel={(e) => e.target === e.currentTarget && e.preventDefault()} onClose={(e) => e.target === e.currentTarget && show()}>
      <h1 id={heading}>{title}</h1>
      {children}
    </dialog>
  );
}

/** The key, this one time: copy it, try it, take an example with it; then it is gone from every screen. */
function ShownOnce({ made, overview, close }: { made: MadeKey; overview?: Overview; close: () => void }) {
  const { t } = useTexts();
  const [tried, setTried] = useState<Tried>();
  const [shell, setShell] = useState(usualShell);
  const first = CALLS.find((c) => c.id === "classes" && made.scopes.includes(c.scope)) ?? CALLS.find((c) => made.scopes.includes(c.scope))!;
  const path = first.path.replace(":id", overview?.example_class || "C-XXXX-XXXX");
  const n = tried?.status === 200 && first.id === "classes" ? (JSON.parse(tried.body) as unknown[]).length : 0;
  return (
    <div className="lk-step">
      <Notice kind="warning" title={t("links.keys.once")} />
      <code className="lk-secret" dir="ltr" aria-label={t("links.keys.the_key")}>{made.key}</code>
      <div className="ks-row">
        <Copy text={made.key} label={t("links.keys.copy")} primary first />
        <Button icon="play" onClick={() => tryCall(path, made.key).then(setTried)}>{t("links.keys.try")}</Button>
        <Button onClick={close}>{t("links.keys.done")}</Button>
      </div>
      {tried && (tried.status === 200 ? <Notice kind="good" title={first.id === "classes" ? t("links.keys.works", { n }) : t("links.keys.works_plain")} /> : <SaidNo tried={tried} />)}
      <div>
        <b>{t("links.keys.examples")}</b>
        {overview ? <Examples address={`${overview.address}/links/v1${path}`} secret={made.key} zip={first.id === "oneroster"} shell={shell} onShell={setShell} /> : <p className="uav-muted uav-small">{t("links.docs.no_address")}</p>}
      </div>
      <p className="uav-muted uav-small">{t("links.keys.once_where")}</p>
    </div>
  );
}

function Copy({ text, label, primary, first }: { text: string; label?: string; primary?: boolean; first?: boolean }) {
  const { t } = useTexts();
  const [copied, setCopied] = useState("");
  const copy = () => navigator.clipboard?.writeText(text).then(() => setCopied(text), () => setCopied(""));
  return <Button data-first={first || undefined} kind={primary ? "primary" : "secondary"} small={!primary} icon={copied === text ? "check" : undefined} onClick={copy}>{copied === text ? t("links.keys.copied") : label ?? t("links.docs.copy")}</Button>;
}

/** A call that was refused, in plain words; its status and its code stand behind, for the one who programs. */
function SaidNo({ tried }: { tried: Tried }) {
  const { t } = useTexts();
  const own = `problem.${tried.code}`, said = t(own);
  return (
    <Notice kind="bad" title={said === own ? t("links.docs.status", { status: tried.status }) : said}>
      {!!tried.status && <p dir="ltr" className="lk-code-name">{tried.status} · {tried.code}</p>}
    </Notice>
  );
}

const usualShell: Shell = navigator.userAgent.includes("Windows") ? "powershell" : "bash";

/** The same call for four shells, each ready to be copied as it stands. */
function Examples({ address, secret, zip, shell, onShell }: { address: string; secret: string; zip: boolean; shell: Shell; onShell: (shell: Shell) => void }) {
  const { t } = useTexts();
  return (
    <Tabs
      label={t("links.docs.example")}
      at={shell}
      onAt={onShell}
      tabs={SHELLS.map(({ id, label }) => {
        const text = example(id, address, secret, zip);
        return {
          id, label,
          panel: (
            <div className="lk-example" data-shell={id}>
              <pre tabIndex={0} className="lk-code" dir="ltr">{text}</pre>
              <Copy text={text} />
            </div>
          ),
        };
      })}
    />
  );
}

// ---- the description of the interface

const ANSWERS = [
  { status: 400, code: "key_in_address" },
  { status: 401, code: "key_missing" },
  { status: 401, code: "key_wrong" },
  { status: 403, code: "key_scope" },
  { status: 403, code: "no_interface" },
  { status: 403, code: "school_closed" },
  { status: 404, code: "no_class" },
  { status: 429, code: "key_limit" },
];

function Docs({ me }: { me: Me }) {
  const { t } = useTexts();
  const s = useSchool(me);
  const { data, error, again } = useCall<Overview>(s.ready ? `/links/overview${s.query}` : "");
  const base = data ? `${data.address}/links/v1` : ""; // no example with an address that may be wrong
  const klass = data?.example_class || "C-XXXX-XXXX";
  const [secret, setSecret] = useState(""); // only in this page, until it is left
  const [shell, setShell] = useState(usualShell); // chosen once, for all examples
  return (
    <>
      <Nav me={me} at="/links/docs" />
      <PageHead title={t("links.docs.title")} text={t("links.docs.about")} />
      <SchoolChoice s={s} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      <NoInterface s={s} state={data?.interface} />
      <Card title={t("links.docs.how_title")}>
        <ol className="lk-how">
          <li>{t("links.docs.how_key")}</li>
          <li>
            {t("links.docs.how_header")}
            <pre tabIndex={0} className="lk-code" dir="ltr">{"Authorization: Bearer uak_…"}</pre>
          </li>
          <li>
            {t("links.docs.how_base")}
            {base ? <pre tabIndex={0} className="lk-code" dir="ltr">{base}</pre> : <p className="uav-muted uav-small">{t("links.docs.no_address")}</p>}
          </li>
          <li>{t("links.docs.how_never")}</li>
          <li>{t("links.docs.how_limit")}</li>
        </ol>
      </Card>
      <Card title={t("links.docs.your_key")}>
        <p className="uav-muted">{t("links.docs.your_key_about", { place: NO_KEY })}</p>
        <div className="lk-try">
          <TextInput label={t("links.keys.the_key")} type="password" value={secret} onChange={(e) => setSecret(e.target.value)} autoComplete="off" spellCheck={false} dir="ltr" name="your-key" />
        </div>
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
              {t("links.docs.needs")} <span className="lk-scope">{scopeName(t, c.scope)}</span>
            </p>
            <div className="lk-examples">
              <div>
                <span className="uav-muted uav-small">{t("links.docs.example")}</span>
                {base ? <Examples address={`${base}${c.path.replace(":id", klass)}`} secret={secret} zip={c.id === "oneroster"} shell={shell} onShell={setShell} /> : <p className="uav-muted uav-small">{t("links.docs.no_address")}</p>}
              </div>
              <div>
                <span className="uav-muted uav-small">{t(c.id === "oneroster" ? "links.docs.files" : "links.docs.shape")}</span>
                <pre tabIndex={0} className="lk-code lk-code--shape" dir="ltr">{c.shape}</pre>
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
      <TryIt klass={klass} secret={secret} onSecret={setSecret} />
    </>
  );
}

/** Try a call here with a key, as another program would: the key goes only into this one call and is kept nowhere. */
function TryIt({ klass, secret, onSecret }: { klass: string; secret: string; onSecret: (key: string) => void }) {
  const { t } = useTexts();
  const [which, setWhich] = useState("classes");
  const [answer, setAnswer] = useState<Tried>();
  const [busy, setBusy] = useState(false);
  const chosen = CALLS.find((c) => c.id === which)!;
  const send = (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    tryCall(chosen.path.replace(":id", klass), secret).then((a) => (setBusy(false), setAnswer(a)));
  };
  return (
    <Card title={t("links.docs.try_title")}>
      <p className="uav-muted">{t("links.docs.try_about")}</p>
      <form className="ks-form lk-try" onSubmit={send}>
        <TextInput label={t("links.keys.the_key")} type="password" value={secret} onChange={(e) => onSecret(e.target.value)} autoComplete="off" spellCheck={false} dir="ltr" />
        <Select label={t("links.docs.try_call")} value={which} onChange={(e) => setWhich(e.target.value)} options={CALLS.map((c) => ({ value: c.id, label: `GET /links/v1${c.path.replace(":id", klass)}` }))} />
        <div className="ks-row">
          <Button kind="primary" type="submit" icon="play" disabled={busy || !secret.trim()}>{t("links.docs.try_send")}</Button>
        </div>
      </form>
      {answer && (
        <div className="lk-answer" aria-live="polite">
          {answer.code ? <SaidNo tried={answer} /> : <Pill kind="good">{t("links.docs.status", { status: answer.status })}</Pill>}
          {answer.body && <pre tabIndex={0} className="lk-code lk-code--answer" dir="ltr">{answer.body}</pre>}
        </div>
      )}
    </Card>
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
      <Notice kind="warning" title={t("links.accounts.building")}>
        <p>{t("links.accounts.needed")}</p>
      </Notice>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <div className="lk-sides">
          {data.map((a) => <Provider key={a.provider} account={a} saved={again} />)}
        </div>
      )}
    </>
  );
}

/** The address that is entered at Google or Microsoft, where a person comes back after signing in there. */
function WayBack({ provider, redirect, named }: { provider: Account["provider"]; redirect: string; named?: boolean }) {
  const { t } = useTexts();
  return (
    <div className="lk-redirect">
      {named && <b>{t(`links.accounts.${provider}`)}</b>}
      <span className="uav-muted uav-small">{t("links.accounts.redirect")}</span>
      <code dir="ltr">{redirect}</code>
    </div>
  );
}

function OwnerSteps() {
  const { t } = useTexts();
  return (
    <ol className="lk-how">
      <li>{t("links.accounts.owner_1")}</li>
      <li>{t("links.accounts.owner_2")}</li>
      <li>{t("links.accounts.owner_3")}</li>
      <li>{t("links.accounts.owner_4")}</li>
    </ol>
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
          <Pill kind="warning">{t("links.accounts.building_short")}</Pill>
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
          <WayBack provider={p} redirect={account.redirect} />
          <Wrong error={wrong} />
          <div className="ks-row">
            <Button kind="primary" type="submit" disabled={busy}>{t("links.accounts.save")}</Button>
            <Button disabled aria-describedby={`lk-test-${p}`}>{t("links.accounts.test")}</Button>
          </div>
          <p id={`lk-test-${p}`} className="uav-muted uav-small">{t("links.accounts.test_later")}</p>
          {account.saved_at && <p className="uav-muted uav-small">{t("links.accounts.saved_by", { name: account.saved_by_name, date: date(account.saved_at, { dateStyle: "medium", timeZone: account.zone }) })}</p>}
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
