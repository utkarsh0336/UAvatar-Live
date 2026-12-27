import { useEffect, useRef, useState } from "react";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Button, Dialog, Notice, tell } from "../../kit/ui";
import { leaving, start, useLine } from "./line";
import "./box.css";

/**
 * What module 9 offers to the pages of the others (docs/school/CONTRACTS.md).
 *
 * `<Offered name="box.Line" me={me} />` in the header of every page: the sign online, weak or offline with what still waits. It also starts the watching
 * of the line and the sending of what was kept, on every page. A practised cut is called practice, on every page.
 *
 * `<Offered name="box.SignOut" leave={leave} />` in the header: the button "Sign out"; when answers still wait on this device it says so first.
 * `<Offered name="box.Left" />` on the sign-in page: how many answers wait on this device for their person.
 *
 * `keep(me, { to: "learning", question, answer, session_id, call })`: an answer is kept on this device at once and sent when the line is there: with `call` to
 * that call of the module itself (`answer` is its body), without it to `take_answer(c, me, item)` in the offers.py of the module `to`.
 */
export { forget, keep, mine, onKept, useLine } from "./line";

export function Line({ me }: { me?: Me }) {
  const { t, date } = useTexts();
  const line = useLine();
  useEffect(() => start(me && { uid: me.uid, roles: me.roles }), [me]);
  const own = me?.roles.some((r) => r === "teacher" || r === "school_admin"), whose = own ? "teacher" : me?.roles.includes("student") ? "you" : "anyone"; // only a student has answers of his own
  const there = own ? "/box" : me?.roles.includes("student") ? "/box/answers" : "";
  // the teacher is told when important things stop or come back (PDF A5); the first mode of the page is no change
  const now = `${line.practice && "practice_"}${line.mode}`, seen = useRef(now);
  useEffect(() => {
    if (seen.current !== now && own) tell(t(seen.current.startsWith("practice_") && !line.practice ? "box.told.practice_over" : `box.told.${now}`), line.mode === "online" || line.practice ? "good" : "bad");
    seen.current = now;
  }, [now, own, t, line.mode, line.practice]);
  // what had waited has arrived: said on every page, wherever the person looks at that moment
  const came = line.arrived && !line.arrived.old ? line.arrived : undefined, said = useRef(came?.at);
  useEffect(() => {
    if (came && said.current !== came.at) tell(t("box.device.arrived", { n: came.n, time: date(new Date(came.at), { timeStyle: "short" }) }), "good");
    said.current = came?.at;
  }, [came, t, date]);
  const more = line.waiting ? t("box.sign.waiting", { n: line.waiting }) : "", mode = t(`box.mode.${line.mode}`);
  const inside = (
    <>
      <span className="box-dot" aria-hidden="true" />
      <span className="ks-hidden">{t("box.sign.label")}: </span>
      <span className="box-sign__word">{line.practice ? t("box.practice.as", { mode }) : mode}</span>
      <span className="box-sign__short">{line.practice ? t("box.short.practice") : t(`box.short.${line.mode}`)}</span>
      {more && <span className="box-sign__more"> · {more}</span>}
    </>
  );
  const props = {
    className: `box-sign box-sign--${line.mode} ${line.practice ? "box-sign--practice" : ""} ${line.checking ? "box-sign--checking" : ""}`,
    title: line.practice ? t("box.practice.only") : line.checking ? t("box.checking") : t(`box.${whose}.${line.mode}`),
  };
  return (
    <span role="status" className="box-sign__place">
      {there ? <a href={link(there)} {...props}>{inside}</a> : <span {...props}>{inside}</span>}
    </span>
  );
}

export function SignOut({ leave }: { leave: () => Promise<void> }) {
  const { t } = useTexts();
  const line = useLine();
  const [asking, setAsking] = useState(false);
  const go = async () => {
    await leaving();
    await leave();
  };
  return (
    <>
      <Button kind="ghost" small onClick={() => (line.waiting ? setAsking(true) : go())}>{t("kit.sign_out")}</Button>
      <Dialog open={asking} title={t("box.leave.title", { n: line.waiting })} onClose={() => setAsking(false)}>
        <p className="box-leave">{t("box.leave.text")}</p>
        <div className="ks-row">
          <Button kind="primary" onClick={() => setAsking(false)} data-first>{t("box.leave.stay")}</Button>
          <Button onClick={go}>{t("box.leave.go")}</Button>
        </div>
      </Dialog>
    </>
  );
}

export function Left() {
  const { t } = useTexts();
  const line = useLine();
  return line.others ? <Notice kind="info" title={t("box.left", { n: line.others })}><p>{t("box.left_more")}</p></Notice> : null;
}
