"""VoxCPM2 as a call would have to use it: every sentence is given out in pieces of 0.16 s, and the clock of each piece is read. Runs in envs/voxcpm, started by manners_run.py.

in: one JSON line for each clip {"name", "say", "about", "like", "seed", "guide", "to"}      out: one JSON line for each, the first one is {"ready": true, ...}

    first   seconds from the text to the first piece in the main memory          heard   to the first piece in which the voice is to be heard
    share   seconds of work for a second of sound                                 gap     the longest wait for a piece beyond what had been given out before (0: it never runs dry)
    lufs    how loud it is as the model made it. In a call all sentences are made equally loud, so this is measured here and nowhere else

The model is loaded and its loop is run by the programs of the Avatar Trainer (voice_program.load, voice_loop.Loop through voxcpm_first.Pieces). `small` behind the folder: its smaller form.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "TQDM_DISABLE": "1"}
REPO = Path(__file__).resolve().parents[2]

import numpy as np  # noqa: E402


def main(model: Path, small: bool, tell) -> None:
    import torch
    from benchmark.voices.manners_measure import clocks
    from benchmark.voices.sound import loudness, save
    from benchmark.voices.voxcpm_first import GUIDE, STEPS, Pieces, load

    began = time.perf_counter()
    voice = load(model, small=small)
    voice._inference = Pieces(voice)
    likes: dict[str, dict] = {}

    def speak(m: dict) -> dict:
        if m["like"] not in likes:
            likes[m["like"]] = voice.build_prompt_cache(reference_wav_path=m["like"])
            torch.cuda.empty_cache()  # a new reference takes 0.3 GB for a moment, and the screen of this PC lives on the same card
        torch.manual_seed(m.get("seed", 1))
        text = f"({m['about']}){m['say']}" if m.get("about") else m["say"]
        most = 12 + 4 * len(m["say"].split()) + 2 * sum(c.isdigit() for c in m["say"])  # as in voice_program.py: a voice that finds no end is stopped
        torch.cuda.synchronize()
        start, at, pieces = time.perf_counter(), [], []
        for sound, _, _ in voice.generate_with_prompt_cache_streaming(text, likes[m["like"]], max_len=most, inference_timesteps=STEPS, cfg_value=m.get("guide", GUIDE)):
            pieces.append(sound.squeeze().float().cpu().numpy())
            at.append(time.perf_counter() - start)
        rate, whole = voice.sample_rate, np.concatenate(pieces)
        save(Path(m["to"]), whole, rate)
        return clocks(at, [len(p) / rate for p in pieces], [float(np.abs(p).max()) for p in pieces]) | {
            "seconds": round(len(whole) / rate, 3), "lufs": round(loudness(whole, rate), 2), "peak": round(float(np.abs(whole).max()), 3), "no_end": len(pieces) >= most,
            "memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2)}

    warm = None
    for line in sys.stdin:
        m = json.loads(line)
        if warm is None:  # the first sentence of all also records the loop, which no later one has to do
            warm = speak(m | {"to": str(Path(m["to"]).with_name("warming-up.wav"))})
            tell({"ready": True, "gpu": torch.cuda.get_device_name(0), "small": small, "load_s": round(time.perf_counter() - began, 1), "very_first": warm["first"]})
        try:
            tell({"name": m["name"]} | speak(m))
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            tell({"name": m["name"], "problem": "The graphics memory is not enough"})
        except Exception as e:  # noqa: BLE001 - one bad sentence must not end the run
            tell({"name": m["name"], "problem": f"{type(e).__name__}: {e}".splitlines()[0]})


if __name__ == "__main__":
    sys.path[0] = str(REPO)
    sys.path.append(str(REPO / "trainer/steps"))
    sys.stdin.reconfigure(encoding="utf-8")
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    main(Path(sys.argv[1]), "small" in sys.argv[2:], lambda m: (out.write(json.dumps(m) + "\n"), out.flush()))
