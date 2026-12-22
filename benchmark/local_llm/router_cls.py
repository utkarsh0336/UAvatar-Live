"""Nancy's local router: Qwen3.5-0.8B fine-tuned as a classifier (LoRA on the language model + a linear head over
the 30 route/card labels). One forward pass per turn and no token-by-token generation, so the route comes back in
tens of milliseconds and is always a valid label. Trained and served on this PC's GPU from the router-ft venv;
no text leaves the PC. (Ollama on Windows cannot import a fine-tuned Qwen3.5: its safetensors import needs MLX.)

    python router_cls.py train <base_dir> <data_dir> <out_dir>
    python router_cls.py serve <base_dir> <out_dir> [port]   # Ollama-compatible POST /api/chat on 127.0.0.1
"""
from __future__ import annotations

import json
import math
import os
import random
import statistics
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault("USE_HUB_KERNELS", "NO")  # Windows has no triton: use the torch fallbacks
import torch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from uav_backend.sales_router import CARDS, ROUTES  # noqa: E402

LABELS = [r for r in ROUTES if r != "card"] + ["card:" + c for c in CARDS]


def text_for(previous: str, latest: str) -> str:
    return (f"UBOSS sales call. Previous buyer utterance: {previous[:300]}\n"
            f"Latest buyer utterance: {latest[:500]}\nRoute of the latest utterance:")


def label_of(route: str, card: str | None) -> str:
    return "card:" + card if route == "card" else route


def load_backbone(base: Path):
    from transformers import AutoModelForImageTextToText, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(base)
    tok.padding_side = "right"  # read the hidden state at the last real token; recurrent layers never see pads first
    full = AutoModelForImageTextToText.from_pretrained(base, dtype=torch.bfloat16, device_map={"": 0})
    backbone = full.model.language_model  # text layers only; the vision tower is dropped
    del full
    torch.cuda.empty_cache()
    return tok, backbone


