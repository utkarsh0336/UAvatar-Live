import { useState, type FormEvent } from "react";
import { call, useCall } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import { Badge, Btn, Cards, Fold, Ic, Line, Lines, Link, Note, OnOff, Page, Quiet, Say, Sheet, Steps, Tag, type Kind } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong } from "../../kit/ui";
import { Small, Thing, useDo, type Overview } from "./bits";

interface Model { name: string; licence: string; where: string }
interface Engine { key: string; used: Model[]; later: Model[] }
interface Machines { things: { what: string; state: string }[] }
interface Tried { kind: string; sure: boolean; sentences: string[]; sources: string[] }
interface School { switches: { key: string; on: boolean; allowed_by_plan: boolean }[] }
const SIGNS: Record<string, IcName> = { mind: "chip", ears: "mic", voice: "sound", picture: "face", camera: "cam" };
/** Which look of "System Health" says whether it runs now. */
const RUNS: Record<string, string> = { mind: "knowledge", ears: "ear", voice: "voice", picture: "graphics" };
/** What works with which line: as the page "Offline" of module 9 has it (modules/box/pages.tsx). */
const LINE: [string, IcName, Kind, Kind, Kind][] = [["lesson", "live", "good", "warn", "off"], ["ask", "chat", "good", "warn", "off"], ["answers", "quiz", "good", "good", "good"]];

/** Canvas "UmAi": what the AI teacher is made of. Only what the service really uses; what is planned says so, and nothing is measured here. */
export function Ai() {
  const { t } = useTexts(), { data, error, again } = useCall<Engine[]>("/um/ai"), state = useCall<Machines>("/machines/state"), money = useCall<Overview>("/licences/overview"), [open, setOpen] = useState<string>();
  if (error && !data) return <Wrong error={error} again={again} />;
  if (!data) return <Busy />;
  const name = (m: Model) => m.name || t("um.i.books"), big = data.filter((e) => e.key !== "camera"), one = data.find((e) => e.key === open), close = () => setOpen(undefined);
  const runs = (key: string) => state.data?.things.find((x) => x.what === RUNS[key])?.state;
  return (
    <Page title={t("um.ai")}>
      <Cards n={2} grow>
        {big.map((e) => <Thing key={e.key} icon={SIGNS[e.key]} size={64} name={t(`um.i.${e.key}`)} sub={t(`um.i.${e.key}_sub`)} foot={<span className="um-model" dir="auto">{name(e.used[0])}</span>} onClick={() => setOpen(e.key)} />)}
      </Cards>
      <Cards n={3} gap={12}>
        <Small icon="cam" name={t("um.i.camera")} sub={t("um.i.camera_sub")} onClick={() => setOpen("camera")} />
        <Small icon="wifioff" name={t("um.i.line")} sub={t("um.i.line_sub")} onClick={() => setOpen("line")} />
        <Small icon="clock" name={t("um.i.log")} sub={t("um.i.log_sub")} href="/um/audit" />
      </Cards>
      {one && one.key !== "camera" && <OneEngine engine={one} name={name} state={runs(one.key)} onClose={close} replace={() => setOpen(`replace ${one.key}`)} />}
      {open?.startsWith("replace ") && <Replace engine={data.find((e) => `replace ${e.key}` === open)!} name={name} onClose={() => setOpen(open.slice(8))} />}
      {open === "camera" && <Camera models={one!.used} schools={money.data?.schools ?? []} onClose={close} />}
      {open === "line" && <Without onClose={close} />}
    </Page>
  );
}

