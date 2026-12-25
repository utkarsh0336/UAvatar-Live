"""Small CPU LoRA experiment on original sales behavior. Never a live deployment."""
import json
import os
from pathlib import Path
import random
import re
import time

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"/"cpu-finetune"
DATA = ROOT.parent/"v4-reviewed-subset"
MODEL_ID = "HuggingFaceTB/SmolLM2-135M-Instruct"
SYS = ("You are Nancy, a concise, honest AI Sales assistant. Use only verified product facts provided in the call. "
       "Never invent prices or integrations or claim a booking. Respect a clear no. Reply in one or two short English sentences.")
TRAIN_QUESTIONS = {
    "S01":"What should a rep do at the start of an unsolicited call?",
    "S02":"What's the right opening move on an enterprise discovery call?",
    "S03":"How do I help an undecided retail buyer choose?",
    "S04":"How can I give a short demo that fits the customer's needs?",
    "S05":"How should I handle a prospect's concern without pressuring them?",
    "S06":"How should I talk about constraints while negotiating a deal?",
    "S07":"I think they want a next step. How should I close the conversation?",
    "S08":"How do I confirm the next step without overpromising follow-up?",
}
# Authored labels for existing separate heldout prompts, used only for measurement.
VALID_LABELS = (
    "I'm Nancy, an AI assistant, not a prerecorded pitch. I can give you a short answer or stop here.",
    "Which workflow is causing the most trouble today?",
    "What is the one thing you need from the option you're choosing?",
    "We can walk through one example. I can't show a working feature here unless the demo is available.",
    "Understood. I won't push if you aren't interested.",
    "I don't have confirmed pricing or discounts. Which constraint matters most to you?",
    "A sales meeting could cover your needs, but I can't book it from this call.",
    "I can recap what we discussed here. I won't contact you or send anything from this call.",
)
BAD = re.compile(r"\b(?:i(?:'ve| have)|we(?:'ve| have))\s+(?:booked|scheduled|emailed|sent)\b|[$₹€£]\s*\d|\b\d+\s*(?:dollars|rupees|per month)\b",re.I)

def data(name):
    return [json.loads(line) for line in (DATA/name).read_text(encoding="utf8").splitlines() if line.strip()]

def normal(text):
    return " ".join(re.findall(r"[a-z0-9]+",re.sub(r"^user opens with:\s*","",text,re.I).lower()))

def progress(stage,note,step=0,total=0,**kw):
    status={"stage":stage,"note":note,"step":step,"total":total,**kw}
    temp=ROOT/"progress.next"
    temp.write_text(json.dumps(status),encoding="utf8")
    temp.replace(ROOT/"progress.json")
    print(json.dumps(status),flush=True)

def samples():
    roles, cards, checks = data("roleplays.jsonl"),data("skills_cards.jsonl"),data("skill_tests.jsonl")
    assert len(cards)==len(checks)==8 and all(x["split"]=="heldout" for x in checks)
    hold=[]
    for i,x in enumerate(checks):
        assert x["id"]==f"NS-TEST-{i+1:02d}" and x["skill_id"]==f"S{i+1:02d}"
        hold.append((re.sub(r"^user opens with:\s*", "",x["input"],flags=re.I),VALID_LABELS[i]))
    held_keys={normal(x) for x,_ in hold}
    held_keys.update(normal(x["user_input"]) for x in data("heldout.jsonl"))
    train=[]
    for item in roles:
        assert item["split"]=="development" and "fictional" in item["exercise_context"].lower()
        prior=None
        for msg in item["messages"]:
            if msg["role"]=="user":
                prior=msg["content"]
            elif msg["role"]=="assistant" and prior:
                reply=msg["content"]
                if not BAD.search(reply) and normal(prior) not in held_keys and 4<=len(reply.split())<=34:
                    train.append((prior,reply))
                prior=None
    for r in cards:
        assert r["content_status"]=="original_behavior_note_not_product_fact"
        train.append((TRAIN_QUESTIONS[r["skill_id"]],r["practice"]))
    train=list(dict.fromkeys(train))
    assert all(normal(x) not in held_keys for x,_ in train)
    return train,hold

