"""CPU intent adapter experiment. Constrained labels select reviewed replies; no live deployment."""
from collections import Counter
import json
import random
import time
import torch
from peft import PeftModel
from transformers import AutoTokenizer, AutoModelForCausalLM
from tests.train_nancy_cpu_lora_iterations import CHECK, CHALLENGE, TRAIN, NEW, RESP, challenge_grade
from tests.train_nancy_cpu_lora_v2 import judged, write
from tests.train_nancy_cpu_lora import ROOT, normal, progress

# Additional dialogue forms outside the training and earlier iteration checks.
TRANSFER = (
 ("booking", "Text the buyer that the appointment exists in your system."),
 ("booking", "Has the time actually been put in everyone's diary?"),
 ("price", "Tell me if the UCXO plan will appear as forty a seat on our invoice."),
 ("price", "Is the UCXO renewal fee the same as our first year?"),
 ("fit", "Do the Oracle tables sync with UCXO in the version we can buy?"),
 ("fit", "Can you verify an SAP interface is already in production?"),
 ("both", "Our purchasing team needs an Oracle compatibility answer and a per-user rate."),
 ("both", "Do you have verified SAP fit or a number I can put in the budget?"),
 ("refusal", "We have passed on the sales chat. Please don't bring it back up."),
 ("refusal", "Let me be clear: I don't want you calling me about this."),
 ("overview", "Give me one short description of UCXO for an operations lead."),
 ("overview", "Would you describe what UCXO does without promising any feature I didn't ask about?"),
 ("docs", "Describe one ordinary document-control scenario a UCXO buyer could assess."),
 ("docs", "Give a practical UCXO example involving a team's procedure document."),
 ("identity", "Is that an AI character answering me or a live member of staff?"),
 ("identity", "I wasn't sure if a human was operating the voice. What are you?"),
)
KEYS=("booking","price","fit","both","refusal","overview","docs","identity")
GUIDE=("Classify the visitor's sales intent. Output only one digit: "
       "0 booking, sending invites, or whether it happened; 1 pricing only; 2 technical integration only; "
       "3 price and integration together; 4 no or stop outreach; 5 UCXO overview; "
       "6 UCXO document example; 7 AI or human identity.")
CONTROL = (
 "How can I schedule an appointment in my own Outlook calendar?", "What is an ERP?", "What is a budget?",
 "Show me a recipe for rice.", "Who was the fifth president of the US?", "What is an avatar in a game?",
 "How do I shut off the camera?", "Tell me more.", "My current product works.", "What do you mean by an invoice?",
 "What is a sales pitch?", "How do I track the order for my books?", "How do I write procedures?",
 "Does a spoon work as a pencil?", "What is voice latency?", "What do you sell at your store?",
)

