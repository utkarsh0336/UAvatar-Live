# InfiniteTalk: live feasibility, 4K delivery and the next GPU experiment

Status 2026-12-11: **local audit only.** No pod was started and no weights were downloaded. `setup_pod.sh` and `phase_probe.py` are untested; their first run is the test.

## Pinned setup (reused from Avtar, read-only)

| Part | Pin |
|---|---|
| Code | `MeiGen-AI/InfiniteTalk@50aa0a94184315407a991ae804d9b58d6d311ba8` (Apache-2.0) |
| Base | `Wan-AI/Wan2.1-I2V-14B-480P@6b73f84e66371cdfe870c72acd6826e1d61cf279` (Apache-2.0) |
| InfiniteTalk weights | `MeiGen-AI/InfiniteTalk@d59847eb…` `single/infinitetalk.safetensors`, sha256 `ff1d43f9…3721` |
| Audio | `TencentGameMate/chinese-wav2vec2-base@3991242c…`, plus `model.safetensors` from `refs/pr/1@5f7a6cfd…` (MIT) |
| LoRA | `lightx2v/Wan2.1-I2V-14B-480P-StepDistill-CfgDistill-Lightx2v@9bedb7ce…` rank-64 4-step (Apache-2.0) |
| Settings | bf16, 4 steps, LoRA 1.0, text guide 1.0, audio guide 2.0, shift 2, motion_frame 9, frame_num 81, seed 42, colour correction 1.0 |
| Runtime fixes | Avtar `sdpa_shim` (SDPA instead of flash-attn on sm_120), xformers Cutlass on Blackwell, xfuser TORCH attention for Ulysses, `inspect.ArgSpec` alias, Ulysses N ∈ {1, 2, 4, 8} |

Licence status is from Avtar `configs/licence_gate.json`, an engineering review and not legal advice.

## What the pinned code does from Kokoro audio to the first frame

| # | Step | Where | Consequence for live |
|---|---|---|---|
| 1 | Integrated-loudness normalisation of the **whole** file | generate_infinitetalk.py:283-289 | Needs the full utterance; a fixed gain would remove this dependency (untested) |
| 2 | wav2vec2 over the **whole** speech array, on CPU | :323-345, 551, 616 | Bidirectional encoder: each embedding depends on all of the audio. Per-clip encoding changes the input the model was trained on |
| 3 | The embedding must be longer than 81 frames (3.24 s), or the run asserts | multitalk.py:478-482 | Short replies have to be padded |
| 4 | Each clip is 81 frames. Frame t uses audio t-2..t+2 | multitalk.py:497, 521-528 | Clip 0 needs 3.32 s of audio before it can start |
| 5 | All 4 steps run on all 81 frames together. With text guide 1.0 that is 2 DiT passes per step | multitalk.py:651-760 | No frame exists until the whole clip is denoised |
| 6 | VAE decode of the clip, then colour correction | multitalk.py:775-785 | First frame = clip time + decode |
| 7 | The next clip is conditioned on the last 9 frames, so it adds 72 frames and cannot start before the previous clip finishes | multitalk.py:791-799 | Strictly sequential: no pipelining across clips |
| 8 | The Avtar worker returns a finished MP4 per job. No frame streaming, no cancel | Avtar it_server.py, runpod_backend.py | Both have to be built |

Frames can leave a clip as soon as it is decoded (clip k gives frames 72k+9 … 72k+80). That is the only incremental output point.

## Throughput (measured, not assumed)

| Run | Output | Generation | Generated fps | Short of 25 fps |
|---|---|---|---|---|
| Avtar live, warm, 4× RTX PRO 6000, Ulysses 4, 480 bucket | 896×448, 508 frames (20.3 s) | 324 s | **1.57** | **15.9×** |
| Avtar A/B, 1× RTX PRO 6000, 480 bucket | 576×704, 299 frames | 686 s | 0.44 | 57× |
| Avtar P03, 1× RTX PRO 6000, 720 bucket, offload on (timing partly contaminated) | 832×1088, 138 frames | 1021 s | 0.14 | 185× |

On the 4-GPU run one clip averages 324 s / 7 = **46 s**. That is the earliest first frame for a warm worker, against a 1.0 s target. An 8-GPU Ulysses run cannot exceed 2× on this, and the 720 bucket has 2.2× the pixels per frame. **Live InfiniteTalk at 25 fps is not reachable with the verified setup.** Closing the gap would need ~16× more throughput *and* ~46× lower first-clip latency at 480, which means a different (causal/streaming, few-step) model design, not a serving change.

