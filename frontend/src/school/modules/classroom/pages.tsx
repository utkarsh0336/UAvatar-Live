import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Page } from "../../kit/pages";
import { Offered } from "../../kit/offers";
import { go, link, newTab } from "../../kit/router";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Button, Card, Check, Dialog, Empty, Extra, Icon, Notice, PageHead, Pill, Select, TextInput, Wrong } from "../../kit/ui";
import { Practice, Stage, useLesson } from "./Lesson";
import { PICTURES, Recorder, sendVoice, silence, stepAt, clockNow, type Asked, type Member, type Message, type Session, type State } from "./live";
import "./classroom.css";

interface Today {
  classes: { id: string; name: string; grade: number; students: number; students_may_use: boolean }[];
  lessons: { id: string; name: string; grade: number; subject: string; language: string }[];
  avatars: { id: string; name: string }[];
  sessions: Session[];
}

/** A lesson that cannot be opened: what the service said, "Try again" only when trying again can help, and always a way back. */
function Refusal({ error, again, back = "/classroom" }: { error: Refused; again: () => void; back?: string }) {
  const { t } = useTexts();
  return (
    <>
      <Wrong error={error} again={error.status === 0 || error.status >= 500 ? again : undefined} />
      <p><a href={link(back)}>{t("classroom.to_classroom")}</a></p>
    </>
  );
}

const KIND: Record<State, "good" | "warning" | "bad" | "info"> = { planned: "info", running: "good", paused: "warning", taken_over: "warning", ended: "info" };

function StatePill({ state }: { state: State }) {
  const { t } = useTexts();
  return <Pill kind={KIND[state]}>{t(`classroom.state.${state}`)}</Pill>;
}

