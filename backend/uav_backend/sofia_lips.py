"""Exact times of every speech sound in a sentence, for Sofia's lips.

    lips = LipTimes("frontend/scripts/sofia/lexicon/cmudict.txt")
    track = lips.track(pcm, rate, "Good question. Let me think for a second.")     # pcm: mono samples between -1 and 1
    # track = {"phones": [...], "words": [...]}, or None when no sounds were found

In the browser:  v.setDriver('timed', track); v.setTrack(track)      (needs the changes in openavatar-viewer.patch)

PocketSphinx finds the times (pip install pocketsphinx==5.0.4: small English sound model inside, runs on the processor). On top of that:
  - p and b: the lips open exactly at the burst, which is looked for in the sound itself
  - a loud vowel opens the mouth more, a soft one less; small words ("the", "is", "of") are spoken lazily, as people do
  - before a phrase the mouth opens a little, as if she takes a breath
Numbers must be written as words, in the same text that the voice gets.
"""
from __future__ import annotations

import re
import threading

import numpy as np

SMALL = set("a an the is it its of to and in on at for as or but are was were be been have has had do does can could would will "
            "that with from your you my me we us he him his she her they them their this there than so if i'm i'll i'd it's that's you're we're".split())
# espeak's signs for words that are not in the dictionary (names): longest first
IPA = [("tʃ", "CH"), ("dʒ", "JH"), ("aɪ", "AY1"), ("aʊ", "AW1"), ("eɪ", "EY1"), ("oʊ", "OW1"), ("ɔɪ", "OY1"), ("ɑː", "AA1"), ("ɔː", "AO1"), ("iː", "IY1"),
       ("uː", "UW1"), ("ɜː", "ER1"), ("ɑ", "AA1"), ("æ", "AE1"), ("ʌ", "AH1"), ("ə", "AH0"), ("ɚ", "ER0"), ("ɛ", "EH1"), ("ɪ", "IH0"), ("ᵻ", "IH0"), ("i", "IY0"),
       ("ʊ", "UH1"), ("u", "UW1"), ("ɐ", "AH0"), ("ɔ", "AO1"), ("e", "EY1"), ("o", "OW1"), ("a", "AA1"), ("θ", "TH"), ("ð", "DH"), ("ʃ", "SH"), ("ʒ", "ZH"),
       ("ŋ", "NG"), ("ɹ", "R"), ("ɾ", "T"), ("ɡ", "G"), ("j", "Y"), ("p", "P"), ("b", "B"), ("t", "T"), ("d", "D"), ("k", "K"), ("f", "F"), ("v", "V"), ("s", "S"),
       ("z", "Z"), ("h", "HH"), ("m", "M"), ("n", "N"), ("l", "L"), ("r", "R"), ("w", "W"), ("x", "K")]


