"""Offline Qwen tokenizer check. Builds assistant-only rows locally without loading model weights."""
import hashlib
import json
import os
from pathlib import Path
import re
from transformers import AutoTokenizer

ROOT=Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"/"qwen-sales-preflight"
BASE="Qwen/Qwen3-8B"
MAX_TOKENS=1024

def file_sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    revision=(ROOT/"base-revision.txt").read_text(encoding="utf8").strip()
    if not re.fullmatch("[0-9a-f]{40}",revision): raise ValueError("Unpinned public tokenizer")
    manifest=json.loads((ROOT/"preflight.json").read_text(encoding="utf8"))
    for n in ("training-seed.jsonl","heldout-do-not-train.jsonl"):
        if file_sha(ROOT/n)!=manifest["files"][n]["sha256"]:raise ValueError("Prepared data changed")
    tok=AutoTokenizer.from_pretrained(ROOT/"public-tokenizer",local_files_only=True,trust_remote_code=False)
    eos=tok.eos_token_id
    if eos is None:raise ValueError("Missing stop token")
    out=[]
    train=[json.loads(l) for l in (ROOT/"training-seed.jsonl").read_text(encoding="utf8").splitlines() if l]
    for row in train:
        for i,msg in enumerate(row["messages"]):
            if msg["role"]!="assistant":
                continue
            prompt=tok.apply_chat_template(row["messages"][:i],tokenize=True,
                            add_generation_prompt=True,enable_thinking=False)
            tail=tok.encode(msg["content"],add_special_tokens=False)+[eos]
            if not prompt or len(tail)<2 or len(prompt)+len(tail)>MAX_TOKENS:
                raise ValueError("Example would be truncated or has no answer")
            if eos in tail[:-1]:
                raise ValueError("Unexpected stop marker in target")
            out.append({"group":row["group"],"input_ids":prompt+tail,"labels":[-100]*len(prompt)+tail})
    if len(out)!=manifest["assistant_turns"]: raise ValueError("Turn count mismatch")
    q=ROOT/"tokenized-train-seed.jsonl"
    q.write_text("".join(json.dumps(x,separators=(",",":"))+"\n" for x in out),encoding="utf8")
    r={"base":BASE,"revision":revision,"assistant_only_examples":len(out),"max_tokens":max(len(x["input_ids"]) for x in out),
       "cap_tokens":MAX_TOKENS,"truncated":0,"evaluation_prompts_kept_separate":manifest["heldout_prompts"],
       "tokenized_sha256":file_sha(q),"weight_files_loaded":False,"gpu_started":False,
       "paid_execution_authorized":False}
    (ROOT/"tokenizer-check.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf8")
    print(json.dumps(r))
if __name__=="__main__":main()
