import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { call, useCall } from "../../kit/api";
import { go } from "../../kit/router";
import { Btn, Chips, Fold, Ic, Line, Lines, None, Note, OneFold, OnOff, Page, Part, Quiet, Say, Sheet, Tile, Views, type Kind } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong } from "../../kit/ui";
import { Doors } from "../safety/offers";
import { Faults, People, Plan, Questions } from "./lists";
import { Copied, useDo } from "./bits";
import { whyKey, type Account, type Answers, type Lti, type Marks, type Overview, type Preview, type Run, type Source } from "./parts";

/** The other programs of a school, for its office: lists that come by themselves, Moodle, Google and Microsoft. Each can be tried with a practice program on this PC. */

const standing = (state?: Account["state"]): { kind: Kind; key: string } => (state === "ready" ? { kind: "good", key: "ready" } : state === "practice" ? { kind: "wait", key: "practice" } : { kind: "off", key: "none" });
const sourceState = (s: Source): { kind: Kind; key: string } =>
  !s.connected ? { kind: "off", key: "none" } : !s.accepted_at ? { kind: "warn", key: "look" } : ["stopped", "failed"].includes(s.runs.find((r) => r.how !== "look")?.state ?? "") ? { kind: "warn", key: "stopped" } : s.practice ? { kind: "wait", key: "practice" } : { kind: "good", key: s.nightly ? "nightly" : "ready" };

export function Hub() {
  const { t } = useTexts(), all = useCall<Overview>("/links/overview"), source = useCall<Source>("/links/source"), moodle = useCall<Lti[]>("/links/lti"), accounts = useCall<Account[]>("/links/accounts");
  const bad = [all, source, moodle, accounts].find((x) => x.error && !x.data);
  if (bad) return <Wrong error={bad.error} again={bad.again} />;
  if (!all.data || !source.data || !moodle.data || !accounts.data) return <Busy />;
  const say = ({ kind, key }: { kind: Kind; key: string }) => <Say kind={kind}>{t(`links.state.${key}`)}</Say>;
  const on = moodle.data.filter((m) => m.is_on && m.ready), of = (p: Account["provider"]) => standing(accounts.data!.find((a) => a.provider === p)?.state);
  return (
    <Page title={t("links.hub.title")}>
      <Doors n={3} label={t("links.hub.title")} doors={[
        { key: "source", icon: "sync", name: t("links.source.title"), sub: t("links.hub.source"), foot: say(sourceState(source.data)), open: () => go("/links/source") },
        { key: "file", icon: "file", name: t("links.hub.file"), sub: t("links.hub.file_sub"), foot: <Say>{t("links.start.students", { n: all.data.students })}</Say>, open: () => go("/links/lists") },
        { key: "moodle", icon: "list", name: t("links.moodle.title"), sub: t("links.hub.moodle"), foot: say(!on.length ? { kind: "off", key: "none" } : on.every((m) => m.practice) ? { kind: "wait", key: "practice" } : { kind: "good", key: "ready" }), open: () => go("/links/moodle") },
        { key: "google", icon: "users", name: "Google", sub: t("links.hub.google"), foot: say(of("google")), open: () => go("/links/accounts") },
        { key: "microsoft", icon: "chat", name: "Microsoft", sub: t("links.hub.microsoft"), foot: say(of("microsoft")), open: () => go("/links/accounts?microsoft") },
        { key: "keys", icon: "key", name: t("links.keys.title"), sub: t("links.hub.keys"), foot: all.data.interface === "on" ? <Say kind={all.data.keys_active ? "good" : "off"}>{t("links.start.keys_active", { n: all.data.keys_active })}</Say> : <Say kind="warn">{t("links.interface.short_no")}</Say>, open: () => go("/links/keys") },
      ]} />
    </Page>
  );
}

export const Practice = ({ children, act }: { children?: ReactNode; act?: ReactNode }) => {
  const { t } = useTexts();
  return <Note kind="wait" icon="info" title={t("links.practice.title")} act={act}>{children ?? t("links.practice.about")}</Note>;
};

// ---- the lists that come by themselves

