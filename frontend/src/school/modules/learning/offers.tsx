import { useState } from "react";
import { call, Refused, useCall } from "../../kit/api";
import { moreTime } from "../../kit/parts";
import { Chips, Fold, Quiet } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Button, Pill, Wrong, tell } from "../../kit/ui";
import { Board as Shown, Question as Asked, ready, type Given, type Item, type Sent, type Way } from "./parts";
import "./learning.css";

/** `<Offered name="learning.Question" question={...} onAnswer={...} />`: one question of a quiz in class, with every way to answer. The answer goes to module 5. */
export function Question({ question, onAnswer }: { question: Sent; onAnswer?: () => void }) {
  const { t, language } = useTexts();
  const [given, setGiven] = useState<Given>({});
  const [way, setWay] = useState<Way>("text");
  const [saved, setSaved] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const [id] = useState(() => crypto.randomUUID());
  if (!question?.id) return null;
  const item: Item = { id: question.id, n: question.n, kind: question.kind, level: 1, topic: {}, text: question.text, body: question.body ?? {}, key: null, marks: question.marks, source: "" };
  const send = () =>
    call("POST", `/learning/quizzes/${question.quiz}/answers`, { id, question_id: question.id, way, given, language }).then(
      () => {
        setSaved(true);
        const factor = moreTime(); // more time (module 8): "Saved" stays longer; without a limit the question stays until the teacher shows the next one
        if (factor !== null) setTimeout(() => onAnswer?.(), 1500 * factor);
      },
      (e: Refused) => (e.problem.code === "answered" ? (setSaved(true), onAnswer?.()) : setWrong(e)),
    );
  return (
    <div className="ln-offered">
      <Asked item={item} of={question.of} lang={question.language} given={given} onGiven={setGiven} way={way} onWay={setWay} locked={saved} />
      <Wrong error={wrong} />
      <div className="ks-row">
        {saved ? <Pill kind="good">{t("learning.play.is_saved")}</Pill> : <Button kind="primary" icon="check" disabled={!ready(item.kind, given, item)} onClick={() => void send()}>{t("learning.play.save")}</Button>}
      </div>
    </div>
  );
}

/** `<Offered name="learning.Board" question={...} />`: the question of a quiz in class on the big screen of the lesson, without its key. Nothing while there is none. */
export function Board({ question }: { question: Sent | null }) {
  if (!question?.id) return null;
  return <Shown question={question} />;
}

const MINUTES = [15, 30, 45, 60, 90];
/** `<Offered name="learning.Minutes" grade="8" />`: how many minutes of homework a day has at most, all subjects together, for one class level or "all". One line that opens; for the office. */
export function Minutes({ grade = "all" }: { grade?: string }) {
  const { t } = useTexts(), { data, again } = useCall<{ usual: number; rules: { grade: number | null; minutes: number }[] }>("/learning/homework/rules"), [wrong, setWrong] = useState<Refused>();
  if (!data) return null;
  const own = (g: number | null) => data.rules.find((r) => r.grade === g)?.minutes, now = (grade === "all" ? undefined : own(Number(grade))) ?? own(null) ?? data.usual;
  const choose = (v: string) => void call("PUT", "/learning/homework/rules", { grade: grade === "all" ? null : Number(grade), minutes: Number(v) }).then(() => (setWrong(undefined), tell(t("learning.minutes_kept"), "good"), again()), setWrong);
  return (
    <Fold icon="book" label={t("learning.homework_day")} value={t("learning.minutes_n", { n: now })}>
      <Chips label={t("learning.homework_day")} value={String(now)} set={choose} options={[...new Set([...MINUTES, now])].sort((a, b) => a - b).map((n) => ({ value: String(n), label: t("learning.minutes_n", { n }) }))} />
      <Quiet>{t("learning.homework_rule")}</Quiet>
      <Wrong error={wrong} />
    </Fold>
  );
}
