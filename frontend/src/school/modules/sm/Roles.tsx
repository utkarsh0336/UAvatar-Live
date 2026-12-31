import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { MENU, type Mod } from "../../kit/menu";
import type { Me } from "../../kit/pages";
import { Badge, Btn, Face, Find, Fold, Line, Lines, Note, OneFold, Page, Quiet, Say, Sheet, Tag, type IcName } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { Doors } from "../safety/offers";
import { useDo } from "./office";

interface Staff {
  id: string; uid: string; given_name: string; family_name: string; shown_name: string; language: string; email: string; left_on: string | null;
  roles: string[]; position: string; job_title: string | null; phone: string | null; started_on: string | null; teaching: number; in_charge_of: string[];
}
interface School { name: string; language: string; time_zone: string }
interface Mine { licence: { plan_name: string; ends_on: string; seats: number | null } | null; students: number }
type Kind = "principal" | "office" | "teacher" | "student";
/** What a role sees and may do. Fixed in the service (each call names its roles); here it is only said in words. */
const ROLES: Record<Kind, { icon: IcName; mod: Mod; may: [string, boolean][] }> = {
  principal: { icon: "key", mod: "sm", may: [["answers", true], ["marks", false], ["documents", true], ["roles", true]] },
  office: { icon: "idcard", mod: "sm", may: [["answers", true], ["marks", false], ["documents", true], ["roles", true]] },
  teacher: { icon: "teacher", mod: "te", may: [["answers_own", true], ["marks", true], ["documents", false], ["roles", false]] },
  student: { icon: "users", mod: "st", may: [] },
};
const isAdmin = (s: Staff) => s.roles.includes("school_admin");
const inRole = (staff: Staff[], role: Kind) => staff.filter((s) => (role === "teacher" ? s.roles.includes("teacher") : isAdmin(s) && (s.position === "principal") === (role === "principal")));

