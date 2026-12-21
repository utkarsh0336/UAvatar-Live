/** Local call diagnostics only. Never export transcripts, participant names, media, or tokens. */
import type { TurnMetrics } from "./types";

export function localQaEnabled(url: string): boolean {
  const u = new URL(url);
  return ["localhost", "127.0.0.1", "[::1]"].includes(u.hostname) && u.searchParams.get("nancyQa") === "1";
}

const ms = (value: unknown): number | null => typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;

export function qaSample(m: TurnMetrics) {
  const client = m.live_avatar?.client;
  const pod = m.live_avatar?.pod?.first_frame;
  const status = m.outcome === "answered" ? "answered" : m.outcome === "interrupted" ? "interrupted" : "other";
  return {
    turn: m.turn_id,
    status,
    audibleReplyMs: ms(m.eos_to_first_audible_ms),
    endpointMs: ms(m.endpoint_wait_ms), speechRecognitionMs: ms(m.stt_ms), firstVoiceChunkMs: ms(m.first_tts_ms),
    firstVideoBatchMs: ms(pod?.first_batch_ms), audioToVideoGenerationMs: ms(pod?.audio_rx_to_generate_ms),
    videoHoldMs: ms(client?.hold_ms), deliveredFps: ms(client?.fps_delivered),
    framesDrawn: ms(client?.frames_drawn), expectedFrames: ms(client?.expected_frames),
    presentationOffsetP95Ms: ms(client?.offset_ms_p95_abs),
    videoStartedWithAudio: client?.released_by === "frame" && (client.frames_drawn ?? 0) > 0,
    interruptedAfterAudio: status === "interrupted" && m.interrupted === "barge_in" && ms(m.eos_to_first_audible_ms) !== null,
    interruptionAckMs: ms(m.barge_onset_to_playback_stop_ms),
  };
}

export const QA_MAX_TURNS = 120;
export type QASample = ReturnType<typeof qaSample>;
export function qaReport(samples: QASample[]) {
  return { schema: "nancy-call-timing/1", inputDeviceVerified: false, samples: samples.slice(-QA_MAX_TURNS) };
}
