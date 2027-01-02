import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type PointerEvent, type ReactNode } from "react";
import { call, oneByOne, useCall, type Refused } from "../../kit/api";
import { Offered } from "../../kit/offers";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { Ask, Badge, Btn, Chips, Count, Face, Fold, Ic, Line, Lines, None, Note, OnOff, Page, Quiet, Say, Sheet, Tag, Tile, type IcName } from "../../kit/simple";
import { comma, setLanguage, useTexts } from "../../kit/texts";
import { LANGUAGES, type Language } from "../../kit/texts-core";
import { Busy, tell, TextInput, Wrong } from "../../kit/ui";
import { clockNow, Practice, Recorder, sendVoice, Stage, useLesson, type Asked, type Script, type Session, type Written } from "../classroom/offers";
import { bigScreen, Finished, Helps, runs, shortNames, useAsked, useDay, type Ahead, type Today } from "./parts";
import { Assistant } from "./Assistant";

interface Member {
  person_id: string;
  name: string;
  family: string;
  seat: string;
  here: boolean;
  hand_up: boolean;
  hand_at: string | null;
  asked: number;
  answers: number;
}
interface Quiz {
  id: string;
  title: string;
  class_id: string;
  place: string;
  state: string;
  session_id: string | null;
  shown: number;
  questions: number;
}
/** What the class has answered to his last question (school/modules/classroom/answers.py). */
interface OfClass {
  step: string;
  question: string;
  here: number;
  right: number;
  not_yet: number;
  other: number;
  answers: { name: string; text: string; right: boolean | null }[];
}
const full = (p: Member) => `${p.name} ${p.family}`.trim();
type Open = "" | "questions" | "students" | "tell" | "ask" | "language" | "end" | "close" | "word" | "answers";

/** Canvas "TeLive": the lesson that runs now. Without one: what comes next. */
export function Live({ me }: { me: Me }) {
  const { t } = useTexts(), id = useAsked().get("id"), day = useDay();
  const now = useCall<Today>("/classroom/today"), ahead = useCall<Ahead>("/classroom/ahead");
  const live = id ?? now.data?.sessions.find(runs)?.id ?? now.data?.sessions.find((s) => s.state === "planned" && Math.abs(Date.now() - Date.parse(s.planned_at ?? "")) < 36e5)?.id;
  if (live) return <Lesson key={live} me={me} id={live} />;
  if (now.error) return <Wrong error={now.error} again={now.again} />;
  if (!now.data || !ahead.data) return <Busy />;
  const next = ahead.data.slots[0];
  return (
    <Page title={t("te.live")}>
      <div className="te-fill">
        <None icon="live" title={t("te.live.none")} act={<Btn kind="primary" icon="play" href="/te/setup">{t("te.live.begin")}</Btn>}>{next && t("te.live.next", { name: next.class_name, when: `${day(next.day)}${comma()}${next.at}` })}</None>
      </div>
    </Page>
  );
}

