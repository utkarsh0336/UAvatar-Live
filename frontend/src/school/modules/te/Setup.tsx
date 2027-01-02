import { useEffect, useRef, useState, type ReactNode } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Offered } from "../../kit/offers";
import { go } from "../../kit/router";
import { Badge, Btn, Cards, Chips, Faces, Fold, Go, Ic, Line, Lines, None, Note, OneFold, Page, Quiet, Sheet, Stage, Tile, type IcName } from "../../kit/simple";
import { useStart } from "../../kit/start";
import { comma, row, subjectName, useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { Busy, Select, tell, TextInput, Wrong } from "../../kit/ui";
import type { Session } from "../classroom/offers";
import { bigScreen, Finished, runs, useAsked, useDay, type Ahead, type Group, type LessonRow, type Today } from "./parts";

/** A lesson before it is given (GET /classroom/lessons/:id). */
interface Plan {
  id: string;
  languages: { language: string }[];
  title: string;
  language: string;
  subject: string;
  minutes: number;
  steps: number;
  lines: string[];
  questions: number;
}
/** A lesson of module 21 (GET /lessons): written from a book and checked by the teacher. */
interface Written {
  id: string;
  title: string;
  state: "draft" | "checked" | "approved" | "withdrawn";
  topic: string;
  book: string;
  pages: string;
}
type Step = "class" | "topic" | "when" | "done";
const ORDER: Step[] = ["class", "topic", "when", "done"];

/** Canvas "TeSetup" to "TeSetupDone": which class, what, when; one question after the other. */
export function Setup() {
  const { t } = useTexts(), asked = useAsked(), day = useDay();
  const now = useCall<Today>("/classroom/today"), ahead = useCall<Ahead>("/classroom/ahead?days=14"), written = useCall<Written[]>("/lessons"), school = useStart().data;
  const [klass, setKlass] = useState(asked.get("class") ?? "");
  const [lesson, setLesson] = useState(""), [avatar, setAvatar] = useState(""), [language, setLanguage] = useState("");
  const [step, setStep] = useState<Step>(klass ? "topic" : "class");
  const [made, setMade] = useState<Session>();
  const [when, setWhen] = useState("");
  const [open, setOpen] = useState<"" | "files" | "other" | "day" | "rest">("");
  const [wrong, setWrong] = useState<Refused>();
  const plan = useCall<Plan>(lesson ? `/classroom/lessons/${lesson}` : "").data, chosen = plan?.id === lesson ? plan : undefined;
  // an idea of the AI names a topic: the approved lesson about it is chosen already
  const topic = asked.get("topic"), about = topic && written.data && now.data ? written.data.find((w) => w.topic === topic && now.data!.lessons.some((l) => l.id === w.id))?.id : undefined;
  useEffect(() => void (about && (setLesson(about), setStep("when"))), [about]);
  useEffect(() => setLanguage(""), [lesson]); // another lesson begins in its own language
  const error = now.error ?? ahead.error;
  if (error) return <Wrong error={error} again={() => (now.again(), ahead.again())} />;
  if (!now.data || !ahead.data || !school) return <Busy />;
  const { classes, lessons, avatars } = now.data, { slots, faces, taught } = ahead.data, today = school.today;
  const group = classes.find((k) => k.id === klass) as (Group & { avatar_id?: string | null }) | undefined, about_ = lessons.find((l) => l.id === lesson);
  // who teaches: the one chosen here, else the one that the School Master chose for the grade. As long as that is not known, no name is said, never a wrong one.
  const who = avatars.find((a) => a.id === (avatar || group?.avatar_id)) ?? (avatars.length === 1 ? avatars[0] : undefined), name = made?.avatar_name || who?.name || t("kit.ai_teacher");
  const mine = slots.filter((s) => s.class_id === klass), free = mine.filter((s) => !s.session_id || s.session_id === asked.get("instead"));
  const hour = asked.get("at"), first = free.find((s) => s.day === asked.get("day") && s.at === hour), two = [...(first ? [first] : []), ...free.filter((s) => s !== first)].slice(0, 2);
  const at = ORDER.indexOf(step), running = now.data.sessions.find((s) => s.class_id === klass && runs(s));

  /** Plans the lesson: for a day and an hour, or for now. A lesson that it replaces is taken back first. */
  const make = async (later?: { day: string; at: string }) => {
    setWrong(undefined);
    const tab = later ? undefined : bigScreen();
    try {
      const old = asked.get("instead");
      if (old && !made) await call("POST", `/classroom/sessions/${old}/do`, { what: "end" });
      const session = await call<Session>("POST", "/classroom/sessions", { class_id: klass, lesson_id: lesson, ...(avatar && { avatar_id: avatar }), ...(language && { language }), ...later });
      setOpen("");
      if (!later) return tab?.show(session.id), go(`/te/live?id=${session.id}`);
      setMade(session);
      setWhen(`${day(later.day, today)}${comma()}${later.at}`);
      setStep("done");
    } catch (e) {
      tab?.drop();
      setWrong(e as Refused);
    }
  };
  const back = () => call("POST", `/classroom/sessions/${made!.id}/do`, { what: "end" }).then(() => (tell(t("te.taken_back"), "good"), setMade(undefined), setStep("when"), ahead.again()), setWrong);

  return (
    <Page title={t("te.setup")}>
      <Trail at={at} answers={[group?.name, about_?.name, when]} open={(i) => (made ? undefined : setStep(ORDER[i]))} />
      <Wrong error={wrong} />
      {step === "class" && (
        <>
          <Question>{t("te.setup.which")}</Question>
          <Cards n={Math.min(3, Math.max(2, classes.length))} gap={20} grow least={300}>
            {classes.map((k: Group) => {
              const next = slots.find((s) => s.class_id === k.id), names = faces.find((f) => f.class_id === k.id)?.names ?? [];
              return (
                <Tile key={k.id} mid onClick={() => (setKlass(k.id), setAvatar(""), setStep("topic"))} className="te-pick">
                  <b dir="auto">{k.name}</b>
                  {next && <span className="sf-quiet">{t("te.setup.next", { when: `${day(next.day, today)}${comma()}${next.at}` })}</span>}
                  <Faces names={[...names, ...Array(Math.max(0, k.students - names.length)).fill("")]} />
                </Tile>
              );
            })}
          </Cards>
        </>
      )}
      {step === "topic" && topic && !about && written.data && (() => {
        const waits = written.data.find((w) => w.topic === topic && (w.state === "draft" || w.state === "checked"));
        return <Note icon="info" title={t("te.setup.no_lesson")} act={<Btn small href={waits ? `/lessons/${waits.id}` : "/lessons/new"}>{t(waits ? "te.setup.check" : "te.setup.chapter")}</Btn>} />;
      })()}
      {step === "topic" && (
        <Topics lessons={lessons} grade={group?.grade ?? 0} last={(id) => taught.find((x) => x.lesson_id === id && x.class_id === klass)?.day} today={today}
          waiting={(written.data ?? []).filter((w) => w.state === "draft" || w.state === "checked")} choose={(id) => (setLesson(id), setStep("when"))} open={setOpen} />
      )}
      {step === "when" && (
        <>
          <Question>{t("te.setup.when")}</Question>
          <Cards n={4} grow least={230}>
            <Pick green icon={running ? "live" : "play"} name={t(running ? "te.setup.runs" : "te.start_now")} sub={t(running ? "te.setup.runs_sub" : "te.setup.now_sub")} onClick={() => (running ? go(`/te/live?id=${running.id}`) : void make())} />
            {two.map((s) => <Pick key={s.day + s.at} icon="calendar" name={day(s.day, today)} sub={s.at} onClick={() => void make({ day: s.day, at: s.at })} />)}
            <Pick icon="clock" name={t("te.setup.another")} sub={t("te.setup.another_sub")} onClick={() => setOpen("day")} />
          </Cards>
          <Tile><Line icon="gear" name={t("te.setup.rest")} sub={chosen ? row([LANGUAGES.find((l) => l.code === (language || chosen.language))?.name ?? chosen.language, t("te.minutes", { n: Math.max(1, Math.round(chosen.minutes)) })], comma()) : undefined} right={<Btn small onClick={() => setOpen("rest")}>{t("te.setup.look")}</Btn>} /></Tile>
        </>
      )}
      {step === "done" && made && (
        <div className="te-halves">
          <Tile className="te-grow"><Finished title={t("te.setup.planned")} act={<><Btn kind="primary" href="/te">{t("te.classes")}</Btn><Btn kind="warn" onClick={back}>{t("te.take_back")}</Btn></>}>{group?.name}, {when}</Finished></Tile>
          <section className="te-seen" aria-label={t("te.setup.seen", { name: group?.name ?? "" })}>
            <b>{t("te.setup.seen", { name: group?.name ?? "" })}</b>
            <div><Stage pose="listens" lines={[{ gold: about_?.name ?? "" }]} size={1.15} /><p><b>{when}</b><span className="sf-quiet">{t("te.setup.with", { subject: subjectName(t, about_?.subject ?? ""), name })}</span></p></div>
          </section>
        </div>
      )}

      <Sheet open={open === "files"} title={t("te.setup.files")} sub={t("te.setup.files_sub")} onClose={() => setOpen("")} foot={<Btn icon="upload" href="/te/books">{t("te.setup.upload")}</Btn>}>
        <Waiting rows={(written.data ?? []).filter((w) => w.state === "draft" || w.state === "checked")} />
      </Sheet>
      <Sheet open={open === "other"} title={t("te.setup.else")} onClose={() => setOpen("")} foot={<><Btn onClick={() => setOpen("")}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="sparkle" href="/lessons/new">{t("te.setup.chapter")}</Btn></>}>
        <Quiet>{t("te.setup.other_text", { name })}</Quiet>
      </Sheet>
      <Another open={open === "day"} today={today} first={mine[0]?.at ?? "09:00"} error={open === "day" ? wrong : undefined} onClose={() => (setOpen(""), setWrong(undefined))} plan={(d, h) => make({ day: d, at: h })} />
      <Sheet open={open === "rest"} title={t("te.setup.how", { name })} sub={about_?.name} onClose={() => setOpen("")} foot={<Btn kind="primary" onClick={() => setOpen("")}>{t("te.done")}</Btn>}>
        {avatars.length > 1 && <div className="sf-col"><b>{t("te.setup.teaches")}</b><Chips label={t("te.setup.teaches")} value={avatar || who?.id} options={avatars.map((a) => ({ value: a.id, label: a.name }))} set={setAvatar} /></div>}
        {chosen && <Offered name="languages.LessonLanguage" languages={chosen.languages} value={language || chosen.language} set={setLanguage} />}
        {chosen && <Rest plan={language ? { ...chosen, language } : chosen} from={written.data?.find((w) => w.id === chosen.id)} name={name} />}
      </Sheet>
    </Page>
  );
}

/** The question of this step. The button that led here is gone: the new question has the focus, and a screen reader reads it. */
function Question({ children }: { children: ReactNode }) {
  const own = useRef<HTMLHeadingElement>(null);
  useEffect(() => void (document.activeElement === document.body && own.current?.focus({ preventScroll: true })), []);
  return <h2 className="te-ask" ref={own} tabIndex={-1}>{children}</h2>;
}

/** 1 Class, 2 Topic, 3 When. What is answered shows its answer, and a press asks it again. */
function Trail({ at, answers, open }: { at: number; answers: (string | undefined)[]; open: (i: number) => void }) {
  const { t, language } = useTexts();
  return (
    <ol className="te-trail" aria-label={t("te.setup.three")}>
      {["class", "topic", "when"].map((key, i) => {
        const word = t(`te.step.${key}`);
        return (
          <li key={key} data-now={i === at || undefined}>
            {i < at ? <button type="button" onClick={() => open(i)} aria-label={t("te.setup.again", { step: word, answer: answers[i] ?? "" })}><i><Ic name="check" size={18} weight={2.8} /></i><span dir="auto">{answers[i] || word}</span></button>
              : <span aria-current={i === at ? "step" : undefined}><i>{new Intl.NumberFormat(language).format(i + 1)}</i>{word}</span>}
          </li>
        );
      })}
    </ol>
  );
}

const SHOWN = 3;
/** The approved lessons, first those for the grade of the class and those it has not had yet; then what waits to be checked, and a new one. */
function Topics({ lessons, grade, last, today, waiting, choose, open }: { lessons: LessonRow[]; grade: number; last: (id: string) => string | undefined; today: string; waiting: Written[]; choose: (id: string) => void; open: (what: "files" | "other") => void }) {
  const { t } = useTexts(), day = useDay();
  const [all, setAll] = useState(false);
  const rank = (l: LessonRow) => (l.grade === grade ? 0 : 2) + (last(l.id) ? 1 : 0);
  const sorted = [...lessons].sort((a, b) => rank(a) - rank(b)), shown = all ? sorted : sorted.slice(0, SHOWN);
  return (
    <>
      <Question>{t("te.setup.what")}</Question>
      <Cards n={Math.min(3, Math.max(2, shown.length))} grow least={190}>
        {shown.map((l) => {
          const was = last(l.id);
          return <Pick key={l.id} icon={was ? "repeat" : "flag"} name={l.name} sub={was ? t("te.setup.last", { day: day(was, today) }) : t("te.setup.new")} onClick={() => choose(l.id)} />;
        })}
      </Cards>
      {sorted.length > shown.length && <div><Btn icon="down" onClick={() => setAll(true)}>{t("te.show_all", { n: sorted.length })}</Btn></div>}
      <Cards n={2} grow least={190}>
        <Pick icon="folder" name={t("te.setup.files")} sub={t("te.setup.waiting", { n: waiting.length })} onClick={() => open("files")} />
        <Pick icon="pen" name={t("te.setup.else")} sub={t("te.setup.other_sub")} onClick={() => open("other")} />
      </Cards>
    </>
  );
}
/** One answer to choose: a tall card on a computer, a line on a phone. */
const Pick = ({ icon, name, sub, green, onClick }: { icon: IcName; name: string; sub: ReactNode; green?: boolean; onClick: () => void }) => (
  <button type="button" className={`sf-card sf-tap te-choice${green ? " te-choice--green" : ""}`} onClick={onClick}><Badge icon={icon} size={60} /><span><b dir="auto">{name}</b><small>{sub}</small></span><Go /></button>
);

function Waiting({ rows }: { rows: Written[] }) {
  const { t } = useTexts();
  const [all, setAll] = useState(false), shown = all ? rows : rows.slice(0, 5);
  if (!rows.length) return <None icon="folder" title={t("te.setup.files_none")} />;
  return (
    <>
      <Lines>{shown.map((w) => <Line key={w.id} icon="file" name={w.title} sub={t("te.setup.pages", { pages: w.pages })} href={`/lessons/${w.id}`} />)}</Lines>
      {rows.length > shown.length && <Btn icon="down" onClick={() => setAll(true)}>{t("te.show_all", { n: rows.length })}</Btn>}
    </>
  );
}

function Another({ open, today, first, error, onClose, plan }: { open: boolean; today: string; first: string; error?: Refused; onClose: () => void; plan: (day: string, at: string) => Promise<void> }) {
  const { t, date } = useTexts();
  const days = Array.from({ length: 14 }, (_, i) => new Date(Date.parse(`${today}T12:00:00Z`) + i * 864e5).toISOString().slice(0, 10));
  const [day, setDay] = useState(days[1]), [at, setAt] = useState(first);
  return (
    <Sheet open={open} title={t("te.setup.another")} onClose={onClose} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="check" disabled={!at} onClick={() => plan(day, at)}>{t("te.setup.plan")}</Btn></>}>
      <div className="te-halves te-halves--close">
        <Select label={t("te.day")} value={day} onChange={(e) => setDay(e.target.value)} options={days.map((d) => ({ value: d, label: date(`${d}T12:00:00`, { weekday: "long", day: "numeric", month: "long" }) }))} />
        <TextInput label={t("te.hour")} type="time" value={at} onChange={(e) => setAt(e.target.value)} />
      </div>
      <Wrong error={error} />
    </Sheet>
  );
}