type Form = Pick<Source, "address" | "token_address" | "client_id" | "org" | "staff" | "parents" | "marks_back" | "nightly" | "most_gone"> & { secret: string };
const formOf = (s: Source): Form => ({ address: s.address, token_address: s.token_address, client_id: s.client_id, secret: "", org: s.org, staff: s.staff, parents: s.parents, marks_back: s.marks_back, nightly: s.nightly, most_gone: s.most_gone });

export function Lists() {
  const { t, date } = useTexts(), { data: s, error, again } = useCall<Source>("/links/source"), [open, setOpen] = useState<"" | "edit" | "look" | "gone">(""), { busy, no, run } = useDo();
  if (error && !s) return <Wrong error={error} again={error.status ? undefined : again} />;
  if (!s) return <Busy />;
  const save = (change: Partial<Form>) => run(() => call("PUT", "/links/source", { ...formOf(s), ...change }), t("kit.saved")).then((ok) => (again(), ok));
  const practise = () => run(() => call("POST", "/links/source/practice")).then(again);
  if (open === "look") return <Look back={() => (setOpen(""), again())} />;
  if (!s.connected)
    return (
      <Page title={t("links.source.title")} back="/links">
        <Wrong error={no} />
        <None icon="sync" title={t("links.source.none")} act={<div className="sf-row sf-row--wrap"><Btn kind="primary" icon="plug" onClick={() => setOpen("edit")}>{t("links.source.connect")}</Btn>{s.can_practise && <Btn busy={busy} onClick={practise}>{t("links.practice.try")}</Btn>}</div>}>{t("links.source.what")}</None>
        {open && <Edit form={formOf(s)} save={save} busy={busy} no={no} onClose={() => setOpen("")} />}
      </Page>
    );
  const last = s.runs.find((r) => r.how !== "look"), when = (at: string) => date(at, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: s.zone });
  const now = () => run(() => call("POST", "/links/source/now")).then(again);
  return (
    <Page title={t("links.source.title")} back="/links" act={s.accepted_at ? <Btn kind="primary" icon="sync" busy={busy} onClick={now}>{t("links.source.now")}</Btn> : <Btn kind="primary" icon="eye" onClick={() => setOpen("look")}>{t("links.source.look")}</Btn>}>
      <Wrong error={no} />
      {s.practice && <Practice act={<Btn small busy={busy} onClick={() => run(() => call("POST", "/links/source/practice/day"), t("links.source.day_done"))}>{t("links.source.day")}</Btn>} />}
      {!s.accepted_at ? <Note kind="warn" title={t("links.source.first")}>{t("links.source.first_why")}</Note> : last && ["stopped", "failed"].includes(last.state) && (
        <Note kind="warn" title={t(whyKey(last.code), { n: last.counts.taken ?? 0 })} act={<Btn small icon="eye" onClick={() => setOpen("look")}>{t("links.source.look")}</Btn>}>{t("links.source.nothing_changed")}</Note>
      )}
      <Part title={t("links.source.settings")}>
        <OneFold>
          <Lines>
            <OnOff icon="clock" name={t("links.source.nightly")} sub={t("links.source.nightly_sub")} on={s.nightly} disabled={busy} set={(nightly) => save({ nightly })} />
            <OnOff icon="teacher" name={t("links.source.staff")} on={s.staff} disabled={busy} set={(staff) => save({ staff })} />
            <OnOff icon="users" name={t("links.source.parents")} on={s.parents} disabled={busy} set={(parents) => save({ parents })} />
            <OnOff icon="chart" name={t("links.source.marks")} sub={s.marks_back ? <MarksLine /> : undefined} on={s.marks_back} disabled={busy} set={(marks_back) => save({ marks_back })} />
            <Fold icon="shield" label={t("links.source.limit")} value={t("links.source.limit_n", { n: s.most_gone })}>
              <Quiet>{t("links.source.limit_why")}</Quiet>
              <Chips label={t("links.source.limit")} value={String(s.most_gone)} options={["0", "5", "10", "25", "50"].map((value) => ({ value, label: value }))} set={(v) => save({ most_gone: Number(v) })} />
            </Fold>
            <Fold icon="plug" label={t("links.source.program")} value={<bdi dir="ltr">{s.practice ? t("links.practice.program") : new URL(s.address).host}</bdi>}>
              <div className="sf-row sf-row--wrap">{!s.practice && <Btn small onClick={() => setOpen("edit")}>{t("links.source.edit")}</Btn>}<Btn small kind="warn" onClick={() => setOpen("gone")}>{t("links.source.take")}</Btn></div>
            </Fold>
          </Lines>
        </OneFold>
      </Part>
      {s.runs.length > 0 && <Part title={t("links.source.runs")} grow><Lines>{s.runs.slice(0, 5).map((r) => <Line key={r.at} icon={r.how === "look" ? "eye" : r.how === "night" ? "clock" : "sync"} name={when(r.at)} sub={t(`links.run.how.${r.how}`)} right={<RunSays r={r} />} />)}</Lines></Part>}
      {open === "edit" && <Edit form={formOf(s)} save={save} busy={busy} no={no} onClose={() => setOpen("")} />}
      {open === "gone" && (
        <Sheet title={t("links.source.take_ask")} onClose={() => setOpen("")} foot={<><Btn onClick={() => setOpen("")} data-first>{t("kit.cancel")}</Btn><Btn kind="danger" busy={busy} onClick={() => run(() => call("DELETE", "/links/source")).then(() => (setOpen(""), again()))}>{t("links.source.take")}</Btn></>}>
          <Quiet>{t("links.source.take_what")}</Quiet>
        </Sheet>
      )}
    </Page>
  );
}

