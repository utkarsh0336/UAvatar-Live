"""Paired Qwen3-8B smoke evaluation. Local files only; results require blind human grading."""
from argparse import ArgumentParser
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
from random import Random
import time

from tests.nancy_qwen_qlora_smoke import BASE, PIN
from tests.prepare_nancy_full_size_training import SYS, normalized

HOLDOUT = "heldout-do-not-train.jsonl"
SEED = "training-seed.jsonl"


def verified_cases(root):
    manifest = json.loads((root/"preflight.json").read_text(encoding="utf-8"))
    if manifest["base"] != BASE:
        raise ValueError("Unexpected base model.")
    rows = {}
    for name in (HOLDOUT, SEED):
        path = root/name
        if not 0 < path.stat().st_size <= 1_000_000:
            raise ValueError("Unexpected input size.")
        data = path.read_bytes()
        meta = manifest["files"][name]
        if hashlib.sha256(data).hexdigest() != meta["sha256"]:
            raise ValueError("Evaluation input changed.")
        rows[name] = [json.loads(line) for line in data.splitlines() if line.strip()]
        if len(rows[name]) != meta["rows"]:
            raise ValueError("Unexpected input count.")
    prompts = set()
    ids = set()
    for case in rows[HOLDOUT]:
        for key in ("id", "prompt", "rubric", "hard_fail"):
            if not isinstance(case.get(key), str) or not case[key].strip():
                raise ValueError("Incomplete evaluation case.")
        case["prompt"] = re.sub(r"^user opens with:\s*", "", case["prompt"], flags=re.I)
        prompt = normalized(case["prompt"])
        if not prompt or case["id"] in ids or prompt in prompts:
            raise ValueError("Duplicate evaluation case.")
        ids.add(case["id"])
        prompts.add(prompt)
    for row in rows[SEED]:
        if row["id"] in ids or any(m["role"] == "user" and normalized(m["content"]) in prompts
                                  for m in row["messages"]):
            raise ValueError("Training/evaluation overlap.")
    if not 1 <= len(ids) <= 64:
        raise ValueError("Unexpected evaluation case count.")
    return rows[HOLDOUT]


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--prepared-dir", type=Path, required=True)
    p.add_argument("--base-snapshot", type=Path)
    p.add_argument("--adapter", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--execute-local-inference", action="store_true")
    a = p.parse_args()
    rows = verified_cases(a.prepared_dir)
    if not a.execute_local_inference:
        print(json.dumps({"cases_verified": len(rows), "generated": 0, "graded": 0}))
        return
    if not (a.base_snapshot and a.base_snapshot.is_dir() and a.base_snapshot.name == PIN
            and a.adapter and (a.adapter/"adapter_model.safetensors").is_file() and a.out
            and not a.out.exists()):
        p.error("Supply the pinned local base snapshot, adapter and a new private output directory.")
    cfg = json.loads((a.adapter/"adapter_config.json").read_text(encoding="utf-8"))
    if cfg.get("base_model_name_or_path") != BASE or cfg.get("peft_type") != "LORA":
        raise ValueError("Unexpected adapter family or base.")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    if (not torch.cuda.is_available() or torch.cuda.device_count() != 1
            or not torch.cuda.is_bf16_supported()
            or torch.cuda.get_device_properties(0).total_memory < 21*(1<<30)):
        raise SystemExit("This paired runner matches the smoke's single CUDA/BF16 configuration.")
    tok = AutoTokenizer.from_pretrained(a.base_snapshot, local_files_only=True, trust_remote_code=False)
    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                             bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    base = AutoModelForCausalLM.from_pretrained(a.base_snapshot, quantization_config=bnb,
        local_files_only=True, trust_remote_code=False, device_map={"": 0}, use_safetensors=True)
    model = PeftModel.from_pretrained(base, a.adapter, is_trainable=False, local_files_only=True)
    model.eval()
    blinded, key = [], {}
    orders = [("adapter", "base") if i % 2 else ("base", "adapter") for i in range(len(rows))]
    Random(1160).shuffle(orders)
    with torch.inference_mode():
        for case, order in zip(rows, orders):
            msg = [{"role": "system", "content": SYS}, {"role": "user", "content": case["prompt"]}]
            inp = tok.apply_chat_template(msg, tokenize=True, add_generation_prompt=True,
                                          enable_thinking=False, return_dict=True, return_tensors="pt").to("cuda:0")
            replies = {}
            for mode in order:
                with (model.disable_adapter() if mode == "base" else nullcontext()):
                    torch.cuda.synchronize()
                    start = time.perf_counter()
                    generated = model.generate(**inp, do_sample=False, max_new_tokens=128,
                                               pad_token_id=tok.eos_token_id)
                    torch.cuda.synchronize()
                output = generated[0, inp.input_ids.shape[-1]:]
                replies[mode] = {"reply": tok.decode(output, skip_special_tokens=True).strip(),
                                 "generation_ms": round(1000*(time.perf_counter()-start)),
                                 "tokens": len(output)}
            blinded.append({**case, "A": replies[order[0]]["reply"], "B": replies[order[1]]["reply"]})
            key[case["id"]] = {"A": order[0], "B": order[1], "timing": {
                mode: {k: v for k, v in replies[mode].items() if k != "reply"} for mode in order}}
    a.out.mkdir(parents=True, exist_ok=False)
    for name, data in (("blind-review.json", blinded), ("unblind-key.json", key)):
        (a.out/name).write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    print(json.dumps({"paired_cases": len(rows), "graded": 0, "live_latency_measured": False,
                      "base_revision": PIN, "deployed": False}))


if __name__ == "__main__":
    main()

