# Benchmark Plan

Status: **plan only — nothing has been executed.** Metric definitions (T1–T6) are in [PRD.md §6](PRD.md#6-provisional-performance-targets-not-verified).

## 1. Purpose
A small, reproducible evaluation that screens candidate realtime avatar models for **latency and visual quality together** before substantial GPU spend.

## 2. Fixed inputs
- **One consented avatar** (reference image/video with documented consent; stored outside Git).
- **Fixed audio set**: generated or recorded once from the text cases in [`benchmark/corpus.json`](../benchmark/corpus.json) (Suite A), then frozen and hashed per [BENCHMARK_HARNESS_SPEC.md §2](BENCHMARK_HARNESS_SPEC.md#2-frozen-audio-suite-a). Durations are known only after recording.
- **Scripted live test**: a short live conversation of ≥ 10 turns with fixed prompts.
- **Interruption test**: barge-in at a fixed point during avatar speech, repeated ≥ 10 times.
- **Stability run**: continuous session of ≥ 10 minutes (speaking + listening) for identity drift, memory growth, and FPS degradation.

Candidate models: [MODEL_SCREENING.md](MODEL_SCREENING.md). Result fields, timing method, and stage gates: [BENCHMARK_HARNESS_SPEC.md](BENCHMARK_HARNESS_SPEC.md).

## 3. Stages
1. **Offline throughput** (fixed audio → frames on GPU): model inference FPS, first-frame latency, VRAM. Cheapest; gates the rest — a model below real-time at target resolution is dropped or re-configured.
2. **Streaming worker**: chunked audio in → frames out in real time; measures chunk-level latency and drift.
3. **End-to-end live**: browser ↔ transport ↔ conversation adapter ↔ worker; measures T1–T6.

## 4. Configuration recorded for every run
Model name + exact version/commit, weight checksum, code & weight licences · GPU model, count, Pod type, region/data center, hourly price · precision (fp32/fp16/bf16/int8), compile flags · output resolution and target FPS · audio chunk size and model context window · warm-up procedure and number of warm-up iterations · client network location and RTT to the Pod · number of concurrent sessions · ASR/LLM/TTS components used · date and git commit of this repo.

## 5. Measurements
| Category | Metrics |
|---|---|
| Latency | T1 per turn (P50, P95, max), first-frame latency, session startup (cold vs. warm), per-stage breakdown (VAD end → ASR final → LLM first token → TTS first audio → first frame → browser playback) |
| Video | Delivered FPS (T3), stalls (> 100 ms without a new frame; count and total duration), dropped frames |
| Sync | A/V offset (T4), caption delay (T5) |
| Interruption | T2 per barge-in; leftover audio after stop |
| Resources | Peak/steady VRAM, GPU utilisation, GPU-seconds per session minute, cost per session minute |
| Reliability | Reconnection time (T6), errors, crashes, memory growth over the stability run |

**Cold-start and warm-session measurements are always reported separately.**

**Sample-size caveat**: P95 from fewer than ~20 samples is not meaningful; with < 20 turns, report the max and all individual values instead and label P95 "insufficient samples". Aim for ≥ 50 turns before reporting P95 as a result.

## 6. Visual review rubric
Scored 1–5 by at least one reviewer per sample (ideally two, blind to model name), against the PRD visual requirements:

| Criterion | 1 (fail) | 5 (target) |
|---|---|---|
| Identity stability | visible drift/warping | indistinguishable from reference throughout |
| Lip-sync accuracy | mismatched / lagging | closures and visemes correct |
| Mouth speed & amplitude | exaggerated or mumbled | natural for the speech |
| Blinks & head motion | frozen or looping | natural, non-repetitive |
| Listening state | frozen / uncanny | attentive and natural |
| Transitions | visible pops/resets | seamless, incl. on interruption |
| Artefacts | teeth/eyes/edges broken | none noticeable at 100% view |

Reviewable samples (recorded browser captures + offline renders) are retained **outside Git**, named by run ID, alongside the metrics file.

## 7. Budget-aware stop conditions
Before any run: state the authorized spend cap for that run (see [BUDGET.md](BUDGET.md)) and the planned Pod hours.
Stop the run, release GPU resources, and report when any of these occur:
- Planned spend cap for the run reached, or projected to be exceeded.
- Offline stage shows inference below real time at minimum acceptable resolution with no clear fix.
- Model setup (weights, dependencies) blocked for > a pre-agreed time (e.g. 1 hour of Pod time).
- Rubric score ≤ 2 on identity stability or lip-sync on the fixed audio set.
- Licence found to prohibit intended use.
- Pod idle with no active test.
