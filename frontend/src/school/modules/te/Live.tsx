import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type PointerEvent, type ReactNode } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Offered } from "../../kit/offers";
import { Ask, Badge, Btn, Chips, Count, Face, Fold, Ic, Line, Lines, None, OnOff, Page, Quiet, Sheet, Tag, Tile, type IcName } from "../../kit/simple";
import { setLanguage, useTexts } from "../../kit/texts";
import { LANGUAGES, type Language } from "../../kit/texts-core";
import { Busy, tell, TextInput, Wrong } from "../../kit/ui";
import { clockNow, Practice, Stage, useLesson, type Asked, type Script, type Session } from "../classroom/offers";
import { bigScreen, Finished, Helps, runs, shortNames, useAsked, useDay, type Ahead, type Today } from "./parts";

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
const full = (p: Member) => `${p.name} ${p.family}`.trim();
type Open = "" | "questions" | "students" | "tell" | "ask" | "language" | "end" | "close";

/** Canvas "TeLive": the lesson that runs now. Without one: what comes next. */
export function Live() {
  const { t } = useTexts(), id = useAsked().get("id"), day = useDay();
  const now = useCall<Today>("/classroom/today"), ahead = useCall<Ahead>("/classroom/ahead");
  const live = id ?? now.data?.sessions.find(runs)?.id ?? now.data?.sessions.find((s) => s.state === "planned" && Math.abs(Date.now() - Date.parse(s.planned_at ?? "")) < 36e5)?.id;
  if (live) return <Lesson key={live} id={live} />;
  if (now.error) return <Wrong error={now.error} again={now.again} />;
  if (!now.data || !ahead.data) return <Busy />;
  const next = ahead.data.slots[0];
  return (
    <Page title={t("te.live")}>
      <div className="te-fill">
        <None icon="live" title={t("te.live.none")} act={<Btn kind="primary" icon="play" href="/te/setup">{t("te.live.begin")}</Btn>}>{next && t("te.live.next", { name: next.class_name, when: `${day(next.day)}, ${next.at}` })}</None>
      </div>
    </Page>
  );
}

