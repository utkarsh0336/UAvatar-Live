/** Loads Sofia's talk engine (public/assets/sofia/v1/sofia.js) and describes it for TypeScript. */

/** Everything in this folder is served with "immutable" caching: rename the folder (v2, v3 ...) here whenever a file in it changes after a release. */
export const SOFIA_BASE = `${import.meta.env.BASE_URL}assets/sofia/v1/`;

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
  on: {
    state?: (state: SofiaState) => void;
    caption?: (who: string, text: string) => void;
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
    script.src = `${SOFIA_BASE}sofia.js`;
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
