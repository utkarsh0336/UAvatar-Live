import { useEffect, useState } from "react";
import { useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { go } from "../../kit/router";
import { Badge, Btn, Cards, Chips, Line, Lines, None, Note, Page, Sheet, Tall } from "../../kit/simple";
import { comma, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { Said } from "../classroom/offers";
import { TIMES } from "../access/store";
import { Answer, Answered, Asked } from "./Answer";
import { useHelp } from "./Help";
import type { Thing } from "./kept";
import { Blocks } from "./parts";
import { drawn } from "./pictures";
import { ready, usePaper, type Item, type Paper, type Result } from "./paper";
import { useVoice } from "./voice";
import { Reading } from "./Written";

/** /st/quizzes/:id: a quiz that is open is answered here, one that came back is looked at. */
export function OneQuiz({ params, me }: { params: Record<string, string>; me: Me }) {
  const p = usePaper(params.id, me), { t } = useTexts();
  if (!p.paper) return <Page title={t("st.play.title")} back="/st/quizzes">{p.error ? <Wrong error={p.error} again={p.again} /> : <Busy />}</Page>;
  return p.paper.quiz.released_at ? <Looked id={params.id} /> : <Answering p={p} paper={p.paper} />;
}

/** Canvas "StQuizOne", "StSay", "StHelp": one question on a page. No clock runs on it; where the teacher has set a time, it says until when. */
function Answering({ p, paper }: { p: ReturnType<typeof usePaper>; paper: Paper }) {
  const { t, date } = useTexts();
  const q = paper.quiz, items = paper.items, inClass = q.place === "class";
  const firstOpen = items.findIndex((i) => !p.sent(i.id));
  const [at, setAt] = useState<number>(), [help, setHelp] = useState(false), [busy, setBusy] = useState(false), [end, setEnd] = useState(false);
  const voice = useVoice(q.language);
  // he begins where he stopped; in class the newest question of the teacher comes by itself
  useEffect(() => setAt(undefined), [inClass && items.length]);
  const there = at ?? (firstOpen < 0 ? items.length : firstOpen), item = items[there] as Item | undefined;
  const over = !!paper.until && Date.now() > new Date(paper.until).getTime() + 1000, closed = q.state !== "open" || q.sent || over;
  const until = paper.until && !closed ? t("st.play.until", { when: date(paper.until, { timeStyle: "short" }) }) : undefined;

  if (closed) return <Page title={q.title} back="/st/quizzes"><div className="st-room"><None icon="ok" title={t(q.sent ? "st.play.in" : "st.play.closed")} act={<Btn kind="primary" round large href="/st/quizzes">{t("st.play.back")}</Btn>}>{t("st.play.later")}</None></div><Told p={p} items={items} /></Page>;
  if (!inClass && !q.started)
    return (
      <Page title={q.title} back="/st/quizzes">
        <div className="st-room"><None icon="quiz" title={t("st.quizzes.questions", { n: q.questions })} act={<Btn kind="primary" round large onClick={() => void p.start()}>{t("st.start")}</Btn>}>{q.minutes && q.more_time !== null ? t("st.play.minutes", { n: Math.round(q.minutes * q.more_time) }) : t("st.play.no_clock")}</None><Wrong error={p.wrong} /></div>
      </Page>
    );
  if (!item || end) {
    const open = items.filter((i) => !p.sent(i.id)).length;
    if (inClass) return <Page title={q.title} back="/st/quizzes"><div className="st-room"><None icon="live" title={t("st.play.next_comes")}>{t("st.play.stay")}</None></div><Told p={p} items={items} /></Page>;
    return (
      <Page title={q.title} back="/st/quizzes">
        <div className="st-room">
          <None icon={open ? "quiz" : "ok"} title={open ? t("st.play.open", { n: open }) : t("st.play.all")} act={<div className="st-two">
            {open > 0 && <Btn kind="primary" round large onClick={() => (setEnd(false), setAt(firstOpen))}>{t("st.go_on")}</Btn>}
            <Btn kind={open ? "line" : "primary"} round large disabled={p.waiting > 0} onClick={() => void p.handIn()}>{t(open ? "st.play.hand_as_is" : "st.play.hand_in")}</Btn>
          </div>}>{t(open ? "st.play.open_more" : "st.play.once")}</None>
          <Wrong error={p.wrong} />
        </div>
        <Told p={p} items={items} />
      </Page>
    );
  }
  const draft = p.draft(item.id), sent = p.sent(item.id), can = ready(item, draft.given), nextOpen = [...items.keys()].map((i) => (there + 1 + i) % items.length).find((i) => i !== there && !p.sent(items[i].id));
  const on = () => (nextOpen === undefined || nextOpen < there ? setEnd(true) : setAt(nextOpen));
  const send = async () => {
    setBusy(true);
    await p.send(item);
    setBusy(false);
    if (inClass) setAt(items.length);
    else if (nextOpen === undefined) setEnd(true);
    else setAt(nextOpen);
  };
  return (
    <Page title={t("st.play.at", { a: item.n, b: q.questions })} sub={until} back="/st/quizzes" act={<Btn icon="bulb" onClick={() => setHelp(true)}>{t("st.play.help")}</Btn>}>
      <div className="st-play" key={item.id}>
        <Blocks n={q.questions} done={Array.from({ length: q.questions }, (_, i) => !!items[i] && p.sent(items[i].id))} now={there} label={t("st.quizzes.so_far", { a: items.filter((i) => p.sent(i.id)).length, b: q.questions })} />
        <Asked text={item.text} />
        {sent ? <div className="sf-card sf-card--mid st-field"><Badge icon="ok" kind="good" size={56} /><Answered item={item} given={draft.given} /></div> : <Answer item={item} draft={draft} put={(d) => p.put(item.id, d)} voice={voice} />}
        <div className="st-play__foot">
          {!sent && !can && <span className="sf-quiet">{t(item.kind === "many" ? "st.play.press_many" : item.kind === "one" || item.kind === "picture" ? "st.play.press" : item.kind === "match" ? "st.play.press_each" : "st.play.write")}</span>}
          {!sent && can && <Btn kind="primary" round large disabled={busy} onClick={() => void send()}>{t("st.send")}</Btn>}
          {!inClass && <Btn kind={sent ? "primary" : "ghost"} round large={sent} onClick={on}>{t(sent ? "st.walk.next" : "st.play.skip")}</Btn>}
        </div>
      </div>
      <Told p={p} items={items} />
      {help && <HelpSheet item={item} quiz={paper} voice={voice} onClose={() => setHelp(false)} />}
    </Page>
  );
}

/** What waits on this device, and what the school did not take: said, never dropped without a word. */
function Told({ p, items }: { p: ReturnType<typeof usePaper>; items: Item[] }) {
  const { t } = useTexts();
  return (
    <>
      {p.waiting > 0 && <Note kind="info" icon="wifioff" title={t("st.play.waiting", { n: p.waiting })}>{t("st.play.waiting_more")}</Note>}
      {p.refused.length > 0 && <Note kind="warn" title={t("st.play.refused", { n: p.refused.length })}>{p.refused.map((r) => { const n = items.find((i) => i.id === r.question)?.n; return n ? t("st.play.number", { a: n }) : ""; }).filter(Boolean).join(comma())}</Note>}
    </>
  );
}

/** Canvas "StHelp": what the platform really has as help: what the question is about and where it stands, a voice of this device, a lesson again, more time. */
function HelpSheet({ item, quiz, voice, onClose }: { item: Item; quiz: Paper; voice: ReturnType<typeof useVoice>; onClose: () => void }) {
  const { t, language } = useTexts();
  const things = useCall<Thing[]>("/st/things"), { settings, set } = useHelp();
  const [open, setOpen] = useState<"" | "hint" | "time" | "steps">(""), [read, setRead] = useState<Thing>();
  const lessons = (things.data ?? []).filter((x) => x.subject === quiz.quiz.subject).slice(0, 4), topic = item.topic[language] || item.topic.en;
  if (read) return <Reading title={read.title} lines={read.steps} onClose={onClose} />;
  const back = <Btn onClick={() => setOpen("")}>{t("st.call.back")}</Btn>;
  if (open === "hint") return <Sheet title={t("st.help.hint")} width={520} foot={back} onClose={onClose}><p className="st-hint" dir="auto">{topic && t("st.help.about", { topic })}</p>{item.source && <Note kind="acc" icon="book" title={t("st.help.look")}><span dir="auto">{item.source}</span></Note>}</Sheet>;
  if (open === "steps") return <Sheet title={t("st.help.steps")} sub={t("st.help.lesson")} width={520} foot={back} onClose={onClose}><Lines>{lessons.map((l) => <Line key={l.id} icon="steps" name={l.title} sub={l.teacher} onClick={() => setRead(l)} />)}</Lines></Sheet>;
  if (open === "time")
    return (
      <Sheet title={t("st.help.time")} width={520} foot={back} onClose={onClose}>
        {quiz.until ? (
          <>
            <Chips label={t("st.help.time")} value={String(settings.more_time)} set={(v) => set({ more_time: v === "null" ? null : Number(v) })} options={TIMES.map((n) => ({ value: String(n), label: t(`st.time.${String(n).replace(".", "_")}`) }))} />
            <p className="sf-quiet">{t("st.help.time_own")}</p>
          </>
        ) : <Note kind="good" icon="clock" title={t("st.play.no_clock")} />}
      </Sheet>
    );
  return (
    <Sheet title={t("st.help.title")} width={560} onClose={onClose}>
      <Cards n={2} phone={2} gap={12}>
        <Tall top={<Badge icon="bulb" size={52} />} name={t("st.help.hint")} onClick={() => setOpen("hint")} />
        <Tall top={<Badge icon="sound" size={52} />} name={t("st.help.read")} sub={voice.reads ? undefined : t("st.help.no_voice")} disabled={!voice.reads} onClick={() => voice.say(item.text)} />
        <Tall top={<Badge icon="steps" size={52} />} name={t("st.help.steps")} sub={things.data && !lessons.length ? t("st.help.no_lesson") : undefined} disabled={!lessons.length} onClick={() => (lessons.length === 1 ? setRead(lessons[0]) : setOpen("steps"))} />
        <Tall top={<Badge icon="clock" size={52} />} name={t("st.help.time")} onClick={() => setOpen("time")} />
      </Cards>
    </Sheet>
  );
}

/** Canvas "StRight", "StNear", "StWrong": the answers that came back from the teacher, one at a time. No answer is called wrong. */
function Looked({ id }: { id: string }) {
  const { t } = useTexts();
  const { data, error, again } = useCall<Result>(`/learning/quizzes/${id}/result`), things = useCall<Thing[]>("/st/things");
  const [at, setAt] = useState(0), [read, setRead] = useState(false);
  if (!data) return <Page title={t("st.play.title")} back="/st/quizzes">{error ? <Wrong error={error} again={again} /> : <Busy />}</Page>;
  const item = data.items[at], mark = data.marks[item.id], given = data.answers[item.id], lesson = things.data?.find((x) => x.subject === data.quiz.subject);
  const how = !given || !mark ? "left" : mark.correct || mark.points >= mark.out_of ? "right" : mark.points > 0 ? "near" : "not_yet", good = how === "right", picture = item.kind === "picture" && given ? drawn(item.body.options?.[given.given.choice ?? -1] ?? "") : null;
  return (
    <Page title={t("st.play.at", { a: item.n, b: data.items.length })} sub={data.quiz.title} back="/st/quizzes">
      <div className="st-play">
        <Blocks n={data.items.length} done={at} now={at} label={t("st.play.at", { a: item.n, b: data.items.length })} />
        <section className="sf-card sf-card--none st-look" aria-live="polite">
          <div className="st-look__say" data-good={good || undefined}>
            <Badge icon={good ? "ok" : "repeat"} kind={good ? "good" : "warn"} size={76} />
            <h2>{t(`st.look.${how}`)}</h2>
            <p dir="auto">{mark?.note || t(`st.look.${how}_more`)}</p>
            <div className="st-two">
              {at < data.items.length - 1 ? <Btn kind="primary" round large onClick={() => setAt(at + 1)}>{t("st.look.next")}</Btn> : <Btn kind="primary" round large onClick={() => go("/st/quizzes")}>{t("st.look.end")}</Btn>}
              {at > 0 && <Btn round large onClick={() => setAt(at - 1)}>{t("st.walk.before")}</Btn>}
              {!good && lesson && <Btn round large onClick={() => setRead(true)}>{t("st.look.lesson")}</Btn>}
            </div>
          </div>
          <div className="st-look__own"><p dir="auto"><Said text={item.text} /></p>{given && <small>{t("st.look.yours")}</small>}{picture ?? (given && <Answered item={item} given={given.given} />)}</div>
        </section>
        <p className="sf-quiet st-play__end">{t("st.look.marks", { a: data.points, b: data.out_of })}</p>
      </div>
      {read && lesson && <Reading title={lesson.title} lines={lesson.steps} onClose={() => setRead(false)} />}
    </Page>
  );
}
