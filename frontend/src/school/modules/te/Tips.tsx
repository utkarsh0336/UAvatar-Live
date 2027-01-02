import { useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { go } from "../../kit/router";
import { Btn, Chips, Fold, Ic, Lines, Link, Note, OneFold, Page, Quiet, Sheet, Tile } from "../../kit/simple";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, tell, TextInput, Wrong } from "../../kit/ui";
import { Finished, percent, useDay, type Ahead } from "./parts";

/** Counted by the service (school/modules/reports/ideas.py), never invented. */
interface Idea {
  kind: "explain" | "practise" | "catch_up" | "go_on" | "revise";
  class_id: string;
  class_name: string;
  topic: string;
  name: string;
  subject: string;
  right: number;
  of: number;
  share: number | null;
  names: string[];
  people: string[];
  lessons: number;
  since: string;
}
interface Ideas {
  ideas: Idea[];
  all: number;
}
const REASONS = ["know", "time", "own", "fit"];

/** Canvas "TeTips": one idea at a time with its reason. The teacher decides. */
export function Tips() {
  const { t, language } = useTexts(), day = useDay(), { data, error, again } = useCall<Ideas>("/reports/ideas"), ahead = useCall<Ahead>("/classroom/ahead").data;
  const [left, setLeft] = useState<Ideas>(), [open, setOpen] = useState<"" | "why" | "away">(""), [reason, setReason] = useState(""), [note, setNote] = useState(""), [wrong, setWrong] = useState<Refused>();
  const now = left ?? data;
  if (error) return <Wrong error={error} again={again} />;
  if (!now) return <Busy />;
  const i = now.ideas[0], shut = (what: string) => () => setOpen((o) => (o === what ? "" : o));
  if (!i) {
    const all = () => call<Ideas>("DELETE", "/reports/ideas").then(setLeft, setWrong);
    return (
      <Page title={t("te.tips")}>
        <Wrong error={wrong} />
        <Tile className="te-grow"><Finished title={t(now.all ? "te.tips.done" : "te.tips.none")} act={<><Btn kind="primary" href="/te">{t("te.classes")}</Btn>{now.all > 0 && <Btn icon="repeat" onClick={all}>{t("te.tips.again")}</Btn>}</>}>{t("te.tips.done_sub")}</Finished></Tile>
      </Page>
    );
  }
  const values = { topic: i.name, name: i.class_name, n: i.names.length, right: i.right, of: i.of, lessons: i.lessons, share: percent(i.share, language) };
  const slot = ahead?.slots.find((s) => s.class_id === i.class_id), when = slot ? t("te.tips.for", { name: i.class_name, when: `${day(slot.day)}${comma()}${slot.at}` }) : t("te.class_n", { name: i.class_name });
  const title = t(`te.tips.${i.kind}`, values);
  const decide = (decided: "do" | "away") => call<Ideas>("POST", "/reports/ideas", { kind: i.kind, class_id: i.class_id, topic: i.topic, decided, ...(decided === "away" && { reason, note }) }).then((next) => {
    setWrong(undefined);
    if (decided === "do" && i.kind === "revise") tell(t("te.level.revised"), "good");
    else if (decided === "do") return go(i.kind === "practise" ? `/te/quizzes?new=1&class=${i.class_id}&topic=${i.topic}&student=${i.people.join(",")}` : i.kind === "catch_up" ? `/te/students?class=${i.class_id}` : `/te/setup?class=${i.class_id}${i.kind === "explain" ? `&topic=${i.topic}` : ""}${slot ? `&day=${slot.day}&at=${slot.at}` : ""}`);
    setLeft(next), setOpen(""), setReason(""), setNote("");
  }, setWrong);
  const done = <Btn kind="primary" icon="check" onClick={() => decide("do")}>{t("te.tips.do")}</Btn>;
  return (
    <Page title={t("te.tips")} sub={t("te.of", { n: now.all - now.ideas.length + 1, of: now.all })}>
      <Wrong error={open ? undefined : wrong} />
      <Tile className="te-tip">
        <Chalk i={i} />
        <div className="te-tip__t">
          <span className="te-tip__kind"><Ic name="bulb" size={20} />{t(`te.tips.kind.${i.kind}`)}</span>
          <h2 dir="auto">{title}</h2>
          <p>{when}</p>
          <div className="sf-row sf-row--wrap">{done}<Btn onClick={() => setOpen("away")}>{t("te.tips.away")}</Btn><Btn icon="info" onClick={() => setOpen("why")}>{t("te.tips.why")}</Btn></div>
        </div>
      </Tile>
      <p className="te-decide"><Ic name="shield" size={20} />{t("te.tips.you")}</p>

      <Sheet open={open === "why"} title={t("te.tips.why_title")} sub={title} onClose={shut("why")} foot={<><Btn onClick={() => setOpen("away")}>{t("te.tips.away")}</Btn>{done}</>}>
        <Note icon="chart" title={t(`te.tips.number.${i.kind}`, values)} />
        {i.names.length > 0 && <ul className="te-words te-words--calm">{i.names.map((n) => <li key={n} dir="auto">{n}</li>)}</ul>}
        <ol className="te-steps">{[1, 2, 3].map((n) => <li key={n}><i>{new Intl.NumberFormat(language).format(n)}</i>{t(`te.tips.step.${i.kind}.${n}`, values)}</li>)}</ol>
        <OneFold>
          <Lines>
            {i.kind === "explain" && <Another klass={i.class_id} topic={i.topic} />}
            <Fold icon="info" label={t("te.tips.unknown")} value={t("te.tips.unknown_value")}><Quiet>{t("te.tips.unknown_text")}</Quiet></Fold>
            <Fold icon="file" label={t("te.tips.from")} value={t("te.tips.from_value", { name: i.class_name })}><Quiet>{subjectName(t, i.subject)}{i.subject && ". "}{t("te.tips.from_text")}</Quiet><Link href={`/reports/class/${i.class_id}`}>{t("te.reports.whole")}</Link></Fold>
            <Fold icon="shield" label={t("te.tips.never")} value={t("te.tips.never_value")}><Quiet>{t("te.tips.never_text")}</Quiet></Fold>
          </Lines>
        </OneFold>
        <Wrong error={wrong} />
      </Sheet>
      <Sheet open={open === "away"} title={t("te.tips.away")} sub={title} onClose={shut("away")} foot={<><Btn kind="ghost" onClick={() => setOpen("")}>{t("kit.back")}</Btn><Btn kind="primary" onClick={() => decide("away")}>{t("te.tips.put_away")}</Btn></>}>
        <div className="te-field"><b>{t("te.tips.reason")}</b><Chips label={t("te.tips.reason")} value={reason} options={REASONS.map((r) => ({ value: r, label: t(`te.tips.reason.${r}`) }))} set={setReason} /></div>
        <Lines><Fold icon="pen" label={t("te.live.words")} value={note || t("te.tips.if_you_like")}><TextInput label={t("te.live.words")} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} dir="auto" /></Fold></Lines>
        <Wrong error={wrong} />
      </Sheet>
    </Page>
  );
}

