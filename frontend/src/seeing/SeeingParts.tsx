import { useEffect, useRef, useState } from "react";
import { pageIn, say } from "../visit/words";
import type { AvatarSession, Tongue } from "../session/types";
import { Eye } from "./eye";
import type { Sign } from "./signs";
import "./seeing.css";

/** What a session may do with the signs of the page (voiceSession.ts): a line of words and numbers, never a picture. */
export type Told = [name: string, sure: number, seconds: number][];
type Takes = AvatarSession & { sees?: (on: boolean, signs: Told) => void };

/** One of the five networks, from our own server, and only after the visitor's yes. */
async function model(name: string): Promise<ArrayBuffer> {
  const answer = await fetch(`/api/seeing/${name}`, { credentials: "same-origin" });
  if (!answer.ok) throw new Error(`The file "${name}" did not come.`);
  return answer.arrayBuffer();
}

/** What is sent: when a sign comes or goes at once, else once a second. */
export function speaker(send: (signs: Told) => void, every = 1000) {
  let last = "", at = -1e9;
  return (now: Sign[], time: number) => {
    const names = now.map((s) => s.name).sort().join(" ");
    if (time - at < (names === last ? every : 250)) return;
    [last, at] = [names, time];
    send(now.map((s) => [s.name, Math.round(s.sure * 100) / 100, Math.max(0, Math.round((time - s.since) / 100) / 10)]));
  };
}

export type Seeing = "off" | "asks" | "opens" | "on" | "no";

/**
 * Whether the visitor's own browser may look at the visitor's own camera picture. It is asked when the camera goes on, never before, and for this call only.
 * Without a yes nothing is loaded and nothing is looked at. With the camera everything ends too.
 */
export function useSeeing(camera: MediaStream | null, session: { current: AvatarSession | null }, may: boolean, onProblem: (text: string) => void) {
  const [state, setState] = useState<Seeing>("off"), eye = useRef<Eye | null>(null), smiled = useRef(-1e9);
  const tell = (on: boolean, signs: Told = []) => (session.current as Takes | null)?.sees?.(on, signs);
  const stop = () => {
    if (!eye.current) return;
    eye.current.close();
    eye.current = null;
    tell(false);
  };
  useEffect(() => {
    setState(camera && may && (session.current as Takes | null)?.sees ? "asks" : "off");
    return stop;
    // the camera decides, nothing else
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera, may]);
  const yes = () => {
    if (!camera) return;
    setState("opens");
    const say = speaker((signs) => tell(true, signs));
    eye.current = new Eye(camera, {
      models: ["faces", "mesh", "moves", "things", "arms"],
      model,
      signs: (now, look) => {
        if (!eye.current) return;
        if (look) setState("on");
        const time = performance.now();
        say(now, time);
        const smile = now.find((s) => s.name === "smile");
        if (smile && smile.since > smiled.current + 15_000) ((smiled.current = smile.since), session.current?.cues.give({ type: "mood", mood: "glad" })); // the face smiles back, here in the page
      },
      failed: () => (stop(), setState("no"), onProblem("This device cannot look for reactions. The call goes on as before.")),
    });
  };
  const no = () => (stop(), setState("no"));
  return { state, yes, no };
}

/** The question, and after a yes the sign that stays as long as the browser looks. */
export function SeeingPart({ name, seeing, tongue = "en" }: { name: string; seeing: ReturnType<typeof useSeeing>; tongue?: Tongue }) {
  const { state, yes, no } = seeing, t = (english: string) => say(tongue, english, name);
  if (state === "asks") {
    return (
      <section className="sg-ask" aria-label={t(`May ${name} notice your reactions?`)} {...pageIn(tongue)}>
        <p><b>{t(`May ${name} notice your reactions?`)}</b> {t("Your own browser looks for simple signs, such as a nod, a smile, a raised hand, a phone, or whether you look away. No picture leaves this device or is kept, and you can switch it off at any time.")}</p>
        <div>
          <button type="button" className="vs-btn vs-btn--main" onClick={yes}>{t("Yes")}</button>
          <button type="button" className="vs-btn" onClick={no}>{t("No, thanks")}</button>
        </div>
      </section>
    );
  }
  if (state !== "opens" && state !== "on") return null;
  return (
    <p className="sg-sign" role="status" data-on={state === "on"} {...pageIn(tongue)}>
      <i aria-hidden="true" />
      <span>{t(state === "on" ? `${name} notices your reactions` : "One moment…")}</span>
      <button type="button" onClick={no} aria-label={t(`Switch off: ${name} notices your reactions`)}>{t("Switch off")}</button>
    </p>
  );
}