/** The teacher's side of one lesson: stop him, take the board, answer, see who asks. */
function Lesson({ me, id }: { me: Me; id: string }) {
  const { t, language } = useTexts();
  const [people, setPeople] = useState<Member[]>([]), [questions, setQuestions] = useState<Asked[]>([]);
  const [open, setOpen] = useState<Open>(""), shut = (what: Open) => () => setOpen((o) => (o === what ? "" : o)); // one window can open the next one
  const [one, setOne] = useState<Member>(), [speaker, setSpeaker] = useState<Member>(), [answers, setAnswers] = useState<OfClass | null>(null);
  const [wrong, setWrong] = useState<Refused>(), [camera, setCamera] = useState(0);
  const quizzes = useCall<Quiz[]>("/learning/quizzes");
  const loadPeople = useMemo(() => oneByOne(() => call<Member[]>("GET", `/classroom/sessions/${id}/people`).then(setPeople)), [id]);
  const loadQuestions = useMemo(() => oneByOne(() => call<Asked[]>("GET", `/classroom/sessions/${id}/questions`).then(setQuestions)), [id]);
  const loadAnswers = useMemo(() => oneByOne(() => call<OfClass | null>("GET", `/classroom/sessions/${id}/answers`).then(setAnswers)), [id]);
  useEffect(() => (loadPeople(), loadQuestions(), loadAnswers()), [loadPeople, loadQuestions, loadAnswers]);
  const lesson = useLesson(id, "console", (m) => {
    if (m.kind === "joined" || m.kind === "hand" || m.kind === "hands") loadPeople();
    if (m.kind === "question") (loadQuestions(), loadPeople());
    if (m.kind === "answered") (loadAnswers(), loadPeople());
    if (m.kind === "camera") setCamera((n) => n + 1);
    if (m.kind === "quiz") quizzes.again();
  });
  const s = lesson.session, state = lesson.state;
  const act = useCallback(async (...what: string[]) => {
    try {
      for (const w of what) await call("POST", `/classroom/sessions/${id}/do`, { what: w });
      setWrong(undefined);
      return true;
    } catch (e) {
      setWrong(e as Refused);
      return false;
    }
  }, [id]);
  // the keys of the lesson, as on the page of module 2: space stops him or lets him go on, Alt+M mutes, Alt+T takes over. A letter alone does nothing: who speaks to the computer says letters (WCAG 2.1.4)
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLElement && e.target.closest("input, textarea, select, dialog") || e.ctrlKey || e.metaKey || e.altKey !== (e.code !== "Space")) return;
      if (e.code === "Space" && !(e.target instanceof HTMLButtonElement) && (state === "running" || state === "paused")) (e.preventDefault(), void act(state === "running" ? "stop" : "go_on"));
      if (e.code === "KeyM") void act(lesson.muted ? "unmute" : "mute");
      if (e.code === "KeyT" && (state === "running" || state === "paused")) void act("take_over");
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [act, state, lesson.muted]);
  useEffect(() => void (state === "running" && (setSpeaker(undefined), setOpen((o) => (o === "word" ? "" : o)))), [state]);

  if (lesson.error) return <Page title={t("te.live")}><Wrong error={lesson.error} again={lesson.again} /><div><Btn href="/te">{t("te.classes")}</Btn></div></Page>;
  if (!s || !lesson.script) return <Busy />;
  const name = s.avatar_name;
  // a child in trouble comes before every other question, and the teacher is told at once: without a name and without the words, for somebody may look over the shoulder
  const waiting = questions.filter((q) => q.state === "waiting" || q.state === "not_sure").sort((a, b) => Number(b.note === "danger") - Number(a.note === "danger"));
  const look = waiting.some((q) => q.note === "danger") && open !== "questions" && <Note kind="bad" title={t("classroom.note.danger")} act={<Btn onClick={() => setOpen("questions")}>{t("te.live.questions")}</Btn>} />;
  const asked = <Questions open={open === "questions"} onClose={shut("questions")} waiting={waiting} unsure={lesson.script.not_sure.say} name={name} approval={s.approval} error={open === "questions" ? wrong : undefined}
    yes={state === "planned" || state === "taken_over" ? undefined : async (q) => { if (state === "running" || (await act("go_on"))) await decide(q, "yes"); }}
    self={async (q) => { if (state === "running") await act("stop"); await decide(q, q.state === "waiting" ? "skip" : "done"); }} setApproval={(on) => void act(on ? "approval_on" : "approval_off")} />;
  if (state === "ended") {
    return <Page title={t("te.live")} sub={`${s.class_name}${comma()}${s.lesson_title}`}>{look}{asked}<Tile className="te-grow"><Finished title={t("te.live.over")} act={<><Btn kind="primary" icon="chart" href="/te/reports">{t("te.live.how")}</Btn><Btn href="/te">{t("te.classes")}</Btn></>}>{t("te.live.over_sub")}</Finished></Tile></Page>;
  }
  const hands = people.filter((p) => p.hand_up).sort((a, b) => (a.hand_at ?? "").localeCompare(b.hand_at ?? ""));
  const quiz = quizzes.data?.find((q) => q.session_id === id && q.state === "open"), mine = state === "taken_over", off = mine && lesson.muted;
  const down = (p: Member) => call<Member[]>("POST", `/classroom/sessions/${id}/hands-down`, { person_id: p.person_id }).then(setPeople, setWrong);
  /** The student has the word: he is quiet until the teacher presses "Go on". */
  const letSpeak = async (p: Member) => {
    if (state === "running" && !(await act("stop"))) return;
    setSpeaker(p);
    setOne(undefined);
    setOpen("");
    if (p.hand_up) await down(p);
  };
  const decide = (q: Asked, what: "yes" | "skip" | "done") => call<Asked[]>("POST", `/classroom/sessions/${id}/questions/${q.id}`, { what }).then((all) => (setQuestions(all), setWrong(undefined)), setWrong);
  const inQuiz = (what: "next" | "close") => call("POST", `/learning/quizzes/${quiz!.id}/do`, { what }).then(() => quizzes.again(), setWrong);
  const back = () => void act(...(lesson.muted ? ["unmute"] : []), "give_back", "go_on");
  const shared = <><Key icon="chat" name={t("te.live.questions")} n={waiting.length} onClick={() => setOpen("questions")} /><Key icon="users" name={t("te.live.students")} onClick={() => setOpen("students")} /></>;
  return (
    <Page title={t("te.live")} sub={`${s.class_name}${comma()}${s.lesson_title}`} act={<>
      <Btn icon="globe" className="te-globe" label={t("te.live.language")} onClick={() => setOpen("language")} />
      <Btn icon="full" onClick={() => bigScreen().show(id)}>{t("te.live.screen")}</Btn>
      <Btn icon="stop" onClick={() => setOpen("end")}>{t("te.live.end")}</Btn>
    </>}>
      <div className="te-line"><Offered name="box.Class" me={me} lesson={lesson} /></div>
      <Offered name="online.Door" session={id} state={state} />
      <Wrong error={wrong} />
      {look}
      {/* what a screen reader says by itself: who raises a hand, how many ask, who answered. Each line only when it changes, never the seconds that run */}
      <div className="ks-hidden" role="status" aria-atomic="false">
        <p>{speaker && t("te.live.speaks", { name: speaker.name })}</p>
        <p>{hands[0] && t("te.live.hand", { name: full(hands[0]) })}</p>
        <p>{waiting.length > 0 && `${t("te.live.questions")}: ${t("kit.waits_n", { n: waiting.length })}`}</p>
        <p>{!!answers?.answers.length && t("te.live.answered", { n: answers.answers.length })}</p>
      </div>
      <div className="te-live">
        {mine ? <Slate id={id} script={lesson.script} upto={clockNow(lesson.clock, lesson.since, lesson.script.length).t} off={off} name={name} back={back}>{shared}</Slate> : (
          <>
            <div className="te-live__stage">
              {speaker && <div className="te-band"><Ic name="mic" size={26} weight={2} /><span><b>{t("te.live.speaks", { name: speaker.name })}</b><small>{t("te.live.waits", { name })}</small></span><Btn kind="soft" icon="sparkle" onClick={() => setOpen("word")}>{t("te.live.word_to", { name })}</Btn></div>}
              <Stage lesson={lesson} sound={false} small helper />
            </div>
            <div className="te-keys">
              {state === "planned" ? <Key kind="primary" icon="play" name={t("te.live.start")} onClick={() => void act("start")} /> : state === "running" ? <Key kind="primary" icon="pause" keys="Space" name={t("te.live.pause")} onClick={() => void act("stop")} /> : <Key kind="primary" icon="play" keys="Space" name={t("te.live.go_on")} onClick={() => void act("go_on")} />}
              {state !== "planned" && <><Key icon="hand" keys="Alt+T" name={t("te.live.take")} onClick={() => void act("take_over")} /><Key kind="stop" icon="power" name={t("te.live.stop")} onClick={() => void act("take_over", ...(lesson.muted ? [] : ["mute"]))} /></>}
              {shared}
            </div>
          </>
        )}
        {quiz ? (
          <Tile className="te-hand"><Badge icon="quiz" /><span className="te-now__t"><b>{t("te.live.quiz_n", { n: quiz.shown, of: quiz.questions })}</b><Quiet><span dir="auto">{quiz.title}</span></Quiet></span>
            <Btn kind="ghost" onClick={() => setOpen("close")}>{t("te.live.quiz_close")}</Btn>{quiz.shown < quiz.questions && <Btn kind="soft" icon={onward()} onClick={() => void inQuiz("next")}>{t("te.live.quiz_next")}</Btn>}</Tile>
        ) : state === "planned" ? (
          <Tile className="te-hand"><Badge icon="key" /><span className="te-now__t"><b>{t("te.live.code", { code: s.code })}</b><Quiet>{t("te.live.code_sub", { name })}</Quiet></span></Tile>
        ) : !hands.length && answers && answers.answers.length > 0 ? (
          <Tile onClick={() => setOpen("answers")} className="te-hand"><Badge icon="chat" /><span className="te-now__t"><b>{t("te.live.answered", { n: answers.answers.length })}</b><Quiet>{t("te.live.right", { n: answers.right })}</Quiet></span><Ic name="next" className="sf-go" /></Tile>
        ) : hands.length ? <HandUp p={hands[0]} more={hands.length - 1} later={() => void down(hands[0])} speak={() => void letSpeak(hands[0])} />
          : <Tile className="te-hand"><Badge icon="hand" /><span className="te-now__t"><b>{t("te.live.no_hand")}</b><Quiet>{t("te.here_of", { n: people.filter((p) => p.here).length, of: people.length })}</Quiet></span></Tile>}
        <Tile onClick={() => setOpen("tell")} disabled={mine || state === "planned"} className="te-tell"><Ic name="bulb" size={22} weight={2} /><b>{t("te.live.tell", { name })}</b></Tile>
      </div>
      {state !== "planned" && <Assistant id={id} turn={`${questions.length} ${waiting.length} ${answers?.answers.length ?? 0} ${answers?.step ?? ""}`} can={!mine && (state === "running" || state === "paused")} />}
      <Offered name="camera.Hands" session={id} turn={camera} />
      <a className="te-room" href={link("/camera")}><Ic name="eye" size={18} />{t("te.live.camera")}</a>

      {asked}
      <Students open={open === "students"} onClose={shut("students")} people={people} waiting={waiting} choose={setOne} />
      <Answers open={open === "answers"} onClose={shut("answers")} all={answers} />
      {open === "word" && speaker && <Word id={id} p={speaker} name={name} hears={!!lesson.script.teacher.hears} onClose={shut("word")} done={(q) => (setOpen(""), setSpeaker(undefined), tell(t(q.state === "answered" ? "te.live.word_answers" : "te.live.word_waits", { name }), q.state === "answered" ? "good" : "bad"))} />}
      <Student id={id} p={one && people.find((p) => p.person_id === one.person_id)} session={s} onClose={() => setOne(undefined)} speak={(p) => void letSpeak(p)} here={(p) => call<Member[]>("POST", `/classroom/sessions/${id}/here`, { person_id: p.person_id, way: "seat" }).then(setPeople, setWrong)} />
      <Tell id={id} open={open === "tell"} onClose={shut("tell")} name={name} muted={lesson.muted} slow={(lesson.clock.rate ?? 1) < 1} act={act} ask={() => setOpen("ask")} say={(text) => call("POST", `/classroom/sessions/${id}/say`, { text })} script={lesson.script} />
      <Sheet open={open === "ask"} title={t("te.live.ask")} sub={t("te.live.ask_sub")} onClose={shut("ask")} foot={<Btn icon="plus" href="/te/quizzes">{t("te.live.ask_new")}</Btn>}>
        <Ready quizzes={(quizzes.data ?? []).filter((q) => q.class_id === s.class_id && q.place === "class" && q.state === "ready")}
          give={(q) => call("POST", `/learning/quizzes/${q.id}/do`, { what: "open", session_id: id }).then(() => (quizzes.again(), setOpen(""), tell(t("te.live.ask_done"), "good")), (e: Refused) => tell(t(`problem.${e.problem.code}`)))} />
      </Sheet>
      <Sheet open={open === "language"} title={t("te.live.language")} sub={t("te.live.language_sub", { name, language: LANGUAGES.find((l) => l.code === lesson.script!.language)?.name ?? "" })} onClose={() => setOpen("")}>
        <Offered name="languages.ForClass" session={id} lesson={s.lesson_id} language={lesson.script.language} planned={state === "planned"} changed={lesson.again} />
        <Chips<Language> label={t("te.live.language")} value={language} options={LANGUAGES.map((l) => ({ value: l.code, label: <span lang={l.code}>{l.name}</span> }))} set={setLanguage} />
      </Sheet>
      <Ask open={open === "end"} title={t("te.live.end_ask")} yes={t("te.live.end")} no={t("te.live.end_no")} onYes={() => (setOpen(""), void act("end"))} onClose={() => setOpen("")}>{t("te.live.end_text")}</Ask>
      <Ask open={open === "close"} title={t("te.live.close_ask")} yes={t("te.live.quiz_close")} onYes={() => (setOpen(""), void inQuiz("close"))} onClose={() => setOpen("")}>{t("te.live.close_text")}</Ask>
    </Page>
  );
}

