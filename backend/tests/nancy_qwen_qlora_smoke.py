"""Bounded Qwen3-8B adapter smoke. No cloud provisioning, uploads, or deployment."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import time

BASE="Qwen/Qwen3-8B"
PIN="b968826d9c46dd6066d109eabc6255188de91218"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepared-dir",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--max-steps",type=int,default=20)
    p.add_argument("--seconds",type=int,default=1800,help="Optimizer cap only; owner separately controls Pod lifetime.")
    p.add_argument("--execute-approved-smoke",action="store_true")
    a=p.parse_args()
    if not a.execute_approved_smoke:
        p.error("No execution without separate authorization and intentional launch.")
    if not (1<=a.max_steps<=30 and 30<=a.seconds<=2100 and not a.out.exists()):
        p.error("Outside smoke limits or output already exists.")
    root=a.prepared_dir
    manifest=json.loads((root/"tokenizer-check.json").read_text(encoding="utf8"))
    f=root/"tokenized-train-seed.jsonl"
    if f.stat().st_size>1_000_000:raise ValueError("Bundle outside approved smoke scope")
    raw=f.read_bytes()
    if (manifest["base"]!=BASE or manifest["revision"]!=PIN or
        hashlib.sha256(raw).hexdigest()!=manifest["tokenized_sha256"]):
        raise ValueError("Unexpected base or tokenized bundle")
    rows=[json.loads(l) for l in raw.splitlines() if l]
    if not 1<=len(rows)<=64:raise ValueError("Only the bounded synthetic seed is allowed")
    for row in rows:
        x,y=row["input_ids"],row["labels"]
        if not (len(x)==len(y)<=1024 and -100 in y and any(t>=0 for t in y)
                and all(t==-100 or t==i for i,t in zip(x,y))):
            raise ValueError("Malformed assistant-only loss mask")

    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    if not torch.cuda.is_available() or torch.cuda.device_count()!=1:
        raise SystemExit("This smoke uses exactly one CUDA GPU.")
    device=torch.cuda.get_device_properties(0)
    if device.total_memory<21*(1<<30) or not torch.cuda.is_bf16_supported():
        raise SystemExit("GPU does not meet the bounded test's memory or precision requirements.")
    torch.manual_seed(1160)
    random.Random(1160).shuffle(rows)
    quant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",
                            bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.bfloat16)
    base=AutoModelForCausalLM.from_pretrained(BASE,revision=PIN,device_map={"":0},
           quantization_config=quant,use_safetensors=True,trust_remote_code=False,
           local_files_only=True)
    base.config.use_cache=False
    base=prepare_model_for_kbit_training(base,use_gradient_checkpointing=True,
                                       gradient_checkpointing_kwargs={"use_reentrant":False})
    model=get_peft_model(base,LoraConfig(r=8,lora_alpha=16,lora_dropout=.05,
                         target_modules=["q_proj","k_proj","v_proj","o_proj"],
                         task_type="CAUSAL_LM"))
    group=[x for x in model.parameters() if x.requires_grad]
    opt=torch.optim.AdamW(group,lr=1e-4)
    steps=0; last=None; start=time.monotonic()
    model.train()
    for row in rows[:a.max_steps]:
        if time.monotonic()-start>=a.seconds:break
        opt.zero_grad(set_to_none=True)
        inp=torch.tensor([row["input_ids"]],device="cuda")
        labels=torch.tensor([row["labels"]],device="cuda")
        loss=model(input_ids=inp,labels=labels,attention_mask=torch.ones_like(inp)).loss
        if not torch.isfinite(loss):raise RuntimeError("Non-finite training loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(group,1.)
        opt.step()
        steps+=1;last=float(loss.item())
    if steps==0: raise RuntimeError("No completed update; nothing to save")
    a.out.mkdir(parents=True,exist_ok=False)
    model.save_pretrained(a.out/"adapter",safe_serialization=True)
    report={"base":BASE,"revision":PIN,"steps":steps,"last_loss":last,
            "peak_gpu_allocated_gib":round(torch.cuda.max_memory_allocated()/(1<<30),3),
            "loss_time_seconds":round(time.monotonic()-start,2),"evaluation_passed":False,
            "deployed":False}
    (a.out/"smoke.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(json.dumps(report))
if __name__=="__main__":main()
