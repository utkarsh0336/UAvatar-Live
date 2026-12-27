import { useEffect, useRef, useState, type FormEvent } from "react";
import { call, type Refused, useCall } from "../../kit/api";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Formula, keepMath, Notice, Progress, TextInput, Wrong } from "../../kit/ui";
import { type Lesson, named, Others, picture, type Step, titled } from "./Visit";

/**
 * The demo class (task 13.6): module 1's sample lesson, played by the clock or with its sounds in the practice voice, on a board that grows stroke by stroke.
 * The visitor asks at any time, by typing: the teacher stops at once, answers from the lesson, and goes on. No sign-in, no school data. No microphone: the ear of the
 * browser would send the voice of the visitor to its maker (docs/school/RULES.md).
 */
type State = "ready" | "playing" | "paused" | "answering" | "done";
interface Answer {
  kind: string;
  language: string;
  sentences: string[];
  side_note: string;
  sounds: string[];
  left: number;
}
interface Mark {
  line: number;
  kind: "point" | "underline";
  target: string;
}
interface Board {
  lines: Record<number, string>;
  mark?: Mark;
}
interface Said {
  who: "you" | "teacher";
  text: string;
  language?: string;
}
const sound = (name: string) => `/school-api/professions/demo/sound/${encodeURIComponent(name)}`;
const BOARD_EVENTS = ["board.point", "board.underline", "board.new_page"];

function apply(board: Board, s: Step): Board {
  if (s.event === "board.new_page") return { lines: {} };
  if (s.event === "board.write" && s.line) return { lines: { ...board.lines, [s.line]: (board.lines[s.line] ?? "") + s.parts.map((p) => p.write).join("") } };
  if ((s.event === "board.point" || s.event === "board.underline") && s.line) return { ...board, mark: { line: s.line, kind: s.event === "board.point" ? "point" : "underline", target: s.target } };
  return board;
}
/** The board when the steps before `at` are over. */
const boardAt = (steps: Step[], at: number) => steps.slice(0, at).reduce(apply, { lines: {} } as Board);
/** How long a step lasts without its sound: its own seconds, or the time to read it. */
const lasts = (s: Step) => Math.max(s.seconds, (s.say || s.parts.map((p) => p.say).join(" ")).split(" ").length * 0.38, 0.8);

function wait(seconds: number, stop: AbortSignal) {
  return new Promise<void>((done) => {
    const timer = setTimeout(done, seconds * 1000);
    stop.addEventListener("abort", () => (clearTimeout(timer), done()), { once: true });
  });
}
/** Plays one sound to its end. A browser that does not play it, or a sound that does not come: the captions go on by the clock. */
function play(audio: HTMLAudioElement, name: string, seconds: number, stop: AbortSignal) {
  return new Promise<void>((done) => {
    let timer = setTimeout(end, (seconds + 4) * 1000);
    const byTheClock = () => (clearTimeout(timer), (timer = setTimeout(end, seconds * 1000)));
    function end() {
      clearTimeout(timer);
      audio.onended = audio.onerror = null;
      done();
    }
    audio.src = sound(name);
    audio.onended = end;
    audio.onerror = byTheClock;
    audio.play().catch(() => !stop.aborted && byTheClock());
    stop.addEventListener("abort", () => (audio.pause(), end()), { once: true });
  });
}

export function Demo() {
  const { t, language } = useTexts();
  const { data: lesson, error, again } = useCall<Lesson>("/professions/demo");
  if (error) return <div className="pr pr-demo"><h1 className="pr-h1">{t("professions.demo.title")}</h1><Wrong error={error} again={again} /></div>;
  if (!lesson) return <Busy />;
  return (
    <div className="pr pr-demo">
      <header className="pr-demo__head">
        <p className="pr-eyebrow">{t("professions.demo.eyebrow")}</p>
        <h1 className="pr-h1">{keepMath(titled(lesson, t))}</h1>
        <p className="pr-lead">{t("professions.demo.lead", { name: named(lesson.teacher, t) })}</p>
        {language !== lesson.language && <p className="pr-quiet">{t("professions.demo.english")}</p>}
      </header>
      <Class lesson={lesson} />
      <Notice kind="info" title={t(`professions.demo.voice.${lesson.voice}`)}><p>{t("professions.demo.private", { days: lesson.keep_days })}</p></Notice>
      <Others />
    </div>
  );
}

