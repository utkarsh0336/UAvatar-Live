import { useState, type FormEvent } from "react";
import { call, useCall } from "../../kit/api";
import { go } from "../../kit/router";
import { Ask, Badge, Btn, Cards, Chips, Fold, Line, Lines, Link, Many, None, Note, OneFold, Page, Quiet, Say, Sheet, Steps, type Kind } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong } from "../../kit/ui";
import { tell } from "../../kit/ui-more";
import { daysTo, endOf, invite, Invitation, LAW, Thing, useDo, useNames, type Card, type Licence, type Overview, type Plan, type School } from "./bits";

type Win = "one" | "edit" | "stop" | "access" | "end" | "delete" | "add";
interface Asked { id: string; what: string[]; hours: number; asked_at: string; answer: boolean | null }
const FEW = 5; // places left: then the card says so
/** Where a school can be, with the time zone it begins with. Another zone is chosen when the school is edited. */
const PLACES: Record<string, string> = { IL: "Asia/Jerusalem", NO: "Europe/Oslo", IN: "Asia/Kolkata", DE: "Europe/Berlin", AE: "Asia/Dubai", JO: "Asia/Amman", SE: "Europe/Stockholm", DK: "Europe/Copenhagen", CH: "Europe/Zurich", AT: "Europe/Vienna" };
const zones = () => Intl.supportedValuesOf("timeZone").filter((z) => z.includes("/"));

/** Canvas "UmSchools": every school as a card, and one school with what can be done about it. */
export function Schools({ params }: { params: Record<string, string> }) {
  const { t, date } = useTexts(), { data, error, again } = useCall<School[]>("/um/schools"), money = useCall<Overview>("/licences/overview");
  const [win, setWin] = useState<Win>("one"), [card, setCard] = useState<Card>();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const licence = (id: string) => money.data?.schools.find((s) => s.id === id)?.licence ?? undefined, one = data.find((s) => s.id === params.id);
  const day = (d: string) => date(`${d}T12:00:00`, { day: "numeric", month: "long" }), close = () => (setWin("one"), go("/um/schools")), fresh = () => (again(), money.again());
  const state = (s: School): [Kind, string] => {
    const l = licence(s.id), left = l ? l.seats - s.students : 0;
    if (s.state === "stopped") return ["off", t("um.s.stopped")];
    if (s.state === "stopping") return ["wait", t("um.s.stopping")];
    if (s.unused) return ["wait", t("um.s.begins")];
    if (!money.data) return ["off", "…"];
    if (!l || l.state === "none") return ["warn", t("um.s.no_licence")];
    if (l.state === "ended") return ["bad", t("um.s.ended")];
    if (l.state === "ending") return ["warn", t("um.s.ends", { day: day(endOf(l)) })];
    return left <= FEW ? ["warn", t("um.s.left", { n: Math.max(0, left) })] : ["good", t("um.s.good")];
  };
  return (
    <Page title={t("um.schools")} act={<Btn kind="primary" icon="plus" onClick={() => setWin("add")}>{t("um.s.add")}</Btn>}>
      {data.length ? (
        <Cards n={3} least={210} grow={data.length > 3}>
          {data.map((s) => {
            const [kind, said] = state(s);
            return <Thing key={s.id} icon="school" kind={kind === "off" || kind === "wait" ? "off" : "acc"} name={s.name} sub={s.city || <Country code={s.country} />} foot={<Say kind={kind}>{said}</Say>} onClick={() => (setWin("one"), go(`/um/schools/${s.id}`))} />;
          })}
        </Cards>
      ) : <None icon="school" title={t("um.s.none")} act={<Btn kind="primary" icon="plus" onClick={() => setWin("add")}>{t("um.s.add")}</Btn>} />}
      {one && win === "one" && <One school={one} licence={licence(one.id)} set={setWin} card={setCard} changed={fresh} onClose={close} />}
      {one && win === "edit" && <Edit school={one} set={setWin} changed={fresh} onClose={() => setWin("one")} />}
      {one && win === "stop" && <Stop school={one} changed={fresh} onClose={() => setWin("one")} />}
      {one && win === "access" && <Access school={one} onClose={() => setWin("one")} />}
      {one && win === "end" && <End school={one} licence={licence(one.id)} set={setWin} changed={fresh} onClose={() => setWin("one")} />}
      {one && win === "delete" && <Delete school={one} changed={fresh} onClose={() => setWin("end")} gone={close} />}
      {win === "add" && <Add onClose={() => setWin("one")} done={(c) => (setWin("one"), setCard(c), fresh())} />}
      {card && <Invitation card={card} onClose={() => (setCard(undefined), again())} />}
    </Page>
  );
}
function Country({ code }: { code: string }) {
  return <>{useNames().country(code)}</>;
}

