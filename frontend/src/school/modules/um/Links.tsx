import { useEffect, useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Btn, Fold, Line, Lines, Many, None, Note, Page, Quiet, Say, Sheet, type IcName } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong, tell } from "../../kit/ui";
import { Doors } from "../safety/offers";
import { useDo } from "./bits";

interface School { id: string; name: string; interface: string; keys_active: number }
interface Wish { kind: string; school_id: string; school: string; at: string }
interface Key { id: string; name: string; scopes: string[]; last_used_at: string | null; state: "active" | "ended" | "revoked"; practice: boolean; school: string; school_id: string }
/** How far each link is. works: the schools use it. account: built and tried with a practice program only; the real one needs an account or values that only the school or the owner has. */
const LINKS: { key: string; icon: IcName; state: "works" | "account"; entry?: boolean }[] = [
  { key: "excel", icon: "file", state: "works" }, { key: "program", icon: "school", state: "works" }, { key: "google", icon: "users", state: "account", entry: true }, { key: "teams", icon: "chat", state: "account", entry: true },
  { key: "books", icon: "book", state: "works" }, { key: "signin", icon: "key", state: "account", entry: true }, { key: "moodle", icon: "list", state: "account" }, { key: "lti", icon: "plug", state: "account" },
];

/** Canvas "UmLinks": the other programs of a school, what works today and which school asked for which. */
export function Links() {
  const { t } = useTexts(), schools = useCall<School[]>("/links/schools"), wishes = useCall<Wish[]>("/links/wishes"), [open, setOpen] = useState("");
  const error = [schools, wishes].find((x) => x.error && !x.data);
  if (error) return <Wrong error={error.error} again={error.again} />;
  if (!schools.data || !wishes.data) return <Busy />;
  const one = LINKS.find((l) => l.key === open), close = () => setOpen("");
  return (
    <Page title={t("kit.tab.um.links")} act={<Btn icon="key" onClick={() => setOpen("keys")}>{t("um.links.programmers")}</Btn>}>
      <Doors n={4} label={t("kit.tab.um.links")} doors={LINKS.map(({ key, icon, state }) => ({
        key, icon, name: t(`um.links.l.${key}`), open: () => setOpen(key),
        foot: <Say kind={state === "works" ? "good" : "off"} icon={state === "account" ? "lock" : undefined}>{t(`um.links.s.${state}`)}</Say>,
      }))} />
      {one && (one.state === "works" ? <Works link={one.key} keys={() => setOpen("keys")} onClose={close} /> : <Wanted link={one.key} entry={!!one.entry} schools={schools.data} wishes={wishes.data.filter((w) => w.kind === one.key)} again={wishes.again} onClose={close} />)}
      {open === "keys" && <Keys schools={schools.data} again={schools.again} onClose={close} />}
    </Page>
  );
}

const Numbered = ({ link }: { link: string }) => {
  const { t } = useTexts();
  return <ol className="um-care-steps">{[1, 2, 3, 4].map((n) => <li key={n}><span aria-hidden="true">{n}</span>{t(`um.links.step.${link}.${n}`)}</li>)}</ol>;
};
const Taken = ({ link }: { link: string }) => {
  const { t } = useTexts();
  return <Fold icon="sync" label={t("um.links.taken")} value={t("um.links.needed")}><Quiet>{t(`um.links.takes.${link}`)}</Quiet><Quiet>{t("um.links.never")}</Quiet></Fold>;
};

