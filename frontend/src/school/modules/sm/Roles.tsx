import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { MENU, type Mod } from "../../kit/menu";
import type { Me } from "../../kit/pages";
import { Ask, Badge, Btn, Face, Find, Fold, Line, Lines, Note, OneFold, Page, Quiet, Say, Sheet, Tag, type IcName } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Busy, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { Doors } from "../safety/offers";
import { useDo } from "./office";

interface Staff {
  id: string; uid: string; given_name: string; family_name: string; shown_name: string; language: string; email: string; left_on: string | null;
  roles: string[]; position: string; job_title: string | null; phone: string | null; started_on: string | null; teaching: number; in_charge_of: string[];
  /** Has a role of the school's own, and so not all rights of the office. */
  narrow?: boolean;
}
interface School { name: string; language: string; time_zone: string }
interface Mine { switches: { key: string; on: boolean; allowed_by_plan: boolean }[]; licence: { plan_name: string; ends_on: string; seats: number | null } | null; students: number }
/** A role of the school's own (module um, duties.py), and the ready one for data protection. */
type Right = "teachers" | "students" | "rooms" | "know" | "plan" | "ai" | "reports" | "privacy" | "audit";
interface Duty { id: string | null; kind: "own" | "guard"; name: string; sees: Right[]; changes: Right[]; people: { id: string; name: string }[] }
const RIGHTS: Right[] = ["teachers", "students", "rooms", "know", "plan", "ai", "reports", "privacy", "audit"];
type Kind = "principal" | "office" | "teacher" | "student";
/** What a role sees and may do. Fixed in the service (each call names its roles); here it is only said in words. */
const ROLES: Record<Kind, { icon: IcName; mod: Mod; may: [string, boolean][] }> = {
  principal: { icon: "key", mod: "sm", may: [["answers", true], ["marks", false], ["documents", true], ["roles", true]] },
  office: { icon: "idcard", mod: "sm", may: [["answers", true], ["marks", false], ["documents", true], ["roles", true]] },
  teacher: { icon: "teacher", mod: "te", may: [["answers_own", true], ["marks", true], ["documents", false], ["roles", false]] },
  student: { icon: "users", mod: "st", may: [] },
};
const isAdmin = (s: Staff) => s.roles.includes("school_admin");
const inRole = (staff: Staff[], role: Kind) => staff.filter((s) => (role === "teacher" ? s.roles.includes("teacher") : isAdmin(s) && !s.narrow && (s.position === "principal") === (role === "principal")));

