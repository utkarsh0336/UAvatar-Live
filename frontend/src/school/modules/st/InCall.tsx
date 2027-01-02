import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Btn, Ic, Line, Lines, None, OnOff, Say } from "../../kit/simple";
import { moreTime } from "../../kit/parts";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { clockNow, fileOf, Recorder, sendSound, stepAt, type Asked, type Lesson, type Script, type Step } from "../classroom/offers";
import { Side } from "./Panels";
import { useVoice } from "./voice";
import { linesOf, piecesOf, Walk } from "./Written";

/** The parts of the call that belong to the lesson itself: his question to the class, every step again with his voice, and the student's own questions. */

/** What he says to this student about the answer (school/modules/classroom/answers.py). */
interface Told {
  step: string;
  text: string;
  right: boolean | null;
  said: string;
}
/** So long after his question an answer still fits, in seconds of the lesson. */
const LATE = 1.2;
/** His question to the class that can be answered now. */
function asked(lesson: Lesson): Step | null {
  const { script, state } = lesson;
  if (!script || (state !== "running" && state !== "paused")) return null;
  const { t } = clockNow(lesson.clock, lesson.since, script.length), steps = script.steps;
  let i = stepAt(steps, t);
  while (i >= 0 && steps[i].event !== "ask.class") i--;
  const step = steps[i], next = steps[i + 1];
  return step?.answer && (!next || t < next.start + LATE) ? step : null;
}

/** He has asked the class something: the student answers with a choice, in writing or by voice. He waits for it once; how it was only this student reads. `mic`: another recording runs. */
export function HisQuestion({ id, lesson, mic, onOpen }: { id: string; lesson: Lesson; mic: boolean; onOpen: (open: boolean) => void }) {
  const { t } = useTexts();
  const [step, setStep] = useState<Step | null>(null), [open, setOpen] = useState(false), [words, setWords] = useState(""), [told, setTold] = useState<Told>(), [note, setNote] = useState("");
  const [busy, setBusy] = useState(false), [voice, setVoice] = useState<"" | "opening" | "open" | "sending">(""), recorder = useRef<Recorder | null>(null), finish = useRef(async () => {}), now = useRef(lesson);
  now.current = lesson;
  useEffect(() => {
    const i = setInterval(() => setStep(asked(now.current)), 200);
    return () => (clearInterval(i), void recorder.current?.stop());
  }, []);
  // the field stays as long as the student writes or reads what he said, also when he has gone on
  const kept = useRef<Step | null>(null);
  if (step) kept.current = step;
  const mine = step ?? (open || voice || told ? kept.current : null), key = mine?.id;
  useEffect(() => (setTold(undefined), setWords(""), setNote(""), setOpen(false)), [key]);
  useEffect(() => {
    const factor = moreTime(); // it stays longer for a student with more time (module 8)
    if ((!told && !note) || factor === null) return;
    const i = setTimeout(() => (setTold(undefined), setNote("")), 7000 * factor);
    return () => clearTimeout(i);
  }, [told, note]);
  useEffect(() => onOpen(!!mine), [!!mine, onOpen]);
  // a screen reader says that there is something to answer, with what can be chosen, and then how it was: in a place that is always there
  const aloud = <p className="ks-hidden" role="status">{mine && !mic && (note || told?.said || [t("st.answer.title"), mine.answer!.choices.join(comma())].filter(Boolean).join(": "))}</p>;
  if (!mine || mic) return aloud;
  const wait = () => void call("POST", `/classroom/sessions/${id}/answering`, { step: mine.id }).catch(() => undefined);
  const took = (a: Told) => (setTold(a), setOpen(false), setWords(""), setNote(""));
  const no = (e: Refused | Error) => setNote(t("problem" in e && e.problem.code === "not_now" ? "st.answer.late" : "problem" in e && e.problem.code === "not_heard" ? "st.answer.unclear" : "problem" in e && e.problem.code === "no_voice_yes" ? "st.answer.no_voice" : "st.said.again"));
  const send = (way: "text" | "choice", text: string) => (setBusy(true), void call<Told>("POST", `/classroom/sessions/${id}/answers`, { step: mine.id, way, text }).then(took, no).finally(() => setBusy(false)));
  const speak = async () => {
    if (voice === "opening" || voice === "sending") return;
    if (voice === "open") {
      const r = recorder.current!;
      recorder.current = null;
      setVoice("sending");
      const sound = await r.stop();
      await (sound.length < 3200 ? Promise.reject(new Error("short")) : sendSound<Told>(`/classroom/sessions/${id}/answers-voice?step=${encodeURIComponent(mine.id)}`, sound)).then(took, no);
      return setVoice("");
    }
    setVoice("opening");
    wait();
    const r = new Recorder((what) => what !== "speaks" && void finish.current());
    await r.start().then(() => ((recorder.current = r), setVoice("open")), () => (setVoice(""), setNote(t("st.said.no_mic")), setOpen(true)));
  };
  finish.current = speak;
  const write = (e: FormEvent) => (e.preventDefault(), words.trim() && send("text", words.trim()));
  const again = told?.right === false && step;
  if (told && !again) return <>{aloud}<p className="st-answer"><Say kind={told.right ? "good" : "info"}><span dir="auto">{told.said}</span></Say></p></>;
  return (
    <>{aloud}<div className="st-answer" role="group" aria-label={t("st.answer.title")} aria-busy={busy || voice === "sending"}>
      <b dir="auto">{note || told?.said || t("st.answer.title")}</b>
      {open ? (
        <form onSubmit={write}>
          <input className="uav-input" autoFocus aria-label={t("st.answer.title")} value={words} maxLength={300} dir="auto" onChange={(e) => setWords(e.target.value)} />
          <Btn type="submit" kind="primary" round disabled={busy || !words.trim()}>{t("st.send")}</Btn>
        </form>
      ) : (
        <span className="st-answer__ways">
          {voice === "" && mine.answer!.choices.map((c) => <Btn key={c} round disabled={busy} onClick={() => send("choice", c)}><bdi dir="ltr">{c}</bdi></Btn>)}
          {voice === "" && <Btn round icon="type" label={t("st.answer.write")} onClick={() => (setOpen(true), wait())}>{mine.answer!.choices.length ? undefined : t("st.answer.write")}</Btn>}
          {lesson.script?.teacher.hears && <Btn round kind={voice === "open" ? "primary" : "line"} icon={voice === "open" ? "check" : "mic"} label={t(voice === "open" ? "st.call.done" : "st.answer.speak")} disabled={voice === "opening" || voice === "sending"} onClick={() => void speak()}>{voice === "open" ? t("st.call.done") : undefined}</Btn>}
        </span>
      )}
    </div></>
  );
}