function Works({ link, keys, onClose }: { link: string; keys: () => void; onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Sheet title={t(`um.links.l.${link}`)} sub={t(`um.links.sub.${link}`)} onClose={onClose} foot={<>{link === "program" && <Btn icon="key" onClick={keys}>{t("um.links.programmers")}</Btn>}<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      <Note kind="good" title={t("um.links.s.works")}>{t(`um.links.where.${link}`)}</Note>
      <Numbered link={link} />
      <Lines><Taken link={link} /></Lines>
    </Sheet>
  );
}

/** Canvas "UmLinksGoogle". No mail goes out from here, so a school is put on the list, and the steps can be printed for a talk with it. */
function Wanted({ link, entry, schools, wishes, again, onClose }: { link: string; entry: boolean; schools: School[]; wishes: Wish[]; again: () => void; onClose: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [school, setSchool] = useState("");
  const open = schools.filter((s) => !wishes.some((w) => w.school_id === s.id)), name = schools.find((s) => s.id === school)?.name ?? "";
  const put = () => run(() => call("PUT", `/links/wishes/${link}?school=${school}`), t("um.links.on_list", { name })).then((ok) => ok && (again(), setSchool("")));
  const off = (w: Wish) => run(() => call("DELETE", `/links/wishes/${link}?school=${w.school_id}`), t("um.links.off_list", { name: w.school })).then((ok) => ok && again());
  return (
    <Sheet title={t(`um.links.l.${link}`)} sub={t(`um.links.sub.${link}`)} onClose={onClose} foot={<><Btn onClick={onClose}>{t("kit.close")}</Btn><Btn kind="primary" icon="plus" busy={busy} disabled={!school} onClick={put}>{t("um.links.put")}</Btn></>}>
      <Wrong error={no} />
      <Note kind="wait" title={t("um.links.account")} act={entry ? <Btn small href="/links/clients">{t("um.links.entry")}</Btn> : undefined}>{t("um.links.account_why")}</Note>
      <Numbered link={link} />
      <Lines>
        <Fold icon="school" label={t("um.links.asked")} value={wishes.map((w) => w.school).join(comma()) || t("um.links.nobody")}>
          {wishes.length > 0 && <Lines>{wishes.map((w) => <Line key={w.school_id} name={w.school} right={<Btn small busy={busy} onClick={() => off(w)}>{t("um.links.off")}</Btn>} />)}</Lines>}
        </Fold>
        <Taken link={link} />
      </Lines>
      <Select label={t("um.links.school")} value={school} onChange={(e) => setSchool(e.target.value)} options={[{ value: "", label: t("um.links.choose") }, ...open.map((s) => ({ value: s.id, label: s.name }))]} />
    </Sheet>
  );
}

const MAY = ["classes.read", "students.read", "teachers.read", "oneroster.read"] as const;
/** Canvas "UmKeys": the keys of all schools. A key is shown whole once, when it is made, and never again: the service keeps only its hash. */
function Keys({ schools, again, onClose }: { schools: School[]; again: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), [keys, setKeys] = useState<Key[]>(), [error, setError] = useState<Refused>(), [turn, setTurn] = useState(0), [step, setStep] = useState<"" | "new" | Key>(""), { busy, no, run } = useDo();
  const ids = schools.filter((s) => s.interface === "on").map((s) => s.id).join(",");
  useEffect(() => {
    let here = true;
    const of = schools.filter((s) => ids.split(",").includes(s.id));
    Promise.all(of.map((s) => call<Key[]>("GET", `/links/keys?school=${s.id}`).then((rows) => rows.filter((k) => k.state === "active").map((k) => ({ ...k, school: s.name, school_id: s.id }))))).then((all) => here && (setError(undefined), setKeys(all.flat())), (e: Refused) => here && setError(e));
    return () => void (here = false);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `ids` stands for the schools
  }, [ids, turn]);
  const reload = () => (setTurn((n) => n + 1), again(), setStep(""));
  if (step === "new") return <NewKey schools={schools.filter((s) => s.interface === "on")} onClose={() => setStep("")} done={reload} />;
  if (step)
    return (
      <Sheet title={t("um.links.take_ask")} sub={`${step.name}${comma()}${step.school}`} onClose={() => setStep("")} busy={busy}
        foot={<><Btn onClick={() => setStep("")}>{t("um.links.keep")}</Btn><Btn kind="danger" busy={busy} onClick={() => run(() => call("POST", `/links/keys/${step.id}/revoke?school=${step.school_id}`), t("um.links.taken_back")).then((ok) => ok && reload())}>{t("um.links.take_yes")}</Btn></>}>
        <Wrong error={no} />
        <Quiet>{t("um.links.take_what")}</Quiet>
      </Sheet>
    );
  const reads = (k: Key) => t("um.links.reads", { what: k.scopes.map((s) => t(`um.links.may.${s}`)).join(comma()) });
  return (
    <Sheet width={600} title={t("um.links.programmers")} sub={t("um.links.keys_sub")} onClose={onClose} foot={<><Btn onClick={onClose}>{t("kit.close")}</Btn><Btn kind="primary" icon="plus" onClick={() => setStep("new")}>{t("um.links.make")}</Btn></>}>
      <Wrong error={error} again={() => setTurn((n) => n + 1)} />
      {!keys && !error && <Busy />}
      {keys && !keys.length && <None icon="key" title={t("um.links.no_keys")} />}
      {keys && keys.length > 0 && <Lines label={t("um.links.keys")}>{keys.map((k) => <Line key={k.id} icon="key" name={k.name} sub={[k.school, reads(k), k.last_used_at ? date(k.last_used_at, { day: "numeric", month: "short" }) : t("um.links.unused")].join(" · ")} right={<Btn small label={`${t("um.links.take")}: ${k.name}`} onClick={() => setStep(k)}>{t("um.links.take")}</Btn>} />)}</Lines>}
      <Lines>
        <Fold icon="file" label={t("um.links.docs")} value={<bdi dir="ltr">/links/v1</bdi>}><Quiet>{t("um.links.docs_what")}</Quiet><div><Btn small href="/links/docs">{t("um.links.docs_open")}</Btn></div></Fold>
      </Lines>
    </Sheet>
  );
}

function NewKey({ schools, onClose, done }: { schools: School[]; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [name, setName] = useState(""), [school, setSchool] = useState(""), [may, setMay] = useState<(typeof MAY)[number][]>([]), [made, setMade] = useState("");
  const make = () => run(async () => setMade((await call<{ key: string }>("POST", `/links/keys?school=${school}`, { name: name.trim(), scopes: may })).key));
  if (made)
    return (
      <Sheet title={t("um.links.made")} sub={`${name.trim()}${comma()}${schools.find((s) => s.id === school)?.name}`} onClose={done} foot={<Btn kind="primary" icon="check" onClick={done}>{t("um.links.done")}</Btn>}>
        <Note kind="warn" title={t("um.links.copy_now")}>{t("um.links.only_once")}</Note>
        <div className="um-care-key"><code dir="ltr">{made}</code><Btn kind="soft" small icon="clip" onClick={() => navigator.clipboard.writeText(made).then(() => tell(t("um.links.copied")))}>{t("um.links.copy")}</Btn></div>
      </Sheet>
    );
  return (
    <Sheet title={t("um.links.make")} sub={t("um.links.one_school")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.back")}</Btn><Btn kind="primary" icon="key" busy={busy} disabled={!name.trim() || !school || !may.length} onClick={make}>{t("um.links.make_yes")}</Btn></>}>
      <Wrong error={no} fields={{ name: t("um.links.what_for") }} />
      <TextInput label={t("um.links.what_for")} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} dir="auto" />
      <Select label={t("um.links.school")} hint={t("um.links.only_licence")} value={school} onChange={(e) => setSchool(e.target.value)} options={[{ value: "", label: t("um.links.choose") }, ...schools.map((s) => ({ value: s.id, label: s.name }))]} />
      <b className="sf-big">{t("um.links.may_read")}</b>
      <Many label={t("um.links.may_read")} value={may} set={setMay} options={MAY.map((m) => ({ value: m, label: t(`um.links.may.${m}`) }))} />
      <Quiet>{t("um.links.ninety")}</Quiet>
    </Sheet>
  );
}
