import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../components/Icon";
import { loadSofia, SOFIA_BASE, type SofiaEngine, type SofiaPage, type SofiaState } from "./engine";
import "./sofia.css";

/**
 * Sofia, the talking AI avatar of the home page. She lives in one stage element for the whole visit:
 * inside the hero picture frame on the home page, and in a corner while a talk goes on elsewhere.
 * Moving the stage keeps her canvas, her voice and the talk alive when the screen changes.
 */
const POSTER = `${SOFIA_BASE}img/poster.jpg`;
const NARROW = "(max-width: 820px)"; // the same breakpoint at which the hero picture becomes a small circle
const LABEL: Record<SofiaState, string> = { off: "Sofia · AI avatar", connecting: "Connecting", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };
const DOT: Record<SofiaState, string> = { off: "live", connecting: "connecting", listening: "listening", thinking: "connecting", speaking: "speaking" };

const SlotContext = createContext<(el: HTMLElement | null) => void>(() => undefined);

/** Put this inside the picture frame of the home page. */
export function SofiaSlot() {
  const setSlot = useContext(SlotContext);
  return (
    <div className="sofia-slot" ref={setSlot}>
      <img className="sofia__face" src={POSTER} alt="Sofia, an AI avatar" />
    </div>
  );
}

interface Props {
  /** The page that is open, or null on screens where Sofia must be silent and leave the microphone alone (microphone check, call). */
  page: SofiaPage | null;
  /** May the visitor open this page now? (false while an access code is still missing) */
  can: (page: SofiaPage) => boolean;
  go: (page: SofiaPage) => void;
  children: ReactNode;
}

export function Sofia({ page, can, go, children }: Props) {
  const [stage] = useState(() => Object.assign(document.createElement("div"), { className: "sofia-stage" }));
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  const [narrow, setNarrow] = useState(() => matchMedia(NARROW).matches);
  const [state, setState] = useState<SofiaState>("off");
  const [face, setFace] = useState<"none" | "loading" | "ready">("none");
  const [done, setDone] = useState(0);
  const [caption, setCaption] = useState({ who: "", text: "" });
  const [text, setText] = useState("");
  const [muted, setMuted] = useState(false);
  const [hears, setHears] = useState(true);
  const [sheet, setSheet] = useState(0);
  const dock = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const meter = useRef<HTMLSpanElement>(null);
  const site = useRef({ page, can, go });
  const engine = useRef<Promise<SofiaEngine> | null>(null);
  const live = useRef<SofiaEngine | null>(null);
  const talking = state !== "off";

  useLayoutEffect(() => {
    site.current = { page, can, go };
  });

  // Large in the hero; in the corner during a talk on other screens and on phones; otherwise nowhere.
  useLayoutEffect(() => {
    const docked = talking && (!slot || narrow);
    stage.classList.toggle("sofia-stage--dock", docked);
    const home = docked ? dock.current : slot;
    if (home) home.append(stage);
    else stage.remove();
    live.current?.show(!!home);
  }, [stage, slot, narrow, talking]);

  useEffect(() => {
    const query = matchMedia(NARROW);
    const change = () => setNarrow(query.matches);
    query.addEventListener("change", change);
    return () => query.removeEventListener("change", change);
  }, []);

  const ready = useCallback(() => {
    engine.current ??= loadSofia()
      .then((sofia) => {
        const e = sofia.create({
          canvas: () => canvas.current!,
          page: () => site.current.page ?? "home",
          can: (p) => site.current.can(p),
          go: (p) => site.current.go(p),
          on: {
            state: (s) => {
              setState(s);
              setMuted(live.current?.muted ?? false);
              setHears(live.current?.hears ?? true);
            },
            caption: (who, t) => setCaption({ who, text: t }),
            level: (x) => meter.current?.style.setProperty("--sofia-level", x.toFixed(2)),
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
  }, []);

  useEffect(
    () => () => {
      live.current?.destroy();
      live.current = null;
      engine.current = null;
    },
    [],
  );

  // On the microphone check and in a call she ends the talk, closes the microphone and gives the graphics memory back.
  useEffect(() => {
    if (page) return;
    live.current?.stop("");
    live.current?.unload();
    setSheet((n) => n + 1); // the old canvas cannot be drawn on again
  }, [page]);

  // The face is large (23 MB): fetch it when the home page is quiet; on phones and with data saving only after the button.
  useEffect(() => {
    const saves = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
    if (page !== "home" || narrow || saves) return;
    const timer = window.setTimeout(() => void ready().then((e) => e.load()).catch(() => undefined), 900);
    return () => window.clearTimeout(timer);
  }, [page, narrow, ready]);

  const failed = () => setCaption({ who: "", text: "Sofia could not start. Please reload the page." });
  const start = () => void ready().then((e) => e.start()).catch(failed);
  const send = (event: FormEvent) => {
    event.preventDefault();
    const question = text.trim();
    setText("");
    if (question) void ready().then((e) => e.ask(question)).catch(failed);
  };
  const toggleMute = () => {
    const quiet = !muted;
    setMuted(quiet);
    void live.current?.mute(quiet);
  };

  const label = state === "listening" && muted ? "Muted" : state === "listening" && !hears ? "Type to me" : LABEL[state];

  return (
    <SlotContext.Provider value={setSlot}>
      {children}
      <div className="sofia-dock" ref={dock} />
      {createPortal(
        <section className="sofia" data-state={state} aria-label="Sofia, an AI avatar you can talk to">
          <canvas key={sheet} ref={canvas} className="sofia__face" width={480} height={672} onClick={() => live.current?.interrupt()} />
          {face !== "ready" && <img className="sofia__face" src={POSTER} alt="" />}
          <span className="uav-glass-chip sofia__chip">
            <span className={`uav-dot uav-dot--${DOT[state]}`} aria-hidden="true" />
            {label}
          </span>
          <a className="sofia__credit" href={`${SOFIA_BASE}credits.html`} target="_blank" rel="noopener noreferrer">
            Credits
          </a>
          <div className="sofia__foot">
            {(caption.text || face === "loading") && (
              <p className="sofia__caption" aria-live="polite">
                {caption.who && <b>{caption.who}: </b>}
                {caption.text || `Loading Sofia, ${Math.round(done * 100)} %`}
              </p>
            )}
            {talking ? (
              <form className="sofia__bar" onSubmit={send}>
                <input
                  className="sofia__input"
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  placeholder={hears && !muted ? "Or type here" : "Type here"}
                  aria-label="Type to Sofia"
                  autoComplete="off"
                  maxLength={200}
                />
                <button type="button" className="sofia__button" onClick={toggleMute} aria-pressed={muted} aria-label={muted ? "Turn the microphone on" : "Mute the microphone"}>
                  <span className="sofia__level" ref={meter} aria-hidden="true" />
                  <Icon name={muted ? "micOff" : "mic"} size={20} />
                </button>
                <button type="button" className="sofia__button sofia__button--end" onClick={() => live.current?.stop()} aria-label="End the talk with Sofia">
                  <Icon name="phoneEnd" size={20} />
                </button>
              </form>
            ) : (
              <button type="button" className="uav-btn uav-btn--primary uav-btn--block" onClick={start}>
                Talk to Sofia
              </button>
            )}
          </div>
          {!talking && (
            <button type="button" className="sofia__tap" onClick={start} aria-label="Talk to Sofia">
              <Icon name="mic" size={18} />
            </button>
          )}
        </section>,
        stage,
      )}
    </SlotContext.Provider>
  );
}
