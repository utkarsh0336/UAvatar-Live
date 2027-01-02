import { useEffect, useState } from "react";
import { call, useCall } from "../../kit/api";
import { Btn, Line, Lines, Note, Quiet, Say, Sheet } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, TextInput, Wrong, tell } from "../../kit/ui";
import { fetchFile } from "../safety/offers";
import { useDo } from "./office";

const day = { day: "numeric", month: "long" } as const, moment = { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" } as const;

/** GET /um/questions and GET /safety/look: what UAvatar asked this school, and what a yes has opened. */
export interface Question { id: string; what: string[]; why: string; hours: number; asked_at: string; answer: boolean | null }
export interface Look { id: string; what: string[]; until: string; seen: number; about: string }

/** UAvatar would like to look closer. Only the office says yes, for that and for so long; it can end it at any moment, and every look stands in the log. */
export function Closer({ asked, looks, again, onClose }: { asked: Question[]; looks: Look[]; again: () => void; onClose: () => void }) {
  const { t, date } = useTexts(), { busy, wrong, run } = useDo(), q = asked.find((a) => a.answer === null), what = (w: string[]) => w.map((x) => t(`sm.look.${x}`)).join(comma());
  const send = (path: string, body: unknown, said: string) => run(() => call("POST", path, body)).then((ok) => ok && (tell(t(said)), again()));
  return (
    <Sheet title={t("sm.look")} sub={t("sm.look.rule")} onClose={onClose} busy={busy}
      foot={q ? <><Btn busy={busy} onClick={() => void send(`/um/questions/${q.id}`, { yes: false }, "sm.look.said_no")}>{t("sm.look.no")}</Btn><Btn kind="primary" busy={busy} onClick={() => void send(`/um/questions/${q.id}`, { yes: true }, "sm.look.said_yes")}>{t(q.hours > 1 ? "sm.look.yes_day" : "sm.look.yes_hour")}</Btn></> : <Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Wrong error={wrong} />
      {q && <Lines label={t("sm.look")}>{q.what.map((w) => <Line key={w} icon="eye" name={t(`sm.look.${w}`)} sub={t("sm.look.wants")} />)}<Line icon="chat" name={q.why} sub={t("sm.look.why")} /></Lines>}
      {looks.length > 0 && <Lines label={t("sm.look.open")}>{looks.map((l) => <Line key={l.id} icon="clock" name={[what(l.what), l.about].filter(Boolean).join(": ")} sub={`${t("sm.look.until", { at: date(l.until, moment) })} · ${t("sm.look.seen", { n: l.seen })}`} right={<Btn small kind="warn" busy={busy} onClick={() => void send(`/safety/look/${l.id}/end`, undefined, "sm.look.ended")}>{t("sm.look.end")}</Btn>} />)}</Lines>}
      {!q && !looks.length && <Quiet>{t("sm.look.nothing")}</Quiet>}
      <Say kind="off" icon="lock">{t("sm.look.noted")}</Say>
    </Sheet>
  );
}

/** GET /safety/leaving: school/modules/safety/leaving.py. */
interface State {
  school: string; wait_days: number; end: { id: string; state: "asked" | "waiting"; asked_at: string; asked_name: string; due_at: string | null } | null;
  file: { state: "none" | "making" | "ready" | "failed"; at: string | null; until: string | null; rows: number; files: number; bytes: number };
}

/** Everything of the school in one file, and the end of the contract. Both ask for the own password once more. */
export function Leaving({ onClose }: { onClose: () => void }) {
  const { t, date, language } = useTexts(), { data, error, again } = useCall<State>("/safety/leaving"), { busy, wrong, run } = useDo(), [step, setStep] = useState<"" | "take" | "end">(""), [password, setPassword] = useState(""), [name, setName] = useState("");
  const making = data?.file.state === "making";
  // the work is done by the keeper beside the service: ask again until it is over
  useEffect(() => {
    if (!making) return;
    const waits = setInterval(again, 4000);
    return () => clearInterval(waits);
  }, [making, again]);
  const back = () => (setStep(""), setPassword(""), setName(""));
  const act = (work: () => Promise<unknown>, said: string) => run(work).then((ok) => ok && (tell(t(said)), again(), back()));
  if (!data) return <Sheet title={t("sm.leave")} onClose={onClose}>{error ? <Wrong error={error} again={again} /> : <Busy />}</Sheet>;
  const f = data.file, e = data.end, n = new Intl.NumberFormat(language), secret = <TextInput label={t("sm.leave.password")} type="password" autoComplete="current-password" dir="ltr" value={password} onChange={(x) => setPassword(x.target.value)} />;
  if (step === "take") return (
    <Sheet title={t("sm.leave.take")} sub={t("sm.leave.take_sub")} onClose={back} busy={busy} foot={<><Btn onClick={back}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="download" busy={busy} onClick={() => void act(() => fetchFile("/safety/leaving/file/take", { password }), "sm.leave.taken")}>{t("sm.leave.take_yes")}</Btn></>}>
      <Wrong error={wrong} />
      <Note kind="warn" title={t("sm.leave.names")}>{t("sm.leave.names_more")}</Note>
      {secret}
    </Sheet>
  );
  if (step === "end") return (
    <Sheet title={t("sm.leave.end")} onClose={back} busy={busy} foot={<><Btn onClick={back}>{t("kit.cancel")}</Btn><Btn kind="danger" busy={busy} disabled={name.trim() !== data.school.trim()} onClick={() => void act(() => call("POST", "/safety/leaving", { name, password }), "sm.leave.asked")}>{t("sm.leave.end_yes")}</Btn></>}>
      <Wrong error={wrong} />
      <Note kind="bad" title={t("sm.leave.gone")}>{t("sm.leave.gone_more", { n: data.wait_days })}</Note>
      <TextInput label={t("sm.leave.name", { school: data.school })} autoComplete="off" value={name} onChange={(x) => setName(x.target.value)} />
      {secret}
    </Sheet>
  );
  return (
    <Sheet title={t("sm.leave")} onClose={onClose} busy={busy} foot={<><Btn onClick={onClose}>{t("kit.close")}</Btn>{f.state === "ready" ? <Btn kind="primary" icon="download" onClick={() => setStep("take")}>{t("sm.leave.take_yes")}</Btn> : <Btn kind="primary" icon="file" busy={busy || f.state === "making"} onClick={() => void act(() => call("POST", "/safety/leaving/file"), "sm.leave.begun")}>{t("sm.leave.make")}</Btn>}</>}>
      <Wrong error={wrong} />
      {f.state === "failed" && <Note kind="bad" title={t("sm.leave.failed")} />}
      <Lines label={t("sm.leave")}>
        <Line icon="file" name={t(`sm.leave.file.${f.state === "failed" ? "none" : f.state}`)} sub={f.state === "ready" ? t("sm.leave.file_what", { rows: n.format(f.rows), files: n.format(f.files), day: date(f.until!, day) }) : t("sm.leave.file_sub")} />
        {e ? <Line icon="clock" name={t(e.state === "asked" ? "sm.leave.waits_uavatar" : "sm.leave.until", { day: e.due_at ? date(e.due_at, day) : "" })} sub={t("sm.leave.by", { name: e.asked_name, day: date(e.asked_at, day) })} right={<Btn small kind="warn" busy={busy} onClick={() => void act(() => call("POST", "/safety/leaving/stop"), "sm.leave.stopped")}>{t("sm.leave.stop")}</Btn>} />
          : <Line icon="out" name={t("sm.leave.end")} sub={t(f.state === "ready" ? "sm.leave.end_sub" : "sm.leave.end_later")} right={f.state === "ready" ? <Btn small kind="warn" onClick={() => setStep("end")}>{t("sm.leave.end_go")}</Btn> : undefined} />}
      </Lines>
    </Sheet>
  );
}
