import { useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Btn, Line, Lines, None, Note, Page, Quiet, Sheet, Tile } from "../../kit/simple";
import { useStart } from "../../kit/start";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, tell, Wrong } from "../../kit/ui";

interface Place { class: string; subject: string; lesson: string; starts: string; present?: number }
interface Asked { session: string; id: string; class: string; who: string; text: string }
interface MyDay {
  practice: boolean;
  day: string;
  at: string;
  zone: string;
  by_itself: boolean;
  taught: Place[];
  questions: Asked[];
  missing: { name: string; class: string }[];
  unknown: string[];
  unfinished: (Place & { why: "stopped" | "not_begun" | "not_ended"; steps: number; of: number })[];
  to_mark: number;
  again: { class: string; class_id: string; topic: string; name: string }[];
  next: { day: string; at: string; class: string; subject: string; lesson: string } | null;
}
const MOST = 8; // names in one line; all of them stand in the whole report
const FEW = 4; // lessons in one line
/** A name or a title stays together in its own direction, also in the middle of a Hebrew or Arabic line, and the line itself runs as the page does. */
const own = (x: string) => `\u2068${x}\u2069`, line = (parts: string[]) => `${document.documentElement.dir === "rtl" ? "\u200f" : "\u200e"}${parts.join(" · ")}`;

/** `<Offered name="reports.MyEvening" />`: one line on the first page of a teacher while his newest page waits to be read, else nothing. */
export function MyEvening() {
  const { t } = useTexts(), waits = useStart().data?.steps.some((s) => s.key === "evening" && s.n);
  return waits ? <Note icon="clock" title={t("reports.mine.ready")} act={<Btn small href="/reports/evening">{t("reports.mine.read")}</Btn>} /> : null;
}