/** The teacher's side of one lesson: stop him, take the board, answer, see who asks. */
function Lesson({ id }: { id: string }) {
  const { t, language } = useTexts();
  const [people, setPeople] = useState<Member[]>([]), [questions, setQuestions] = useState<Asked[]>([]);
  const [open, setOpen] = useState<Open>(""), shut = (what: Open) => () => setOpen((o) => (o === what ? "" : o)); // one window can open the next one
  const [one, setOne] = useState<Member>(), [speaker, setSpeaker] = useState("");
  const [wrong, setWrong] = useState<Refused>(), [camera, setCamera] = useState(0);
  const quizzes = useCall<Quiz[]>("/learning/quizzes");
  const loadPeople = useCallback(() => void call<Member[]>("GET", `/classroom/sessions/${id}/people`).then(setPeople, () => undefined), [id]);
  const loadQuestions = useCallback(() => void call<Asked[]>("GET", `/classroom/sessions/${id}/questions`).then(setQuestions, () => undefined), [id]);
  useEffect(() => (loadPeople(), loadQuestions()), [loadPeople, loadQuestions]);
  const lesson = useLesson(id, "console", (m) => {
    if (m.kind === "joined" || m.kind === "hand" || m.kind === "hands") loadPeople();
    if (m.kind === "question") (loadQuestions(), loadPeople());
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
  // the keys of the lesson, as on the page of module 2: space stops him or lets him go on, M mutes, T takes over
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLElement && e.target.closest("input, textarea, select, dialog") || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.code === "Space" && !(e.target instanceof HTMLButtonElement) && (state === "running" || state === "paused")) (e.preventDefault(), void act(state === "running" ? "stop" : "go_on"));
      if (e.code === "KeyM") void act(lesson.muted ? "unmute" : "mute");
      if (e.code === "KeyT" && (state === "running" || state === "paused")) void act("take_over");
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [act, state, lesson.muted]);
  useEffect(() => void (state === "running" && setSpeaker("")), [state]);

  if (lesson.error) return <Page title={t("te.live")}><Wrong error={lesson.error} again={lesson.again} /><div><Btn href="/te">{t("te.classes")}</Btn></div></Page>;
  if (!s || !lesson.script) return <Busy />;
  const name = s.avatar_name;
  if (state === "ended") {
    return <Page title={t("te.live")} sub={`${s.class_name}, ${s.lesson_title}`}><Tile className="te-grow"><Finished title={t("te.live.over")} act={<><Btn kind="primary" icon="chart" href="/te/reports">{t("te.live.how")}</Btn><Btn href="/te">{t("te.classes")}</Btn></>}>{t("te.live.over_sub")}</Finished></Tile></Page>;
  }
  const waiting = questions.filter((q) => q.state === "waiting" || q.state === "not_sure"), hands = people.filter((p) => p.hand_up).sort((a, b) => (a.hand_at ?? "").localeCompare(b.hand_at ?? ""));
  const quiz = quizzes.data?.find((q) => q.session_id === id && q.state === "open"), mine = state === "taken_over", off = mine && lesson.muted;
  const down = (p: Member) => call<Member[]>("POST", `/classroom/sessions/${id}/hands-down`, { person_id: p.person_id }).then(setPeople, setWrong);
  /** The student has the word: he is quiet until the teacher presses "Go on". */
  const letSpeak = async (p: Member) => {
    if (state === "running" && !(await act("stop"))) return;
    setSpeaker(p.name);
    setOne(undefined);
    setOpen("");
    if (p.hand_up) await down(p);
  };
  const decide = (q: Asked, what: "yes" | "skip" | "done") => call<Asked[]>("POST", `/classroom/sessions/${id}/questions/${q.id}`, { what }).then((all) => (setQuestions(all), setWrong(undefined)), setWrong);
  const inQuiz = (what: "next" | "close") => call("POST", `/learning/quizzes/${quiz!.id}/do`, { what }).then(() => quizzes.again(), setWrong);
  const back = () => void act(...(lesson.muted ? ["unmute"] : []), "give_back", "go_on");
  const shared = <><Key icon="chat" name={t("te.live.questions")} n={waiting.length} onClick={() => setOpen("questions")} /><Key icon="users" name={t("te.live.students")} onClick={() => setOpen("students")} /></>;
  return (
    <Page title={t("te.live")} sub={`${s.class_name}, ${s.lesson_title}`} act={<>
      <Btn icon="globe" className="te-globe" label={t("te.live.language")} onClick={() => setOpen("language")} />
      <Btn icon="full" onClick={() => bigScreen().show(id)}>{t("te.live.screen")}</Btn>
      <Btn icon="stop" onClick={() => setOpen("end")}>{t("te.live.end")}</Btn>
    </>}>
      <Wrong error={wrong} />
      <div className="te-live">
        {mine ? <Slate script={lesson.script} upto={clockNow(lesson.clock, lesson.since, lesson.script.length).t} off={off} name={name} back={back}>{shared}</Slate> : (
          <>
            <div className="te-live__stage">
              {speaker && <div className="te-band"><Ic name="mic" size={26} weight={2} /><span><b>{t("te.live.speaks", { name: speaker })}</b><small>{t("te.live.waits", { name })}</small></span></div>}
              <Stage lesson={lesson} sound={false} small />
            </div>
            <div className="te-keys">
              {state === "planned" ? <Key kind="primary" icon="play" name={t("te.live.start")} onClick={() => void act("start")} /> : state === "running" ? <Key kind="primary" icon="pause" name={t("te.live.pause")} onClick={() => void act("stop")} /> : <Key kind="primary" icon="play" name={t("te.live.go_on")} onClick={() => void act("go_on")} />}
              {state !== "planned" && <><Key icon="hand" name={t("te.live.take")} onClick={() => void act("take_over")} /><Key kind="stop" icon="power" name={t("te.live.stop")} onClick={() => void act("take_over", ...(lesson.muted ? [] : ["mute"]))} /></>}
              {shared}
            </div>
          </>
        )}
        {quiz ? (
          <Tile className="te-hand"><Badge icon="quiz" /><span className="te-now__t"><b>{t("te.live.quiz_n", { n: quiz.shown, of: quiz.questions })}</b><Quiet><span dir="auto">{quiz.title}</span></Quiet></span>
            <Btn kind="ghost" onClick={() => setOpen("close")}>{t("te.live.quiz_close")}</Btn>{quiz.shown < quiz.questions && <Btn kind="soft" icon="right" onClick={() => void inQuiz("next")}>{t("te.live.quiz_next")}</Btn>}</Tile>
        ) : state === "planned" ? (
          <Tile className="te-hand"><Badge icon="key" /><span className="te-now__t"><b>{t("te.live.code", { code: s.code })}</b><Quiet>{t("te.live.code_sub", { name })}</Quiet></span></Tile>
        ) : hands.length ? <HandUp p={hands[0]} more={hands.length - 1} later={() => void down(hands[0])} speak={() => void letSpeak(hands[0])} />
          : <Tile className="te-hand"><Badge icon="hand" /><span className="te-now__t"><b>{t("te.live.no_hand")}</b><Quiet>{t("te.here_of", { n: people.filter((p) => p.here).length, of: people.length })}</Quiet></span></Tile>}
        <Tile onClick={() => setOpen("tell")} disabled={mine || state === "planned"} className="te-tell"><Ic name="bulb" size={22} weight={2} /><b>{t("te.live.tell", { name })}</b></Tile>
      </div>
      <Offered name="camera.Hands" session={id} turn={camera} />

      <Questions open={open === "questions"} onClose={shut("questions")} waiting={waiting} unsure={lesson.script.not_sure.say} name={name} approval={s.approval} error={open === "questions" ? wrong : undefined}
        yes={state === "planned" || mine ? undefined : async (q) => { if (state === "running" || (await act("go_on"))) await decide(q, "yes"); }}
        self={async (q) => { if (state === "running") await act("stop"); await decide(q, q.state === "waiting" ? "skip" : "done"); }} setApproval={(on) => void act(on ? "approval_on" : "approval_off")} />
      <Students open={open === "students"} onClose={shut("students")} people={people} waiting={waiting} choose={setOne} />
      <Student p={one && people.find((p) => p.person_id === one.person_id)} session={s} onClose={() => setOne(undefined)} speak={(p) => void letSpeak(p)} here={(p) => call<Member[]>("POST", `/classroom/sessions/${id}/here`, { person_id: p.person_id, way: "seat" }).then(setPeople, setWrong)} />
      <Tell open={open === "tell"} onClose={shut("tell")} name={name} muted={lesson.muted} act={act} ask={() => setOpen("ask")} say={(text) => call("POST", `/classroom/sessions/${id}/say`, { text })} script={lesson.script} />
      <Sheet open={open === "ask"} title={t("te.live.ask")} sub={t("te.live.ask_sub")} onClose={shut("ask")} foot={<Btn icon="plus" href="/te/quizzes">{t("te.live.ask_new")}</Btn>}>
        <Ready quizzes={(quizzes.data ?? []).filter((q) => q.class_id === s.class_id && q.place === "class" && q.state === "ready")}
          give={(q) => call("POST", `/learning/quizzes/${q.id}/do`, { what: "open", session_id: id }).then(() => (quizzes.again(), setOpen(""), tell(t("te.live.ask_done"), "good")), (e: Refused) => tell(t(`problem.${e.problem.code}`)))} />
      </Sheet>
      <Sheet open={open === "language"} title={t("te.live.language")} sub={t("te.live.language_sub", { name, language: LANGUAGES.find((l) => l.code === lesson.script!.language)?.name ?? "" })} onClose={() => setOpen("")}>
        <Chips<Language> label={t("te.live.language")} value={language} options={LANGUAGES.map((l) => ({ value: l.code, label: <span lang={l.code}>{l.name}</span> }))} set={setLanguage} />
      </Sheet>
      <Ask open={open === "end"} title={t("te.live.end_ask")} yes={t("te.live.end")} no={t("te.live.end_no")} onYes={() => (setOpen(""), void act("end"))} onClose={() => setOpen("")}>{t("te.live.end_text")}</Ask>
      <Ask open={open === "close"} title={t("te.live.close_ask")} yes={t("te.live.quiz_close")} onYes={() => (setOpen(""), void inQuiz("close"))} onClose={() => setOpen("")}>{t("te.live.close_text")}</Ask>
    </Page>
  );
}

