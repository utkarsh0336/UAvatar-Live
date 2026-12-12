# Real-time Nancy video call: shortlist and first GPU test (proposal)

Status: **proposal for approval. No Pod created, renderer unchanged, GPU auto-start off.** Research date 2026-12-11. It builds on [MODEL_SCREENING.md](MODEL_SCREENING.md); new reads are cited inline.

## 0. Blocker to know first: the voice pipeline alone misses the latency target

The latency targets are: typical reply ≤ 1.0 s, P95 ≤ 1.5 s from speech end to the first synchronized reply.

The hosted English voice call (audio only, no avatar) currently measures **2.35 / 2.55 / 2.97 s** from speech end to first audible audio. That is n = 3 turns, measured on 2026-12-11 with the synthetic mic.

| Stage | Time |
|---|---|
| End-of-speech wait | ~0.6 s |
| STT (Whisper base.en, CPU) | 0.55–1.0 s |
| First Groq token | 0.45–0.53 s |
| First Kokoro chunk (CPU) | 0.4–0.9 s |

**No avatar renderer can bring the end-to-end figure under 1.0 s while this pipeline stays as it is.** The renderer only adds time on top. A GPU test can therefore prove one thing only: **how much the renderer adds**. Reaching the end-to-end target also needs voice work:
- shorter or smarter endpointing;
- streaming or GPU STT;
- GPU TTS;
- possibly a faster LLM path.

That voice work is not part of this proposal. I recommend gating the renderer on its *added* latency (§3) and handling the voice path as a separate step.

## 1. Shortlist

