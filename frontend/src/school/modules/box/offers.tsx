import { useEffect, useRef } from "react";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { tell } from "../../kit/ui";
import { start, useLine } from "./line";
import "./box.css";

/**
 * What module 9 offers to the pages of the others (docs/school/CONTRACTS.md).
 *
 * `<Offered name="box.Line" me={me} />` in the header of every page: the sign online, weak or offline with what still waits. It also starts the watching
 * of the line and the sending of what was kept, on every page.
 *
 * `keep(me, { to: "learning", question, answer, session_id })`: an answer is kept on this device at once and sent when the line is there; the service of the
 * module `to` stores it once by its id in `take_answer(c, me, item)` of its offers.py.
 */
export { keep, useLine } from "./line";

export function Line({ me }: { me?: Me }) {
  const { t } = useTexts();
  const line = useLine();
  useEffect(() => start(me && { uid: me.uid, roles: me.roles }), [me]);
  const own = me?.roles.some((r) => r === "teacher" || r === "school_admin");
  // the teacher is told when important things stop or come back (PDF A5); the first mode of the page is no change
  const seen = useRef(line.mode);
  useEffect(() => {
    if (seen.current !== line.mode && own) tell(t(`box.told.${line.mode}`), line.mode === "online" ? "good" : "bad");
    seen.current = line.mode;
  }, [line.mode, own, t]);
  const more = line.waiting ? t("box.sign.waiting", { n: line.waiting }) : "";
  const inside = (
    <>
      <span className="box-dot" aria-hidden="true" />
      <span className="ks-hidden">{t("box.sign.label")}: </span>
      <span className="box-sign__word">{t(`box.mode.${line.mode}`)}</span>
      <span className="box-sign__short">{t(`box.short.${line.mode}`)}</span>
      {more && <span className="box-sign__more"> · {more}</span>}
    </>
  );
  const props = { className: `box-sign box-sign--${line.mode}`, title: t(`box.you.${line.mode}`) };
  return (
    <span role="status" className="box-sign__place">
      {own ? <a href={link("/box")} {...props}>{inside}</a> : <span {...props}>{inside}</span>}
    </span>
  );
}