function OneEngine({ engine: e, name, state, onClose, replace }: { engine: Engine; name: (m: Model) => string; state?: string; onClose: () => void; replace: () => void }) {
  const { t } = useTexts(), works = state === "works";
  return (
    <Sheet title={t(`um.i.${e.key}`)} sub={t(`um.i.${e.key}_sub`)} lead={<Badge icon={SIGNS[e.key]} size={52} />} onClose={onClose} foot={<><Btn onClick={replace}>{t("um.i.replace")}</Btn><Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn></>}>
      {state && <Say kind={works ? "good" : "off"}>{t(works ? "um.i.runs" : "um.i.not_here")}</Say>}
      <Lines>{e.used.map((m, i) => <Line key={m.name} icon={i ? "plus" : "check"} name={name(m)} sub={t(`um.i.${e.key}_${i ? "second" : "first"}`)} />)}</Lines>
      {e.key === "mind" && <TryMind />}
      <Lines><Fold icon="server" label={t("um.i.where")} value={[...new Set(e.used.map((m) => t(`um.i.at_${m.where}`)))].join(comma())} /><Fold icon="shield" label={t("um.i.rules")} value={t(`um.i.${e.key}_rule`)} /></Lines>
      <Link href="/um/health">{t("um.i.health")}</Link>
    </Sheet>
  );
}
/** A real question to what answers in the lessons today: the search in the approved books of the AI teacher Eitan. */
function TryMind() {
  const { t, language } = useTexts(), [question, setQuestion] = useState(""), [said, setSaid] = useState<Tried>(), { busy, no, run } = useDo();
  const ask = (e: FormEvent) => (e.preventDefault(), void run(async () => setSaid(await call<Tried>("POST", "/knowledge/admin/try", { avatar: "eitan", question, language }))));
  return (
    <form className="um-try" onSubmit={ask}>
      <TextInput label={t("um.i.try")} value={question} maxLength={300} placeholder={t("um.i.try_like")} onChange={(e) => setQuestion(e.target.value)} />
      <Btn kind="soft" type="submit" busy={busy} disabled={question.trim().length < 3}>{t("um.i.ask")}</Btn>
      {no && <Wrong error={no} />}
      {said && <Note kind={said.sure ? "good" : "off"} icon="chat" title={said.sentences.join(" ")}>{said.sources.join(comma())}</Note>}
    </form>
  );
}
/** To replace a model is work in the code and on the computer of the service. The three steps are what will happen; no button here pretends to do it. */
function Replace({ engine: e, name, onClose }: { engine: Engine; name: (m: Model) => string; onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Sheet title={t("um.i.replace_title", { part: t(`um.i.${e.key}`) })} lead={<Badge icon="sync" size={52} />} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("um.back")}</Btn>}>
      <Steps label={t("um.i.replace")} at={0} steps={[t("um.i.step1"), t("um.i.step2"), t("um.i.step3")]} />
      <Note kind="info" title={t("um.i.not_yet")}>{t("um.i.not_yet_sub")}</Note>
      <Lines>{e.used.map((m, i) => <Line key={m.name} icon={i ? "plus" : "check"} name={name(m)} sub={t(i ? `um.i.${e.key}_second` : "um.i.in_use")} />)}{e.later.map((m) => <Line key={m.name} icon="clock" name={m.name} sub={m.licence} right={<Tag>{t("um.i.planned")}</Tag>} />)}</Lines>
      {!e.later.length && e.used.length < 2 && <Quiet>{t("um.i.no_other")}</Quiet>}
    </Sheet>
  );
}

function Camera({ models, schools, onClose }: { models: Model[]; schools: Overview["schools"]; onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Sheet title={t("um.i.camera")} sub={t("um.i.camera_sub")} lead={<Badge icon="cam" size={52} />} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Note icon="lock" title={t("um.i.no_faces")}>{t("um.i.no_faces_sub")}</Note>
      <Lines label={t("um.i.which")}>{schools.map((s) => <CameraOf key={s.id} id={s.id} name={s.name} />)}</Lines>
      <Quiet>{models.map((m) => m.name).join(comma())}</Quiet>
    </Sheet>
  );
}
/** Whether a school may use the camera at all; in each class its own office and teacher decide. */
function CameraOf({ id, name }: { id: string; name: string }) {
  const { t } = useTexts(), one = useCall<School>(`/licences/schools/${id}`), { busy, no, run } = useDo(), s = one.data?.switches.find((x) => x.key === "camera");
  if (!s) return <Line icon="school" name={name} />;
  return <><OnOff icon="school" name={name} sub={s.allowed_by_plan ? undefined : t("um.i.not_in_plan")} on={s.on} disabled={busy || (!s.on && !s.allowed_by_plan)} set={(on) => void run(() => call("PUT", `/licences/schools/${id}/switches/camera`, { on }), t("um.saved")).then((ok) => ok && one.again())} />{no && <Wrong error={no} />}</>;
}

function Without({ onClose }: { onClose: () => void }) {
  const { t } = useTexts(), word = (k: Kind) => t(k === "good" ? "um.i.yes" : k === "warn" ? "um.i.slower" : "um.i.no");
  return (
    <Sheet title={t("um.i.line")} lead={<Badge icon="wifioff" size={52} />} width={620} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <table className="um-table">
        <thead><tr><td /><th scope="col">{t("um.i.online")}</th><th scope="col">{t("um.i.weak")}</th><th scope="col">{t("um.i.none")}</th></tr></thead>
        <tbody>{LINE.map(([key, icon, ...how]) => <tr key={key}><th scope="row"><Ic name={icon} />{t(`um.i.${key}`)}</th>{how.map((k, i) => <td key={i}><Say kind={k}>{word(k)}</Say></td>)}</tr>)}</tbody>
      </table>
      <Quiet>{t("um.i.line_rule")}</Quiet>
      <Note kind="info" icon="server" title={t("um.i.box")}>{t("um.i.not_yet_short")}</Note>
    </Sheet>
  );
}
