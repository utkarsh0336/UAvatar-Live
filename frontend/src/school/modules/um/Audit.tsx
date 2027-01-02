import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Badge, Btn, Cards, Chips, Ic, Line, Lines, Link, Need, None, Note, Page, Part, Quiet, Say, Sheet, Tile, Views, type IcName, type Kind } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Select, TextInput, Wrong } from "../../kit/ui";
import { LogList, fetchFile, useHappened, type Happened } from "../safety/offers";
import { Ends, Looks, waitsForUs, type Ending, type Look } from "./Ends";
import { useDo } from "./bits";

interface Asked { id: string; school_id: string; school: string; kind: "copy" | "correct" | "delete"; state: "open" | "agreed" | "done" | "refused"; asked_on: string; until: string; agreed_by: string; closed_at: string | null }
interface Unusual { kind: string; day: string; n: number; who: string; address: string; practice: boolean }
const INCIDENTS = ["seen", "lost", "account", "other"] as const;
/** "other" is the name of a plural form in the texts, so this kind has another word there. */
const kindText = (kind: string) => `um.audit.k.${kind === "other" ? "something" : kind}`;
interface Incident { id: string; kind: (typeof INCIDENTS)[number]; school: string; words: string; found_at: string; by_name: string; stopped_at: string | null; told_at: string | null; closed_at: string | null; lesson: string }
const VIEWS = ["log", "incidents", "data"] as const;
type View = (typeof VIEWS)[number];
const short = { day: "numeric", month: "short" } as const;

/** Canvas "UmAudit": who did what at UAvatar, what went wrong, and what parents asked for. UAvatar never sees the name of a student here. */
export function Audit({ params }: { params: Record<string, string> }) {
  const { t, language } = useTexts(), [view, setView] = useState<View>(VIEWS.find((v) => v === params.view) ?? "log"), [write, setWrite] = useState(false), { busy, no, run } = useDo();
  const requests = useCall<Asked[]>("/safety/requests"), incidents = useCall<Incident[]>("/safety/incidents");
  const get = () => run(() => fetchFile(`/safety/log/export?language=${language}`), t("um.audit.got"));
  return (
    <Page title={t("kit.tab.um.audit")} act={<>
      <Views label={t("kit.tab.um.audit")} value={view} set={setView} options={VIEWS.map((v) => ({ value: v, label: t(`um.audit.v.${v}`) }))} />
      {view === "log" && <Btn icon="download" busy={busy} onClick={() => void get()}>{t("um.audit.download")}</Btn>}
      {view === "incidents" && <Btn kind="primary" icon="plus" onClick={() => setWrite(true)}>{t("um.audit.write")}</Btn>}
    </>}>
      <Wrong error={no} />
      {view === "log" && <Log waits={requests.data?.filter((r) => r.state === "agreed") ?? []} look={() => setView("data")} />}
      {view === "incidents" && <Incidents {...incidents} write={write} setWrite={setWrite} />}
      {view === "data" && <Data {...requests} />}
    </Page>
  );
}

