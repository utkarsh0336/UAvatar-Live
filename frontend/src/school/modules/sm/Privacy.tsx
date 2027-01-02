import { useState } from "react";
import { call, useCall } from "../../kit/api";
import { Badge, Btn, Chips, Find, Fold, Ic, Line, Lines, Many, Note, OnOff, Page, Quiet, Say, Sheet, type IcName, type Kind } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Wrong, tell } from "../../kit/ui";
import { Doors, fetchFile, useSpan } from "../safety/offers";
import { useDo, fullName, type Pupil } from "./office";
import { Closer, Leaving, type Look, type Question } from "./Leaving";
import { printPaper } from "./paper";

/** What the school asks the parents for: only what the platform really does (school/modules/people/agreed.py). */
const FUNCTIONS = ["history", "voice", "camera", "outside"] as const;
/** A yes of its own, only where the school may ask for it: whether the student looks at the lesson. Never ticked beforehand and never taken along with the others. */
const APART = "attention";
type Fn = (typeof FUNCTIONS)[number] | typeof APART;
interface Said { id: string; name: string; class_name: string; stopped: Fn[]; back_at: string | null }
interface Agreed { yes: number; open: Said[]; back: Said[]; attention: string[] | null }
interface Asked { id: string; who: string; class_name: string; kind: "copy" | "correct" | "delete"; state: "open" | "agreed" | "done" | "refused"; asked_on: string; until: string; agreed_by: string; closed_at: string | null }
const WHATS = ["teach", "listen", "marks", "parents"] as const;
interface May { on: Record<(typeof WHATS)[number], boolean>; by_name: string; at: string | null }
interface Camera { uavatar_on: boolean; classes: { on: boolean }[] }
interface Keep { rules: { kind: string; days: number; least: number; most: number }[] }
const day = { day: "numeric", month: "long" } as const;

/** Canvas "SmPrivacy": six questions of a parent, and behind each the answer and what the office can do; then what UAvatar may see, and the way out. */
export function Privacy() {
  const { t, language } = useTexts(), span = useSpan(language), [open, setOpen] = useState("");
  const agreed = useCall<Agreed>("/people/agreed"), asked = useCall<Asked[]>("/safety/requests"), may = useCall<May>("/safety/may"), camera = useCall<Camera>("/camera/state"), keep = useCall<Keep>("/safety/keep");
  const questions = useCall<Question[]>("/um/questions"), looks = useCall<Look[]>("/safety/look");
  const all = [agreed, asked, may, camera, keep], error = all.find((x) => x.error && !x.data);
  if (error) return <Wrong error={error.error} again={error.again} />;
  if (!agreed.data || !asked.data || !may.data || !camera.data || !keep.data) return <Busy />;
  const a = agreed.data, waits = asked.data.filter((r) => r.state === "open").length, rooms = camera.data.classes.filter((k) => k.on).length;
  const allowed = WHATS.filter((w) => may.data!.on[w]).length + (rooms ? 1 : 0), marks = keep.data.rules.find((r) => r.kind === "learning_record")!;
  const close = () => setOpen(""), wants = questions.data?.some((q) => q.answer === null), sees = looks.data?.length ?? 0;
  return (
    <Page title={t("kit.tab.sm.privacy")}>
      <Doors n={4} label={t("kit.tab.sm.privacy")} doors={[
        { key: "yes", icon: "users", name: t("sm.privacy.yes"), sub: t("sm.privacy.yes_n", { n: a.yes, of: a.yes + a.open.length + a.back.length }), open: () => setOpen("yes") },
        { key: "ask", icon: "chat", kind: waits ? "warn" : "acc", name: t("sm.privacy.ask"), sub: waits ? t("sm.privacy.ask_n", { n: waits }) : t("sm.privacy.ask_none"), open: () => setOpen("ask") },
        { key: "may", icon: "sparkle", name: t("sm.privacy.may"), sub: t("sm.privacy.may_n", { n: allowed, of: 6 }), open: () => setOpen("may") },
        { key: "cam", icon: rooms ? "cam" : "camoff", kind: rooms ? "acc" : "off", name: t("sm.privacy.cam"), sub: rooms ? t("sm.privacy.cam_on", { n: rooms }) : t("sm.privacy.cam_off"), open: () => setOpen("cam") },
        { key: "keep", icon: "clock", name: t("sm.privacy.keep"), sub: t("sm.privacy.keep_n", { time: span(marks.days) }), open: () => setOpen("keep") },
        { key: "rules", icon: "book", name: t("sm.privacy.rules"), sub: t("sm.privacy.rules_who"), open: () => setOpen("rules") },
        { key: "look", icon: "eye", kind: wants || sees ? "warn" : "off", name: t("sm.look"), sub: t(wants ? "sm.look.asks" : sees ? "sm.look.sees" : "sm.look.none"), open: () => setOpen("look") },
        { key: "leave", icon: "out", kind: "off", name: t("sm.leave"), sub: t("sm.leave.sub"), open: () => setOpen("leave") },
      ]} />
      {open === "yes" && <Yes agreed={a} marks={span(marks.days)} again={agreed.again} onClose={close} />}
      {open === "ask" && <Requests rows={asked.data} again={asked.again} onClose={close} />}
      {open === "may" && <MayDo may={may.data} cameras={rooms} again={may.again} onClose={close} />}
      {open === "cam" && <Cameras on={rooms} of={camera.data.classes.length} onClose={close} />}
      {open === "keep" && <Kept rules={keep.data.rules} again={keep.again} onClose={close} />}
      {open === "look" && <Closer asked={questions.data ?? []} looks={looks.data ?? []} again={() => (questions.again(), looks.again())} onClose={close} />}
      {open === "leave" && <Leaving onClose={close} />}
      {open === "rules" && <Rules marks={span(marks.days)} onClose={close} />}
    </Page>
  );
}

