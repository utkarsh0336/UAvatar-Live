# Nancy live renderer: SoulX-FlashTalk-14B plan

Owner decision (2026-12-22): use the option that looks most real. That is **SoulX-FlashTalk-14B**, the
streaming few-step distillation of InfiniteTalk (Wan2.1-I2V-14B), from the same lab as the FlashHead worker
already in staging. The owner's reference clip is our own offline InfiniteTalk render (1910 s of 4x RTX PRO
6000 for 55 s of video), so plain InfiniteTalk cannot run a live call.

## What is known vs. unmeasured

| Item | Value | Source |
|---|---|---|
| Output | 416x720 (W x H), 25 fps, 28 new frames (1.12 s) per step, 4 denoise steps | `flash_talk/configs/infer_params.yaml` @ `2ba2e1e` |
| Real-time hardware | "only on 8xH800 or higher"; 4-GPU version "coming soon" | vendor README |
| Vendor speed | 0.87 s start-up, 32 FPS on 8xH800 | vendor claim, **not measured by us** |
| 1 GPU | >64 GB VRAM (40 GB with `--cpu_offload`), not real-time | vendor README |
| Licences | code Apache-2.0; weights apache-2.0 (54.5 GB, ungated); wav2vec MIT | HF API, 2026-12-22 |

**Latency honesty.** A step can only start once its 1.12 s of reply audio exists. Expected first frame after
the caller stops ≈ STT + LLM first clause (~0.4 s) + TTS of 1.12 s audio + one step (~0.9 s on 8 GPUs)
≈ **1.6–2.2 s**, above the 1.0 s target. Shorter chunks (`--ft-frame-num 17` → 0.48 s of audio per step) may cut
this but are outside the vendor's trained setting: measure quality before using them. The earlier FlashHead
path measured first frame ~0.34 s after audio, so this is the realism-vs-latency trade the owner chose.

## Code (this branch)

- `benchmark/flashhead/pod/flashtalk_engine.py` — FlashTalk with the FlashHead engine interface; rank 0 serves,
  ranks 1..N-1 mirror each step via `torch.distributed.broadcast` (same seed → identical noise).
- `fh_stream_server.py --engine flashtalk [--ft-frame-num N] [--prompt ...]` — same wire protocol, so the
  backend, browser, cancel/interrupt handling and QA export are unchanged. Idle library / Detail / HD are
  512x512 FlashHead tools and are disabled; listening uses FlashTalk silence or `--cache-idle-chunks`.
- `ft_smoke.py` + `setup_flashtalk_smoke.sh` — one offline Nancy render through the engine, per-step timing
  JSON, pip freeze, nvidia-smi, input hashes, hard wall-clock limit. CPU tests: `python test_flashtalk_engine.py`.

## Runs needing explicit approval (nothing has been started)

Inputs (private, not in Git): approved Nancy still `d6a7040d…` cropped to `nancy_416x720.png`, frozen WAV
`642340fd…` (5.44 s, "UCXO helps teams manage approvals and records…"). The preflight manifest still says
`portrait_animation_permission: pending` — the owner must confirm before Run A.

| Run | Hardware | Goal | Est. time | Est. cost (rate to be re-read live) |
|---|---|---|---|---|
| A | 1x H200 141 GB (or H100 80 GB) | Likeness, lip sync, hands/torso vs reference; 1-GPU step time | ≤ 50 min | ~$3–$4.5 at $3.59–$5.29/h |
| B | 8x H100/H200 SXM | Real-time step p95 < 1.12 s; chunk-length experiment | ≤ 30 min | ~$11–$18 at $21.5–$35/h |
| C | as B, via gpu_manager | Live call acceptance (Phase 3 gates) | per session | ~$0.36–$0.58 per call-minute + cold start |

Cold start downloads 56 GB per pod; a network volume (~60 GB) would avoid that for later runs (paid storage,
separate approval). Each run: re-read the live rate and account GPU limit, copy `out/` back, terminate, confirm
404 and billing. Do not run B unless A passes human review.

## Rollback

Omit `--engine flashtalk` (default `flashhead`) — the staging FlashHead Lite path is untouched.
