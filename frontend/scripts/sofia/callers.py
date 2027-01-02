"""Test voices of made-up callers: several speakers of Supertonic 3 (on this PC) say short things in English and Hindi. 48 kHz mono, each trimmed to start with its first loud sample."""
import os, sys, json
from pathlib import Path
import numpy as np, soundfile as sf, sherpa_onnx as so
M = Path(os.environ["SOFIA_VOICE_DIR"]); OUT = Path(sys.argv[1])
f = ["duration_predictor.int8.onnx", "text_encoder.int8.onnx", "vector_estimator.int8.onnx", "vocoder.int8.onnx", "tts.json", "unicode_indexer.bin", "voice.bin"]
e = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(supertonic=so.OfflineTtsSupertonicModelConfig(*(str(M / n) for n in f)), num_threads=4, provider="cpu")))
print("speakers", e.num_speakers, "rate", e.sample_rate)
SAY = {"wait": ("en", "Wait."), "stop": ("en", "Stop."), "actually": ("en", "Actually, I wanted to ask something else."), "price": ("en", "What about the price?"), "no": ("en", "No, not that."), "sorry": ("en", "Sorry, one question."),
       "ruko": ("hi", "रुको।"), "suno": ("hi", "सुनो, एक मिनट।"), "nahi": ("hi", "नहीं, वो नहीं।"), "haan": ("hi", "हाँ।"), "acha": ("hi", "अच्छा।"), "mmhmm": ("en", "Mm-hmm."), "hmm": ("en", "Hmm."), "yeah": ("en", "Yeah."), "okay": ("en", "Okay."),
       "story": ("en", "We got the order, but delivery is a problem."), "story_hi": ("hi", "ऑर्डर तो मिल गया, लेकिन डिलीवरी में प्रॉब्लम है।")}
want = sys.argv[2].split(",") if len(sys.argv) > 2 else list(SAY)
for sid in range(min(e.num_speakers, 10)):
    for name in want:
        lang, text = SAY[name]; g = so.GenerationConfig(); g.sid = sid; g.speed = 1.0; g.extra = {"lang": lang}
        a = e.generate(text, g); x = np.asarray(a.samples, np.float32); r = a.sample_rate
        on = np.flatnonzero(abs(x) > .01)
        if not len(on): print("silent", name, sid); continue
        x = x[on[0]:on[-1] + int(.05 * r)]; x = x / np.sqrt(np.mean(x[abs(x) > .02] ** 2)) * .09
        n = int(len(x) * 48000 / r); x = np.interp(np.arange(n) * r / 48000, np.arange(len(x)), x).astype(np.float32)
        sf.write(OUT / f"{name}_{sid}.wav", np.clip(x, -1, 1), 48000)
    print(sid, {n: round(sf.info(OUT / f"{n}_{sid}.wav").duration, 2) for n in want if (OUT / f"{n}_{sid}.wav").exists()})