/** One student out of all of the school: a few letters of the name are enough. `not`: who cannot be chosen here. */
function Student({ value, set, not = [] }: { value?: Pupil; set: (p?: Pupil) => void; not?: string[] }) {
  const { t } = useTexts(), [text, setText] = useState(""), { data, error, again } = useCall<(Pupil & { class_name: string | null })[]>("/masters/people/students");
  if (value) return <Line lead={<Badge icon="users" />} name={fullName(value)} sub={(value as { class_name?: string }).class_name} right={<Btn small onClick={() => set(undefined)}>{t("sm.privacy.another")}</Btn>} />;
  const want = text.trim().toLowerCase(), found = want ? (data ?? []).filter((p) => !p.left_on && !not.includes(p.id) && `${fullName(p)} ${p.class_name ?? ""}`.toLowerCase().includes(want)) : [];
  return (
    <div className="sf-col">
      <Find label={t("sm.privacy.find")} value={text} set={setText} />
      <Wrong error={error} again={again} />
      {want && data && (found.length ? <Lines label={t("sm.privacy.found")}>{found.slice(0, 5).map((p) => <Line key={p.id} name={fullName(p)} sub={p.class_name} onClick={() => set(p)} />)}</Lines> : <Quiet>{t("sm.privacy.nobody")}</Quiet>)}
      {found.length > 5 && <Quiet>{t("sm.privacy.more_found", { n: found.length - 5 })}</Quiet>}
    </div>
  );
}

