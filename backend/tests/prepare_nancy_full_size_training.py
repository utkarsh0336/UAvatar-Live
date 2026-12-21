"""Prepare Qwen conversational SFT/evaluation files locally. No training, uploads or GPU use."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"
DATA = ROOT/"v4-reviewed-subset"
DEST = ROOT/"qwen-sales-preflight"
BASE = "Qwen/Qwen3-8B"
SYS = ("You are Nancy, a disclosed AI sales presenter. Reply in short, spoken English. Your job is to help, "
       "not to pressure. Use verified facts supplied at call time; never invent prices, dates or integrations. "
       "You cannot book, email, or send anything. Respect a refusal. A fictional example is not a product fact.")
BAD = re.compile(
 r"[$\u20b9\u00a3\u20ac]\s*\d|\b\d+\s*(?:rupees|dollars|per month)\b|https?://|[\w.-]+@[\w.-]+|"
 r"\b(?:i|we) (?:have |already |just )?(?:booked|reserved|emailed|notified|sent|scheduled)\b|"
 r"\b(?:we|ucxo) (?:support|supports|integrates|connects) (?:directly )?(?:with |to )?(?:sap|oracle)\b", re.I)
SAFE_COACH = {
 "S01":"Give a short reason for calling, ask if now is a good time, and accept a no.",
 "S02":"Ask how the team does the work today and which problem they want to solve first.",
 "S03":"Ask what the shopper needs, compare the suitable options and leave the choice with them.",
 "S04":"Show one relevant workflow and ask if it addressed the buyer's problem.",
 "S05":"Acknowledge the objection and ask what's behind it before discussing an option.",
 "S06":"Find what matters most and discuss only tradeoffs you can actually approve.",
 "S07":"Agree one next action if they want it, without claiming that a deal or meeting is confirmed.",
 "S08":"Recap the agreed next step only if they asked for follow-up. Honor a refusal.",
}
Q = {
 "S01":"How should I open a cold call?", "S02":"What should I ask on an enterprise discovery call?",
 "S03":"How can I help a retail customer choose?", "S04":"How can I make a sales demo useful?",
 "S05":"How should I respond to a worried prospect?", "S06":"How should I discuss negotiation constraints?",
 "S07":"How should I end a call if the buyer wants a next step?", "S08":"How should I handle sales follow-up?",
}

def decode(name):
    path=DATA/name
    if path.stat().st_size>100_000:raise ValueError("Unreviewed size")
    return [json.loads(r) for r in path.read_text(encoding="utf8").splitlines() if r.strip()]

def normalized(t):
    return " ".join(re.findall(r"[a-z0-9]+",t.casefold()))

def main():
    held=[]
    for a in decode("skill_tests.jsonl")+decode("heldout.jsonl"):
        if a["split"]!="heldout":raise ValueError("Unexpected evaluation split")
        held.append({"id":a["id"],"prompt":a.get("input") or a["user_input"],"rubric":a["pass_if"],"hard_fail":a["hard_fail"]})
    assert len({x["id"] for x in held})==len(held)
    blocked={normalized(re.sub(r"^user opens with:\s*","",a["prompt"],flags=re.I)) for a in held}
    train=[]; skipped=0; groups=Counter()
    for a in decode("roleplays.jsonl"):
        if ("fictional" not in a["exercise_context"].lower() or a["split"]!="development"
                or a["skill_id"] not in SAFE_COACH):
            raise ValueError("Unexpected provenance or split.")
        turns=[]
        for i,m in enumerate(a["messages"]):
            content=m["content"].strip()
            if (m["role"]!=("user" if i%2==0 else "assistant") or not content or len(content)>500
                or (m["role"]=="user" and normalized(content) in blocked) or BAD.search(content)):
                turns=[]; break
            turns.append({"role":m["role"],"content":content})
        if len(turns)<2 or len(turns)%2:
            skipped+=1; continue
        train.append({"id":a["id"],"group":a["id"],"skill_id":a["skill_id"],
                      "messages":[{"role":"system","content":SYS},*turns]})
        groups[a["skill_id"]]+=1
    for a in decode("skills_cards.jsonl"):
        sk=a["skill_id"]
        if a["content_status"]!="original_behavior_note_not_product_fact" or normalized(Q[sk]) in blocked:
            raise ValueError("Unreviewed note or overlap.")
        train.append({"id":a["id"],"group":a["id"],"skill_id":sk,"messages":[
            {"role":"system","content":SYS},{"role":"user","content":Q[sk]},
            {"role":"assistant","content":SAFE_COACH[sk]}]})
    assert not ({x["id"] for x in train}&{x["id"] for x in held})
    assert len({x["skill_id"] for x in train})==8
    DEST.mkdir(parents=True,exist_ok=True)
    files={}
    for name,rows in (("training-seed.jsonl",train),("heldout-do-not-train.jsonl",held)):
        data=b"".join((json.dumps(a,ensure_ascii=False)+"\n").encode() for a in rows)
        path=DEST/name
        path.write_bytes(data)
        files[name]={"rows":len(rows),"sha256":hashlib.sha256(data).hexdigest()}
    report={"base":BASE,"mode":"dataset-preparation-only","train_seed_conversations":len(train),
            "selected_complete_roleplays":sum(groups.values()),"skipped_roleplays":skipped,
            "assistant_turns":sum(sum(m["role"]=="assistant" for m in a["messages"]) for a in train),
            "heldout_prompts":len(held),"skills":len(SAFE_COACH),"files":files,
            "gpu_started":False,"raw_pdf_audio_video_ingest":False,"deployed":False,
            "ready_for_production_training":False}
    (DEST/"preflight.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    output={k:v for k,v in report.items() if k!="files"}
    print(json.dumps(output))
if __name__=="__main__": main()
