import { useEffect, useRef, useState, type ReactNode } from "react";
import { useCall, type Refused } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import { scrollStop } from "../../kit/focus";
import { Offered } from "../../kit/offers";
import type { Me } from "../../kit/pages";
import { Badge, Btn, Face, Ic, Line, Lines, None, Note, OnOff, scene } from "../../kit/simple";
import { moreTime } from "../../kit/parts";
import { useTexts } from "../../kit/texts";
import { Wrong } from "../../kit/ui";
import { forget, keep, mine, onKept, useLine } from "../box/offers";
import { clockNow, Practice, stepAt, type Lesson, type Script, type Session } from "../classroom/offers";
import { Answer, Asked } from "./Answer";
import { CaptionLook, useHelp } from "./Help";
import { keepThing } from "./kept";
import { ready, type Draft, type Item } from "./paper";
import { useVoice } from "./voice";
import { InWriting, linesOf, piecesOf, Walk } from "./Written";

/** What stands beside the picture (on a phone below it). */
export function Side({ title, foot, onClose, children }: { title: string; foot?: ReactNode; onClose: () => void; children: ReactNode }) {
  const { t } = useTexts();
  const head = useRef<HTMLHeadingElement>(null);
  useEffect(() => head.current?.focus({ preventScroll: true }), [title]);
  return (
    <aside className="st-side" aria-label={title} onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div className="st-side__head"><h2 className="sf-h2" ref={head} tabIndex={-1}>{title}</h2><Btn kind="ghost" icon="close" label={t("kit.close")} onClick={onClose} /></div>
      <div className="st-side__body" ref={scrollStop}>{children}</div>
      {foot && <div className="st-side__foot">{foot}</div>}
    </aside>
  );
}

/** How much of the lesson he has said by now. */
const soFar = (lesson: Lesson, script: Script) => (lesson.state === "ended" ? script.steps.length : stepAt(script.steps, clockNow(lesson.clock, lesson.since, script.length).t) + 1);
/** The pieces of the lesson until now. They grow while the panel is open. */
function usePieces(lesson: Lesson) {
  const { script } = lesson;
  const [most, setMost] = useState(() => (script ? soFar(lesson, script) : 0));
  const now = useRef(lesson);
  now.current = lesson;
  useEffect(() => {
    const i = setInterval(() => now.current.script && setMost(soFar(now.current, now.current.script)), 1500);
    return () => clearInterval(i);
  }, []);
  return script && lesson.state !== "planned" ? piecesOf(linesOf(script, most)) : [];
}
function NoWords() {
  const { t } = useTexts();
  return <None icon="text" title={t("st.text.none")} />;
}

export function StepsPanel({ lesson, onClose }: { lesson: Lesson; onClose: () => void }) {
  const { t } = useTexts();
  const pieces = usePieces(lesson);
  return <Side title={t("st.more.steps")} onClose={onClose}>{pieces.length ? <Walk pieces={pieces} first={pieces.length - 1} end={t("st.walk.got")} onEnd={onClose} /> : <NoWords />}</Side>;
}

export function TextPanel({ me, lesson, session, onClose }: { me: Me; lesson: Lesson; session: Session; onClose: () => void }) {
  const { t } = useTexts();
  const [kept, setKept] = useState(false);
  const pieces = usePieces(lesson), script = lesson.script;
  const keep = () => {
    if (script && session.lesson_id) setKept(keepThing(me.uid, { id: session.lesson_id, title: session.lesson_title, subject: "", language: script.language, direction: script.direction, teacher: "", day: new Date().toISOString().slice(0, 10), steps: linesOf(script, soFar(lesson, script)) }));
  };
  return (
    <Side title={t("st.text.title")} onClose={onClose} foot={pieces.length > 0 && session.lesson_id && <Btn kind="primary" icon={kept ? "check" : "download"} round wide onClick={kept ? onClose : keep}>{t(kept ? "st.walk.got" : "st.text.keep")}</Btn>}>
      {pieces.length ? <InWriting pieces={pieces} /> : <NoWords />}
      {kept && <Note kind="good" title={t("st.text.kept")} />}
    </Side>
  );
}

const IDEAS = ["slowly", "example", "meaning"];
/** Canvas "StType". The suggestions only fill the field: the student sends it. */
export function TypePanel({ send, onClose }: { send: (text: string) => Promise<boolean>; onClose: () => void }) {
  const { t } = useTexts();
  const [text, setText] = useState(""), [busy, setBusy] = useState(false);
  const go = async () => {
    if (!text.trim() || busy) return;
    setBusy(true);
    if (!(await send(text.trim()))) setBusy(false);
  };
  return (
    <Side title={t("st.type.title")} onClose={onClose} foot={<Btn kind="primary" after="next" round wide disabled={!text.trim()} aria-disabled={busy || undefined} onClick={() => void go()}>{t("st.send")}</Btn>}>
      <textarea className="uav-input st-area" aria-label={t("st.type.label")} placeholder={t("st.type.place")} value={text} maxLength={500} dir="auto" onChange={(e) => setText(e.target.value)} />
      <div className="st-ideas">{IDEAS.map((k) => <button key={k} type="button" onClick={() => setText(t(`st.type.${k}`))}>{t(`st.type.${k}`)}</button>)}</div>
    </Side>
  );
}