function RunSays({ r }: { r: Run }) {
  const { t } = useTexts();
  const n = (k: string) => r.counts[k] ?? 0, kind: Kind = r.state === "good" ? "good" : r.state === "nothing" ? "off" : r.state === "running" ? "wait" : "warn";
  return <Say kind={kind}>{r.state === "good" && r.how !== "look" ? t("links.run.good", { new: n("new") + n("teachers") + n("parents"), changed: n("changed") + n("moved") + n("adults_changed"), gone: n("gone") }) : t(`links.run.${r.how === "look" && r.state === "good" ? "seen" : r.state}`)}</Say>;
}

export function MarksLine() {
  const { t } = useTexts(), { data: m, again } = useCall<Marks>("/links/marks"), { busy, run } = useDo();
  if (!m) return null;
  return <span className="lk-marks">{t("links.marks.line", { sent: m.sent, waits: m.waits + m.failed })}{m.waits + m.failed > 0 && <Btn small busy={busy} onClick={() => run(() => call("POST", "/links/marks/send")).then(again)}>{t("links.marks.send")}</Btn>}{m.code && m.waits + m.failed > 0 && <small>{t(whyKey(m.code))}</small>}</span>;
}

function Edit({ form, save, busy, no, onClose }: { form: Form; save: (f: Form) => Promise<boolean>; busy: boolean; no: ReturnType<typeof useDo>["no"]; onClose: () => void }) {
  const { t } = useTexts();
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget), of = (k: string) => String(f.get(k) ?? "").trim();
    save({ ...form, address: of("address"), token_address: of("token_address"), client_id: of("client_id"), secret: of("secret"), org: of("org") }).then((ok) => ok && onClose());
  };
  const field = (name: "address" | "token_address" | "client_id" | "org", more?: { optional?: boolean }) => <TextInput label={t(`links.source.f.${name}`)} name={name} defaultValue={form[name]} dir="ltr" autoComplete="off" spellCheck={false} {...more} />;
  return (
    <Sheet title={t("links.source.connect")} sub={t("links.source.ask_maker")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form="lk-source" busy={busy}>{t("kit.save")}</Btn></>}>
      <form id="lk-source" className="ks-form" onSubmit={submit}>
        <Wrong error={no} fields={{ address: t("links.source.f.address"), token_address: t("links.source.f.token_address"), client_id: t("links.source.f.client_id"), secret: t("links.source.f.secret") }} />
        {field("address")}
        {field("token_address")}
        {field("client_id")}
        <TextInput label={t("links.source.f.secret")} name="secret" type="password" dir="ltr" autoComplete="new-password" spellCheck={false} optional={!!form.address} hint={t(form.address ? "links.secret_kept" : "links.secret_hint")} />
        {field("org", { optional: true })}
      </form>
    </Sheet>
  );
}