function Log({ waits, look }: { waits: Asked[]; look: () => void }) {
  const { t, date, language } = useTexts(), { who, what, about, when } = useHappened(), unusual = useCall<Unusual[]>("/safety/log/unusual"), [open, setOpen] = useState<{ l: Happened; zone: string }>(), [odd, setOdd] = useState(false);
  const chain = useCall<{ whole: boolean; marks: string; marked_at: string | null }>("/safety/log/check").data;
  const ends = useCall<Ending[]>("/safety/leavings"), looks = useCall<Look[]>("/safety/looks").data ?? [], [sheet, setSheet] = useState<"" | "ends" | "looks">("");
  const ours = ends.data?.filter(waitsForUs) ?? [], wrong = unusual.data?.filter((u) => /^wrong|^refused/.test(u.kind)) ?? [], n = new Intl.NumberFormat(language);
  return (
    <>
      {chain && !chain.whole && <Note kind="bad" title={t("um.marks.broken")}>{t(`um.marks.why.${chain.marks === "good" || chain.marks === "none" ? "chain" : chain.marks}`)}</Note>}
      {(wrong.length > 0 || waits.length > 0 || ours.length > 0 || looks.length > 0) && (
        <Cards n={2} gap={12}>
          {wrong[0] && <Need icon="lock" kind="bad" text={t(`safety.look.${wrong[0].kind}`, { n: wrong[0].n })} act={t("um.audit.look")} onClick={() => setOdd(true)} />}
          {waits.length > 0 && <Need icon="bin" kind="warn" text={waits.length === 1 ? t("um.audit.wants_one", { school: waits[0].school }) : t("um.audit.wants", { n: waits.length })} act={t("um.audit.look")} onClick={look} />}
          {ours.length > 0 && <Need icon="out" kind="warn" text={t("um.ends.need", { school: ours[0].school })} act={t("um.audit.look")} onClick={() => setSheet("ends")} />}
          {looks.length > 0 && <Need icon="eye" kind="acc" text={t("um.looks.need", { school: looks[0].school })} act={t("um.audit.look")} onClick={() => setSheet("looks")} />}
        </Cards>
      )}
      <LogList open={(l, zone) => setOpen({ l, zone })} end={<span className="sf-row">{chain?.whole ? <Say kind={chain.marked_at ? "good" : "off"} icon="lock">{chain.marked_at ? t("um.marks.good", { at: date(chain.marked_at, short) }) : t("um.marks.none")}</Say> : <Say kind="off" icon="lock">{t("um.audit.kept")}</Say>}{(ends.data?.length ?? 0) > 0 && <Btn kind="ghost" small onClick={() => setSheet("ends")}>{t("um.ends")}</Btn>}<Link href="/safety">{t("um.audit.all")}</Link></span>}
        groups={[{ value: "", label: t("um.audit.g.all") }, { value: "signins", label: t("um.audit.g.signins") }, { value: "changes", label: t("um.audit.g.changes") }, { value: "rights", label: t("um.audit.g.rights") }]} />
      {open && (
        <Sheet title={what(open.l)} sub={when(open.l.at, open.zone, true)} onClose={() => setOpen(undefined)} foot={<Btn kind="primary" onClick={() => setOpen(undefined)}>{t("kit.close")}</Btn>}>
          <Lines label={what(open.l)}>
            <Line icon="idcard" name={who(open.l)} sub={t("um.audit.who")} />
            {about(open.l) && <Line icon="target" name={about(open.l)} sub={t("um.audit.about")} />}
            {open.l.said.slice(0, 5).map((d) => <Line key={d.key} icon="info" name={d.value} sub={d.key} />)}
          </Lines>
          {open.l.practice && <Quiet>{t("um.audit.practice")}</Quiet>}
        </Sheet>
      )}
      {sheet === "ends" && ends.data && <Ends rows={ends.data} again={ends.again} onClose={() => setSheet("")} />}
      {sheet === "looks" && <Looks rows={looks} onClose={() => setSheet("")} />}
      {odd && (
        <Sheet title={t("um.audit.odd")} sub={t("um.audit.odd_sub")} onClose={() => setOdd(false)} foot={<><Btn href="/safety">{t("um.audit.all")}</Btn><Btn kind="primary" onClick={() => setOdd(false)}>{t("kit.close")}</Btn></>}>
          <Lines label={t("um.audit.odd")}>{wrong.slice(0, 5).map((u) => <Line key={u.kind + u.day + u.who + u.address} lead={<Badge icon="lock" kind="bad" />} name={t(`safety.look.${u.kind}`, { n: u.n })} sub={[u.who || u.address, date(`${u.day}T12:00:00`, short), u.practice && t("um.audit.practice")].filter(Boolean).join(" · ")} right={<b className="sf-big">{n.format(u.n)}</b>} />)}</Lines>
          <Quiet>{t("um.audit.odd_what")}</Quiet>
        </Sheet>
      )}
    </>
  );
}

