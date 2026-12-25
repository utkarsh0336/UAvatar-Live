import { useMemo, useState } from "react";
import { Icon } from "../../components/Icon";
import { fileUrl, useLesson, type Avatar, type Lesson as OneLesson, type LessonStep } from "../api";
import { Hint, useSound } from "../ui";
import { called, type PageProps } from "./parts";

/** One moment of the lesson: a pose, what stands on the board, and one sound. */
interface Scene {
  pose: string;
  board: Line[];
  who: string;
  text: string;
  sound: string;
}
interface Line {
  row: number;
  text: string;
  color: string;
  underlined?: boolean;
}
/** The stage is 1536 x 864, as in trainer/data/poses.json: the glass of the board, and where the five lines stand. */
const GLASS = { x: 451, y: 69, width: 1050, height: 577 };
const ROWS = [170, 272, 374, 476, 578], TEXT = 680;

/** Step by step, and with every question the board as it is when the student asks. */
function scenes({ steps, questions, teacher }: OneLesson) {
  let board: Line[] = [];
  const line = (s: LessonStep, parts = s.parts.length): Line => ({ row: s.line!, text: s.parts.slice(0, parts).map((p) => p.write).join(""), color: s.color || "white" });
  const lesson: Scene[] = [], question: Scene[] = [];
  for (const s of steps) {
    const before = board;
    if (s.event === "board.new_page") board = [];
    if (s.event === "board.write") board = [...board, line(s)];
    if (s.event === "board.underline") board = board.map((l) => (l.row === s.line ? { ...l, underlined: true } : l));
    if (s.audio) lesson.push({ pose: s.event === "board.write" ? `write${s.height}` : s.event.startsWith("board.") ? "aside" : "ready", board, who: teacher, text: s.say || s.parts.map((p) => p.say).join(" "), sound: s.audio });
    for (const q of questions.filter((q) => q.at.step === s.id)) {
      const now = q.at.part ? [...before, line(s, q.at.part)] : board, note = q.side_note ? [...now, { row: s.line! + 1, text: q.side_note, color: "yellow" }] : now;
      const says = (text: string, sound: string, on = now, pose = "ready") => question.push({ pose, board: on, who: teacher, text, sound });
      question.push({ pose: "ready", board: now, who: `${q.student}, student`, text: q.shown || q.question, sound: q.question_audio });
      if (q.ready_sentence) says(q.ready_sentence, q.ready_sentence_audio);
      q.answer.forEach((text, i) => says(text, q.answer_audio[i], note, q.side_note ? "aside" : "ready"));
      if (q.then) says(q.then, q.then_audio, note);
    }
  }
  return { lesson, question };
}
const CHAPTERS = { lesson: "Sample lesson", question: "A student asks" };

/** The sample lesson of an avatar: every still picture stays as long as its sound. The real board and the moving teacher come with prompt 6 of the module. */
export function Player({ avatar }: { avatar: Avatar }) {
  const sound = useSound(), lesson = useLesson(avatar);
  const [chapter, setChapter] = useState<keyof typeof CHAPTERS>("lesson");
  const [at, setAt] = useState(0);
  const all = useMemo(() => lesson && scenes(lesson)[chapter], [lesson?.id, !!lesson, chapter]);
  if (!lesson || !all?.length) return <p className="uav-muted">The sample lesson is not there yet.</p>;

  const scene = all[at], loaded = sound.file === lesson.url(scene.sound), playing = loaded && !sound.paused;
  const run = (i: number) => {
    setAt(i);
    sound.play(lesson.url(all[i].sound), () => (i + 1 < all.length ? run(i + 1) : sound.stop()));
  };
  const step = (to: number) => {
    if (playing) return run(to);
    sound.stop();
    setAt(to);
  };
  const stands = avatar.practice || lesson.practice;
  return (
    <section aria-label={`Sample lesson: ${lesson.title}`}>
      <div className="st-chapters" role="group" aria-label="Chapters">
        {(Object.keys(CHAPTERS) as (keyof typeof CHAPTERS)[]).map((c) => (
          <button
            key={c}
            type="button"
            aria-pressed={c === chapter}
            onClick={() => {
              sound.stop();
              setChapter(c);
              setAt(0);
            }}
          >
            {CHAPTERS[c]}
          </button>
        ))}
      </div>
      <Stage avatar={avatar} scene={scene} chip={stands ? "Practice" : lesson.title} />
      <div className="st-controls">
        <button type="button" className="hm-round" disabled={at === 0} onClick={() => step(at - 1)} aria-label="Previous step">
          <Icon name="arrowLeft" size={16} />
        </button>
        <button type="button" className="hm-btn hm-btn--main" onClick={() => (loaded ? sound.toggle() : run(at + 1 === all.length ? 0 : at))}>
          <Icon name={playing ? "pause" : "play"} size={16} />
          {playing ? "Pause" : "Play"}
        </button>
        <button type="button" className="hm-round" disabled={at === all.length - 1} onClick={() => step(at + 1)} aria-label="Next step">
          <Icon name="arrowRight" size={16} />
        </button>
        <p>
          {at + 1} of {all.length}
        </p>
      </div>
      <Hint>{stands ? "Practice mode: still pictures, and the voice of the sample Eitan. " : "Still pictures with sound. "}In a real lesson the avatar moves and writes.</Hint>
    </section>
  );
}

/** One wide picture as in a video call: the teacher in front of the smart board, and what is being said. */
function Stage({ avatar, scene: { pose, board, who, text }, chip }: { avatar: Avatar; scene: Scene; chip: string }) {
  const picture = avatar.poses.find((p) => p.id === pose)?.file ?? "";
  const written = board.map((l) => l.text).join("; ");
  return (
    <div className="hm-call__picture st-scene st-stage16">
      <svg viewBox="0 0 1536 864" role="img" aria-label={`${called(avatar)} at the smart board. ${written ? `On the board: ${written}` : "The board is empty."}`}>
        <rect {...GLASS} rx="10" className="st-board" />
        {board.map((l) => (
          <text key={`${l.row} ${l.text}`} x={TEXT} y={ROWS[l.row - 1]} data-color={l.color} textDecoration={l.underlined ? "underline" : undefined}>
            {l.text}
          </text>
        ))}
        {picture && <image href={fileUrl(avatar.id, picture)} x="0" y="-40" width="960" height="960" />}
      </svg>
      <span className="hm-chip hm-call__left">{chip}</span>
      <span className="hm-chip hm-call__right">AI avatar</span>
      <div className="st-scene__text" aria-live="polite">
        <p>
          <b>{who}</b>
          {text}
        </p>
      </div>
    </div>
  );
}

export function Lesson({ avatar, open }: PageProps) {
  return (
    <>
      <h1>A lesson with {called(avatar)}</h1>
      <p className="hm-lead">The teacher and the smart board share one picture. Students can ask at any moment.</p>
      <div className="st-wide">
        <Player avatar={avatar} />
      </div>
      <div className="st-foot">
        <button type="button" className="hm-btn hm-btn--danger hm-btn--large" onClick={() => open({ at: "avatar", id: avatar.id })}>
          End lesson
        </button>
      </div>
    </>
  );
}
