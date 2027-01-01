import { Stage, useLesson } from "./Lesson";
import "./classroom.css";

/** `<Offered name="classroom.Live" session={id} />`: the running lesson of a session, with board, captions and the teacher, without his voice. */
export function Live({ session }: { session: string }) {
  const lesson = useLesson(session, "student");
  return <Stage lesson={lesson} sound={false} small />;
}

/** For the page of a student in the simple design (modules/st): the same stage, the same channel and the same way to ask, in another frame. */
export { Practice, Said, Stage, useLesson, type Lesson } from "./Lesson";
export { clockNow, fileOf, Recorder, sendSound, sendVoice, stepAt, type Asked, type Message, type Script, type Session, type Step } from "./live";
export type { Written } from "./Board";
