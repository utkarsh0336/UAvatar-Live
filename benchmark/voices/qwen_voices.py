"""Qwen3-TTS 1.7B CustomVoice (Apache-2.0): fixed speakers of the maker, and a few words that say the feeling. In its own Python (voice-models/env-qwen), on the graphics card.

    env-qwen/Scripts/python -m benchmark.voices.qwen_voices [aiden=eitan ryan=eitan serena=nancy vivian=nancy]
    env-qwen/Scripts/python -m benchmark.voices.qwen_voices clock        time to the first sound, one line after the other

The package gives a sentence out only when it is whole ("simulates streaming", its own note). So the codes are taken here while they are made and every 0.32 s of them
becomes sound at once, with two seconds of the codes before them, as in the package's own chunked_decode. `first` is the time to the first such piece; `heard` to the first
one with a voice in it. The clip of the page is the whole sentence as the package gives it.
"""
from __future__ import annotations

import os
import statistics
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}

import numpy as np  # noqa: E402
import torch  # noqa: E402

from .lines import FEELING, FOLDER, lines, note, room, said  # noqa: E402
from .sound import save  # noqa: E402

MODEL = Path(os.environ.get("VOICES_MODELS") or "voices-models-is-not-set") / "Qwen3-TTS-12Hz-1.7B-CustomVoice"
WHO = {"aiden": "eitan", "ryan": "eitan", "serena": "nancy", "vivian": "nancy"}
TRIES, STEP, BACK = 3, 4, 25  # codes of 0.08 s
CARD = torch.cuda.is_available()  # without one (CUDA_VISIBLE_DEVICES=-1) it runs on the processor, only to try this program


def wait() -> None:
    if CARD:
        torch.cuda.synchronize()


def memory() -> float | None:
    return round(torch.cuda.max_memory_reserved() / 2**30, 2) if CARD else None


class Pieces:
    """Listens to the model while it works."""

    def __init__(self, tts) -> None:
        self.decoder, self.end = tts.model.speech_tokenizer.model.decoder, tts.model.config.talker_config.codec_eos_token_id
        self.wide, self.on = int(self.decoder.total_upsample), False
        tts.model.talker.register_forward_hook(self.step)

    def begin(self) -> None:
        self.codes, self.at, self.loud, self.long, self.done, self.over = [], [], [], [], 0, False
        wait()
        self.on, self.began = True, time.perf_counter()

    def step(self, _module, _asked, out) -> None:
        code = out.hidden_states[1]
        if not self.on or code is None or self.over:
            return
        self.over = code[0, 0].item() == self.end
        if self.over:
            self.give()
        else:
            self.codes.append(code)
            if len(self.codes) - self.done >= STEP:
                self.give()

    def give(self) -> None:
        if len(self.codes) == self.done:
            return
        begin = max(0, self.done - BACK)
        with torch.inference_mode():
            sound = self.decoder(torch.stack(self.codes[begin:], -1))[..., (self.done - begin) * self.wide:].float().cpu().numpy().ravel()
        self.done = len(self.codes)
        self.at.append(time.perf_counter() - self.began)
        self.long.append(len(sound))
        self.loud.append(float(np.abs(sound).max()))

    def finish(self, rate: int) -> dict:
        self.on = False
        if not self.at:
            return {}
        played, gap = self.at[0], 0.0
        for n in range(1, len(self.at)):
            played += self.long[n - 1] / rate
            gap, played = max(gap, self.at[n] - played), max(played, self.at[n])
        return {"first": round(self.at[0], 3), "heard_first": round(next((t for t, x in zip(self.at, self.loud) if x > .05), self.at[-1]), 3), "gap": round(gap, 3),
                "share": round(self.at[-1] / (sum(self.long) / rate), 3)}


def main(args: list[str]) -> int:
    room(7)
    if CARD and (free := torch.cuda.mem_get_info()[0] / 2**30) < 5.5:
        raise SystemExit(f"Only {free:.1f} GB of the card are free: it is started when the card is free")
    if CARD:
        torch.cuda.set_per_process_memory_fraction(.93)  # above that Windows goes on in the main memory: slow, and it fills up the PC
    from qwen_tts import Qwen3TTSModel
    tts = Qwen3TTSModel.from_pretrained(str(MODEL), device_map="cuda:0" if CARD else "cpu", dtype=torch.bfloat16 if CARD else torch.float32, attn_implementation="sdpa", local_files_only=True)
    pieces = Pieces(tts)

    def say(rows: list[dict], name: str, seed: int):
        torch.manual_seed(seed)
        torch.cuda.empty_cache()
        return tts.generate_custom_voice(text=[" ".join(map(said, r["says"])) for r in rows], language="English", speaker=name, instruct=[FEELING[r["feeling"]] for r in rows], max_new_tokens=200)  # 16 s: the longest line needs 10

    all_lines = lines()
    if args == ["clock"]:  # the same for every speaker
        clock = []
        for row in all_lines[1:2] + all_lines[:4]:
            pieces.begin()
            say([row], "Aiden", 1)
            clock.append(pieces.finish(24000))
            print(row["id"], clock[-1], flush=True)
        middle = {k: round(statistics.median(c[k] for c in clock[1:]), 3) for k in clock[0]}  # the first one was only for warming up
        for name in WHO:
            note(f"qwen-{name}", {"first": {"middle": middle, "each": clock[1:]}, "about": {"where": torch.cuda.get_device_name(0) if CARD else "processor", "memory_gb": memory(),
                                                                                             "way": "codes taken while they are made, a piece of 0.32 s; own way, not one of the package"}})
        return 0
    for name, avatar in (dict(a.split("=") for a in args) or WHO).items():
        for n in range(1, TRIES + 1):  # all lines at once: on this PC one after the other takes six times as long as the sound itself
            began = time.perf_counter()
            wavs, rate = say(all_lines, name, n)
            for row, wav in zip(all_lines, wavs):
                save(FOLDER / f"raw/qwen-{name}/{avatar}/{row['id']}-{n}.wav", np.asarray(wav, np.float32), rate)
                note(f"qwen-{name}", {f"{avatar}/{row['id']}-{n}": {"seconds": round(len(wav) / rate, 3)}})
            print(f"qwen-{name} {avatar} try {n}: {sum(map(len, wavs)) / rate:.1f} s of sound in {time.perf_counter() - began:.1f} s, {memory()} GB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