/** What a picture card says, and which picture of module 2 it is. "" opens the field to write. */
const CARDS: [string, IcName, string][] = [["again", "repeat", "again"], ["lost", "help", "not_understood"], ["example", "bulb", "example"], ["fast", "speed", "slower"], ["help", "teacher", "help"], ["question", "hand", ""]];
export function CardsPanel({ ask, write, onClose }: { ask: (picture: string) => void; write: () => void; onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Side title={t("st.cards.title")} onClose={onClose}>
      <div className="st-cards">{CARDS.map(([key, icon, picture]) => <button key={key} type="button" data-card={key} onClick={() => (picture ? ask(picture) : write())}><Ic name={icon} size={40} />{t(`st.cards.${key}`)}</button>)}</div>
    </Side>
  );
}

export function CaptionsPanel({ onClose }: { onClose: () => void }) {
  const { t } = useTexts();
  const { settings: s, caption } = useHelp();
  return <Side title={t("st.cap.title")} onClose={onClose}><OnOff name={t("st.cap.show")} on={s.captions.on} set={(on) => caption({ on })} /><CaptionLook /></Side>;
}

/** Canvas "StPeople". Other students are only a number here: a student never sees a list of the others. */
export function PeoplePanel({ me, lesson, session, camera, onClose }: { me: Me; lesson: Lesson; session: Session; camera: number; onClose: () => void }) {
  const { t } = useTexts();
  const { data } = useCall<Session>(`/classroom/sessions/${session.id}`), now = data ?? session;
  return (
    <Side title={t("st.people.title")} onClose={onClose}>
      <Lines>
        <Line lead={<Face name={session.avatar_name} size={56} picture={scene("face")} />} name={session.avatar_name} sub={t("st.people.ai")} />
        <Line lead={<Badge icon="teacher" size={56} />} name={t("st.teacher")} sub={t("st.people.teacher")} />
        <Line lead={<Badge icon="users" size={56} kind="info" />} name={t("st.people.class")} sub={t("st.people.here", { n: now.present, of: now.students })} />
        <Line lead={<Face name={me.name} size={56} />} name={t("st.you")} sub={t("st.people.camera")} />
      </Lines>
      <Offered name="camera.Sign" session={session.id} turn={camera} more />
      <Practice script={lesson.script} />
    </Side>
  );
}

/** Canvas "StCam", as it really is: no picture of a student is sent anywhere, so there is nothing to switch on. */
export function CameraPanel({ me, session, camera, onClose }: { me: Me; session: Session; camera: number; onClose: () => void }) {
  const { t } = useTexts();
  return (
    <Side title={t("st.camera.title")} onClose={onClose}>
      <div className="st-cam"><Face name={me.name} size={112} /><b className="sf-h2">{t("st.camera.off")}</b><p className="sf-quiet">{t("st.camera.why")}</p></div>
      <Offered name="camera.Sign" session={session.id} turn={camera} more />
    </Side>
  );
}

/** A question of the quiz as the class gets it from the teacher (module 5, without its key). */
interface Sent extends Pick<Item, "id" | "n" | "kind" | "text" | "body" | "marks"> {
  quiz: string;
  of: number;
  language: string;
}
/** The same large answers as in a quiz at home. The answer is kept on this device first and then sent, as at home: a line that breaks, a closed window or a page that is loaded again
 * loses nothing. "Sent" stays for a moment, longer for a student with more time (module 8); "kept" stays until it has arrived or the student goes on. */
export function QuizPanel({ me, question, onDone, onClose }: { me: Me; question: unknown; onDone: () => void; onClose: () => void }) {
  const { t, language } = useTexts();
  const q = question as Sent, [draft, setDraft] = useState<Draft>({ given: {}, way: "text" }), [sent, setSent] = useState<"" | "way" | "kept" | "there">(""), [wrong, setWrong] = useState<Refused>();
  const voice = useVoice(q.language), item: Item = { ...q, body: q.body ?? {}, topic: {}, source: "" }, path = `/learning/quizzes/${q.quiz}/answers`, line = useLine();
  const gave = useRef(false);
  const look = async () => {
    const here = (await mine(me.uid, "learning")).find((k) => k.question === q.id && k.call === path);
    if (here?.refused && here.refused !== "answered") (setSent(""), setWrong({ status: 409, problem: { code: here.refused, say: here.say ?? "", do: "" } } as Refused), await forget(here.id)); // it can be given again
    else if (here?.refused) (await forget(here.id), setSent("there")); // from the other page of this student
    else if (here) (gave.current = true), setSent(here.waited ? "kept" : "way");
    else if (gave.current) setSent("there");
  };
  useEffect(() => (void look(), onKept(() => void look())), [q.id]); // loaded again in a cut: the answer that waits here is not asked for a second time
  useEffect(() => {
    const factor = moreTime();
    if (sent !== "there" || factor === null) return;
    const i = setTimeout(onDone, 1500 * factor);
    return () => clearTimeout(i);
  }, [sent]);
  const send = async () => {
    gave.current = true;
    setWrong(undefined);
    await keep(me, { to: "learning", call: path, question: q.id, answer: { question_id: q.id, ...draft, language } });
    await look();
  };
  const waits = sent === "kept" || (sent === "way" && line.mode === "offline");
  return (
    <Side title={t("st.quiz.now")} onClose={onClose} foot={sent ? undefined : <Btn kind="primary" round wide large disabled={!ready(item, draft.given)} onClick={() => void send()}>{t("st.send")}</Btn>}>
      <Asked text={q.text} />
      {waits ? <None icon="download" title={t("st.quiz.kept")}>{t("st.quiz.kept_more")}</None> : sent ? <None icon="ok" title={t("st.quiz.sent")}>{t("st.quiz.sent_more")}</None> : <Answer item={item} draft={draft} put={setDraft} voice={voice} />}
      <Wrong error={wrong} />
    </Side>
  );
}
