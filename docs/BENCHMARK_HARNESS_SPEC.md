# Benchmark Harness Specification

Status: **specification only.** No harness code exists and nothing has been run. Every field below is a *future* result field, not a measurement. Metric targets (T1–T6) are defined in [PRD.md §6](PRD.md#6-provisional-performance-targets-not-verified). The evaluation strategy is in [BENCHMARK_PLAN.md](BENCHMARK_PLAN.md), and the candidates are in [MODEL_SCREENING.md](MODEL_SCREENING.md).

Files:
- [`benchmark/corpus.json`](../benchmark/corpus.json) holds the text cases. Suite **A** uses fixed audio and isolates the avatar engine. Suite **B** uses a live microphone and exercises the full pipeline.
- [`benchmark/config.example.json`](../benchmark/config.example.json) is the run configuration contract. `null` means unknown.
- Implemented tooling: [`benchmark/uavbench/`](../benchmark/uavbench/), run as `python benchmark/bench.py`. It covers config/corpus validation, input manifests, the JSONL event format (`uav.events/1`, defined in `uavbench/events.py`) and summaries. A model adapter does not exist yet. Percentiles use inclusive linear interpolation, h = (n − 1)·p.

## 1. Authorization gate
A run that uses paid resources may start only when **all** of the following are true:
1. `authorization.paid_execution_authorized` is `true`, and the user has approved this specific run in the conversation.
2. `authorization.authorization_reference` identifies the approval, and `budget.max_worker_runtime_hours`, `budget.max_cost_usd` and `budget.complete_worker_hourly_rate_usd` are set from user-supplied values. Rates are never estimated by us.
3. `model.licence_review_status` records that evaluation use is acceptable.
4. `inputs.avatar_consent_record_id` refers to a documented consent.

The harness must refuse to start a paid stage if any of these is missing.

## 2. Frozen audio (Suite A)
1. **Produce once.** Either record a consenting human speaker reading the corpus naturally (see `speaking_instruction`), or generate the audio once with a TTS engine chosen and authorized later. No TTS or voice has been chosen.
2. **Master format.** Mono, 16-bit PCM WAV at the source's native sample rate. If a model needs a different rate, derive the resampled copies deterministically with a recorded FFmpeg command.
3. **Hash and manifest.** For every file, write `audio_manifest.json` with: case id, file name, SHA-256, sample rate, duration measured by `ffprobe`, source (speaker or TTS, plus version) and consent reference. Record the manifest's own hash in the run config.
4. **Freeze.** Never edit or regenerate the audio files after the first benchmark. A change means a new corpus version and new hashes.
5. **Storage.** The audio stays outside Git (`*.wav` is ignored). Only the manifest of hashes may be committed.
6. **Same input for every candidate.** Every candidate receives the same files. The run verifies the hashes before starting.

Suite B uses live speech, so it has no frozen audio. Each session's mic track is recorded **locally on the client** for offline timing analysis and deleted per the retention rules unless the user chooses to save it.

## 3. Clocks and timing correlation
- **Local durations** always use monotonic clocks: `time.perf_counter_ns()` / `time.monotonic_ns()` in Python and `performance.now()` in the browser. Wall-clock time (`time.time()`, `Date.now()`) is used only for labels.
- **Timestamps from different machines are never subtracted.** Clocks on the browser, backend and GPU worker are not synchronized.
- **Cross-machine latencies** (T1, T2, T5) are measured at a **single observer**:
  - **Primary method: the client.** The browser records the mic input and the avatar audio it actually plays out, both on its own `performance.now()` clock. End-of-speech and the first audible response are then located on one timeline. VAD onset/offset is detected offline on that recording.
  - **Ground-truth check:** an external recording, such as loopback capture or a separate device recording both the user's voice and the speaker output, is analysed offline on one clock.
- **Per-stage attribution:** each component reports *durations* measured on its own monotonic clock (for example "worker: audio chunk received → first frame emitted = X ms"), tagged with `session_id`, `turn_id` and `chunk_id`. Breakdowns are assembled by joining on those IDs.
- **Clock-offset estimates** use an NTP-style ping exchange: offset ≈ ((t1 − t0) + (t2 − t3)) / 2, with uncertainty ≤ RTT / 2. They may be used only for diagnostic timelines, labelled "estimated", and never to produce a headline metric.
- **Media timestamps:** audio is the master clock. Every audio chunk and video frame carries a session-relative presentation timestamp (PTS) assigned by the worker (see [ARCHITECTURE.md](ARCHITECTURE.md)).

## 4. Result fields (future; none measured yet)

| Group | Field | Unit | How measured | Instrumented or human |
|---|---|---|---|---|
| Startup | `provision_to_ready_s` | s | Worker log: process start → ready (monotonic), plus the provider's billing start/stop times | instrumented |
| | `model_load_s` | s | Worker: weight load start → model ready in VRAM | instrumented |
| | `compile_warmup_s` | s | Worker: first compile and warmup inference | instrumented |
| | `cold_session_start_s` / `warm_session_start_s` | s | Client: "start call" click → first frame displayed, reported separately for cold and warm workers | instrumented |
| Engine | `warm_audio_to_first_frame_ms` | ms | Worker: first audio chunk received → first generated frame (Suite A, warm) | instrumented |
| | `generation_fps` | fps | Worker: frames generated ÷ generation time | instrumented |
| | `realtime_factor` | ratio | Generation time ÷ audio duration | instrumented |
| | `buffered_audio_before_first_frame_ms` | ms | Worker: amount of audio held before the first frame (lookahead plus chunking) | instrumented |
| End-to-end | `eos_to_first_sync_audible_ms` (T1) | ms | Client single-observer: end of user speech → first audible avatar audio with a lip-synced frame | instrumented, plus spot-check by a human |
| | `stage_breakdown_ms` | ms | Joined per-stage durations: VAD end → ASR final → LLM first token → TTS first audio → worker first frame → client playout | instrumented |
| Interruption | `interrupt_to_playback_stop_ms` (T2) | ms | Client recording: barge-in onset → last audible avatar sample | instrumented |
| | `backend_cancel_ms` | ms | Each component: interrupt received → generation stopped | instrumented |
| | `stale_chunks_rejected` / `stale_chunks_played` | count | Chunks with an old `turn_id` dropped vs played after the interrupt (target for played: 0) | instrumented |
| | `resume_listening_ms` | ms | Interrupt → avatar in the listening state | instrumented, plus checked by a human |
| Delivery | `delivered_fps` (T3) | fps | Browser: `requestVideoFrameCallback` or WebRTC `framesDecoded`, over 10 s windows | instrumented |
| | `dropped_frames` | count | WebRTC `framesDropped` and the worker's dropped count | instrumented |
| | `stalls_count` / `stalls_total_ms` | count / ms | Gaps of more than 100 ms between displayed frames | instrumented |
| | `av_offset_ms` (T4) | ms | Recorded capture: audio onset vs mouth-opening onset on plosives | instrumented if automated; otherwise human-annotated |
| | `caption_delay_ms` (T5) | ms | Client: caption shown vs the corresponding audio played | instrumented |
| | `reconnect_s` (T6) | s | Client: network restored → live audio and video resumed | instrumented |
| Resources | `peak_vram_gb`, `steady_vram_gb` | GB | `torch.cuda.max_memory_allocated` / `nvidia-smi` sampling | instrumented |
| | `gpu_util_pct` | % | `nvidia-smi` sampling | instrumented |
| Cost | `worker_runtime_h` | h | Billing start → billing stop, **including idle, load and shutdown time** | instrumented plus provider record |
| | `estimated_cost_usd` | USD | `worker_runtime_h × complete_worker_hourly_rate_usd` (+ storage) | computed |
| | `actual_billed_cost_usd` | USD | From the provider's billing, when available; otherwise `null` | manual entry |
| Quality | rubric scores (see [BENCHMARK_PLAN.md §6](BENCHMARK_PLAN.md#6-visual-review-rubric)) | 1–5 | Reviewers watching the retained samples | **human review** |
| | language assessment (Hindi / Hinglish) | notes | Native-speaker review | **human review** |

Every result file also stores the full run config (hashes, versions, GPU) and the sample count `n` for each metric.

## 5. Sample counts and statistics
- Report `n` for every metric, along with min, P50, max and all raw values.
- **P95 is reported only when n ≥ 20.** Below that, P95 is reported as "insufficient samples". Values with 20 ≤ n < 50 are labelled "exploratory". Target n ≥ 50 for headline latency claims.
- Planned counts:
  - Suite A: per case, 3 warmup runs (discarded) and ≥ 10 measured runs. 7 cases give about 70 first-frame observations.
  - Suite B: ≥ 50 turns and ≥ 20 interruptions.
- Cold-start observations are few per run and reported **separately** from warm observations. They are never pooled.

## 6. Increasing-duration stages
Each stage has its own cap, set in the config. A stage runs only if the previous stage passed.

| Stage | Content | Pass criteria (proposed) |
|---|---|---|
| **0. Smoke** | Provision, load, warm up, render one Suite A case, then release the resources | Output video produced. Load and warmup times recorded. Licence and consent gates satisfied. Shutdown confirmed. |
| **1. Short fixed audio** | Suite A, all cases, measured runs; per-stream generation FPS and first-frame latency; peak VRAM | Generation FPS at or above the target playback FPS at the evaluated resolution. Rubric identity and lip-sync ≥ 3. |
| **2. Repeated turns + interruption** | Streaming worker with chunked Suite A audio: repeated turns and interrupts at fixed offsets (A04). Full Suite B once a conversation pipeline exists. | No stale chunks played. Interruption measured. No growth in drift or VRAM across turns. |
| **3. Stability** | Continuous 10–30 min session, speaking and listening | No crash, memory growth or identity drift. Stalls within limits. |

**Note:** Suite B needs ASR, LLM and TTS components that are not yet chosen or authorized. Until then, Stage 2 uses fixed audio with simulated turns.

## 7. Budget controls
- **Paid time includes everything.** The cap covers provisioning, image pull, weight download, model load, compilation, warmup, idle time between tests, and the delay between deciding to stop and billing actually stopping. Storage may bill even while the compute is stopped.
- **A crashed or failing inference process does not stop GPU billing.** Only stopping or terminating the provider resource does that. The operator must confirm the resource state through the provider after every stage and after any failure.
- Before a stage, record the cap and the planned hours. During a stage, check projected cost (`elapsed_h × rate`) at each step, and stop if the remaining budget would not cover the next step plus the shutdown margin.
- **Shutdown mechanism: not yet designed.** Do not assume an automatic shutdown is reliable. It will be designed and tested once the provider setup is known and changes are authorized. Until then, shutdown is a manual, confirmed step recorded in [STATUS.md](STATUS.md) and the [BUDGET.md](BUDGET.md) spend log.

## 8. Instrumentation vs human review
- **Instrumented (automatic):** every timing, FPS, stall, drop, VRAM, runtime and cost field above.
- **Human review:** the visual rubric, believability of the listening state, transitions, language and pronunciation quality, and A/V offset where automatic detection is unreliable.
- **Retained artefacts:** browser recordings and engine outputs, kept outside Git, named by `run_id` and stored next to the metrics file.
