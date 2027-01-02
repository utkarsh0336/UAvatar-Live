import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LiveFace } from "../../../teacher/offers";
import { call, type Refused } from "../../kit/api";
import { scrollStop } from "../../kit/focus";
import { Offered } from "../../kit/offers";
import { useTexts } from "../../kit/texts";
import { moreTime } from "../../kit/parts";
import { Icon } from "../../kit/ui";
import { useLine } from "../box/line";
import { OwnBoard } from "./Board";
import { audible, wish } from "./clock";
import { Lively } from "./lively";
import { awake, clockNow, fileOf, isHushed, sing, stepAt, unhush, useChannel, voice as newVoice, type Answer, type Clock, type Filmed, type Message, type Script, type Session, type State } from "./live";
import { pictureOf } from "../lessons/picture";
import { change, Clip, drawTitle, Film, Hung, Inked, lookFor, room, STAGE, Still, widths, Writer, type Figure } from "./stage";
import { filmsSoon, seenAt, seenSaying, type Seen } from "./films";
import { layOut, reach, soft, tipOf, WRITING } from "./writing";

/** Everything a screen knows about the running lesson, from the service and from its channel. One channel per page. */
export interface Lesson {
  session?: Session;
  script?: Script;
  error?: Refused;
  state: State;
  clock: Clock;
  since: number;
  muted: boolean;
  answer: { a: Answer; since: number } | null;
  /** The pictures of his live face as they come, for every screen of this page. */
  face: LiveFace;
  /** online, or a line on which only words and sound go (module 9): then he is seen as a still picture. */
  calm: boolean;
  listening: boolean;
  /** Goes up when the human teacher has written something on the own board. */
  board: number;
  line: "opening" | "open" | "lost";
  again: () => void;
}

export function useLesson(id: string, screen: "board" | "console" | "student", on?: (m: Message) => void): Lesson {
  const [session, setSession] = useState<Session>();
  const [script, setScript] = useState<Script>();
  const [error, setError] = useState<Refused>();
  const [live, setLive] = useState({ state: "planned" as State, clock: { t: 0, playing: false, wait: 0 } as Clock, since: performance.now(), muted: false });
  const [answer, setAnswer] = useState<Lesson["answer"]>(null);
  const [face] = useState(() => new LiveFace()), [faced, setFaced] = useState(false);
  const { mode } = useLine(), [hidden, setHidden] = useState(document.hidden);
  useEffect(() => {
    const look = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", look);
    return () => (document.removeEventListener("visibilitychange", look), face.dispose());
  }, [face]);
  const [listening, setListening] = useState(false);
  const [turn, setTurn] = useState(0), [board, setBoard] = useState(0);
  const told = useRef<Message | null>(null), ticked = useRef<Message | null>(null); // the last state and the last clock that the channel told
  const load = useCallback(() => {
    const state = told.current, tick = ticked.current;
    call<Session>("GET", `/classroom/sessions/${id}`).then((s) => {
      const newer = told.current !== state ? told.current?.data : undefined; // the channel was quicker than this answer (a busy PC): the lesson has started or ended meanwhile
      setSession(newer ? { ...s, state: newer.state as State, muted: !!newer.muted, approval: !!newer.approval } : s);
      if (!newer) setLive((l) => ({ state: s.state, muted: s.muted, ...(ticked.current === tick ? { clock: s.clock, since: performance.now() } : { clock: l.clock, since: l.since }) }));
    }, setError);
  }, [id]);
  useEffect(load, [load, turn]);
  useEffect(() => void call<Script>("GET", `/classroom/sessions/${id}/script`).then(setScript, setError), [id, turn]);
  const mine = useRef(on);
  mine.current = on;
  const line = useChannel(id, screen, (m, picture) => {
    const d = m.data;
    if (picture) return setFaced(true), face.take(d as unknown as Parameters<LiveFace["take"]>[0], picture);
    if (m.kind === "state") {
      told.current = m;
      unhush(); // the service has answered: from now on the page follows the state it sent
      setLive((l) => ({ ...l, state: d.state as State, muted: !!d.muted, clock: d.clock as Clock, since: performance.now() }));
      if (d.state !== "running") setAnswer(null);
      setSession((s) => s && { ...s, state: d.state as State, muted: !!d.muted, approval: !!d.approval });
    } else if (m.kind === "clock") (ticked.current = m), setLive((l) => ({ ...l, clock: d as unknown as Clock, since: performance.now() }));
    else if (m.kind === "muted") setLive((l) => ({ ...l, muted: !!d.on }));
    // An answer or a sentence that is over by now is not played again (a screen that comes back after a broken line).
    else if (m.kind === "answer" && (m.age ?? 0) < Number(d.seconds ?? 0)) setAnswer({ a: d as unknown as Answer, since: performance.now() - (m.age ?? 0) * 1000 });
    // His last sentence was still being spoken when he began: now it is known how long he needs.
    else if (m.kind === "longer") setAnswer((x) => (x?.a.question === d.question ? { ...x!, a: { ...x!.a, seconds: Number(d.seconds) } } : x));
    else if (m.kind === "hello") load();
    else if (m.kind === "listening") setListening(!!d.on);
    else if (m.kind === "script") face.dispose(), void call<Script>("GET", `/classroom/sessions/${id}/script`).then(setScript, () => undefined);
    else if (m.kind === "board") setBoard((n) => n + 1);
    else if (m.kind === "approval") setSession((s) => s && { ...s, approval: !!d.on });
    mine.current?.(m);
  }, wish(screen, mode, hidden));
  // A listening sign never stays on by itself: after twenty seconds it goes out.
  useEffect(() => {
    if (!listening) return;
    const t = setTimeout(() => setListening(false), 20000);
    return () => clearTimeout(t);
  }, [listening]);
  return { session, script: useMemo(() => (faced && script ? withFace(script) : script), [script, faced]), error, ...live, answer, face, calm: mode !== "online", listening, board, line, again: useCallback(() => setTurn((n) => n + 1), []) };
}

