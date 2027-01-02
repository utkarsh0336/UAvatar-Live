"""Common Supertonic B settings for prepared clips and live speech."""
import re
import subprocess

import numpy as np
import sherpa_onnx as so


def spoken(text):
    text = re.sub(r"\s+", " ", re.sub(r"\[\w+\] ?", "", text)).strip()
    return text.replace("UAvatar", "You Avatar").replace("Eitan", "Aitahn")


class Voice:
    def __init__(self, folder):
        files = ["duration_predictor.int8.onnx", "text_encoder.int8.onnx",
                 "vector_estimator.int8.onnx", "vocoder.int8.onnx",
                 "tts.json", "unicode_indexer.bin", "voice.bin"]
        model = so.OfflineTtsSupertonicModelConfig(*(str(folder / n) for n in files))
        self.engine = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
            supertonic=model, num_threads=2, provider="cpu")))
        self.settings = so.GenerationConfig()
        self.settings.sid = 2
        self.settings.speed = .93
        self.settings.extra = {"lang": "en"}

    def render(self, text, tongue="en"):
        # Leave AI intact. With dots this speaker pronounces the second
        # letter like a Y. Keep quiet fricatives before and after vowels.
        self.settings.extra = {"lang": tongue}
        audio = self.engine.generate(text, self.settings)
        x, rate = np.asarray(audio.samples, dtype=np.float32), audio.sample_rate
        active = np.flatnonzero(abs(x) > .003)
        if not active.size:
            raise ValueError(f"Silent voice for {text}")
        start = max(active[0] - round(.075 * rate), 0)
        end = active[-1] + round(.19 * rate)
        pieces = []
        for i in np.flatnonzero(np.diff(active) > .68 * rate):
            pieces.append(x[start:active[i] + round(.29 * rate)])
            start = active[i + 1] - round(.21 * rate)
        pieces.append(x[start:end])
        samples = np.concatenate(pieces)
        # Keep the speaker's pitch while matching the selected listening sample.
        count = len(text.replace("You Avatar", "UAvatar").split())
        tempo = .9294
        if count >= 5 and tongue == "en":  # the words of a minute are counted for English only
            wpm = 60 * count * rate / len(samples)
            tempo = float(np.clip(np.clip(tempo, 170 / wpm, 181 / wpm), .84, 1.18))
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
                              "-filter_threads", "1", "-f", "f32le", "-ar", str(rate),
                              "-ac", "1", "-i", "-", "-af", f"atempo={tempo:.4f}", "-ar", "24000",
                              "-f", "f32le", "-"], input=samples.astype("<f4").tobytes(),
                             stdout=subprocess.PIPE, check=True).stdout
        x = np.frombuffer(raw, dtype="<f4")
        if not len(x) or not np.isfinite(x).all() or np.max(abs(x)) < .02:
            raise ValueError(f"Bad voice for {text}")
        rms = np.sqrt(np.mean(x[abs(x) > .02] ** 2))
        return x * min(.91 / np.max(abs(x)), .15 / rms), 24000