function One({ school: s, licence: l, set, card, changed, onClose }: { school: School; licence?: Licence; set: (w: Win) => void; card: (c: Card) => void; changed: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), { country } = useNames(), { busy, no, run } = useDo(), where = [s.city, country(s.country)].filter(Boolean).join(comma()), open = s.admins.find((a) => a.until);
  const on = () => void run(() => call("POST", `/um/schools/${s.id}/go-on`), t("um.s.goes_on", { school: s.name })).then((ok) => ok && changed());
  return (
    <Sheet title={s.name} sub={where} lead={<Badge icon="school" size={52} />} onClose={onClose} busy={busy}
      foot={s.state === "open" ? <><Btn kind="warn" onClick={() => set("stop")}>{t("um.s.stop")}</Btn><Btn kind="primary" icon="pen" onClick={() => set("edit")}>{t("um.s.edit")}</Btn></>
        : <><Btn icon="pen" onClick={() => set("edit")}>{t("um.s.edit")}</Btn><Btn kind="primary" icon="play" busy={busy} onClick={on}>{t("um.s.go_on")}</Btn></>}>
      {no && <Wrong error={no} />}
      {s.state === "stopped" && <Note kind="warn" icon="pause" title={t("um.s.stopped")}>{t("um.s.stopped_sub")}</Note>}
      {s.state === "stopping" && <Note kind="info" icon="clock" title={t("um.s.stops_at", { at: date(s.stops_at!, { hour: "2-digit", minute: "2-digit" }) })} />}
      {open && <Note kind="info" icon="key" title={t("um.s.invited", { name: open.name })} act={<Btn kind="soft" small busy={busy} onClick={() => void run(async () => (card(await invite(s.id, open.id)), onClose()))}>{t("um.act.again")}</Btn>} />}
      <OneFold>
        <Lines>
          <Fold icon="users" label={t("um.s.people")} value={`${t("um.s.students", { n: s.students })}${comma()}${t("um.s.teachers", { n: s.teachers })}`}>
            {s.admins.map((a) => <Line key={a.id} icon="key" name={a.name} sub={t("um.s.admin")} right={a.login.includes("@") ? <Btn kind="soft" small icon="pen" href={`mailto:${a.login}`}>{t("um.s.write")}</Btn> : undefined} />)}
            <Link href="/people/schools">{t("um.s.signin")}</Link>
          </Fold>
          <Fold icon="card" label={t("um.s.plan")} value={l && l.state !== "none" ? t("um.s.plan_until", { plan: l.plan_name, day: date(`${endOf(l)}T12:00:00`, { day: "numeric", month: "long", year: "numeric" }) }) : t("um.s.no_licence")}>
            {l && l.state !== "none" && <Quiet>{t("um.s.used", { n: s.students, of: l.seats })}</Quiet>}
            <Btn kind="soft" small href={`/um/plans/${s.id}`}>{t("um.s.licence")}</Btn>
          </Fold>
          <Fold icon="room" label={t("um.s.rooms")} value={s.rooms ? t("um.s.rooms_here", { n: s.rooms_here, of: s.rooms }) : t("um.s.rooms_none")}>{s.rooms > 0 && <Quiet>{t("um.s.rooms_sub")}</Quiet>}</Fold>
          <Fold icon="lock" label={t("um.s.data")} value={t("um.s.data_apart")}>
            <Quiet>{t("um.s.data_sub")}</Quiet>
            <span className="um-two"><Btn kind="soft" small onClick={() => set("access")}>{t("um.s.ask")}</Btn><Btn small onClick={() => set("end")}>{t("um.s.end")}</Btn></span>
          </Fold>
        </Lines>
      </OneFold>
    </Sheet>
  );
}

