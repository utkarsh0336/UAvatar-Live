import { useState, type FormEvent } from "react";
import { call, useCall } from "../../kit/api";
import { MENU, type Mod } from "../../kit/menu";
import { Badge, Btn, Cards, Chips, Face, Find, Fold, Lines, Many, Note, OneFold, Page, Part, Quiet, Say, Sheet, Tag, useCompact, Views } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong } from "../../kit/ui";
import { Invitation, Small, Thing, useDo, type Card } from "./bits";

interface Staff { id: string; name: string; email: string; role: string; tabs: string[]; own_choice: boolean; state: "in" | "invited" | "none"; second_step: boolean; signed_in_at: string | null; until: string | null; locked: boolean; me: boolean }
type Part3 = "sm" | "te" | "st";
interface Rule { module: Part3; school_id: string | null; people: number; sees: string[] }
interface One { id: string | null; person_id: string; name: string; school_id: string; school: string; module: Part3; sees: string[]; usual: string[]; until: string | null }
const ROLES = ["admin", "licences", "support", "lessons", "security", "reader"];
const TABS: Record<string, string[]> = { admin: MENU.um.map((x) => x.key), licences: ["dash", "schools", "plans"], support: ["dash", "schools", "links", "health"], lessons: ["dash", "avatar", "langs", "know", "ai"], security: ["dash", "health", "audit", "users"], reader: ["dash", "health"] };
const SIGNS = { sm: "key", te: "teacher", st: "users" } as const;

/** Canvases "UmUsers" and "UmAccess": UAvatar's own people, and what everybody else sees. */
export function Users() {
  const { t } = useTexts(), phone = useCompact(), [view, setView] = useState<"staff" | "access">("staff"), [add, setAdd] = useState(false);
  const views = <Views label={t("um.u.views")} value={view} set={setView} options={[{ value: "staff", label: t("um.u.staff") }, { value: "access", label: t("um.u.access") }]} />;
  const invite = view === "staff" && <Btn kind="primary" icon="plus" onClick={() => setAdd(true)}>{t("um.u.invite")}</Btn>;
  return <Page title={t("um.users")} act={phone ? invite : <>{views}{invite}</>}>{phone && views}{view === "staff" ? <Ours add={add} setAdd={setAdd} /> : <Access />}</Page>;
}
/** The tabs of a menu to choose from. The first one always stays, so it does not stand here. */
function Tabs({ mod, value, set }: { mod: Mod; value: string[]; set: (v: string[]) => void }) {
  const { t } = useTexts();
  return <><Many label={t("um.u.sees")} value={value} set={set} options={MENU[mod].slice(1).map((x) => ({ value: x.key, label: t(`kit.tab.${mod}.${x.key}`), icon: x.icon }))} /><Quiet>{t("um.u.first", { tab: t(`kit.tab.${mod}.${MENU[mod][0].key}`) })}</Quiet></>;
}

function Ours({ add, setAdd }: { add: boolean; setAdd: (v: boolean) => void }) {
  const { t } = useTexts(), { data, error, again } = useCall<Staff[]>("/um/staff"), [open, setOpen] = useState<Staff>(), [card, setCard] = useState<Card>();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const without = data.filter((s) => !s.second_step && s.state === "in" && !s.locked), names = without.map((s) => s.name).join(comma());
  const tag = (s: Staff) => (s.locked ? <Tag kind="bad" icon="lock">{t("um.u.locked")}</Tag> : s.state === "invited" ? <Tag kind="info" icon="clock">{t("um.u.invited")}</Tag> : s.state === "in" && !s.second_step ? <Tag kind="warn" icon="alert">{t("um.u.no_step")}</Tag> : null);
  return (
    <>
      {without.length > 0
        ? <Note kind="warn" icon="shield" title={t("um.u.step")} act={<Btn kind="primary" small href={`mailto:${without.map((s) => s.email).join(",")}?subject=${encodeURIComponent(t("um.u.step"))}&body=${encodeURIComponent(t("um.u.step_letter"))}`}>{t("um.u.remind")}</Btn>}>{t("um.u.step_who", { names })}</Note>
        : <Note icon="shield" title={t("um.u.step")} />}
      <Cards n={4} least={260} grow={data.length > 4}>{data.map((s) => <Thing key={s.id} top={(size) => <Face name={s.name} size={size + 8} />} name={s.name} sub={t(`um.role.${s.role}`)} foot={tag(s)} onClick={() => setOpen(s)} />)}</Cards>
      {open && <OneStaff staff={open} onClose={() => setOpen(undefined)} changed={() => (setOpen(undefined), again())} card={(c) => (setOpen(undefined), setCard(c))} />}
      {add && <NewStaff onClose={() => setAdd(false)} done={(c) => (setAdd(false), setCard(c), again())} />}
      {card && <Invitation card={card} onClose={() => (setCard(undefined), again())} />}
    </>
  );
}