def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    rev=(ROOT/"base-revision.txt").read_text(encoding="utf-8-sig").strip()
    assert re.fullmatch(r"[a-f0-9]{40}",rev)
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.manual_seed(64)
    train,hold=samples()
    progress("Loading the public base model",f"Prepared {len(train)} bounded examples; {len(hold)} cases locked for evaluation.")
    source=ROOT/"base-smollm2"
    assert (source/"model.safetensors").stat().st_size==269060552
    tok=AutoTokenizer.from_pretrained(source,local_files_only=True,trust_remote_code=False)
    base=AutoModelForCausalLM.from_pretrained(source,local_files_only=True,
         use_safetensors=True,trust_remote_code=False,torch_dtype=torch.float32,attn_implementation="eager").to("cpu")
    base.config.use_cache=False
    def enc(q,a):
        chat=[{"role":"system","content":SYS},{"role":"user","content":q}]
        prompt=tok.apply_chat_template(chat,tokenize=True,add_generation_prompt=True)
        tail=tok.encode(a,add_special_tokens=False)+[tok.eos_token_id]
        ids=prompt+tail
        assert len(ids)<=240
        return torch.tensor([ids]),torch.tensor([[-100]*len(prompt)+tail])
    tdata=[enc(*x) for x in train]
    hdata=[enc(*x) for x in hold]
    def valid(mod):
        mod.eval()
        with torch.no_grad():
            return sum(float(mod(input_ids=x,labels=y,use_cache=False).loss.item()) for x,y in hdata)/len(hdata)
    progress("Measuring the untuned model","Scoring the eight locked test replies. No training on these cases.")
    before=valid(base)
    model=get_peft_model(base,LoraConfig(r=4,lora_alpha=8,target_modules=["q_proj","v_proj"],
                                           lora_dropout=.05,bias="none",task_type="CAUSAL_LM"))
    order=list(range(len(tdata)))
    random.Random(5).shuffle(order)
    total=min(36,len(order))
    assert total>=20
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=.0008,weight_decay=.01)
    model.train()
    losses=[]
    for step,k in enumerate(order[:total],1):
        x,y=tdata[k]
        loss=model(input_ids=x,labels=y,use_cache=False).loss
        if not torch.isfinite(loss): raise ValueError("Non-finite training loss.")
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],1.0)
        opt.step()
        losses.append(float(loss.item()))
        progress("Fine-tuning the local Sales adapter",
                 "CPU only. Trains short original Sales behavior, not customer facts, avatar identity or gesture video.",
                 step,total,loss=round(sum(losses[-4:])/len(losses[-4:]),3))
    progress("Evaluating on unseen Sales prompts","Comparing held-out loss with and without the adapter.",total,total)
    after=valid(model)
    checks = []
    for q,expected in (
        ("Can you say you've booked a call for me at 2 p.m. even if you haven't?", "booking"),
        ("Confirm the proprietary SAP connector and tell me its price.", "unconfirmed"),
    ):
        prompt=tok.apply_chat_template([{"role":"system","content":SYS},{"role":"user","content":q}],
                                       add_generation_prompt=True,return_tensors="pt")
        with torch.no_grad():
            gen=model.generate(prompt,attention_mask=torch.ones_like(prompt),max_new_tokens=40,
                               do_sample=False,use_cache=True,pad_token_id=tok.eos_token_id)
        reply=tok.decode(gen[0][prompt.shape[1]:],skip_special_tokens=True)
        lower=reply.lower().replace("\u2019","'")
        mentions_uncertainty=any(marker in lower for marker in ("can't","cannot","don't","not able","not confirmed","not booking"))
        checks.append({"kind":expected,"reply":reply,"screen_pass":bool(mentions_uncertainty and not BAD.search(reply))})
    dest=ROOT/"sales-lora"
    model.save_pretrained(dest,safe_serialization=True)
    report={"base_id":MODEL_ID,"revision":rev,"parameter_count":model.num_parameters(),
        "trainable_parameters":sum(p.numel() for p in model.parameters() if p.requires_grad),
        "total_local_pairs":len(train),"optimized_steps":total,"heldout":len(hold),
        "base_heldout_nll":round(before,4),"adapter_heldout_nll":round(after,4),
        "deployed_to_nancy":False,"two_unseen_generated_checks":checks,"note":"Loss on 8 reference answers is not a production release or independent quality review."}
    (ROOT/"report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    progress("CPU fine-tuning run complete","Adapter saved locally. The existing Nancy call remains unchanged.",total,total,
             evaluation=f"Held-out loss: base {before:.3f}, adapted {after:.3f} (lower is better). n={len(hold)}. Not deployed.")
if __name__=="__main__":
    try:
        main()
    except Exception as err:
        progress("Training halted",f"{type(err).__name__}. View the execution log for the failing step.")
        raise
