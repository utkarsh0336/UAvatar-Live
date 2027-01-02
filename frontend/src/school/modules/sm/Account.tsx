import { useState } from "react";
import { call } from "../../kit/api";
import { Ask, Btn, Note, Quiet, Say, Sheet } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Wrong, tell } from "../../kit/ui";
import { useDo, type Locked, type StartCode } from "./office";

/** The start code of a person, shown this once. No e-mail goes out from this platform yet, so the office hands it over itself, and the page says so. */
export function CodeSheet({ made, title, onClose }: { made: StartCode; title: string; onClose: () => void }) {
  const { t, date } = useTexts();
  const copy = () => navigator.clipboard.writeText(`${made.login}\n${made.code}`).then(() => tell(t("sm.acc.copied")));
  return (
    <Sheet title={title} sub={made.name} onClose={onClose} foot={<><Btn icon="clip" onClick={copy}>{t("sm.acc.copy")}</Btn><Btn kind="primary" onClick={onClose}>{t("sm.acc.done")}</Btn></>}>
      <dl className="sm-code">
        <div><dt>{t("sm.acc.login")}</dt><dd dir="ltr">{made.login}</dd></div>
        <div><dt>{t("sm.acc.code")}</dt><dd dir="ltr" className="is-code">{made.code}</dd></div>
      </dl>
      <Quiet>{t("sm.acc.hand_over", { day: date(made.until, { day: "numeric", month: "long" }) })}</Quiet>
    </Sheet>
  );
}

/** Password and access of one person: a new start code, a stop at once (a stolen phone, a password that somebody saw), and the end of the access. */
export function Access({ person, name, onCode, onGone }: { person: string; name: string; onCode: (made: StartCode) => void; onGone: () => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo(), [ask, setAsk] = useState<"" | "stop" | "end">(""), [stopped, setStopped] = useState(false);
  const code = () => run(async () => onCode(await call<StartCode>("POST", `/people/accounts/${person}/start`)));
  const end = () => run(() => call("POST", `/masters/people/${person}/left`, { on: new Date().toLocaleDateString("sv") })).then((ok) => (setAsk(""), ok && (tell(t("sm.acc.ended", { name })), onGone())));
  const stop = () => run(() => call("POST", `/people/accounts/${person}/stop`)).then((ok) => (setAsk(""), setStopped(!!ok)));
  return (
    <>
      <Wrong error={wrong} />
      <div className="sf-row sf-row--wrap">
        <Btn icon="key" busy={busy} onClick={code}>{t("sm.acc.new_code")}</Btn>
        <Btn icon="lock" busy={busy} disabled={stopped} onClick={() => setAsk("stop")}>{t("sm.acc.stop")}</Btn>
        <Btn kind="warn" onClick={() => setAsk("end")}>{t("sm.acc.end")}</Btn>
      </div>
      <div role="status">{stopped && <Say kind="warn" icon="lock">{t("sm.acc.stopped", { name })}</Say>}</div>
      {ask === "stop" && <Ask title={t("sm.acc.stop_ask", { name })} yes={t("sm.acc.stop_yes")} onYes={stop} onClose={() => setAsk("")}>{t("sm.acc.stop_what")}</Ask>}
      {ask === "end" && <Ask title={t("sm.acc.end_ask", { name })} yes={t("sm.acc.end")} onYes={end} onClose={() => setAsk("")}>{t("sm.acc.end_what")}</Ask>}
    </>
  );
}

/** Canvas "SmTeacherLocked": the office lets somebody try again at once. */
export function LockedNote({ locked, done }: { locked: Locked; done: () => void }) {
  const { t } = useTexts(), { busy, wrong, run } = useDo();
  const unlock = () => run(() => call("POST", `/people/accounts/${locked.id}/unlock`)).then((ok) => ok && (tell(t("sm.unlocked", { name: locked.name })), done()));
  return (
    <>
      <Note kind="bad" icon="lock" title={t("sm.acc.locked")} act={<Btn small busy={busy} onClick={unlock}>{t("sm.act.unlock")}</Btn>}>{t("sm.acc.locked_why", { n: Math.max(1, Math.ceil(locked.wait / 60)) })}</Note>
      <Wrong error={wrong} />
    </>
  );
}