function OneStaff({ staff: s, onClose, changed, card }: { staff: Staff; onClose: () => void; changed: () => void; card: (c: Card) => void }) {
  const { t, date } = useTexts(), { busy, no, run } = useDo(), [role, setRole] = useState(s.role), [tabs, setTabs] = useState(s.tabs), all = MENU.um.length;
  const save = (locked: boolean, said: string) => void run(() => call("PATCH", `/um/staff/${s.id}`, { role, tabs, locked }), said).then((ok) => ok && changed());
  return (
    <Sheet title={s.name} sub={s.email} lead={<Face name={s.name} size={52} />} onClose={onClose} busy={busy}
      foot={<>{!s.me && (s.locked ? <Btn icon="lock" busy={busy} onClick={() => save(false, t("um.u.open_done", { name: s.name }))}>{t("um.u.open")}</Btn> : <Btn kind="warn" icon="lock" busy={busy} onClick={() => save(true, t("um.u.lock_done", { name: s.name }))}>{t("um.u.lock")}</Btn>)}
        <Btn kind="primary" icon="check" busy={busy} onClick={() => save(s.locked, t("um.saved"))}>{t("um.save")}</Btn></>}>
      {no && <Wrong error={no} />}
      {s.locked && <Note kind="bad" icon="lock" title={t("um.u.locked")}>{t("um.u.locked_sub")}</Note>}
      {s.state !== "in" && !s.locked && (
        <Note kind="info" icon="key" title={s.until ? t("um.u.invited_until", { day: date(s.until, { day: "numeric", month: "long" }) }) : t("um.u.no_password")} act={<Btn kind="soft" small busy={busy} onClick={() => void run(async () => card(await call<Card>("POST", `/um/staff/${s.id}/start`)))}>{t("um.u.new_code")}</Btn>} />
      )}
      <Select label={t("um.u.role")} value={role} data-first onChange={(e) => (setRole(e.target.value), setTabs(TABS[e.target.value]))} options={ROLES.map((r) => ({ value: r, label: t(`um.role.${r}`) }))} />
      <OneFold>
        <Lines>
          <Fold icon="eye" label={t("um.u.sees")} value={t("um.u.tabs", { n: tabs.length, of: all })}><Tabs mod="um" value={tabs} set={setTabs} /></Fold>
          <Fold icon="shield" label={t("um.u.second")} value={t(s.second_step ? "um.u.second_on" : "um.u.second_off")} />
          <Fold icon="clock" label={t("um.u.last")} value={s.signed_in_at ? date(s.signed_in_at, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }) : t("um.u.never")} />
          {s.state === "invited" && <Fold icon="bin" label={t("um.u.mistake")} value={t("um.ask.take_back")}><Btn kind="warn" small busy={busy} onClick={() => void run(() => call("DELETE", `/um/staff/${s.id}`), t("um.u.taken")).then((ok) => ok && changed())}>{t("um.u.take_back")}</Btn></Fold>}
        </Lines>
      </OneFold>
    </Sheet>
  );
}