function Edit({ school: s, set, changed, onClose }: { school: School; set: (w: Win) => void; changed: () => void; onClose: () => void }) {
  const { t } = useTexts(), { tongue } = useNames(), { busy, no, run } = useDo();
  const [name, setName] = useState(s.name), [city, setCity] = useState(s.city), [zone, setZone] = useState(s.time_zone), [languages, setLanguages] = useState(s.languages);
  const save = (e: FormEvent) => (e.preventDefault(), void run(() => call("PATCH", `/um/schools/${s.id}`, { name, city, time_zone: zone, languages }), t("um.saved")).then((ok) => ok && (changed(), set("one"))));
  return (
    <Sheet title={t("um.s.edit_title", { school: s.name })} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" type="submit" form="um-edit" busy={busy} disabled={!languages.length}>{t("um.save")}</Btn></>}>
      {no && <Wrong error={no} />}
      <form id="um-edit" className="um-form" onSubmit={save}>
        <TextInput label={t("um.f.name")} value={name} maxLength={80} data-first onChange={(e) => setName(e.target.value)} />
        <div className="um-pair">
          <TextInput label={t("um.f.city")} optional value={city} maxLength={80} onChange={(e) => setCity(e.target.value)} />
          <Select label={t("um.f.zone")} value={zone} onChange={(e) => setZone(e.target.value)} options={[...new Set([zone, ...zones()])].map((z) => ({ value: z, label: z.split("/").slice(1).join(comma()).replaceAll("_", " ") }))} />
        </div>
        <Taught value={languages} set={setLanguages} tongue={tongue} />
      </form>
    </Sheet>
  );
}
const Taught = ({ value, set, tongue }: { value: string[]; set: (v: string[]) => void; tongue: (code: string) => string }) => {
  const { t } = useTexts();
  return <div className="um-ask"><b>{t("um.f.languages")}</b><Many label={t("um.f.languages")} value={value} set={set} options={LAW.map((code) => ({ value: code, label: tongue(code) }))} /></div>;
};

function Stop({ school: s, changed, onClose }: { school: School; changed: () => void; onClose: () => void }) {
  const { t } = useTexts(), [when, setWhen] = useState<"after" | "now">("after"), { busy, no, run } = useDo();
  const stop = () => void run(() => call("POST", `/um/schools/${s.id}/stop`, { when }), t(`um.stop.done_${when}`, { school: s.name })).then((ok) => ok && (changed(), onClose()));
  return (
    <Sheet title={t("um.stop.title", { school: s.name })} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose} data-first>{t("um.stop.keep")}</Btn><Btn kind="danger" busy={busy} onClick={stop}>{t("um.s.stop")}</Btn></>}>
      {no && <Wrong error={no} />}
      <Quiet>{s.students ? t("um.stop.sub", { n: s.students }) : t("um.stop.nobody")}</Quiet>
      <div className="um-ask"><b>{t("um.stop.when")}</b><Chips label={t("um.stop.when")} value={when} set={setWhen} options={[{ value: "after", label: t("um.stop.after") }, { value: "now", label: t("um.stop.now") }]} /></div>
    </Sheet>
  );
}

