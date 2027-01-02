"""Is it still the same voice? Two small nets that were made to tell speakers apart look at every clip, on the processor: the voice encoder of Chatterbox ("ge2e") and its CAM++ ("camp").
They lie in the folder of Chatterbox Turbo (MIT), which was loaded on 30 December 2026 for the listening page. Only made-up voices are put in, never a person.

    env-chatterbox/Scripts/python -m benchmark.voices.manners_who       VOICES_FOLDER/who.npz: for each clip that is not in it yet two rows of numbers
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "CUDA_VISIBLE_DEVICES": "-1"}

import numpy as np  # noqa: E402

from .manners import folder  # noqa: E402
from .sound import read, to_rate, trimmed  # noqa: E402


def nets(where: Path):
    import torch
    from chatterbox.models.s3gen.xvector import CAMPPlus
    from chatterbox.models.voice_encoder import VoiceEncoder
    from safetensors import safe_open
    from safetensors.torch import load_file
    torch.set_num_threads(4)
    ge2e, camp = VoiceEncoder(), CAMPPlus(memory_efficient=False)
    ge2e.load_state_dict(load_file(where / "ve.safetensors"))
    with safe_open(where / "s3gen_meanflow.safetensors", "pt") as f:
        camp.load_state_dict({k.removeprefix("speaker_encoder."): f.get_tensor(k) for k in f.keys() if k.startswith("speaker_encoder.")})
    ge2e.eval(), camp.eval()

    def look(sound: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        with torch.inference_mode():
            a = ge2e.embeds_from_wavs([sound], sample_rate=16000)[0]
            b = camp.inference([torch.from_numpy(sound)])[0].numpy()
        return a / np.linalg.norm(a), b / np.linalg.norm(b)
    return look


def main() -> int:
    file, where = folder() / "who.npz", Path(os.environ.get("VOICES_MODELS") or "voices-models-is-not-set") / "chatterbox-turbo"
    old = dict(np.load(file)) if file.is_file() else {}
    clips = {p.relative_to(folder()).as_posix(): p for p in (folder() / "raw").rglob("*.wav") if p.stem != "warming-up"}
    new = [n for n in clips if n not in old]
    look, began = nets(where) if new else None, time.time()
    for name in new:
        sound, rate = read(clips[name])
        old[name] = np.stack([np.pad(v, (0, 256 - len(v))) for v in look(to_rate(trimmed(sound, rate), rate, 16000))]).astype(np.float32)
    np.savez_compressed(file, **{n: v for n, v in old.items() if n in clips})
    print(f"{len(new)} new clips in {time.time() - began:.0f} s, {len(clips)} in all", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
