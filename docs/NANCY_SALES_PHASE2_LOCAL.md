# Nancy Sales: local Phase 2 rehearsal

Historical setup notes. The current implementation and acceptance results are in [NANCY_PHASE2_LOCAL_ACCEPTANCE.md](NANCY_PHASE2_LOCAL_ACCEPTANCE.md). Use tests.smoke_phase2_grounded for the current voice check.

This is a small, deterministic UCXO call slice on the actual Conversation path. It is not a language model, fine-tuning, an imported dataset, a public launch, or a live video result. The one public-source overview is marked `owner_review_pending`; an owner must sign off before external use. The source ID is output on the final caption event and visible in the text rehearsal. It is not read aloud or added to the browser design in this patch.

## Replay without a mic or model weights

From the repository root, change to `backend` and use the project's Python environment:

```powershell
python -m tests.test_sales_pilot_local
python -m tests.test_sales_pilot_local --demo
python -m tests.test_sales_pilot_local --interactive
python -m tests.test_sales
python -m tests.sales_eval
```

These commands use bundled Silero VAD dependencies (faster-whisper and onnxruntime), but fake STT/TTS in the text path. No paid eval flags.

## CPU voice in the unchanged local call screen

Use these overrides in the terminal where you start the backend; the existing local speech paths and Nancy voice settings stay in effect. Do not use a hosted environment file. The provider checks loopback, CPU and disabled live/video settings before any speech or renderer initialization. It requires local model files and doesn't download them at startup.

```powershell
$env:SALES_NANCY="1"
$env:DEPLOY_MODE="local"
$env:BACKEND_HOST="127.0.0.1"
$env:WHISPER_DEVICE="cpu"
$env:LIVE_GPU="none"
$env:LIVE_AVATAR="none"
$env:LIVE_SPEECH_PORT="0"
$env:VIDEO_RENDERER="none"
python -m uav_backend.server --llm sales-pilot-local
```

Run the existing frontend's `npm run dev` from `frontend`, open `http://127.0.0.1:5173/`, and choose Nancy + voice. No image is required for the voice check; a placeholder is expected if private media isn't set up. The provider is explicitly a sales rehearsal, not a general chatbot. Start a new terminal to drop session-specific overrides. No change to default app behavior if Sales and this local provider are not enabled.

If the speech assets are not installed, use the project's existing known-good speech setup or obtain the [Whisper base.en model](https://huggingface.co/Systran/faster-whisper-base.en) and [Kokoro v1.0 files](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) separately. Do not publish these files or private media in the repo. The synthetic loopback can be reproduced with:

```powershell
python -m tests.fixture_sales_voice --whisper <whisper-folder> --kokoro <kokoro-v1.0.onnx> --voices <voices-v1.0.bin>
```

Add `--no-prewarm` for the uncached comparison. In the server, `SALES_PILOT_PREWARM=0` disables prewarming. The cache contains only the bounded, built-in first chunks and is scoped to the loaded voice. It never caches buyer audio, buyer transcripts or arbitrary generated replies. No claim that the fixed-answer gain extends to arbitrary replies.

## Next verified gate

1. With real speakers and the buyer silent, Nancy must not hear herself as a buyer turn. Then interrupt a reply and say “No meeting, thanks.” Nancy should stop and not pitch again. Repeat with headphones and test a mid-sentence pause. Synthetic mic input and simulated playout are not physical mic or browser evidence.
2. Verify the local browser's avatar/module round-trip. In the pinned baseline the socket hello does not forward module or avatar selection. Next test: Nancy + Sales and one clearly labelled second fixture identity + Sales should have the same knowledge revision, separate identity/voice IDs, and separate per-call state. Do not advertise a second real voice until assets are cleared and playback is tested.
3. Owner-review the statement behind `UCXO-OVERVIEW-01`, then expand facts by allowlist. Do not import raw recordings, reference clips, the full CSV or held-out tests into this runtime. No video, load-capacity, deployment or commercial rights claim.

## Windows: caller name and Free Plan Groq
- Rehearsal: from the repository root, run `powershell -File backend/start-nancy-sales.ps1 -Rehearsal`. This does not call Groq.
- Dynamic mode: verify the exact GroqCloud organization is on Free Plan, set its key only in the git-ignored `backend/.env.sales-local`, and set `GROQ_FREE_PLAN_CONFIRMED=1`. This flag records your confirmation; it cannot verify billing. From the repo root run `powershell -File backend/start-nancy-sales.ps1` after stopping any existing local backend safely. Leave GPU and video off.
- Use the same local Chrome page, refresh and start a fresh voice call. Enter a name, hear Nancy greet you, then ask “What is my name?” and “What does UCXO do?”.
- Name greeting and recall do not need a Groq key. Other dynamic replies need the verified free account and working key. The warm CPU baseline has not met a typical one-second target in the first laptop sample; measure STT and TTS separately before tuning.
## Repeat the confirmed Free Plan voice smoke
With the local Groq voice server already running, use `python -m tests.smoke_groq_sales_local` from backend. It only uses synthetic English, a fictional name, and simulated playback over the same localhost WebSocket as the call UI. It reports model, STT, first token, TTS, and playout timing. It checks that name recall does not call Groq.
For a real local call, transcripts and recent conversational context go to Groq; raw mic audio is transcribed on this machine. Do not test with confidential buyer data. Do not add a paid fallback.
## Avatar preparation without GPU
Use the already-pinned smoke plan in [FIRST_GPU_RUN.md](FIRST_GPU_RUN.md). The offline harness was run on Windows (55 passed). Before a paid run, record the chosen authorized portrait, fixture audio, pinned model revision, intended format, quality checks and per-run budget in one manifest. Only then seek separate approval for one bounded fixed-audio smoke run. Review likeness stability, lip-sync and awkward motion before any live integration or load test. The current portrait+audio renderer does not validate Sales hand/torso gestures; do not include all Sales ZIP data in this first render.
## Acceptance against the 30-day roadmap (21 December)
- Phase 1 (Days 1-7): collection/packaging is done. Confirm the facts and the permission of each item selected for pilot use; reference-only clips must stay out of training.
- Phase 2 (Days 8-12): local English voice, captions and curated facts work in the existing desktop call flow. The product facts are currently a narrow prompt allowlist, not complete source-backed lookup. Finish reviewed lookup, desktop and phone call rehearsal, pauses and interruption, and freeze the consented portrait, short WAV and video acceptance thresholds before opening Phase 3. First test with headphones, then speakers. Record timing from speech end, interruption stop and any acoustic echo; note the device.
- Phase 3 (Days 13-23): only after separate approval, run one short fixed-audio Nancy render; check likeness and lip sync. Connect it to the call only if the clip passes. Hands and torso need a separate proven path. No GPU was started or topped up during Phase 2.
- Phase 4 (Days 24-30): rehearse the full UCXO Sales scenario on desktop and mobile, verify picture and call quality, then use timed invite-only slots if approved. Targets: typical first reply within 1 second, interruption stop within 250 ms, at least 25 fps when video is on. None of these are a release guarantee.
## One-second standalone UCXO FAQ test
Start a new Nancy voice call and first ask exactly "What does UCXO do?" or "How do approvals work in UCXO?". These standalone questions can use a real source-linked local answer, with speech prepared in Nancy's current voice. Any later, compound or open-ended question remains on Groq. A short FAQ is not a general one-second latency claim. Smoke test: from backend, run `python -m tests.smoke_groq_quick_facts` against the idle local Groq profile. Use the launcher's `-NoPrewarm` switch to disable this FAQ optimization and compare against ordinary generated replies.