/** One large key of the lesson. */
/** The arrow that goes on: to the left where one reads from right to left. */
const onward = (): IcName => (document.documentElement.dir === "rtl" ? "left" : "right");
function Key({ icon, name, n, kind, on, keys, disabled, onClick }: { icon: IcName; name: string; n?: number; kind?: "primary" | "stop"; on?: boolean; keys?: string; disabled?: boolean; onClick: () => void }) {
  const { t } = useTexts();
  return <button type="button" className="te-key" data-kind={kind} aria-pressed={on} aria-keyshortcuts={keys} disabled={disabled} onClick={onClick}><Ic name={icon} size={24} weight={2} /><span>{name}</span>{!!n && <Count n={n} say={t("kit.waits_n", { n })} />}</button>;
}

/** Seconds, then minutes; it counts on by itself. */
function useSince(at: string | null | undefined) {
  const { t } = useTexts(), [, tick] = useState(0);
  useEffect(() => {
    const i = setInterval(() => tick((n) => n + 1), 5000);
    return () => clearInterval(i);
  }, []);
  const s = at ? Math.max(1, Math.round((Date.now() - Date.parse(at)) / 1000)) : 0;
  return !s ? "" : s < 60 ? t("te.live.seconds", { n: s }) : t("te.live.minutes", { n: Math.round(s / 60) });
}

