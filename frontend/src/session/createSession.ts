import { PreviewSession } from "./previewSession";
import type { AvatarSession } from "./types";
import { VoiceSession } from "./voiceSession";

export type SessionKind = "voice" | "preview";
export type ReplyMode = "voice" | "video" | "live";

/** `?session=preview` keeps the simulated, offline call states; the default is the voice preview. */
export function sessionKind(search: string = location.search): SessionKind {
  return new URLSearchParams(search).get("session") === "preview" ? "preview" : "voice";
}

/** Single switch point: replace the voice preview with the self-hosted WebRTC avatar session when it exists. */
export function createSession(mode: ReplyMode = "voice"): AvatarSession {
  return sessionKind() === "preview" ? new PreviewSession() : new VoiceSession(undefined, mode);
}
