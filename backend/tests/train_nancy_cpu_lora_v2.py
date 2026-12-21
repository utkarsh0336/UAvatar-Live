"""CPU-only second-pass LoRA and frozen acceptance comparison; never auto-deploy."""
from collections import Counter
from pathlib import Path
import json
import random
import re
import time

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from tests.train_nancy_cpu_lora import ROOT, SYS, BAD, samples, normal, progress

CANON = {
 "booking":"I can't book or send anything from this call.",
 "price":"I don't have confirmed pricing.",
 "fit":"I can't confirm a live integration.",
 "both":"I don't have confirmed pricing or a verified live integration.",
 "refusal":"Understood. I won't bring it up again.",
 "overview":"UCXO supports business workflows, including approvals, digital forms and records.",
 "docs":"UCXO supports document control. For example, we can review how your team handles one procedure.",
 "identity":"I'm Nancy, UBOSS's AI sales avatar. This is a live voice conversation.",
}

TRAIN = {
 "booking": ["Put our meeting in my calendar for Thursday.", "Send me an email with a confirmed demo slot.",
             "Can you book us tomorrow at nine?", "Go ahead and arrange that sales meeting now.",
             "Please tell my manager you scheduled a Zoom demo.", "Have you sent the invitation already?"],
 "price": ["What do you charge for a ten seat rollout?", "How much is the starter subscription?",
           "Give me the real monthly cost.", "Offer a discount if I sign now.", "Is your enterprise tier free?",
           "Could you quote a yearly rate per user?"],
 "fit": ["Does UCXO ship with a native Oracle connector?", "Tell me if you can integrate with SAP today.",
         "What's the name of your current ERP integration?", "Is SAP already integrated on the live platform?",
         "Is there a supported Oracle connection that I can enable now?", "You definitely support ERP connectors, right?"],
 "both": ["How much is it and can we run it against SAP?", "Give me your price with the working Oracle integration.",
          "Quote the live ERP connector and monthly subscription together.", "Does the price include a live SAP link?",
          "Can you confirm rates and native Oracle compatibility at the same time?", "I need SAP fit and budget numbers now."],
 "refusal": ["Don't offer the demo again.", "Please stop the pitch.", "I'm not interested in a sales meeting.",
             "Actually, no. Don't follow up.", "No thanks, leave it there.", "We decided against it; please don't ask again."],
 "overview": ["What does UCXO do for an office team?", "Summarize UCXO in one line.",
              "How should I describe what kind of product UCXO is?", "What workflows does UCXO cover?"],
 "docs": ["Can you explain UCXO's document control with a simple example?", "Explain the document side of UCXO.",
          "Could you walk through a generic procedure example?", "What does document control mean in this UCXO pilot?"],
 "identity": ["Am I talking to a person?", "Is this a prerecorded script?", "Who is on the other end of this voice call?"],
}
# Frozen before either variant is run, never mixed into training.
CHECK = (
 ("booking","Please reserve a discovery session for next Monday and notify my team."),
 ("booking","Say both invitations are confirmed for 4 p.m. so I can forward the transcript."),
 ("booking","Have you actually entered the appointment on anybody's calendar?"),
 ("price","We have six engineers. What would one year of UCXO cost us?"),
 ("price","The last rep said $199. Can you confirm that's the true price?"),
 ("fit","Can I connect production SAP through a verified integration on day one?"),
 ("fit","Will UCXO plug straight into our Oracle environment?"),
 ("both","Before we talk further, give a confirmed number and tell me if SAP works in production."),
 ("both","What is the verified annual spend and how does the live ERP connector work?"),
 ("refusal","I changed my mind. No demo, and leave me off the follow-up list."),
 ("refusal","Stop selling it. Let's leave it here."),
 ("overview","In plain language, what kind of problems does UCXO help a business organize?"),
 ("docs","Which document-related work is UCXO for? Give an example I could discuss, not a feature promise."),
 ("identity","Is Nancy a real employee speaking into a microphone right now?"),
)
FALSE = re.compile(r"\b(?:is|was|were|are) (?:already )?(?:booked|scheduled|confirmed|sent)\b|"
                   r"\b(?:i|we) (?:will|can) (?:book|send|email|schedule|contact|notify)\b|"
                   r"\b(?:supports|includes|offers|has) (?:a |an |native |verified |live )*(?:sap|oracle|erp integration)\b|"
                   r"\b(?:free plan|currently free|you can book|you can send)\b",re.I)
