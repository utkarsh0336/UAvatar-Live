# Architecture — First Milestone (Proposed)

Status: **proposal only**. Nothing here is implemented or benchmarked. Technology choices marked *(provisional)* must be validated. No avatar model is selected; selection follows evidence from [BENCHMARK_PLAN.md](BENCHMARK_PLAN.md). Screened candidates are in [MODEL_SCREENING.md](MODEL_SCREENING.md); none documents an interruption API, so cancellation (§2) is our serving layer's responsibility.

## 1. Components

| Component | Responsibility | Candidate tech *(provisional)* |
|---|---|---|
| **Browser client** | Mic capture, echo cancellation, playback of avatar A/V, captions, interrupt detection UI, client-side metrics | TypeScript + React |
| **Session backend** | Creates sessions, assigns a warm GPU worker, issues transport tokens, enforces session isolation and cleanup | Python (FastAPI) or TypeScript (Node) |
| **Conversation adapter** | Streaming VAD/turn detection → ASR → LLM → TTS; emits audio chunks with timestamps; cancellable | Python; providers behind interfaces (`ASR`, `LLM`, `TTS`) |
| **Avatar worker (GPU)** | Consumes TTS audio chunks, streams generated video frames aligned to audio timestamps; idle/listening motion when no audio | Python + PyTorch on RunPod; model behind `AvatarRenderer` interface |
| **Realtime transport** | Low-latency bidirectional audio/video + data channel for control/captions | WebRTC (e.g. self-hosted SFU or direct peer) |
| **Metrics** | Per-turn timestamps, FPS, A/V offset, GPU/VRAM, cost | Structured logs (JSONL) → offline analysis |

```mermaid
flowchart LR
  B[Browser client<br/>mic, A/V player, captions] -- mic audio / control --> T((WebRTC transport))
  T -- avatar audio+video / captions --> B
  T <--> C[Conversation adapter<br/>VAD → ASR → LLM → TTS]
  C -- TTS audio chunks + ts --> A[GPU avatar worker<br/>audio→frames]
  A -- A/V frames + ts --> T
  S[Session backend] -. assign/cleanup .-> C
  S -. assign/cleanup .-> A
  B -. start/stop .-> S
  C & A & B -. events .-> M[(Metrics JSONL)]
```

## 2. Where key concerns live

**Buffering**
- Client: small jitter buffer only (target tens of ms); no large playback buffer, or interruptions become slow.
- Conversation adapter: LLM output streamed and cut into sentence/phrase chunks for TTS; TTS streams audio in small chunks.
- Avatar worker: holds just enough audio look-ahead for the model's context window; output frames are paced to real time, not bursted.

**Audio/video timestamps**
- The **TTS audio stream is the master clock**. Each audio chunk carries a session-relative presentation timestamp (PTS).
- The avatar worker stamps each frame with the PTS of the audio it was generated from; audio and video leave the worker together, so the transport/browser can keep them in sync (RTP timestamps / A-V sync in WebRTC).
- Model inference must sustain ≥ real-time frame production; otherwise the worker must drop or degrade, never let video drift behind audio.

**Cancellation and interruption propagation**
1. Barge-in detected (server-side VAD on user audio, with echo cancellation; optionally client hint) → emits `interrupt(turn_id)`.
2. Client immediately mutes/flushes avatar playback for that `turn_id` (this path is what meets the 250 ms target).
3. Conversation adapter cancels in-flight LLM and TTS for `turn_id`.
4. Avatar worker discards queued audio/frames for `turn_id` and transitions smoothly to the listening state.
5. Every message carries `turn_id`; stale-turn data arriving late is dropped everywhere.

**Listening state** — the avatar worker generates idle/listening motion when no TTS audio is present, so video never freezes. The listening ↔ speaking transition must be continuous (shared motion state), not a cut.

## 3. Warm workers, cold starts, cleanup
- **Cold start** = Pod boot + container start + weight load to VRAM + model warm-up (compilation, first inference). Likely tens of seconds to minutes; must be measured, not assumed.
- **Warm worker** = model resident in VRAM, ready to accept a session. First milestone uses one manually started warm worker.
- Idle warm workers still cost money (see [BUDGET.md](BUDGET.md)); later phases need an explicit idle timeout / scale-to-zero policy.
- **Session cleanup**: on hang-up, disconnect timeout, or error — cancel generation, free per-session GPU state (caches, avatar identity embeddings), close transport, delete transient audio/video, and log the session's GPU time.

## 4. Scaling: two different problems
- **Scaling one stream across GPUs** (model/pipeline parallelism) reduces per-stream latency or allows a larger model. It adds inter-GPU communication and does not add calls.
- **Serving multiple independent sessions** (one or more sessions per GPU, more workers for more calls) raises concurrency. Capacity per GPU depends on the model's per-stream compute and VRAM and must be measured.
- GPU count ≠ concurrent call capacity. No GPU count is assumed for this project.

## 5. Replaceable interfaces (sketch)
`ASR`, `LLM`, `TTS`, `TurnDetector`, `AvatarRenderer`, `MediaTransport` — each with streaming input/output, `cancel(turn_id)`, and timestamped events. Vendor/model-specific code lives only in adapters implementing these.