def last_hidden(backbone, enc):
    h = backbone(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"], use_cache=False).last_hidden_state
    return h[torch.arange(h.shape[0], device=h.device), enc["attention_mask"].sum(1) - 1]


class Router:
    def __init__(self, tok, backbone, head, labels):
        self.tok, self.backbone, self.head, self.labels = tok, backbone, head, labels

    @torch.inference_mode()
    def predict(self, previous: str, latest: str) -> tuple[str, float]:
        enc = self.tok([text_for(previous, latest)], return_tensors="pt").to("cuda")
        with torch.autocast("cuda", dtype=torch.bfloat16):
            logits = self.head(last_hidden(self.backbone, enc))
        conf, i = torch.softmax(logits[0].float(), -1).max(0)
        return self.labels[int(i)], float(conf)


def read_items(path: Path) -> list[dict]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if "messages" in d:
            u, a = json.loads(d["messages"][1]["content"]), json.loads(d["messages"][2]["content"])
            out.append({"previous": u["previous_buyer_utterance"], "text": u["latest_buyer_utterance"],
                        "want": label_of(a["route"], a["card"])})
        else:
            out.append({"id": d["id"], "previous": d["previous"], "text": d["text"], "want": label_of(d["route"], d["card"])})
    return out


def evaluate(router: Router, items: list[dict]):
    rows, ms = [], []
    for it in items:
        t = time.perf_counter()
        got, conf = router.predict(it["previous"], it["text"])
        torch.cuda.synchronize()
        ms.append((time.perf_counter() - t) * 1000)
        rows.append({"id": it.get("id"), "want": it["want"], "got": got, "conf": round(conf, 3), "ok": got == it["want"]})
    n, s = len(rows), sorted(ms)
    summary = {"n": n, "acc": round(sum(r["ok"] for r in rows) / n, 3),
               "median_ms": round(statistics.median(s), 1), "p90_ms": round(s[int(0.9 * (n - 1))], 1)}
    for th in (0.5, 0.7, 0.9):
        kept = [r for r in rows if r["conf"] >= th]
        summary[f"conf>={th}"] = {"coverage": round(len(kept) / n, 3),
                                  "acc": round(sum(r["ok"] for r in kept) / len(kept), 3) if kept else None}
    return summary, rows


def train(base: Path, data: Path, out: Path) -> None:
    from peft import LoraConfig, get_peft_model
    torch.manual_seed(0)
    torch.cuda.set_per_process_memory_fraction(float(os.environ.get("ROUTER_VRAM_FRACTION", "0.45")))  # OOM, never spill to RAM
    tok, backbone = load_backbone(base)
    # the torch fallback of the linear-attention layers keeps big per-step intermediates: recompute them instead
    backbone.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    leaf = sorted({n.rsplit(".", 1)[-1] for n, m in backbone.named_modules() if isinstance(m, torch.nn.Linear)})
    print("lora targets:", leaf, flush=True)
    backbone = get_peft_model(backbone, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=leaf))
    backbone.print_trainable_parameters()
    head = torch.nn.Linear(backbone.config.hidden_size, len(LABELS)).cuda()
    train_items = read_items(data / "router_train.jsonl")
    rows = [(text_for(it["previous"], it["text"]), LABELS.index(it["want"])) for it in train_items]
    epochs, bs, accum = int(os.environ.get("ROUTER_EPOCHS", "4")), 8, 2  # effective batch 16
    steps = epochs * math.ceil(len(rows) / (bs * accum))
    opt = torch.optim.AdamW([{"params": [p for p in backbone.parameters() if p.requires_grad], "lr": 3e-4},
                             {"params": head.parameters(), "lr": 1e-3}], weight_decay=0.0)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 10) * 0.5 * (1 + math.cos(math.pi * s / steps)))
    rng, step, t0 = random.Random(0), 0, time.perf_counter()
    backbone.train()
    for ep in range(epochs):
        rng.shuffle(rows)
        for i in range(0, len(rows), bs):
            chunk = rows[i:i + bs]
            enc = tok([t for t, _ in chunk], return_tensors="pt", padding=True).to("cuda")
            with torch.autocast("cuda", dtype=torch.bfloat16):
                logits = head(last_hidden(backbone, enc))
            loss = torch.nn.functional.cross_entropy(logits.float(), torch.tensor([y for _, y in chunk], device="cuda"))
            (loss / accum).backward()
            if (i // bs + 1) % accum and i + bs < len(rows):
                continue
            torch.nn.utils.clip_grad_norm_([p for p in backbone.parameters() if p.requires_grad] + list(head.parameters()), 1.0)
            opt.step(); sched.step(); opt.zero_grad(set_to_none=True)
            step += 1
            if step % 5 == 0 or step == steps:
                print(json.dumps({"epoch": ep + 1, "step": step, "of": steps, "loss": round(loss.item(), 4),
                                  "min": round((time.perf_counter() - t0) / 60, 2),
                                  "vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)}), flush=True)
    backbone.eval(); head.eval()
    out.mkdir(parents=True, exist_ok=True)
    backbone.save_pretrained(out / "adapter")
    torch.save(head.state_dict(), out / "head.pt")
    (out / "labels.json").write_text(json.dumps(LABELS), encoding="utf-8")
    router = Router(tok, backbone, head, LABELS)
    res = {"train_examples": len(rows), "epochs": epochs, "steps": steps,
           "train_min": round((time.perf_counter() - t0) / 60, 2), "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)}
    res["dev"], _ = evaluate(router, read_items(data / "router_dev.jsonl"))
    res["gold"], gold_rows = evaluate(router, read_items(data / "gold_items.jsonl"))
    (out / "train_result.json").write_text(json.dumps({**res, "gold_rows": gold_rows}, indent=1), encoding="utf-8")
    print(json.dumps(res), flush=True)


def load_router(base: Path, out: Path) -> Router:
    from peft import PeftModel
    tok, backbone = load_backbone(base)
    backbone = PeftModel.from_pretrained(backbone, out / "adapter").merge_and_unload().eval()
    labels = json.loads((out / "labels.json").read_text(encoding="utf-8"))
    head = torch.nn.Linear(backbone.config.hidden_size, len(labels)).cuda().eval()
    head.load_state_dict(torch.load(out / "head.pt", map_location="cuda"))
    return Router(tok, backbone, head, labels)


def serve(base: Path, out: Path, port: int) -> None:
    router = load_router(base, out)
    min_conf = float(os.environ.get("ROUTER_MIN_CONF", "0"))  # below it: empty reply, so the backend falls back
    for _ in range(3):
        router.predict("", "hello")  # warm-up before the first real turn
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, obj: dict) -> None:
            data = (json.dumps(obj) + "\n").encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            self._send(200, {"status": "ok", "labels": len(router.labels)})

        def do_POST(self) -> None:
            if self.path != "/api/chat":
                return self._send(404, {"error": "not found"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
                turn = json.loads(body["messages"][-1]["content"])
                with lock:
                    t = time.perf_counter()
                    label, conf = router.predict(str(turn.get("previous_buyer_utterance", "")),
                                                 str(turn.get("latest_buyer_utterance", "")))
                    ms = (time.perf_counter() - t) * 1000
            except Exception as e:  # noqa: BLE001 - a bad request must not kill the router
                return self._send(400, {"error": type(e).__name__})
            route, _, card = label.partition(":")
            content = json.dumps({"route": route, "card": card or None}) if conf >= min_conf else ""
            self._send(200, {"model": body.get("model"), "message": {"role": "assistant", "content": content},
                             "done": True, "confidence": round(conf, 3), "router_ms": round(ms, 1)})

        def log_message(self, *args) -> None:  # never log buyer utterances
            pass

    print(f"router ready on 127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "train":
        train(*map(Path, sys.argv[2:5]))
    elif mode == "serve":
        serve(Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 11500)
    else:
        raise SystemExit(__doc__)