function Access({ school: s, onClose }: { school: School; onClose: () => void }) {
  const { t, date } = useTexts(), asks = useCall<Asked[]>(`/um/schools/${s.id}/asks`), { busy, no, run } = useDo();
  const [what, setWhat] = useState<string[]>([]), [why, setWhy] = useState(""), [hours, setHours] = useState<"1" | "24">("1"), open = asks.data?.find((a) => a.answer === null), last = asks.data?.[0];
  const ask = (e: FormEvent) => (e.preventDefault(), void run(() => call("POST", `/um/schools/${s.id}/asks`, { what, why, hours: Number(hours) }), t("um.ask.sent")).then((ok) => ok && asks.again()));
  const names = (a: Asked) => a.what.map((w) => t(`um.ask.${w}`)).join(comma());
  return (
    <Sheet title={t("um.ask.title", { school: s.name })} onClose={onClose} busy={busy}
      foot={open ? <><Btn busy={busy} onClick={() => void run(() => call("DELETE", `/um/asks/${open.id}`), t("um.ask.back")).then((ok) => ok && asks.again())}>{t("um.ask.take_back")}</Btn><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>
        : <><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" type="submit" form="um-ask" busy={busy} disabled={!what.length}>{t("um.ask.send")}</Btn></>}>
      {(no ?? asks.error) && <Wrong error={no ?? asks.error} />}
      {open ? <Note kind="info" icon="clock" title={t("um.ask.waits")}>{names(open)}, {t("um.ask.since", { day: date(open.asked_at, { day: "numeric", month: "long" }) })}</Note> : (
        <form id="um-ask" className="um-form" onSubmit={ask}>
          {last && <Say kind={last.answer ? "good" : "off"}>{t(last.answer ? "um.ask.yes" : "um.ask.no")}</Say>}
          <div className="um-ask"><b>{t("um.ask.what")}</b><Many label={t("um.ask.what")} value={what} set={setWhat} options={["marks", "lesson", "names"].map((w) => ({ value: w, label: t(`um.ask.${w}`) }))} /></div>
          <TextInput label={t("um.ask.why")} value={why} maxLength={200} onChange={(e) => setWhy(e.target.value)} />
          <div className="um-ask"><b>{t("um.ask.long")}</b><Chips label={t("um.ask.long")} value={hours} set={setHours} options={[{ value: "1", label: t("um.ask.hour") }, { value: "24", label: t("um.ask.day") }]} /></div>
        </form>
      )}
      {last?.answer ? <Line lead={<Badge icon="eye" />} name={t("um.ask.look")} sub={t("um.ask.look_sub")} href="/um/audit" /> : <Note icon="lock" title={t("um.ask.rule")}>{t("um.ask.later")}</Note>}
    </Sheet>
  );
}

/** The end of a contract. A school that was used is deleted only with two yeses: the School Admin begins it on "Privacy & Consent", UAvatar says the second one on "Security & Audit" (module 14, leaving.py). */
function End({ school: s, licence: l, set, changed, onClose }: { school: School; licence?: Licence; set: (w: Win) => void; changed: () => void; onClose: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [sure, setSure] = useState(false), runs = l?.state === "active" || l?.state === "ending";
  return (
    <Sheet title={t("um.end.title", { school: s.name })} sub={t("um.end.sub")} onClose={onClose} busy={busy} foot={<Btn kind="primary" onClick={onClose}>{t("um.back")}</Btn>}>
      {no && <Wrong error={no} />}
      <Lines>
        <Line lead={<Badge icon="download" />} name={t("um.end.back")} sub={t("um.end.back_sub")} />
        <Line lead={<Badge icon="card" />} name={t("um.end.licence")} sub={runs ? t("um.end.licence_sub") : t("um.end.licence_over")} right={runs && daysTo(endOf(l!)) > 0 ? <Btn small kind="warn" busy={busy} onClick={() => setSure(true)}>{t("um.end.today")}</Btn> : <Say>{t(runs ? "um.end.tonight" : "um.done")}</Say>} />
        <Line lead={<Badge icon="bin" kind="bad" />} name={t("um.end.delete")} sub={s.unused ? t("um.end.unused") : t("um.end.not_yet")} right={s.unused ? <Btn small kind="warn" onClick={() => set("delete")}>{t("um.end.delete_go")}</Btn> : <Btn small href="/um/audit">{t("um.end.second")}</Btn>} />
      </Lines>
      <Ask open={sure} title={t("um.end.sure", { school: s.name })} yes={t("um.end.today")} onClose={() => setSure(false)}
        onYes={() => (setSure(false), void run(() => call("PATCH", `/licences/licences/${l!.id}`, { end_today: true }), t("um.saved")).then((ok) => ok && changed()))}>{t("um.end.sure_sub")}</Ask>
    </Sheet>
  );
}

function Delete({ school: s, changed, onClose, gone }: { school: School; changed: () => void; onClose: () => void; gone: () => void }) {
  const { t } = useTexts(), [typed, setTyped] = useState(""), { busy, no, run } = useDo(), same = typed.trim().toLowerCase() === s.name.toLowerCase();
  return (
    <Sheet title={t("um.del.title", { school: s.name })} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose} data-first>{t("um.del.keep")}</Btn><Btn kind="danger" busy={busy} disabled={!same} onClick={() => void run(() => call("DELETE", `/um/schools/${s.id}`), t("um.del.done", { school: s.name })).then((ok) => ok && (gone(), changed()))}>{t("um.end.delete_go")}</Btn></>}>
      {no && <Wrong error={no} />}
      <Quiet>{t("um.del.sub")}</Quiet>
      <TextInput label={t("um.del.type", { school: s.name })} value={typed} autoComplete="off" onChange={(e) => setTyped(e.target.value)} />
    </Sheet>
  );
}