/** A look at the whole list: name by name what would happen. Only after that it may come by itself. */
function Look({ back }: { back: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [seen, setSeen] = useState<Preview>(), [answers, setAnswers] = useState<Answers>({}), begun = useRef(false);
  const look = (said: Answers) => run(async () => (setAnswers(said), setSeen(await call<Preview>("POST", "/links/source/look", { answers: said }))));
  useEffect(() => {
    if (!begun.current) (begun.current = true), void look({});
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, when the page opens
  }, []);
  const bring = () => run(() => call("POST", "/links/source/bring", { plan: seen!.plan, answers }), t("links.source.came")).then((ok) => ok && back());
  return (
    <Page title={t("links.source.look")} act={seen?.ready && !seen.faults.length ? <Btn kind="primary" icon="check" busy={busy} onClick={bring}>{t(seen.nothing ? "links.source.accept" : "links.lists.bring")}</Btn> : undefined}>
      <div><Btn icon="prev" onClick={back}>{t("kit.back")}</Btn></div>
      <Wrong error={no} again={() => look(answers)} />
      {busy && !seen && <Busy />}
      {seen && (
        <div className="lk-step">
          {seen.faults.length > 0 && <Faults preview={seen} comes />}
          {!seen.faults.length && seen.open > 0 && <Questions key={seen.plan + seen.open} questions={seen.questions} said={answers} busy={busy} send={look} />}
          {!seen.faults.length && !seen.open && <><People preview={seen} /><Plan preview={seen} /></>}
        </div>
      )}
    </Page>
  );
}

// ---- Moodle

const THEIRS = ["issuer", "client_id", "deployments", "auth_url", "token_url", "keys_url"] as const;

export function Moodle() {
  const { t } = useTexts(), { data, error, again } = useCall<Lti[]>("/links/lti"), { data: source } = useCall<Source>("/links/source"), [open, setOpen] = useState(""), { busy, no, run } = useDo();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const add = (path: string, body?: unknown) => run(async () => setOpen((await call<Lti>("POST", path, body)).id)).then(again);
  const one = data.find((m) => m.id === open);
  const buttons = <><Btn kind="primary" icon="plus" busy={busy} onClick={() => add("/links/lti", { name: "Moodle" })}>{t("links.moodle.connect")}</Btn>{source?.can_practise && !data.some((m) => m.practice) && <Btn busy={busy} onClick={() => add("/links/lti/practice")}>{t("links.practice.try")}</Btn>}</>;
  return (
    <Page title={t("links.moodle.title")} back="/links" act={data.length > 0 ? buttons : undefined}>
      <Wrong error={no} />
      {!data.length && <None icon="list" title={t("links.moodle.none")} act={<div className="sf-row sf-row--wrap">{buttons}</div>}>{t("links.moodle.what")}</None>}
      {data.length > 0 && <Lines label={t("links.moodle.title")}>{data.map((m) => <Line key={m.id} icon="list" name={m.name} sub={t("links.moodle.places", { n: m.places })} onClick={() => setOpen(m.id)}
        right={<Say kind={m.asked ? "warn" : !m.ready || !m.is_on ? "off" : m.practice ? "wait" : "good"}>{t(`links.state.${m.asked ? "asks" : !m.is_on ? "off" : !m.ready ? "values" : m.practice ? "practice" : "ready"}`)}</Say>} />)}</Lines>}
      {data.length > 0 && <Part title={t("links.marks.title")}><Quiet><MarksLine /></Quiet></Part>}
      {data.length > 0 && <KnownPeople />}
      {one && <OneMoodle key={one.id} m={one} again={again} onClose={() => setOpen("")} />}
    </Page>
  );
}

interface Known { id: string; name: string; program: string; how: string }
/** Who comes in from another program with one click; the office can take it back. */
export function KnownPeople() {
  const { t } = useTexts(), { data, again } = useCall<Known[]>("/links/known"), { busy, no, run } = useDo();
  if (!data?.length) return null;
  return (
    <OneFold>
      <Lines>
        <Fold icon="users" label={t("links.known.title")} value={t("links.known.n", { n: data.length })}>
          <Wrong error={no} />
          <Lines label={t("links.known.title")}>{data.map((k) => <Line key={k.id} name={k.name} sub={{ google: "Google", microsoft: "Microsoft" }[k.program] ?? "Moodle"} right={<Btn small busy={busy} label={`${t("links.known.forget")}: ${k.name}`} onClick={() => run(() => call("DELETE", `/links/known/${k.id}`), t("links.known.gone")).then(again)}>{t("links.known.forget")}</Btn>} />)}</Lines>
        </Fold>
      </Lines>
    </OneFold>
  );
}

function OneMoodle({ m, again, onClose }: { m: Lti; again: () => void; onClose: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [step, setStep] = useState<"ours" | "theirs">(m.ready ? "theirs" : "ours"), [trust, setTrust] = useState(m.trust_email), [on, setOn] = useState(m.is_on), [gone, setGone] = useState(false);
  const was = { name: m.name, issuer: m.issuer, client_id: m.client_id, deployments: m.deployments, auth_url: m.auth_url, token_url: m.token_url, keys_url: m.keys_url, trust_email: trust, is_on: on };
  const save = (body: typeof was) => run(() => call("PUT", `/links/lti/${m.id}`, body), t("kit.saved")).then((ok) => (again(), ok));
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget), of = (k: string) => String(f.get(k) ?? "").trim();
    save({ ...was, name: of("name"), issuer: of("issuer"), client_id: of("client_id"), deployments: of("deployments").split(/[\s,;]+/).filter(Boolean), auth_url: of("auth_url"), token_url: of("token_url"), keys_url: of("keys_url") }).then((ok) => ok && onClose());
  };
  if (gone)
    return (
      <Sheet title={t("links.moodle.take_ask", { name: m.name })} onClose={() => setGone(false)} foot={<><Btn onClick={() => setGone(false)} data-first>{t("kit.cancel")}</Btn><Btn kind="danger" busy={busy} onClick={() => run(() => call("DELETE", `/links/lti/${m.id}`)).then(() => (onClose(), again()))}>{t("links.source.take")}</Btn></>}>
        <Quiet>{t("links.moodle.take_what")}</Quiet>
      </Sheet>
    );
  return (
    <Sheet width={680} title={m.name} onClose={onClose} busy={busy} foot={step === "ours" ? <><Btn kind="warn" onClick={() => setGone(true)}>{t("links.source.take")}</Btn><Btn key="next" kind="primary" after="next" onClick={() => setStep("theirs")}>{t("links.moodle.next")}</Btn></> : <><Btn kind="warn" onClick={() => setGone(true)}>{t("links.source.take")}</Btn><Btn key="save" kind="primary" type="submit" form="lk-lti" busy={busy}>{t("kit.save")}</Btn></>}>
      {m.practice && <Practice act={<Btn small href={`${m.issuer}/`} target="_blank">{t("links.moodle.open")}</Btn>}>{t("links.moodle.practice")}</Practice>}
      <Views label={m.name} value={step} set={setStep} options={[{ value: "ours", label: t("links.moodle.ours") }, { value: "theirs", label: t("links.moodle.theirs") }]} />
      <Wrong error={no} fields={Object.fromEntries(THEIRS.map((k) => [k, t(`links.moodle.f.${k}`)]))} />
      {step === "ours" ? (
        <><Quiet>{t("links.moodle.ours_how")}</Quiet><Lines>{(["tool", "login", "keys", "launch"] as const).map((k) => <Copied key={k} label={t(`links.moodle.o.${k}`)} text={m.ours[k]} />)}</Lines></>
      ) : (
        <form id="lk-lti" className="ks-form" onSubmit={submit}>
          {m.asked && <Note kind="warn" title={t("links.moodle.asked", { n: m.asked })} act={<Btn small busy={busy} onClick={() => save({ ...was, deployments: [...m.deployments, m.asked] }).then((ok) => ok && onClose())}>{t("links.moodle.asked_yes")}</Btn>} />}
          <TextInput label={t("links.moodle.f.name")} name="name" defaultValue={m.name} maxLength={80} />
          {THEIRS.map((k) => <TextInput key={k} label={t(`links.moodle.f.${k}`)} name={k} defaultValue={k === "deployments" ? m.deployments.join(", ") : m[k]} dir="ltr" autoComplete="off" spellCheck={false} optional />)}
          <Lines>
            <OnOff name={t("links.moodle.trust")} sub={t("links.moodle.trust_sub")} on={trust} set={setTrust} />
            <OnOff name={t("links.moodle.on")} on={on} set={setOn} />
          </Lines>
        </form>
      )}
    </Sheet>
  );
}

