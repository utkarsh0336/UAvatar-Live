"""Speaks with VoxCPM2, in the Python that has torch and voxcpm (envs/voxcpm), never in the service. One JSON line in, one out:

    {"say": "Three x plus five.", "about": "A man with a warm voice", "like": "voice.wav", "addon": "addon/", "seed": 1, "shown": "3x + 5", "names": ["Eitan"]}
    → {"wav": base64, "seconds": 1.9, "took": 2.4, "heard": "3x plus 5.", "understood": 1.0, "missing": [], "words": [["3x", 0.1, 0.6], ...], "memory_gb": 5.3}

`about` describes a new voice, or says how the voice of `like` speaks this one sentence. Every sentence is heard by faster-whisper at once, so nothing that comes from
here is unchecked. `within`: so many seconds, then it gives up. With "train" it makes a voice add-on (voice_train.py):

    {"train": "reading/", "to": "addon.safetensors", "rounds": 3, "batch": 8, "most": 0, "styles": {"calm": "calm and clear"}}   → {"states": [...], "history": [...], "memory_gb": 6.1}

The model stays loaded until the input is closed. It works without the internet. `voice_program.py <folder of the model> small`: with half of the graphics memory.
"""
from __future__ import annotations

import base64
import gc
import json
import os
import sys
import time
from pathlib import Path

os.environ |= {"HF_HUB_OFFLINE": "1", "TQDM_DISABLE": "1"}
HERE = Path(__file__).resolve().parent
sys.path[0] = str(HERE.parents[1])  # the folder of the repository. The package trainer.steps needs more than this Python has: voice_train.py comes from the folder
sys.path.append(str(HERE))
LONGEST = 1536  # steps of 0.16 s: text, reference and sentence together. The maker's 8,192 would keep 300 MB of the card for nothing
STEPS, GUIDE = 10, 2.0  # the maker's values


def load(folder: Path, addon: str = "", training: dict | None = None, small: bool = False):
    """The model, as its own page loads it, with half of the main memory: the large layers are made in their final form at once. `training`: the size of a new add-on.
    `small`: the language part takes half of the graphics memory, for a lesson beside other programs."""
    import torch
    from voxcpm.model import voxcpm2
    from voxcpm.modules.minicpm4 import MiniCPMModel

    linear, cache = torch.nn.Linear.__init__, MiniCPMModel.setup_cache
    fill = torch.nn.Linear.reset_parameters
    torch.nn.Linear.__init__ = lambda self, *a, **k: linear(self, *a, **{"dtype": torch.bfloat16} | k)
    torch.nn.Linear.reset_parameters = lambda self: None  # everything comes from the file
    MiniCPMModel.setup_cache = lambda self, batch, length, device, dtype: cache(self, batch, min(length, LONGEST), "cuda", dtype)
    size = training or (_lora(addon) if addon else None)
    try:
        voice = voxcpm2.VoxCPM2Model.from_local(str(folder), optimize=False, training=bool(training), device="cpu" if small else "cuda", lora_config=voxcpm2.LoRAConfig(**size) if size else None)
    finally:
        torch.nn.Linear.__init__, torch.nn.Linear.reset_parameters, MiniCPMModel.setup_cache = linear, fill, cache
    if small:
        if addon:
            put_on(voice, addon)
        for part in (voice.base_lm, voice.residual_lm, voice.feat_encoder):
            for name, layer in [*part.named_modules()]:
                if hasattr(layer, "weight") and layer.weight.dim() == 2 and "embed" not in name:
                    place, _, last = name.rpartition(".")
                    setattr(part.get_submodule(place), last, _halved(layer, "cuda"))
        voice.base_lm.embed_tokens = _aside(voice.base_lm.embed_tokens)
        voice.audio_vae.encoder = _aside(voice.audio_vae.encoder)
        voice.device = voice.config.device = "cuda"
        voice.to("cuda")
    return voice


def _halved(layer, card: str):
    """A large matrix in whole numbers from -127 to 127, with one factor for each row. The add-on is worked in. One after the other on the card, which is quick."""
    import torch

    class Halved(torch.nn.Module):
        def forward(self, x):
            return torch.nn.functional.linear(x, self.whole.to(x.dtype) * self.factor, self.bias)
    new, weight = Halved(), layer.weight.data.to(card).float()
    if getattr(layer, "lora_A", None) is not None:
        weight += float(layer.scaling) * (layer.lora_B.data.to(card).float() @ layer.lora_A.data.to(card).float())
    factor = weight.abs().amax(1, keepdim=True).clamp(min=1e-8) / 127
    new.register_buffer("whole", (weight / factor).round().to(torch.int8))
    new.register_buffer("factor", factor.to(torch.bfloat16))
    new.bias = layer.bias
    return new