def read_dictionary(path: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in open(path, encoding="utf-8"):
        if line[:1] in "#;" or not line.strip():
            continue
        word, _, sounds = line.partition(" ")
        out.setdefault(word.lower(), sounds.split("#")[0].split())
    return out


def to_16k(x: np.ndarray, rate: int) -> np.ndarray:
    """The same sound with 16,000 samples a second (numpy only)."""
    if rate == 16000:
        return x
    blocks = -(-len(x) * 100 // rate)                                   # whole blocks of 10 ms, so that the lengths fit exactly
    spectrum = np.fft.rfft(x, blocks * rate // 100)[: blocks * 80 + 1]
    return np.fft.irfft(spectrum, blocks * 160) * (16000 / rate)


class LipTimes:
    def __init__(self, dictionary: str):
        from pocketsphinx import Config, Decoder, get_model_path
        self.sounds = read_dictionary(dictionary)
        self.decoder = Decoder(Config(hmm=get_model_path("en-us/en-us"), dict=get_model_path("en-us/cmudict-en-us.dict"), lm=None, loglevel="FATAL"))
        self.lock, self.known = threading.Lock(), set()

    @staticmethod
    def words(text: str) -> list[str]:
        return [w.strip("'") for w in re.findall(r"[a-z']+", text.lower().replace("\u2019", "'")) if w.strip("'")]

    def _spell(self, word: str) -> list[str]:
        """The sounds of a word: dictionary, otherwise espeak (it comes with kokoro-onnx)."""
        if word in self.sounds:
            return self.sounds[word]
        import espeakng_loader
        from phonemizer.backend.espeak.wrapper import EspeakWrapper
        from phonemizer import phonemize
        EspeakWrapper.set_library(espeakng_loader.get_library_path())
        EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        s, out = re.sub(r"[ˈˌː\s](?=$)|[ˈˌ]", "", phonemize(word, language="en-us", backend="espeak", strip=True)), []
        while s:
            hit = next(((a, b) for a, b in IPA if s.startswith(a)), None)
            if hit:
                out.append(hit[1])
            s = s[len(hit[0]):] if hit else s[1:]
        self.sounds[word] = out
        return out

    def _align(self, pcm: np.ndarray, rate: int, words: list[str]):
        x = to_16k(pcm, rate)
        raw = (x / max(1e-6, float(abs(x).max())) * 0.7 * 32767).astype(np.int16).tobytes()
        d = self.decoder
        for w in dict.fromkeys(words):
            if w in self.known:
                continue
            plain = " ".join(re.sub(r"\d", "", p) for p in self._spell(w))
            if d.lookup_word(w) is None:
                d.add_word(w, plain, True)
            elif d.lookup_word(w) != plain:
                d.add_word(w + "(9)", plain, True)
            self.known.add(w)
        d.set_align_text(" ".join(words))
        for second in (False, True):                                    # first the words, then the sounds inside them
            if second:
                d.set_alignment()
            d.start_utt(); d.process_raw(raw, full_utt=True); d.end_utt()
        return d.get_alignment()

    def track(self, pcm: np.ndarray, rate: int, text: str) -> dict | None:
        pcm, words = np.asarray(pcm, np.float32), self.words(text)
        if not words or len(pcm) < rate * 0.1:
            return None
        try:
            with self.lock:
                # Trimmed clips sometimes need a little leading silence. For
                # ambiguous short sounds retry at a different analysis rate.
                # Restore the original clock before finding bursts in the PCM.
                for margin, scale in ((0, 1), (.08, 1), (.25, 1), (0, .9), (0, 1.15)):
                    try:
                        audio = np.pad(pcm, round(rate * margin)) if margin else pcm
                        analysis_rate = int(rate / scale)
                        P = self._read(self._align(audio, analysis_rate, words))
                    except RuntimeError:
                        continue
                    for p in P:
                        for key in ("start", "end"):
                            t = p[key] * analysis_rate / rate - margin
                            p[key] = round(min(len(pcm) / rate, max(0, t)), 3)
                    P = [p for p in P if p["end"] > p["start"]]
                    if [p["word"] for p in P if p["first"]] == words:
                        break
                else:
                    return None
        except Exception:                                               # nothing found: the caller uses alignText, as today
            return None
        if [p for p in P if p["word"]] == []:
            return None
        self._bursts(P, pcm, rate)
        self._loudness(P, pcm, rate)
        W: list[dict] = []
        for p in P:
            if p["word"] and p["first"]:
                W.append({"text": p["word"], "start": p["start"], "end": p["end"]})
            elif p["word"]:
                W[-1]["end"] = p["end"]
        # A final P/B burst can overlap the next word. Only the lip gesture
        # should overlap, never the caption or the resume position.
        for word, following in zip(W, W[1:]):
            word["end"] = min(word["end"], following["start"])
        out, last = [], -9.0
        for i, p in enumerate(P):
            if p["phone"] == "SIL":
                out.append({"phone": "SIL", "start": p["start"], "end": p["end"]})
                continue
            if (i == 0 or P[i - 1]["phone"] == "SIL") and p["start"] - last >= 0.3 and p["start"] > 0.27:       # a small breath before the phrase
                out.append({"weights": {"mid": 0.24, "ah": 0.07}, "start": round(p["start"] - 0.25, 3), "end": round(p["start"] - 0.07, 3)})
            last = p["end"]
            out.append({k: p[k] for k in ("phone", "start", "end", "gain") if k in p})
        return {"phones": out, "words": W}

    def _read(self, alignment) -> list[dict]:
        P = []
        for w in alignment:
            name, inside = re.sub(r"\(\d+\)$", "", w.name), [(p.name, p.start * 0.01, (p.start + p.duration) * 0.01) for p in w]
            if name[:1] in "<[":
                P.append({"phone": "SIL", "start": round(inside[0][1], 3), "end": round(inside[-1][2], 3), "word": "", "first": False})
                continue
            stress, j = [x[-1] for x in self.sounds.get(name, []) if x[-1].isdigit()], 0
            for i, (p, s, e) in enumerate(inside):
                if p[0] in "AEIOU":
                    p, j = p + (stress[j] if j < len(stress) else "1"), j + 1
                P.append({"phone": p, "start": round(s, 3), "end": round(e, 3), "word": name, "first": i == 0})
        return P

    @staticmethod
    def _bursts(P: list[dict], a: np.ndarray, rate: int) -> None:
        w = int(0.008 * rate)
        high, win = np.fft.rfftfreq(w, 1 / rate) > 1200, np.hanning(w)
        for p in P:
            if p["phone"] not in ("P", "B"):
                continue
            t = [x for x in np.arange(max(0, p["start"] + 0.012), p["end"] + 0.012, 0.004) if int(x * rate) + w < len(a)]
            if len(t) > 2:
                E = [10 * np.log10((np.abs(np.fft.rfft(a[int(x * rate):int(x * rate) + w] * win)) ** 2)[high].sum() + 1e-7) for x in t]
                p["start"] = round(float(t[1 + int(np.argmax(np.diff(E)))]) + 0.014, 3)      # the viewer counts a p or b from 14 ms after its burst
                p["end"] = max(p["end"], round(p["start"] + 0.01, 3))

    @staticmethod
    def _loudness(P: list[dict], a: np.ndarray, rate: int) -> None:
        V = [p for p in P if p["phone"][-1].isdigit()]
        db = [20 * np.log10(float(np.sqrt(np.mean(a[int(p["start"] * rate):max(int(p["start"] * rate) + 1, int(p["end"] * rate))] ** 2))) + 1e-6) for p in V]
        mid = float(np.median(db)) if db else 0.0
        for p, x in zip(V, db):
            p["gain"] = round(float(np.clip(1 + 0.035 * (x - mid), 0.68, 1.28)), 3)
            if p["word"] in SMALL and x - mid < 3:
                p["phone"] = p["phone"][:-1] + "0"


if __name__ == "__main__":                                              # python lip_times.py cmudict.txt sound.wav "the text"
    import json
    import sys
    import wave
    with wave.open(sys.argv[2]) as f:
        x = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32).reshape(-1, f.getnchannels()).mean(1) / 32768
        print(json.dumps(LipTimes(sys.argv[1]).track(x, f.getframerate(), sys.argv[3]), indent=1))