| | **A. SoulX-FlashHead Pro** (practical config) | **B. MuseTalk 1.5 on an InfiniteTalk base loop** |
|---|---|---|
| What it does | 1.3B diffusion model. Generates the whole head from one image plus audio. | Single-step inpainting of the mouth region (256×256 face crop) onto a source video. Head motion and blinks come from the source. |
| Practical config | RTX 5090, `FLASHHEAD_LOSSY_ACCEL=1`, 512×512, tighter face crop (Variant B) | Source = InfiniteTalk clip of Nancy (identity, blinks, head motion), with MuseTalk driving the lips. Served frame by frame. |
| Streaming in/out | Yes, in chunks. Each step consumes **1.12 s of new audio** and emits 28 frames, with no lookahead ([§3.1](MODEL_SCREENING.md#31-soulx-flashhead-soul-ai-lab--re-verified-in-prompt-03)). The repo offers only a Gradio streaming demo, with no WebRTC or WebSocket server. | Frame-level, with a short Whisper-tiny audio window. [LiveTalking](https://github.com/lipku/LiveTalking) (Apache-2.0) serves MuseTalk over WebRTC and lists "数字人说话被打断" (interruption supported). |
| Published speed (author claims, **engine FPS, not browser**) | 30.6 FPS with lossy accel, 20.2 FPS without, on 1× RTX 5090 ([README](https://github.com/Soul-AILab/SoulX-FlashHead)). The same README also says real-time "can only be supported on two RTX-5090". The HF card gives 10.8 FPS on an RTX 4090. Issues #24 and #27 report under 20 FPS on 2× L40S and on 2× 5090. | LiveTalking table: musetalk 72 fps on RTX 4090, 45 on 3090, 42 on 3080 Ti. MuseTalk README: "30fps+ on V100". |
| Renderer-added latency (our estimate, unmeasured) | The 1.12 s chunk must arrive before generation. Kokoro produces it faster than real time, then 28 frames take ~0.9 s at 30 FPS, so **about +1.0 s**. | The first frame needs only a few audio frames, so **likely +0.1–0.3 s**. |
| Our evidence | A real Nancy clip (A4000, bf16, no lossy accel): identity good, but **green-tinted teeth, unstable upper-lip edges, poor mouth closure in pauses**, and about 3 FPS. Lossy accel may degrade quality further. | None yet. Official limits: 256×256 face region, "lip shape and lip colour are not well preserved", "jitter … single-frame generation". |
| Code / weight licence | Code Apache-2.0. Pro weights are Apache-2.0 per the [HF card](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B), restated by a maintainer in #86. HF metadata still says `other`. Lite is blocked (LTX VAE). | Code MIT. Weights: the README says "available for any purpose, even commercially", but also "trained on HDTF and private dataset … communicate with the HDTF owner about commercialization". Helper models (DWPose, face-parsing, S3FD, sd-vae-ft-mse, whisper-tiny) have **licences not verified**. Production use is **not cleared**; evaluation is OK. |
| GPU need | Documented only on RTX 5090-class hardware. | Runs on 3080 Ti class and up (LiveTalking table). |

**Excluded this round**
- *Ditto*: requires the InsightFace detector, which is non-commercial only.
- *"Ampixa talkinghead"*: no repo or weight licence found from primary sources; secondary posts say it is distilled from Ditto and "renders clips, not live streams".
- *AVTR-1 / AURA*: non-commercial licences.
- *Live Avatar / FlashTalk*: need 5–8 GPUs per stream and publish about 3 s of end-to-end latency.
- *Wav2Lip* (in LiveTalking): its weight terms were not checked this session, so it was not considered.

## 2. Recommended first test: **B, MuseTalk 1.5 with an InfiniteTalk base loop**

**Why B before A**
- A adds about 1 s structurally because of its 1.12 s chunk, which by itself breaks the per-renderer budget.
- A's 25 FPS needs lossy acceleration on a 5090, and its quality defects are already documented.
- B is the only shortlisted option with frame-level streaming, a published >25 FPS on a cheap GPU, and an existing interruption path.
- B also reuses InfiniteTalk as Nancy's visual reference. The face identity, skin, hair, blinks and head motion come from a real InfiniteTalk render, so only the mouth is synthetic.

**Biggest risk:** mouth sharpness and teeth at a 256×256 face crop, and the lip colour. The visual review decides this, not the FPS.

**Inputs (all already authorized)**
- Nancy portrait `nancy-portrait.png` (sha `7ca1d2dd…`).
- Base video: the hosted-test InfiniteTalk clip (`hosted-test-02`, 7.08 s, 896×448), played as a ping-pong loop. A plain still-image base is also run as a control.
- Audio: the same Kokoro `af_heart` English voice the call uses. One short reply with a pause, then a second turn where the user interrupts while Nancy is speaking. These are synthetic-mic fixtures from the existing call UI.

**Plumbing (built and rehearsed locally before any Pod, no GPU cost)**
- A new `StreamingAvatarRenderer` sits behind the existing `AvatarRenderer` seam (`avatar.py`: `begin_turn`, `push_audio`, `end_turn`, `cancel`). Voice and Groq are unchanged.
- Frames come back from the Pod over the SSH tunnel and reach the browser with the audio's PTS, so the browser can measure A/V sync.
- I first rehearse with a CPU fake renderer (moving mouth box) through the same call UI. This shows that the timing, interruption and FPS counters work before paying for the GPU.
- **The hosted site at uavatar-live.ubossai.com is not touched.** The test runs from a local backend and browser against the Pod.

## 3. Pass criteria

| Measure | How | Target |
|---|---|---|
| Renderer-added latency | First synced video frame minus first audible audio, per turn | typical ≤ 0.25 s, P95 ≤ 0.4 s |
| End-to-end speech end → first synced frame | Server and browser timestamps | Reported against ≤ 1.0 / P95 ≤ 1.5 s. **Expected to fail on the voice path (§0), not on the renderer.** |
| Delivered browser FPS | `getVideoPlaybackQuality` / `requestVideoFrameCallback` over every reply | sustained ≥ 25, with dropped frames reported |
| A/V sync | Frame PTS vs audio clock, plus a bilabial check ("B" in "UBOSS") | within ±1 frame (±40 ms) |
| Interruption → stop | Barge-in detected → last frame and sample shown | ≤ 250 ms |
| Visual (side by side with the InfiniteTalk sample) | Frames at fixed points plus playback: identity, upper lip, teeth (tint and detail), mouth closure in pauses, blinking, stability and seams at the crop edge | No green teeth, no lip-edge breakup, closed mouth in pauses, no visible seam. This is a human verdict, and **good FPS is not proof of quality**. |

**Sample size:** about 20 turns per configuration, so the P95 is weak (n = 20). It will be reported as such.

## 4. GPU, cost, time cap, shutdown

Current rates and stock come from RunPod `list-gpu-types` (POD), read 2026-12-11.

| GPU | Community | Secure | Stock |
|---|---|---|---|
| **RTX 4090 24 GB** (recommended) | **$0.34/h** | $0.89/h | LOW; CUDA 13.2 available (EU-RO-1, US-IL-1) |
| RTX 5090 32 GB (fallback) | $0.69/h | $1.39/h | LOW; CUDA 13.2 (EU-CZ-1, EU-RO-1, EUR-IS-1, EUR-NO-1) |

**Time budget from Pod creation**

| Step | Time |
|---|---|
| Pod create and SSH | ~3 min |
| Env install (hash-locked) and file-transfer check | ~12 min |
| Weights (MuseTalk, sd-vae, whisper-tiny, DWPose, face-parse; ~5 GB, checksummed) | ~4 min |
| Avatar preparation (base loop) | ~5 min |
| Warmup | ~2 min |
| Test (2 configs × ~20 turns, plus interruption) | ~20 min |
| Retrieving clips and logs | ~4 min |
| Buffer | ~10 min |
| **Total** | **≈ 60 min** |

**Cost estimate:** 4090 Community ≈ **$0.34**. Fallbacks: 4090 Secure ≈ $0.89, 5090 Community ≈ $0.69.

**Caps asked for:** **75 min from Pod creation and $1.20 total**, one Pod only. A 5090 Secure ($1.39/h) is used only if the whole run still fits inside $1.20, which in practice means it is not used.

**Before allocation:** re-read price and stock, confirm `delete-pod` access, and check the SSH key and file round-trip against the local rehearsal.

**Shutdown:**
- Terminate at ~65 min whatever the state.
- Confirm with `get-pod` → 404 and `list-pods`.
- Touch no other Pod.

## 5. If B fails visually

- If B fails only on mouth detail, the next step is **A (FlashHead Pro, RTX 5090 Community $0.69/h, lossy accel on and off, Variant B crop)** with the same rig and caps. It is accepted that A adds about 1 s.
- If both fail, no single-GPU candidate with usable terms is currently known to meet the visual and latency targets together. I would report that rather than propose more spend.
