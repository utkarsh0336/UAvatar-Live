# Nancy’s live-call design, using HeyGen’s public reference

This compares documented behavior, not proprietary model internals or measured HeyGen latency. UAvatar-Live remains self-hosted. No HeyGen login, API, credits, SDK, or training assets are used.

## What to implement and how to verify it

| Public reference | Nancy implementation and acceptance |
| --- | --- |
| [LITE lifecycle](https://docs.liveavatar.com/docs/lite-mode/lifecycle): continuous WebRTC participant and a separate voice/reply pipeline; audio is sent incrementally to the renderer. | Keep one persistent call: microphone → speech recognition → approved Sales answers → streamed TTS → avatar/video. Today our verified prototype delivers through WebSocket and browser canvas/audio. A self-hosted WebRTC media path can be evaluated separately; keep turn controls and the voice/render split intact. Never wait for an entire MP4. |
| [LITE events](https://docs.liveavatar.com/docs/lite-mode/events): listening pose, utterance-specific start/end, and an explicit interrupt that clears pending speech and video. | One turn ID owns its PCM, frames and completion. Report speaking only when local playback is scheduled. On cut, stop that turn’s queued audio and video; ignore late packets without stopping the new turn. A replacement renderer gets the current listening or thinking pose. If video misses the first-frame wait, say so rather than presenting the result as synchronized. |
| [Official hands-on demo](https://www.youtube.com/watch?v=QO-ri-NeqLY): separates avatar identity, conversational context, and voice. | Keep consented Nancy portrait/voice settings independent of the Sales decision path; keep approved facts and pricing rules. Keep greeting choices configurable; do not introduce unsolicited Sales speech as part of transport changes. |
| [HeyGen filming guide](https://help.heygen.com/en/articles/9612935-liveavatar-custom-liveavatar-creation-guide): distinguishes quiet listening, talking and idle source footage. | For Nancy’s next consented reference capture, record a natural waist-up shot with both hands visible where practical. Use the 15-second listening, 90-second speaking, 15-second idle split as a reference capture, not as a claim that two minutes trains our own model. Reject unlicensed third-party footage for training. |

## Order of work

1. **Continuous call and honest states.** Implemented in the test checkout: first-frame wait, locally controlled speaking state, keyed audio completion, turn-scoped stop and late-packet rejection, plus a renderer presence handshake. The local call-state tests cover these behaviors. Existing full-session video remains available as a baseline only.
2. **Natural persistent presence.** Evaluate the more restrained idle/listening controls and make sure the approved portrait retains a stable look while switching between listening and speech. Do not infer motion or likeness quality from screenshots alone.
3. **Performance before transport or scale.** On one approved private session, log STT, TTS, avatar first batch, render frame availability, playback and jitter separately. First prove replies approach 1 second (P95 ≤1.5 s), interruption ≤250 ms, delivered FPS ≥25 and lip timing within ±100 ms with a consenting physical mic tester. Compare the streaming transport on the same model, inputs, machine and network; a transport change cannot remove slow GPU generation. Reconnect, mobile and speakers/echo are separate checks. See [Phase 3 live-call acceptance](NANCY_PHASE2_ACCEPTANCE.md).

The new path has not been deployed or GPU-tested. Do not call it HeyGen-equivalent or mark Phase 2 complete from local tests.
