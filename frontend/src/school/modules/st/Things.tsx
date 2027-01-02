import { useEffect, useState } from "react";
import { useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { go } from "../../kit/router";
import { Badge, Btn, Cards, Ic, None, Note, Page, Sheet, Stage, Tall, Tile, Views } from "../../kit/simple";
import { comma, subjectName, useTexts } from "../../kit/texts";
import { Busy, tell, Wrong } from "../../kit/ui";
import { Said } from "../classroom/offers";
import { useLine } from "../box/offers";
import { dropThing, keepThing, keptThings, type Thing } from "./kept";
import { Subject, useDay, type Quiz } from "./parts";
import { Art } from "./pictures";
import { useVoice } from "./voice";
import { boardOf, piecesOf, Walk } from "./Written";

const POSES = ["points", "explains", "listens"] as const, FEW = 8;
/** The end of the board: at most three lines, the last one in yellow. */
const boardLines = (x: Thing) => boardOf(x.steps).slice(-3).map((l, i, all) => (i === all.length - 1 ? { gold: l } : l));

/** Canvas "StThings", "StEx", "StThingsOff": the lessons and exercises of this student's classes, also for days without internet. */
export function Things({ params, me }: { params: Record<string, string>; me: Me }) {
  const { t } = useTexts();
  const line = useLine(), lessons = useCall<Thing[]>("/st/things"), quizzes = useCall<Quiz[]>("/learning/quizzes");
  const [kind, setKind] = useState<"lessons" | "exercises">("lessons"), [kept, setKept] = useState(() => keptThings(me.uid)), [all, setAll] = useState(false);
  const cut = line.mode === "offline" || lessons.error?.status === 0, there = lessons.data ?? (cut ? kept : undefined), saved = (id: string) => kept.some((k) => k.id === id);
  const here = (id: string) => saved(id) || (line.mode === "offline" && !!lessons.data); // module 19 loads the lessons in writing before, by itself
  useEffect(() => {
    if (!cut || !lessons.error) return;
    const i = setTimeout(() => (lessons.again(), quizzes.error && quizzes.again()), 5000); // when the line is back the rest comes by itself
    return () => clearTimeout(i);
  }, [cut, lessons.error]);
  const seen = there?.find((x) => x.id === params.id), rest = there?.filter((x) => !saved(x.id)) ?? [];
  const keep = (x: Thing) => (keepThing(me.uid, x) ? setKept(keptThings(me.uid)) : tell(t("st.things.full"), "bad"));
  const what = <Views label={t("st.things.what")} value={kind} options={[{ value: "lessons", label: t("st.things.lessons") }, { value: "exercises", label: t("st.things.exercises") }]} set={setKind} />;
  return (
    <Page title={t("st.things.title")} act={what}>
      {cut && <Note kind="info" icon="wifioff" title={t("st.things.cut")}>{t("st.things.cut_more")}</Note>}
      {kind === "exercises" ? <Exercises quizzes={quizzes} /> : !there ? (lessons.error ? <Wrong error={lessons.error} again={lessons.again} /> : <Busy />) : !there.length ? <div className="st-room"><None icon="book" title={t("st.things.none")}>{t("st.things.none_more")}</None></div> : (
        <Cards n={there.length === 3 ? 2 : Math.min(3, there.length + 1)} grow gap={18}>
          {there.slice(0, all ? undefined : FEW).map((x, i) => (
            <Tile key={x.id} none className="st-thing sf-view" href={`/st/things/${x.id}`}>
              <span className="st-thing__view" aria-hidden="true" data-dim={(cut && !here(x.id)) || undefined}><Stage pose={POSES[i % 3]} lines={boardLines(x)} /></span>
              <span className="st-thing__foot"><span><b dir="auto">{x.title}</b>{x.subject && <Subject name={x.subject} />}</span>{here(x.id) ? <span className="st-word" data-good><Ic name="ok" size={17} weight={2.3} />{t("st.things.saved")}</span> : cut && <span className="st-word">{t("st.things.waits")}</span>}</span>
              {there.length < 3 && <InShort thing={x} />}
            </Tile>
          ))}
          {there.length > FEW && !all ? <Tall top={<Badge icon="dots" size={56} />} name={t("st.all")} dash onClick={() => setAll(true)} />
            : cut && !there.every((x) => here(x.id)) ? <Tall top={<Badge icon="wifioff" kind="info" size={56} />} name={t("st.things.offline")} sub={t("st.things.rest")} />
            : rest.length && !cut ? <Tall top={<Badge icon="download" size={56} />} name={t("st.things.save_all")} sub={t("st.things.for_days")} dash onClick={() => rest.forEach(keep)} />
              : <Tall top={<Badge icon="ok" kind="good" size={56} />} name={t("st.things.all_saved")} sub={t("st.things.for_days")} />}
        </Cards>
      )}
      {seen && <OneThing key={seen.id} thing={seen} saved={saved(seen.id)} keep={() => keep(seen)} drop={() => (dropThing(me.uid, seen.id), setKept(keptThings(me.uid)))} />}
    </Page>
  );
}

/** What he said with the first lines of the board. */
function InShort({ thing }: { thing: Thing }) {
  const pieces = piecesOf(thing.steps), short = pieces.filter((p) => p.write);
  return <span className="st-short" role="list">{(short.length ? short : pieces).slice(0, 5).map((p, i) => <span key={i} role="listitem" dir="auto"><Said text={p.says[0]} /></span>)}</span>;
}

/** Canvas "StThingsOne": the board, the words in short, and the whole lesson step by step. */
function OneThing({ thing: x, saved, keep, drop }: { thing: Thing; saved: boolean; keep: () => void; drop: () => void }) {
  const { t } = useTexts();
  const day = useDay(), voice = useVoice(x.language), [plays, setPlays] = useState(false), pieces = piecesOf(x.steps), close = () => go("/st/things");
  const sub = [x.subject && subjectName(t, x.subject), day(x.day, new Date().toLocaleDateString("sv"))].filter(Boolean).join(comma());
  if (plays) return <Sheet title={x.title} sub={sub} width={620} onClose={close}><Walk pieces={pieces} say={voice.reads ? voice.say : undefined} end={t("st.walk.got")} onEnd={() => setPlays(false)} /></Sheet>;
  return (
    <Sheet title={x.title} sub={sub} width={600} onClose={close} foot={<><Btn icon={saved ? "bin" : "download"} onClick={saved ? drop : keep}>{t(saved ? "st.things.remove" : "st.things.save")}</Btn><Btn kind="primary" icon="play" onClick={() => setPlays(true)}>{t("st.things.play")}</Btn></>}>
      <Stage pose="points" lines={boardLines(x)} />
      <InShort thing={x} />
    </Sheet>
  );
}

function Exercises({ quizzes }: { quizzes: { data?: Quiz[]; error?: Parameters<typeof Wrong>[0]["error"]; again: () => void } }) {
  const { t } = useTexts();
  const [all, setAll] = useState(false), list = quizzes.data?.filter((q) => q.place === "home"), shown = list?.slice(0, all ? undefined : 6) ?? [];
  if (!list) return quizzes.error ? <Wrong error={quizzes.error} again={quizzes.again} /> : <Busy />;
  if (!list.length) return <div className="st-room"><None icon="quiz" title={t("st.quizzes.none")}>{t("st.quizzes.none_more")}</None></div>;
  return (
    <Cards n={[1, 2, 4].includes(shown.length) ? 2 : 3} grow gap={18}>
      {shown.map((q) => {
        const how = q.released_at ? "done" : q.sent || q.state === "closed" ? "read" : q.started ? "begun" : "open";
        return (
          <Tile key={q.id} none className="st-quiz" href={`/st/quizzes/${q.id}`}>
            <Art subject={q.subject} />
            <span className="st-ex">
              <b dir="auto">{q.title}</b>
              <Subject name={q.subject} more={t("st.quizzes.questions", { n: q.questions })} />
              <span className="st-word" data-good={how === "done" || undefined}><Ic name={how === "done" ? "ok" : how === "read" ? "eye" : "pen"} size={18} weight={2.2} />{t(`st.ex.${how}`)}</span>
            </span>
          </Tile>
        );
      })}
      {shown.length === list.length && (list.length === 1 || list.length % 3 === 2) && list.length !== 2 && <Tall top={<Badge icon="target" size={56} />} name={t("st.ex.next")} dash href="/st/progress" />}
      {list.length > 6 && !all && <Tall top={<Badge icon="dots" size={56} />} name={t("st.all")} dash onClick={() => setAll(true)} />}
    </Cards>
  );
}
