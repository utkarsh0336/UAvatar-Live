"""Trains the voice add-on (a LoRA) for VoxCPM2 on the sentences that the chosen voice has read. A part of voice_program.py: it runs in the Python with torch.

The values are those of the maker's guide (conf/voxcpm_v2/voxcpm_finetune_lora.yaml: rank 32, rate 0.0001) and its advice of today: one to three rounds are mostly
enough for one voice, more often harms. So the state after each round is kept, tested with sentences that were kept back, and the best one is chosen. The order of
the signs of one example is that of the package (voxcpm/training/packers.py). Sounds are worked out first, so that part of the model does not need the card later.
"""
from __future__ import annotations

import json
import math
import random
import time
from collections.abc import Callable
from pathlib import Path

LORA = {"enable_lm": True, "enable_dit": True, "enable_proj": False, "r": 32, "alpha": 32, "dropout": 0.0}
RATE, DECAY, WARM = 1e-4, 0.01, 0.1
WITH_REFERENCE = 0.4  # so many examples begin with another sentence of the voice, as it is spoken later; the guide says 30 to 50 %
SAVE = "trainer-addon"


def order(text: list[int], like: int, sound: int) -> tuple[list[int], list[int], int]:
    """The signs of one example, the places where sound stands, and where the sentence itself begins. `like`, `sound`: steps of 0.16 seconds."""
    front = [103, *[0] * like, 104] if like else []
    signs = [*front, *text, 101, *[0] * sound, 102]
    begin = len(front) + len(text) + 1
    return signs, [*range(1, like + 1), *range(begin, begin + sound)], begin


def pace(step: int, steps: int) -> float:
    """Slowly up, then down to nothing in half a wave."""
    warm = max(1, int(WARM * steps))
    return (step + 1) / warm if step < warm else 0.5 * (1 + math.cos(math.pi * (step - warm) / max(1, steps - warm)))


def count(lessons: int, rounds: int, batch: int, most: int = 0, exact: int = 0) -> int:
    """The steps of the training: `exact` of them (as many rounds over the sentences as that takes), else the rounds, at most `most`."""
    if exact:
        return exact
    steps = rounds * math.ceil(lessons / batch)
    return min(most, steps) if most else steps


def train(voice, folder: Path, to: Path, rounds: int, batch: int, most: int, style: Callable[[str], str], tell: Callable[[str], None], exact: int = 0) -> dict:
    """`voice`: the model with an empty add-on. Gives the losses, and writes one file for each round: `to`-1.safetensors, ..."""
    import torch
    from safetensors.torch import save_file
    rows = [json.loads(line) for line in (folder / "reading.jsonl").read_text("utf-8").splitlines()]
    dice = random.Random(1)
    with torch.no_grad():
        sounds = [voice._encode_wav(str(folder / r["audio"])).float() for r in rows]
    voice.audio_vae.to("cpu")
    torch.cuda.empty_cache()
    kept_back = set(dice.sample(range(len(rows)), max(2, len(rows) // 12)))
    lessons = [i for i in range(len(rows)) if i not in kept_back]
    mine = [p for name, p in voice.named_parameters() if "lora_" in name]
    for p in voice.parameters():
        p.requires_grad = False
    for p in mine:
        p.data = p.data.float()
        p.requires_grad = True
    voice.train()

    def loss(i: int, like: int | None, progress: float):
        text = rows[i]["text"] if like is None else f"({style(rows[i]['tone'])}){rows[i]['text']}"
        first = sounds[like] if like is not None else sounds[i][:0]
        signs, places, begin = order(voice.text_tokenizer(text), len(first), len(sounds[i]))
        sound = torch.zeros(1, len(signs), *sounds[i].shape[1:])
        sound[0, places] = torch.cat([first, sounds[i]])
        is_sound, counts, ends = (torch.zeros(1, len(signs)) for _ in range(3))
        is_sound[0, places], counts[0, begin:-1], ends[0, -2] = 1, 1, 1
        with torch.autocast("cuda", torch.bfloat16):
            said = voice(torch.tensor([signs]), 1 - is_sound, sound, is_sound, counts, None, ends, progress=progress)
        return said["loss/diff"].float() + said["loss/stop"].float()

    @torch.no_grad()
    def tested() -> float:
        """Always with the same noise, so that two states can be compared."""
        state = torch.get_rng_state(), torch.cuda.get_rng_state()
        torch.manual_seed(7)
        found = [float(loss(i, None, 0.0)) for i in sorted(kept_back) for _ in range(4)]
        torch.set_rng_state(state[0]), torch.cuda.set_rng_state(state[1])
        return sum(found) / len(found)

    torch.manual_seed(1)
    steps = count(len(lessons), rounds, batch, most, exact)
    adam, began = torch.optim.AdamW(mine, lr=RATE, weight_decay=DECAY), time.monotonic()
    history, states, todo = [{"round": 0, "kept_back": round(tested(), 4)}], [], []
    for step in range(steps):
        adam.param_groups[0]["lr"], total = RATE * pace(step, steps), 0.0
        for _ in range(batch):
            if not todo:
                todo = dice.sample(lessons, len(lessons))
            i = todo.pop()
            one = loss(i, dice.choice([j for j in lessons if j != i]) if dice.random() < WITH_REFERENCE else None, step / steps) / batch
            one.backward()
            total += one.item()
        torch.nn.utils.clip_grad_norm_(mine, 1.0)
        adam.step()
        adam.zero_grad(set_to_none=True)
        if not math.isfinite(total):
            raise ValueError("The training of the voice add-on ran away")
        many = math.ceil(len(lessons) / batch)
        if (step + 1) % many == 0 or step + 1 == steps:
            n = len(states) + 1
            file = to.with_name(f"{to.stem}-{n}.safetensors")
            save_file({name: p.detach().cpu().contiguous() for name, p in voice.named_parameters() if "lora_" in name}, str(file), {SAVE: json.dumps(LORA)})
            states.append(str(file))
            history.append({"round": n, "steps": step + 1, "loss": round(total, 4), "kept_back": round(tested(), 4), "seconds": round(time.monotonic() - began, 1)})
            tell(json.dumps(history[-1]))
    return {"states": states, "history": history, "steps": steps, "kept_back": [rows[i]["text"] for i in sorted(kept_back)], "lessons": len(lessons), "seconds": round(time.monotonic() - began, 1)}