/** Canvas "SmPrivacyYes": who said yes, who has not answered, who took something back. The office writes down what stands in the signed letter; nothing is ticked beforehand. */
function Yes({ agreed, marks, again, onClose }: { agreed: Agreed; marks: string; again: () => void; onClose: () => void }) {
  const { t, date, language } = useTexts(), [step, setStep] = useState<"" | "stop" | "attention" | Said>("");
  const saved = (say: string) => (tell(say), again(), setStep(""));
  if (step === "stop") return <TakeBack agreed={agreed} onClose={() => setStep("")} done={saved} />;
  if (step === "attention") return <Attention agreed={agreed} onClose={() => setStep("")} done={saved} />;
  if (step) return <Signed who={step} apart={agreed.attention !== null} onClose={() => setStep("")} done={saved} />;
  const figures: [Kind, number, string][] = [["good", agreed.yes, t("sm.privacy.said")], ["warn", agreed.open.length, t("sm.privacy.open")], ["bad", agreed.back.length, t("sm.privacy.back")]];
  const names = (rows: Said[]) => rows.length > 3 ? t("sm.students_n", { n: rows.length }) : rows.map((r) => r.name).join(comma()) || t("sm.privacy.none");
  return (
    <Sheet title={t("sm.privacy.yes")} onClose={onClose} foot={<><Btn onClick={() => setStep("stop")}>{t("sm.privacy.stop")}</Btn><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      <div className="sm-care-figures">{figures.map(([kind, n, text]) => <span key={kind} className={`sm-care-figure sm-care-figure--${kind}`}><b>{n}</b>{text}</span>)}</div>
      <Lines label={t("sm.privacy.yes")}>
        <Fold icon="clock" label={t("sm.privacy.open_means")} value={names(agreed.open)}>
          {agreed.open.length > 0 && <Lines>{agreed.open.slice(0, 8).map((s) => <Line key={s.id} name={s.name} sub={s.class_name} right={<Btn small onClick={() => setStep(s)}>{t("sm.privacy.letter_here")}</Btn>} />)}</Lines>}
          {agreed.open.length > 8 && <Quiet>{t("sm.privacy.more_found", { n: agreed.open.length - 8 })}</Quiet>}
          <div><Btn small icon="print" onClick={() => printPaper(t, "parents", language, marks, agreed.attention !== null)}>{t("sm.privacy.letter")}</Btn></div>
        </Fold>
        <Fold icon="undo" label={t("sm.privacy.back_long")} value={names(agreed.back)}>
          {agreed.back.length > 0 && <Lines>{agreed.back.slice(0, 8).map((s) => <Line key={s.id} name={`${s.name}${comma()}${s.class_name}`} sub={`${t("sm.privacy.not", { what: s.stopped.map((f) => t(`sm.privacy.fn.${f}`)).join(comma()) })}${s.back_at ? ` · ${date(s.back_at, day)}` : ""}`} right={<Btn small onClick={() => setStep(s)}>{t("sm.privacy.letter_new")}</Btn>} />)}</Lines>}
        </Fold>
        {agreed.attention && <Line lead={<Badge icon="eye" />} name={t("sm.privacy.fn.attention")} sub={t("sm.privacy.yes_n", { n: agreed.attention.length, of: agreed.yes + agreed.open.length + agreed.back.length })} onClick={() => setStep("attention")} />}
      </Lines>
    </Sheet>
  );
}

/** The yes that stands on a paper of its own: written down for one student, or stopped at once. */
function Attention({ agreed, onClose, done }: { agreed: Agreed; onClose: () => void; done: (say: string) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [who, setWho] = useState<Pupil>(), [sure, setSure] = useState(false), said = !!who && !!agreed.attention?.includes(who.id);
  const save = () => run(() => call("PATCH", `/people/agreed/${who!.id}`, said ? { stop: [APART] } : { add: [APART] })).then((ok) => ok && done(said ? t("sm.privacy.stopped", { name: fullName(who!) }) : t("sm.privacy.written")));
  return (
    <Sheet title={t("sm.privacy.fn.attention")} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn>{said ? <Btn kind="danger" busy={busy} onClick={save}>{t("sm.privacy.stop_now")}</Btn> : <Btn kind="primary" busy={busy} disabled={!who || !sure} onClick={save}>{t("sm.privacy.write")}</Btn>}</>}>
      <Wrong error={wrong} />
      <Note kind="info" icon="eye" title={t("sm.privacy.attention.own")}>{t("sm.privacy.attention.says")}</Note>
      <Student value={who} set={(p) => (setWho(p), setSure(false))} not={agreed.open.map((o) => o.id)} />
      {who && (said ? <Say kind="good">{t("sm.privacy.attention.yes")}</Say> : <Lines><OnOff icon="pen" name={t("sm.privacy.have_paper")} on={sure} set={setSure} /></Lines>)}
    </Sheet>
  );
}

/** What the parents ticked and signed on paper, copied by a person. */
function Signed({ who, apart, onClose, done }: { who: Said; apart: boolean; onClose: () => void; done: (say: string) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [yes, setYes] = useState<Fn[]>([]), [sure, setSure] = useState(false);
  const save = () => run(() => call("PUT", `/people/agreed/${who.id}`, { yes })).then((ok) => ok && done(t("sm.privacy.written")));
  return (
    <Sheet title={t("sm.privacy.signed", { name: who.name })} sub={who.class_name} onClose={onClose} busy={busy}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!yes.length || !sure} onClick={save}>{t("sm.privacy.write")}</Btn></>}>
      <Wrong error={wrong} />
      <b className="sf-big">{t("sm.privacy.ticked")}</b>
      <Many label={t("sm.privacy.ticked")} value={yes} set={setYes} options={(apart ? [...FUNCTIONS, APART] as Fn[] : [...FUNCTIONS]).map((f) => ({ value: f, label: t(`sm.privacy.fn.${f}`) }))} />
      {yes.includes(APART) && <Say kind="info" icon="eye">{t("sm.privacy.attention.says")}</Say>}
      <Quiet>{t("sm.privacy.rest_stops")}</Quiet>
      <Lines><OnOff icon="pen" name={t("sm.privacy.have_paper")} on={sure} set={setSure} /></Lines>
    </Sheet>
  );
}

