import { Cues } from "./cues";
import type { AvatarSession, CallState, ConnectOptions, SessionEvent } from "./types";

/**
 * PREVIEW ONLY: simulates call states with timers. No network, no avatar model,
 * no audio. The UI labels every simulated state as "Preview".
 */
export interface PreviewTimings {
  connectMs: number;
  listenMs: number;
  speakMs: number;
  reconnectMs: number;
}

const DEFAULT_TIMINGS: PreviewTimings = { connectMs: 1800, listenMs: 5200, speakMs: 3800, reconnectMs: 2600 };

export class PreviewSession implements AvatarSession {
  readonly capabilities = { liveCaptions: false, remoteVideo: false, simulated: true, label: "Preview" };
  readonly cues = new Cues(); // nobody is listened to here
  private state: CallState = "idle";
  private listeners = new Set<(e: SessionEvent) => void>();
  private timer: ReturnType<typeof setTimeout> | null = null;
  private micEnabled = true;
  private readonly t: PreviewTimings;

  constructor(timings: Partial<PreviewTimings> = {}) {
    this.t = { ...DEFAULT_TIMINGS, ...timings };
  }

  getState(): CallState {
    return this.state;
  }

  connect(options: ConnectOptions): void {
    if (this.state !== "idle") return;
    this.micEnabled = options.microphone?.enabled ?? false;
    this.set("connecting");
    this.schedule(this.t.connectMs, () => this.set("listening"));
  }

  setMicrophoneEnabled(enabled: boolean): void {
    this.micEnabled = enabled;
  }

  /** Preview tool: simulate a dropped connection that recovers. */
  simulateNetworkDrop(): void {
    if (this.state === "ended" || this.state === "idle" || this.state === "connecting") return;
    this.set("reconnecting", "Simulated network interruption");
    this.schedule(this.t.reconnectMs, () => this.set("listening"));
  }

  end(reason = "You ended the call"): void {
    if (this.state === "ended") return;
    this.clear();
    this.set("ended", reason);
  }

  subscribe(listener: (e: SessionEvent) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private set(state: CallState, reason?: string): void {
    this.state = state;
    for (const l of this.listeners) l({ type: "state", state, reason });
    if (state === "listening") this.schedule(this.t.listenMs, () => this.set("speaking"));
    if (state === "speaking") this.schedule(this.t.speakMs, () => this.set("listening"));
  }

  private schedule(ms: number, fn: () => void): void {
    this.clear();
    this.timer = setTimeout(() => {
      this.timer = null;
      if (this.state !== "ended") fn();
    }, ms);
  }

  private clear(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }

  /** Exposed for tests and the preview tools panel only. */
  get microphoneEnabled(): boolean {
    return this.micEnabled;
  }
}

export function createPreviewSession(): AvatarSession {
  return new PreviewSession();
}
