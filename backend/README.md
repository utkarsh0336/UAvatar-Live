# UAvatar-Live voice-preview backend

**Voice preview, not the live avatar.** Nancy's portrait stays still and the voice is a stock
Kokoro voice (`af_heart`), not Nancy's own. This does not count as the live-avatar milestone.

Pipeline for one call (localhost only, one call at a time):

```
browser mic → AudioWorklet (16 kHz PCM16) → WebSocket /ws
  → Silero VAD v6 (bundled with faster-whisper) → faster-whisper base.en (CPU int8)
  → LLM, streaming (Groq, or the offline fixture) → sentence chunker
  → Kokoro ONNX TTS (CPU) → WebSocket (24 kHz PCM16, tagged with turn_id) → Web Audio playback
```

When the caller talks over Nancy for about 200 ms or more, the backend cancels the turn. It closes
the Groq stream, stops speech synthesis and sends `interrupt`. The browser then stops every
scheduled audio source and drops any later audio that carries that `turn_id`. The interruption
becomes the next user turn.

## Setup

1. Make a copy of `.env.example` named `backend/.env` and set `GROQ_API_KEY`. The file is git-ignored.
2. The key is read only by this backend. It is sent only in the `Authorization` header to
   `https://api.groq.com/openai/v1/chat/completions`. It is never logged or returned by `/api/health`,
   and never reaches the browser.
3. The model is `GROQ_MODEL`. The default is `openai/gpt-oss-20b`, a production model on
   console.groq.com/docs/models (checked 2026-12-11). `llama-3.1-8b-instant` and
   `llama-3.3-70b-versatile` are listed as deprecated.

Models, already present locally and reused (no download needed):

| Component | Path | Size |
|---|---|---|
| STT faster-whisper `base.en` (CTranslate2) | `~/.cache/uavatar-live/models/whisper/base.en/` | 145 MB model.bin |
| STT `small.en` (optional, slower) | `~/.cache/uavatar-live/models/whisper/small.en/` | 484 MB |
| TTS Kokoro v1.0 ONNX + voices | `~/.cache/uavatar-live/models/kokoro/` | 326 MB + 28 MB |
| VAD Silero v6 | bundled in the `faster-whisper` package | 2 MB |

Python packages already installed: faster-whisper 1.2.1, ctranslate2 4.9.0, kokoro-onnx 0.6.1,
onnxruntime 1.31.1 (CPU), numpy, soundfile. The server uses only the standard library on top of these.

**GPU speech recognition is optional and not set up.** CTranslate2 sees the RTX 3050, but
`cublas64_12.dll` is missing. Running Whisper on CUDA would need the CUDA 12 cuBLAS and cuDNN 9
runtime DLLs, for example the `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` wheels, roughly 0.6–1 GB.
They were not downloaded. CPU int8 currently takes about 0.6–0.7 s per utterance.

## Run

```powershell
cd backend
python -m uav_backend.server                 # Groq (needs backend/.env)
python -m uav_backend.server --llm fixture   # offline scripted replies, no network
```

Then run `npm run dev` in `frontend/` and open http://127.0.0.1:5173/. The call room uses the voice
session by default. Add `?session=preview` to get the old simulated states.

## Language: English only (this release)

- **Speech-to-text:** `base.en`, with `language="en"` and `task="transcribe"`, so there is no translation. An initial prompt lists the product terms, and known mis-hearings of them are corrected.
- **Nancy's replies:** English only, even when the caller asks to switch language.
- **Clearly non-English or unclear input:** this is caught by the local confidence gate or by the LLM marker `[[REPEAT_IN_ENGLISH]]`. Nancy then asks the caller to repeat in English, and the caption does not show a guessed transcript.
- **Test:** `python -m tests.language_call --llm groq`.

## Tests

```powershell
cd backend
python -m tests.test_units                   # offline: SSE parsing, Groq adapter (fake HTTP), key hygiene
python -m tests.fixture_call                 # offline E2E: scripted caller, real VAD/STT/TTS, fixture LLM
python -m tests.fixture_call --llm groq      # first live test: same 3 scripted English lines via Groq
cd ../frontend
npm run verify:voice                         # browser E2E in headless Chrome (starts a fixture backend)
```

`fixture_call --llm groq` sends Groq only the system prompt, the transcripts of the three scripted
English test lines, and Nancy's earlier replies in that test conversation.

## Timing definitions (per turn, `metrics` message and server log)

| Field | Meaning |
|---|---|
| `endpoint_wait_ms` | Last voiced audio received → VAD decides the turn ended. Configured at 600 ms of silence. |
| `stt_ms` | Whisper transcription time. |
| `llm_first_token_ms` | LLM request sent → first spoken text token (`delta.content`). For Groq this includes connection setup and any reasoning tokens before the answer. |
| `first_tts_ms` | Kokoro synthesis time for the first text chunk. |
| `eos_to_first_audible_ms` | Last voiced audio received by the backend → browser starts the first reply audio. This includes the endpoint wait. It excludes the audio device's output latency, which is reported separately as `output_latency_ms`. |
| `barge_onset_to_playback_stop_ms` | Start of the caller's interrupting speech, as received by the backend → browser reports playback stopped. This includes the about 200 ms needed to confirm the interruption is speech. |

## Avatar renderer seam and emotions
- Each reply starts with an emotion tag from the LLM (`[[EMO:happy]]` etc., see `uav_backend/emotion.py`). The tag is removed before captions, TTS and history. The label appears in the turn metrics (`emotion`) and is passed to the avatar renderer.
- `uav_backend/avatar.py` is the renderer interface. The default `NullRenderer` keeps the voice call unchanged. `InfiniteTalkFeeder` cuts turn audio into InfiniteTalk clip windows for a GPU worker (not in this repo yet).
- `uav_backend/infinitetalk_plan.py` holds the pinned InfiniteTalk geometry and live-feasibility maths.
- Tests: `python -m tests.test_avatar` (offline).