/** Another explanation of this topic out of the approved books. The teacher reads it, changes it if they like, and only then the class can read it. */
function Another({ klass, topic }: { klass: string; topic: string }) {
  const { t, language } = useTexts(), { data, error, again } = useCall<{ approved: Said | null; proposed: Said | null }>(`/reports/explanation?class_id=${klass}&topic=${topic}&language=${language}`);
  const [text, setText] = useState<string>(), [wrong, setWrong] = useState<Refused>(), said = data?.approved ?? data?.proposed;
  const give = () => call("POST", "/reports/explanation", { class_id: klass, topic, language, text: text ?? said!.text }).then(() => (setWrong(undefined), setText(undefined), tell(t("te.level.explain_has"), "good"), again()), setWrong);
  return (
    <Fold icon="book" label={t("te.level.explain")} value={t(data?.approved ? "te.level.explain_has" : data && !said ? "te.level.explain_none" : "te.level.explain_book")}>
      <Wrong error={wrong ?? error} />
      {!data && !error && <Busy />}
      {said && (
        <div className="te-say">
          <textarea className="uav-input" style={{ font: "inherit", height: "auto", resize: "vertical" }} aria-label={t("te.level.explain")} value={text ?? said.text} onChange={(e) => setText(e.target.value)} maxLength={1200} rows={5} dir="auto" />
          {said.source[0] && <Quiet><span dir="auto">{said.source[0]}</span></Quiet>}
          {(!data?.approved || text !== undefined) && <Btn kind="soft" icon="check" disabled={!(text ?? said.text).trim()} onClick={give}>{t("te.level.explain_ok")}</Btn>}
        </div>
      )}
    </Fold>
  );
}
interface Said {
  text: string;
  source: string[];
}

const DOTS = 20;
/** The number behind the idea, drawn in chalk: one ring for each answer, the right ones filled; with many answers, how many of twenty. */
function Chalk({ i }: { i: Idea }) {
  const { t } = useTexts(), people = i.kind === "practise" || i.kind === "catch_up" || i.kind === "revise";
  const all = people ? Math.min(DOTS, i.names.length) : Math.min(DOTS, i.of), full = people ? all : Math.round((i.share ?? 0) * all);
  return (
    <div className="te-chalkboard" aria-hidden="true">
      <span className="te-dots" data-few={all <= 10 || undefined}>{Array.from({ length: all }, (_, n) => <i key={n} data-full={n < full || undefined} />)}</span>
      <b>{people ? t("te.students_n", { n: i.names.length }) : t("te.of", { n: i.right, of: i.of })}</b>
    </div>
  );
}
