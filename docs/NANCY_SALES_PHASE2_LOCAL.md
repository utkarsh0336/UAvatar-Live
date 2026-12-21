# Nancy Sales: local Phase 2 rehearsal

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
