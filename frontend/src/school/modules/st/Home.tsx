import { useEffect, useRef, useState, type FormEvent } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { go } from "../../kit/router";
import { Badge, Btn, Cards, Line, Lines, Link, Need, None, Note, Page, Part, Sheet, Stage, Tag, Tile } from "../../kit/simple";
import { useStart, type StartPage, type TodayLesson } from "../../kit/start";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, TextInput, tell, Wrong } from "../../kit/ui";
import type { Script, Session } from "../classroom/offers";
import type { OwnQuiz } from "./paper";
import { endOf, Subject, useDay, waits, type Quiz } from "./parts";
import type { Thing } from "./kept";
import { boardOf, linesOf, Reading } from "./Written";

/** A lesson of the timetable, with its title where the school has planned one. */
type Planned = TodayLesson & { title?: string };
const LOOK = 15_000; // the button Join comes by itself when the teacher starts, without a new load of the page

/** Canvas "St": the class that runs now, and what comes next. */
export function Home({ me }: { me: Me }) {
  const { t } = useTexts();
  const start = useStart(), quizzes = useCall<OwnQuiz[]>("/learning/quizzes"), things = useCall<Thing[]>("/st/things"), { data: calls, error, again } = useCall<Session[]>("/classroom/mine");
  const [seen, setSeen] = useState<Planned>(), [code, setCode] = useState(false);
  const day = useDay();
  useEffect(() => {
    const i = setInterval(() => document.visibilityState === "visible" && again(), LOOK);
    return () => clearInterval(i);
  }, [again]);
  const now = calls?.find((s) => s.state !== "planned") ?? calls?.[0];
  useRing(now);
  if (start.error && !start.data) return <Wrong error={start.error} again={start.again} />;
  if (!start.data || (!calls && !error)) return <Busy />;
  const page = start.data, later = [...page.lessons.filter((l) => l.now !== "done"), ...(page.next ? [page.next] : [])] as Planned[];
  const first = now ? undefined : later[0], next = (first ? later.slice(1) : later.filter((l) => l.now === "later")).slice(0, 3), open = (quizzes.data ?? []).filter(waits).slice(0, 3 - next.length);
  const last = next.length + open.length < 3 ? things.data?.[0] : undefined; // the class before, to read again
  return (
    <Page title={t("st.home.hello", { name: me.name.split(" ")[0] })}>
      <div className="st-home">
        {now ? <Now call={now} page={page} /> : first ? <Coming lesson={first} today={page.today} may={page.may_use} open={() => setSeen(first)} /> : <Tile><None icon="live" title={t("st.home.none")}>{t("st.home.none_more")}</None></Tile>}
        <Part title={t("st.home.next")} grow right={page.may_use && <Link onClick={() => setCode(true)}>{t("st.home.code")}</Link>}>
          <Cards n={1} grow gap={14}>
            {next.map((l) => (
              <Tile key={l.day + l.at} className="st-next" onClick={() => setSeen(l)}>
                <span className="st-next__at">{day(l.day, page.today)}, {l.at}</span>
                <b dir="auto">{l.title || subjectName(t, l.subject)}</b>
                <Subject name={l.subject} only={l.title ? undefined : l.teacher} />
              </Tile>
            ))}
            {open.map((q) => (
              <Tile key={q.id} className="st-next" href={`/st/quizzes/${q.id}`}>
                <span className="st-next__at">{q.due_at ? t("st.until", { when: day(q.due_at, page.today) }) : t("st.home.quiz")}{q.reminded_at ? <Tag kind="warn" icon="bell">{t("st.level.reminded")}</Tag> : q.due_at && <Tag kind="live">{t("st.home.quiz")}</Tag>}</span>
                <b dir="auto">{q.title}</b>
                <Subject name={q.subject} />
              </Tile>
            ))}
            {last && (
              <Tile className="st-next" href={`/st/things/${last.id}`}>
                <span className="st-next__at">{t("st.home.last", { when: day(last.day, page.today) })}</span>
                <b dir="auto">{last.title}</b>
                <Subject name={last.subject} />
              </Tile>
            )}
            {!next.length && !open.length && !last && <Tile mid><Badge icon="ok" kind="good" /><b className="sf-name">{t("st.home.free")}</b></Tile>}
          </Cards>
        </Part>
      </div>
      {seen && <Next lesson={seen} today={page.today} may={page.may_use} onClose={() => setSeen(undefined)} />}
      {code && <ByCode onClose={() => setCode(false)} />}
    </Page>
  );
}

