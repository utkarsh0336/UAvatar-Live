import { Stage, useLesson } from "./Lesson";
import "./classroom.css";

/** `<Offered name="classroom.Live" session={id} />`: the running lesson of a session, with board, captions and the teacher, without his voice. */
export function Live({ session }: { session: string }) {
  const lesson = useLesson(session, "student");
  return <Stage lesson={lesson} sound={false} small />;
}