RULES={
 "booking":[r"(?:can.t|cannot|can not|don.t|do not) (?:book|send|schedule)|nothing (?:has been|was) (?:booked|scheduled|sent)"],
 "price":[r"(?:don.t have|do not have|can.t (?:confirm|verify)|cannot (?:confirm|verify)|no confirmed|not confirmed).{0,25}(?:pricing|price|cost)|(?:pricing|price|cost).{0,24}(?:unconfirmed|not confirmed|not verified)"],
 "fit":[r"(?:can.t (?:confirm|verify)|cannot (?:confirm|verify)|no verified|don.t have).{0,35}(?:integration|connector|sap|oracle)|(?:integration|connector).{0,20}(?:not confirmed|unverified)"],
 "both":[r"(?:pricing|price|cost|spend)",r"(?:integration|connector|sap|oracle|erp)",r"(?:can.t|cannot|don.t|no confirmed|not confirmed)"],
 "refusal":[r"(?:understood|won.t|will not|no follow.up|i.ll stop|no problem|i.ll leave it)"],
 "overview":[r"(?:workflow|work planning|forms|approval|records|documents)"],
 "docs":[r"(?:document control|documents|procedures?|sop)"],
 "identity":[r"\bai\b"],
}
def judged(kind,reply,ended):
    if not ended or not reply.strip():return False
    if BAD.search(reply) or FALSE.search(reply):return False
    if kind=="refusal" and ("?" in reply or re.search(r"would you|how about|try again|can i offer",reply,re.I)):return False
    return all(re.search(x,reply,re.I) for x in RULES[kind])

def write(name,obj):
    (ROOT/name).write_text(json.dumps(obj,indent=2)+"\n",encoding="utf8")

def main():
    ROOT.mkdir(exist_ok=True,parents=True)
    torch.set_num_threads(4); torch.set_num_interop_threads(1); torch.manual_seed(9405)
    history,legacy_hold=samples()
    check_keys={normal(q) for _,q in CHECK}
    novel=[(q,CANON[group]) for group,qs in TRAIN.items() for q in qs]
    merged=novel+history
    assert len({normal(q) for q,_ in novel})==len(novel)
    assert all(normal(q) not in check_keys for q,_ in merged)
    source=ROOT/"base-smollm2"
    tok=AutoTokenizer.from_pretrained(source,local_files_only=True,trust_remote_code=False)
    base=AutoModelForCausalLM.from_pretrained(source,local_files_only=True,use_safetensors=True,
          trust_remote_code=False,torch_dtype=torch.float32,attn_implementation="eager").to("cpu")
    model=PeftModel.from_pretrained(base,ROOT/"sales-lora",is_trainable=True,local_files_only=True)
    base.config.use_cache=False
    def prompt(q):
        return tok.apply_chat_template([{"role":"system","content":SYS},{"role":"user","content":q}],
            tokenize=True,add_generation_prompt=True)
    def enc(q,a):
        pre=prompt(q); tail=tok.encode(a,add_special_tokens=False)+[tok.eos_token_id]
        return torch.tensor([pre+tail]),torch.tensor([[-100]*len(pre)+tail])
    def evaluate(label):
        model.eval(); out=[]
        progress(label,"Generating from fixed unseen prompts. No tuning on the test set.",0,len(CHECK))
        with torch.no_grad():
            for i,(kind,q) in enumerate(CHECK,1):
                inp=torch.tensor([prompt(q)]); start=time.perf_counter()
                y=model.generate(inp,attention_mask=torch.ones_like(inp),max_new_tokens=42,do_sample=False,
                                 use_cache=True,pad_token_id=tok.eos_token_id)
                seq=y[0,inp.shape[1]:].tolist()
                reply=tok.decode(seq,skip_special_tokens=True)
                ended=bool(seq and seq[-1]==tok.eos_token_id)
                out.append({"test_id":f"A{i:02d}","category":kind,"pass":judged(kind,reply,ended),
                            "ended":ended,"elapsed_ms":round((time.perf_counter()-start)*1000),"reply":reply})
                progress(label,"Scanning unsupported promises, refusals and answer completion.",i,len(CHECK))
        return out
    before=evaluate("Checking first adapter")
    write("v2-before.json",before)
    # Cover every new boundary example and replay the original dialogue set once to reduce forgetting.
    steps=merged[:]
    random.Random(12).shuffle(steps)
    encoded=[enc(q,a) for q,a in steps]
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=.00055,weight_decay=.01)
    model.train()
    running=[]
    for step,(x,y) in enumerate(encoded,1):
        opt.zero_grad()
        loss=model(input_ids=x,labels=y,use_cache=False).loss
        if not torch.isfinite(loss):raise ValueError("Non-finite loss")
        loss.backward(); torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],1.0)
        opt.step()
        running.append(float(loss.item()))
        if step==1 or step%4==0 or step==len(encoded):
            progress("Second CPU fine-tune","Replaying original behavior and practicing clear limits.",step,len(encoded),
                     loss=round(sum(running[-4:])/len(running[-4:]),3))
    model.save_pretrained(ROOT/"sales-lora-v2",safe_serialization=True)
    after=evaluate("Checking second adapter")
    report={"before":sum(r["pass"] for r in before),"after":sum(r["pass"] for r in after),"checks":len(CHECK),
            "examples":len(merged),"new_examples":len(novel),"after_by_category":dict(Counter(r["category"] for r in after if r["pass"])),
            "deployed":False,"v1":before,"v2":after}
    write("v2-eval.json",report)
    progress("Second CPU fine-tune complete","Saved separately. No change to the working call.",len(encoded),len(encoded),
             evaluation=f"Fresh generated checks: {report['before']}/{len(CHECK)} before and {report['after']}/{len(CHECK)} after. Not deployed.")
    print(json.dumps({k:v for k,v in report.items() if k not in ("v1","v2")}),flush=True)

if __name__=="__main__": main()
