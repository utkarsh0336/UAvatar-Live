import { useEffect, useRef, useState } from "react";
import { call, type Refused } from "../../kit/api";
import { moreTime } from "../../kit/parts";
import { Btn, Ic } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Wrong } from "../../kit/ui";
import { newFilm } from "./client";
import { asksAgain, begins, waits, type Door as Said, type Words } from "./door";
import type { Film, Seat } from "./film";
import "./online.css";

/**
 * `<Offered name="online.Door" session={id} state={lesson.state} />`: what a class waits for, in one or two friendly sentences: when it begins, and how it is with his live face.
 * Nothing when there is nothing to wait for; while the lesson runs a new word goes away by itself after nine seconds. `state`: of the lesson, as the page knows it: when it changes, the door is asked at once.
 */
export function Door({ session, state }: { session: string; state?: string }) {
  const { t } = useTexts();
  const [said, setSaid] = useState<Said>(), chance = useRef(Math.random());
  useEffect(() => {
    let here = true, timer = 0;
    const look = async () => {
      const now = await call<Said>("GET", `/online/sessions/${session}/door`).catch(() => undefined); // no answer: the page says nothing about it, the sign of the line does
      if (!here) return;
      if (now) setSaid(now);
      const wait = asksAgain(now, chance.current);
      if (wait) timer = window.setTimeout(look, wait * 1000);
    };
    void look();
    return () => ((here = false), clearTimeout(timer));
  }, [session, state]);
  const all = said ? [begins(said), waits(said)].filter((w): w is Words => !!w) : [], what = all.map((w) => w.key).join(" "), stays = said?.lesson === "planned", [read, setRead] = useState("");
  // while the lesson runs the board is what counts: a new word stands there long enough to be read, and then it makes room. With more time (module 8) longer, without a limit until it changes
  useEffect(() => {
    const factor = moreTime();
    if (!what) return setRead("");
    if (stays || factor === null) return;
    const i = setTimeout(() => setRead(what), 9000 * factor);
    return () => clearTimeout(i);
  }, [what, stays]);
  const words = !stays && read === what ? [] : all;
  // the place is always there: a screen reader says only what comes into a place that it knows
  return (
    <div role="status" className={words.length ? "on-door" : undefined}>
      {words.map((w) => <p key={w.key}><Ic name={w.key.startsWith("online.begins") ? "clock" : "sparkle"} size={20} weight={2} />{t(w.key, w.values)}</p>)}
      {words.length > 0 && said && waits(said) && <small>{t("online.goes_on")}</small>}
    </div>
  );
}

/**
 * The line of the picture for one screen: `const line = useFilm(id, screen, wish(...), running, (words, jpeg) => face.take(words, jpeg))`, and the own line gets `line.carries ? "none" : wish(...)`.
 * While LiveKit is not set, it asks once in a lesson and does nothing more. `line.seat`: what this screen may do there.
 */
export function useFilm(session: string, screen: "board" | "console" | "student", wants: "full" | "half" | "none", running: boolean, take: (words: Record<string, unknown>, jpeg: ArrayBuffer) => void) {
  const [carries, setCarries] = useState(false), [seat, setSeat] = useState<Seat>(), [open, setOpen] = useState(false), film = useRef<Film | null>(null), taker = useRef(take);
  taker.current = take;
  const on = running && wants !== "none";
  useEffect(() => {
    if (!on) return;
    let here = true, timer = 0, tries = 0;
    const one = (film.current = newFilm((w, j) => taker.current(w, j)));
    const again = (seconds: number) => here && (clearTimeout(timer), (timer = window.setTimeout(come, seconds * 1000)));
    const come = async () => {
      const got = await call<Seat>("POST", `/online/sessions/${session}/seat?screen=${screen}`).catch(() => undefined);
      if (!here) return;
      setSeat(got);
      if (!got) return void again(20 + Math.random() * 20);
      if (got.line !== "livekit") return void (got.again && again(got.again * (0.8 + Math.random() * 0.4)));
      if (await one.join(got)) tries = 0;
      else again(Math.min(60, 5 * 2 ** tries++));
    };
    one.onGone = () => (setOpen(false), again(1 + Math.random() * 3)); // a class of thirty never comes back in one moment
    void come();
    const look = window.setInterval(() => setCarries(one.carries), 500);
    return () => {
      here = false;
      clearTimeout(timer);
      clearInterval(look);
      one.leave();
      film.current = null;
      setCarries(false);
      setOpen(false);
    };
  }, [session, screen, on]);
  /** `open`: the class hears this student now. It closes by itself when the line breaks or the page goes; only the student opens it again. */
  const microphone = async (want: boolean) => {
    const done = (await film.current?.microphone(want)) ?? false;
    setOpen(want && done);
    return done;
  };
  return { carries, seat, open, microphone };
}

/**
 * For the student whom the teacher lets speak to the class: `<Offered name="online.Speak" line={lesson.film} may={may} />`. `may`: the last message "may_speak" said yes. The microphone opens only when the student
 * presses the button, it says so as long as it is open, and it closes when the teacher ends it. Nothing is kept.
 */
export function Speak({ line, may }: { line: ReturnType<typeof useFilm>; may: boolean }) {
  const { t } = useTexts();
  const { open } = line, [no, setNo] = useState(false), close = useRef(line.microphone);
  close.current = line.microphone;
  const allowed = may && line.seat?.line === "livekit";
  useEffect(() => {
    if (!allowed) return;
    return () => void close.current(false); // the teacher ended it, or the page closes
  }, [allowed]);
  if (!allowed) return null;
  const press = async () => {
    const want = !open, done = await line.microphone(want);
    setNo(want && !done);
  };
  return (
    <div className="on-speak" data-open={open || undefined} role="status">
      <p>{t(open ? "online.speak.open" : no ? "online.speak.no_mic" : "online.speak.may")}</p>
      <Btn kind={open ? "danger" : "primary"} icon="mic" round onClick={() => void press()}>{t(open ? "online.speak.stop" : "online.speak.begin")}</Btn>
    </div>
  );
}

const speakers = new Map<string, string | null>(); // by lesson: the panel of a student closes and opens, and the one who speaks goes on

/** For the teacher, in the panel of one student: `<Offered name="online.LetSpeak" session={id} person={m.person_id} line={lesson.film} />`. Nothing on the own line: there no student speaks to the class. */
export function LetSpeak({ session, person, line }: { session: string; person: string; line: ReturnType<typeof useFilm> }) {
  const { t } = useTexts(), [speaker, setSpeaker] = useState(speakers.get(session) ?? null), speaks = speaker === person;
  const [no, setNo] = useState<Refused>();
  if (line.seat?.line !== "livekit") return null;
  const press = () => void call<{ speaker: string | null }>("POST", `/online/sessions/${session}/voice`, { person_id: person, on: !speaks }).then((s) => (setNo(undefined), speakers.set(session, s.speaker), setSpeaker(s.speaker)), setNo);
  return <><Btn small kind={speaks ? "danger" : "line"} icon="mic" onClick={press}>{t(speaks ? "online.let.end" : "online.let.speak")}</Btn><Wrong error={no} /></>;
}