function TakeBack({ agreed, onClose, done }: { agreed: Agreed; onClose: () => void; done: (say: string) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [who, setWho] = useState<Pupil>(), [what, setWhat] = useState<"all" | Fn>();
  const stop = () => run(() => call("PATCH", `/people/agreed/${who!.id}`, { stop: what === "all" ? [...FUNCTIONS, APART] : [what] })).then((ok) => ok && done(t("sm.privacy.stopped", { name: fullName(who!) })));
  return (
    <Sheet title={t("sm.privacy.stop_title")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="danger" busy={busy} disabled={!who || !what} onClick={stop}>{t("sm.privacy.stop_now")}</Btn></>}>
      <Wrong error={wrong} />
      <Student value={who} set={setWho} not={agreed.open.map((o) => o.id)} />
      <b className="sf-big">{t("sm.privacy.what_stops")}</b>
      <Chips label={t("sm.privacy.what_stops")} value={what} set={setWhat} options={[{ value: "all", label: t("sm.privacy.everything") }, { value: "voice", label: t("sm.privacy.fn.voice") }, { value: "camera", label: t("sm.privacy.fn.camera") }]} />
      <Note kind="info" title={t("sm.privacy.at_once")}>{t(what === "voice" ? "sm.privacy.at_once.voice" : what === "camera" ? "sm.privacy.at_once.camera" : "sm.privacy.at_once.all")}</Note>
    </Sheet>
  );
}

const ASKS: Record<Asked["kind"], IcName> = { copy: "eye", correct: "pen", delete: "bin" };
/** Canvas "SmPrivacyAsk": what parents asked for. A deletion needs the yes of the office here and of a second person at UAvatar (/um/audit). */
function Requests({ rows, again, onClose }: { rows: Asked[]; again: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), [step, setStep] = useState<"" | "new" | Asked>(""), [all, setAll] = useState(false);
  const saved = (say: string) => (tell(say), again(), setStep(""));
  if (step === "new") return <NewRequest onClose={() => setStep("")} done={saved} />;
  if (step) return <Answer r={step} onClose={() => setStep("")} done={saved} />;
  const who = (r: Asked) => [r.who || t("sm.privacy.gone"), r.class_name].filter(Boolean).join(comma());
  return (
    <Sheet title={t("sm.privacy.ask")} sub={t("sm.privacy.in_30")} onClose={onClose} foot={<><Btn icon="plus" onClick={() => setStep("new")}>{t("sm.privacy.write_down")}</Btn><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      {rows.length ? (
        <Lines label={t("sm.privacy.ask")}>
          {rows.slice(0, all ? undefined : 5).map((r) => {
            const open = r.state === "open", closed = r.closed_at && date(r.closed_at, day);
            return (
              <Line key={r.id} lead={<Badge icon={open ? ASKS[r.kind] : r.state === "done" ? "ok" : r.state === "agreed" ? "clock" : "no"} kind={open ? "warn" : r.state === "done" ? "good" : "off"} />} name={t(`sm.privacy.kind.${r.kind}`)}
                sub={open ? t("sm.privacy.until", { who: who(r), day: date(r.until, day) }) : r.state === "agreed" ? t("sm.privacy.second", { who: who(r) }) : t(r.state === "done" ? "sm.privacy.done_on" : "sm.privacy.no_on", { who: who(r), day: closed || "" })}
                right={open && <Btn kind="soft" small onClick={() => setStep(r)}>{t(`sm.privacy.act.${r.kind}`)}</Btn>} />
            );
          })}
        </Lines>
      ) : <Quiet>{t("sm.privacy.ask_never")}</Quiet>}
      {rows.length > 5 && !all && <div><Btn kind="ghost" icon="down" onClick={() => setAll(true)}>{t("sm.privacy.show_all")}</Btn></div>}
    </Sheet>
  );
}

function Answer({ r, onClose, done }: { r: Asked; onClose: () => void; done: (say: string) => void }) {
  const { t, language } = useTexts(), { busy, wrong, run } = useDo(), [made, setMade] = useState(false);
  const say = (answer: "done" | "yes" | "no", then: string) => run(() => call("POST", `/safety/requests/${r.id}/${answer}`, {})).then((ok) => ok && done(then));
  const file = () => run(() => fetchFile(`/safety/requests/${r.id}/file?language=${language}`)).then((ok) => ok && setMade(true));
  const foot = {
    copy: <><Btn icon="download" kind={made ? "line" : "primary"} busy={busy && !made} onClick={file}>{t("sm.privacy.make_file")}</Btn>{made && <Btn kind="primary" icon="check" busy={busy} onClick={() => say("done", t("sm.privacy.answered"))}>{t("sm.privacy.handed")}</Btn>}</>,
    correct: <><Btn icon="users" href="/sm/students">{t("sm.privacy.to_students")}</Btn><Btn kind="primary" icon="check" busy={busy} onClick={() => say("done", t("sm.privacy.answered"))}>{t("sm.privacy.corrected")}</Btn></>,
    delete: <><Btn busy={busy} onClick={() => say("no", t("sm.privacy.kept"))}>{t("sm.privacy.say_no")}</Btn><Btn kind="danger" busy={busy} onClick={() => say("yes", t("sm.privacy.agreed"))}>{t("sm.privacy.say_yes")}</Btn></>,
  }[r.kind];
  return (
    <Sheet title={r.kind === "delete" ? t("sm.privacy.delete_ask", { name: r.who }) : t(`sm.privacy.kind.${r.kind}`)} sub={[r.who, r.class_name].filter(Boolean).join(comma())} onClose={onClose} busy={busy} foot={foot}>
      <Wrong error={wrong} />
      {r.kind === "delete" ? <Note kind="warn" title={t("sm.privacy.what.delete")}>{t("sm.privacy.second_needed")}</Note> : <Quiet>{t(`sm.privacy.what.${r.kind}`)}</Quiet>}
    </Sheet>
  );
}

function NewRequest({ onClose, done }: { onClose: () => void; done: (say: string) => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [who, setWho] = useState<Pupil>(), [kind, setKind] = useState<Asked["kind"]>();
  const save = () => run(() => call("POST", "/safety/requests", { student_id: who!.id, kind })).then((ok) => ok && done(t("sm.privacy.written")));
  return (
    <Sheet title={t("sm.privacy.write_down")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} disabled={!who || !kind} onClick={save}>{t("sm.privacy.write")}</Btn></>}>
      <Wrong error={wrong} />
      <Student value={who} set={setWho} />
      <b className="sf-big">{t("sm.privacy.want")}</b>
      <Chips label={t("sm.privacy.want")} value={kind} set={setKind} options={(["copy", "correct", "delete"] as const).map((k) => ({ value: k, label: t(`sm.privacy.kind.${k}`) }))} />
    </Sheet>
  );
}

const SIGNS: Record<(typeof WHATS)[number], IcName> = { teach: "board", listen: "mic", marks: "quiz", parents: "chart" };
/** Canvas "SmPrivacyMay". What changes is said in whole sentences before it counts. */
function MayDo({ may, cameras, again, onClose }: { may: May; cameras: number; again: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), { busy, wrong, run } = useDo(), [on, setOn] = useState(may.on), [ask, setAsk] = useState(false);
  const changed = WHATS.filter((w) => on[w] !== may.on[w]);
  const save = () => run(async () => {
    for (const w of changed) await call("PUT", `/safety/may/${w}`, { on: on[w] });
  }).then((ok) => (again(), ok && (tell(t("sm.care.saved")), onClose())));
  if (ask)
    return (
      <Sheet title={t("sm.privacy.may_ask")} onClose={() => setAsk(false)} busy={busy} foot={<><Btn onClick={() => setAsk(false)}>{t("kit.back")}</Btn><Btn kind="primary" busy={busy} onClick={save}>{t("sm.privacy.may_yes")}</Btn></>}>
        <Wrong error={wrong} />
        <Lines>{changed.map((w) => <Line key={w} lead={<Ic name={on[w] ? "ok" : "no"} size={22} />} name={t(`sm.privacy.may.${w}`)} sub={t(`sm.privacy.then.${w}.${on[w] ? "on" : "off"}`)} />)}</Lines>
      </Sheet>
    );
  return (
    <Sheet title={t("sm.privacy.may")} sub={may.at ? t("sm.privacy.may_by", { name: may.by_name, day: date(may.at) }) : undefined} onClose={onClose}
      foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" disabled={!changed.length} onClick={() => setAsk(true)}>{t("sm.care.save")}</Btn></>}>
      <Lines label={t("sm.privacy.may")}>
        {WHATS.slice(0, 3).map((w) => <OnOff key={w} icon={SIGNS[w]} name={t(`sm.privacy.may.${w}`)} sub={t(`sm.privacy.may_sub.${w}`)} on={on[w]} set={(v) => setOn({ ...on, [w]: v })} />)}
        <OnOff icon="homework" name={t("sm.privacy.may.home")} sub={t("sm.care.not_yet")} on={false} set={() => undefined} disabled />
        <OnOff icon={SIGNS.parents} name={t("sm.privacy.may.parents")} on={on.parents} set={(v) => setOn({ ...on, parents: v })} />
        <Line icon="cam" name={t("sm.privacy.may.camera")} sub={cameras ? t("sm.privacy.cam_on", { n: cameras }) : t("sm.privacy.may_sub.camera")} right={<Btn small href="/camera">{t("sm.privacy.classes")}</Btn>} />
      </Lines>
    </Sheet>
  );
}

/** Canvas "SmPrivacyCam". What stands here is how the camera of module 10 is built; only on and off can be chosen, for each class by itself. */
function Cameras({ on, of, onClose }: { on: number; of: number; onClose: () => void }) {
  const { t } = useTexts(), [law, setLaw] = useState(false);
  if (law)
    return (
      <Sheet title={t("sm.privacy.faces")} onClose={() => setLaw(false)} foot={<Btn kind="primary" onClick={() => setLaw(false)}>{t("sm.privacy.leave_off")}</Btn>}>
        <Note kind="bad" icon="lock" title={t("sm.privacy.law_off")}>{t("sm.privacy.law_why")}</Note>
        <b className="sf-big">{t("sm.privacy.law_needs")}</b>
        <Lines><Line icon="shield" name={t("sm.privacy.law_1")} /><Line icon="users" name={t("sm.privacy.law_2")} /><Line icon="teacher" name={t("sm.privacy.law_3")} /></Lines>
      </Sheet>
    );
  return (
    <Sheet title={t("sm.privacy.cam")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Lines label={t("sm.privacy.cam")}>
        <Line icon={on ? "cam" : "camoff"} name={t("sm.privacy.camera")} sub={on ? t("sm.privacy.cam_on", { n: on }) : t("sm.privacy.cam_all_off", { n: of })} right={<Btn kind="soft" small href="/camera">{t("sm.privacy.classes")}</Btn>} />
        <Fold icon="server" label={t("sm.privacy.looked_at")} value={t("sm.privacy.looked_where")}><Quiet>{t("sm.privacy.looked_more")}</Quiet></Fold>
        <Line icon="bin" name={t("sm.privacy.pictures")} sub={t("sm.privacy.never")} />
        <Line icon="eye" name={t("sm.privacy.who_sees")} sub={t("sm.privacy.only_teacher")} />
        <Line icon="globe" name={t("sm.privacy.others")} sub={t("sm.privacy.nothing")} />
        <Line icon="face" name={t("sm.privacy.faces")} sub={t("sm.privacy.faces_off")} right={<Btn small onClick={() => setLaw(true)}>{t("sm.privacy.why")}</Btn>} />
      </Lines>
    </Sheet>
  );
}

/** Canvas "SmPrivacyKeep". A shorter time deletes what is older, so it is asked for first. */
function Kept({ rules, again, onClose }: { rules: Keep["rules"]; again: () => void; onClose: () => void }) {
  const { t, language } = useTexts(), span = useSpan(language), { busy, wrong, run } = useDo(), [step, setStep] = useState<"" | "delete" | "download" | { kind: string; days: number }>("");
  const rule = (kind: string) => rules.find((r) => r.kind === kind)!;
  const back = () => setStep("");
  if (step === "delete") return <DeleteAll onClose={back} />;
  if (step === "download") return <DownloadAll onClose={back} />;
  if (step)
    return (
      <Sheet title={t("sm.privacy.keep_ask", { time: span(step.days) })} onClose={back} busy={busy}
        foot={<><Btn onClick={back}>{t("kit.cancel")}</Btn><Btn kind="primary" busy={busy} onClick={() => run(() => call("PUT", `/safety/keep/${step.kind}`, { days: step.days })).then((ok) => ok && (tell(t("sm.care.saved")), again(), back()))}>{t("sm.privacy.keep_yes")}</Btn></>}>
        <Wrong error={wrong} />
        <Quiet>{t(step.days < rule(step.kind).days ? "sm.privacy.keep_shorter" : "sm.privacy.keep_longer")}</Quiet>
      </Sheet>
    );
  const times = (kind: string, icon: IcName, label: string, days: number[]) => (
    <Fold icon={icon} label={label} value={span(rule(kind).days)}>
      <Chips label={label} value={String(rule(kind).days)} set={(v) => Number(v) !== rule(kind).days && setStep({ kind, days: Number(v) })} options={[...new Set([...days, rule(kind).days])].sort((a, b) => a - b).map((d) => ({ value: String(d), label: span(d) }))} />
    </Fold>
  );
  return (
    <Sheet title={t("sm.privacy.keep")} onClose={onClose} foot={<><Btn kind="warn" onClick={() => setStep("delete")}>{t("sm.privacy.delete_all")}</Btn><Btn kind="primary" icon="download" onClick={() => setStep("download")}>{t("sm.privacy.download_all")}</Btn></>}>
      <Lines label={t("sm.privacy.keep")}>
        <Line icon="mic" name={t("sm.privacy.voices")} right={<b className="sf-big">{t("sm.privacy.never")}</b>} />
        {times("class_presence", "chat", t("sm.privacy.questions"), [180, 365])}
        {times("learning_record", "chart", t("sm.privacy.marks"), [365, 730])}
        <Line icon="undo" name={t("sm.privacy.old")} sub={t("sm.privacy.old_only")} />
        <Line icon="gear" name={t("sm.privacy.keep_more")} href="/safety/keep" />
      </Lines>
    </Sheet>
  );
}
/** One person cannot delete a school: this says who can, instead of a button that does nothing. */
function DeleteAll({ onClose }: { onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Sheet title={t("sm.privacy.delete_school")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("sm.privacy.keep_it")}</Btn>}>
      <Note kind="bad" title={t("sm.privacy.delete_gone")}>{t("sm.privacy.delete_who")}</Note>
    </Sheet>
  );
}
function DownloadAll({ onClose }: { onClose: () => void }) {
  const { t, language } = useTexts(), { busy, wrong, run } = useDo();
  const get = (path: string) => run(() => fetchFile(path)).then((ok) => ok && tell(t("sm.care.got")));
  const files: [IcName, string, string][] = [["users", "lists", `/masters/excel/export?language=${language}`], ["chart", "learning", `/reports/excel/school?language=${language}`], ["steps", "log", `/safety/log/export?language=${language}`]];
  return (
    <Sheet title={t("sm.privacy.download_all")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Wrong error={wrong} />
      <Lines>{files.map(([icon, key, path]) => <Line key={key} icon={icon} name={t(`sm.privacy.file.${key}`)} sub={t(`sm.privacy.file_sub.${key}`)} right={<Btn small icon="download" busy={busy} label={`${t("sm.care.download")}: ${t(`sm.privacy.file.${key}`)}`} onClick={() => get(path)}>{t("sm.care.download")}</Btn>} />)}</Lines>
      <Quiet>{t("sm.privacy.file_one")}</Quiet>
    </Sheet>
  );
}

/** Canvas "SmPrivacyRules": three papers to print. They say what the platform does; a lawyer has not read them yet, and the page says so. */
function Rules({ marks, onClose }: { marks: string; onClose: () => void }) {
  const { t, language } = useTexts();
  const papers = [["students", "users"], ["teachers", "teacher"], ["parents", "home"]] as const;
  return (
    <Sheet title={t("sm.privacy.rules")} sub={t("sm.privacy.rules_language")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Lines label={t("sm.privacy.rules")}>
        {papers.map(([who, icon]) => <Line key={who} icon={icon} name={t(`sm.privacy.for.${who}`)} sub={t(`sm.privacy.for_sub.${who}`)} right={<Btn small icon="print" label={`${t("sm.care.print")}: ${t(`sm.privacy.for.${who}`)}`} onClick={() => printPaper(t, who, language, marks)}>{t("sm.care.print")}</Btn>} />)}
        <Line icon="globe" name={t("sm.privacy.laws")} sub={t("sm.privacy.laws_which")} />
        <Line icon="eye" name={t("sm.privacy.store")} href="/safety/map" />
      </Lines>
      <Say kind="warn">{t("sm.privacy.no_lawyer")}</Say>
    </Sheet>
  );
}
