import { createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../components/Icon";
import { loadSofia, SOFIA_BASE, SOFIA_INTERACTION, type SofiaEngine, type SofiaPage, type SofiaState } from "./engine";
import { TONGUES, WORDS, wayOf, type Tongue } from "./words";
import "./sofia.css";

/**
 * Sofia, the talking AI avatar of the site. She lives in one stage element for the whole visit and only moves from place to place:
 * her card on the home page, the large talk window, and the corner while she shows the visitor a page.
 * Moving the stage keeps her canvas, her voice and the talk alive.
 */
// The profile, initial frame and live view all use Iris under the name Sofia.
const POSTER = `${SOFIA_BASE}img/poster.jpg`;
/** Names the authors of her face and voice. Her licence (CC BY 4.0) asks for it: keep a link to this page on every screen she stands on. */
export const SOFIA_CREDITS = `${SOFIA_BASE}credits.html`;
const LABEL: Record<SofiaState, string> = { off: "Connecting", connecting: "Connecting", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };
const DOT: Record<SofiaState, string> = { off: "connecting", connecting: "connecting", listening: "listening", thinking: "connecting", speaking: "speaking" };

interface SofiaControls {
  /** Opens the talk window. With a question she answers it at once, and the microphone stays closed. Call it in a click. */
  talk: (question?: string) => void;
  talking: boolean;
  /** Another sound plays on the page: she stops and does not listen until `quiet(false)`. */
  quiet: (on: boolean) => void;
  end: () => void;
  setSlot: (el: HTMLElement | null) => void;
}
const SofiaContext = createContext<SofiaControls>({ end: () => undefined, talk: () => undefined, talking: false, quiet: () => undefined, setSlot: () => undefined });
export const useSofia = () => useContext(SofiaContext);

/** Put this into the picture frame of a card: a still picture first, then the live face. */
export function SofiaSlot() {
  const { setSlot } = useSofia();
  return (
    <div className="sofia-slot" ref={setSlot}>
      <img className="sofia__face" src={POSTER} alt="Sofia, an AI avatar" width={1600} height={900} fetchPriority="high" decoding="sync" />
    </div>
  );
}

/** Her still picture in 16:9, or with `round` only her face. */
export function SofiaPicture({ round = false, alt = "" }: { round?: boolean; alt?: string }) {
  return (
    <span className={round ? "sofia-round" : "sofia-wide"}>
      <img src={POSTER} alt={alt} width={1600} height={900} loading="lazy" decoding="async" />
    </span>
  );
}

interface Props {
  /** The page that is open, or null on screens where Sofia must be silent and leave the microphone alone (microphone check, call). */
  page: SofiaPage | null;
  /** May the visitor open this page now? (false while an access code is still missing) */
  can: (page: SofiaPage) => boolean;
  go: (page: SofiaPage) => void;
  /** Scrolls to a part of the home page, or "down" / "up". */
  show: (part: string) => void;
  children: ReactNode;
}

export function Sofia({ page, can, go, show, children }: Props) {
  const [stage] = useState(() => Object.assign(document.createElement("div"), { className: "sofia-stage" }));
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [cardSeen, setCardSeen] = useState(true);
  const [state, setState] = useState<SofiaState>("off");
  const [starting, setStarting] = useState(false);
  const [large, setLarge] = useState(false);
  const [face, setFace] = useState<"none" | "loading" | "ready">("none");
  const [done, setDone] = useState(0);
  const [caption, setCaption] = useState({ who: "", text: "", written: false });
  const [tongue, setTongue] = useState<Tongue | null>(null); // null: she only has English, and no choice is shown
  const [captions, setCaptions] = useState(true);
  const [note, setNote] = useState("");
  const [text, setText] = useState("");
  const [typing, setTyping] = useState(false);
  const [muted, setMuted] = useState(false);
  const [hears, setHears] = useState(true);
  const [sheet, setSheet] = useState(0);
  const talkWindow = useRef<HTMLDialogElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const corner = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const audio = useRef<AudioContext | null>(null);
  const site = useRef({ page, can, go, show });
  const engine = useRef<Promise<SofiaEngine> | null>(null);
  const live = useRef<SofiaEngine | null>(null);
  const wanted = useRef(false);
  const resting = useRef(false);
  const titleId = useId();

  const talking = starting || state !== "off";
  const place = !talking ? "card" : large ? "window" : "corner";

  useLayoutEffect(() => {
    site.current = { page, can, go, show };
  });

  // Moves the stage. The talk window is a modal dialog: the page behind it rests while she fills the screen.
  useLayoutEffect(() => {
    const box = talkWindow.current;
    if (box && place === "window" && !box.open) box.showModal();
    if (box && place !== "window" && box.open) box.close();
    const home = place === "window" ? frame.current : place === "corner" ? corner.current : slot;
    // Re-inserting the same node cancels the poster's opacity transition.
    if (!home) stage.remove();
    else if (stage.parentElement !== home) home.append(stage);
    live.current?.show(!!home && (talking || cardSeen));
  }, [stage, slot, place, talking, cardSeen, face]);

  // Her face rests while the card is out of sight. On phones the small round button then takes over.
  useEffect(() => {
    if (!slot) return setCardSeen(false);
    const eye = new IntersectionObserver(([entry]) => setCardSeen(entry.isIntersecting), { threshold: 0.25 });
    eye.observe(slot);
    return () => eye.disconnect();
  }, [slot]);

  const ready = useCallback(() => {
    engine.current ??= loadSofia()
      .then((sofia) => {
        const e = sofia.create({
          interaction: SOFIA_INTERACTION,
          canvas: () => canvas.current!,
          audio: () => (audio.current ??= new AudioContext()),
          page: () => site.current.page ?? "home",
          can: (p) => site.current.can(p),
          go: (p) => {
            setLarge(false); // the visitor should see the page: she goes on in the corner
            site.current.go(p);
          },
          show: (part) => {
            setLarge(false);
            site.current.show(part);
          },
          on: {
            state: (s) => {
              setState(s);
              setStarting(false);
              setMuted(live.current?.muted ?? false);
              setHears(live.current?.hears ?? true);
            },
            tongue: (t) => setTongue(t as Tongue),
            caption: (who, t, written = false) => {
              if (live.current?.on) setCaption({ who, text: t, written });
              else {
                setTongue(null);
                setCaption({ who: "", text: "", written: false });
                setNote(t); // a last word after the talk, for example why the microphone was closed
              }
            },
            level: (x) => {
              for (const el of [stage, talkWindow.current]) el?.style.setProperty("--sofia-level", x.toFixed(2));
            },
            face: (f, part) => {
              setFace(f);
              setDone(part);
            },
          },
        });
        live.current = e;
        return e;
      })
      .catch((error: unknown) => {
        engine.current = null;
        throw error;
      });
    return engine.current;
  }, [stage]);

  useEffect(
    () => () => {
      live.current?.destroy();
      live.current = null;
      engine.current = null;
      audio.current = null; // destroy() has closed it
    },
    [],
  );

  // On the microphone check and in a call she ends the talk, closes the microphone and gives the graphics memory back.
  useEffect(() => {
    if (page) return;
    wanted.current = false;
    setStarting(false);
    live.current?.stop("");
    live.current?.unload();
    setSheet((n) => n + 1); // the old canvas cannot be drawn on again
  }, [page]);

  // The face is large (24 MB): fetch it when the home page is quiet; on phones and with data saving only after the button.
  useEffect(() => {
    const saves = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
    if (page !== "home" || saves || matchMedia("(max-width: 820px)").matches) return;
    const timer = window.setTimeout(() => void ready().then((e) => e.load()).catch(() => undefined), 900);
    return () => window.clearTimeout(timer);
  }, [page, ready]);

  useEffect(() => {
    if (!note) return;
    const timer = window.setTimeout(() => setNote(""), 8000);
    return () => window.clearTimeout(timer);
  }, [note]);

  const talk = useCallback(
    (question?: string) => {
      audio.current ??= new AudioContext();
      void audio.current.resume();
      wanted.current = true;
      setNote("");
      if (!live.current?.on) {
        setLarge(false);
        setStarting(true);
        setTyping(false);
      }
      void ready()
        .then((e) => (wanted.current ? e.start(question) : undefined))
        .catch(() => {
          setStarting(false);
          setNote("Sofia could not start. Please reload the page.");
        });
    },
    [ready],
  );
  const end = useCallback(() => {
    wanted.current = false;
    setStarting(false);
    live.current?.stop("");
  }, []);
  const send = (event: FormEvent) => {
    event.preventDefault();
    const question = text.trim();
    setText("");
    if (question) live.current?.ask(question);
  };
  const toggleMute = () => {
    const quiet = !muted;
    setMuted(quiet);
    void live.current?.mute(quiet);
  };

  const quiet = useCallback((on: boolean) => {
    const e = live.current;
    if (!e?.on) return void (resting.current = false);
    if (on) e.interrupt();
    if (on ? e.muted : !resting.current) return; // muted by the visitor: it stays like that
    resting.current = on;
    setMuted(on);
    void e.mute(on);
  }, []);

  const controls = useMemo(() => ({ talk, talking, quiet, setSlot, end }), [talk, talking, quiet, end]);
  const waiting = starting || state === "connecting";
  const words = WORDS[tongue ?? "en"];
  const english = state === "listening" && muted ? "Microphone off" : state === "listening" && !hears ? "Type to me" : LABEL[state];
  const label = !tongue || waiting ? english : state === "listening" ? (caption.written ? words.writing : muted ? words.micOff : hears ? words.listening : words.type) : state === "thinking" ? words.thinking : state === "speaking" ? words.speaking : english;
  const types = typing || (!waiting && (muted || !hears));
  const input = (
    <input
      className="sofia__input"
      value={text}
      onChange={(e) => setText(e.target.value)}
      placeholder={tongue && tongue !== "en" ? (hears && !muted ? words.typeOr : words.type) : hears && !muted ? "Or type here" : "Type here"}
      dir={tongue ? "auto" : undefined}
      aria-label="Type to Sofia"
      autoComplete="off"
      maxLength={300}
    />
  );

  return (
    <SofiaContext.Provider value={controls}>
      {children}

      {page === "home" && !talking && (
        <button type="button" className="sofia-bubble" data-shown={!cardSeen} onClick={() => talk()} aria-label="Talk to Sofia, the AI avatar of this page">
          <SofiaPicture round />
          <span className="sofia-bubble__dot" aria-hidden="true" />
        </button>
      )}
      {note && !talking && (
        <p className="sofia-note" role="status">
          {note}
        </p>
      )}

      <div className="sofia-corner" ref={corner} />

      <dialog
        className="sofia-window"
        ref={talkWindow}
        aria-labelledby={titleId}
        onCancel={(e) => {
          e.preventDefault();
          end();
        }}
      >
        <div className="sofia-window__panel">
          <header className="sofia-window__head">
            <SofiaPicture round />
            <p id={titleId} className="sofia-window__name">
              <b>Sofia</b>
              <span>AI avatar · {label}</span>
            </p>
            <button type="button" className="sofia-window__icon" onClick={() => setLarge(false)} aria-label="Make the talk small and see the page">
              <Icon name="shrink" size={20} />
            </button>
            <button type="button" className="sofia-window__icon" onClick={end} aria-label="Close and end the talk">
              <Icon name="close" size={20} />
            </button>
          </header>
          <div className="sofia-window__middle">
            <div className="sofia-window__frame" ref={frame} />
          </div>
          <footer className="sofia-window__foot">
            {types && (
              <form className="sofia__bar" onSubmit={send}>
                {input}
                <button type="submit" className="sofia__button" aria-label="Send">
                  <Icon name="arrowRight" size={20} />
                </button>
              </form>
            )}
            <div className="sofia-window__controls">
              <button type="button" className="sofia-control" onClick={toggleMute} disabled={waiting} aria-pressed={muted}>
                <span className="sofia-control__disc">
                  <span className="sofia__level" aria-hidden="true" />
                  <Icon name={muted ? "micOff" : "mic"} size={22} />
                </span>
                {muted ? "Unmute" : "Mute"}
              </button>
              <button type="button" className="sofia-control" onClick={() => setCaptions((on) => !on)} aria-pressed={captions}>
                <span className="sofia-control__disc">
                  <Icon name="captions" size={22} />
                </span>
                {captions ? "Captions on" : "Captions off"}
              </button>
              <button type="button" className="sofia-control" onClick={() => setTyping((on) => !on)} disabled={waiting} aria-pressed={types}>
                <span className="sofia-control__disc">
                  <Icon name="keyboard" size={22} />
                </span>
                Type
              </button>
              <button type="button" className="sofia-control sofia-control--end" onClick={end}>
                <span className="sofia-control__disc">
                  <Icon name="phoneEnd" size={22} />
                </span>
                End call
              </button>
            </div>
            <p className="sofia-window__small">Live AI answers use recent messages on our server and can be wrong. We do not save your talk.</p>
          </footer>
        </div>
      </dialog>

      {createPortal(
        <section className="sofia" data-state={state} data-place={place} aria-label={place === "card" ? undefined : "Sofia, an AI avatar you are talking to"} aria-hidden={place === "card" ? true : undefined}>
          <canvas key={sheet} ref={canvas} className="sofia__face" width={480} height={360} onClick={() => live.current?.interrupt()} />
          <img className="sofia__face sofia__still" data-shown={face !== "ready"} src={POSTER} alt="" width={1600} height={900} decoding="sync" />
          {place === "corner" && (
            <>
              <span className="uav-glass-chip sofia__chip">
                <span className={`uav-dot uav-dot--${DOT[state]}`} aria-hidden="true" />
                AI avatar · {label}
              </span>
              <button type="button" className="sofia__expand" onClick={() => setLarge(true)} aria-label="Make the talk large">
                <Icon name="expand" size={16} />
              </button>
            </>
          )}
          {place !== "card" && !waiting && tongue && (
            <select className="sofia__tongue" value={tongue} aria-label={words.language} onChange={(e) => live.current?.speak(e.target.value)}>
              {TONGUES.map(([id, name]) => (
                <option key={id} value={id} lang={id}>
                  {name}
                </option>
              ))}
            </select>
          )}
          {place !== "card" && waiting && (
            <div className="sofia__wait" role="status">
              <span className="sofia__spinner" aria-hidden="true" />
              <b>Connecting you to Sofia…</b>
              <span>{face === "loading" && done < 0.99 ? `Her face is loading, ${Math.round(done * 100)} %` : "Allow the microphone, then just start to talk."}</span>
            </div>
          )}
          {place !== "card" && (
            <div className="sofia__foot">
              {caption.text && !waiting && captions && (
                <p className="sofia__caption" data-written={caption.written || undefined} {...(tongue ? wayOf(caption.text, tongue) : {})} ref={(el) => { if (el) el.scrollTop = caption.written ? 0 : el.scrollHeight; }} aria-live="polite">
                  {caption.who && <b>{caption.who}: </b>}
                  {tongue ? <bdi>{caption.text}</bdi> : caption.text}
                </p>
              )}
              {place === "corner" && (
                <form className="sofia__bar" onSubmit={send}>
                  {input}
                  <button type="button" className="sofia__button" aria-label={captions ? "Hide captions" : "Show captions"} aria-pressed={captions} onClick={() => setCaptions((on) => !on)}>
                    <Icon name="captions" size={18} />
                  </button>
                  <button type="button" className="sofia__button" onClick={toggleMute} aria-pressed={muted} aria-label={muted ? "Turn the microphone on" : "Mute the microphone"}>
                    <span className="sofia__level" aria-hidden="true" />
                    <Icon name={muted ? "micOff" : "mic"} size={20} />
                  </button>
                  <button type="button" className="sofia__button sofia__button--end" onClick={end} aria-label="End the talk with Sofia">
                    <Icon name="phoneEnd" size={20} />
                  </button>
                </form>
              )}
            </div>
          )}
        </section>,
        stage,
      )}
    </SofiaContext.Provider>
  );
}
