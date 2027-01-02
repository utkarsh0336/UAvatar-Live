import type { AnswerTable } from "./answerTable";
import type { Cues } from "./cues";
import type { Match } from "./match";

/**
 * Avatar call session interface. The UI talks only to this interface, so the
 * preview implementation can later be swapped for the self-hosted WebRTC session
 * (see docs/ARCHITECTURE.md: MediaTransport, turn_id-based interruption).
 */

export type CallState =
  | "idle"
  | "connecting"
  | "listening"
  | "thinking"
  | "speaking"
  | "reconnecting"
  | "ended"
  | "failed";

export interface SessionCapabilities {
  /** True only when the session delivers real live captions. */
  liveCaptions: boolean;
  /** True when the session delivers real avatar video (not a still portrait). */
  remoteVideo: boolean;
  /** True when the session's states are simulated (preview builds). */
  simulated: boolean;
  /** Short mode label shown in the call room, e.g. "Preview" or "Voice preview". Absent for a live avatar. */
  label?: string;
  /** Video replies mode: each reply is rendered into a clip (with its own audio) before it plays. */
  videoReplies?: boolean;
}

/** Actual state of one video reply, as reported by the backend. */
export type ReplyState = "transcribing" | "preparing" | "rendering" | "ready" | "failed";

export interface ReplyStatus {
  turnId: number;
  state: ReplyState;
  /** Wall-clock ms when this state started (for an elapsed timer). */
  since: number;
  waitingForPrevious?: boolean;
  renderer?: string;
  fixture?: boolean;
  error?: string;
  renderS?: number;
}

/** Per-turn timings reported by the voice backend (milliseconds unless noted). */
export interface TurnMetrics {
  turn_id: number;
  llm: string;
  model: string;
  endpoint_wait_ms: number | null;
  stt_ms: number | null;
  llm_first_token_ms: number | null;
  first_tts_ms: number | null;
  eos_to_first_audible_ms?: number;
  mode?: string;
  renderer?: string;
  fixture?: boolean;
  render_s?: number | null;
  eos_to_video_ready_ms?: number | null;
  eos_to_video_playing_ms?: number | null;
  render_error?: string;
  output_latency_ms?: number;
  interrupted?: string;
  barge_onset_to_playback_stop_ms?: number | null;
  discarded_chunks?: number | null;
  outcome?: string;
  live_avatar?: {
    client?: { hold_ms?: number | null; fps_delivered?: number | null; frames_drawn?: number; expected_frames?: number | null;
      offset_ms_p95_abs?: number | null; released_by?: "frame" | "timeout" | null } | null;
    pod?: { first_frame?: { first_batch_ms?: number; audio_rx_to_generate_ms?: number } } | null;
  };
}

/** The languages to talk in (backend/uav_backend/language.py, LANGUAGES). */
export type Tongue = "en" | "hi" | "he" | "es";

export type SalesSource = "UCXO" | "UCXO modules" | "UAvatar AI" | "UBOSS AI" | "UBOSS contact";

export type SessionEvent =
  | { type: "state"; state: CallState; reason?: string }
  | { type: "caption"; speaker: "avatar" | "user"; text: string; final: boolean; salesSource?: SalesSource; lang?: Tongue; /** Nobody can say it in this language: it is only read. */ written?: boolean }
  /** Shown beside the spoken answer until the next table or until the caller closes it. */
  | ({ type: "table" } & AnswerTable)
  | { type: "remote-media"; stream: MediaStream | null }
  | { type: "metrics"; metrics: TurnMetrics }
  /** `stays`: the line holds until the next notice; one with an empty text takes it away. */
  | { type: "notice"; text: string; stays?: boolean }
  | { type: "reply-state"; status: ReplyStatus | null }
  | { type: "reply-video"; showing: boolean; turnId: number; fixture: boolean; renderer: string }
  | { type: "live-avatar"; on: boolean; renderer: string; label?: string }
  /** Live video call: the GPU renderer is being prepared, ready, or unavailable (the call continues as voice). */
  /** A public call: the seconds that are left from now on, and that the avatar says goodbye. */
  | { type: "clock"; leftS: number }
  | { type: "goodbye" }
  | { type: "live-status"; state: LiveState; message: string; etaS?: number; aboutS?: number; code?: string; requestId?: string };

export type LiveState = "allocating" | "loading" | "connecting" | "ready" | "failed" | "voice";

export interface ConnectOptions {
  avatarId: string;
  /** The name for the messages of the session to the caller. */
  avatarName: string;
  /** Local greeting name; do not put it in model prompts. */
  displayName?: string;
  /** The language to begin with, if the server has offered a choice; then the call follows what the caller speaks. */
  language?: Tongue;
  /** Local microphone track to send. Null joins listen-only. */
  microphone: MediaStreamTrack | null;
}

export interface AvatarSession {
  readonly capabilities: SessionCapabilities;
  /** Video replies mode only: the element that plays reply clips (the call room mounts it). */
  readonly videoElement?: HTMLVideoElement | null;
  /** Live avatar canvas (benchmark wiring); shown only after the backend announces a live avatar. */
  readonly live?: { canvas: HTMLCanvasElement; enabled: boolean; from: number; match: Match | null; onFace: ((face: "off" | "soon" | "on") => void) | null } | null;
  /** What the face may react to while the caller speaks. */
  readonly cues: Cues;
  getState(): CallState;
  /** Starts connecting and returns immediately; progress arrives as events. */
  connect(options: ConnectOptions): void;
  /** Must never block or throw; safe in any state, including while connecting. */
  setMicrophoneEnabled(enabled: boolean): void;
  /** Another microphone in the same call, because the one before is gone. False: it cannot be used. */
  setMicrophone?(track: MediaStreamTrack): boolean;
  /** The very quiet sound of a room around the voice (roomSound.ts). */
  setRoomSound?(on: boolean): void;
  /** What the visitor's own browser noticed after the visitor's yes (src/seeing): name, how sure, since how many seconds. Never a picture. */
  sees?(on: boolean, signs: [name: string, sure: number, seconds: number][]): void;
  /** Must never block or throw; idempotent. */
  end(reason?: string): void;
  /** Live video call only: retry the video, or continue by voice (explicit caller choice). */
  retryLive?(): void;
  voiceOnly?(): void;
  subscribe(listener: (event: SessionEvent) => void): () => void;
}

export type SessionFactory = () => AvatarSession;