/** The class that runs, or that the teacher has opened already: he at the board with what stands on it, and the one large button. */
function Now({ call: s, page }: { call: Session; page: StartPage }) {
  const { t } = useTexts();
  const { data: script } = useCall<Script>(`/classroom/sessions/${s.id}/script`);
  const [wrong, setWrong] = useState<Refused>(), [busy, setBusy] = useState(false);
  const lesson = (page.lessons as Planned[]).find((l) => l.now === "now" && l.class_name === s.class_name), runs = s.state !== "planned";
  const written = script ? boardOf(linesOf(script)).slice(0, 3) : [];
  const join = () => (setBusy(true), call<Session>("POST", `/classroom/sessions/${s.id}/enter`).then(() => go(`/st/class/${s.id}`), (e: Refused) => (setWrong(e), setBusy(false))));
  return (
    <Tile none className="st-hero" label={s.lesson_title}>
      <Stage pose="points" fill x={42} size={1.3} live={runs ? t("st.home.now") : undefined} tag={t("st.ai", { name: s.avatar_name })} lines={written.map((w, i) => (i === 2 ? { gold: w } : w))} />
      <div className="st-hero__foot">
        <div><h2 dir="auto">{s.lesson_title}</h2>{lesson ? <Subject name={lesson.subject} more={t("st.until", { when: endOf(lesson.at, lesson.minutes) })} /> : <p className="sf-quiet">{runs ? t("st.home.class", { name: s.class_name }) : t("st.home.soon")}</p>}</div>
        <Btn kind="primary" icon="live" large round onClick={() => void join()} aria-disabled={busy || undefined}>{t("st.home.join")}</Btn>
      </div>
      <Wrong error={wrong} />
    </Tile>
  );
}

/** Nothing runs: the next class, without a button that would lead nowhere. */
function Coming({ lesson: l, today, may, open }: { lesson: Planned; today: string; may: boolean; open: () => void }) {
  const { t } = useTexts();
  const when = `${useDay()(l.day, today)}${comma()}${l.at}`;
  return (
    <Tile none className="st-hero" label={l.title || subjectName(t, l.subject)}>
      <Stage pose="explains" fill x={42} size={1.5} lines={[subjectName(t, l.subject), { gold: l.at }]} />
      <div className="st-hero__foot">
        <div><h2 dir="auto">{l.title || subjectName(t, l.subject)}</h2><Subject name={l.subject} more={l.title && when} only={l.title ? undefined : when} /></div>
        {may && <Btn kind="soft" icon="bell" large round onClick={open}>{t("st.home.ring")}</Btn>}
      </div>
    </Tile>
  );
}

/** Canvas "StNext": one class of the timetable. */
function Next({ lesson: l, today, may, onClose }: { lesson: Planned; today: string; may: boolean; onClose: () => void }) {
  const { t } = useTexts();
  const [on, setOn] = useState(rings);
  const ring = async () => {
    sessionStorage.setItem(RING, "1");
    if ("Notification" in window) await Notification.requestPermission().catch(() => undefined);
    setOn(true);
  };
  return (
    <Sheet title={l.title || subjectName(t, l.subject)} sub={l.title && <Subject name={l.subject} />} onClose={onClose} foot={may && (on ? <Btn kind="primary" onClick={onClose}>{t("st.good")}</Btn> : <Btn kind="primary" icon="bell" onClick={() => void ring()}>{t("st.next.ring")}</Btn>)}>
      <Lines label={t("st.next.this")}>
        <Line lead={<Badge icon="clock" />} name={useDay()(l.day, today)} sub={t("st.next.times", { from: l.at, to: endOf(l.at, l.minutes) })} />
        <Line lead={<Badge icon="room" />} name={t("st.home.class", { name: l.class_name })} />
        <Line lead={<Badge icon="teacher" />} name={l.teacher || t("st.teacher")} sub={t("st.next.teacher")} />
      </Lines>
      {may ? on && <Note kind="good" icon="bell" title={t("st.next.rings")}>{t("st.next.open")}</Note> : <Note kind="info" title={t("st.next.young")} />}
    </Sheet>
  );
}

