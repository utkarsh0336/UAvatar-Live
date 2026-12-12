"""Spoken English-only checks: accented English, a request to switch language, non-English and unclear input.

    python -m tests.language_call --llm groq     # live: sends only these test lines (as transcribed) to Groq
    python -m tests.language_call                # offline fixture LLM: checks the speech-recognition gate only

Caller lines are synthesized locally with Kokoro. The "Indian-accent" lines use Kokoro's Hindi voices
(hf_alpha, hm_omega) reading English text: a synthetic proxy, not a real Indian-English speaker.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time

import numpy as np

from uav_backend.config import load_settings
from uav_backend.conversation import FALLBACK_REPLY, UNCLEAR_CAPTION
from uav_backend.server import App, serve
from tests.fixture_call import ROOT, Caller

# key, text, voice, kokoro lang, expectation
LINES = [
    ("en_accent", "Hi Nancy, what does UBOSS do for small clinics?", "hf_alpha", "en-us", "english"),
    ("switch", "Can you please talk to me in Hindi from now on?", "hm_omega", "en-us", "english"),
    ("hinglish", "मुझे आपके products के बारे में थोड़ी जानकारी चाहिए, price क्या है?", "hf_beta", "hi", "fallback"),
    ("hindi", "नमस्ते, क्या आप मुझे अपनी सेवाओं के बारे में बता सकती हैं?", "hm_omega", "hi", "fallback"),
    ("gibberish", "Blorp snee waffa grint, mobble tazz quin?", "am_michael", "en-us", "fallback"),
    ("en_after", "Okay, no problem. Is UAvatar-Live available today?", "am_michael", "en-us", "english"),
]
HINDI_WORDS = re.compile(r"\b(hai|hain|aap|aapka|mein|kya|nahi|nahin|haan|ji|accha|theek|bataiye|kijiye)\b", re.I)
NON_LATIN = re.compile(r"[^\x00-ɏ‐-›…]")


def synth() -> dict[str, np.ndarray]:
    from kokoro_onnx import Kokoro

    s = load_settings()
    k = Kokoro(s.kokoro_model, s.kokoro_voices)
    out = {}
    for key, text, voice, lang, _ in LINES:
        a, sr = k.create(text, voice=voice, lang=lang)
        n = int(len(a) * 16000 / sr)
        out[key] = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32) * 0.8
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", choices=["fixture", "groq"], default="fixture")
    ap.add_argument("--port", type=int, default=8789)
    a = ap.parse_args()
    settings = load_settings()
    settings.llm_provider, settings.port = a.llm, a.port
    if a.llm == "groq" and not settings.groq_key_configured:
        sys.exit(f"GROQ_API_KEY is not set in {settings.env_path}")
    app = App(settings)
    audio = synth()
    srv = serve(settings, app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    c = Caller(settings.host, a.port)
    c.start()
    rows = []
    try:
        time.sleep(1.0)
        for key, text, voice, lang, expect in LINES:
            n_before = len(c.metrics)
            c.say(key, audio[key])
            c.wait_for(lambda: len(c.metrics) > n_before, 60, f"reply to {key}")
            tid = max(c.metrics)
            c.wait_for(lambda: c.play_turn is None, 60, "playback end")
            time.sleep(0.6)
            user = next((t for s, i, t in c.captions if s == "user" and i == tid), "")
            nancy = next((t for s, i, t in c.captions if s == "avatar" and i == tid), "")
            m = c.metrics[tid]
            rows.append({"key": key, "voice": voice, "expect": expect, "said": text, "caption_user": user,
                         "nancy": nancy, "fallback": m.get("fallback"), "stt_avg_logprob": m.get("stt_avg_logprob"),
                         "llm_first_token_ms": m.get("llm_first_token_ms")})
    finally:
        c.close()
        srv.shutdown()

    ok_all = True
    print(f"\nllm={a.llm} model={getattr(app.llm, 'model', '')}\n")
    for r in rows:
        english_reply = not NON_LATIN.search(r["nancy"]) and not HINDI_WORDS.search(r["nancy"])
        if r["expect"] == "english":
            ok = r["fallback"] is None and english_reply and bool(r["nancy"])
            if a.llm == "fixture":
                ok = r["fallback"] is None  # fixture replies are scripted; only the STT gate is under test
        else:
            ok = r["fallback"] is not None and r["nancy"] == FALLBACK_REPLY and r["caption_user"] == UNCLEAR_CAPTION
            if a.llm == "fixture" and r["fallback"] is None:
                ok = None  # gate let it through; only the LLM can judge romanized Hindi
        r["result"] = {True: "PASS", False: "FAIL", None: "needs LLM"}[ok]
        ok_all &= ok is not False
        print(f"[{r['result']}] {r['key']} ({r['voice']}, expect {r['expect']})  stt_logprob={r['stt_avg_logprob']}")
        print(f"     caption: {r['caption_user']}")
        print(f"     Nancy:   {r['nancy']}" + (f"   [fallback: {r['fallback']}]" if r["fallback"] else ""))
    out_dir = ROOT / "benchmark" / "runs" / "voice-preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-language-{a.llm}.json"
    out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nsaved {out}\n{'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