// ---- Google and Microsoft

export function Accounts() {
  const { t } = useTexts(), { data, error, again } = useCall<Account[]>("/links/accounts"), { data: source } = useCall<Source>("/links/source"), [which, setWhich] = useState<Account["provider"]>(window.location.hash.endsWith("?microsoft") ? "microsoft" : "google");
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const a = data.find((x) => x.provider === which)!;
  return (
    <Page title={t("links.accounts.title")} back="/links" act={<Btn kind="primary" type="submit" form="lk-account">{t("kit.save")}</Btn>}>
      <Views label={t("links.accounts.title")} value={which} set={setWhich} options={[{ value: "google", label: "Google" }, { value: "microsoft", label: "Microsoft" }]} />
      <OneAccount key={which + a.saved_at + a.state} a={a} can={!!source?.can_practise} again={again} />
    </Page>
  );
}

function OneAccount({ a, can, again }: { a: Account; can: boolean; again: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), p = a.provider, practice = a.state === "practice", [signIn, setSignIn] = useState(a.sign_in), [classes, setClasses] = useState(a.classes), [gone, setGone] = useState(false);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget), of = (k: string) => String(f.get(k) ?? "").trim();
    run(() => call("PUT", `/links/accounts/${p}`, { domain: of("domain"), tenant: of("tenant"), client_id: of("client_id"), secret: of("secret"), sign_in: signIn, classes, rosters: false }), t("kit.saved")).then((ok) => ok && again());
  };
  return (
    <form id="lk-account" className="lk-sides" onSubmit={submit}>
      <div className="lk-side">
        <Wrong error={no} fields={{ domain: t("links.accounts.domain"), tenant: t("links.accounts.tenant"), client_id: t("links.accounts.client_id"), secret: t("links.accounts.secret") }} />
        {practice ? <Practice>{t("links.accounts.practice")}</Practice>
          : a.state === "ready" ? <Note kind="good" title={t("links.accounts.ready")}>{t("links.accounts.ready_why")}</Note>
            : <Note kind="warn" title={t("links.accounts.not")}>{t(a.uavatar ? "links.accounts.not_domain" : "links.accounts.not_entry")}</Note>}
        {can && a.state === "account_needed" && !a.client_id && !a.tenant && <div><Btn busy={busy} onClick={() => run(() => call("POST", `/links/accounts/${p}/practice`)).then(again)}>{t("links.practice.try")}</Btn></div>}
        <Lines>
          <OnOff icon="key" name={t(`links.accounts.sign_in_${p}`)} sub={t("links.accounts.sign_in_sub")} on={signIn} set={setSignIn} />
          <OnOff icon="users" name={t(`links.accounts.classes_${p}`)} sub={t("links.accounts.classes_sub")} on={classes} set={setClasses} />
        </Lines>
      </div>
      <Tile>
        <div className="ks-form">
          <TextInput label={t("links.accounts.domain")} name="domain" defaultValue={practice ? "" : a.domain} placeholder="school.example.org" dir="ltr" autoComplete="off" optional />
          {p === "microsoft" && <TextInput label={t("links.accounts.tenant")} name="tenant" defaultValue={practice ? "" : a.tenant} placeholder="00000000-0000-0000-0000-000000000000" dir="ltr" autoComplete="off" optional />}
          <details className="lk-more" open={!!a.client_id && !practice}>
            <summary><Ic name="down" size={18} className="sf-turn" />{t("links.accounts.own")}</summary>
            <div className="ks-form">
              <Quiet>{t("links.accounts.own_why")}</Quiet>
              <TextInput label={t("links.accounts.client_id")} name="client_id" defaultValue={practice ? "" : a.client_id} dir="ltr" autoComplete="off" optional />
              <TextInput label={t("links.accounts.secret")} name="secret" type="password" dir="ltr" autoComplete="new-password" optional hint={t(a.has_secret && !practice ? "links.secret_kept" : "links.secret_hint")} />
              <Lines><Copied label={t("links.accounts.redirect")} text={a.redirect} /></Lines>
            </div>
          </details>
          {(practice || a.client_id || a.domain || a.tenant) && <div><Btn small kind="warn" onClick={() => setGone(true)}>{t("links.source.take")}</Btn></div>}
        </div>
      </Tile>
      {gone && (
        <Sheet title={t("links.moodle.take_ask", { name: p === "google" ? "Google" : "Microsoft" })} onClose={() => setGone(false)} foot={<><Btn type="button" onClick={() => setGone(false)} data-first>{t("kit.cancel")}</Btn><Btn type="button" kind="danger" busy={busy} onClick={() => run(() => call("DELETE", `/links/accounts/${p}`)).then(() => (setGone(false), again()))}>{t("links.source.take")}</Btn></>}>
          <Quiet>{t("links.accounts.take_what")}</Quiet>
        </Sheet>
      )}
    </form>
  );
}