/** What is settled with the lesson itself, each in one line. */
function Rest({ plan, from, name }: { plan: Plan; from?: Written; name: string }) {
  const { t } = useTexts();
  return (
    <OneFold>
      <Lines>
        <Fold icon="sound" label={t("te.rest.speaks", { name })} value={LANGUAGES.find((l) => l.code === plan.language)?.name ?? plan.language}>
          <Quiet>{t("te.rest.speaks_text")}</Quiet><div><Btn small href="/access/students">{t("te.rest.who")}</Btn></div>
        </Fold>
        <Fold icon="folder" label={t("te.rest.from")} value={from?.book ?? t("te.rest.practice")}>{from && <Quiet>{t("te.setup.pages", { pages: from.pages })}</Quiet>}<div><Btn small href="/te/books">{t("te.rest.books")}</Btn></div></Fold>
        <Fold icon="steps" label={t("te.rest.steps")} value={`${t("te.minutes", { n: Math.max(1, Math.round(plan.minutes)) })}${comma()}${t("te.rest.steps_n", { n: plan.steps })}`}>
          <ol className="te-lines">{plan.lines.map((l, i) => <li key={i} dir="ltr">{l}</li>)}</ol>
          <div>{from ? <Btn small icon="pen" href={`/lessons/${plan.id}`}>{t("te.rest.change")}</Btn> : <Btn small icon="sparkle" href="/lessons/new">{t("te.rest.new")}</Btn>}</div>
        </Fold>
        <Fold icon="wifioff" label={t("te.rest.offline")} value={t("te.rest.offline_value")}><Quiet>{t("te.rest.offline_text")}</Quiet><div><Btn small href="/box">{t("te.rest.line")}</Btn></div></Fold>
        <Fold icon="chat" label={t("te.rest.ready")} value={t("te.rest.ready_n", { n: plan.questions })}><Quiet>{t("te.rest.ready_text", { name })}</Quiet></Fold>
      </Lines>
    </OneFold>
  );
}