// ------------------------------------------------------------------ incidents
function Incidents({ data, error, again, write, setWrite }: ReturnType<typeof useCall<Incident[]>> & { write: boolean; setWrite: (on: boolean) => void }) {
  const { t, date } = useTexts(), [open, setOpen] = useState(""), [all, setAll] = useState(false), one = data?.find((i) => i.id === open);
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  return (
    <>
      {data.length ? (
        <Tile className="um-care-fill">
          <Part title={t("um.audit.went_wrong")} right={<Quiet>{t("um.audit.always_told")}</Quiet>} grow>
            <Lines label={t("um.audit.went_wrong")} grow={data.length > 3}>
              {data.slice(0, all ? undefined : 8).map((i) => <Line key={i.id} lead={<Badge icon={i.closed_at ? "ok" : "alert"} kind={i.closed_at ? "good" : "warn"} />} name={i.words} sub={`${i.school || t("um.audit.all_schools")}${comma()}${date(i.found_at, short)}`} right={<Say kind={i.closed_at ? "good" : "warn"}>{t(i.closed_at ? "um.audit.closed" : "um.audit.open")}</Say>} onClick={() => setOpen(i.id)} />)}
            </Lines>
            {data.length > 8 && !all && <div><Btn kind="ghost" icon="down" onClick={() => setAll(true)}>{t("um.audit.show_all")}</Btn></div>}
          </Part>
        </Tile>
      ) : <None icon="ok" title={t("um.audit.nothing_wrong")}>{t("um.audit.always_told")}</None>}
      {one && <OneIncident i={one} again={again} onClose={() => setOpen("")} />}
      {write && <WriteDown onClose={() => setWrite(false)} done={() => (setWrite(false), again())} />}
    </>
  );
}

