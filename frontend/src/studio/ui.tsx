import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Dialog } from "../components/Dialog";
import { Icon } from "../components/Icon";
import { useSofia } from "../sofia/Sofia";
import { media } from "./data";
import type { Own } from "./store";

/** The pages of the module. Every page but the first belongs to one avatar. */
export type StudioPage = { at: "start" } | { at: "photos" | "voice" | "plan" | "training" | "check" | "look" | "done" | "avatar" | "lesson"; id: string };
/** Opens a page; with `instead` the present one is left out when the visitor goes back. */
export type OpenPage = (page: StudioPage, instead?: boolean) => void;
export interface PageProps {
  avatar: Own;
  open: OpenPage;
}

interface Sound {
  /** The sample that is loaded, or "". */
  file: string;
  paused: boolean;
  /** Plays a sample. Call it in a click. When it has ended, `then` decides what comes next: another play(), or stop(). */
  play: (file: string, then?: () => void) => void;
  toggle: () => void;
  stop: () => void;
}
const SoundContext = createContext<Sound>({ file: "", paused: false, play: () => undefined, toggle: () => undefined, stop: () => undefined });
export const useSound = () => useContext(SoundContext);

/** One sample at a time, and only after a click. While it plays, Sofia is silent and does not listen. */
export function Sounds({ children }: { children: ReactNode }) {
  const { quiet } = useSofia();
  const [now, setNow] = useState({ file: "", paused: false });
  const [missing, setMissing] = useState(false);
  const audio = useRef<HTMLAudioElement | null>(null); // always the same one: Safari lets only that one go on without a new click

  const stop = useCallback(() => {
    audio.current?.pause();
    setNow({ file: "", paused: false });
    quiet(false);
  }, [quiet]);
  const play = useCallback(
    (file: string, then = stop) => {
      const a = (audio.current ??= new Audio());
      a.onended = then;
      a.onerror = () => {
        stop();
        setMissing(true);
      };
      a.src = media(file);
      setMissing(false);
      setNow({ file, paused: false });
      quiet(true);
      a.play().catch(() => undefined); // broken off by the next sample
    },
    [quiet, stop],
  );
  const toggle = useCallback(() => {
    const a = audio.current;
    if (!a) return;
    const paused = !a.paused;
    if (paused) a.pause();
    else void a.play();
    quiet(!paused);
    setNow((n) => ({ ...n, paused }));
  }, [quiet]);
  useEffect(
    () => () => {
      audio.current?.pause();
      quiet(false);
    },
    [quiet],
  );

  const sound = useMemo(() => ({ ...now, play, toggle, stop }), [now, play, toggle, stop]);
  return (
    <SoundContext.Provider value={sound}>
      {children}
      {missing && (
        <p className="st-note" role="status">
          This sound is a private file, and it is not on this server.
        </p>
      )}
    </SoundContext.Provider>
  );
}

/** A button for one voice sample. */
export function Hear({ file, label = "Hear it", what }: { file: string; label?: string; what: string }) {
  const sound = useSound();
  const on = sound.file === file;
  return (
    <button type="button" className="hm-btn hm-btn--line hm-btn--small st-hear" onClick={() => (on ? sound.stop() : sound.play(file))} aria-label={`${on ? "Stop" : "Hear"} ${what}`}>
      <Icon name={on ? "pause" : "play"} size={14} />
      {on ? "Stop" : label}
    </button>
  );
}

/** A picture of the module. The samples are private files: where they are missing, a plain figure stands in the frame. */
export function Shot({ file, url = media(file ?? ""), alt, eager = false }: { file?: string; url?: string; alt: string; eager?: boolean }) {
  const [missing, setMissing] = useState("");
  if (missing === url)
    return (
      <span className="st-shot st-shot--none" role="img" aria-label={alt}>
        <Icon name="user" size={36} />
      </span>
    );
  return <img className="st-shot" src={url} alt={alt} loading={eager ? "eager" : "lazy"} decoding="async" draggable={false} onError={() => setMissing(url)} />;
}

/** The front photo of an avatar, or a plain figure as long as there is none. */
export function Face({ avatar, alt = "" }: { avatar: Own; alt?: string }) {
  if (avatar.noa) return <Shot file="noa/head-front.jpg" alt={alt} />;
  if (avatar.photos.front) return <Shot url={avatar.photos.front.url} alt={alt} />;
  return (
    <span className="st-shot st-shot--none">
      <Icon name="user" size={36} />
    </span>
  );
}

/** A question before something that cannot be taken back. The safe answer has the focus. */
export function Ask({ open, title, children, no, yes, danger = false, onNo, onYes }: { open: boolean; title: string; children: ReactNode; no: string; yes: string; danger?: boolean; onNo: () => void; onYes: () => void }) {
  return (
    <Dialog open={open} title={title} onClose={onNo}>
      <div className="uav-dialog__text">
        {children}
        <div className="uav-dialog__answers">
          <button type="button" className="hm-btn hm-btn--line" onClick={onNo} data-first>
            {no}
          </button>
          <button type="button" className={`hm-btn ${danger ? "hm-btn--danger" : "hm-btn--main"}`} onClick={onYes}>
            {yes}
          </button>
        </div>
      </div>
    </Dialog>
  );
}

/** One option of a choice, drawn as a card or a pill around a real radio button. */
export function Choice({ name, checked, onChoose, disabled = false, className = "st-choice", children }: { name: string; checked: boolean; onChoose?: () => void; disabled?: boolean; className?: string; children: ReactNode }) {
  return (
    <label className={className} data-off={disabled || undefined}>
      <input type="radio" name={name} checked={checked} disabled={disabled} onChange={onChoose} />
      {children}
    </label>
  );
}

/** The steps before a training. One that is done can be opened again. */
export function Stepper({ steps, now, id, open }: { steps: [name: string, at: Exclude<StudioPage["at"], "start">][]; now: number; id: string; open: OpenPage }) {
  return (
    <ol className="st-stepper" aria-label="Steps">
      {steps.map(([name, at], i) => (
        <li key={name} data-state={i < now ? "done" : i === now ? "now" : "next"} aria-current={i === now ? "step" : undefined}>
          <span className="st-number" aria-hidden="true">
            {i < now ? <Icon name="check" size={16} /> : i + 1}
          </span>
          {i < now ? (
            <button type="button" onClick={() => open({ at, id })}>
              {name}
            </button>
          ) : (
            <span>{name}</span>
          )}
        </li>
      ))}
    </ol>
  );
}

/** The end of each step: what is still missing, and the way on. */
export function Foot({ missing, onBack, children }: { missing: string; onBack?: () => void; children: ReactNode }) {
  return (
    <div className="st-foot">
      {onBack && (
        <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={onBack}>
          Back
        </button>
      )}
      {children}
      <p role="status">{missing}</p>
    </div>
  );
}

export const Hint = ({ children }: { children: ReactNode }) => (
  <p className="st-hint">
    <Icon name="info" size={16} />
    <span>{children}</span>
  </p>
);