/** One large key of the lesson. */
function Key({ icon, name, n, kind, on, disabled, onClick }: { icon: IcName; name: string; n?: number; kind?: "primary" | "stop"; on?: boolean; disabled?: boolean; onClick: () => void }) {
  return <button type="button" className="te-key" data-kind={kind} aria-pressed={on} disabled={disabled} onClick={onClick}><Ic name={icon} size={24} weight={2} /><span>{name}</span>{!!n && <Count n={n} />}</button>;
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
      <span className="te-now__t" role="status"><b dir="auto">{t("te.live.hand", { name: full(p) })}</b><Quiet>{since}{more > 0 && <>, {t("te.live.more", { n: more })}</>}</Quiet></span>
      <Btn kind="ghost" onClick={later}>{t("te.live.later")}</Btn><Btn kind="soft" icon="mic" onClick={speak}>{t("te.live.let", { name: p.name })}</Btn>
    </Tile>
  );
}

const LINES = 6;
/** Canvas "TeLiveYou" and "TeLiveOff": the teacher's own board. It begins with what he has written; the next steps of the lesson and the pen go on from there. */
function Slate({ script, upto, off, name, back, children }: { script: Script; upto: number; off: boolean; name: string; back: () => void; children: ReactNode }) {
  const { t } = useTexts();
  const lines = useMemo(() => script.steps.map((s) => ({ at: s.start, text: s.parts.map((p) => p.write).join("").trim() })).filter((l) => l.text), [script]);
  const [n, setN] = useState(() => lines.filter((l) => l.at <= upto).length), [from, setFrom] = useState(0);
  const [pen, setPen] = useState(false), [strokes, setStrokes] = useState<string[]>([]);
  const box = useRef<HTMLDivElement>(null), drawing = useRef(false);
  const shown = lines.slice(Math.max(from, n - LINES), n);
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
    setStrokes((all) => [...all.slice(0, -1), `${all[all.length - 1]} L${p}`]);
  };
  return (
    <>
      <div className="te-live__stage">
        <div className={`te-band${off ? " te-band--off" : ""}`} role="status">
          <Ic name={off ? "power" : "hand"} size={26} weight={2} />
          <span><b>{t(off ? "te.live.off" : "te.live.yours", { name })}</b><small>{t("te.live.board_here")}</small></span>
          <Btn icon="full" label={t("te.live.full")} onClick={() => void box.current?.requestFullscreen?.().catch(() => undefined)} />
          <Btn kind="primary" icon={off ? "play" : "undo"} onClick={back}>{t(off ? "te.live.again" : "te.live.give_back", { name })}</Btn>
        </div>
        <div className="te-slate" ref={box} data-pen={pen || undefined}>
          <div className="te-slate__lines" dir="ltr">{shown.map((l, i) => <span key={from + i + l.text} className={i === shown.length - 1 ? "is-gold" : undefined} dir="auto">{l.text}</span>)}</div>
          <svg viewBox="0 0 1600 900" preserveAspectRatio="none" role="img" aria-label={t("te.live.board")} onPointerDown={begin} onPointerMove={draw} onPointerUp={() => (drawing.current = false)} onPointerCancel={() => (drawing.current = false)}>
            {strokes.map((d, i) => <path key={i} d={d} vectorEffect="non-scaling-stroke" />)}
          </svg>
          <Tag kind="dark" icon="teacher">{t("te.live.you")}</Tag>
        </div>
      </div>
      <div className="te-keys">
        <Key kind="primary" icon="right" name={t("te.live.step")} disabled={n >= lines.length} onClick={() => setN(n + 1)} />
        <Key icon="pen" name={t("te.live.pen")} on={pen} onClick={() => setPen(!pen)} />
        <Key icon="bin" name={t("te.live.clean")} onClick={() => (setFrom(n), setStrokes([]))} />
        {children}
      </div>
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
          {ready ? <div className="te-would"><small>{t("te.live.would", { name })}</small><span dir="auto">{q.proposal.join(" ")}</span></div> : <Quiet>{t("te.live.q_none", { name })}</Quiet>}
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
            <button type="button" data-away={!p.here || undefined} onClick={() => choose(p)} aria-label={[full(p), !p.here && t("te.live.away"), p.hand_up && t("te.live.hand_up"), asks(p) && t("te.live.has_question")].filter(Boolean).join(", ")}>
              <Face name={full(p)} size={52} />{p.hand_up ? <i data-kind="hand"><Ic name="hand" size={16} weight={2.2} /></i> : asks(p) && <i><Ic name="chat" size={16} weight={2.2} /></i>}<span dir="auto">{names[i]}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="te-legend"><span><Ic name="hand" size={18} />{t("te.live.hand_up")}</span><span><Ic name="chat" size={18} />{t("te.live.has_question")}</span></div>
    </Sheet>
  );
}

