import { useEffect } from "react";
import { useCall } from "../../kit/api";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { Board, Said, type Sent } from "./parts";

/** The big screen of a class when no lesson of the classroom runs: only the question that is shown now, never a right answer. */
interface BoardOut {
  quiz: string;
  title: string;
  language: string;
  state: string;
  question: Sent | null;
  answers: number;
  students: number;
}

export function BigScreen({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<BoardOut>(`/learning/quizzes/${params.id}/board`);
  useEffect(() => {
    const i = setInterval(again, 3000);
    return () => clearInterval(i);
  }, [again]);
  return (
    <div className="ln-big">
      <div className="ln-big__bar">
        <h1>{data ? <Said text={data.title} lang={data.language} /> : t("learning.board.title")}</h1>
        <a className="ln-link" href={link(`/learning/quiz/${params.id}`)}>{t("learning.board.back")}</a>
      </div>
      <Wrong error={error} again={again} />
      {!data && !error && <Busy />}
      {data && (data.question ? <Board question={data.question} answers={data.answers} students={data.students} /> : <p className="ln-big__none">{t("learning.board.none")}</p>)}
    </div>
  );
}