const RING = "uav-st-ring", rings = () => sessionStorage.getItem(RING) === "1";
/** "Tell me when it starts": as long as this page is open somewhere in the browser. Nothing is sent to anybody. */
function useRing(now?: Session) {
  const { t } = useTexts();
  const before = useRef(now?.state), id = now && now.state !== "planned" ? now.id : "";
  useEffect(() => {
    const was = before.current;
    before.current = now?.state;
    if (!id || (was && was !== "planned") || !rings()) return;
    sessionStorage.removeItem(RING);
    const said = t("st.next.now", { title: now!.lesson_title });
    tell(said, "good");
    if ("Notification" in window && Notification.permission === "granted" && document.visibilityState !== "visible") new Notification(said);
  }, [id, now, t]);
}

/** The code on the big screen of the class, as on the older page. */
function ByCode({ onClose }: { onClose: () => void }) {
  const { t } = useTexts();
  const [wrong, setWrong] = useState<Refused>();
  const join = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    void call<Session>("POST", "/classroom/join", { code: new FormData(e.currentTarget).get("code"), way: "code" }).then((s) => go(`/st/class/${s.id}`), setWrong);
  };
  return (
    <Sheet title={t("st.code.title")} sub={t("st.code.where")} onClose={onClose} foot={<><Btn onClick={onClose}>{t("kit.cancel")}</Btn><Btn kind="primary" icon="live" type="submit" form="st-code">{t("st.home.join")}</Btn></>}>
      <form id="st-code" className="ks-form" onSubmit={join}>
        <TextInput label={t("st.code.label")} name="code" required autoComplete="off" autoCapitalize="characters" spellCheck={false} maxLength={8} data-first className="st-code" dir="ltr" />
        <Wrong error={wrong} />
      </form>
    </Sheet>
  );
}

/** Canvas "StLeft": after the class. What a student says here goes to the teacher only while the class still runs; the page says which of the two it is. */
export function Left({ params }: { params: Record<string, string> }) {
  const { t } = useTexts();
  const { data: s, error, again } = useCall<Session>(`/classroom/sessions/${params.id}`), { data: script } = useCall<Script>(`/classroom/sessions/${params.id}/script`), quizzes = useCall<Quiz[]>("/learning/quizzes");
  const [how, setHow] = useState<"" | "good" | "told" | "over">(""), [read, setRead] = useState(false), [wrong, setWrong] = useState<Refused>();
  if (error && !s) return <Wrong error={error} again={again} />;
  if (!s) return <Busy />;
  const live = s.state !== "ended", quiz = quizzes.data?.find(waits);
  const help = () => (live ? call("POST", `/classroom/sessions/${s.id}/ask`, { way: "picture", picture: "help" }).then(() => setHow("told"), setWrong) : setHow("over"));
  return (
    <Page title={t(live ? "st.left.title" : "st.left.over")} act={live && <Btn icon="live" href={`/st/class/${s.id}`}>{t("st.left.again")}</Btn>}>
      <Part grow>
        <h2 className="st-ask">{t("st.left.how")}</h2>
        <Cards n={3} grow>
          <Tile className="st-choose" on={how === "good"} onClick={() => setHow("good")}><Badge icon="ok" kind="good" size={72} /><b>{t("st.left.good")}</b></Tile>
          <Tile className="st-choose" on={how === "told" || how === "over"} onClick={() => void help()}><Badge icon="users" size={72} /><b>{t("st.left.help")}</b></Tile>
          <Tile className="st-choose" onClick={() => setRead(true)}><Badge icon="repeat" kind="warn" size={72} /><b>{t("st.left.explain")}</b></Tile>
        </Cards>
        {how === "good" && <Note kind="good" title={t("st.left.thanks")} />}
        {how === "told" && <Note kind="good" title={t("st.left.told")}>{t("st.left.only")}</Note>}
        {how === "over" && <Note kind="info" title={t("st.left.late")} act={<Btn small onClick={() => setRead(true)}>{t("st.left.read")}</Btn>} />}
        <Wrong error={wrong} />
      </Part>
      <Part title={t("st.home.next")}>
        <Cards n={2} gap={12}>
          {quiz && <Need icon="quiz" text={quiz.title} act={t(quiz.started ? "st.go_on" : "st.start")} href={`/st/quizzes/${quiz.id}`} />}
          <Need icon="text" text={t("st.left.writing")} act={t("st.left.read")} onClick={() => setRead(true)} />
        </Cards>
      </Part>
      {read && script && <Reading title={s.lesson_title} lines={linesOf(script)} onClose={() => setRead(false)} />}
    </Page>
  );
}
