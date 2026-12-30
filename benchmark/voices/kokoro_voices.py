"""Kokoro on the processor: as the call speaks today ("kokoro-now"), and the best that was found with it ("kokoro-best").

    python -m benchmark.voices.kokoro_voices mixes       which mix of two voices: all lines with each, heard and measured, nothing is kept
    python -m benchmark.voices.kokoro_voices make        both entries

"now" is the way of the call itself: voices.Voiced on speech.KokoroTTS, brain.spoken, one sentence after the other without a pause between them.
"""
from __future__ import annotations

import os
import statistics
import sys
import time
from pathlib import Path

import numpy as np

from .lines import AVATARS, FOLDER, lines, note, said
from .sound import RATE, manner, save, trimmed, warmer

MODEL = Path(os.environ.get("VOICES_KOKORO", Path.home() / ".cache/uavatar-live/models/kokoro"))
NOW = {"eitan": "am_fenrir", "nancy": "af_heart"}
MIXES = {"eitan": [{"am_fenrir": 1}, {"am_michael": 1}, {"am_michael": .7, "am_fenrir": .3}, {"am_fenrir": .5, "am_michael": .5}, {"am_michael": .7, "bm_george": .3}, {"am_michael": .7, "am_onyx": .3}, {"am_fenrir": .6, "am_puck": .4}],
         "nancy": [{"af_heart": 1}, {"af_bella": 1}, {"af_heart": .7, "af_bella": .3}, {"af_heart": .5, "af_bella": .5}, {"af_heart": .7, "bf_emma": .3}, {"af_heart": .75, "af_nicole": .25}]}
BEST: dict[str, dict] = {"eitan": {"am_michael": .7, "am_fenrir": .3}, "nancy": {"af_heart": .7, "af_bella": .3}}  # see `mixes`
SPEED = {"question": 1.0, "joy": 1.04, "regret": .92, "number": .96, "code": .88, "names": .95, "calm": .94, "goodbye": .97}
PAUSE = {"question": .22, "joy": .25, "regret": .4, "calm": .45, "goodbye": .28}  # seconds between two sentences, together with the 0.12 that Kokoro leaves


def written(sentence: str) -> str:
    return said(sentence).replace("venous access", "veenus access")  # Kokoro alone says "VEN-us", heard as "Venice"


def mixed(kokoro, parts: dict[str, float]) -> np.ndarray:
    return sum(kokoro.get_voice_style(name) * share for name, share in parts.items()).astype(np.float32)


def now(tts, avatar: str, line: dict) -> tuple[np.ndarray, float]:
    from uav_backend.voices import Voiced
    voice, pieces, first = Voiced(tts, NOW[avatar]), [], 0.0
    for n, sentence in enumerate(line["says"]):
        began = time.perf_counter()
        pieces.append(voice.synthesize(said(sentence, repaired=False)))
        first = first or time.perf_counter() - began
    return np.concatenate(pieces), first


def best(tts, avatar: str, line: dict, parts: dict | None = None) -> tuple[np.ndarray, float]:
    style, speed, pieces, first = mixed(tts.k, parts or BEST[avatar]), SPEED[line["feeling"]], [], 0.0
    for sentence in line["says"]:
        began = time.perf_counter()
        sound = trimmed(tts.k.create(written(sentence), voice=style, speed=speed, lang="en-us")[0], RATE)
        pieces += [warmer(sound, RATE), np.zeros(int(PAUSE.get(line["feeling"], .25) * RATE), np.float32)]
        first = first or time.perf_counter() - began
    return np.concatenate(pieces[:-1]), first


def main(what: str) -> int:
    from uav_backend.speech import KokoroTTS
    tts, words = KokoroTTS(str(MODEL / "kokoro-v1.0.onnx"), str(MODEL / "voices-v1.0.bin")), lambda line: len(" ".join(map(said, line["says"])).split())
    tts.warm()
    if what == "mixes":
        from .hear import Ear, compare
        ear = Ear()
        for avatar, ways in MIXES.items():
            for parts in ways:
                rows = []
                for line in lines():
                    sound = best(tts, avatar, line, parts)[0]
                    rows.append((compare(" ".join(line["says"]), ear.hear(sound, RATE), line["must"]), manner(sound, RATE, words(line)), line["id"]))
                mean = lambda key: statistics.mean(m[key] for _, m, _ in rows)  # noqa: E731
                print(f"{avatar} {parts}: right {sum(h['right'] for h, _, _ in rows)}/{len(rows)}, {mean('hertz'):.0f} Hz, moves {mean('moves'):.1f}, {mean('words_a_second'):.2f} words/s, "
                      f"question ends {rows[0][1]['ends']:+.1f}", *(f"\n    {i}: {h['missing']} {h['names_wrong']} | {h['heard']}" for h, _, i in rows if not h["right"]), flush=True)
        return 0
    for voice, way in (("kokoro-now", now), ("kokoro-best", best)):
        made = {}
        for avatar in AVATARS:
            for line in lines():
                tries = [way(tts, avatar, line) + (time.perf_counter(),) for _ in range(5)]  # the same sound each time: only the clock is read five times
                began = time.perf_counter()
                sound, _, _ = tries[0]
                way(tts, avatar, line)
                took = time.perf_counter() - began
                save(FOLDER / "raw" / voice / avatar / f"{line['id']}-1.wav", sound, RATE)
                made[f"{avatar}/{line['id']}-1"] = {"seconds": round(len(sound) / RATE, 3), "took": round(took, 3), "first": round(statistics.median(t[1] for t in tries), 3)}
        note(voice, made | {"about": {"where": "processor of this PC, other work beside it", "first": "the whole first sentence is made before it sounds; middle of 5", "memory_gb": 0}})
        print(voice, "made", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
