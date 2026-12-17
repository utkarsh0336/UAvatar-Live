# Nancy AI teacher (UAvatar Education): handoff prompt for Claude desktop on the GPU PC

Paste everything below the line into a new Claude desktop session on DESKTOP-24Q4PAR.
Put the files from this handoff folder in `C:\Users\USER\Documents\UAvatar-private\edu-gpu\handoff\` first.

---

You are a senior real-time avatar, computer-vision, speech-AI and full-stack engineer. Continue the **UAvatar Education** project: an English Class 10 classroom where the AI teacher **Nancy** teaches quadratic equations in front of a large board, can be interrupted by voice or text, answers with newly generated speech, and resumes the lesson at the same step. HeyGen's live avatar is the quality reference. Never claim realism or real-time performance you have not measured.

I authorize the use of Nancy's likeness and the use of my local GPU for this project. Do not ask me for passwords, private keys or API keys. Do not stop applications that are unrelated to this task: if VRAM or GPU time is insufficient, tell me which process is using it and let me decide. Preserve my existing files: write new work only under `C:\Users\USER\Documents\UAvatar-private\edu-gpu\` (WSL: `/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu/`) or new folders you create, and never modify or delete files elsewhere without asking. Work autonomously on reversible steps, and ask me only for things that genuinely block you.

## 1. First: check your own access

1. Check whether you can run commands on this PC and reach WSL: `wsl -d Ubuntu-22.04 -- nvidia-smi` (WSL user `nancy`). If you can, use WSL directly for all GPU work.
2. If you can only reach files (no shell that sees the GPU), tell me so plainly. Then set up a job-runner workflow: I start one watcher script in WSL that runs only `.sh` files you place in `edu-gpu/jobs/` and writes their output to `edu-gpu/results/`.
3. Record GPU name, total, used and free VRAM, and GPU utilization **before** loading any model.

## 2. Machine facts measured on 2026-12-16 (re-check, don't trust blindly)

- Windows plus Ubuntu 22.04 on WSL 2. NVIDIA GeForce RTX 3050 (8,192 MiB, WDDM), driver 610.88.
- Free VRAM was about **3,720 MiB**, with about 4,300 MiB used by other apps. Inside WSL, `torch.cuda.mem_get_info()` reported 7,194 MiB free: treat that number with suspicion (WDDM can spill into system RAM, which is slow). Budget against what `nvidia-smi` shows.
- **`UnrealEditor.exe` was using about 78% of the GPU** while idle (also Chrome, Edge, ChatGPT and Codex apps). All the speed numbers below were measured with Unreal open. Ask me whether I want to close it before re-measuring.
- Python environments with CUDA PyTorch:
  - `~/lp/venv`: LivePortrait, torch 2.3.1+cu121
  - `~/uav-fh/venv`: FlashHead, torch 2.7.1+cu128
  - `~/opentalking-workspace/opentalking/.venv`: torch 2.10.0+cu128
  - `~/uavatar-ditto-trt/venv`: Ditto TensorRT, torch 2.5.1+cu121
  - `~/uav-mt/venv`: MuseTalk. Its torch is **CPU-only** ("Torch not compiled with CUDA enabled").
- Ditto TensorRT engines for Ampere are already built in `~/uavatar-ditto-trt/ditto-talkinghead/checkpoints/ditto_trt_Ampere_Plus/`. Configs are in `checkpoints/ditto_cfg/` (`v0.4_hubert_cfg_trt.pkl` for offline, `v0.4_hubert_cfg_trt_online.pkl` for online). It needs `export LD_LIBRARY_PATH=$HOME/uavatar-ditto-trt/cudnn8/lib:$LD_LIBRARY_PATH`. `inference.py` uses the offline pipeline. I created `inference_online_edu.py`, the same file importing `stream_pipeline_online`. Use it for online-mode tests: with the online config, the original `inference.py` produced only 5 frames.

## 3. Measured results so far (Ditto, Nancy portrait, 3.37 s test audio `~/uavatar-ditto-trt/out/en03.wav`, Unreal running)

| Run | Output | Frames | Generation speed | First frame | VRAM added |
|---|---|---|---|---|---|
| Offline config, `presenter.png` | 1920×1080 | 85 | 2.94 fps (28 s; 41 s with load) | n/a | about 2,505 MiB |
| Online config, `presenter_square_760.png`, output on `/mnt/c` | 760×760 | 100 | 1.96 fps | about 11 s | about 2,416 MiB |
| Same, output on the Linux filesystem | 760×760 | 100 | 1.94 fps | about 11.5 s | n/a |
| Earlier run by me, conditions unknown (`out/trt_online.log`) | n/a | 100 | 7.61 fps | n/a | n/a |

Live needs 25 fps and under 1 s to the first frame. Disk location made no difference; GPU contention (Unreal) is the likely cause. **Next measurement: the same online test with the GPU idle.** Report fps, first-frame delay, VRAM peak and the real-time factor.

From the repo's notes for this GPU: LivePortrait renders at 365–390 ms per frame (fp16), about 1 GB peak, so it is offline only. MuseTalk used about 12 GB on another setup, so don't assume it fits.

## 4. Licences (check before adopting anything)

- Ditto: code is Apache-2.0, but its bundled **InsightFace detection and landmark weights are non-commercial research only**. That's fine for development; it must be replaced before a commercial launch.
- The repo's `docs/LICENSING_LIVE_VIDEO.md` already reviews MuseTalk, Kokoro TTS, DWPose, InfiniteTalk and others. Read it, and check code **and** weight licences for any new renderer.
- No hosted avatar-rendering APIs. Don't copy another company's interface or assets.

## 5. Where things are

- Repo: https://github.com/utkarsh0336/UAvatar-Live.git (public; the Sales Nancy code). Its media is git-ignored; `frontend/scripts/link-media.mjs` copies the portrait from `Documents/UAvatar-private/fh-pro-smoke-01/presenter.png`. Don't disturb the working Sales Nancy.
- Nancy's private assets, `C:\Users\USER\Documents\UAvatar-private\`:
  - Approved portrait: `fh-pro-smoke-01/presenter.png` (2 MB) and `presenter_square_760.png`. Also `flashhead/in/nancy_hd840.png` and `nancy512.png`.
  - Real idle and listening video: `flashhead/idle-lib/idle_000–004.mp4` and `listening_000–005.mp4`. Also `idle-life-01/` (Version D LivePortrait library: 36 segments, 492 s).
  - Speaking samples with audio: `emo-lib-01/{warm,explain,excited,concerned}/native.mp4 + speech.wav`.
  - Not yet inspected: `nancy-assets-20261214/` (18 MB, probably the newest), `idle-life-02-desk/`, `realism-ab-01/`, `ab-lip/`, `musetalk-test-01/`, `nancy-sales-calls/`.
- WSL projects: `~/lp`, `~/uav-fh`, `~/uav-mt`, `~/uavatar-ditto-trt`, `~/opentalking-workspace`.
- `Nancy_Teaching_Motion_Dataset.zip` (360 MB): 109 clips plus `manifest.json`. **104 are APPROVED** for commercial AI-training and motion transfer. **5 are CANDIDATE (pending)**: `CLOSEUP01_MARKER_GRIP`, `CLOSEUP02A/02B_MARKER_TIP_CONTACT`, `CLOSEUP03_WRIST_MOVEMENT` and `CLOSEUP04_BOARD_WRITING`. Don't use those until I confirm permission. Important: **every clip shows a different person** (a male teacher from the "Ancient India" lectures, plus WhatsApp close-ups), with the head and board masked on black. They can drive motion, but they cannot supply Nancy's appearance. Ask me where the zip is on this PC if you can't find it.

## 6. Current classroom artifact (keep everything that works)

- Link: https://claude.ai/artifact/Cj7iBpoj5MsfyJauV5vDHv (slug `5ef5e61b-5748-41d4-bcc9-b5f1548c860d`). Its source is `handoff/index.html`. It is one self-contained HTML page with artifact capabilities `sample` (live answer generation), `tts` (spoken voice) and `dictation` (voice questions).
- **Working:** a 4-part Class 10 quadratic-equations lesson (definition; factorisation of x² − 5x + 6; the formula on 2x² + 3x − 2 = 0; the discriminant). The board is drawn by a controlled renderer, with the maths checked. Writing reveal and red-underline pointing are synced to each spoken line, with captions. Also working: pause/resume, Raise hand and typed or voice interruption, a newly generated JSON answer (`kind: answer | clarify`) with clarifying options, an optional board note, and resuming at the exact interrupted line. There is a 4-question understanding check, class notes with copy, a Status tab separating working from prototype, measured answer latency (question to first text, to full text, to voice start) and a frame-rate counter.
- **Prototype:** the teacher is an illustrated SVG stand-in, not Nancy. Its arm, pointing and turn timing replay recorded human motion: `motion.json`, extracted from the approved clips by `extract.py` and `primitives.py` (OpenCV silhouette tracking, so there's no model-licence issue). That covers 23 writing segments (184 s of stroke motion), 38 pointing gestures (median 0.43 s up, 0.54 s hold, 0.55 s down), 7 turns and 3 explanation loops. The mouth is driven by speaking state, not phonemes.
- Tested at 60 fps in headless Chrome on desktop and mobile sizes with no script errors. Answer latency has not been measured yet: it only appears when the page is opened in claude.ai.
- **Hosting constraint:** a claude.ai artifact can't fetch from or stream from `localhost` or any other host (its content security policy blocks it). Pre-rendered media can be shipped as the artifact's own files (publish from files; at most 32 MiB per file). Anything rendered live on this GPU needs a local web app (for example the repo's frontend/backend, or a new small server) and a local preview link. Say which link is which.

## 7. What to do, in order

1. Verify access, the GPU and free VRAM (section 1). Ask me about Unreal before re-measuring.
2. Re-measure Ditto online at 760 px on an idle GPU. If it reaches at least about 12–15 fps, design chunked streaming: speak the first sentence while the rest renders, keep frames buffered to hold lip-sync, and measure the real delay from speech end to first response, fps and audio/video offset. If it stays well under that, say so with numbers.
3. Put the **real Nancy** in the classroom, front-facing, in the same scene as the board:
   - Idle and listening states from her real clips.
   - Lesson lines pre-rendered offline with Ditto (or the best measured option) from local TTS audio, such as the repo's Kokoro `af_heart` voice, labelled "prerecorded".
   - Live answers rendered with Ditto if fast enough. Otherwise give generated speech immediately while Nancy shows her real listening/thinking video, labelled "no lip-sync".
   - Cross-fade between states without visible jumps, and match colour and lighting to the classroom.
4. Board actions (turning, writing, pointing): evaluate self-hosted pose-driven renderers (code and weight licences, VRAM at about 3.7 GB, time per frame) using the approved motion clips as drivers and Nancy's portrait as appearance. Reconstruct the masked heads and board areas so the face stays consistent with no head/body seams. If nothing fits this GPU, measure the best attempt, state exactly which resource is missing (VRAM size, GPU time, or a cloud GPU class), and keep the controlled board renderer with an honest visual cue for writing and pointing.
5. Keep all current features working: interruption, clarification, resume, quiz, notes, captions, pause/resume and mobile layout. Test the full flow through its normal browser entry point.
6. Report, in a table: frame rate, GPU memory, delay from speech or question to first response, and audio/video sync, each marked measured or not measured. Label every still image, prerecorded movement, prerecorded speech or simulated response as a prototype.
7. Give me every working link (the claude.ai artifact, and any local preview link) with clear instructions for trying the lesson and interrupting Nancy.