/** Canvas "UmIncident". One step after the other, each written down with its hour by the person who did it. */
function OneIncident({ i, again, onClose }: { i: Incident; again: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), { busy, no, run } = useDo(), [lesson, setLesson] = useState(i.lesson);
  const at = (d: string | null) => (d ? date(d, { ...short, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : undefined);
  const next = i.closed_at ? undefined : !i.stopped_at ? "stopped" : !i.told_at ? "told" : "closed";
  const steps: [string, string | null][] = [["found", i.found_at], ["stopped", i.stopped_at], ["told", i.told_at], ["closed", i.closed_at]];
  const go = () => run(() => call("POST", `/safety/incidents/${i.id}/step`, { step: next, lesson: lesson.trim() }), t("um.audit.saved")).then((ok) => ok && (again(), next === "closed" && onClose()));
  return (
    <Sheet title={i.words} sub={`${t(kindText(i.kind))}${comma()}${i.school || t("um.audit.all_schools")}`} onClose={onClose} busy={busy}
      foot={next ? <><Btn onClick={onClose}>{t("um.audit.later")}</Btn><Btn kind="primary" icon="check" busy={busy} disabled={next === "closed" && !lesson.trim()} onClick={() => void go()}>{t(`um.audit.do.${next}`)}</Btn></> : <Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Wrong error={no} />
      <Lines label={t("um.audit.steps")}>{steps.map(([key, done]) => <Line key={key} lead={<span className={`um-care-ring${done ? " is-done" : ""}`} aria-hidden="true">{done && <Ic name="check" size={20} weight={2.8} />}</span>} name={t(`um.audit.step.${key}`)} sub={at(done) ?? (key === next ? t(`um.audit.now.${key}`) : t("um.audit.not_yet"))} />)}</Lines>
      {next === "closed" ? (
        <div className="uav-field"><label className="uav-field__label" htmlFor="um-care-lesson">{t("um.audit.lesson")}</label><textarea id="um-care-lesson" className="uav-input um-care-words" rows={3} maxLength={600} dir="auto" value={lesson} onChange={(e) => setLesson(e.target.value)} /></div>
      ) : i.lesson && <Note kind="info" icon="bulb" title={t("um.audit.lesson")}>{i.lesson}</Note>}
    </Sheet>
  );
}

function WriteDown({ onClose, done }: { onClose: () => void; done: () => void }) {
  const { t } = useTexts(), schools = useCall<{ id: string; name: string }[]>("/links/schools"), { busy, no, run } = useDo(), [kind, setKind] = useState<Incident["kind"]>(), [school, setSchool] = useState(""), [words, setWords] = useState("");
  const save = () => run(() => call("POST", "/safety/incidents", { kind, school_id: school === "all" ? null : school, words: words.trim() }), t("um.audit.saved")).then((ok) => ok && done());
  return (
    <Sheet title={t("um.audit.write_title")} sub={t("um.audit.write_sub")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!kind || !school || !words.trim()} onClick={() => void save()}>{t("um.audit.write_yes")}</Btn></>}>
      <Wrong error={no ?? schools.error} />
      <Chips label={t("um.audit.write_title")} value={kind} set={setKind} options={INCIDENTS.map((k) => ({ value: k, label: t(kindText(k)) }))} />
      <Select label={t("um.audit.where")} value={school} onChange={(e) => setSchool(e.target.value)} options={[{ value: "", label: t("um.links.choose") }, { value: "all", label: t("um.audit.all_schools") }, ...(schools.data ?? []).map((s) => ({ value: s.id, label: s.name }))]} />
      <TextInput label={t("um.audit.words")} hint={t("um.audit.words_hint")} value={words} maxLength={200} onChange={(e) => setWords(e.target.value)} dir="auto" />
    </Sheet>
  );
}

// ------------------------------------------------------------------ copies and deletions
const SIGN: Record<Asked["kind"], IcName> = { copy: "download", correct: "pen", delete: "bin" };
function Data({ data, error, again }: ReturnType<typeof useCall<Asked[]>>) {
  const { t, date } = useTexts(), [open, setOpen] = useState<Asked>(), [most, setMost] = useState(8);
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  if (!data.length) return <None icon="ok" title={t("um.audit.no_requests")} />;
  const right = (r: Asked) => {
    if (r.state === "agreed") return <Btn kind="primary" small onClick={() => setOpen(r)}>{t("um.audit.look")}</Btn>;
    if (r.state === "open") return <Say kind="wait">{t("um.audit.school_until", { day: date(r.until, short) })}</Say>;
    const [kind, key]: [Kind, string] = r.state === "done" ? ["good", "um.audit.done_on"] : ["off", "um.audit.refused_on"];
    return <Say kind={kind}>{t(key, { day: r.closed_at ? date(r.closed_at, short) : "" })}</Say>;
  };
  return (
    <>
      <Tile className="um-care-fill">
        <Part title={t("um.audit.copies")} right={<Quiet>{t("um.audit.in_30")}</Quiet>} grow>
          <Lines label={t("um.audit.copies")}>{data.slice(0, most).map((r) => <Line key={r.id} lead={<Badge icon={SIGN[r.kind]} kind={r.state === "agreed" ? "warn" : "acc"} />} name={t(`um.audit.r.${r.kind}`)} sub={r.school} right={right(r)} />)}</Lines>
          {data.length > most && <div><Btn kind="ghost" icon="down" onClick={() => setMost(most + 12)}>{t("safety.simple.more")}</Btn></div>}
        </Part>
      </Tile>
      {open && <Erase r={open} onClose={() => setOpen(undefined)} done={() => (setOpen(undefined), again())} />}
    </>
  );
}

/** Canvas "UmErase": the second yes. The word is typed by hand, and the button that deletes is not there before. */
function Erase({ r, onClose, done }: { r: Asked; onClose: () => void; done: () => void }) {
  const { t } = useTexts(), { busy, no, run } = useDo(), [word, setWord] = useState(""), sure = word.trim().toUpperCase() === "DELETE";
  const refuse = () => run(() => call("POST", `/safety/requests/${r.id}/no`, { school_id: r.school_id }), t("um.audit.said_no")).then((ok) => ok && done());
  const erase = () => run(() => call("POST", `/safety/requests/${r.id}/erase`, { school_id: r.school_id, word: word.trim() }), t("um.audit.erased")).then((ok) => ok && done());
  return (
    <Sheet title={t("um.audit.erase")} sub={r.school} onClose={onClose} busy={busy} foot={<><Btn busy={busy} onClick={() => void refuse()}>{t("um.audit.say_no")}</Btn>{sure && <Btn kind="danger" busy={busy} onClick={() => void erase()}>{t("um.audit.erase_yes")}</Btn>}</>}>
      <Wrong error={no} />
      <Lines><Line icon="ok" name={t("um.audit.first_yes", { name: r.agreed_by })} sub={t("um.audit.first_sub")} /><Line icon="alert" name={t("um.audit.you_second")} sub={t("um.audit.without_you")} /></Lines>
      <Note kind="bad" title={t("um.audit.gone")}>{t("um.audit.gone_more")}</Note>
      <TextInput label={t("um.audit.type")} placeholder="DELETE" dir="ltr" autoComplete="off" value={word} onChange={(e) => setWord(e.target.value)} />
    </Sheet>
  );
}