const SLOW = "uav-st-slow"; // this student wants his voice slower, on this device only
/** How quickly this device plays what is heard again. The choice of module 8 (slower speech) is the beginning. */
const speed = (slow: boolean) => (slow ? 0.75 : Math.min(1, Number(document.documentElement.dataset.speech) || 1));

/** Every step of the lesson again, with his own voice and as often as the student likes. The class goes on meanwhile; its sound is quiet here (`alone`) until he has finished. */
export function StepsAgain({ id, lesson, alone, onClose }: { id: string; lesson: Lesson; alone: (on: boolean) => void; onClose: () => void }) {
  const { t } = useTexts(), script = lesson.script;
  const so = (s: Script) => (lesson.state === "ended" ? s.steps.length : stepAt(s.steps, clockNow(lesson.clock, lesson.since, s.length).t) + 1);
  const [most, setMost] = useState(() => (script ? so(script) : 0)), now = useRef(so);
  now.current = so;
  useEffect(() => {
    const i = setInterval(() => script && setMost(now.current(script)), 1500);
    return () => clearInterval(i);
  }, [script]);
  const pieces = useMemo(() => (script && lesson.state !== "planned" ? piecesOf(linesOf(script, most)) : []), [script, most, lesson.state]);
  const own = useVoice(script?.language ?? "en"), sound = useRef<HTMLAudioElement | null>(null), turn = useRef(0);
  const [slow, setSlow] = useState(() => localStorage.getItem(SLOW) === "on");
  const quiet = useCallback(() => {
    turn.current++;
    sound.current?.pause();
    alone(false);
  }, [alone]);
  useEffect(() => quiet, [quiet]);
  const set = (on: boolean) => {
    setSlow(on);
    localStorage.setItem(SLOW, on ? "on" : "off");
    if (sound.current) sound.current.playbackRate = speed(on);
  };
  const files = (says: string[]) => says.map((s) => script?.steps.find((x) => x.say === s && x.audio)?.audio ?? "");
  const hear = async (says: string[]) => {
    quiet();
    const mine = turn.current;
    alone(true);
    for (const path of files(says)) {
      const url = path && (await fileOf(id, path));
      if (turn.current !== mine) return;
      if (!url) continue;
      const a = (sound.current = new Audio(url));
      a.defaultPlaybackRate = a.playbackRate = speed(localStorage.getItem(SLOW) === "on");
      await new Promise<void>((done) => {
        a.onended = a.onerror = a.onpause = () => done();
        void a.play().catch(() => done());
      });
      if (turn.current !== mine) return;
    }
    alone(false);
  };
  const his = pieces.some((p) => files(p.says).some(Boolean));
  const say = (text: string) => {
    const piece = pieces.find((p) => p.says.join(" ") === text);
    if (piece && files(piece.says).some(Boolean)) void hear(piece.says);
    else own.say(text);
  };
  return (
    <Side title={t("st.more.steps")} onClose={onClose}>
      {pieces.length ? <Walk pieces={pieces} first={pieces.length - 1} say={his || own.reads ? say : undefined} end={t("st.walk.got")} onEnd={onClose} /> : <None icon="text" title={t("st.text.none")} />}
      {his && pieces.length > 0 && <OnOff icon="speed" name={t("st.again.slow")} on={slow} set={set} />}
    </Side>
  );
}

/** The student's own questions in this lesson, with what he answered or where they are now. Nobody else in the class sees them. */
export function MyQuestions({ id, name, turn, onClose }: { id: string; name: string; turn: number; onClose: () => void }) {
  const { t } = useTexts(), { data, error, again } = useCall<Asked[]>(`/classroom/sessions/${id}/my-questions`);
  useEffect(() => void (turn && again()), [turn, again]);
  const fate = (q: Asked) => (q.state === "answered" && q.proposal.length ? q.proposal.join(" ") : q.state === "answered" || q.state === "done" ? t("st.mine.said") : q.state === "skipped" ? t("st.mine.teacher") : t("st.said.teacher"));
  return (
    <Side title={t("st.mine.title")} onClose={onClose}>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (data.length ? <Lines>{[...data].reverse().map((q) => <Line key={q.id} lead={<Ic name="chat" size={22} weight={1.9} />} name={q.text || (q.picture ? t(`classroom.picture.${q.picture}`) : t("st.mine.spoken"))} sub={q.own?.length ? <span lang={q.own_language} dir="auto">{q.own.join(" ")}</span> : fate(q)} />)}</Lines> : <None icon="chat" title={t("st.mine.none")}>{t("st.mine.none_sub", { name })}</None>)}
    </Side>
  );
}