function Add({ onClose, done }: { onClose: () => void; done: (card: Card) => void }) {
  const { t, date } = useTexts(), { country, tongue } = useNames(), plans = useCall<Plan[]>("/licences/plans"), { busy, no, run, clear } = useDo();
  const [at, setAt] = useState(0), [f, setF] = useState({ name: "", city: "", country: "", admin: "", email: "" }), [languages, setLanguages] = useState<string[]>([]), [plan, setPlan] = useState<string>(), [seats, setSeats] = useState("");
  const field = (k: keyof typeof f) => ({ value: f[k], onChange: (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value }) });
  const today = new Date(), ends = new Date(today.getFullYear() + 1, today.getMonth(), today.getDate()), iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const finish = async () => {
    let made: { id: string; admin: string } | undefined;
    const ok = await run(async () => void (made = await call("POST", "/um/schools", { name: f.name, city: f.city, country: f.country, time_zone: PLACES[f.country], languages, admin: f.admin, email: f.email })));
    if (!ok || !made) return;
    // the school is there now: a licence that fails is said, and can be given under "Subscriptions & Licensing"
    if (plan) await call("POST", "/licences/licences", { school_id: made.id, plan_id: plan, starts_on: iso(today), ends_on: iso(ends), seats: Number(seats) }).catch(() => tell(t("um.add.no_licence"), "bad"));
    await run(async () => done(await invite(made!.id, made!.admin)));
  };
  const next = (e: FormEvent) => (e.preventDefault(), clear(), at < 2 ? setAt(at + 1) : void finish()), ready = at === 0 ? f.country && languages.length : at === 1 ? !plan || Number(seats) > 0 : true;
  return (
    <Sheet title={t("um.s.add")} width={620} onClose={onClose} busy={busy}
      foot={<><Btn onClick={() => (at ? setAt(at - 1) : onClose())}>{t(at ? "um.back" : "kit.cancel")}</Btn><Btn kind="primary" type="submit" form="um-add" busy={busy} disabled={!ready}>{t(at < 2 ? "um.next" : "um.add.send")}</Btn></>}>
      <Steps label={t("um.s.add")} at={at} steps={[t("um.add.school"), t("um.add.plan"), t("um.add.person")]} />
      {no && <Wrong error={no} />}
      <form id="um-add" className="um-form" onSubmit={next}>
        {at === 0 && <>
          <TextInput label={t("um.f.name")} maxLength={80} data-first {...field("name")} />
          <div className="um-pair">
            <TextInput label={t("um.f.city")} optional maxLength={80} {...field("city")} />
            <Select label={t("um.f.country")} {...field("country")} options={[{ value: "", label: t("um.f.choose") }, ...Object.keys(PLACES).map((c) => ({ value: c, label: country(c) })).sort((a, b) => a.label.localeCompare(b.label))]} />
          </div>
          <Taught value={languages} set={setLanguages} tongue={tongue} />
        </>}
        {at === 1 && <>
          {plans.error && <Wrong error={plans.error} again={plans.again} />}
          <div className="um-ask"><b>{t("um.add.which")}</b><Chips label={t("um.add.which")} value={plan} set={(p) => setPlan(p === plan ? undefined : p)} options={(plans.data ?? []).filter((p) => p.active).map((p) => ({ value: p.id, label: p.name }))} /></div>
          {plan ? <TextInput label={t("um.f.seats")} type="number" min={1} max={100000} inputMode="numeric" value={seats} onChange={(e) => setSeats(e.target.value)} hint={t("um.add.until", { day: date(iso(ends) + "T12:00:00", { day: "numeric", month: "long", year: "numeric" }) })} /> : <Quiet>{t("um.add.without")}</Quiet>}
        </>}
        {at === 2 && <>
          <TextInput label={t("um.f.admin")} maxLength={80} autoComplete="off" {...field("admin")} />
          <TextInput label={t("um.f.email")} type="email" maxLength={120} autoComplete="off" {...field("email")} hint={t("um.add.code")} />
        </>}
      </form>
    </Sheet>
  );
}