function HandUp({ p, more, later, speak }: { p: Member; more: number; later: () => void; speak: () => void }) {
  const { t } = useTexts(), since = useSince(p.hand_at);
  return (
    <Tile className="te-hand">
      <Face name={full(p)} size={48} />
      <span className="te-now__t"><b dir="auto">{t("te.live.hand", { name: full(p) })}</b><Quiet>{since}{more > 0 && <>, {t("te.live.more", { n: more })}</>}</Quiet></span>
      <Btn kind="ghost" onClick={later}>{t("te.live.later")}</Btn><Btn kind="soft" icon="mic" onClick={speak}>{t("te.live.let", { name: p.name })}</Btn>
    </Tile>
  );
}

const LINES = 6;
/** Canvas "TeLiveYou" and "TeLiveOff": the teacher's own board. It begins with what he has written; the next steps of the lesson and the pen go on from there. */
function Slate({ id, script, upto, off, name, back, children }: { id: string; script: Script; upto: number; off: boolean; name: string; back: () => void; children: ReactNode }) {
  const { t } = useTexts();
  const lines = useMemo(() => script.steps.map((s) => ({ at: s.start, text: s.parts.map((p) => p.write).join("").trim() })).filter((l) => l.text), [script]);
  const [n, setN] = useState(() => lines.filter((l) => l.at <= upto).length), [from, setFrom] = useState(0);
  const [pen, setPen] = useState(false), [strokes, setStrokes] = useState<string[]>([]);
  // what the teacher types stands between the lines of the lesson: the way to the board for whoever cannot draw with a pen
  const [own, setOwn] = useState<{ at: number; text: string }[]>([]), [types, setTypes] = useState(false), [text, setText] = useState("");
  const box = useRef<HTMLDivElement>(null), drawing = useRef(false);
  const shown = [...lines.slice(from, n).map((l, i) => ({ at: from + i + 1, text: l.text })), ...own].sort((a, b) => a.at - b.at).slice(-LINES);
  // the big screen and the devices of the class show the same board, a moment later. It is kept nowhere
  const [there, setThere] = useState(false), words = JSON.stringify({ lines: shown.map((l) => l.text.slice(0, 120)), strokes: strokes.slice(-300) });
  useEffect(() => {
    const i = setTimeout(() => void call<Written>("PUT", `/classroom/sessions/${id}/board`, JSON.parse(words)).then(() => setThere(true), () => setThere(false)), 250);
    return () => clearTimeout(i);
  }, [id, words]);
  const point = (e: PointerEvent) => {
    const r = e.currentTarget.getBoundingClientRect();
    return `${Math.round(((e.clientX - r.left) / r.width) * 1600)} ${Math.round(((e.clientY - r.top) / r.height) * 900)}`;
  };
  const begin = (e: PointerEvent<SVGSVGElement>) => {
    if (!pen) return;
    drawing.current = true;
    e.currentTarget.setPointerCapture(e.pointerId);
    const p = point(e);
    setStrokes((all) => [...all, `M${p} L${p}`]);
  };
  const draw = (e: PointerEvent<SVGSVGElement>) => {
    if (!drawing.current) return;
    const p = point(e);
    setStrokes((all) => (all[all.length - 1].length > 5800 ? [...all, `M${p} L${p}`] : [...all.slice(0, -1), `${all[all.length - 1]} L${p}`]));
  };
  return (
    <>
      <div className="te-live__stage">
        <div className={`te-band${off ? " te-band--off" : ""}`} role="status">
          <Ic name={off ? "power" : "hand"} size={26} weight={2} />
          <span><b>{t(off ? "te.live.off" : "te.live.yours", { name })}</b><small>{t(there ? "te.live.board_all" : "te.live.board_here")}</small></span>
          <Btn icon="full" label={t("te.live.full")} onClick={() => void box.current?.requestFullscreen?.().catch(() => undefined)} />
          <Btn kind="primary" icon={off ? "play" : "undo"} onClick={back}>{t(off ? "te.live.again" : "te.live.give_back", { name })}</Btn>
        </div>
        <div className="te-slate" ref={box} data-pen={pen || undefined}>
          <div className="te-slate__lines" dir="ltr">{shown.map((l, i) => <span key={from + i + l.text} className={i === shown.length - 1 ? "is-gold" : undefined} dir="auto">{l.text}</span>)}</div>
          <svg viewBox="0 0 1600 900" preserveAspectRatio="none" role="img" aria-label={t("te.live.board")} data-freehand onPointerDown={begin} onPointerMove={draw} onPointerUp={() => (drawing.current = false)} onPointerCancel={() => (drawing.current = false)}>
            {strokes.map((d, i) => <path key={i} d={d} vectorEffect="non-scaling-stroke" />)}
          </svg>
          <Tag kind="dark" icon="teacher">{t("te.live.you")}</Tag>
        </div>
      </div>
      <div className="te-keys">
        <Key kind="primary" icon={onward()} name={t("te.live.step")} disabled={n >= lines.length} onClick={() => setN(n + 1)} />
        <Key icon="pen" name={t("te.live.pen")} on={pen} onClick={() => setPen(!pen)} />
        <Key icon="type" name={t("te.live.type")} onClick={() => setTypes(true)} />
        <Key icon="bin" name={t("te.live.clean")} onClick={() => (setFrom(n), setStrokes([]), setOwn([]))} />
        {children}
      </div>
      <Sheet open={types} title={t("te.live.type_title")} onClose={() => setTypes(false)} foot={<Btn kind="primary" type="submit" form="te-type" disabled={!text.trim()}>{t("te.live.type_put")}</Btn>}>
        <form id="te-type" onSubmit={(e) => (e.preventDefault(), setOwn([...own, { at: n + 0.5, text: text.trim() }]), setText(""), setTypes(false))}>
          <TextInput label={t("te.live.type_line")} value={text} onChange={(e) => setText(e.target.value)} maxLength={120} dir="auto" autoComplete="off" data-first />
        </form>
      </Sheet>
    </>
  );
}