/** A sound that comes so many seconds late begins with its first word all the same: the pause after the sentence is long enough for it. */
const LATE = 0.34;

/** What the screen shows at this moment, worked out from the lesson and the clock. */
function momentOf(lesson: Lesson, now: number) {
  const { script, state } = lesson;
  if (!script) return null;
  const at = clockNow(lesson.clock, lesson.since, script.length), i = stepAt(script.steps, at.t), step = i >= 0 ? script.steps[i] : null;
  const answering = lesson.answer && state !== "planned" && state !== "ended" && (now - lesson.answer.since) / 1000 < lesson.answer.a.seconds ? lesson.answer : null;
  const kind = answering ? "answer" : state === "taken_over" ? "aside" : lesson.listening ? "listen" : state === "running" && at.playing && !at.waiting && step ? "lesson" : "wait";
  return { at, step, answering, kind } as const;
}

/**
 * The big screen: the board with what he writes, Eitan himself, and the captions. `sound`: this device plays his voice (the big screen does; a phone in the
 * same room does not, unless the student turns it on). `helper`: the place for the small second AI of module 10, below the board; empty until that part is there.
 */
export function Stage({ lesson, sound, small, quiz, helper }: { lesson: Lesson; sound: boolean; small?: boolean; quiz?: boolean; helper?: boolean }) {
  const { t, language } = useTexts();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [caption, setCaption] = useState(""), [drawn, setDrawn] = useState(false); // drawn: his live face is the practice one
  const [shown, setShown] = useState<{ kind: string; part: number }>({ kind: "wait", part: 0 }), [hangs, setHangs] = useState(""); // hangs: the picture on the board, in words
  const { script, session } = lesson;
  const sessionId = session?.id ?? "";
  const back = useMemo(() => room(), []);
  const figures = useRef(new Map<string, Figure>()), lively = useMemo(() => new Lively(), []), calm = lesson.calm;
  const figure = useCallback((clip: string, pose: string): Figure | null => {
    if (!script || !sessionId) return null;
    const key = clip && script.teacher.clips[clip] && (!calm || figures.current.has(`clip:${clip}`)) ? `clip:${clip}` : script.teacher.poses[pose] ? `pose:${pose}` : script.teacher.poses.ready ? "pose:ready" : "";
    if (!key) return null;
    if (!figures.current.has(key)) {
      const [kind, name] = key.split(":"), path = kind === "clip" ? script.teacher.clips[name] : script.teacher.poses[name];
      figures.current.set(key, kind === "clip" ? new Clip(fileOf(sessionId, path), true, fileOf(sessionId, path.replace(/[^/]+$/, "clip.json"))) : new Still(fileOf(sessionId, path), tipOf(script, name), script.teacher.heads?.[name]));
    }
    return figures.current.get(key)!;
  }, [script, sessionId, calm]);
  /** He writes in this pose: in the film that module 1 has made of it as soon as it is there, else his picture. In both only his hand is moved. */
  const writer = useCallback((pose: string): Figure | null => {
    const key = `writes:${pose}`, path = Object.entries(script?.teacher.clips ?? {}).find(([id]) => id.startsWith(`${pose}_`))?.[1];
    if (path && sessionId && !calm && !figures.current.has(key)) figures.current.set(key, new Writer(fileOf(sessionId, path), fileOf(sessionId, path.replace(/[^/]+$/, "clip.json"))));
    const film = figures.current.get(key);
    return film?.ready() ? film : figure("", pose);
  }, [script, sessionId, figure, calm]);
  /** The film in which he says these sentences. */
  const filmed = useCallback((film: Filmed): Film => {
    const key = `film:${film.id}`;
    if (!figures.current.has(key)) figures.current.set(key, new Film(fileOf(sessionId, film.file), film));
    return figures.current.get(key) as Film;
  }, [sessionId]);
  useEffect(() => () => figures.current.forEach((f) => f.dispose()), []);

  // The voice: the sound of the step at its place, or the sentences of an answer one after the other.
  const voice = useRef<HTMLAudioElement | null>(null);
  const playing = useRef("");
  const saying = useRef<{ text: string; id: string; heard: boolean; part: number; since: number; began: number } | null>(null); // the sentence of an answer that he says now
  const quiet = !sound || lesson.muted, open = sound && lesson.state !== "ended";
  useEffect(() => (open ? awake() : undefined), [open]);
  const lessonRef = useRef(lesson);
  lessonRef.current = lesson;

  // Every picture: the board, then him; a soft change between two of his pictures, so a new movement never jumps.
  useEffect(() => {
    if (!script || !canvas.current) return;
    const ctx = canvas.current.getContext("2d")!, sheet = Object.assign(document.createElement("canvas"), { width: STAGE.width, height: STAGE.height }).getContext("2d")!;
    let frame = 0, last: Figure | null = null, now: Figure | null = null, changed = 0, before = performance.now();
    type At = readonly [number, number];
    // Where he stands, where the lesson wants him, how far he still is from there and since when, and his moved hand. Of the picture that goes: where it stays, if he does not take it along.
    let place: At = [0, 0], goal: At = [0, 0], gap: At = [0, 0], since = 0, arm: At | undefined, left: { at: At | null; arm?: At } = { at: null };
    const written = layOut(script, widths()), ink = new Inked(), noted = new Inked(), hung = new Hung(pictureOf);
    const films = sound && !calm && !!script.films?.some((f) => !f.near); // his films belong to his voice: only a screen on which he is heard shows them
    let looked = 0, stood = -1;
    const tick = () => {
      const l = lessonRef.current, m = momentOf(l, performance.now());
      if (m) {
        // He writes: his hand makes the strokes, and he goes along so slowly that nobody sees a step (writing.ts). Just before the first letter he turns to the board already.
        let hand = m.kind === "lesson" ? written.handAt(m.at.t) : null;
        const time = performance.now(), to: At = m.kind === "lesson" ? written.bodyAt(m.at.t) : [0, 0];
        if (Math.hypot(to[0] - goal[0], to[1] - goal[1]) > 8 + (time - before) / 2) (gap = [place[0] - to[0], place[1] - to[1]]), (since = time); // a question or a step back: he goes there softly
        goal = to;
        before = time;
        const moving = (l.state === "running" || m.kind === "listen" || m.kind === "answer") && !isHushed() && l.answer?.a.by !== "assistant", rtl = script.direction === "rtl", a = voice.current, heard = a && !a.paused ? a.currentTime : 0;
        // Where module 1 has filmed him speaking: his film, with the second from the sound itself.
        let seen: Seen | null = null;
        if (films && moving && m.kind === "lesson" && (!hand || WRITING.includes(m.step?.event ?? ""))) {
          seen = seenAt(script, m.at.t);
          if (seen) hand = null; // the line is written, and he turns to the class for the next sentence
          if (seen?.film && heard && m.step?.film === seen.film.id && playing.current === m.step.audio) seen.second = (m.step.film_at ?? 0) + heard;
        } else if (films && moving && m.kind === "answer" && saying.current) seen = seenSaying(script, saying.current.text, heard);
        // What he says at this moment, by the sound itself; where this device is silent, by the clock. His live face follows it.
        const rate = l.clock.rate || 1, now_ = m.kind === "answer" ? saying.current : null, say = m.kind === "lesson" && m.step?.audio ? m.step : null;
        const own = !!heard && (say ? playing.current === say.audio : !!now_), second = heard && own ? heard : say ? m.at.t - say.start : now_ ? ((time - now_.began) / 1000) * rate : 0;
        const spoken = !moving ? null : say && second <= say.seconds + 0.3 ? { id: say.id, seconds: second } : now_?.id ? { id: now_.id, seconds: second } : null;
        const face = l.face.see(spoken, time / 1000);
        setDrawn(!!face && !!l.face.label);
        const film = seen?.film ? filmed(seen.film) : null;
        if (film && film !== now && !film.holds(seen!.second)) { // it is not there yet: he is seen as without films until it is
          film.prepare(seen!.second + 0.2);
          seen = null;
        }
        if (time - looked > 200) { // what comes next is made ready before its time
          looked = time;
          if (films) for (const s of filmsSoon(script, m.at.t)) if (filmed(s.film) !== now && filmed(s.film) !== last && filmed(s.film) !== film) filmed(s.film).prepare(s.second);
          if (!quiet) for (const s of script.steps) if (s.audio && s.start > m.at.t && s.start < m.at.t + 12) void fileOf(sessionId, s.audio);
        }
        const look = lookFor(script, m.step, m.kind), f: Figure | null = seen ? film : hand ? writer(hand.pose) : figure(look.clip, look.pose);
        if (f !== now) {
          last?.pause();
          last = now;
          const turns = !!f?.tip && !now?.tip; // to the board: at once he stands where his hand reaches the letters. Else he stays where he is, in the one picture and in the other
          left = { at: turns ? place : null, arm };
          if (turns) gap = [0, 0];
          f?.reset();
          now = f;
          changed = performance.now();
        }
        const rest = 1 - soft((time - since) / Math.max(500, Math.min(1600, Math.hypot(...gap) * 4)));
        place = [to[0] + gap[0] * rest, to[1] + gap[1] * rest];
        if (now === film && film) film.follow(seen!.second, moving);
        else if (moving) now?.play();
        else now?.pause();
        const s = saying.current, on = written.shownAt(m.at.t), note = m.answering && s && s.part > 0 ? written.noteAt(m.at.t, m.answering.a.side_note, (time - s.since) / 1000) : null;
        ctx.drawImage(back, 0, 0);
        const seenNow = l.state === "planned" ? null : hung.draw(ctx, script.steps, m.at.t, !!note);
        setHangs((seenNow as { words?: string } | null)?.words ?? "");
        ink.draw(ctx, on, m.at.t);
        if (note) noted.draw(ctx, note, m.at.t);
        if (l.state === "planned") drawTitle(ctx, script.title, rtl);
        const wait = !!last && !!now && !now.ready(); // the next picture is still on its way: he stays as he is
        if (wait) changed = performance.now();
        const k = Math.min(1, (performance.now() - changed) / 280);
        const moved = (who: Figure | null) => (hand && who?.tip ? reach(hand, who.tip(), place) : undefined), goes = { at: left.at ?? place, arm: moved(last) ?? left.arm };
        arm = moved(now);
        const dim = l.state === "taken_over" && !m.answering ? 0.55 : 1, he = (who: Figure) => lively.on(who, seen?.film ? null : face); // a film has its own lips
        if (wait) he(last!).draw(ctx, dim, goes.at, goes.arm);
        else if (last && now && k < 1 && dim === 1) ctx.drawImage(change(sheet, k, { who: he(last), ...goes }, { who: he(now), at: place, arm }), 0, 0);
        else {
          // his film is still on its way and there is no picture before it: meanwhile he stands there
          const still = now && !now.ready() && !hand ? figure("", look.pose) : null;
          if (now) he(still?.ready() ? still : now).draw(ctx, dim, place, arm);
          if (last && k >= 1) last = (last.pause(), null);
        }
        // The voice of the lesson follows the clock.
        const step = m.kind === "lesson" ? m.step : null, audio = voice.current;
        if (audio && audio.playbackRate !== rate) audio.playbackRate = rate;
        if (!m.answering) {
          if (step?.audio && !quiet && !isHushed()) {
            const into = m.at.t - step.start;
            if (playing.current !== step.audio && audible(into, step.seconds)) {
              playing.current = step.audio;
              audio?.pause();
              const a = newVoice();
              voice.current = a;
              void fileOf(sessionId, step.audio).then((url) => {
                if (voice.current !== a || !url) return;
                a.src = url;
                a.defaultPlaybackRate = a.playbackRate = lessonRef.current.clock.rate || 1;
                const late = momentOf(lessonRef.current, performance.now())!.at.t - step.start;
                a.currentTime = late < LATE ? 0 : late;
                void sing(a).catch(() => undefined);
              });
            } else if (audio && audio.src && !audio.paused && audio.currentTime !== stood && Math.abs(audio.currentTime - into) > 0.6 && into < (audio.duration || 99)) audio.currentTime = stood = into; // a sound that does not move yet is waiting for the loudspeaker: it is not sent on again and again
            else if (audio && audio.src && audio.paused && !isHushed() && into < (audio.duration || 0) - 0.2) void sing(audio).catch(() => undefined);
          } else if (audio && playing.current && !playing.current.startsWith("answer:")) {
            audio.pause();
            playing.current = "";
          }
        }
        setCaption((c) => {
          const next = !m.answering && m.kind === "lesson" && m.step ? m.step.say : "";
          // more time (module 8): his last sentence stays there to be read until the next one comes, also while the lesson is stopped
          const stays = moreTime() !== 1 && l.state !== "planned" && l.state !== "ended";
          return m.answering || (stays && !next) ? c : next;
        });
        const kind = isHushed() ? "hushed" : l.state === "running" && !m.answering && m.at.t >= script.length - 0.05 ? "end" : m.kind;
        setShown((s) => (s.kind === kind ? s : { kind, part: 0 }));
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [script, back, figure, writer, filmed, quiet, sound, sessionId, calm, lively]);
  // His pictures at the board are there before he turns to it.
  useEffect(() => void Object.keys(script?.teacher.poses ?? {}).filter((p) => p.startsWith("write")).forEach((p) => (figure("", p), writer(p))), [script, figure, writer]);

  // Stop, take over, mute: the voice is silent in this very moment, before anything else. What the teacher lets him say after that is heard.
  const answer = useRef(lesson.answer);
  answer.current = lesson.answer;
  useEffect(() => {
    if ((lesson.state !== "running" && !answer.current) || quiet) {
      voice.current?.pause();
      playing.current = "";
    }
  }, [lesson.state, quiet]);

  // An answer: its sentences one after the other, with his sound where module 1 has made one.
  const asked = lesson.answer && `${lesson.answer.a.question} ${lesson.answer.since}`, silent = lesson.state === "planned" || lesson.state === "ended";
  useEffect(() => {
    const a = answer.current;
    if (!a || silent) return;
    let gone = false;
    voice.current?.pause();
    void (async () => {
      for (const [i, part] of a.a.parts.entries()) {
        if (gone || isHushed()) return;
        setCaption(part.text);
        setShown({ kind: "answer", part: i });
        const url = part.audio && !quiet ? await fileOf(sessionId, part.audio) : "";
        if (gone) return;
        const began = performance.now(), rate = lessonRef.current.clock.rate || 1;
        saying.current = { text: part.text, id: part.id ?? "", heard: !!url, part: i, since: i > 1 && saying.current ? saying.current.since : began, began };
        if (url) {
          const s = newVoice(url);
          s.defaultPlaybackRate = s.playbackRate = rate;
          voice.current = s;
          playing.current = `answer:${i}`;
          await new Promise<void>((done) => {
            s.onended = () => done();
            s.onpause = () => done();
            s.onerror = () => done();
            setTimeout(done, 25000);
            void sing(s).catch(() => done());
          });
        } else await new Promise((r) => setTimeout(r, (1000 * (part.seconds ?? Math.max(1.6, part.text.split(" ").length / 2.4))) / rate)); // a device without sound reads as long as he speaks
      }
      if (!gone) {
        playing.current = "";
        saying.current = null;
        if (moreTime() === 1) setCaption("");
      }
    })();
    return () => {
      gone = true;
      saying.current = null;
      voice.current?.pause();
    };
  }, [asked, silent, quiet, sessionId]);

  if (!script || !session) return <div className="cl-stage cl-stage--empty" aria-busy="true"><p>{t("kit.loading")}</p></div>;
  const name = script.teacher.name || session.avatar_name, dir = language === "en" ? "ltr" : "rtl";
  const own = script.own?.said[script.steps.find((s) => s.say === caption)?.id ?? ""]; // a student whose pages are in another language reads him in that one
  const status = shown.kind === "hushed" && lesson.state === "running" ? t("classroom.status.paused") : lesson.state === "taken_over" ? t("classroom.status.taken_over") : lesson.state === "paused" ? t("classroom.status.paused") : lesson.state === "ended" ? t("classroom.status.ended")
    : lesson.state === "planned" ? t("classroom.status.planned") : shown.kind === "end" ? t(quiz ? "classroom.status.quiz" : "classroom.status.at_end") : lesson.listening ? t("classroom.status.listening") : shown.kind === "answer" && lesson.answer?.a.by === "assistant" ? t("classroom.status.assistant", { name: lesson.answer.a.name || t("classroom.assistant.name") }) : shown.kind === "answer" && !lesson.answer?.a.by ? t("classroom.status.answering") : t("classroom.status.teaching");
  return (
    <figure className={`cl-stage ${small ? "cl-stage--small" : ""}`} lang={script.language} dir={script.direction}>
      <canvas ref={canvas} width={STAGE.width} height={STAGE.height} role="img" aria-label={t("classroom.stage", { name })} />
      {lesson.state === "taken_over" && <OwnBoard session={session.id} turn={lesson.board} label={t("classroom.status.taken_over")} />}
      <div className="cl-chips">
        <span className="cl-chip" dir={dir} lang={language}><Icon name="sparkle" size={16} />{t("classroom.ai_teacher", { name })}{drawn && ` · ${t("classroom.practice_face")}`}</span>
        <span className={`cl-chip cl-chip--${lesson.listening ? "listen" : lesson.state}`} role="status" lang={language} dir={dir}>
          <Icon name={lesson.listening ? "mic" : lesson.state === "running" ? "voice" : lesson.state === "taken_over" ? "user" : "pause"} size={16} />
          <span>{status}{lesson.muted && <> · {t("classroom.status.muted")}</>}</span>
        </span>
      </div>
      {lesson.state === "taken_over" && !lesson.answer && <p className="cl-banner cl-banner--theirs" lang={language} dir={dir}>{t("classroom.banner.taken_over")}</p>}
      {lesson.line === "lost" && <p className="cl-banner cl-banner--line" lang={language} dir={dir}>{t("classroom.banner.line")}</p>}
      {lesson.answer?.a.practice && shown.kind === "answer" && <p className="cl-tag" lang={language} dir={dir}>{t("classroom.practice.title")} {t(`classroom.practice.${lesson.answer.a.practice}`)}</p>}
      <figcaption className="cl-caption" aria-live="polite" dir="auto" ref={scrollStop}>
        {hangs && <p className="ks-hidden" dir="auto">{hangs}</p>}
        {caption && <Offered name="access.Captions" text={own ?? caption} lang={own ? script.own!.language : script.language} otherwise={<p dir="auto"><Said text={own ?? caption} /></p>} />}
      </figcaption>
      {helper && <div className="cl-helper" lang={language} dir={dir}><Offered name="camera.Helper" session={session.id} teacher={name} state={lesson.state} /></div>}
    </figure>
  );
}

/** His live face is here: his lips follow the voice, in the lesson and in an answer. What of the face is practice stands on his sign. */
const withFace = (s: Script): Script => ({ ...s, teacher: { ...s.teacher, practice: s.teacher.practice.filter((p) => p !== "lips" && p !== "answers") } });

/** The labels under the stage: what of him is only practice, said plainly (RULES: practice is labelled as practice). */
export function Practice({ script, answer = "" }: { script?: Script; answer?: string }) {
  const { t } = useTexts();
  const all = [...(script?.teacher.practice ?? []), ...(answer ? [answer] : [])], pc = script?.teacher.this_pc;
  // A classroom PC without internet: whose voice says what nobody recorded, and what to do where it does not hear
  const here = pc ? [...(pc.voice ? [t("classroom.this_pc.voice")] : []), ...(pc.ear === "yes" ? [] : [t(`classroom.this_pc.${pc.ear}`)])] : [];
  return (
    <>
      {all.length > 0 && <p className="cl-practice">{t("classroom.practice.title")} {all.map((p) => t(`classroom.practice.${p}`)).join(" · ")}</p>}
      {here.length > 0 && <p className="cl-practice">{here.join(" ")}</p>}
    </>
  );
}

/** Maths stays one piece from left to right, also inside a sentence in Hebrew or Arabic: "נבדוק: 3x + 5 = 20". */
const MATHS = /([0-9A-Za-z()]+(?:[.,][0-9]+)?(?:\s*[-+−×÷*/=<>^]\s*[0-9A-Za-z()]+(?:[.,][0-9]+)?)+)/;
export function Said({ text }: { text: string }) {
  return <>{text.split(MATHS).map((part, i) => (i % 2 ? <bdi key={i} dir="ltr">{part}</bdi> : part))}</>;
}
