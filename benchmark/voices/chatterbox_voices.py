"""Chatterbox Turbo (MIT), only to compare. In its own Python (voice-models/env-chatterbox), on the graphics card.

    env-chatterbox/Scripts/python -m benchmark.voices.chatterbox_voices

It speaks like a clip that it is given. That clip is a made-up voice of VoxCPM2 (raw/reference-<avatar>.wav and one line more), never a person, and never the voice that lies beside the model
(conds.pt: the page does not say whose it is). It takes no words for a feeling. Every sound that it makes carries a hidden mark of its maker (Perth), which is left in.
It gives a sentence out only when it is whole, so `first` is the time of the whole first sentence.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}

import numpy as np  # noqa: E402
import torch  # noqa: E402

from .lines import AVATARS, FOLDER, room, said, tell  # noqa: E402
from .sound import read, save  # noqa: E402

MODEL = Path(os.environ.get("VOICES_MODELS") or "voices-models-is-not-set") / "chatterbox-turbo"
TRIES = 3
CARD = torch.cuda.is_available()  # without one (CUDA_VISIBLE_DEVICES=-1) it runs on the processor, only to try this program


def main(args: list[str]) -> int:
    room(6)
    if CARD and (free := torch.cuda.mem_get_info()[0] / 2**30) < 4.5:
        raise SystemExit(f"Only {free:.1f} GB of the card are free: it is started when the card is free")
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    tts = ChatterboxTurboTTS.from_local(MODEL, "cuda" if CARD else "cpu")
    memory = lambda: round(torch.cuda.max_memory_reserved() / 2**30, 2) if CARD else None  # noqa: E731

    def once(text: str, seed: int):
        torch.manual_seed(seed)
        began = time.perf_counter()
        sound = tts.generate(text).squeeze(0).numpy()  # it ends on the processor: no wait for the card is missing
        return sound, round(time.perf_counter() - began, 3)

    def speak(text: str, line: dict, seed: int):
        first = once(said(line["says"][0]), seed)[1]
        sound, took = once(text, seed)
        return sound, tts.sr, {"took": took, "first": first, "memory_gb": memory()}
    for avatar in args or AVATARS:
        like = [read(FOLDER / f"raw/{p}.wav") for p in (f"reference-{avatar}", f"voxcpm2/{avatar}/1-1")]  # two clips of the same made-up voice: it wants more than five seconds
        both = FOLDER / f"raw/chatterbox-reference-{avatar}.wav"
        save(both, np.concatenate([like[0][0], np.zeros(like[0][1] // 3, np.float32), like[1][0]]), like[0][1])
        tts.prepare_conditionals(str(both))
        once("This one is only for warming up.", 1)
        tell("chatterbox", avatar, speak, TRIES, {"where": torch.cuda.get_device_name(0) if CARD else "processor", "first": "no streaming: the whole first sentence", "memory_gb": memory()})
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
