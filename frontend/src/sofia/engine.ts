/** Loads Sofia's talk engine (public/assets/sofia/v4/sofia.js) and describes it for TypeScript. */

/** Everything in these folders is served with "immutable" caching: a file that changes after a release goes into a new folder. Her recordings, pictures and credits did not change: v3. */
export const SOFIA_BASE = `${import.meta.env.BASE_URL}assets/sofia/v3/`;
/** The scripts that did change. They read everything else from v3. */
const SOFIA_ENGINE = `${import.meta.env.BASE_URL}assets/sofia/v4/sofia.js`;
/** The parts of SOFIA_INTERACTION (docs/STRICT_INTERACTION.md) for a site without a server of its own: "", "all" or "listen, stop". Empty: everything as it was. A server decides it itself. */
export const SOFIA_INTERACTION: string = import.meta.env.VITE_SOFIA_INTERACTION ?? "";

export type SofiaPage = "home" | "select" | "create" | "call";
export type SofiaState = "off" | "connecting" | "listening" | "thinking" | "speaking";

export interface SofiaEngine {
  /** Downloads and draws the face (about 24 MB, then cached). Resolves to false when the browser cannot draw it. */
  load(): Promise<boolean>;
  /** Frees the graphics memory. */
  unload(): void;
  /** Starts the talk (needs a click). With a question she answers it at once and does not ask for the microphone. */
  start(firstQuestion?: string): Promise<void>;
  stop(message?: string): void;
  ask(text: string): void;
  interrupt(): void;
  /** The language from now on: en, hi, he, es. Only with the part "languages". */
  speak(tongue: string): void;
  mute(on: boolean): Promise<void>;
  show(visible: boolean): void;
  destroy(): void;
  readonly on: boolean;
  readonly muted: boolean;
  /** False when speech recognition is missing or refused: the visitor types instead. */
  readonly hears: boolean;
  readonly state: SofiaState;
}

export interface SofiaOptions {
  /** The canvas to draw on: a new one after unload(), because the old one has lost its drawing context for good. */
  canvas: () => HTMLCanvasElement;
  page: () => SofiaPage;
  can: (page: SofiaPage) => boolean;
  /** Opens the page. For a page that may not be opened yet: the box for the access code. */
  go: (page: SofiaPage) => void;
  /** Scrolls to a part of the home page (its id), or "down" / "up". */
  show: (part: string) => void;
  /** The AudioContext she speaks with. It is made in the visitor's click, because browsers allow sound only then. */
  audio: () => AudioContext;
  interaction?: string;
  on: {
    state?: (state: SofiaState) => void;
    /** `written`: there is no voice for this line, it is to be read. */
    caption?: (who: string, text: string, written?: boolean) => void;
    /** The language of the talk has changed. It never comes without the part "languages". */
    tongue?: (tongue: string) => void;
    level?: (level: number) => void;
    face?: (face: "loading" | "ready" | "none", done: number) => void;
  };
}

interface SofiaModule {
  create(options: SofiaOptions): SofiaEngine;
}

declare global {
  interface Window {
    SofiaAvatar?: SofiaModule;
  }
}

let waiting: Promise<SofiaModule> | null = null;

/** Files in /public may only be used through HTML tags, so the engine comes in as a module script. */
export function loadSofia(): Promise<SofiaModule> {
  waiting ??= new Promise<SofiaModule>((resolve, reject) => {
    if (window.SofiaAvatar) return resolve(window.SofiaAvatar);
    const script = document.createElement("script");
    script.type = "module";
    script.src = SOFIA_ENGINE;
    script.onload = () => (window.SofiaAvatar ? resolve(window.SofiaAvatar) : reject(new Error("Sofia did not start")));
    script.onerror = () => {
      waiting = null;
      script.remove();
      reject(new Error("Sofia could not be loaded"));
    };
    document.head.append(script);
  });
  return waiting;
}
