import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { call, type Refused } from "../../kit/api";
import { Offered } from "../../kit/offers";
import { useTexts } from "../../kit/texts";
import { moreTime } from "../../kit/parts";
import { Icon } from "../../kit/ui";
import { awake, clockNow, fileOf, isHushed, sing, stepAt, unhush, useChannel, voice as newVoice, type Answer, type Clock, type Filmed, type Message, type Script, type Session, type State } from "./live";
import { alone, Behind, BOARD_ALONE, change, Clip, drawTitle, Film, Inked, lookFor, room, STAGE, Still, widths, Writer, type Figure } from "./stage";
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
  said: { text: string; since: number } | null;
  listening: boolean;
  line: "opening" | "open" | "lost";
  again: () => void;
}

export function useLesson(id: string, screen: "board" | "console" | "student", on?: (m: Message) => void): Lesson {
  const [session, setSession] = useState<Session>();
  const [script, setScript] = useState<Script>();
  const [error, setError] = useState<Refused>();
  const [live, setLive] = useState({ state: "planned" as State, clock: { t: 0, playing: false, wait: 0 } as Clock, since: performance.now(), muted: false });
  const [answer, setAnswer] = useState<Lesson["answer"]>(null);
  const [said, setSaid] = useState<Lesson["said"]>(null);
  const [listening, setListening] = useState(false);
  const [turn, setTurn] = useState(0);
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
  const line = useChannel(id, screen, (m) => {
    const d = m.data;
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
    else if (m.kind === "say" && (m.age ?? 0) < 8) setSaid({ text: String(d.text), since: performance.now() - (m.age ?? 0) * 1000 });
    else if (m.kind === "hello") load();
    else if (m.kind === "listening") setListening(!!d.on);
    else if (m.kind === "script") void call<Script>("GET", `/classroom/sessions/${id}/script`).then(setScript, () => undefined);
    else if (m.kind === "approval") setSession((s) => s && { ...s, approval: !!d.on });
    mine.current?.(m);
  });
  // A listening sign never stays on by itself: after twenty seconds it goes out.
  useEffect(() => {
    if (!listening) return;
    const t = setTimeout(() => setListening(false), 20000);
    return () => clearTimeout(t);
  }, [listening]);
  return { session, script, error, ...live, answer, said, listening, line, again: useCallback(() => setTurn((n) => n + 1), []) };
}

/** A sound that comes so many seconds late begins with its first word all the same: the pause after the sentence is long enough for it. */
const LATE = 0.34;

/** What the screen shows at this moment, worked out from the lesson and the clock. */
function momentOf(lesson: Lesson, now: number) {
  const { script, state } = lesson;
  if (!script) return null;
  const at = clockNow(lesson.clock, lesson.since, script.length), i = stepAt(script.steps, at.t), step = i >= 0 ? script.steps[i] : null;
  const answering = lesson.answer && state === "running" && (now - lesson.answer.since) / 1000 < lesson.answer.a.seconds ? lesson.answer : null;
  const kind = state === "taken_over" ? "aside" : lesson.listening ? "listen" : answering ? "answer" : state === "running" && at.playing && !at.waiting && step ? "lesson" : "wait";
  return { at, step, answering, kind } as const;
}

/**
 * The big screen: the board with what he writes, Eitan himself, and the captions. `sound`: this device plays his voice (the big screen does; a phone in the
 * same room does not, unless the student turns it on).
 */
