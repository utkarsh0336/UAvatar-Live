# Realtime Avatar Model Screening

**Research date:** 2026-12-11 (initial screen, Prompt 02). **Re-verified 2026-12-11 (Prompt 03)** for FlashHead and Ditto against licence files, model cards, source code and issues. Section 7 lists the corrections made then; the tables and recommendation below reflect them. **Method:** public web research only. I read the official GitHub READMEs and LICENSE files, the Hugging Face (HF) model cards, arXiv abstracts and HTML, and project pages. Nothing was cloned, downloaded, installed or run.

**How to read this document**
- Every speed and quality figure below is a **published claim by the authors**. None of it is our measurement.
- "Issue report" means a GitHub issue title from a user. It is a caveat, not an official specification, and I did not read the issue bodies.
- "Not documented" means the official sources I read do not state it.
- No candidate has a tagged release. Versions are identified by the date of the latest README or model card. **The exact commit must be pinned at benchmark time.**

> **Name disambiguation.** "Live Avatar" below is the open-source research project by **Alibaba Quark** ([github.com/Alibaba-Quark/LiveAvatar](https://github.com/Alibaba-Quark/LiveAvatar)). It is **unrelated** to HeyGen's hosted "LiveAvatar" service. That service is a hosted rendering API and is out of scope (see [AGENTS.md](../AGENTS.md)).

## 1. Terms used
| Term | Meaning here |
|---|---|
| **True streaming** | The model accepts audio incrementally and emits video incrementally, chunk by chunk. A file-in → MP4-out pipeline that is merely fast is **fast offline generation**. |
| **Generation FPS** | Frames produced per second by the GPU. This is not the same as **playback FPS** (the rate the video is meant to be shown at) or **delivered browser FPS** (what the user actually sees). |
| **Aggregate vs per-stream** | "N streams on one GPU" (aggregate) is different from one stream's speed. |
| **Multi-GPU single stream** | Several GPUs working on *one* conversation, for example pipeline parallelism. This does not add call capacity. |
| **First-frame latency** | Warm time from first audio input to first output frame. Cold start (weight load, compile) is separate. |
| **Lookahead / chunk** | Audio that must be buffered before a chunk can be generated. It adds latency on top of GPU execution time. |

## 2. Compact comparison

| | **SoulX-FlashHead** | **Ditto** | **Live Avatar** (Alibaba Quark) | **SoulX-FlashTalk** | **MuseTalk 1.5** |
|---|---|---|---|---|---|
| Publisher | Soul AI Lab | Ant Group | Alibaba (Quark) | Soul AI Lab | Tencent Music Lyra Lab |
| Type | 1.3B diffusion talking head (Wan2.1 base) | Motion-space diffusion + warping renderer | 14B diffusion (Wan2.2-S2V base) | 14B diffusion (Wan2.1-I2V / InfiniteTalk base) | Single-step lip-region inpainting |
| Input | image + audio | image + audio | image + audio (+ prompt) | image + audio (+ prompt) | **video** + audio, per-avatar prep step |
| Code / weights public | yes / yes | yes / yes | yes / yes (LoRA + base) | yes / yes | yes / yes |
| Code licence | Apache-2.0 | Apache-2.0 | Apache-2.0 | Apache-2.0 | MIT |
| Weight licence | **Pro:** DiT + Wan VAE Apache-2.0 per the model card. **Lite:** requires the LTX-Video 0.9 VAE, whose RAIL-M licence is **academic/research only, excludes commercialization** | **Not stated separately**. Its required InsightFace detector is **non-commercial research only** | Apache-2.0 (LoRA and Wan2.2 base) | Apache-2.0 | MIT, with an HDTF/private-data caveat |
| Streaming design | yes. Per step consumes **0.96 s (Lite) / 1.12 s (Pro)** of new audio and outputs 24 / 28 frames | yes (online mode; ~0.4 s overlap; waits for a full clip of features) | block-wise autoregressive (internal) | chunk-based (internal) | not documented (file-based "realtime" mode) |
| Published speed | Lite **96 FPS aggregate**, "3 concurrent streams at 25+ FPS" on 1× RTX 4090. Pro 30.6 FPS on 1× RTX 5090 (lossy accel.) | Online RTF 0.895, "FFD" 385 ms (A100, TensorRT). What FFD covers is undefined in the paper | **45 FPS, TTFF 1.21 s on 5× H800/H100** (FP8). 1 GPU: ~3.7–5 FPS | **32 FPS, 0.87 s startup on 8× H800** | 30 FPS+ on V100 |
| Resolution | not documented at inference (trained at 512×512) | 512×512 head; up to 1920 full body | 720×400 | 720×416 | 256×256 face region |
| Motion | lips, head and face; no body | lips, head pose, blink, gaze, expression | face, body gestures, mild background | full-body motion | **lips only**; the rest comes from the source video |
| Interruption API | not documented | not documented | not documented | not documented | not documented |
| Role for us | **Pro: only candidate whose documented terms support a bounded evaluation** (realtime claim is RTX 5090 + lossy accel). Lite: blocked | **Blocked** (required non-commercial detector; undocumented weights) | Quality probe (multi-GPU) | Quality probe (8 GPU) | Reference baseline only |

## 3. Candidate notes

### 3.1 SoulX-FlashHead (Soul AI Lab) — re-verified in Prompt 03
- **Sources:**
  - Repo: [GitHub](https://github.com/Soul-AILab/SoulX-FlashHead), with its [LICENSE](https://github.com/Soul-AILab/SoulX-FlashHead/blob/main/LICENSE) (Apache-2.0; the copyright line is an unfilled template)
  - Weights: [HF Soul-AILab/SoulX-FlashHead-1_3B](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B) and its [raw card](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B/raw/main/README.md)
  - Paper: [arXiv 2602.07449](https://arxiv.org/abs/2602.07449)
  - [Project page](https://soul-ailab.github.io/soulx-flashhead) and [streaming demo Space](https://huggingface.co/spaces/Soul-AILab/SoulX-FlashHead)
- **Version examined:** README news up to 2026-11-30. The repo shows 51 commits and no tagged release. The HF repo shows 29 commits (14.3 GB). Exact commits must be pinned at download time.

**Components actually required.** The source is [`flash_head/src/pipeline/flash_head_pipeline.py`](https://github.com/Soul-AILab/SoulX-FlashHead/blob/main/flash_head/src/pipeline/flash_head_pipeline.py):
- `self.use_ltx = model_type == "lite"`.
- Lite loads `Model_Lite/` and `VAE_LTX/`. It does not load the Wan VAE.
- Pro loads `Model_Pro/` and `VAE_Wan/Wan2.1_VAE.pth`. It does not load VAE_LTX.
- Both need `facebook/wav2vec2-base-960h`.
- MediaPipe face detection (`mediapipe==0.10.9`) is used only when `use_face_crop` is true. Both Gradio apps default it to false, so it is **optional**.
- The Wan2.1 base weights are not downloaded or loaded; Wan is the architecture origin only.
- HF file sizes: Model_Lite 6.11 GB, Model_Pro 6.03 GB, VAE_LTX 1.68 GB, VAE_Wan 508 MB.
- The official download command fetches the whole repo, including both variants.

| Component | Needed by | Documented terms | Source |
|---|---|---|---|
| FlashHead DiT weights | Lite + Pro | Model card "Component Licenses": "SoulX-FlashHead-1.3B transformer DiT weights: Apache-2.0". HF metadata says `license: other`; no LICENSE file in the weight folders | [HF card](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B) |
| Wan2.1 VAE | Pro | "VAE_WAN (Wan-2.1 VAE): Apache-2.0". Wan2.1 is Apache-2.0 upstream | [HF card](https://huggingface.co/Soul-AILab/SoulX-FlashHead-1_3B), [Wan2.1 LICENSE](https://github.com/Wan-Video/Wan2.1/blob/main/LICENSE.txt) |
| LTX-Video 0.9 VAE | **Lite only** | The card calls it "RAIL-M" / "Open-RAIL-M". Lightricks' actual licence, *LTX Video 0.9 RAIL-M (2024-11-22)*, defines the Permitted Purpose as "academic or research purposes only, and explicitly excludes commercialization" | [Lightricks licence](https://huggingface.co/Lightricks/LTX-Video/blob/main/ltx-video-2b-v0.9.license.txt) |
| wav2vec2-base-960h | Lite + Pro | Apache-2.0 | [HF](https://huggingface.co/facebook/wav2vec2-base-960h) |
| MediaPipe face detection | optional | Code repo is Apache-2.0; the model-file terms were not checked | — |

**Licence status**
- **Documented permission:**
  - The model card states "If you only use Pro variant (VAE_WAN), the whole workflow is under Apache-2.0."
  - In [issue #86](https://github.com/Soul-AILab/SoulX-FlashHead/issues/86), a maintainer (collaborator, 2026-11-19) restated the same component list.
  - Apache-2.0 grants use and redistribution with no field-of-use restriction.
- **Documented restriction:** Lite requires the LTX 0.9 VAE, which is restricted to academic/research use with commercialization excluded. The card's "Open-RAIL-M" label understates this. [Issue #88](https://github.com/Soul-AILab/SoulX-FlashHead/issues/88) raises exactly this and has no maintainer reply.
- **Missing or ambiguous:**
  - HF metadata says `other`, not `apache-2.0`.
  - There is no licence file next to the weights.
  - Training-data provenance and rights are not stated.
  - The maintainer reply on #86 did not explicitly answer the commercial-use question.
- **Internal evaluation:**
  - Pro: supported by the documented Apache-2.0 terms.
  - Lite: "academic or research purposes only" does not clearly cover internal evaluation by a company building a commercial product. Treat it as **not supported** until clarified.
- **Production adoption:**
  - Pro: **not blocked by any documented restriction**, but **not cleared** either. The inconsistencies above are flagged as [AGENTS.md](../AGENTS.md) requires. Who clears production use, and how, has not been defined. It is not "commercially approved".
  - Lite: **blocked** by the documented restriction.

**Streaming behaviour.** Derived from [`infer_params.yaml`](https://github.com/Soul-AILab/SoulX-FlashHead/blob/main/flash_head/configs/infer_params.yaml), [`gradio_app_streaming.py`](https://github.com/Soul-AILab/SoulX-FlashHead/blob/main/gradio_app_streaming.py) and [`flash_head/inference.py`](https://github.com/Soul-AILab/SoulX-FlashHead/blob/main/flash_head/inference.py). The arithmetic is ours.
- Config: `frame_num: 33`, `motion_frames_latent_num: 2`, `tgt_fps: 25`, `sample_rate: 16000`, `cached_audio_duration: 8`, `512×512`. Sampling steps are set to 4.
- Motion frames = (2 − 1) × VAE temporal stride + 1. That is 9 for Lite (stride 8) and 5 for Pro (stride 4).
- **Per step, Lite consumes 24 frames = 0.96 s of new audio and outputs 24 frames. Pro consumes 28 frames = 1.12 s and outputs 28 frames.**
- **"1.32 s" is the 33-frame denoising window (33 / 25 fps)**, which includes the motion/overlap frames. It is not the per-step advance and not lookahead. The earlier screening's "~1.3 s audio unit" wording was imprecise.
- **No lookahead beyond the current chunk.** The newest audio frame used is the end of the current chunk (indices clamped to the window end). However, a chunk cannot start until all of its audio has arrived.
  - Earliest first frame ≈ time for the TTS to deliver 0.96 s or 1.12 s of audio, plus one 4-step generation, plus decode.
  - A TTS that runs faster than real time shortens the first part. Real-time audio input would add the full chunk duration.
  - Whether the wav2vec2 features are bidirectional within the window was not checked.
- The demo groups 3 chunks (2.88 s / 3.36 s) per displayed Gradio segment "to avoid stutter". This is a demo-transport choice, not a model requirement, but it shows the demo is not low-latency.
- Whether a shorter `frame_num` works without retraining is **undocumented. It needs testing.**

**Speed claims (published, not ours)**
- Lite: "96 FPS, or 3-concurrent real-time (25+ FPS) streaming on single RTX4090".
- Pro: "30.6 FPS (real-time) on a single RTX 5090 with `FLASHHEAD_LOSSY_ACCEL=1`, and 20.2 FPS with acceleration disabled" (README, 2026-11-30). The lossy flag enables FP8 GEMM and fused kernels, which "may slightly affect output quality".
- The older HF card says Pro reaches 10.8 FPS on an RTX 4090.
- **So Pro is published as real-time only on an RTX 5090-class GPU with lossy acceleration.** Compatibility and speed on other GPUs are unknown.

**Issue reports (not official specifications)**
- [#63](https://github.com/Soul-AILab/SoulX-FlashHead/issues/63) "garbled output on H100": open since 2026-05-15. The configuration is only in screenshots (unreadable to us; variant and settings undocumented). No maintainer reply and no fix referenced. **The H100 risk is unresolved, not confirmed.**
- [#83](https://github.com/Soul-AILab/SoulX-FlashHead/issues/83): A/V drift of 1–2 s when running 3 streams on one RTX 5090 (~6 GB each, variant unstated). Open, no reply.
- [#18](https://github.com/Soul-AILab/SoulX-FlashHead/issues/18): Lite on an RTX 4090, end to end with face crop and super-resolution, produced 52 s of video in 62 s. A collaborator replied that the first chunk includes `torch.compile` warm-up and that the README environment reproduces the paper. A later collaborator comment noted an unexpected step-time anomaly. There is no fix.

**Motion coverage:** head and face only. The model "struggles to synthesize large-amplitude body movements or intricate hand gestures" (paper §5). Blink and listening states are not documented.

**Interruption:** no API. It must be built in the serving layer: drop queued chunks, reset the audio deque and motion latents, and transition to an idle state.

### 3.2 Ditto (Ant Group) — re-verified in Prompt 03
- **Sources:**
  - Repo: [GitHub](https://github.com/antgroup/ditto-talkinghead), with its [LICENSE](https://github.com/antgroup/ditto-talkinghead/blob/main/LICENSE)
  - Weights: [HF digital-avatar/ditto-talkinghead](https://huggingface.co/digital-avatar/ditto-talkinghead)
  - Paper: [arXiv 2411.19509 v3](https://arxiv.org/html/2411.19509v3)
  - [Project page](https://digital-avatar.github.io/ai/Ditto/)
- **Version examined:** README news up to 2025-11-12. The repo shows 10 commits, and there is no tagged release.

**Weight distribution terms**
- The repo is Apache-2.0. The HF card has no licence metadata ("empty or missing yaml metadata") and only repeats "This repository is released under the Apache-2.0 license".
- Neither source states a licence for the checkpoint files. [Issue #97](https://github.com/antgroup/ditto-talkinghead/issues/97) (landmark203 and HuBERT weights for commercial use) and [#98](https://github.com/antgroup/ditto-talkinghead/issues/98) (landmark203 provenance) are open with **no maintainer reply**.

**Helper models actually required**
- Source: `core/atomic_components/source2info.py` builds all of these unconditionally: InsightFaceDet, Landmark106, Landmark203, Landmark478, AppearanceExtractor and MotionExtractor.

| Helper | Required? | Documented terms |
|---|---|---|
| `insightface_det` (face detector) | **Yes.** Used on the first frame or image | The [InsightFace README](https://github.com/deepinsight/insightface) says its models are "available for non-commercial research purposes only". [LivePortrait's LICENSE](https://github.com/KwaiVGI/LivePortrait/blob/main/LICENSE), which Ditto builds on, says commercial users "should remove and replace InsightFace's detection models". The exact upstream file is not identified by Ditto |
| `landmark106` | **Yes.** Used on the first frame or image | Not documented; probably InsightFace-derived (unverified) |
| `landmark203` | **Yes.** Used on every registered frame | Provenance not documented (#98) |
| BlazeFace + FaceMesh (MediaPipe) | **Yes.** Eye information, default path | MediaPipe code is Apache-2.0; the model-file terms were not checked |
| HuBERT (`hubert.onnx` / streaming) | **Yes.** All audio features | Checkpoint terms not documented. fairseq code is MIT, which does not cover the checkpoint |
| LivePortrait-derived extractor, warp and decoder networks | **Yes** | Ditto states no weight licence. LivePortrait code is MIT; its weight terms were not checked |

**Licence status**
- **Documented restriction:** the required face detector is InsightFace-licensed (non-commercial research only), per InsightFace and LivePortrait.
- **Missing:** the licences of the checkpoints, landmark203 and HuBERT.
- **Internal evaluation:** **not clearly supported.** "Non-commercial research purposes only" does not clearly cover evaluation by a company for a commercial product.
- **Production adoption:** **blocked.** The detector would have to be replaced with a commercially licensed one (an engineering change, untested), and written terms obtained for the remaining weights.

**What the published first-frame delay (385 ms) covers**
- The paper uses "First-Frame Delay (FFD)" alongside RTF ("RTF<1 and an FFD as low as possible are the basic requirements"), but **does not define what FFD includes**: audio buffering, source registration, encoding or network.
- The figures come from Table 6 (head, online: RTF 0.895, FFD 385 ms; full body: 0.914 / 392 ms). The hardware is listed as "12-core Xeon 8369B … 1 NVIDIA A100 GPU".
- The online code buffers before generating (`# wait at least valid_clip_len new item`), so first output depends on audio arrival. The 385 ms therefore **cannot be compared with our T1** until it is measured.
- [Issue #93](https://github.com/antgroup/ditto-talkinghead/issues/93): `inference.py` still imports the offline SDK, so the online config produces only ~5 frames. The fix PR #94 is open and unmerged.

### 3.3 Live Avatar (Alibaba Quark) — quality probe
- **Sources:**
  - Repo: [GitHub](https://github.com/Alibaba-Quark/LiveAvatar), with its [LICENSE](https://github.com/Alibaba-Quark/LiveAvatar/blob/main/LICENSE)
  - Weights: [HF Quark-Vision/Live-Avatar](https://huggingface.co/Quark-Vision/Live-Avatar) and the base model [Wan-AI/Wan2.2-S2V-14B](https://huggingface.co/Wan-AI/Wan2.2-S2V-14B)
  - Paper: [arXiv 2512.04677 v6](https://arxiv.org/abs/2512.04677)
  - [Project page](https://liveavatar.github.io/) and [YouTube teaser](https://www.youtube.com/watch?v=srbsGlLNpAc)
- **Version examined:** README news up to 2026-06-18 (v1.1 with FP8). The repo shows 38 commits. Paper revised 2026-07-31.
- **Licences:**
  - Code: Apache-2.0.
  - LoRA weights: HF tag apache-2.0. Base Wan2.2-S2V: apache-2.0, with a use-conduct clause.
  - The README says "the **majority** of this project" is Apache-2.0 and calls it a "**research preview**".
  - **Unresolved:** issue report [#61](https://github.com/Alibaba-Quark/LiveAvatar/issues/61) asks for exactly this commercial clarification. The dependency licences in requirements.txt were not read.
- **Published speed:**
  - 45 FPS with TTFF 1.21 s on **5 GPUs**, listed as H800 on GitHub and the project page but H100 in the paper HTML. It uses FP8, 4-step sampling and timestep-forcing pipeline parallelism (**one stream spread across 5 GPUs**; the 5th GPU decodes the VAE).
  - The older HF card says 20 FPS.
  - Single GPU (80 GB): the paper gives **3.66 FPS (Table 3) or "5 FPS" (§4.4)**, which is not real-time. FP8 allows 48 GB GPUs.
  - The paper defines "real-time" as throughput above playback speed, **"not end-to-end conversational latency"**, and states the end-to-end latency is **≈3 s**.
  - Output is 720×400. A block is 3 latents.
- **Issue-report caveats:**
  - ~6 FPS on 5× H100 (#35).
  - ~4 s first-frame delay on every TTS send, not only at cold start (#36).
  - Reply time too long (#57).
- **Relevance:** the strongest published full-motion quality and long-horizon identity work among the open candidates. Its own published numbers already exceed our 1.0 s latency target, and its real-time config needs 5 × 80 GB-class GPUs. **It is a quality probe, not a first realtime candidate.** It explains why "five GPUs" appears in discussions of realtime avatars; we do not assume that requirement.

### 3.4 SoulX-FlashTalk (Soul AI Lab) — quality probe
- **Sources:**
  - Repo: [GitHub](https://github.com/Soul-AILab/SoulX-FlashTalk), with its [LICENSE](https://github.com/Soul-AILab/SoulX-FlashTalk/blob/main/LICENSE)
  - Weights: [HF Soul-AILab/SoulX-FlashTalk-14B](https://huggingface.co/Soul-AILab/SoulX-FlashTalk-14B)
  - Paper: [arXiv 2512.23379](https://arxiv.org/abs/2512.23379) (earlier titled SoulX-LiveTalk)
  - [Project page](https://soul-ailab.github.io/soulx-flashtalk/)
- **Version examined:** weights released 2026-01-08. The repo shows 31 commits.
- **Licences:**
  - Code: Apache-2.0. Weights: HF tag apache-2.0.
  - The HF card shows "19B params" against the "14B" name; this is unexplained.
  - The base models (Wan2.1-I2V-14B, InfiniteTalk) and chinese-wav2vec2-base have licences not checked on these pages.
- **Published speed:**
  - 32 FPS throughput and 0.87 s startup on **8× H800**. The README says real-time "can only be supported on 8xH800 or higher".
  - Single GPU needs more than 64 GB (40 GB with CPU offload). Issue report #34: out of memory at 45 GB.
  - Chunks are 33 frames (28 new + 5 motion frames), with 4-step denoising.
  - 4-GPU and consumer-GPU versions are "coming soon".
- **Motion:** full-body motion is claimed. Blink and listening behaviour are not documented. Issue report #36 concerns blinking.
- **Relevance:** a quality probe only. 8 high-end GPUs per stream are out of proportion to our budget.

### 3.5 MuseTalk 1.5 (Tencent Music Lyra Lab) — reference baseline
- **Sources:**
  - Repo: [GitHub](https://github.com/TMElyralab/MuseTalk), with its [LICENSE](https://github.com/TMElyralab/MuseTalk/blob/main/LICENSE) and [NOTICE](https://github.com/TMElyralab/MuseTalk/blob/main/NOTICE)
  - Weights: [HF TMElyralab/MuseTalk](https://huggingface.co/TMElyralab/MuseTalk)
  - Paper: [arXiv 2410.10122](https://arxiv.org/abs/2410.10122)
  - [Demo Space](https://huggingface.co/spaces/TMElyralab/MuseTalk)
- **Licences:**
  - Code: MIT. Weights: MIT per the HF tag and NOTICE.
  - The README adds that the weights are trained on HDTF plus private data, and to "communicate with the HDTF owner about commercialization".
  - Issue reports #428 and #431–#433 dispute commercial use of the weights.
- **Published speed:** "30fps+ on an NVIDIA Tesla V100" at a 256×256 face region. Precision is not documented. Ditto's paper reports MuseTalk at RTF 2.248, which conflicts.
- **Limitations (official):**
  - The 256×256 face region.
  - Moustache, lip shape and lip colour are not well preserved.
  - "Jitter … as the current pipeline adopts single-frame generation."
- **Motion:** lips only. Head motion and blinks come from a looping source video.
- **Relevance:** a pragmatic low-cost realtime baseline, used for example in community "digital human" stacks. It is **unlikely to meet the hyperrealism rubric** and it is not a true streaming API. Use it only as a comparison point if needed.

## 4. Screened out (not on shortlist)
| Project | Reason |
|---|---|
| **AURA** (Kyutai) — [repo](https://github.com/kyutai-labs/aura), [paper](https://arxiv.org/abs/2611.26540) | Technically very relevant: true streaming at 576p, 20.7 FPS on 1× H100 (1.3B), chunks of ~0.64 s with no multi-second lookahead. **But** the code is under the Snap Inc. Non-Commercial License, the [1.3B weights](https://huggingface.co/kyutai/AURA-1.3B) are CC BY-NC 4.0 and the [5B weights](https://huggingface.co/kyutai/AURA-5B) are Snap non-commercial. It is excluded for a commercial product, though it is useful as a design reference. |
| **AVTR-1** (Avaturn Live / Goodsize) — [repo](https://github.com/avaturn-live/avtr-1), [paper](https://arxiv.org/abs/2609.22913) | The closest published fit to live conversation: 25 FPS on one GPU, 5-frame (200 ms) chunks, listening conditioned on the user's audio, and a TTFF of 42 ms on an L40S (paper). **But** the renderer and streamer code are under **PolyForm Noncommercial 1.0.0**. The [weights](https://huggingface.co/avaturn-live/avtr-1) are gated under an "AVTR-1 Community License" (commercial use under $10M revenue), and the InsightFace components are non-commercial. It needs legal review before even an evaluation by a commercial entity. |
| **AvatarForcing** (Kling / ZJU) — [repo](https://github.com/KlingAIResearch/AvatarForcing), [paper](https://arxiv.org/abs/2603.14331) | Code is Apache-2.0 and the [weights](https://huggingface.co/lycui/AvatarForcing) are downloadable, but **no weight licence is stated** and the GPU behind the "34 ms/frame" claim is not documented. Watch list. |
| **OmniMate** — [paper](https://arxiv.org/abs/2607.23023) | No code or weights released. |
| **Omni-LiveAvatar** (HKUST) — [repo](https://github.com/Aoko955/Omni-LiveAvatar) | README: "Code and checkpoints are not released yet." |
| **StreamAvatar** (CVPR 2026) | The paper could not be fetched (HTTP 403). Release status is unverified. |

## 5. Conditional recommendation (revised in Prompt 03)

**Primary: SoulX-FlashHead Pro.** This is the only shortlisted candidate whose documented terms support a bounded internal evaluation.
- **Why it is relevant:**
  - It streams in chunks, takes a single image as input and runs on a single GPU.
  - The component licences are stated on the official model card, and a maintainer restated them in issue #86.
- **Role:** a realtime candidate *and* a quality probe. Pro is the higher-fidelity variant.
- **Tradeoffs:**
  - Per-step audio is 1.12 s, so first output waits for 1.12 s of TTS audio plus a 4-step generation. This makes T1 ≤ 1.0 s doubtful unless a shorter window works, which is untested.
  - It animates head and face only, and documents no listening state.
  - Real-time is published only with lossy FP8 acceleration on an RTX 5090.
  - Issue reports describe A/V drift and lower-than-claimed FPS.
- **Hardware:** **unconfirmed.** The only published real-time configuration is a single RTX 5090 with `FLASHHEAD_LOSSY_ACCEL=1` (or two RTX 5090s). On an RTX 4090 the published figure is 10.8 FPS, which is not real-time. H100 behaviour is an open, unanswered issue report (#63). Whether the RunPod GPU can sustain ≥25 FPS is unknown.
- **Licence gate before production:**
  - Evaluation needs no further sign-off under the project rules; the documented terms support it.
  - Production use stays uncleared until these ambiguities are resolved and the user decides how clearance is given:
  - Resolve the `license: other` metadata versus the card's Apache-2.0 text, the missing licence file next to the weights, and the undisclosed training-data rights.

**Fallback: none currently suitable.**
- **FlashHead Lite** is blocked. It requires the LTX-Video 0.9 VAE, which is licensed for academic/research use only, excluding commercialization.
- **Ditto** is blocked for production. Its required InsightFace detector is non-commercial-only, and its checkpoint, landmark203 and HuBERT terms are undocumented. Even internal evaluation is not clearly supported by those terms.
- Live Avatar and SoulX-FlashTalk remain multi-GPU quality references (5–8 high-end GPUs per stream). They are not fallbacks.

No alternative is invented here.

**What the evidence does not support:**
- No candidate has published evidence of ≤1.0 s end-of-speech-to-response, ≥25 FPS delivered, and HeyGen-comparable realism together.
- No candidate documents interruption.

**Decisions that depend on the actual RunPod GPU**
- Whether Pro is real-time at all.
- Whether the lossy FP8 path is available: it needs FP8-capable hardware, and the quality impact must be reviewed.
- Hopper compatibility (#63).
- Concurrent sessions per GPU.

**Demos to review (author-selected, not evidence of our results)**
1. FlashHead [project page](https://soul-ailab.github.io/soulx-flashhead). Compare the Pro and Lite videos.
2. FlashHead [streaming Space](https://huggingface.co/spaces/Soul-AILab/SoulX-FlashHead). Note that issue #74 reports it is sometimes broken.
3. Live Avatar [project page](https://liveavatar.github.io/) and SoulX-FlashTalk [project page](https://soul-ailab.github.io/soulx-flashtalk/), as quality references.

## 6. Remaining evidence gaps
1. **FlashHead Pro:**
   - Licence: the inconsistencies listed in §3.1 (the `license: other` metadata versus the card's Apache-2.0 text, no licence file next to the weights, undisclosed training-data rights). Production clearance is not yet defined.
   - Speed on the actual RunPod GPU.
   - Measured first-frame latency including chunk wait.
   - Whether `frame_num` can be reduced.
   - A/V sync (#83).
   - H100 output (#63).
2. **Ditto:**
   - Written terms for the checkpoints, landmark203 and HuBERT.
   - A commercially licensed replacement for the InsightFace detector.
   - The definition of FFD.
3. **Everyone:**
   - Listening-state quality.
   - Hindi and Hinglish behaviour.
   - Interruption, which we must build ourselves.

## 7. Corrections made in Prompt 03
| Earlier statement (Prompt 02) | Correction |
|---|---|
| Lite's LTX VAE is "OpenRAIL-M"; I implied commercial use is possible with use restrictions | Lightricks' actual LTX 0.9 licence is RAIL-M limited to "academic or research purposes only", **excluding commercialization**. Lite is blocked |
| Both Lite and Pro have an open licence question | Pro does not load the LTX VAE. Its required components are documented as Apache-2.0. Remaining Pro issues are inconsistencies, not restrictions |
| FlashHead uses "~1.3 s audio units" that may be a required buffer | 1.32 s is the 33-frame denoising window. New audio per step is 0.96 s (Lite) / 1.12 s (Pro), with no lookahead beyond the current chunk, but a full chunk must arrive before generation |
| Pro real-time ambiguous (4090 vs 5090) | Real-time is published only on an RTX 5090 with lossy FP8 acceleration (30.6 FPS), or 20.2 FPS without it. A 4090 gets 10.8 FPS |
| H100 "garbled output" listed as a caveat | The configuration is undocumented (screenshots only), there is no maintainer reply and no fix. It remains an unresolved risk |
| Ditto fallback, gated only on licence clarification; "385 ms first-frame" presented as a usable figure | Ditto requires an InsightFace detector licensed non-commercial only. Production is blocked and internal evaluation is not clearly supported. FFD is undefined in the paper, and the online code waits for audio, so 385 ms is not comparable with T1 |