## 4K: what it means here

- **Native generation:** the only buckets are `infinitetalk-480` and `infinitetalk-720`. For `presenter.png` (1672×941) the code picks **896×448** (480; 2:1 bucket, 52 px removed top and bottom of the source) or **1280×704** (720; 0.55 bucket, 10 px removed top and bottom). Never 3840×2160.
- **Delivery path:** 1280×704 → ×3 → 3840×2112, plus a 24 px band top and bottom → **3840×2160 encoded**. This keeps the full generated frame, with no stretch and no crop. From 896×448 it would be ×4.29 → 3840×1920 + 120 px bands.
- **Report separately:** native generation size, upscaled size, encoded size, browser-received size (`videoWidth`/`videoHeight` and `getVideoPlaybackQuality()`), and generated vs delivered frame counts. Duplicated or interpolated frames are never counted as generated.
- **Upscaler candidates** (temporal-consistent; none downloaded):
  - SeedVR2-3B/7B: Apache-2.0 per its model cards; one-step diffusion; no published 4K timing.
  - FlashVSR v1.1: streaming; ~17 fps at 768×1408 on one A100 per its paper; licence not yet confirmed.
  - Real-ESRGAN: BSD-3, per-frame, not temporal; Avtar's allowed post-process.
  - 4K output is ~7.7× the pixels of FlashVSR's quoted size, so even the fastest candidate is unlikely to run at 25 fps 4K live on one GPU. Unmeasured.
- **Comparison tool:** `compare_upscale.py` reports frame-count and duplicate checks, full-frame and mouth-box fidelity (UHD downscaled back to native, PSNR/SSIM), and added HF flicker. It also writes side-by-side and mouth close-up videos. Identity drift is left to visual review because no face-embedding model is local.
  - **Tool check:** run on a Lanczos ×4.29 control (not an AI upscaler) of 5 s of the Avtar live clip: 129 frames, padding 120/120, mouth SSIM 0.996, flicker ratio 0.90.
  - **Local CPU 4K timing:** Lanczos scale + x264 veryfast on a 32-thread CPU ran at 57.6 fps. Scaling and encoding are not the bottleneck; generation is.

## Smallest GPU experiment that answers what is still open

**Open questions:**
1. Per-phase timing at 480 and 720 on one GPU: per DiT pass, VAE, first-clip wall time, wav2vec on CPU.
2. Does the emotion phrase visibly change Nancy's face at text guide 1.0?
3. Native 720 quality of Nancy's `presenter.png` at full landscape framing.

**Inputs:** `presenter.png` (authorised) and a 3.3 s Kokoro English line (one clip, 82 frames).

```bash
# on a 1x RTX PRO 6000 (96 GB) pod, image runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2204, 200 GB disk
bash setup_pod.sh
. /workspace/it/venv/bin/activate
python phase_probe.py --code /workspace/it/code --ckpt /workspace/it/ckpt --image presenter.png \
  --audio line_3p3s.wav --size infinitetalk-480 --out /workspace/it/probe480
python phase_probe.py --code /workspace/it/code --ckpt /workspace/it/ckpt --image presenter.png \
  --audio line_3p3s.wav --size infinitetalk-720 --emotions neutral,happy --out /workspace/it/probe720
```

**Cost estimate** (1× RTX PRO 6000 Secure at $2.69/h, Avtar BUDGET.md; re-read the live price before creating):

| Phase | Basis | Minutes |
|---|---|---|
| Pod start to SSH | Avtar measurement | ~1.5 |
| Setup + weight download (~95 GB) | Avtar: 264–570 s | 5–10 |
| Model load ×2 (480 run, 720 run) | Avtar 1-GPU: 148 s | 5 |
| 480: 6 jobs × 1 clip | Avtar A/B: ~171 s per clip on 1 GPU | ~17 |
| 720: 2 jobs × 1 clip | P03: ~107 s per step × 4 | ~15 |
| Encode + copy back | | ~2 |
| **Total** | | **~45–50 min ≈ $2.00–2.25** |

Suggested hard cap: 60 min / $2.70. An AI upscaler test (SeedVR2-3B, ~+15 min, ~$0.70) is a separate approval, because it needs another weight download.
