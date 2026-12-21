"""Prepare the untouched Phase 3 gate on local CPU; does not launch a renderer."""
from pathlib import Path
import hashlib
import json
import os
import wave

import numpy as np
from uav_backend.speech import KokoroTTS


TEXT = "UCXO helps teams manage approvals and records. We can start with one workflow."


def main():
    state = Path(os.environ["LOCALAPPDATA"]) / "UAvatarLivePhase2"
    portrait = state / "media/nancy-pilot-portrait.png"
    # Existing still: approval to animate or upload is a separate gate.
    expected = "d6a7040dcc51bc17a3f141cd59a41b56d660d8a3ef8a87bff511774a211fbe3f"
    assert hashlib.sha256(portrait.read_bytes()).hexdigest() == expected
    out = state / "phase3-render-preflight"
    out.mkdir(exist_ok=True)
    wav = out / "nancy-ucxo-short-16k.wav"
    if not wav.exists():
        model = Path.home() / ".cache/uavatar-live/models/kokoro"
        tts = KokoroTTS(str(model / "kokoro-v1.0.onnx"), str(model / "voices-v1.0.bin"), voice="af_heart")
        audio = tts.synthesize(TEXT)
        assert tts.sample_rate == 24000
        pcm = np.interp(np.arange(round(len(audio)*16000/tts.sample_rate))*tts.sample_rate/16000,
                        np.arange(len(audio)), audio)
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes((np.clip(pcm, -1, 1)*32767).astype("<i2").tobytes())
    with wave.open(str(wav), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        seconds = round(w.getnframes()/w.getframerate(), 3)
    assert 3 < seconds < 10
    manifest = {
        "portrait_sha256": expected, "audio_sha256": hashlib.sha256(wav.read_bytes()).hexdigest(),
        "audio_seconds": seconds, "audio_script": TEXT, "voice": "Kokoro af_heart stock voice",
        "portrait_animation_permission": "pending",
        "gpu_authorized": False, "gpu_started": False, "worker_candidate": "FlashHead Pro",
        "acceptance": {"identity": "no visible face drift", "lip_sync_ms": 100,
                       "fresh_fps_target": 25, "later_live_interruption_ms": 250},
        "cue_handoff": ["listen", "thinking pause", "speak", "stop and listen"],
        "budget_cap_usd_proposed_not_approved": 3,
        "stop_rule": "After separately approved budget and elapsed limit, release compute. Do not infer cloud access.",
    }
    (out/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