/** The own day of a teacher in three to seven lines (6.4): it comes by itself in the evening. What is not known is left out, or it says that it is not known. */
export function EveningPage() {
  const { t, language, date } = useTexts(), on = new URLSearchParams(window.location.hash.split("?")[1]).get("on") ?? "";
  const { data, error, again } = useCall<{ page: MyDay | null; evening: { at: string; on: boolean } }>(`/reports/evening/page?language=${language}${on ? `&on=${on}` : ""}`), [open, setOpen] = useState(false);
  if (!data) return <Page title={t("reports.mine.title")}>{error ? <Wrong error={error} again={again} /> : <Busy />}</Page>;
  const d = data.page, day = (iso: string, form: Intl.DateTimeFormatOptions) => date(`${iso}T12:00:00Z`, { ...form, timeZone: "UTC" });
  if (!d) return <Page title={t("reports.mine.title")}><Tile><None icon="clock" title={t("reports.mine.none")} act={<Btn href="/reports/day">{t("reports.mine.whole")}</Btn>}>{t(data.evening.on ? "reports.mine.none_sub" : "reports.mine.off_sub", { at: data.evening.at })}</None></Tile></Page>;
  const what = (x: Place) => `${own(x.class)}${comma()}${own(x.lesson || subjectName(t, x.subject))}`;
  /** The same lesson in the same class more than once (a second try, a second half) stands there once, with how often. */
  const taught = [...d.taught.reduce((m, x) => m.set(what(x), (m.get(what(x)) ?? 0) + 1), new Map<string, number>())].map(([x, n]) => (n > 1 ? `${x} (${t("reports.mine.times", { n })})` : x));
  const short = (all: string[]) => line([...all.slice(0, FEW), ...(all.length > FEW ? [t("reports.mine.more", { n: all.length - FEW })] : [])]);
  const names = (class_: string) => d.missing.filter((m) => m.class === class_).map((m) => own(m.name));
  const absent = [...new Set(d.missing.map((m) => m.class))].map((k) => `${own(k)}: ${names(k).slice(0, MOST).join(comma())}${names(k).length > MOST ? `${comma()}${t("reports.mine.more", { n: names(k).length - MOST })}` : ""}`);
  const unknown = d.unknown.map((k) => t("reports.mine.unknown", { name: own(k) })), nobody = d.taught.every((x) => !x.present);
  return (
    <Page title={t("reports.mine.title")} sub={day(d.day, { weekday: "long", day: "numeric", month: "long" })} act={<Btn icon="chart" href={`/reports/day?level=teacher&on=${d.day}`}>{t("reports.mine.whole")}</Btn>}>
      <Tile className="rp-mine">
        <Lines label={t("reports.mine.title")}>
          <Line icon="ok" name={t("reports.mine.taught", { n: d.taught.length })} sub={short(taught)} />
          {d.questions.length > 0 && <Line icon="chat" name={t("reports.mine.questions", { n: d.questions.length })} sub={line(d.questions.slice(0, 2).map((q) => own(`“${q.text}”`)))} onClick={() => setOpen(true)} />}
          <Line icon="users" name={nobody ? t("reports.mine.nobody") : d.missing.length ? t("reports.mine.missing", { n: d.missing.length }) : t(unknown.length ? "reports.mine.as_known" : "reports.mine.all_there")} sub={absent.length + unknown.length ? line([...absent, ...unknown]) : undefined} />
          {d.unfinished.length > 0 && <Line icon="pause" name={t("reports.mine.unfinished", { n: d.unfinished.length })} sub={short(d.unfinished.map((x) => `${what(x)}: ${t(`reports.mine.${x.why}`, { a: x.steps, b: x.of, at: x.starts })}`))} />}
          {d.again.length > 0 && <Line icon="repeat" name={t("reports.mine.again")} sub={short(d.again.map((x) => `${own(x.class)}: ${own(x.name)}`))} href={d.again.length === 1 ? `/te/setup?class=${d.again[0].class_id}&topic=${d.again[0].topic}` : "/te/tips"} />}
          {d.to_mark > 0 && <Line icon="quiz" name={t("reports.mine.to_mark", { n: d.to_mark })} href="/te/quizzes" />}
          {d.next && <Line icon="calendar" name={t("reports.mine.next", { day: day(d.next.day, { weekday: "long" }), at: d.next.at })} sub={line([what({ ...d.next, starts: "" }), ...(d.next.lesson ? [] : [t("reports.mine.not_ready")])])} href="/te" />}
        </Lines>
      </Tile>
      <Quiet>{t(d.by_itself ? "reports.mine.made" : "reports.mine.by_you", { at: date(d.at, { timeStyle: "short", dateStyle: "short", timeZone: d.zone }) })} {t("reports.mine.only_you")}{d.practice && ` ${t("reports.mine.practice")}`}</Quiet>
      {open && <Questions all={d.questions} changed={again} onClose={() => setOpen(false)} />}
    </Page>
  );
}

/** The questions that still wait. "Answered" is the word of the teacher, as in the lesson itself (module 2): the question is taken care of, and waits nowhere any more. */
function Questions({ all, changed, onClose }: { all: Asked[]; changed: () => void; onClose: () => void }) {
  const { t } = useTexts(), [done, setDone] = useState<string[]>([]), [wrong, setWrong] = useState<Refused>();
  const answered = (q: Asked) => void call("POST", `/classroom/sessions/${q.session}/questions/${q.id}`, { what: "done" }).then(() => (setWrong(undefined), setDone([...done, q.id]), tell(t("reports.mine.answered_ok"), "good"), changed()), setWrong);
  const left = all.filter((q) => !done.includes(q.id));
  return (
    <Sheet title={t("reports.mine.questions_title")} sub={t("reports.mine.questions_sub")} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <Wrong error={wrong} />
      {left.length ? <Lines>{left.map((q) => <Line key={q.id} icon="chat" name={q.text} sub={[q.who, q.class].filter(Boolean).map(own).join(comma())} right={<Btn small onClick={() => answered(q)}>{t("reports.mine.answered")}</Btn>} />)}</Lines> : <None icon="ok" title={t("reports.mine.no_questions")} />}
    </Sheet>
  );
}
