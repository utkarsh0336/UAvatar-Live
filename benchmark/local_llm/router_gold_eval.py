"""Router accuracy and latency on the sealed gold set (holdouts A-D, 132 turns), through the production
classify() code path. Local Ollama models only; or 'groq-recorded' to score the Groq labels already logged in
the holdout runs (route kind only, turns where the router was actually called).

    python router_gold_eval.py <gold_items.jsonl> <ollama-model|groq-recorded> <full|local> <out.json>
    (ROUTER_URL=http://127.0.0.1:11500 for the router_cls.py server, which speaks the same /api/chat)
"""
from __future__ import annotations

import glob
import json
import os
import statistics
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from uav_backend import sales_router as R  # noqa: E402
from uav_backend.llm import OllamaChat  # noqa: E402

RUNS = "C:/Users/USER/Documents/UAvatar-private/phase2-holdout/"
LATEST = {"A": "*-A-candidate1.jsonl", "B": "*-B-candidate-frozen.jsonl", "C": "*-C-closeout.jsonl",
          "D": "*-D-dataset-heldout.jsonl"}


def groq_recorded(items):
    seen = {}
    for pat in LATEST.values():
        files = sorted(glob.glob(RUNS + pat))
        for line in (Path(files[-1]).read_text(encoding="utf-8").splitlines() if files else []):
            r = json.loads(line)
            seen[f"{r['dialogue']}.{r['turn']}"] = r.get("router")
    rows = [{"id": it["id"], "want": it["route"], "got": seen.get(it["id"])} for it in items]
    called = [r for r in rows if r["got"]]
    ok = sum(r["want"] == r["got"] for r in called)
    return {"compared_route_kind_only": len(called), "correct": ok, "acc": round(ok / len(called), 3) if called else None}, \
        [r for r in called if r["want"] != r["got"]]


def main() -> int:
    gold, model, mode, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
    items = [json.loads(l) for l in Path(gold).read_text(encoding="utf-8").splitlines()]
    if model == "groq-recorded":
        summary, wrong = groq_recorded(items)
    else:
        llm = OllamaChat(os.environ.get("ROUTER_URL", "http://127.0.0.1:11434"), model, timeout_s=60)
        prompt = R._PROMPT if mode == "full" else R.LOCAL_PROMPT
        R.classify(llm, "hello", "", threading.Event(), prompt=prompt)  # load the model before timing
        rows = []
        for it in items:
            route, ms = R.classify(llm, it["text"], it["previous"], threading.Event(), prompt=prompt)
            want = (it["route"], it["card"])
            same_answer = R.decide(route, it["text"], grounded=None) is R.decide(want, it["text"], grounded=None)
            rows.append({"id": it["id"], "want": list(want), "got": list(route) if route else None,
                         "ok": route == want, "kind_ok": bool(route) and route[0] == want[0],
                         "same_answer": same_answer, "ms": round(ms)})
        ms = sorted(r["ms"] for r in rows)
        summary = {"model": model, "prompt": mode, "n": len(rows), "valid": sum(r["got"] is not None for r in rows),
                   "exact_acc": round(sum(r["ok"] for r in rows) / len(rows), 3),
                   "route_kind_acc": round(sum(r["kind_ok"] for r in rows) / len(rows), 3),
                   "same_spoken_answer": round(sum(r["same_answer"] for r in rows) / len(rows), 3),
                   "median_ms": statistics.median(ms), "p90_ms": ms[int(0.9 * (len(ms) - 1))]}
        wrong = [r for r in rows if not r["ok"]]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "wrong": wrong}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