/** Canvas "SmRoles": who may do what, how people sign in, and the account of the school. */
export function Roles({ me }: { me: Me }) {
  const { t } = useTexts(), staff = useCall<Staff[]>("/masters/people/staff"), mine = useCall<Mine>("/licences/mine"), duties = useCall<Duty[]>("/um/duties"), [open, setOpen] = useState("");
  const error = [staff, mine, duties].find((x) => x.error && !x.data);
  if (error) return <Wrong error={error.error} again={error.again} />;
  if (!staff.data || !mine.data || !duties.data) return <Busy />;
  const narrow = new Set(duties.data.flatMap((d) => d.people.map((p) => p.id))), here = staff.data.filter((s) => !s.left_on).map((s) => ({ ...s, narrow: narrow.has(s.id) })), names = (role: Kind) => { const p = inRole(here, role); return p.length > 2 ? t("sm.roles.people", { n: p.length }) : p.map((s) => s.shown_name).join(comma()) || t("sm.roles.nobody"); };
  const close = () => setOpen(""), role = open in ROLES ? (open as Kind) : undefined, again = () => (staff.again(), duties.again());
  const guard = duties.data.find((d) => d.kind === "guard")!, own = duties.data.filter((d) => d.kind === "own"), duty = open === "guard" ? guard : own.find((d) => d.id === open), held = (d: Duty) => (d.people.length > 2 ? t("sm.roles.people", { n: d.people.length }) : d.people.map((p) => p.name).join(comma()) || t("sm.roles.nobody"));
  return (
    <Page title={t("kit.tab.sm.roles")}>
      <Doors n={4} label={t("kit.tab.sm.roles")} doors={[
        { key: "principal", icon: "key", name: t("sm.roles.r.principal"), sub: names("principal"), open: () => setOpen("principal") },
        { key: "office", icon: "idcard", name: t("sm.roles.r.office"), sub: names("office"), open: () => setOpen("office") },
        { key: "guard", icon: "shield", name: t("sm.roles.r.guard"), sub: held(guard), open: () => setOpen("guard") },
        { key: "teacher", icon: "teacher", name: t("sm.roles.r.teacher"), sub: names("teacher"), open: () => setOpen("teacher") },
        { key: "student", icon: "users", name: t("sm.roles.r.student"), sub: t("sm.roles.people", { n: mine.data.students }), open: () => setOpen("student") },
        ...own.map((d) => ({ key: d.id!, icon: "idcard" as const, name: d.name, sub: held(d), open: () => setOpen(d.id!) })),
        { key: "sign", icon: "lock", name: t("sm.roles.sign"), sub: t("sm.roles.sign_sub"), open: () => setOpen("sign") },
        { key: "school", icon: "school", name: t("sm.roles.school"), sub: t("sm.roles.school_sub"), open: () => setOpen("school") },
        { key: "new", icon: "plus", dash: true, name: t("sm.roles.new"), sub: t("sm.roles.new_sub"), open: () => setOpen("new") },
      ]} />
      {role && <Role role={role} staff={here} me={me} students={mine.data.students} again={again} onClose={close} />}
      {duty && <Own duty={duty} staff={here} me={me} again={again} onClose={close} />}
      {open === "new" && <OwnForm onClose={close} done={(id) => (again(), setOpen(id))} />}
      {open === "sign" && <SignIn onClose={close} />}
      {open === "school" && <SchoolAccount mine={mine.data} onClose={close} />}
    </Page>
  );
}