def _aside(part):
    """What works only once for a sentence, or once for a voice, stays in the main memory and works there."""
    import torch

    class Aside(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.kept = [part]  # in a list, where .to("cuda") does not find it

        def forward(self, x):
            out = self.kept[0](x.cpu())
            return {name: v.to(x.device) for name, v in out.items()} if isinstance(out, dict) else out.to(x.device)
    return Aside()


def put_on(voice, addon: str) -> None:
    kept, lost = voice.load_lora_weights(addon, device="cpu")
    if lost or not kept:
        raise ValueError("The voice add-on does not fit this model")


def _lora(addon: str) -> dict:
    from safetensors import safe_open
    with safe_open(addon, "pt") as f:
        return json.loads(f.metadata()["trainer-addon"])


def main(folder: Path, small: bool, answer) -> None:
    import torch
    from voice_loop import Loop
    from trainer.live.ear import Ear
    from trainer.live.sound import even, wav

    now: dict = {"model": None, "layers": False, "addon": ""}  # layers: it was loaded with the empty layers of an add-on
    likes: dict[str, dict] = {}  # the reference voice, once worked out
    ear = Ear(folder.parent)

    def forget() -> None:
        now["model"] = None
        likes.clear()
        gc.collect()
        torch.cuda.empty_cache()

    def model(addon: str):
        """The first add-on needs the model once more, with room for it. After that only the add-on is exchanged, or switched off."""
        if now["model"] is None or addon and not now["layers"] or small and now["addon"] != addon:
            forget()
            now.update(model=load(folder, addon, small=small), layers=bool(addon), addon=addon if small else "")
            now["model"]._inference = Loop(now["model"])
        if now["addon"] != addon:
            if addon:
                put_on(now["model"], addon)
            now["model"].set_lora_enabled(bool(addon))
            now["addon"] = addon
        return now["model"]

    def train(m: dict) -> dict:
        import voice_train
        forget()
        torch.cuda.reset_peak_memory_stats()
        voice = load(folder, training=voice_train.LORA)
        for name, p in voice.named_parameters():
            if "lora_" not in name and "audio_vae" not in name:
                p.data = p.data.to(torch.bfloat16)
        voice.to("cuda")
        styles = m["styles"]
        try:
            out = voice_train.train(voice, Path(m["train"]), Path(m["to"]), m.get("rounds", 3), m.get("batch", 8), m.get("most", 0), lambda tone: styles.get(tone, styles["calm"]),
                                    lambda say: print(say, file=sys.stderr, flush=True), m.get("exact", 0))
        finally:
            del voice
            forget()
        return out | {"memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2)}

    def speak(m: dict) -> dict:
        began = time.monotonic()
        torch.cuda.reset_peak_memory_stats()
        voice = model(m.get("addon", ""))
        like = m.get("like", "")
        if like and like not in likes:
            likes[like] = voice.build_prompt_cache(reference_wav_path=like)
        torch.manual_seed(m.get("seed", 1))
        text = f"({m['about']}){m['say']}" if m.get("about") else m["say"]
        most = 12 + 4 * len(m["say"].split()) + 2 * sum(c.isdigit() for c in m["say"])  # steps of 0.16 s: a voice that finds no end is stopped
        voice._inference.until = began + m.get("within", 1e9)
        sound = voice.generate_with_prompt_cache(text, likes.get(like), max_len=most, inference_timesteps=m.get("steps", STEPS), cfg_value=GUIDE)[0]
        made, rate = time.monotonic() - began, voice.sample_rate
        sound = even(sound.squeeze(0).numpy(), rate)
        out = {"wav": base64.b64encode(wav(sound, rate)).decode(), "seconds": round(len(sound) / rate, 3), "made": round(made, 3)}
        return out | ear.compare(sound, rate, m.get("shown") or m["say"], m.get("names", ())) | {"took": round(time.monotonic() - began, 3), "memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2)}

    model("")
    speak({"say": "Hello, class."})
    answer({"ready": True, "gpu": torch.cuda.get_device_name(0), "memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2)})
    for line in sys.stdin:
        try:
            m = json.loads(line)
            out = train(m) if "train" in m else speak(m)
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()
            out = {"problem": "The graphics memory is not enough"}
        except Exception as e:  # one bad sentence must not end the program
            out = {"problem": f"{type(e).__name__}: {e}".splitlines()[0]}
        answer(out)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    to_caller = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # what a library prints does not go into the answers
    main(Path(sys.argv[1]), sys.argv[2:] == ["small"], lambda m: (to_caller.write(json.dumps(m) + "\n"), to_caller.flush()))