/** UAvatar's own entry at Google and at Microsoft, once for all schools. */
export function Clients() {
  const { t } = useTexts(), { data, error, again } = useCall<{ provider: Account["provider"]; client_id: string; has_secret: boolean; saved_by_name: string; redirect: string }[]>("/links/clients"), [open, setOpen] = useState(""), { busy, no, run } = useDo();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const one = data.find((c) => c.provider === open);
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    run(() => call("PUT", `/links/clients/${open}`, { client_id: String(f.get("client_id") ?? ""), secret: String(f.get("secret") ?? "") }), t("kit.saved")).then((ok) => ok && (setOpen(""), again()));
  };
  return (
    <Page title={t("links.clients.title")} sub={t("links.clients.sub")} back="/um/links">
      <Lines label={t("links.clients.title")}>{data.map((c) => <Line key={c.provider} icon={c.provider === "google" ? "users" : "chat"} name={c.provider === "google" ? "Google" : "Microsoft"} sub={c.saved_by_name || undefined} onClick={() => setOpen(c.provider)} right={<Say kind={c.client_id ? "good" : "off"}>{t(c.client_id ? "links.clients.there" : "links.state.none")}</Say>} />)}</Lines>
      <Note kind="info" title={t("links.clients.paper")}>docs/school/papers/LINKS.md</Note>
      {one && (
        <Sheet title={one.provider === "google" ? "Google" : "Microsoft"} sub={t("links.clients.once")} onClose={() => setOpen("")} busy={busy} foot={<><Btn onClick={() => setOpen("")}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form="lk-client" busy={busy}>{t("kit.save")}</Btn></>}>
          <form id="lk-client" className="ks-form" onSubmit={submit}>
            <Wrong error={no} fields={{ client_id: t("links.accounts.client_id"), secret: t("links.accounts.secret") }} />
            <Lines><Copied label={t("links.accounts.redirect")} text={one.redirect} /></Lines>
            <TextInput label={t("links.accounts.client_id")} name="client_id" defaultValue={one.client_id} dir="ltr" autoComplete="off" hint={t("links.clients.empty")} />
            <TextInput label={t("links.accounts.secret")} name="secret" type="password" dir="ltr" autoComplete="new-password" optional={one.has_secret} hint={t(one.has_secret ? "links.secret_kept" : "links.secret_hint")} />
          </form>
        </Sheet>
      )}
    </Page>
  );
}