export function Stage({ lesson, sound, small, quiz }: { lesson: Lesson; sound: boolean; small?: boolean; quiz?: boolean }) {
  const { t, language } = useTexts();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [caption, setCaption] = useState("");
  const [shown, setShown] = useState<{ kind: string; part: number }>({ kind: "wait", part: 0 });
  const { script, session } = lesson;
  const sessionId = session?.id ?? "";
  const back = useMemo(() => room(), []);
  const figures = useRef(new Map<string, Figure>());
  const figure = useCallback((clip: string, pose: string): Figure | null => {
    if (!script || !sessionId) return null;
    const key = clip && script.teacher.clips[clip] ? `clip:${clip}` : script.teacher.poses[pose] ? `pose:${pose}` : script.teacher.poses.ready ? "pose:ready" : "";
    if (!key) return null;
    if (!figures.current.has(key)) {
      const [kind, name] = key.split(":"), path = kind === "clip" ? script.teacher.clips[name] : script.teacher.poses[name];
      figures.current.set(key, kind === "clip" ? new Clip(fileOf(sessionId, path)) : new Still(fileOf(sessionId, path), tipOf(script, name)));
    }
    return figures.current.get(key)!;
  }, [script, sessionId]);
  /** He writes in this pose: in the film that module 1 has made of it as soon as it is there, else his picture. In both only his hand is moved. */
  const writer = useCallback((pose: string): Figure | null => {
    const key = `writes:${pose}`, path = Object.entries(script?.teacher.clips ?? {}).find(([id]) => id.startsWith(`${pose}_`))?.[1];
    if (path && !figures.current.has(key)) figures.current.set(key, new Writer(fileOf(sessionId, path), fileOf(sessionId, path.replace(/[^/]+$/, "clip.json"))));
    const film = figures.current.get(key);
    return film?.ready() ? film : figure("", pose);
  }, [script, sessionId, figure]);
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
  const saying = useRef<{ text: string; heard: boolean; part: number; since: number } | null>(null); // the sentence of an answer that he says now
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
    const written = layOut(script, widths()), ink = new Inked(), noted = new Inked(), close = new Inked(BOARD_ALONE), closeNoted = new Inked(BOARD_ALONE);
    const behind = new Behind(), films = sound && !!script.films?.length; // his films belong to his voice: only a screen on which he is heard shows them
    let camera: Seen["camera"] = "board", looked = 0, stood = -1;
    const tick = () => {
      const l = lessonRef.current, m = momentOf(l, performance.now());
      if (m) {
        // He writes: his hand makes the strokes, and he goes along so slowly that nobody sees a step (writing.ts). Just before the first letter he turns to the board already.
        let hand = m.kind === "lesson" ? written.handAt(m.at.t) : null;
        const time = performance.now(), to: At = m.kind === "lesson" ? written.bodyAt(m.at.t) : [0, 0];
        if (Math.hypot(to[0] - goal[0], to[1] - goal[1]) > 8 + (time - before) / 2) (gap = [place[0] - to[0], place[1] - to[1]]), (since = time); // a question or a step back: he goes there softly
        goal = to;
        before = time;
        const moving = (l.state === "running" || m.kind === "listen") && !isHushed(), rtl = script.direction === "rtl", a = voice.current, heard = a && !a.paused ? a.currentTime : 0;
        // Where module 1 has filmed him speaking: his film, with the second from the sound itself.
        let seen: Seen | null = null;
        if (films && moving && m.kind === "lesson" && (!hand || WRITING.includes(m.step?.event ?? ""))) {
          seen = seenAt(script, m.at.t);
          if (seen) hand = null; // the line is written, and he turns to the class for the next sentence
          if (seen?.film && heard && m.step?.film === seen.film.id && playing.current === m.step.audio) seen.second = (m.step.film_at ?? 0) + heard;
        } else if (films && moving && m.kind === "answer" && saying.current) seen = seenSaying(script, saying.current.text, saying.current.heard, heard);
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
        const cut = (seen?.camera ?? "board") !== camera;
        camera = seen?.camera ?? "board";
        const look = lookFor(script, m.step, m.kind), f: Figure | null = seen?.film ? film : camera === "alone" ? null : hand ? writer(hand.pose) : figure(look.clip, look.pose);
        if (f !== now || cut) {
          last?.pause();
          last = cut ? null : now; // between two cameras there is no soft change
          if (cut && now !== f) now?.pause();
          const turns = !!f?.tip && !now?.tip; // to the board: at once he stands where his hand reaches the letters. Else he stays where he is, in the one picture and in the other
          left = { at: turns ? place : null, arm };
          if (cut || turns) gap = [0, 0];
          if (f !== now) f?.reset();
          now = f;
          changed = performance.now();
        }
        const rest = 1 - soft((time - since) / Math.max(500, Math.min(1600, Math.hypot(...gap) * 4)));
        place = [to[0] + gap[0] * rest, to[1] + gap[1] * rest];
        if (now === film && film) film.follow(seen!.second, moving);
        else if (moving) now?.play();
        else now?.pause();
        const s = saying.current, on = written.shownAt(m.at.t), note = m.answering && s && s.part > 0 ? written.noteAt(m.at.t, m.answering.a.side_note, (time - s.since) / 1000) : null;
        close.keep(on);
        if (camera === "near" && seen?.film) behind.draw(ctx, back, ink, note ? { ...on, done: [...on.done, ...note.done], now: [...on.now, ...note.now], words: [...on.words, ...note.words] } : on, m.at.t, seen.film);
        else {
          if (camera === "alone") alone(ctx, back);
          else ctx.drawImage(back, 0, 0);
          (camera === "alone" ? close : ink).draw(ctx, on, m.at.t);
          if (note) (camera === "alone" ? closeNoted : noted).draw(ctx, note, m.at.t);
        }
        if (l.state === "planned") drawTitle(ctx, script.title, rtl);
        const wait = !!last && !!now && !now.ready(); // the next picture is still on its way: he stays as he is
        if (wait) changed = performance.now();
        const k = Math.min(1, (performance.now() - changed) / 280);
        const moved = (who: Figure | null) => (hand && who?.tip ? reach(hand, who.tip(), place) : undefined), goes = { at: left.at ?? place, arm: moved(last) ?? left.arm };
        arm = moved(now);
        if (wait) last!.draw(ctx, l.state === "taken_over" ? 0.55 : 1, goes.at, goes.arm);
        else if (last && now && k < 1 && l.state !== "taken_over") ctx.drawImage(change(sheet, k, { who: last, ...goes }, { who: now, at: place, arm }), 0, 0);
        else {
          now?.draw(ctx, l.state === "taken_over" ? 0.55 : 1, place, arm);
          if (last && k >= 1) last = (last.pause(), null);
        }
        // The voice of the lesson follows the clock.
        const step = m.kind === "lesson" ? m.step : null, audio = voice.current;
        if (!m.answering) {
          if (step?.audio && !quiet && !isHushed()) {
            const into = m.at.t - step.start;
            if (playing.current !== step.audio) {
              playing.current = step.audio;
              audio?.pause();
              const a = newVoice();
              voice.current = a;
              void fileOf(sessionId, step.audio).then((url) => {
                if (voice.current !== a || !url) return;
                a.src = url;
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
          const said = l.said && (performance.now() - l.said.since) / 1000 < Math.max(4, l.said.text.split(" ").length / 2.2) ? l.said.text : "";
          const next = m.answering ? "" : said || (m.kind === "lesson" && m.step ? m.step.say : "");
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
  }, [script, back, figure, writer, filmed, quiet, sound, sessionId]);
  // His pictures at the board are there before he turns to it.
  useEffect(() => void Object.keys(script?.teacher.poses ?? {}).filter((p) => p.startsWith("write")).forEach((p) => (figure("", p), writer(p))), [script, figure, writer]);

  // Stop, take over, mute: the voice is silent in this very moment, before anything else.
  useEffect(() => {
    if (lesson.state !== "running" || quiet) {
      voice.current?.pause();
      playing.current = "";
    }
  }, [lesson.state, quiet]);

  // An answer: its sentences one after the other, with his sound where module 1 has made one.
  useEffect(() => {
    const a = lesson.answer;
    if (!a || lesson.state !== "running") return;
    let gone = false;
    voice.current?.pause();
    void (async () => {
      for (const [i, part] of a.a.parts.entries()) {
        if (gone || isHushed()) return;
        setCaption(part.text);
        setShown({ kind: "answer", part: i });
        const url = part.audio && !quiet ? await fileOf(sessionId, part.audio) : "";
        if (gone) return;
        saying.current = { text: part.text, heard: !!url, part: i, since: i > 1 && saying.current ? saying.current.since : performance.now() };
        if (url) {
          const s = newVoice(url);
          voice.current = s;
          playing.current = `answer:${i}`;
          await new Promise<void>((done) => {
            s.onended = () => done();
            s.onpause = () => done();
            s.onerror = () => done();
            setTimeout(done, 20000);
            void sing(s).catch(() => done());
          });
        } else await new Promise((r) => setTimeout(r, Math.max(1600, (part.text.split(" ").length / 2.4) * 1000)));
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
  }, [lesson.answer, lesson.state, quiet, sessionId]);

  if (!script || !session) return <div className="cl-stage cl-stage--empty" aria-busy="true"><p>{t("kit.loading")}</p></div>;
  const name = script.teacher.name || session.avatar_name, dir = language === "en" ? "ltr" : "rtl";
  const status = shown.kind === "hushed" && lesson.state === "running" ? t("classroom.status.paused") : lesson.state === "taken_over" ? t("classroom.status.taken_over") : lesson.state === "paused" ? t("classroom.status.paused") : lesson.state === "ended" ? t("classroom.status.ended")
    : lesson.state === "planned" ? t("classroom.status.planned") : shown.kind === "end" ? t(quiz ? "classroom.status.quiz" : "classroom.status.at_end") : lesson.listening ? t("classroom.status.listening") : shown.kind === "answer" ? t("classroom.status.answering") : t("classroom.status.teaching");
  return (
    <figure className={`cl-stage ${small ? "cl-stage--small" : ""}`} lang={script.language} dir={script.direction}>
      <canvas ref={canvas} width={STAGE.width} height={STAGE.height} role="img" aria-label={t("classroom.stage", { name })} />
      <div className="cl-chips">
        <span className="cl-chip" dir={dir} lang={language}><Icon name="sparkle" size={16} />{t("classroom.ai_teacher", { name })}</span>
        <span className={`cl-chip cl-chip--${lesson.listening ? "listen" : lesson.state}`} role="status" lang={language} dir={dir}>
          <Icon name={lesson.listening ? "mic" : lesson.state === "running" ? "voice" : lesson.state === "taken_over" ? "user" : "pause"} size={16} />
          <span>{status}{lesson.muted && <> · {t("classroom.status.muted")}</>}</span>
        </span>
      </div>
      {lesson.state === "taken_over" && <p className="cl-banner" lang={language} dir={dir}>{t("classroom.banner.taken_over")}</p>}
      {lesson.line === "lost" && <p className="cl-banner cl-banner--line" lang={language} dir={dir}>{t("classroom.banner.line")}</p>}
      {lesson.answer?.a.practice && shown.kind === "answer" && <p className="cl-tag" lang={language} dir={dir}>{t("classroom.practice.title")} {t(`classroom.practice.${lesson.answer.a.practice}`)}</p>}
      <figcaption className="cl-caption" aria-live="polite" dir="auto">
        {caption && <Offered name="access.Captions" text={caption} lang={script.language} otherwise={<p dir="auto"><Said text={caption} /></p>} />}
      </figcaption>
    </figure>
  );
}

/** The labels under the stage: what of him is only practice, said plainly (RULES: practice is labelled as practice). */
export function Practice({ script, answer = "" }: { script?: Script; answer?: string }) {
  const { t } = useTexts();
  const all = [...(script?.teacher.practice ?? []), ...(answer ? [answer] : [])];
  if (!all.length) return null;
  return <p className="cl-practice">{t("classroom.practice.title")} {all.map((p) => t(`classroom.practice.${p}`)).join(" · ")}</p>;
}

/** Maths stays one piece from left to right, also inside a sentence in Hebrew or Arabic: "נבדוק: 3x + 5 = 20". */
const MATHS = /([0-9A-Za-z()]+(?:[.,][0-9]+)?(?:\s*[-+−×÷*/=<>^]\s*[0-9A-Za-z()]+(?:[.,][0-9]+)?)+)/;
export function Said({ text }: { text: string }) {
  return <>{text.split(MATHS).map((part, i) => (i % 2 ? <bdi key={i} dir="ltr">{part}</bdi> : part))}</>;
}