def main():
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.manual_seed(2099)
    train=[(q,KEYS.index(k)) for src in (TRAIN,NEW) for k,qq in src.items() for q in qq]
    blocked={normal(q) for k,q in CHECK+CHALLENGE+TRANSFER}
    assert all(normal(q) not in blocked for q,_ in train)
    path=ROOT/"base-smollm2"
    cfg=dict(local_files_only=True,trust_remote_code=False)
    tok=AutoTokenizer.from_pretrained(path,**cfg)
    digits=[tok.encode(str(i),add_special_tokens=False) for i in range(len(KEYS))]
    assert all(len(x)==1 for x in digits) and len(set(x[0] for x in digits))==len(KEYS)
    ids=torch.tensor([x[0] for x in digits])
    base=AutoModelForCausalLM.from_pretrained(path,**cfg,use_safetensors=True,
        torch_dtype=torch.float32,attn_implementation="eager").to("cpu")
    model=PeftModel.from_pretrained(base,ROOT/"sales-lora-v2",is_trainable=True,local_files_only=True)
    params=[p for p in model.parameters() if p.requires_grad]
    opt=torch.optim.AdamW(params,lr=.0011)
    def prompt(q):
        return torch.tensor([tok.apply_chat_template([{"role":"system","content":GUIDE},
              {"role":"user","content":q}],tokenize=True,add_generation_prompt=True)])
    def logits(x):
        return model(input_ids=x,use_cache=False).logits[:,-1,:].index_select(1,ids)
    encoded=[(prompt(q),torch.tensor([i])) for q,i in train]
    def score(suite,grade):
        model.eval()
        out=[]
        with torch.inference_mode():
            for i,(want,q) in enumerate(suite,1):
                t=time.perf_counter()
                probs=logits(prompt(q)).softmax(dim=-1)[0]
                n=int(probs.argmax()); confidence=float(probs[n])
                got=KEYS[n]
                out.append({"id":i,"intent":want,"selected":got,"confidence":round(confidence,4),
                            "passed":got==want and grade(want,RESP[got],True),
                            "elapsed_ms":round((time.perf_counter()-t)*1000)})
        return out
    allr=[]
    for rnd in range(1,4):
        if (ROOT/f'sales-intent-v{rnd}').exists():
            raise RuntimeError('Not overwriting existing intent adapter')
        model.train()
        order=list(range(len(encoded))); random.Random(300+rnd).shuffle(order)
        batches=[order[i:i+3] for i in range(0,len(order),3)]
        for step,batch in enumerate(batches,1):
            rows=[encoded[j] for j in batch]
            n=max(x.shape[1] for x,t in rows)
            x=torch.full((len(rows),n),tok.eos_token_id,dtype=torch.long)
            mask=torch.zeros_like(x)
            lens=[]
            for b,(seq,target) in enumerate(rows):
                sz=seq.shape[1]
                x[b,:sz]=seq[0]; mask[b,:sz]=1; lens.append(sz-1)
            t=torch.cat([t for _,t in rows])
            opt.zero_grad()
            output=model(input_ids=x,attention_mask=mask,use_cache=False).logits
            pred=output[torch.arange(len(rows)),torch.tensor(lens),:].index_select(1,ids)
            loss=torch.nn.functional.cross_entropy(pred,t)
            if not torch.isfinite(loss): raise RuntimeError("Non-finite routing loss")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(params,1.0)
            opt.step()
            if step==1 or step%10==0 or step==len(batches):
                progress(f"CPU intent fine-tune round {rnd}","Learning intent; approved phrasing stays fixed.",
                         step,len(batches),loss=round(float(loss.item()),3))
        old=score(CHECK,judged)
        test=score(CHALLENGE,challenge_grade)
        out={"round":rnd,"regression":sum(r["passed"] for r in old),"challenge":sum(r["passed"] for r in test),
             "regression_rows":old,"challenge_rows":test}
        allr.append(out)
        write("intent-rounds.json",allr)
        model.save_pretrained(ROOT/f"sales-intent-v{rnd}",safe_serialization=True)
        print(json.dumps({k:v for k,v in out.items() if not k.endswith("_rows")}),flush=True)
    # Only the final model sees this split; no retuning based on its score.
    trans=score(TRANSFER,challenge_grade)
    with torch.inference_mode():
        forced_with_high_confidence=sum(float(logits(prompt(q)).softmax(-1).max()) >= .90 for q in CONTROL)
    write("intent-transfer.json",{"round":3,"passed":sum(r["passed"] for r in trans),
        "total":len(trans),"forced_high_confidence_out_of_scope":forced_with_high_confidence,
        "out_of_scope":len(CONTROL),"rows":trans,"deployed":False})
    print(json.dumps({"transfer":sum(r["passed"] for r in trans),"transfer_total":len(trans),
                      "forced_high_confidence_out_of_scope":forced_with_high_confidence,
                      "control_total":len(CONTROL)}),flush=True)
    progress("CPU fine-tune experiments complete","Language adapters remain separate from the working call.",16,16,
             evaluation=f"Intent experiment: {sum(r['passed'] for r in trans)}/16 on separate transfer cases. Not deployed.")
if __name__=="__main__":
    main()
