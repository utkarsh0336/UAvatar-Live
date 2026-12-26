"""The small model that chooses among the neutral movements: Qwen3.5-0.8B with a small add-on and one layer that gives each movement a number, in the
way of benchmark/local_llm/router_cls.py. One look at the sentence, no text is written. It runs in a Python of its own that has torch, never in the
service: `python -m trainer.live.small_model serve` reads one question a line and answers with one line (trainer/live/chooser.py asks).

    ... small_model.py train BASE EXAMPLES.jsonl OUT     on the graphics card, a few minutes
    ... small_model.py serve OUT [cpu|cuda]
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("USE_HUB_KERNELS", "NO")  # Windows: the plain layers of torch
os.environ.setdefault("HF_HUB_OFFLINE", "1")  # nothing is looked up on the internet
import torch  # noqa: E402

LABELS = ["talk_open", "talk_beat", "talk_left", "talk_both", "talk_offer", "talk_aside_1", "talk_aside_2", "wait_1", "wait_2", "wait_3", "wait_4"]


def text_for(m: dict) -> str:
    return (f"A teacher speaks to the class. Mood: {m['mood']}. On the board: {''.join(m['board'])[:80] or 'nothing'}. Last movements: {', '.join(m['last']) or 'none'}.\n"
            f"The sentence ({m['seconds']} seconds): {m['sentence'][:400]}\nThe movement of the hands that fits:")


def backbone_of(base: Path, device: str):
    from transformers import AutoModelForImageTextToText, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(base)
    tok.padding_side = "right"
    full = AutoModelForImageTextToText.from_pretrained(base, dtype=torch.bfloat16, device_map={"": device})
    return tok, full.model.language_model  # without the part for pictures


def last_hidden(model, enc):
    h = model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"], use_cache=False).last_hidden_state
    return h[torch.arange(h.shape[0], device=h.device), enc["attention_mask"].sum(1) - 1]


def train(base: Path, examples: Path, out: Path, epochs: int = 3) -> None:
    from peft import LoraConfig, get_peft_model
    torch.manual_seed(0)
    torch.cuda.set_per_process_memory_fraction(0.42)  # other programs use this card too
    rows = [json.loads(line) for line in examples.read_text("utf-8").splitlines()]
    kept_back, rows = rows[:80], rows[80:]
    tok, model = backbone_of(base, "cuda")
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    leaf = sorted({n.rsplit(".", 1)[-1] for n, m in model.named_modules() if isinstance(m, torch.nn.Linear)})
    model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=leaf))
    head = torch.nn.Linear(model.config.hidden_size, len(LABELS)).cuda()
    mine = [p for p in model.parameters() if p.requires_grad]
    size, steps, luck, step, began = 16, epochs * math.ceil(len(rows) / 16), random.Random(0), 0, time.perf_counter()
    opt = torch.optim.AdamW([{"params": mine, "lr": 2e-4}, {"params": head.parameters(), "lr": 1e-3}], weight_decay=0.01)
    plan = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 10) * 0.5 * (1 + math.cos(math.pi * s / steps)))

    def numbers(some: list[dict]):
        enc = tok([text_for(m) for m in some], return_tensors="pt", padding=True).to("cuda")
        with torch.autocast("cuda", dtype=torch.bfloat16):
            return head(last_hidden(model, enc)).float()

    model.train()
    for _ in range(epochs):
        luck.shuffle(rows)
        for i in range(0, len(rows), size):
            some = rows[i:i + size]
            loss = torch.nn.functional.cross_entropy(numbers(some), torch.tensor([LABELS.index(m["want"]) for m in some], device="cuda"), label_smoothing=0.1)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([*mine, *head.parameters()], 1.0)
            opt.step(), plan.step(), opt.zero_grad(set_to_none=True)
            step += 1
            if step % 20 == 0:
                print(f"{step} of {steps}, loss {loss.item():.3f}, {(time.perf_counter() - began) / 60:.1f} min, {torch.cuda.max_memory_allocated() / 1e9:.2f} GB", flush=True)
    model.eval()
    with torch.inference_mode():
        got = [LABELS[int(i)] for k in range(0, 80, 16) for i in numbers(kept_back[k:k + 16]).argmax(-1)]
    right = sum(g == m["want"] for g, m in zip(got, kept_back))
    print(f"of the {len(kept_back)} examples kept back, {right} right")
    out.mkdir(parents=True, exist_ok=True)
    model = model.merge_and_unload()
    model.save_pretrained(out / "model")
    tok.save_pretrained(out / "model")
    torch.save(head.state_dict(), out / "head.pt")
    (out / "labels.json").write_text(json.dumps(LABELS), "utf-8")


def serve(out: Path, device: str) -> None:
    from transformers import AutoModel, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(out / "model")
    model = AutoModel.from_pretrained(out / "model", dtype=torch.bfloat16 if device == "cuda" else torch.float32).to(device).eval()
    labels = json.loads((out / "labels.json").read_text("utf-8"))
    head = torch.nn.Linear(model.config.hidden_size, len(labels))
    head.load_state_dict(torch.load(out / "head.pt", map_location="cpu", weights_only=True))
    head = head.to(device).eval()
    print("ready", flush=True)
    for line in sys.stdin:
        with torch.inference_mode():
            some = json.loads(line)
            enc = tok([text_for(m) for m in some], return_tensors="pt", padding=True).to(device)
            numbers = head(last_hidden(model, enc).to(head.weight.dtype)).float().tolist()
        print(json.dumps([dict(zip(labels, (round(n, 4) for n in row))) for row in numbers]), flush=True)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["train"]:
        train(*map(Path, sys.argv[2:5]))
    elif sys.argv[1:2] == ["serve"]:
        serve(Path(sys.argv[2]), (sys.argv[3:] or ["cpu"])[0])
    else:
        sys.exit(__doc__)
