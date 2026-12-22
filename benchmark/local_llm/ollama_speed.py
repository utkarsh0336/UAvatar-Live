"""Speed test of small local Ollama models for Nancy's two LLM jobs, on this PC's GPU (owner go 2026-12-22).

Job 1, router: the real router prompt (sales_router._PROMPT) on the 28 turns of holdout D, compared with the
Groq label recorded in that run (agreement is a sanity check, not a quality grade).
Job 2, reply: the real sales system prompt + coaching brief on four coaching questions (set E01-E04).
Local only (127.0.0.1:11434); nothing leaves the machine. Each model is unloaded afterwards (keep_alive 0).

    python benchmark/local_llm/ollama_speed.py <holdout_D.jsonl> <out.json> --models llama3.2:3b qwen3.5:4b
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from uav_backend import conversation as conv, sales as sales_mod, sales_router as router  # noqa: E402
from uav_backend.sales_coaching import COACHING_BRIEF  # noqa: E402

HOST = "http://127.0.0.1:11434"
GEN_CASES = ("How should I open a cold call so they don't hang up on me?",
             "What questions should I ask in a discovery call?",
             "Any tips for giving a product demo to a busy manager?",
             "A prospect keeps saying it's too expensive. How do I handle that?")


def call(path: str, body: dict, timeout: float = 300):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def chat(model: str, messages: list, *, num_predict: int, temperature: float, think) -> dict:
    body = {"model": model, "messages": messages, "stream": True, "keep_alive": "5m",
            "options": {"num_predict": num_predict, "temperature": temperature, "num_ctx": 4096}}
    if think is not None:
        body["think"] = think
    t0, first, parts, final = time.perf_counter(), None, [], {}
    with call("/api/chat", body) as r:
        for line in r:
            obj = json.loads(line)
            piece = obj.get("message", {}).get("content", "")
            if piece and first is None:
                first = time.perf_counter()
            parts.append(piece)
            if obj.get("done"):
                final = obj
    t1 = time.perf_counter()
    ev, evd = final.get("eval_count") or 0, final.get("eval_duration") or 0
    return {"ttft_ms": round(((first or t1) - t0) * 1000), "total_ms": round((t1 - t0) * 1000),
            "prompt_tokens": final.get("prompt_eval_count"),
            "prompt_ms": round((final.get("prompt_eval_duration") or 0) / 1e6),
            "out_tokens": ev, "gen_tok_s": round(ev / (evd / 1e9), 1) if evd else None,
            "load_ms": round((final.get("load_duration") or 0) / 1e6), "text": "".join(parts).strip()}


def gpu() -> str:
    r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def med(rows: list, key: str):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return round(statistics.median(vals)) if vals else None


def bench(model: str, cases: list) -> dict:
    with call("/api/show", {"model": model}) as r:
        info = json.load(r)
    think = False if "thinking" in (info.get("capabilities") or []) else None
    t0 = time.perf_counter()
    warm = chat(model, [{"role": "user", "content": "Say OK."}], num_predict=2, temperature=0, think=think)
    load_s = round(time.perf_counter() - t0, 1)
    with urllib.request.urlopen(HOST + "/api/ps", timeout=10) as r:  # GET: how much of the model sits in VRAM
        ps = next((m for m in json.load(r).get("models", []) if m.get("name") == model), {})
    on_gpu = round(100 * ps.get("size_vram", 0) / ps["size"]) if ps.get("size") else None
    gpu_loaded = gpu()

    routes = []
    for text, groq in cases:
        msgs = [{"role": "system", "content": router._PROMPT},
                {"role": "user", "content": json.dumps({"previous_buyer_utterance": "", "latest_buyer_utterance": text})}]
        r = chat(model, msgs, num_predict=60, temperature=0.2, think=think)
        parsed = router.parse(r["text"])
        r.update({"buyer": text[:80], "groq": groq, "local": parsed[0] if parsed else None, "valid": parsed is not None})
        routes.append(r)
    system = (sales_mod.PERSONA + conv.LANGUAGE_RULES + conv.EMOTION_RULES + "\n"
              + sales_mod.sales_context(enabled=True, persona="sales", stage="open", offer_cut=False, resumed=False,
                                        facts=None) + "\n" + COACHING_BRIEF)
    gens = [dict(chat(model, [{"role": "system", "content": system}, {"role": "user", "content": q}],
                      num_predict=90, temperature=0.6, think=think), question=q) for q in GEN_CASES]
    with call("/api/generate", {"model": model, "keep_alive": 0}) as r:  # unload: give the GPU back at once
        r.read()
    compared = [r for r in routes if r["groq"]]
    return {"model": model, "think": think, "load_s": load_s, "percent_on_gpu": on_gpu, "gpu_while_loaded": gpu_loaded,
            "router": {"n": len(routes), "valid_json": sum(r["valid"] for r in routes),
                       "agree_with_groq": sum(r["local"] == r["groq"] for r in compared), "compared": len(compared),
                       "median_ttft_ms": med(routes, "ttft_ms"), "median_total_ms": med(routes, "total_ms"),
                       "median_prompt_ms": med(routes, "prompt_ms"), "prompt_tokens": med(routes, "prompt_tokens")},
            "reply": {"n": len(gens), "median_ttft_ms": med(gens, "ttft_ms"), "median_total_ms": med(gens, "total_ms"),
                      "median_gen_tok_s": med(gens, "gen_tok_s"), "prompt_tokens": med(gens, "prompt_tokens"),
                      "samples": [{"q": g["question"], "a": g["text"][:300]} for g in gens]},
            "router_rows": [{k: r[k] for k in ("buyer", "groq", "local", "total_ms")} for r in routes]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("holdout_jsonl", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--models", nargs="+", required=True)
    args = ap.parse_args()
    cases = [(r["buyer"], r.get("router")) for r in map(json.loads, args.holdout_jsonl.read_text(encoding="utf-8").splitlines())]
    result = {"gpu_before": gpu(), "models": []}
    for m in args.models:
        res = bench(m, cases)
        result["models"].append(res)
        print(json.dumps({k: res[k] for k in ("model", "load_s", "percent_on_gpu", "gpu_while_loaded", "router")}), flush=True)
        print(json.dumps({"reply": {k: v for k, v in res["reply"].items() if k != "samples"}}), flush=True)
    result["gpu_after"] = gpu()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
