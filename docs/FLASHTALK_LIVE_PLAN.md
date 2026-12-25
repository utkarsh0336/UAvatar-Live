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

## Runs (results 2026-12-22)

| Run | Hardware | Result | Spend |
|---|---|---|---|
| A | 1x H100 80GB SXM, $4.39/h | Identity kept, gestures, lip lag 0 (crude); 3.96 s/step (RTF 3.5) | ≈ $3.01 (2 attempts) |
| B | 8x H100 80GB SXM, $35.12/h | **0.814 s median / 0.829 s p95 per 1.12 s step → real time**; 17-frame chunks 0.69 s per 0.48 s → not real time | ≈ $10.17 |
| C | as B, via gpu_manager | Live call acceptance (Phase 3 gates) — **needs its own approval** | est. $0.59 per pod-minute + ~12 min cold start (~$7) |

Live latency (estimate from measurements): speech end → first lip-synced frame ≈ STT + LLM first clause + TTS of
1.12 s audio + 0.81 s step + transport ≈ 1.6–2.0 s. The 1.0 s target is not reachable with this model's 1.12 s
chunk; the "listening" stream (silence chunks) keeps Nancy moving while she waits.

## Live configuration (Run C)

Bundle: `FT_CODE=… NANCY_IMG=… MODELS=… OUT=… bash benchmark/flashhead/pod/build_bundle_ft.sh` → `mt_bundle_ft.tgz`
(code + Nancy crop + speech code; weights download on the pod at pinned revisions).
Backend env: `LIVE_GPU_RENDERER=flashtalk`, `LIVE_GPU_GPU_COUNT=8`, `LIVE_GPU_GPU_TYPE=NVIDIA H100 80GB HBM3`,
`LIVE_GPU_CLOUD=SECURE`, `LIVE_GPU_PRICE_PER_HR=35.12` (whole pod), `LIVE_GPU_CONTAINER_DISK_GB=150`,
`LIVE_GPU_BOOT_TIMEOUT_S=1200`, `LIVE_GPU_BUNDLE_PATH=<mt_bundle_ft.tgz>`, plus day/month caps sized for
~$35/h. `setup_eval.sh` installs the Run A/B pins; `boot.sh` starts `torchrun --nproc_per_node=8 fh_stream_server.py
--engine flashtalk`. The cap check refuses a start whose worst case exceeds the day or month cap.

## Rollback

Unset `LIVE_GPU_RENDERER`/`LIVE_GPU_GPU_COUNT` (defaults `flashhead`, 1 GPU) and use the FlashHead bundle — the staging FlashHead Lite path is untouched.