/** Canvas "TeLiveAsk": one question after the other, with what he would say. */
function Questions({ open, onClose, waiting, unsure, name, approval, error, yes, self, setApproval }: {
  open: boolean; onClose: () => void; waiting: Asked[]; unsure: string; name: string; approval: boolean; error?: Refused; yes?: (q: Asked) => Promise<unknown>; self: (q: Asked) => Promise<unknown>; setApproval: (on: boolean) => void;
}) {
  const { t, language } = useTexts();
  const [at, setAt] = useState(0), i = Math.min(at, waiting.length - 1), q = waiting[i];
  const ready = q?.state === "waiting" && q.proposal.length > 0 && q.proposal[0] !== unsure;
  const minutes = q ? Math.min(0, -Math.round((Date.now() - Date.parse(q.at)) / 60000)) : 0;
  const foot = q && <>
    {waiting.length > 1 && <Btn kind="ghost" onClick={() => setAt((i + 1) % waiting.length)}>{t("te.live.q_next")}</Btn>}
    <Btn icon="teacher" onClick={() => self(q)}>{t("te.live.q_self")}</Btn>
    {ready && yes && <Btn kind="primary" icon="sound" onClick={() => yes(q)}>{t("te.live.q_yes", { name })}</Btn>}
  </>;
  return (
    <Sheet open={open} title={t("te.live.questions")} sub={q && t("te.of", { n: i + 1, of: waiting.length })} onClose={onClose} foot={foot}>
      {q ? (
        <>
          <div className="te-who">{q.who ? <Face name={q.who} size={48} /> : <Badge icon="users" size={48} />}<span className="te-now__t"><b dir="auto">{q.who ? t("te.live.asks", { name: q.who }) : t("te.live.room")}</b><small>{new Intl.RelativeTimeFormat(language, { numeric: "auto" }).format(minutes, "minute")}</small></span></div>
          <p className="te-question" dir="auto">{q.text || (q.picture ? t(`classroom.picture.${q.picture}`) : t("te.live.q_spoken", { name }))}</p>
          {ready ? <div className="te-would"><small>{t("te.live.would", { name })}</small><span dir="auto">{q.proposal.join(" ")}</span>{!!q.own?.length && <small lang={q.own_language} dir="auto">{q.own.join(" ")}</small>}</div> : q.note === "danger" || q.note === "guard" ? <Note kind={q.note === "danger" ? "bad" : "info"} title={t(`classroom.note.${q.note}`)} /> : <Quiet>{t("te.live.q_none", { name })}</Quiet>}
          {ready && !yes && <Quiet>{t("te.live.q_give_back", { name })}</Quiet>}
        </>
      ) : <None icon="ok" title={t("te.live.q_all")} />}
      <Wrong error={error} />
      <OnOff icon="check" name={t("te.live.approval", { name })} on={approval} set={setApproval} />
    </Sheet>
  );
}

