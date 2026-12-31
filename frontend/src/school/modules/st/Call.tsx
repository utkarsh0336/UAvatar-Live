import { useEffect, useRef, useState, type ReactNode } from "react";
import { call, type Refused } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import type { Me } from "../../kit/pages";
import { go } from "../../kit/router";
import { Badge, Btn, Count, Face, Ic, Tag } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { moreTime } from "../../kit/parts";
import { Busy, Wrong } from "../../kit/ui";
import { Recorder, sendVoice, Stage, useLesson, type Asked, type Message, type Session } from "../classroom/offers";
import { CameraPanel, CaptionsPanel, CardsPanel, PeoplePanel, QuizPanel, StepsPanel, TextPanel, TypePanel } from "./Panels";

type Open = "" | "more" | "type" | "steps" | "text" | "cards" | "captions" | "people" | "camera" | "quiz";
const SOUND = "uav-st-sound"; // whether this device plays his voice: in a classroom the big screen does, at home this one
const MORE: [Open | "again" | "full", IcName][] = [["again", "repeat"], ["steps", "steps"], ["text", "text"], ["type", "type"], ["cards", "grid"], ["captions", "caption"], ["people", "users"], ["full", "full"]];
/** What became of a question, in one of four sentences (the notes of module 2). */
const fate = (state: string, note: string) => (state === "answered" ? "answers" : state === "not_sure" ? "passed" : note === "not_heard" ? "not_heard" : state === "done" || state === "skipped" ? "" : note === "approval" ? "waits" : "teacher");

/** A round button of the bar. */
function Round({ icon, name, label, on, kind, onClick }: { icon: IcName; name: string; label?: string; on?: boolean; kind?: "ask" | "leave"; onClick: () => void }) {
  return <button type="button" className="st-round" data-kind={kind} aria-label={label} aria-pressed={on} onClick={onClick}><span><Ic name={icon} size={27} weight={1.9} /></span>{name}</button>;
}