function Class({ lesson }: { lesson: Lesson }) {
  const { t, language } = useTexts();
  const steps = lesson.steps;
  const [state, setState] = useState<State>("ready");
  const [at, setAt] = useState(0);
  const [board, setBoard] = useState<Board>({ lines: {} });
  const [growing, setGrowing] = useState<{ step: Step; turn: number }>();
  const [caption, setCaption] = useState<{ text: string; language: string }>();
  const [side, setSide] = useState("");
  const [said, setSaid] = useState<Said[]>([]);
  const [question, setQuestion] = useState("");
  const [left, setLeft] = useState<number>();
  const [wrong, setWrong] = useState<Refused>();
  const [soundOn, setSoundOn] = useState(true);
  const audio = useRef<HTMLAudioElement>(null);
  const stop = useRef<AbortController>(undefined);
  const visit = useRef<Promise<string>>(undefined);
  const [waiting, setWaiting] = useState(false); // for the service; while he speaks an answer the next question may already come
  const now = useRef({ at: 0, state: "ready" as State, sound: true, ended: false, waiting: false, going: false });
  const talk = useRef<HTMLOListElement>(null);
  const controls = useRef<HTMLDivElement>(null), pressed = useRef(false); // Start, Pause and Go on take each other's place: the keyboard stays with them
  useEffect(() => {
    if (pressed.current && state !== "answering" && document.activeElement === document.body) controls.current?.querySelector("button")?.focus({ preventScroll: true });
  }, [state]);
  now.current = { ...now.current, at, state, sound: soundOn };

  const visitId = () => (visit.current ??= call<{ id: string }>("POST", "/professions/demo/visits", { language }).then((v) => v.id, (e) => ((visit.current = undefined), Promise.reject(e))));
  const end = (n: number) => {
    if (!visit.current || now.current.ended) return;
    now.current.ended = n >= steps.length;
    visit.current.then((id) => call("POST", `/professions/demo/visits/${id}/end`, { steps: n })).catch(() => undefined);
  };
  const halt = () => {
    stop.current?.abort();
    audio.current?.pause();
  };
  useEffect(() => () => (halt(), end(now.current.at)), []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { // the newest answer is always in sight, also in a long talk
    if (talk.current) talk.current.scrollTop = talk.current.scrollHeight;
  }, [said]);

  async function run(from: number) {
    halt();
    const own = new AbortController();
    stop.current = own;
    setState("playing");
    setWrong(undefined);
    try {
      await visitId();
    } catch (e) {
      setWrong(e as Refused);
      setState(from ? "paused" : "ready");
      return;
    }
    for (let i = from; i < steps.length; i++) {
      if (own.signal.aborted) return;
      const s = steps[i];
      setAt(i);
      if (i > from && s.event.startsWith("board.")) setSide(""); // the note belongs to the question; with the next line on the board it is over
      setBoard(boardAt(steps, BOARD_EVENTS.includes(s.event) ? i + 1 : i));
      setGrowing(s.event === "board.write" ? { step: s, turn: Date.now() } : undefined);
      if (s.say || s.parts.length) setCaption({ text: s.say || s.parts.map((p) => p.say).join(" "), language: lesson.language });
      if (s.sound && now.current.sound && audio.current) await play(audio.current, s.sound, lasts(s), own.signal);
      else await wait(lasts(s), own.signal);
      if (s.wait) await wait(s.wait, own.signal);
    }
    if (own.signal.aborted) return;
    setAt(steps.length);
    setBoard(boardAt(steps, steps.length));
    setGrowing(undefined);
    setCaption({ text: t("professions.demo.done"), language });
    setState("done");
    end(steps.length);
  }
  const pause = () => ((pressed.current = true), halt(), setState("paused"));
  /** A new demo class: a new visit with all its questions, an empty talk and the lesson from its beginning. */
  const restart = () => {
    pressed.current = true;
    halt();
    end(now.current.at);
    visit.current = undefined;
    now.current.ended = false;
    setSaid([]);
    setSide("");
    setLeft(undefined);
    return run(0);
  };

  async function ask(text: string) {
    text = text.trim();
    if (!text || now.current.waiting) return;
    now.current.waiting = true;
    pressed.current = false;
    if (now.current.state !== "answering") now.current.going = now.current.state === "playing"; // a question into an answer: after both the lesson goes on as before
    halt();
    setWaiting(true);
    setState("answering");
    setWrong(undefined);
    setQuestion("");
    setSaid((l) => [...l, { who: "you", text }]);
    try {
      const id = await visitId();
      const a = await call<Answer>("POST", `/professions/demo/visits/${id}/ask`, { text, language, at: now.current.at });
      if (a.kind === "care") now.current.going = false; // the lesson does not go on over this answer
      const words = a.sentences.join(" ");
      setSaid((l) => [...l, { who: "teacher", text: words, language: a.language }]);
      setLeft(a.left);
      setSide(a.side_note);
      setCaption({ text: words, language: a.language });
      now.current.waiting = false;
      setWaiting(false);
      const own = new AbortController();
      stop.current = own;
      if (now.current.sound && a.sounds.length && audio.current) for (const s of a.sounds) await play(audio.current, s, 4, own.signal);
      else await wait(Math.min(8, Math.max(2.5, words.split(" ").length * 0.3)), own.signal);
      if (own.signal.aborted) return;
      if (now.current.going) return void run(now.current.at);
    } catch (e) {
      now.current.waiting = false;
      setWaiting(false);
      setWrong(e as Refused);
      setSaid((l) => l.slice(0, -1)); // not answered: the question goes back into its field
      setQuestion(text);
    }
    setState(now.current.at >= steps.length ? "done" : now.current.at > 0 ? "paused" : "ready");
  }
  const send = (e: FormEvent) => (e.preventDefault(), void ask(question));

  const look = state === "playing" || state === "answering" ? "head_speaking" : question ? "head_listening" : "head_front";
  const shown = lesson.pictures.includes(look) ? look : lesson.pictures[0];
  const lineCount = Math.max(5, ...Object.keys(board.lines).map(Number), growing?.step.line ?? 0);
  const over = ["no_visit", "too_many_questions"].includes(wrong?.problem.code ?? "");

  return (
    <>
      <section className="pr-stage" aria-label={t("professions.demo.title")}>
        <figure className="pr-teacher">
          {lesson.pictures.length ? (
            lesson.pictures.map((p) => <img key={p} src={picture(p)} alt={p === shown ? t("professions.demo.teacher", { name: named(lesson.teacher, t) }) : ""} className={p === shown ? "pr-teacher__now" : ""} />)
          ) : (
            <p className="pr-teacher__away">{t("professions.portrait.none")}</p>
          )}
          <span className="pr-chip"><span className={`pr-dot pr-dot--${state}`} aria-hidden="true" />{t("professions.portrait.chip")}</span>
          <figcaption className="pr-teacher__name">
            <b>{named(lesson.teacher, t)}</b>
            <span role="status">{t(`professions.demo.state.${state}`)}</span>
          </figcaption>
        </figure>
        <div className={`pr-board${state === "playing" ? "" : " pr-board--still"}`}>
          <ol dir="ltr" lang={lesson.language} aria-label={t("professions.demo.board")}>
            {Array.from({ length: lineCount }, (_, i) => i + 1).map((n) => <Line key={n} text={board.lines[n] ?? ""} mark={board.mark?.line === n ? board.mark : undefined} growing={growing?.step.line === n ? growing : undefined} />)}
          </ol>
          {state === "ready" && (
            <div className="pr-board__start">
              <Button kind="primary" icon="play" onClick={() => ((pressed.current = true), void run(0))}>{t("professions.demo.start")}</Button>
              <span>{t("professions.demo.minutes")}</span>
            </div>
          )}
          {side && (
            <aside className="pr-side">
              <b>{t("professions.demo.side_note")}</b>
              <Formula>{side}</Formula>
            </aside>
          )}
        </div>
      </section>
      <p className="pr-caption" role="status" aria-label={t("professions.demo.caption")} lang={caption?.language} dir="auto" hidden={!caption}>{keepMath(caption?.text ?? "")}</p>
      <div className="pr-controls" ref={controls}>
        {state === "playing" && <Button kind="primary" icon="pause" onClick={pause}>{t("professions.demo.pause")}</Button>}
        {state === "paused" && <Button kind="primary" icon="play" onClick={() => ((pressed.current = true), void run(at))}>{t("professions.demo.go_on")}</Button>}
        {(state === "paused" || state === "done" || (state === "ready" && said.length > 0)) && !over && <Button icon="again" onClick={() => void restart()}>{t("professions.demo.again")}</Button>}
        {lesson.voice === "practice" && (
          <Button kind="ghost" icon={soundOn ? "voice" : "micOff"} aria-pressed={soundOn} onClick={() => (setSoundOn(!soundOn), soundOn && audio.current?.pause())}>
            {t(soundOn ? "professions.demo.sound_on" : "professions.demo.sound_off")}
          </Button>
        )}
        <div className="pr-controls__progress"><Progress label={t("professions.demo.step", { at: Math.min(at + 1, steps.length), of: steps.length })} value={state === "done" ? steps.length : at} max={steps.length} /></div>
      </div>
      <Wrong error={wrong} />
      {over && <div className="ks-row"><Button kind="primary" icon="again" onClick={() => void restart()}>{t("professions.demo.new")}</Button></div>}
      <div className="pr-demo__grid">
        <section className="pr-ask" aria-label={t("professions.demo.ask")}>
          <form onSubmit={send} className="pr-ask__form">
            <TextInput label={t("professions.demo.ask")} hint={t("professions.demo.ask.hint")} value={question} maxLength={lesson.most_letters} dir="auto"
              onChange={(e) => setQuestion(e.target.value)} />
            <div className="ks-row">
              <Button kind="primary" type="submit" icon="chat" disabled={waiting || !question.trim()}>{t("professions.demo.ask.send")}</Button>
              <p className="pr-quiet">{t("professions.demo.left", { count: left ?? lesson.most_questions })}</p>
            </div>
          </form>
          <div className="pr-tries">
            <span>{t("professions.demo.tries")}</span>
            {lesson.tries[language].map((q) => <button key={q} type="button" className="pr-try" dir="auto" disabled={waiting} onClick={() => void ask(q)}>{keepMath(q)}</button>)}
          </div>
        </section>
        <section className="pr-talk" aria-labelledby="pr-talk">
          <h2 id="pr-talk" className="pr-h3">{t("professions.demo.talk")}</h2>
          {!said.length && <p className="pr-quiet">{t("professions.demo.talk.empty")}</p>}
          <ol aria-live="polite" ref={talk} tabIndex={said.length ? 0 : undefined} aria-labelledby="pr-talk">
            {said.map((s, i) => (
              <li key={i} className={`pr-said pr-said--${s.who}`}>
                <b>{s.who === "you" ? t("professions.demo.you") : t("professions.demo.teacher", { name: named(lesson.teacher, t) })}</b>
                <span lang={s.language} dir="auto">{keepMath(s.text)}</span>
              </li>
            ))}
          </ol>
        </section>
      </div>
      <audio ref={audio} preload="none" />
    </>
  );
}

/** One line of the board. The strokes of the current step grow at the speed of the hand; a point or an underline shows where he looks. */
function Line({ text, mark, growing }: { text: string; mark?: Mark; growing?: { step: Step; turn: number } }) {
  const at = mark?.kind === "point" && mark.target ? text.indexOf(mark.target) : -1;
  return (
    <li className={`pr-line${mark?.kind === "underline" ? " pr-line--underline" : ""}`}>
      {at >= 0 ? <>{text.slice(0, at)}<mark>{mark!.target}</mark>{text.slice(at + mark!.target.length)}</> : text}
      {growing?.step.parts.map((p, i) => (
        <span key={`${growing.turn}-${i}`} className="pr-stroke" style={{ animationDelay: `${p.at}s`, animationDuration: `${Math.max(p.write_seconds, 0.3)}s` }}>{p.write}</span>
      ))}
    </li>
  );
}
