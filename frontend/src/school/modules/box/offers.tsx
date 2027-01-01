import { useEffect, useRef, useState } from "react";
import { standIn } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { Ic } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Button, Dialog, Notice, tell } from "../../kit/ui";
import { clockNow, type Lesson } from "../classroom/offers";
import { loadAhead, type Ahead } from "./ahead";
import { load, remember, type Loaded } from "./lesson";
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
 *
 * `inClass(me, session, "hand", { up: true }, "/classroom/sessions/…/hand")`: what a student does in a running class. The call goes first; without an answer the piece is kept
 * and arrives once. It gives back what the class said, or undefined: kept.
 * `<Offered name="box.Ahead" me={me} />` on the pages with a student's quizzes and lessons: what of them lies on this device for when there is no internet.
 * `<Offered name="box.Class" me={me} lesson={lesson} />` on a page without the header (the call of the student, the big screen): see Class below.
 */
export { forget, inClass, keep, mine, onKept, useLine } from "./line";

export function Line({ me }: { me?: Me }) {
  const { t, date } = useTexts();
  const line = useLine();
  useEffect(() => start(me && { uid: me.uid, roles: me.roles }), [me]);
  useAhead(me, line.mode === "online" && !line.practice);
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

/**
 * For a page without the header, while a class is open. It watches the line there too (also after a reload), loads the lesson with his voice and his pictures onto this device while the
 * line is good, keeps the clock of the lesson beside it, and says in one line what happens when there is no internet. With a good line and nothing waiting it shows nothing.
 */
export function Class({ me, lesson }: { me: Me; lesson?: Lesson }) {
  const { t } = useTexts();
  const line = useLine(), { uid, roles } = me, teaches = roles.includes("teacher");
  useEffect(() => start({ uid, roles }), [uid]);
  useLoaded(lesson);
  const [back, setBack] = useState(0), came = line.arrived && !line.arrived.old ? line.arrived.at : 0;
  useEffect(() => {
    if (!came) return;
    setBack(came);
    const i = setTimeout(() => setBack(0), 6000);
    return () => clearTimeout(i);
  }, [came]);
  const says = line.mode === "offline" ? line.waiting ? t("box.class.kept_n", { n: line.waiting }) : t(`box.class.offline${teaches ? "_teacher" : ""}`) : line.waiting ? "" : back ? t("box.class.back") : line.mode === "weak" ? t("box.class.weak") : "";
  const waits = line.waiting && line.mode !== "offline" ? t("box.class.waiting", { n: line.waiting }) : "";
  return (
    <p role="status" className="box-class" data-mode={says || waits ? (line.mode === "online" && !waits ? "back" : line.mode) : undefined}>
      {(says || waits) && <><Ic name={line.mode === "offline" ? "wifioff" : line.mode === "online" && !waits ? "ok" : "wifi"} size={19} weight={2.1} /><span>{[says, waits].filter(Boolean).join(" ")}</span></>}
    </p>
  );
}

/** A student's quizzes and lessons in writing are loaded some seconds after a page is open, and again after half an hour, while the line is good. */
const ahead: { of: string; at: number; has?: Ahead; tell: Set<() => void> } = { of: "", at: 0, tell: new Set() };
function useAhead(me: Me | undefined, ready: boolean) {
  const uid = me?.roles.includes("student") ? me.uid : "";
  useEffect(() => {
    if (!uid || !ready) return;
    if (ahead.of !== uid) Object.assign(ahead, { of: uid, at: 0, has: undefined });
    const look = () => {
      if (Date.now() - ahead.at < 30 * 60_000) return;
      ahead.at = Date.now();
      void loadAhead(standIn.get()).then((has) => {
        if (ahead.of !== uid) return;
        if (has) ahead.has = has;
        else ahead.at = Date.now() - 29 * 60_000; // once more in a minute
        ahead.tell.forEach((f) => f());
      }, () => undefined);
    };
    const first = setTimeout(look, 4000), then = setInterval(look, 60_000);
    return () => (clearTimeout(first), clearInterval(then));
  }, [uid, ready]);
}
export function Ahead({ me }: { me: Me }) {
  const { t } = useTexts(), line = useLine(), [, again] = useState(0);
  useEffect(() => {
    const f = () => again((n) => n + 1);
    ahead.tell.add(f);
    return () => void ahead.tell.delete(f);
  }, []);
  const has = ahead.of === me.uid ? ahead.has : undefined, off = line.mode === "offline";
  if (!has && !off) return null;
  return <p role="status" className="sf-quiet box-ahead"><Ic name={off ? "wifioff" : "ok"} size={17} weight={2.1} /><span>{has ? t(off ? "box.ahead.now" : "box.ahead.have", { quizzes: has.quizzes, lessons: has.lessons }) : t("box.ahead.maybe")}</span></p>;
}

/** Keeps the lesson that is open on this device: its files one after the other while the line is good, and its clock whenever it changes. */
export function useLoaded(lesson?: Lesson): Loaded {
  const [loaded, setLoaded] = useState<Loaded>({ have: 0, of: 0 }), line = useLine(), now = useRef(lesson), ready = line.mode === "online" && !line.practice;
  now.current = lesson;
  const go = useRef(ready), session = lesson?.session, script = lesson?.script, kept = (session as { kept?: boolean } | undefined)?.kept;
  go.current = ready;
  useEffect(() => {
    if (!session || !script || !ready || kept) return;
    let here = true;
    const i = setTimeout(() => void load(session.id, script, standIn.get(), () => here && go.current, (l) => here && setLoaded(l)).catch(() => undefined), 2500); // first what the person waits for
    return () => ((here = false), clearTimeout(i));
  }, [session?.id, script, ready, kept]);
  const note = () => {
    const l = now.current;
    if (!l?.session || !l.script || l.state === "planned") return;
    const at = clockNow(l.clock, l.since, l.script.length);
    void remember({ ...l.session, state: l.state, muted: l.muted, clock: { t: at.t, playing: at.playing, wait: at.waiting ? Math.max(0, l.clock.wait - (performance.now() - l.since) / 1000) : 0 } }, standIn.get()).catch(() => undefined);
  };
  useEffect(note, [session, script, lesson?.state, lesson?.clock, lesson?.muted]);
  return loaded;
}

export { State } from "./State";