/** Canvas "StClass": the class as one call on the whole screen. The student sees the AI teacher and the board, the sign of the own teacher and of themself, never another student. */
export function Call({ params, me }: { params: Record<string, string>; me: Me }) {
  const { t } = useTexts();
  const [open, setOpen] = useState<Open>(""), [hand, setHand] = useState(false), [quiz, setQuiz] = useState<unknown>(null), [camera, setCamera] = useState(0);
  const [sound, setSound] = useState(() => localStorage.getItem(SOUND) ?? ""), [said, setSaid] = useState(""), [wrong, setWrong] = useState<Refused>();
  const [mic, setMic] = useState<"" | "opening" | "open" | "sending">(""), recorder = useRef<Recorder | null>(null), bar = useRef<HTMLDivElement>(null);
  const [full, setFull] = useState(false);
  const show = (question: unknown) => {
    setQuiz(question ?? null);
    setOpen((o) => (question ? "quiz" : o === "quiz" ? "" : o));
  };
  const lesson = useLesson(params.id, "student", (m: Message) => {
    if (m.kind === "hand") setHand(!!m.data.up);
    if (m.kind === "camera") setCamera((n) => n + 1);
    if (m.kind === "quiz") show(m.data.question);
    if (m.kind === "asked") tellFate(String(m.data.state), String(m.data.note ?? ""));
  });
  const s = lesson.session;
  const tellFate = (state: string, note: string) => {
    const word = fate(state, note);
    setSaid(word ? t(`st.said.${word}`, { name: s?.avatar_name ?? "" }) : "");
  };
  // a question of a quiz that was shown before this page opened comes with the first load (module 5)
  useEffect(() => void call<{ question: unknown }>("GET", `/learning/lessons/${params.id}/now`).then((r) => r.question && show(r.question), () => undefined), [params.id]);
  // what became of a question stays long enough to be read, and longer for a student with more time (module 8)
  useEffect(() => {
    const factor = moreTime();
    if (!said || factor === null) return;
    const i = setTimeout(() => setSaid(""), 7000 * factor);
    return () => clearTimeout(i);
  }, [said]);
  useEffect(() => {
    const look = () => setFull(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", look);
    return () => {
      document.removeEventListener("fullscreenchange", look);
      if (document.fullscreenElement) void document.exitFullscreen();
      void recorder.current?.stop(); // the microphone never stays open behind another page
    };
  }, []);

  if (lesson.error && !s) return <Before title={t("st.call.not_there")}><Wrong error={lesson.error} again={lesson.again} /><Btn round href="/st">{t("st.call.back")}</Btn></Before>;
  if (!s) return <Before><Busy /></Before>;
  if (s.state === "ended") return <Before title={t("st.left.over")} sub={s.lesson_title}><Btn kind="primary" round large href={`/st/left/${s.id}`}>{t("st.call.on")}</Btn></Before>;
  if (!s.joined) {
    const enter = () => void call<Session>("POST", `/classroom/sessions/${params.id}/enter`).then(() => lesson.again(), setWrong);
    return <Before title={s.lesson_title} sub={t("st.home.class", { name: s.class_name })}><Wrong error={wrong} /><Btn kind="primary" icon="live" round large onClick={enter}>{t("st.home.join")}</Btn><Btn kind="ghost" round href="/st">{t("st.call.back")}</Btn></Before>;
  }

  const shut = () => (setOpen(""), bar.current?.querySelector<HTMLElement>("[data-more] button")?.focus());
  const took = (q: Asked) => (setWrong(undefined), tellFate(q.state, q.note), setOpen(""), true);
  const no = (e: Refused) => (setWrong(e), false);
  const ask = (body: { way: "text"; text: string } | { way: "picture"; picture: string }) => call<Asked>("POST", `/classroom/sessions/${params.id}/ask`, body).then(took, no);
  const raise = () => void call<Session>("POST", `/classroom/sessions/${params.id}/hand`, { up: !hand }).then(() => setHand(!hand), setWrong);
  const listening = (on: boolean) => void call("POST", `/classroom/sessions/${params.id}/listening`, { on }).catch(() => undefined);
  /** He listens as long as the student wants: the first press opens the microphone, the second one sends. It is closed at every other moment. */
  const speak = async () => {
    if (mic === "opening" || mic === "sending") return;
    if (mic === "open") {
      const r = recorder.current!;
      recorder.current = null;
      setMic("sending");
      const heard = await r.stop();
      if (heard.length < 3200) (listening(false), setSaid(t("st.said.short")));
      else await sendVoice(params.id, heard).then(took, () => setSaid(t("st.said.again")));
      return setMic("");
    }
    setMic("opening");
    setOpen("");
    listening(true);
    try {
      recorder.current = new Recorder();
      await recorder.current.start();
      setMic("open");
    } catch {
      recorder.current = null;
      setMic("");
      listening(false);
      setSaid(t("st.said.no_mic"));
      setOpen("type");
    }
  };
  const hear = (on: boolean) => {
    setSound(on ? "on" : "off");
    localStorage.setItem(SOUND, on ? "on" : "off");
  };
  const more = (key: (typeof MORE)[number][0]) => {
    if (key === "again") return void ask({ way: "picture", picture: "again" });
    if (key !== "full") return setOpen(key);
    setOpen("");
    void (full ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => undefined);
  };
  const panel = open !== "" && open !== "more", on = sound === "on";
  return (
    <div className="st-call" data-panel={panel || undefined}>
      <header className="st-call__head">
        <h1 dir="auto">{s.lesson_title}</h1>
        {me.practice && <Tag kind="dark">{t("kit.practice_data")}</Tag>}
        <span className="st-call__line" data-line={lesson.line} role="status"><Ic name={lesson.line === "lost" ? "wifioff" : "wifi"} size={19} weight={2.1} />{t(`st.line.${lesson.line}`)}</span>
        <button type="button" className="st-call__people" aria-label={t("st.people.title")} aria-pressed={open === "people"} onClick={() => setOpen(open === "people" ? "" : "people")}><Ic name="users" size={20} weight={1.9} /><Count n={s.present} /></button>
      </header>
      <div className="st-call__mid">
        <div className="st-call__left">
          <div className="st-view">
            <Stage lesson={lesson} sound={on} />
            {!sound && lesson.state === "running" && <button type="button" className="st-hear" onClick={() => hear(true)}><Ic name="sound" size={22} weight={2} />{t("st.call.hear")}</button>}
            {mic === "open" && <p className="st-said" role="status"><Ic name="mic" size={20} weight={2.2} />{t("st.said.listens")}</p>}
            {mic !== "open" && said && <p className="st-said" role="status">{said}</p>}
          </div>
          <div className="st-tiles">
            <div className="st-tile"><Badge icon="teacher" /><span>{t("st.teacher")}</span></div>
            <div className="st-tile" data-hand={hand || undefined}><Face name={me.name} /><span>{t("st.you")}</span>{hand && <i><Ic name="hand" size={16} weight={2.2} /></i>}</div>
          </div>
        </div>
        {wrong && <div className="st-call__wrong"><Wrong error={wrong} /><Btn kind="ghost" icon="close" label={t("kit.close")} onClick={() => setWrong(undefined)} /></div>}
        {open === "type" && <TypePanel send={(text) => ask({ way: "text", text })} onClose={shut} />}
        {open === "steps" && <StepsPanel lesson={lesson} onClose={shut} />}
        {open === "text" && <TextPanel me={me} lesson={lesson} session={s} onClose={shut} />}
        {open === "cards" && <CardsPanel ask={(picture) => void ask({ way: "picture", picture })} write={() => setOpen("type")} onClose={shut} />}
        {open === "captions" && <CaptionsPanel onClose={shut} />}
        {open === "people" && <PeoplePanel me={me} lesson={lesson} session={s} camera={camera} onClose={shut} />}
        {open === "camera" && <CameraPanel me={me} session={s} camera={camera} onClose={shut} />}
        {open === "quiz" && quiz !== null && <QuizPanel key={(quiz as { id: string }).id} question={quiz} onDone={() => show(null)} onClose={shut} />}
      </div>
      {open === "more" && (
        <div className="st-more" role="group" aria-label={t("st.call.more")} onKeyDown={(e) => e.key === "Escape" && shut()}>
          {MORE.map(([key, icon], i) => <button key={key} type="button" autoFocus={!i} onClick={() => more(key)}><Ic name={icon} size={28} weight={1.9} />{t(key === "full" && full ? "st.more.small" : `st.more.${key}`)}</button>)}
        </div>
      )}
      <footer className="st-call__bar" ref={bar}>
        <div role="toolbar" aria-label={t("st.call.bar")}>
          <Round icon="sound" name={t("st.call.sound")} label={t(on ? "st.call.sound_on" : "st.call.sound_off")} on={on} onClick={() => hear(!on)} />
          <Round icon="camoff" name={t("st.call.camera")} label={t("st.camera.off")} on={open === "camera"} onClick={() => setOpen(open === "camera" ? "" : "camera")} />
          <Round icon="hand" name={t(hand ? "st.call.hand_up" : "st.call.hand")} on={hand} onClick={raise} />
          {quiz !== null && open !== "quiz" ? <Round icon="quiz" kind="ask" name={t("st.call.quiz")} onClick={() => setOpen("quiz")} />
            : <Round icon={mic === "open" ? "check" : "mic"} kind="ask" name={t(mic === "open" ? "st.call.done" : mic === "sending" ? "st.call.sending" : "st.call.ask")} on={mic === "open"} onClick={() => void speak()} />}
          <span data-more><Round icon="dots" name={t("st.call.more")} on={open !== "" && open !== "camera" && open !== "quiz"} onClick={() => setOpen(open === "" || open === "camera" || open === "quiz" ? "more" : "")} /></span>
          <Round icon="leave" kind="leave" name={t("st.call.leave")} onClick={() => go(`/st/left/${params.id}`)} />
        </div>
      </footer>
    </div>
  );
}

/** Before he is seen, or when there is nothing (more) to see: the same dark room with a few words. */
function Before({ title, sub, children }: { title?: string; sub?: string; children: ReactNode }) {
  return <div className="st-call st-call--before">{title && <h1 dir="auto">{title}</h1>}{sub && <p dir="auto">{sub}</p>}{children}</div>;
}