/** Canvas "SmRoles": who may do what, how people sign in, and the account of the school. */
export function Roles({ me }: { me: Me }) {
  const { t } = useTexts(), staff = useCall<Staff[]>("/masters/people/staff"), mine = useCall<Mine>("/licences/mine"), [open, setOpen] = useState("");
  const error = [staff, mine].find((x) => x.error && !x.data);
  if (error) return <Wrong error={error.error} again={error.again} />;
  if (!staff.data || !mine.data) return <Busy />;
  const here = staff.data.filter((s) => !s.left_on), names = (role: Kind) => { const p = inRole(here, role); return p.length > 2 ? t("sm.roles.people", { n: p.length }) : p.map((s) => s.shown_name).join(", ") || t("sm.roles.nobody"); };
  const close = () => setOpen(""), role = open in ROLES ? (open as Kind) : undefined;
  return (
    <Page title={t("kit.tab.sm.roles")}>
      <Doors n={4} label={t("kit.tab.sm.roles")} doors={[
        { key: "principal", icon: "key", name: t("sm.roles.r.principal"), sub: names("principal"), open: () => setOpen("principal") },
        { key: "office", icon: "idcard", name: t("sm.roles.r.office"), sub: names("office"), open: () => setOpen("office") },
        { key: "guard", icon: "shield", kind: "off", name: t("sm.roles.r.guard"), sub: t("sm.care.not_yet"), open: () => setOpen("guard") },
        { key: "teacher", icon: "teacher", name: t("sm.roles.r.teacher"), sub: names("teacher"), open: () => setOpen("teacher") },
        { key: "student", icon: "users", name: t("sm.roles.r.student"), sub: t("sm.roles.people", { n: mine.data.students }), open: () => setOpen("student") },
        { key: "sign", icon: "lock", name: t("sm.roles.sign"), sub: t("sm.roles.sign_sub"), open: () => setOpen("sign") },
        { key: "school", icon: "school", name: t("sm.roles.school"), sub: t("sm.roles.school_sub"), open: () => setOpen("school") },
        { key: "new", icon: "plus", kind: "off", dash: true, name: t("sm.roles.new"), sub: t("sm.care.not_yet"), open: () => setOpen("new") },
      ]} />
      {role && <Role role={role} staff={here} me={me} students={mine.data.students} again={staff.again} onClose={close} />}
      {(open === "guard" || open === "new") && (
        <Sheet title={t(open === "new" ? "sm.roles.new" : "sm.roles.r.guard")} onClose={close} foot={<Btn kind="primary" onClick={close}>{t("kit.close")}</Btn>}>
          <Note kind="off" icon="info" title={t("sm.roles.not_there")}>{t(open === "new" ? "sm.roles.new_why" : "sm.roles.guard_why")}</Note>
        </Sheet>
      )}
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

/** Canvas "SmRolesSign". The rules are the same for every school, so they are shown and not switched. */
function SignIn({ onClose }: { onClose: () => void }) {
  const { t } = useTexts(), ways = useCall<{ shortest: number; idle_hours: number; longest_hours: number }>("/people/ways"), people = useCall<{ id: string; name: string; factor_on: boolean; factor_needed: boolean }[]>("/people/accounts");
  const error = ways.error ?? people.error, without = people.data?.filter((p) => p.factor_needed && !p.factor_on) ?? [];
  return (
    <Sheet title={t("sm.roles.sign")} sub={t("sm.roles.sign_all")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Wrong error={error} again={() => (ways.again(), people.again())} />
      {!error && (!ways.data || !people.data) && <Busy />}
      {ways.data && people.data && (
        <OneFold>
          <Lines label={t("sm.roles.sign")}>
            <Fold icon="lock" label={t("sm.roles.shortest")} value={t("sm.roles.letters", { n: ways.data.shortest })}><Quiet>{t("sm.roles.shortest_why")}</Quiet></Fold>
            <Line icon="shield" name={t("sm.roles.two")} sub={t("sm.roles.two_who")} right={<Say kind="good">{t("sm.roles.always")}</Say>} />
            <Fold icon="clock" label={t("sm.roles.out")} value={t("sm.roles.hours", { n: ways.data.idle_hours })}><Quiet>{t("sm.roles.longest", { n: ways.data.longest_hours })}</Quiet></Fold>
            {without.length > 0 ? (
              <Fold icon="alert" label={t("sm.roles.without")} value={t("sm.roles.people", { n: without.length })}><Quiet>{without.slice(0, 8).map((p) => p.name).join(", ")}{without.length > 8 && ` ${t("sm.privacy.more_found", { n: without.length - 8 })}`}</Quiet><Quiet>{t("sm.roles.without_what")}</Quiet></Fold>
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
  const now = school.data && { ...school.data, ...draft }, names = new Intl.DisplayNames([language], { type: "language" });
  const save = () => run(() => call("PATCH", "/masters/school", { name: now!.name, language: now!.language, time_zone: now!.time_zone })).then((ok) => ok && (tell(t("sm.care.saved")), onClose()));
  return (
    <Sheet title={t("sm.roles.school")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!now?.name.trim() || !Object.keys(draft).length} onClick={save}>{t("sm.care.save")}</Btn></>}>
      <Wrong error={school.error ?? zones.error ?? wrong} />
      {!now && !school.error && <Busy />}
      {now && (
        <>
          <TextInput label={t("sm.roles.name")} value={now.name} maxLength={120} onChange={(e) => setDraft({ ...draft, name: e.target.value })} dir="auto" />
          <div className="sm-care-pair">
            <Select label={t("sm.roles.language")} value={now.language} onChange={(e) => setDraft({ ...draft, language: e.target.value })} options={["en", "he", "ar"].map((l) => ({ value: l, label: names.of(l) ?? l }))} />
            <Select label={t("sm.roles.time")} value={now.time_zone} onChange={(e) => setDraft({ ...draft, time_zone: e.target.value })} options={(zones.data ?? [now.time_zone]).map((z) => ({ value: z, label: z.replace(/_/g, " ") }))} />
          </div>
          {mine.licence ? <Note icon="card" title={t("sm.roles.plan", { plan: mine.licence.plan_name, day: date(`${mine.licence.ends_on}T12:00:00`, { dateStyle: "long" }) })} act={<Btn small href="/licences/mine">{t("sm.roles.more")}</Btn>}>{mine.licence.seats ? t("sm.roles.places", { n: mine.students, of: mine.licence.seats }) : t("sm.students_n", { n: mine.students })}</Note> : <Note kind="warn" title={t("sm.roles.no_plan")} />}
        </>
      )}
    </Sheet>
  );
}