/** Canvas "TeLiveCam": one student in the lesson. */
function Student({ p, session, onClose, speak, here }: { p?: Member; session: Session; onClose: () => void; speak: (p: Member) => void; here: (p: Member) => unknown }) {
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
        <Fold icon="help" label={t("te.live.helps")} value={t("te.live.helps_look")}><Helps klass={session.class_id} person={m.person_id} /></Fold>
        <Line icon="seat" name={t("te.live.seat")} sub={m.seat || "–"} />
      </Lines>
      <Quiet>{t("te.live.hints")}</Quiet>
    </Sheet>
  );
}

/** Canvas "TeLiveTell": what the teacher can ask of him in the lesson. */
function Tell({ open, onClose, name, muted, act, ask, say, script }: { open: boolean; onClose: () => void; name: string; muted: boolean; act: (...what: string[]) => Promise<boolean>; ask: () => void; say: (text: string) => Promise<unknown>; script: Script }) {
  const { t } = useTexts(), [words, setWords] = useState(""), [wrong, setWrong] = useState<Refused>();
  const go = (what: string) => async () => (await act(what)) && onClose();
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (words.trim()) void say(words.trim()).then(() => (setWords(""), setWrong(undefined), onClose(), tell(t("te.live.said"), "good")), setWrong);
  };
  return (
    <Sheet open={open} title={t("te.live.tell", { name })} onClose={onClose}>
      <div className="te-wishes">
        <Btn icon="repeat" onClick={go("back")}>{t("te.live.repeat")}</Btn><Btn icon="right" onClick={go("skip")}>{t("te.live.skip")}</Btn>
        <Btn icon="chat" onClick={ask}>{t("te.live.ask")}</Btn><Btn icon={muted ? "sound" : "mute"} onClick={go(muted ? "unmute" : "mute")}>{t(muted ? "te.live.unmute" : "te.live.mute")}</Btn>
      </div>
      <Quiet>{t("te.live.tell_not")}</Quiet>
      <form className="te-say" onSubmit={send}>
        <TextInput label={t("te.live.words")} hint={t("te.live.words_hint")} value={words} onChange={(e) => setWords(e.target.value)} maxLength={300} dir="auto" />
        <Wrong error={wrong} />
        <Btn type="submit" kind="primary" icon="right" disabled={!words.trim()}>{t("te.live.words_go")}</Btn>
      </form>
      <Practice script={script} />
    </Sheet>
  );
}

function Ready({ quizzes, give }: { quizzes: Quiz[]; give: (q: Quiz) => unknown }) {
  const { t } = useTexts();
  return quizzes.length ? <Lines>{quizzes.map((q) => <Line key={q.id} lead={<Badge icon="quiz" />} name={q.title} sub={t("te.questions_n", { n: q.questions })} onClick={() => give(q)} />)}</Lines> : <None icon="quiz" title={t("te.live.ask_none")} />;
}