/** Canvas "SmRoleOne". Giving the rights of the office, or taking them back, is asked for with the exact words of what it means. */
function Role({ role, staff, me, students, again, onClose }: { role: Kind; staff: Staff[]; me: Me; students: number; again: () => void; onClose: () => void }) {
  const { t } = useTexts(), { icon, mod, may } = ROLES[role], [step, setStep] = useState<"" | "add" | Staff>(""), [all, setAll] = useState(false), { busy, wrong, run } = useDo();
  const people = role === "student" ? [] : inRole(staff, role), office = role === "principal" || role === "office", tabs = MENU[mod];
  const give = (s: Staff, rights: "teacher" | "school_admin") => run(() => call("PATCH", `/masters/people/staff/${s.id}`, {
    given_name: s.given_name, family_name: s.family_name, shown_name: s.shown_name, language: s.language, email: s.email, job_title: s.job_title ?? "", phone: s.phone ?? "", started_on: s.started_on,
    rights, position: rights === "school_admin" ? role : s.in_charge_of.length ? "class_in_charge" : "", also_teaches: s.roles.includes("teacher"),
  })).then((ok) => ok && (tell(t(rights === "teacher" ? "sm.roles.taken" : "sm.roles.given", { name: s.shown_name })), again(), setStep("")));
  if (step === "add") return <Choose staff={staff.filter((s) => !isAdmin(s))} title={t("sm.roles.add_to", { role: t(`sm.roles.r.${role}`) })} pick={setStep} onClose={() => setStep("")} />;
  if (step) {
    const takes = people.some((p) => p.id === step.id);
    return (
      <Sheet title={t(takes ? "sm.roles.take_ask" : "sm.roles.give_ask", { name: step.shown_name, role: t(`sm.roles.r.${role}`) })} onClose={() => setStep("")} busy={busy}
        foot={<><Btn onClick={() => setStep("")}>{t("kit.cancel")}</Btn><Btn kind={takes ? "danger" : "primary"} busy={busy} onClick={() => give(step, takes ? "teacher" : "school_admin")}>{t(takes ? "sm.roles.take" : "sm.roles.give")}</Btn></>}>
        <Wrong error={wrong} />
        <Note kind="warn" title={t(takes ? "sm.roles.take_what" : "sm.roles.give_what")}>{t(takes ? "sm.roles.take_more" : "sm.roles.give_more")}</Note>
      </Sheet>
    );
  }
  return (
    <Sheet width={640} lead={<Badge icon={icon} size={52} />} title={t(`sm.roles.r.${role}`)} sub={t("sm.roles.people", { n: role === "student" ? students : people.length })} onClose={onClose}
      foot={<>{office ? <Btn icon="plus" onClick={() => setStep("add")}>{t("sm.roles.add")}</Btn> : <Btn icon="plus" href={role === "teacher" ? "/sm/teachers" : "/sm/students"}>{t("sm.roles.add")}</Btn>}<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      <Lines>
        <Fold icon="eye" label={t("sm.roles.see")} value={t("sm.roles.tabs", { n: tabs.length })}><div className="sf-row sf-row--wrap sm-care-tabs">{tabs.map((x) => <Tag key={x.key} kind="acc" icon="check">{t(`kit.tab.${mod}.${x.key}`)}</Tag>)}</div></Fold>
        {may.map(([what, yes]) => <Line key={what} name={t(`sm.roles.may.${what}`)} right={<Say kind={yes ? "good" : "off"}>{t(yes ? "sm.roles.yes" : "sm.roles.no")}</Say>} />)}
      </Lines>
      {role === "student" ? <Quiet>{t("sm.roles.student_own")}</Quiet> : <Quiet>{t("sm.roles.fixed")}</Quiet>}
      {people.length > 0 && office && <Lines label={t(`sm.roles.r.${role}`)}>{people.slice(0, all ? undefined : 5).map((p) => <Line key={p.id} lead={<Face name={p.shown_name} size={40} />} name={p.shown_name} sub={p.uid === me.uid ? t("sm.roles.you") : undefined} right={p.uid !== me.uid && <Btn small kind="warn" label={`${t("sm.roles.take")}: ${p.shown_name}`} onClick={() => setStep(p)}>{t("sm.roles.take")}</Btn>} />)}</Lines>}
      {people.length > 5 && office && !all && <div><Btn kind="ghost" icon="down" onClick={() => setAll(true)}>{t("sm.privacy.show_all")}</Btn></div>}
    </Sheet>
  );
}

/** A role of the school's own: what it may do, and who has it. */
function Own({ duty, staff, me, again, onClose }: { duty: Duty; staff: Staff[]; me: Me; again: () => void; onClose: () => void }) {
  const { t } = useTexts(), [step, setStep] = useState<"" | "add" | "edit" | "gone" | { id: string; name: string; takes: boolean }>(""), { busy, wrong, run } = useDo(), name = duty.kind === "guard" ? t("sm.roles.r.guard") : duty.name;
  const give = (who: { id: string; name: string; takes: boolean }) => run(() => call("PUT", `/um/duties/people/${who.id}`, { duty: who.takes ? null : duty.id ?? "guard" })).then((ok) => ok && (tell(t(who.takes ? "sm.roles.taken" : "sm.roles.given", { name: who.name })), again(), setStep("")));
  if (step === "edit") return <OwnForm duty={duty} onClose={() => setStep("")} done={() => (again(), setStep(""))} />;
  if (step === "gone") return <Ask title={t("sm.roles.gone_ask", { role: name })} yes={t("sm.roles.gone")} onClose={() => setStep("")} onYes={() => run(() => call("DELETE", `/um/duties/${duty.id}`)).then((ok) => (setStep(""), ok && (again(), onClose())))} />;
  if (step === "add") return <Choose staff={staff.filter((s) => s.uid !== me.uid && !duty.people.some((p) => p.id === s.id))} title={t("sm.roles.add_to", { role: name })} pick={(s) => setStep({ id: s.id, name: s.shown_name, takes: false })} onClose={() => setStep("")} />;
  if (step)
    return (
      <Sheet title={t(step.takes ? "sm.roles.take_ask" : "sm.roles.give_ask", { name: step.name, role: name })} onClose={() => setStep("")} busy={busy}
        foot={<><Btn onClick={() => setStep("")}>{t("kit.cancel")}</Btn><Btn kind={step.takes ? "danger" : "primary"} busy={busy} onClick={() => give(step)}>{t(step.takes ? "sm.roles.take" : "sm.roles.give")}</Btn></>}>
        <Wrong error={wrong} />
        <Note kind="warn" title={t(step.takes ? "sm.roles.take_what" : "sm.roles.own_what")}>{t(step.takes ? "sm.roles.take_more" : "sm.roles.own_more")}</Note>
      </Sheet>
    );
  return (
    <Sheet width={640} lead={<Badge icon={duty.kind === "guard" ? "shield" : "idcard"} size={52} />} title={name} sub={t("sm.roles.people", { n: duty.people.length })} onClose={onClose}
      foot={<>{duty.kind === "own" && !duty.people.length && <Btn kind="warn" onClick={() => setStep("gone")}>{t("sm.roles.gone")}</Btn>}<Btn icon="plus" onClick={() => setStep("add")}>{t("sm.roles.add")}</Btn><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      <Wrong error={wrong} />
      <Lines label={t("sm.roles.see")}>
        {RIGHTS.filter((r) => duty.sees.includes(r) || duty.changes.includes(r)).map((r) => <Line key={r} name={t(`kit.tab.sm.${r}`)} right={<Say kind={duty.changes.includes(r) ? "good" : "off"}>{t(duty.changes.includes(r) ? "sm.roles.changes" : "sm.roles.sees")}</Say>} />)}
        {duty.kind === "own" && <Line icon="pen" name={t("sm.roles.edit")} onClick={() => setStep("edit")} />}
      </Lines>
      {duty.people.length > 0 && <Lines label={name}>{duty.people.map((p) => <Line key={p.id} lead={<Face name={p.name} size={40} />} name={p.name} right={<Btn small kind="warn" label={`${t("sm.roles.take")}: ${p.name}`} onClick={() => setStep({ ...p, takes: true })}>{t("sm.roles.take")}</Btn>} />)}</Lines>}
    </Sheet>
  );
}

/** Nothing is chosen beforehand: a right is given by hand, page by page. */
function OwnForm({ duty, onClose, done }: { duty?: Duty; onClose: () => void; done: (id: string) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [name, setName] = useState(duty?.name ?? ""), [may, setMay] = useState<Partial<Record<Right, string>>>(Object.fromEntries(RIGHTS.map((r) => [r, duty?.changes.includes(r) ? "changes" : duty?.sees.includes(r) ? "sees" : ""])));
  const of = (what: string) => RIGHTS.filter((r) => may[r] === what);
  const save = () => { let id = duty?.id ?? ""; void run(async () => { id = (await call<Duty>(duty ? "PATCH" : "POST", duty ? `/um/duties/${duty.id}` : "/um/duties", { name, sees: of("sees"), changes: of("changes") })).id!; }).then((ok) => ok && (tell(t("sm.care.saved")), done(id))); };
  return (
    <Sheet title={t(duty ? "sm.roles.edit" : "sm.roles.new")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!name.trim() || !RIGHTS.some((r) => may[r])} onClick={save}>{t("kit.save")}</Btn></>}>
      <Wrong error={wrong} />
      <TextInput label={t("sm.roles.name")} value={name} maxLength={60} data-first onChange={(e) => setName(e.target.value)} dir="auto" />
      <ul className="sm-may" aria-label={t("sm.roles.see")}>
        {RIGHTS.map((r) => (
          <li key={r}><span>{t(`kit.tab.sm.${r}`)}</span>
            <Select label="" aria-label={t(`kit.tab.sm.${r}`)} value={may[r]} onChange={(e) => setMay({ ...may, [r]: e.target.value })} options={["", "sees", "changes"].map((v) => ({ value: v, label: t(v ? `sm.roles.${v}` : "sm.roles.no") }))} /></li>
        ))}
      </ul>
    </Sheet>
  );
}

function Choose({ staff, title, pick, onClose }: { staff: Staff[]; title: string; pick: (s: Staff) => void; onClose: () => void }) {
  const { t } = useTexts(), [text, setText] = useState(""), found = staff.filter((s) => s.shown_name.toLowerCase().includes(text.trim().toLowerCase()));
  return (
    <Sheet title={title} sub={t("sm.roles.of_staff")} onClose={onClose} foot={<><Btn href="/sm/teachers">{t("sm.roles.somebody_new")}</Btn><Btn onClick={onClose}>{t("kit.cancel")}</Btn></>}>
      <Find label={t("sm.roles.find")} value={text} set={setText} />
      {found.length ? <Lines label={title}>{found.slice(0, 6).map((s) => <Line key={s.id} lead={<Face name={s.shown_name} size={40} />} name={s.shown_name} onClick={() => pick(s)} />)}</Lines> : <Quiet>{t("sm.privacy.nobody")}</Quiet>}
      {found.length > 6 && <Quiet>{t("sm.privacy.more_found", { n: found.length - 6 })}</Quiet>}
    </Sheet>
  );
}

/** Canvas "SmRolesSign". UAvatar's rules are the least; the office may make three of them stricter, never weaker. The second step is always on. */
interface Rules { shortest: number; idle_minutes: number; longest_hours: number }
function SignIn({ onClose }: { onClose: () => void }) {
  const { t } = useTexts(), ways = useCall<Rules>("/um/sign-rules"), [draft, setDraft] = useState<Partial<Rules>>({}), { busy, wrong, run } = useDo(), people = useCall<{ id: string; name: string; factor_on: boolean; factor_needed: boolean }[]>("/people/accounts");
  const error = ways.error ?? people.error, without = people.data?.filter((p) => p.factor_needed && !p.factor_on) ?? [];
  const now = ways.data && { ...ways.data, ...draft }, save = () => run(() => call("PUT", "/um/sign-rules", now)).then((ok) => ok && (tell(t("sm.care.saved")), onClose()));
  const pick = (key: keyof Rules, label: string, steps: number[], name: (n: number) => string) => <Select label={label} value={now![key]} onChange={(e) => setDraft({ ...draft, [key]: Number(e.target.value) })} options={[...new Set([...steps, now![key]])].sort((a, b) => a - b).map((n) => ({ value: String(n), label: name(n) }))} />;
  return (
    <Sheet title={t("sm.roles.sign")} sub={t("sm.roles.sign_all")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!now || !Object.keys(draft).length} onClick={save}>{t("sm.care.save")}</Btn></>}>
      <Wrong error={wrong ?? error} again={() => (ways.again(), people.again())} />
      {!error && (!ways.data || !people.data) && <Busy />}
      {now && people.data && (
        <OneFold>
          {pick("shortest", t("sm.roles.shortest"), [12, 14, 16, 20], (n) => t("sm.roles.letters", { n }))}
          <div className="sm-care-pair">
            {pick("idle_minutes", t("sm.roles.out"), [15, 30, 60, 120], (n) => t("sm.roles.minutes", { n }))}
            {pick("longest_hours", t("sm.roles.longest"), [4, 8, 12], (n) => t("sm.roles.hours", { n }))}
          </div>
          <Lines label={t("sm.roles.sign")}>
            <Line icon="shield" name={t("sm.roles.two")} sub={t("sm.roles.two_who")} right={<Say kind="good">{t("sm.roles.always")}</Say>} />
            {without.length > 0 ? (
              <Fold icon="alert" label={t("sm.roles.without")} value={t("sm.roles.people", { n: without.length })}><Quiet>{without.slice(0, 8).map((p) => p.name).join(comma())}{without.length > 8 && ` ${t("sm.privacy.more_found", { n: without.length - 8 })}`}</Quiet><Quiet>{t("sm.roles.without_what")}</Quiet></Fold>
            ) : <Line icon="ok" name={t("sm.roles.all_two")} />}
            <Line icon="key" name={t("sm.roles.accounts")} href="/people/accounts" />
          </Lines>
        </OneFold>
      )}
    </Sheet>
  );
}

/** Canvas "SmSchool". */
function SchoolAccount({ mine, onClose }: { mine: Mine; onClose: () => void }) {
  const { t, language, date } = useTexts(), school = useCall<School>("/masters/school"), zones = useCall<string[]>("/masters/zones"), [draft, setDraft] = useState<Partial<School>>({}), { busy, wrong, run } = useDo();
  const now = school.data && { ...school.data, ...draft }, names = new Intl.DisplayNames([language], { type: "language" }), inPlan = mine.switches.filter((s) => s.key !== "knowledge_office");
  const save = () => run(() => call("PATCH", "/masters/school", { name: now!.name, language: now!.language, time_zone: now!.time_zone })).then((ok) => ok && (tell(t("sm.care.saved")), onClose()));
  return (
    <Sheet title={t("sm.roles.school")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!now?.name.trim() || !Object.keys(draft).length} onClick={save}>{t("sm.care.save")}</Btn></>}>
      <Wrong error={school.error ?? zones.error ?? wrong} />
      {!now && !school.error && <Busy />}
      {now && (
        <>
          <TextInput label={t("sm.roles.name")} value={now.name} maxLength={120} onChange={(e) => setDraft({ ...draft, name: e.target.value })} dir="auto" />
          <div className="sm-care-pair">
            <Select label={t("sm.roles.language")} value={now.language} onChange={(e) => setDraft({ ...draft, language: e.target.value })} options={LANGUAGES.map(({ code: l }) => ({ value: l, label: names.of(l) ?? l }))} />
            <Select label={t("sm.roles.time")} value={now.time_zone} onChange={(e) => setDraft({ ...draft, time_zone: e.target.value })} options={(zones.data ?? [now.time_zone]).map((z) => ({ value: z, label: z.replace(/_/g, " ") }))} />
          </div>
          {mine.licence ? <Note icon="card" title={t("sm.roles.plan", { plan: mine.licence.plan_name, day: date(`${mine.licence.ends_on}T12:00:00`, { dateStyle: "long" }) })} act={<Btn small href="/home/help?kind=plan">{t("sm.roles.ask")}</Btn>}>{mine.licence.seats ? t("sm.roles.places", { n: mine.students, of: mine.licence.seats }) : t("sm.students_n", { n: mine.students })}</Note> : <Note kind="warn" title={t("sm.roles.no_plan")} />}
          {mine.licence && <Lines>
            <Fold icon="sliders" label={t("sm.roles.in_plan")} value={t("sm.roles.in_plan_n", { n: inPlan.filter((s) => s.on).length, of: inPlan.length })}>{inPlan.map((s) => <Line key={s.key} name={t(`licences.switch.${s.key}`)} right={<Say kind={s.on ? "good" : "off"}>{t(s.on ? "sm.roles.yes" : "sm.roles.no")}</Say>} />)}</Fold>
            <Line icon="file" name={t("sm.roles.bills")} href="/licences/mine" />
          </Lines>}
        </>
      )}
    </Sheet>
  );
}