/** Canvas "TeLiveKids": the class at one look. Initials, never faces. */
function Students({ open, onClose, people, waiting, choose }: { open: boolean; onClose: () => void; people: Member[]; waiting: Asked[]; choose: (p: Member) => void }) {
  const { t } = useTexts(), names = shortNames(people.map(full)), asks = (p: Member) => waiting.some((q) => q.who === p.name);
  const part = people.filter((p) => p.asked + p.answers > 0).length;
  return (
    <Sheet open={open} width={620} title={t("te.live.students")} sub={<>{t("te.here_of", { n: people.filter((p) => p.here).length, of: people.length })}, {t("te.live.took_part", { n: part })}</>} onClose={onClose}>
      <ul className="te-people">
        {people.map((p, i) => (
          <li key={p.person_id}>
            <button type="button" data-away={!p.here || undefined} onClick={() => choose(p)}>
              <Face name={full(p)} size={52} />{p.hand_up ? <i data-kind="hand"><Ic name="hand" size={16} weight={2.2} /></i> : asks(p) && <i><Ic name="chat" size={16} weight={2.2} /></i>}
              <span className="ks-hidden">{[full(p), !p.here && t("te.live.away"), p.hand_up && t("te.live.hand_up"), asks(p) && t("te.live.has_question")].filter(Boolean).join(comma())}</span><span dir="auto" aria-hidden="true">{names[i]}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="te-legend"><span><Ic name="hand" size={18} />{t("te.live.hand_up")}</span><span><Ic name="chat" size={18} />{t("te.live.has_question")}</span></div>
    </Sheet>
  );
}

/** What the class answered to his last question. A word that nobody can judge for certain is only shown. */
function Answers({ open, onClose, all }: { open: boolean; onClose: () => void; all: OfClass | null }) {
  const { t } = useTexts();
  return (
    <Sheet open={open} title={t("te.live.answers_title")} sub={all && <span dir="auto">{all.question}</span>} onClose={onClose}>
      <Lines>{(all?.answers ?? []).map((a, i) => <Line key={i} lead={<Face name={a.name} />} name={a.text} sub={a.name} right={a.right !== null && <Say kind={a.right ? "good" : "warn"}>{t(a.right ? "te.live.is_right" : "te.live.not_yet")}</Say>} />)}</Lines>
    </Sheet>
  );
}

/** The student who has the word asks him, into the teacher's device or through the teacher's keys. His answer goes to the whole class. */
function Word({ id, p, name, hears, onClose, done }: { id: string; p: Member; name: string; hears: boolean; onClose: () => void; done: (q: Asked) => void }) {
  const { t } = useTexts(), [words, setWords] = useState(""), [wrong, setWrong] = useState<Refused>();
  const [mic, setMic] = useState<"" | "opening" | "open" | "sending">(""), recorder = useRef<Recorder | null>(null), finish = useRef(async () => {}), [note, setNote] = useState("");
  useEffect(() => () => void recorder.current?.stop(), []); // the microphone never stays open behind a closed window
  const press = async () => {
    if (mic === "opening" || mic === "sending") return;
    setNote("");
    if (mic === "open") {
      const r = recorder.current!;
      recorder.current = null;
      setMic("sending");
      const sound = await r.stop();
      await (sound.length < 3200 ? Promise.reject() : sendVoice(id, sound, p.person_id)).then((q) => (q.note === "not_heard" ? setNote(t("te.live.word_again")) : done(q)), () => setNote(t("te.live.word_again")));
      return setMic("");
    }
    setMic("opening");
    const r = new Recorder((what) => what !== "speaks" && void finish.current());
    await r.start().then(() => ((recorder.current = r), setMic("open")), () => (setMic(""), setNote(t("te.live.word_no_mic"))));
  };
  finish.current = press;
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (words.trim()) void call<Asked>("POST", `/classroom/sessions/${id}/ask`, { way: "text", text: words.trim(), person_id: p.person_id }).then(done, setWrong);
  };
  return (
    <Sheet open title={t("te.live.word", { name: p.name })} sub={t("te.live.word_sub", { name })} onClose={onClose}>
      {hears && <Btn kind={mic === "open" ? "primary" : "soft"} icon={mic === "open" ? "check" : "mic"} wide large disabled={mic === "opening" || mic === "sending"} onClick={() => void press()}>{t(mic === "open" ? "te.live.word_stop" : mic === "sending" ? "te.live.word_sends" : "te.live.word_hear", { name })}</Btn>}
      {note && <p role="status" className="te-would">{note}</p>}
      <form className="te-say" onSubmit={send}>
        <TextInput label={t("te.live.word_write")} value={words} onChange={(e) => setWords(e.target.value)} maxLength={500} dir="auto" />
        <Wrong error={wrong} />
        <Btn type="submit" kind={hears ? "line" : "primary"} icon={onward()} disabled={!words.trim()}>{t("te.live.word_go")}</Btn>
      </form>
    </Sheet>
  );
}

/** A hint for this one student: he proposes it from the books, the teacher reads and changes it, and only this student gets it. */
function Hint({ id, p }: { id: string; p: Member }) {
  const { t } = useTexts(), [words, setWords] = useState(""), [wrong, setWrong] = useState<Refused>(), [busy, setBusy] = useState(false);
  const hint = (text: string) => call<{ text: string }>("POST", `/classroom/sessions/${id}/hint`, { person_id: p.person_id, text });
  const propose = () => (setBusy(true), void hint("").then((h) => (setWrong(undefined), h.text ? setWords(h.text) : tell(t("te.live.hint_none"), "bad")), setWrong).finally(() => setBusy(false)));
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (words.trim()) void hint(words.trim()).then(() => (setWords(""), setWrong(undefined), tell(t("te.live.hint_sent", { name: p.name }), "good")), setWrong);
  };
  return (
    <form className="te-say" onSubmit={send}>
      <TextInput label={t("te.live.hint_words")} value={words} onChange={(e) => setWords(e.target.value)} maxLength={300} dir="auto" />
      <Wrong error={wrong} />
      <div className="cl-choices"><Btn icon="bulb" disabled={busy} onClick={propose}>{t("te.live.hint_idea")}</Btn><Btn type="submit" kind="soft" icon={onward()} disabled={!words.trim()}>{t("te.live.hint_send")}</Btn></div>
    </form>
  );
}

/** Canvas "TeLiveCam": one student in the lesson. */
function Student({ id, p, session, onClose, speak, here }: { id: string; p?: Member; session: Session; onClose: () => void; speak: (p: Member) => void; here: (p: Member) => unknown }) {
  const { t } = useTexts();
  const last = useRef(p); // it keeps its words while it closes
  if (p) last.current = p;
  const m = last.current;
  if (!m) return null;
  return (
    <Sheet open={!!p} lead={<Face name={full(m)} size={52} />} title={full(m)} sub={t("te.class_n", { name: session.class_name })} onClose={onClose}
      foot={m.here ? <Btn kind="primary" icon="mic" onClick={() => speak(m)}>{t("te.live.let", { name: m.name })}</Btn> : <Btn kind="primary" icon="check" onClick={() => here(m)}>{t("te.live.is_here")}</Btn>}>
      <div className="te-camera"><Face name={full(m)} size={72} /><Tag kind="dark" icon="camoff">{t("te.live.no_camera")}</Tag></div>
      <Lines>
        <Line icon="ok" name={t("te.live.answers", { n: m.answers })} sub={t("te.live.asked", { n: m.asked })} />
        {m.here && session.state !== "planned" && <Fold key={`hint ${m.person_id}`} icon="bulb" label={t("te.live.hint")} value={t("te.live.hint_look")}><Hint id={id} p={m} /></Fold>}
        <Fold icon="help" label={t("te.live.helps")} value={t("te.live.helps_look")}><Helps klass={session.class_id} person={m.person_id} /></Fold>
        <Line icon="seat" name={t("te.live.seat")} sub={m.seat || "–"} />
      </Lines>
    </Sheet>
  );
}

/** Canvas "TeLiveTell": what the teacher can ask of him in the lesson. */
function Tell({ id, open, onClose, name, muted, slow, act, ask, say, script }: { id: string; open: boolean; onClose: () => void; name: string; muted: boolean; slow: boolean; act: (...what: string[]) => Promise<boolean>; ask: () => void; say: (text: string) => Promise<unknown>; script: Script }) {
  const { t } = useTexts(), [words, setWords] = useState(""), [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState("");
  const go = (what: string) => async () => (await act(what)) && onClose();
  const explain = (way: "simpler" | "example") => () => {
    setBusy(way);
    void call("POST", `/classroom/sessions/${id}/explain`, { way }).then(() => (setWrong(undefined), onClose(), tell(t("te.live.said"), "good")), setWrong).finally(() => setBusy(""));
  };
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (words.trim()) void say(words.trim()).then(() => (setWords(""), setWrong(undefined), onClose(), tell(t("te.live.said"), "good")), setWrong);
  };
  return (
    <Sheet open={open} title={t("te.live.tell", { name })} onClose={onClose}>
      <div className="te-wishes">
        <Btn icon="bulb" disabled={!!busy} onClick={explain("simpler")}>{t("te.live.simpler")}</Btn><Btn icon="plus" disabled={!!busy} onClick={explain("example")}>{t("te.live.example")}</Btn>
        <Btn icon="repeat" onClick={go("back")}>{t("te.live.repeat")}</Btn><Btn icon="speed" onClick={go(slow ? "usual" : "slower")}>{t(slow ? "te.live.usual" : "te.live.slower")}</Btn>
        <Btn icon={onward()} onClick={go("skip")}>{t("te.live.skip")}</Btn><Btn icon={muted ? "sound" : "mute"} onClick={go(muted ? "unmute" : "mute")}>{t(muted ? "te.live.unmute" : "te.live.mute")}</Btn>
        <Btn icon="chat" className="cl-wide" onClick={ask}>{t("te.live.ask")}</Btn>
      </div>
      <form className="te-say" onSubmit={send}>
        <TextInput label={t("te.live.words")} hint={t("te.live.words_hint")} value={words} onChange={(e) => setWords(e.target.value)} maxLength={300} dir="auto" />
        <Wrong error={wrong} />
        <Btn type="submit" kind="primary" icon={onward()} disabled={!words.trim()}>{t("te.live.words_go")}</Btn>
      </form>
      <Practice script={script} />
    </Sheet>
  );
}

function Ready({ quizzes, give }: { quizzes: Quiz[]; give: (q: Quiz) => unknown }) {
  const { t } = useTexts();
  return quizzes.length ? <Lines>{quizzes.map((q) => <Line key={q.id} lead={<Badge icon="quiz" />} name={q.title} sub={t("te.questions_n", { n: q.questions })} onClick={() => give(q)} />)}</Lines> : <None icon="quiz" title={t("te.live.ask_none")} />;
}