function TeacherHome() {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Today>("/classroom/today");
  const [wrong, setWrong] = useState<Refused>();
  const [busy, setBusy] = useState(false);
  const plan = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true);
    call<Session>("POST", "/classroom/sessions", Object.fromEntries(new FormData(e.currentTarget)))
      .then((s) => go(`/classroom/console/${s.id}`), setWrong)
      .finally(() => setBusy(false));
  };
  return (
    <>
      <PageHead title={t("classroom.title")} text={t("classroom.about")} />
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (
        <div className="cl-two">
          <Card title={t("classroom.plan.title")}>
            {data.classes.length === 0 ? <Empty title={t("classroom.plan.no_class")} /> : data.lessons.length === 0 ? <Empty title={t("classroom.plan.no_lesson")} /> : (
              <form className="ks-form" onSubmit={plan}>
                <Select label={t("classroom.class")} name="class_id" options={data.classes.map((k) => ({ value: k.id, label: t("classroom.class_option", { name: k.name, n: k.students }) }))} />
                <Select label={t("classroom.lesson")} name="lesson_id" options={data.lessons.map((l) => ({ value: l.id, label: `${l.name} · ${subjectName(t, l.subject)}` }))} />
                <Select label={t("classroom.avatar")} name="avatar_id" hint={t("classroom.avatar_hint")} options={data.avatars.map((a) => ({ value: a.id, label: a.name }))} />
                <Wrong error={wrong} />
                <div className="ks-row">
                  <Button kind="primary" type="submit" icon="play" disabled={busy}>{t("classroom.plan.go")}</Button>
                </div>
              </form>
            )}
          </Card>
          <Card title={t("classroom.today")}>
            {data.sessions.length === 0 ? <Empty title={t("classroom.none_today")}>{t("classroom.none_today_hint")}</Empty> : (
              <ul className="cl-list">
                {data.sessions.map((s) => (
                  <li key={s.id} className="cl-item">
                    <div>
                      <b>{s.class_name} · {s.lesson_title}</b>
                      <span className="cl-muted">{s.planned_at && date(s.planned_at, { dateStyle: "medium", timeStyle: "short" })} · {t("classroom.present", { n: s.present, of: s.students })}</span>
                    </div>
                    <StatePill state={s.state} />
                    {s.state !== "ended" && (
                      <div className="ks-row">
                        <a className="uav-btn uav-btn--primary ks-btn--small" href={link(`/classroom/console/${s.id}`)}>{t("classroom.open_console")}</a>
                        <a className="uav-btn uav-btn--secondary ks-btn--small" href={link(`/classroom/screen/${s.id}`)} {...newTab}>{t("classroom.open_screen")}</a>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

function StudentHome() {
  const { t } = useTexts();
  const { data, error, again } = useCall<Session[]>("/classroom/mine");
  const [wrong, setWrong] = useState<Refused>();
  const join = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    call<Session>("POST", "/classroom/join", { code: new FormData(e.currentTarget).get("code"), way: "code" }).then((s) => go(`/classroom/class/${s.id}`), setWrong);
  };
  const enter = (id: string) => call<Session>("POST", `/classroom/sessions/${id}/enter`).then((s) => go(`/classroom/class/${s.id}`), setWrong);
  return (
    <>
      <PageHead title={t("classroom.title")} text={t("classroom.about_student")} />
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
      <div className="cl-two">
        <Card title={t("classroom.now")}>
          {!data && !error && <Busy />}
          {data && data.length === 0 && <Empty title={t("classroom.no_lesson_now")}>{t("classroom.no_lesson_now_hint")}</Empty>}
          {data && data.length > 0 && (
            <ul className="cl-list">
              {data.map((s) => (
                <li key={s.id} className="cl-item">
                  <div><b>{s.lesson_title}</b><span className="cl-muted">{s.class_name} · {t("classroom.with", { name: s.avatar_name })}</span></div>
                  <StatePill state={s.state} />
                  <Button kind="primary" small icon="play" onClick={() => (s.joined ? go(`/classroom/class/${s.id}`) : void enter(s.id))}>{s.joined ? t("classroom.back_in") : t("classroom.join")}</Button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title={t("classroom.join_code")}>
          <form className="ks-form" onSubmit={join}>
            <TextInput label={t("classroom.code")} name="code" hint={t("classroom.code_hint")} autoComplete="off" autoCapitalize="characters" spellCheck={false} maxLength={8} inputMode="text" className="cl-code-input" />
            <div className="ks-row"><Button kind="primary" type="submit">{t("classroom.join")}</Button></div>
          </form>
        </Card>
      </div>
    </>
  );
}

/** Opened by the QR of the big screen: the student joins at once and goes into the lesson. */
function JoinByQr({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const sent = useRef(false);
  useEffect(() => {
    if (sent.current) return;
    sent.current = true;
    call<Session>("POST", "/classroom/join", { code: params.code, way: "qr" }).then((s) => go(`/classroom/class/${s.id}`), setWrong);
  }, [params.code]);
  return (
    <>
      <PageHead title={t("classroom.joining")} />
      {wrong ? <><Wrong error={wrong} /><a href={link("/classroom/lessons")}>{t("classroom.to_classroom")}</a></> : <Busy />}
    </>
  );
}

// --- the big screen --------------------------------------------------------------------------------------------------------------------------------------------

function Screen({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  // a question of a quiz in class (module 5) comes with kind "quiz" to the board too: shown over the stage, never with its answer
  const [quiz, setQuiz] = useState<Record<string, unknown> | null | undefined>(undefined);
  const [camera, setCamera] = useState(0); // the camera of the class (module 10) was started or stopped: its sign looks again
  const lesson = useLesson(params.id, "board", (m) => {
    if (m.kind === "quiz") setQuiz((m.data.question as Record<string, unknown>) ?? null);
    if (m.kind === "camera") setCamera((n) => n + 1);
  });
  // the question shown before this screen opened comes with the first load; the live line brings only what comes after
  useEffect(() => void call<{ question: Record<string, unknown> | null }>("GET", `/learning/lessons/${params.id}/now`).then((r) => setQuiz((q) => (q === undefined ? r.question : q)), () => undefined), [params.id]);
  const [asking, setAsking] = useState(false);
  const [qr, setQr] = useState("");
  const [showCode, setShowCode] = useState(true);
  const s = lesson.session;
  useEffect(() => {
    if (!s) return;
    const address = `${location.origin}${location.pathname}`;
    fetch(`/school-api/classroom/sessions/${s.id}/qr?address=${encodeURIComponent(address)}`, { headers: { "X-Stand-In": sessionStorage.getItem("uav-school-stand-in") ?? "" } })
      .then((r) => (r.ok ? r.blob() : null)).then((b) => b && setQr(URL.createObjectURL(b))).catch(() => undefined);
  }, [s]);
  // The teacher at the big screen: the button or the space bar starts him, so that the class hears his first word too; then the space bar stops him at once, here first.
  const [wrong, setWrong] = useState<Refused>();
  const turn = useCallback(() => {
    if (!s) return;
    const begins = lesson.state === "planned";
    if (!begins) silence();
    void call("POST", `/classroom/sessions/${s.id}/do`, { what: begins ? "start" : lesson.state === "running" ? "stop" : "go_on" }).then(() => setWrong(undefined), (e: Refused) => begins && setWrong(e));
  }, [s, lesson.state]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.code === "Space") (e.preventDefault(), turn());
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [turn]);
  if (lesson.error) return <div className="cl-screen cl-screen--wrong"><h1>{t("classroom.screen")}</h1><Refusal error={lesson.error} again={lesson.again} /></div>;
  return (
    <div className="cl-screen">
      <h1 className="ks-hidden">{s ? `${s.lesson_title} · ${s.class_name}` : t("classroom.screen")}</h1>
      {s && <Offered name="camera.Sign" session={s.id} turn={camera} big />}
      <div className={`cl-screen__stage ${quiz ? "cl-screen__stage--quiz" : ""}`}>
        <Stage lesson={lesson} sound quiz={!!quiz} />
        {quiz && <div className="cl-screen__quiz"><Offered name="learning.Board" question={quiz} /></div>}
      </div>
      <Wrong error={wrong} />
      {s && (
        <div className="cl-screen__bar">
          {showCode && s.state !== "ended" && (
            <div className="cl-join" aria-label={t("classroom.join_here")}>
              {qr && <img src={qr} alt={t("classroom.qr_alt")} width={132} height={132} />}
              <div>
                <span>{t("classroom.join_here")}</span>
                <b className="cl-code" aria-label={s.code.split("").join(" ")}>{s.code}</b>
              </div>
            </div>
          )}
          {s.state === "ended" && (
            <p className="cl-screen__over">
              {t("classroom.over")} <a href={link("/classroom")}>{t("classroom.to_classroom")}</a>
            </p>
          )}
          <div className="cl-screen__do">
            {lesson.state === "planned" ? <Button key="start" kind="primary" icon="play" onClick={turn} aria-keyshortcuts="Space">{t("classroom.do.start")}</Button>
              : s.state !== "ended" && <Button key="ask" kind="primary" icon="mic" onClick={() => setAsking(true)}>{t("classroom.ask")}</Button>}
            {s.state !== "ended" && <Button kind="ghost" small onClick={() => setShowCode((v) => !v)}>{showCode ? t("classroom.hide_code") : t("classroom.show_code")}</Button>}
            <Button kind="ghost" small icon="fullscreen" onClick={() => void document.documentElement.requestFullscreen?.()}>{t("classroom.full_screen")}</Button>
          </div>
        </div>
      )}
      <Practice script={lesson.script} />
      {s && (
        <Dialog open={asking} title={t("classroom.ask_room")} onClose={() => setAsking(false)}>
          <AskBox session={s.id} done={(q) => q.state !== "waiting" && setAsking(false)} room />{/* a question that he does not answer now: the window stays and says where it went */}
        </Dialog>
      )}
    </div>
  );
}

// --- asking: by voice, by text, by a picture ---------------------------------------------------------------------------------------------------------------------

const PICTURE_ICON = { again: "again", example: "sparkle", not_understood: "alert", slower: "pause", help: "hand" } as const;

function AskBox({ session, done, room }: { session: string; done?: (q: Asked) => void; room?: boolean }) {
  const { t } = useTexts();
  const [text, setText] = useState("");
  const [wrong, setWrong] = useState<Refused>();
  const [mic, setMic] = useState<"" | "opening" | "open" | "sending">("");
  const [note, setNote] = useState("");
  const recorder = useRef<Recorder | null>(null), said = useRef<HTMLDivElement>(null);
  useEffect(() => { if (note || wrong) said.current?.scrollIntoView({ block: "nearest" }); }, [note, wrong]); // what became of the question is never outside the window
  const sent = (q: Asked) => {
    setText("");
    setWrong(undefined);
    setNote(t(`classroom.asked.${q.state === "waiting" ? q.note || "waiting" : q.state}`));
    done?.(q);
  };
  const ask = (body: { way: "text" | "picture"; text?: string; picture?: string }) => call<Asked>("POST", `/classroom/sessions/${session}/ask`, body).then(sent, setWrong);
  const press = async () => {
    if (mic) return;
    setMic("opening");
    setNote("");
    void call("POST", `/classroom/sessions/${session}/listening`, { on: true }).catch(() => undefined);
    try {
      recorder.current = new Recorder();
      await recorder.current.start();
      setMic("open");
    } catch {
      setMic("");
      recorder.current = null;
      void call("POST", `/classroom/sessions/${session}/listening`, { on: false }).catch(() => undefined);
      setNote(t("classroom.mic_refused"));
    }
  };
  const release = async () => {
    const r = recorder.current;
    if (!r) return;
    recorder.current = null;
    setMic("sending");
    const sound = await r.stop();
    if (sound.length < 3200) {
      setMic("");
      void call("POST", `/classroom/sessions/${session}/listening`, { on: false }).catch(() => undefined);
      setNote(t("classroom.mic_short"));
      return;
    }
    await sendVoice(session, sound).then(sent, () => setNote(t("problem.mistake")));
    setMic("");
  };
  return (
    <div className="cl-ask">
      <form className="cl-ask__text" onSubmit={(e) => (e.preventDefault(), text.trim() && void ask({ way: "text", text }))}>
        <TextInput label={room ? t("classroom.type_room") : t("classroom.type")} value={text} onChange={(e) => setText(e.target.value)} maxLength={500} autoComplete="off" data-first />
        <Button kind="primary" type="submit" icon="chat" disabled={!text.trim()}>{t("classroom.send")}</Button>
      </form>
      <div ref={said}>
        <Wrong error={wrong} />
        {note && <p className="cl-note" role="status">{note}</p>}
      </div>
      <fieldset className="cl-pictures">
        <legend>{t("classroom.pictures")}</legend>
        <div className="cl-pictures__grid">
          {PICTURES.map((p) => (
            <button key={p} type="button" className="cl-picture" onClick={() => void ask({ way: "picture", picture: p })}>
              <Icon name={PICTURE_ICON[p]} size={28} />
              <span>{t(`classroom.picture.${p}`)}</span>
            </button>
          ))}
        </div>
      </fieldset>
      <div className="cl-voice">
        <button type="button" className={`cl-hold ${mic === "open" ? "cl-hold--on" : ""}`} aria-pressed={mic === "open"}
          onPointerDown={(e) => (e.button === 0 && (e.currentTarget.setPointerCapture(e.pointerId), void press()))}
          onPointerUp={() => void release()} onPointerCancel={() => void release()}
          onKeyDown={(e) => (e.key === " " || e.key === "Enter") && !e.repeat && (e.preventDefault(), void press())}
          onKeyUp={(e) => (e.key === " " || e.key === "Enter") && void release()}
          onClick={(e) => !e.detail && void (mic === "open" ? release() : press())}>
          <Icon name="mic" size={22} />
          {{ "": t("classroom.hold"), opening: t("classroom.mic_opens"), open: t("classroom.speak_now"), sending: t("classroom.sending") }[mic]}
        </button>
        <span className="cl-muted ks-more">{t("classroom.voice_hint")}</span>
      </div>
    </div>
  );
}

// --- the student ---------------------------------------------------------------------------------------------------------------------------------------------

function StudentClass({ params }: { params: Record<string, string> }) {
  const { t, simple } = useTexts();
  const [hand, setHand] = useState(false);
  const [mine, setMine] = useState<Asked[]>([]);
  const [answer, setAnswer] = useState<{ asked: string; text: string; sure: boolean; practice: string } | null>(null);
  const [quiz, setQuiz] = useState<unknown>(undefined);
  const [sound, setSound] = useState(false);
  const [camera, setCamera] = useState(0); // as on the big screen
  const [wrong, setWrong] = useState<Refused>();
  const load = useCallback(() => void call<Asked[]>("GET", `/classroom/sessions/${params.id}/my-questions`).then(setMine, () => undefined), [params.id]);
  const lesson = useLesson(params.id, "student", (m: Message) => {
    if (m.kind === "hand") setHand(!!m.data.up);
    if (m.kind === "asked") load();
    if (m.kind === "camera") setCamera((n) => n + 1);
    // A question of the lesson for everybody: module 5 sends it with classroom.send(..., "quiz", {"question": ...}).
    if (m.kind === "quiz") setQuiz(m.data.question ?? null);
    if (m.kind === "answer" && (m.age ?? 0) < Number(m.data.seconds ?? 0)) {
      const a = m.data as unknown as { question: string; asked: string; parts: { text: string }[]; sure: boolean; practice: string };
      setAnswer({ asked: a.asked, text: a.parts.map((p) => p.text).join(" "), sure: a.sure, practice: a.practice ?? "" });
    }
  });
  // the question of a quiz in class shown before this page opened comes with the first load (module 5)
  useEffect(() => void call<{ question: unknown }>("GET", `/learning/lessons/${params.id}/now`).then((r) => setQuiz((q: unknown) => (q === undefined ? r.question : q)), () => undefined), [params.id]);
  useEffect(load, [load]);
  const s = lesson.session;
  if (lesson.error) return <><PageHead title={t("classroom.title")} /><Refusal error={lesson.error} again={lesson.again} back="/classroom/lessons" /></>;
  if (!s) return <Busy />;
  if (!s.joined) {
    return (
      <>
        <PageHead title={s.lesson_title} text={s.class_name} />
        <Notice kind="info" title={t("classroom.not_joined")}>
          <Button kind="primary" onClick={() => call<Session>("POST", `/classroom/sessions/${s.id}/enter`).then(() => lesson.again(), setWrong)}>{t("classroom.join")}</Button>
        </Notice>
        <Wrong error={wrong} />
      </>
    );
  }
  const raise = () => call<Session>("POST", `/classroom/sessions/${s.id}/hand`, { up: !hand }).then(() => setHand(!hand), setWrong);
  return (
    <>
      <PageHead title={s.lesson_title} text={`${s.class_name} · ${t("classroom.ai_note", { name: s.avatar_name })}`}>
        <Button kind={hand ? "primary" : "secondary"} icon="hand" aria-pressed={hand} onClick={() => void raise()}>{hand ? t("classroom.hand_down") : t("classroom.hand_up")}</Button>
      </PageHead>
      {s.state === "ended" && <Notice kind="info" title={t("classroom.over")} />}
      <Offered name="camera.Sign" session={s.id} turn={camera} more />
      {quiz != null && (
        <Card title={t("classroom.quiz")}>
          <Offered name="learning.Question" question={quiz} onAnswer={() => setQuiz(null)} otherwise={<p>{t("classroom.quiz_later")}</p>} />
        </Card>
      )}
      <div className="cl-student">
        <div className="cl-student__board">
          <Stage lesson={lesson} sound={sound} small />
          <Check label={t("classroom.sound_here")} checked={sound} onChange={(e) => setSound(e.target.checked)} />
          <Practice script={lesson.script} />
        </div>
        <div className="cl-student__ask">
          <Card title={t("classroom.ask_title")}>
            {s.state === "ended" ? <p>{t("classroom.over")}</p> : <AskBox session={s.id} done={(q) => setMine((m) => [q, ...m])} />}
          </Card>
          {answer && (
            <Card title={t("classroom.answer_title")}>
              <p className="cl-muted" dir="auto">{answer.asked}</p>
              <p className="cl-answer" dir="auto">{answer.text}</p>
              {answer.practice && <p className="cl-practice">{t("classroom.practice.title")} {t(`classroom.practice.${answer.practice}`)}</p>}
            </Card>
          )}
          {mine.length > 0 && (
            <Extra title={t("classroom.my_questions")}><Card title={simple ? undefined : t("classroom.my_questions")}>
              <ul className="cl-list">
                {mine.map((q) => (
                  <li key={q.id} className="cl-item">
                    <span dir="auto">{q.text || t(`classroom.picture.${q.picture || "voice"}`)}</span>
                    <QuestionPill q={q} />
                  </li>
                ))}
              </ul>
            </Card></Extra>
          )}
        </div>
      </div>
      <Wrong error={wrong} />
    </>
  );
}

function QuestionPill({ q }: { q: Asked }) {
  const { t } = useTexts();
  const kind = q.state === "answered" || q.state === "done" ? "good" : q.state === "not_sure" || q.state === "skipped" ? "info" : "warning";
  return <Pill kind={kind}>{t(`classroom.question.${q.state}`)}</Pill>;
}

// --- the console of the teacher --------------------------------------------------------------------------------------------------------------------------------

function Console({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const [people, setPeople] = useState<Member[]>([]);
  const [questions, setQuestions] = useState<Asked[]>([]);
  const [wrong, setWrong] = useState<Refused>();
  const [ending, setEnding] = useState(false);
  const [saying, setSaying] = useState("");
  const [speaking, setSpeaking] = useState<Record<string, string>>({});
  const [camera, setCamera] = useState(0); // as on the big screen
  const [, setTick] = useState(0);
  const loadPeople = useCallback(() => void call<Member[]>("GET", `/classroom/sessions/${params.id}/people`).then(setPeople, () => undefined), [params.id]);
  const loadQuestions = useCallback(() => void call<Asked[]>("GET", `/classroom/sessions/${params.id}/questions`).then(setQuestions, () => undefined), [params.id]);
  const lesson = useLesson(params.id, "console", (m) => {
    if (m.kind === "joined" || m.kind === "hand" || m.kind === "hands") loadPeople();
    if (m.kind === "question") (loadQuestions(), loadPeople());
    if (m.kind === "camera") setCamera((n) => n + 1);
    // A student holds "Ask": only a sign for the teacher. It never stops the lesson.
    if (m.kind === "speaking") setSpeaking((all) => ({ ...Object.fromEntries(Object.entries(all).filter(([p]) => p !== m.data.person)), ...(m.data.on ? { [String(m.data.person)]: String(m.data.name) } : {}) }));
  });
  useEffect(() => (loadPeople(), loadQuestions()), [loadPeople, loadQuestions]);
  useEffect(() => {
    const i = setInterval(() => setTick((n) => n + 1), 500);
    return () => clearInterval(i);
  }, []);
  const s = lesson.session;
  const act = useCallback((what: string, more: Record<string, string> = {}) => {
    if (!s) return;
    if (what === "stop" || what === "take_over" || what === "end") silence();
    void call<Session>("POST", `/classroom/sessions/${s.id}/do`, { what, ...more }).then(() => setWrong(undefined), setWrong);
  }, [s]);
  // The keys of the console: space stops him or lets him go on, M mutes, T takes over.
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (!s || e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.code === "Space" && !(e.target instanceof HTMLButtonElement)) (e.preventDefault(), act(lesson.state === "running" ? "stop" : lesson.state === "planned" ? "start" : "go_on"));
      if (e.code === "KeyM") act(lesson.muted ? "unmute" : "mute");
      if (e.code === "KeyT" && lesson.state !== "taken_over") act("take_over");
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [s, act, lesson.state, lesson.muted]);
  if (lesson.error) return <><PageHead title={t("classroom.console")} /><Refusal error={lesson.error} again={lesson.again} /></>;
  if (!s || !lesson.script) return <Busy />;
  const script = lesson.script, at = clockNow(lesson.clock, lesson.since, script.length), i = stepAt(script.steps, at.t);
  const now = i >= 0 ? script.steps[i] : null, next = script.steps[i + 1] ?? null;
  const state = lesson.state, hands = people.filter((p) => p.hand_up), waiting = questions.filter((q) => q.state === "waiting" || q.state === "not_sure");
  const minutes = (x: number) => `${Math.floor(x / 60)}:${String(Math.floor(x % 60)).padStart(2, "0")}`;
  const decide = (q: Asked, what: "yes" | "skip" | "done") => call<Asked[]>("POST", `/classroom/sessions/${s.id}/questions/${q.id}`, { what }).then(setQuestions, setWrong);
  const here = (p: Member) => call<Member[]>("POST", `/classroom/sessions/${s.id}/here`, { person_id: p.person_id, way: "seat" }).then(setPeople, setWrong);
  return (
    <>
      <PageHead title={`${s.lesson_title} · ${s.class_name}`} text={t("classroom.console_about", { name: s.avatar_name })}>
        <StatePill state={state} />
        <span className="cl-code-chip" aria-label={`${t("classroom.code")}: ${s.code.split("").join(" ")}`}>{t("classroom.code")}: <b>{s.code}</b></span>
        <a className="uav-btn uav-btn--secondary ks-btn--small" href={link(`/classroom/screen/${s.id}`)} {...newTab}>
          <Icon name="browser" size={18} />{t("classroom.open_screen")}
        </a>
      </PageHead>
      {lesson.line === "lost" && <Notice kind="warning" title={t("classroom.banner.line")} />}
      <Wrong error={wrong} />
      <section className="cl-controls" aria-label={t("classroom.controls")}>
        {state === "planned" && <Button kind="primary" icon="play" onClick={() => act("start")}>{t("classroom.do.start")}</Button>}
        {state === "running" && <Button kind="danger" icon="pause" onClick={() => act("stop")} aria-keyshortcuts="Space">{t("classroom.do.stop")}</Button>}
        {state === "paused" && <Button kind="primary" icon="play" onClick={() => act("go_on")} aria-keyshortcuts="Space">{t("classroom.do.go_on")}</Button>}
        {state === "taken_over" && <Button kind="primary" icon="user" onClick={() => act("give_back")}>{t("classroom.do.give_back", { name: s.avatar_name })}</Button>}
        {state !== "ended" && state !== "taken_over" && state !== "planned" && <Button icon="user" onClick={() => act("take_over")} aria-keyshortcuts="T">{t("classroom.do.take_over")}</Button>}
        {state !== "ended" && <Button icon="voice" aria-pressed={lesson.muted} onClick={() => act(lesson.muted ? "unmute" : "mute")} aria-keyshortcuts="M">{lesson.muted ? t("classroom.do.unmute") : t("classroom.do.mute")}</Button>}
        {state !== "ended" && state !== "planned" && <Button icon="again" onClick={() => act("back")}>{t("classroom.do.back")}</Button>}
        {state !== "ended" && <Button kind="ghost" onClick={() => setEnding(true)}>{t("classroom.do.end")}</Button>}
        <p className="cl-keys cl-muted">{t("classroom.keys")}</p>
      </section>
      <div className="cl-console">
        <div className="cl-console__main">
          <Card title={t("classroom.now_next")}>
            <div className="cl-progress" role="progressbar" aria-label={t("classroom.progress")} aria-valuemin={0} aria-valuemax={Math.round(script.length)} aria-valuenow={Math.round(at.t)} aria-valuetext={`${minutes(at.t)} / ${minutes(script.length)}`}>
              <span style={{ inlineSize: `${(100 * at.t) / Math.max(1, script.length)}%` }} />
            </div>
            <p className="cl-muted">{minutes(at.t)} / {minutes(script.length)}</p>
            <dl className="cl-now">
              <dt>{t("classroom.now_says")}</dt>
              <dd dir="auto">{state === "taken_over" ? t("classroom.status.taken_over") : now?.say || "—"}</dd>
              <dt>{t("classroom.next")}</dt>
              <dd dir="auto">{next ? next.say || t(`classroom.event.${next.event.split(".")[0]}`) : t("classroom.end_of_lesson")}</dd>
            </dl>
            {next && state !== "ended" && (
              <div className="ks-row">
                {state === "paused" && <Button kind="primary" small icon="check" onClick={() => act("go_on")}>{t("classroom.next_yes")}</Button>}
                <Button small onClick={() => act("skip", { step: next.id })}>{t("classroom.next_skip")}</Button>
              </div>
            )}
          </Card>
          <Card title={t("classroom.say_title", { name: s.avatar_name })}>
            <form className="cl-say" onSubmit={(e) => (e.preventDefault(), saying.trim() && void call("POST", `/classroom/sessions/${s.id}/say`, { text: saying }).then(() => setSaying(""), setWrong))}>
              <TextInput label={t("classroom.say_label")} hint={t("classroom.say_hint")} value={saying} onChange={(e) => setSaying(e.target.value)} maxLength={300} />
              <Button type="submit" icon="chat" disabled={!saying.trim() || state === "ended"}>{t("classroom.say_go")}</Button>
            </form>
          </Card>
          <Card title={t("classroom.questions_title", { n: waiting.length })}>
            <Check label={t("classroom.approval", { name: s.avatar_name })} checked={s.approval} onChange={(e) => act(e.target.checked ? "approval_on" : "approval_off")} />
            {questions.length === 0 ? <Empty title={t("classroom.no_questions")} /> : (
              <ul className="cl-list">
                {questions.map((q) => (
                  <li key={q.id} className="cl-question">
                    <div className="cl-question__head">
                      <b>{q.who || t("classroom.from_room")}</b>
                      <span className="cl-muted">{t(`classroom.way.${q.way}`)}</span>
                      <QuestionPill q={q} />
                    </div>
                    <p dir="auto">{q.text || (q.picture ? t(`classroom.picture.${q.picture}`) : t("classroom.not_understood_voice"))}</p>
                    {q.note && q.state === "waiting" && <p className="cl-muted">{t(`classroom.note.${q.note}`)}</p>}
                    {q.state === "waiting" && q.proposal.length > 0 && <blockquote className="cl-proposal" dir="auto">{q.proposal.join(" ")}</blockquote>}
                    {q.proposal.length > 0 && q.practice && <p className="cl-practice">{t("classroom.practice.title")} {t(`classroom.practice.${q.practice}`)}</p>}
                    {(q.state === "waiting" || q.state === "not_sure") && (
                      <div className="ks-row">
                        {q.state === "waiting" && q.proposal.length > 0 && <Button kind="primary" small icon="check" onClick={() => void decide(q, "yes")} disabled={state !== "running"}>{t("classroom.q.yes", { name: s.avatar_name })}</Button>}
                        {q.state === "waiting" && q.proposal.length > 0 && <Button small onClick={() => void decide(q, "skip")}>{t("classroom.q.skip")}</Button>}
                        <Button small kind="ghost" onClick={() => void decide(q, "done")}>{t("classroom.q.done")}</Button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <div className="cl-console__side">
          <Card title={t("classroom.who_title", { n: people.filter((p) => p.here).length, of: people.length })}>
            <p className="cl-muted">{t("classroom.who_about")}</p>
            {Object.keys(speaking).length > 0 && (
              <div className="cl-hands" role="status">
                <Icon name="mic" size={20} />
                <span>{t("classroom.speaking", { names: Object.values(speaking).join(", ") })}</span>
              </div>
            )}
            {hands.length > 0 && (
              <div className="cl-hands" role="status">
                <Icon name="hand" size={20} />
                <span>{t("classroom.hands", { n: hands.length, names: hands.map((h) => h.name).join(", ") })}</span>
                <Button small kind="ghost" onClick={() => void call<Member[]>("POST", `/classroom/sessions/${s.id}/hands-down`).then(setPeople, setWrong)}>{t("classroom.hands_down")}</Button>
              </div>
            )}
            <Offered name="camera.Hands" session={s.id} turn={camera} />
            <ul className="cl-seats" aria-label={t("classroom.seat_plan")}>
              {people.map((p) => (
                <li key={p.person_id} className={`cl-seat ${p.here ? "cl-seat--here" : ""} ${p.hand_up ? "cl-seat--hand" : ""}`}>
                  <span className="cl-seat__place">{p.seat || "—"}</span>
                  <b>{p.name}</b>
                  {p.here ? (
                    <span className="cl-muted">{t(`classroom.joined_by.${p.way}`)}{p.asked + p.answers > 0 && ` · ${t("classroom.took_part", { n: p.asked + p.answers })}`}</span>
                  ) : (
                    <>
                      <span className="cl-muted">{t("classroom.not_here")}</span>
                      <Button small onClick={() => void here(p)} aria-label={t("classroom.mark_here_named", { name: p.name })}>{t("classroom.mark_here")}</Button>
                    </>
                  )}
                  {p.hand_up && <span className="cl-seat__hand"><Icon name="hand" size={16} /><span className="ks-hidden">{t("classroom.hand_raised")}</span></span>}
                </li>
              ))}
            </ul>
          </Card>
          <Card title={t("classroom.preview")}>
            <Stage lesson={lesson} sound={false} small />
            <Practice script={script} />
          </Card>
        </div>
      </div>
      <Dialog open={ending} title={t("classroom.end_title")} onClose={() => setEnding(false)}>
        <p>{t("classroom.end_text")}</p>
        <div className="ks-row">
          <Button kind="danger" onClick={() => (setEnding(false), act("end"))}>{t("classroom.do.end")}</Button>
          <Button onClick={() => setEnding(false)} data-first>{t("kit.cancel")}</Button>
        </div>
      </Dialog>
    </>
  );
}

export const pages: Page[] = [
  { path: "/classroom", title: "classroom.title", roles: ["teacher"], menu: { order: 20, icon: "play" }, view: TeacherHome },
  { path: "/classroom/lessons", title: "classroom.title", roles: ["student"], menu: { order: 20, icon: "play" }, view: StudentHome },
  { path: "/classroom/console/:id", title: "classroom.console", roles: ["teacher"], view: Console },
  { path: "/classroom/screen/:id", title: "classroom.screen", roles: ["teacher"], bare: true, view: Screen },
  { path: "/classroom/join/:code", title: "classroom.joining", roles: ["student"], view: JoinByQr },
  { path: "/classroom/class/:id", title: "classroom.my_lesson", roles: ["student"], view: StudentClass },
];