function NewStaff({ onClose, done }: { onClose: () => void; done: (c: Card) => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [name, setName] = useState(""), [email, setEmail] = useState(""), [role, setRole] = useState<string>();
  const send = (e: FormEvent) => (e.preventDefault(), void run(async () => done(await call<Card>("POST", "/um/staff", { name, email, role }))));
  return (
    <Sheet title={t("um.u.invite")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form="um-staff" busy={busy} disabled={!role}>{t("um.u.make")}</Btn></>}>
      {no && <Wrong error={no} />}
      <form id="um-staff" className="um-form" onSubmit={send}>
        <TextInput label={t("um.f.person")} value={name} maxLength={80} autoComplete="off" data-first onChange={(e) => setName(e.target.value)} />
        <TextInput label={t("um.f.email")} type="email" value={email} maxLength={120} autoComplete="off" onChange={(e) => setEmail(e.target.value)} />
        <div className="um-ask"><b>{t("um.u.role")}</b><Chips label={t("um.u.role")} value={role} set={setRole} options={ROLES.map((r) => ({ value: r, label: t(`um.role.${r}`) }))} />
          {role && <Quiet>{t("um.u.will_see", { tabs: TABS[role].map((x) => t(`kit.tab.um.${x}`)).join(comma()) })}</Quiet>}</div>
      </form>
    </Sheet>
  );
}

function Access() {
  const { t } = useTexts(), { data, error, again } = useCall<{ rules: Rule[]; people: One[] }>("/um/access"), schools = useCall<{ id: string; name: string }[]>("/um/schools");
  const [role, setRole] = useState<Part3>(), [one, setOne] = useState<One>(), [who, setWho] = useState(""), { busy, no, run } = useDo();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const find = (e: FormEvent) => (e.preventDefault(), void run(async () => setOne(await call<One>("GET", `/um/access/find?who=${encodeURIComponent(who.trim())}`))));
  const differs = (p: One) => {
    const more = p.sees.filter((x) => !p.usual.includes(x)).length, less = p.usual.filter((x) => !p.sees.includes(x)).length;
    return [more && t("um.a.more", { n: more }), less && t("um.a.less", { n: less })].filter(Boolean).join(comma()) || t("um.a.same");
  };
  return (
    <>
      <Part title={t("um.a.all")} grow>
        <Cards n={3} grow>{data.rules.filter((r) => !r.school_id).map((r) => <Thing key={r.module} icon={SIGNS[r.module]} name={t(`um.a.${r.module}`)} sub={t("um.a.people", { n: r.people })} foot={<Say kind="acc" icon="eye">{t("um.u.tabs", { n: r.sees.length, of: MENU[r.module].length })}</Say>} onClick={() => setRole(r.module)} />)}</Cards>
      </Part>
      <Part title={t("um.a.person")} right={<form className="um-find" onSubmit={find}><Find label={t("um.a.find")} value={who} set={setWho} /><Btn kind="soft" type="submit" busy={busy} disabled={who.trim().length < 3}>{t("um.a.open")}</Btn></form>}>
        {no && <Wrong error={no} />}
        {data.people.length ? <Cards n={3} gap={12}>{data.people.map((p) => <Small key={p.person_id + p.module} top={<Face name={p.name} size={46} />} name={p.name} sub={differs(p)} onClick={() => setOne(p)} />)}</Cards> : <Quiet>{t("um.a.nobody")}</Quiet>}
      </Part>
      {role && <ForRole mod={role} rules={data.rules} schools={schools.data ?? []} onClose={() => setRole(undefined)} saved={() => (setRole(undefined), again())} />}
      {one && <ForOne person={one} onClose={() => setOne(undefined)} saved={() => (setOne(undefined), again())} />}
    </>
  );
}

function ForRole({ mod, rules, schools, onClose, saved }: { mod: Part3; rules: Rule[]; schools: { id: string; name: string }[]; onClose: () => void; saved: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [school, setSchool] = useState(""), of = (id: string) => rules.find((r) => r.module === mod && (r.school_id ?? "") === id), [sees, setSees] = useState(of("")?.sees ?? []);
  const save = () => void run(() => call("PUT", "/um/access", { module: mod, school_id: school || null, sees }), t("um.saved")).then((ok) => ok && saved());
  return (
    <Sheet title={t(`um.a.${mod}`)} sub={t("um.a.people", { n: of(school)?.people ?? 0 })} lead={<Badge icon={SIGNS[mod]} size={52} />} width={640} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" busy={busy} onClick={save}>{t("um.save")}</Btn></>}>
      {no && <Wrong error={no} />}
      <Select label={t("um.a.where")} value={school} onChange={(e) => (setSchool(e.target.value), setSees(of(e.target.value)?.sees ?? []))} options={[{ value: "", label: t("um.a.every") }, ...schools.map((s) => ({ value: s.id, label: s.name }))]} />
      <div className="um-ask"><b>{t("um.a.they")}</b><Tabs mod={mod} value={sees} set={setSees} /></div>
    </Sheet>
  );
}

function ForOne({ person: p, onClose, saved }: { person: One; onClose: () => void; saved: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [sees, setSees] = useState(p.sees), [long, setLong] = useState<"always" | "until">(p.until ? "until" : "always"), [until, setUntil] = useState(p.until ?? "");
  const save = () => void run(() => call("PUT", "/um/access", { module: p.module, school_id: p.school_id, person_id: p.person_id, sees, until: long === "until" ? until : null }), t("um.saved")).then((ok) => ok && saved());
  return (
    <Sheet title={p.name} sub={p.school} lead={<Face name={p.name} size={52} />} width={640} onClose={onClose} busy={busy}
      foot={<>{p.id ? <Btn icon="undo" busy={busy} onClick={() => void run(() => call("DELETE", `/um/access/${p.id}`), t("um.saved")).then((ok) => ok && saved())}>{t("um.a.like_all")}</Btn> : <Btn onClick={onClose}>{t("kit.cancel")}</Btn>}
        <Btn kind="primary" icon="check" busy={busy} disabled={long === "until" && !until} onClick={save}>{t("um.save")}</Btn></>}>
      {no && <Wrong error={no} />}
      <div className="um-ask"><b>{t("um.a.sees", { name: p.name })}</b><Tabs mod={p.module} value={sees} set={setSees} /></div>
      <div className="um-ask"><b>{t("um.a.long")}</b><Chips label={t("um.a.long")} value={long} set={setLong} options={[{ value: "always", label: t("um.a.always") }, { value: "until", label: t("um.a.until") }]} />
        {long === "until" && <TextInput label={t("um.r.day")} type="date" value={until} onChange={(e) => setUntil(e.target.value)} />}</div>
    </Sheet>
  );
}
