import { useEffect, useRef, useState } from "react";
import { call, type Refused } from "../../kit/api";
import { Badge, Btn, Face, Tag, scene } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { useFile, type From } from "./api";

export type Mod = "um" | "te";
export const home = (mod: Mod, id = "") => `/${mod}/avatar${id && `/${id}`}`;
export const books = (mod: Mod) => `/${mod}/books`;

/** An AI teacher that every school has (Eitan), with the lessons that UAvatar gave. */
export interface Known {
  avatar: string;
  name: string;
  maker_stand_in?: boolean;
  sets: { name: string; subject: string; grade: number; language: string }[];
}

/** A call with its refusal: `run` gives true when it went through. */
export function useDo() {
  const [wrong, setWrong] = useState<Refused>(), [busy, setBusy] = useState(false);
  const run = async (what: () => Promise<unknown>) => {
    setBusy(true);
    setWrong(undefined);
    try {
      await what();
      return true;
    } catch (e) {
      setWrong(e as Refused);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { wrong, setWrong, busy, run };
}

/** The picture of an avatar, always with the sign that it is an AI teacher; without a picture its initials. */
export function Portrait({ avatar, path, name, grey, from, url }: { avatar?: string; path?: string; name: string; grey?: boolean; from?: From; url?: string }) {
  const { t } = useTexts(), got = useFile(avatar ?? "", path ?? "", from), src = url ?? got, [gone, setGone] = useState(false);
  return (
    <span className="av-face" data-grey={grey || undefined}>
      {src && !gone ? <img src={src} alt={t("studio.face_of", { name })} onError={() => setGone(true)} /> : <Face name={name || "?"} size={120} />}
      <Tag kind="dark" icon="sparkle">{t("kit.ai_teacher")}</Tag>
    </span>
  );
}
export const eitan = scene("face");

export function Bar({ percent, wide, label }: { percent: number; wide?: boolean; label: string }) {
  return <span className={`av-bar${wide ? " av-bar--wide" : ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label={label}><span style={{ width: `${Math.max(3, percent)}%` }} /></span>;
}
export const usePercent = () => {
  const { language } = useTexts();
  return (n: number) => new Intl.NumberFormat(language, { style: "percent" }).format(n / 100);
};

/** What the studio makes, in its order: the steps of the way, and what stands before the button that starts it. */
export const STEPS = [["sides", "undo"], ["voice", "sound"], ["moves", "hand"], ["ready", "check"]] as const;
export function Ahead() {
  const { t } = useTexts();
  return <ol className="av-ahead" aria-label={t("studio.steps")}>{STEPS.map(([s, icon]) => <li key={s}><Badge icon={icon} size={44} /><span>{t(`studio.simple.step.${s}`)}</span></li>)}</ol>;
}

/** Play and pause one sound of the avatar, with its speed. */
export function Hear({ avatar, path, speed, name }: { avatar: string; path: string; speed: number; name: string }) {
  const { t } = useTexts(), url = useFile(avatar, path), sound = useRef<HTMLAudioElement>(null), [on, setOn] = useState(false);
  useEffect(() => void (sound.current && (sound.current.playbackRate = speed)), [speed, url]);
  if (!url) return null;
  const play = () => {
    const s = sound.current;
    if (!s) return;
    if (!s.paused) return s.pause();
    s.playbackRate = speed;
    void s.play().catch(() => setOn(false));
  };
  return (
    <>
      <audio ref={sound} preload="metadata" src={url} onPlay={() => setOn(true)} onPause={() => setOn(false)} onEnded={() => setOn(false)} />
      <Btn icon={on ? "pause" : "play"} onClick={play} aria-pressed={on} label={`${t(on ? "studio.voice.pause" : "studio.voice.play")}: ${name}`} />
    </>
  );
}

/** Everything of the avatar goes, in the school and in the avatar trainer. */
export const erase = (id: string, name: string, why: "delete" | "consent_withdrawn" = "delete") => call("DELETE", `/studio/avatars/${id}`, { name, why });
