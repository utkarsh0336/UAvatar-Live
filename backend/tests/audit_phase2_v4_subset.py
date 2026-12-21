"""Local audit of the exact selected v4 data subset. No provider, GPU or live import."""
import argparse
from collections import Counter
from pathlib import Path
import json
import math
import re
import subprocess

from tests.train_sales_skill_probe import words

def rows(p):
    return [json.loads(line) for line in p.read_text(encoding="utf8").splitlines() if line.strip()]

def norm(s):
    s=re.sub(r"^user opens with:\s*", "", s.strip(), flags=re.I)
    return tuple(words(s))

def probe(root):
    train, tests=rows(root/"roleplays.jsonl"),rows(root/"skill_tests.jsonl")
    original_cards=rows(root/"skills_cards.jsonl")
    holdouts=rows(root/"heldout.jsonl")
    facts=rows(root/"fact_candidates.jsonl")
    assert len(original_cards)==8 and all(x["content_status"]=="original_behavior_note_not_product_fact" for x in original_cards)
    assert all(x["approved_for_customer_release"] is False for x in facts)
    assert all(x["split"]=="development" and "fictional" in x["exercise_context"].lower() for x in train)
    assert all(x["split"]=="heldout" for x in tests+holdouts)
    assert {x["id"] for x in train}.isdisjoint(x["id"] for x in tests+holdouts)
    by_skill={}
    counts=Counter()
    seen=set()
    vocabulary=set()
    for scene in train:
        k=scene["skill_id"]
        counts[k]+=1
        bag=by_skill.setdefault(k,Counter())
        for m in scene["messages"]:
            if m["role"]=="user":
                tokens=norm(m["content"])
                seen.add(tokens)
                vocabulary.update(tokens)
                bag.update(tokens)
    assert all(norm(x["input"]) not in seen for x in tests)
    scores=[]
    for row in tests:
        query=Counter(t for t in norm(row["input"]) if t in vocabulary)
        values={}
        for skill, b in by_skill.items():
            denom=b.total()+len(vocabulary)
            values[skill]=math.log(counts[skill]/sum(counts.values()))+sum(n*math.log((b.get(t,0)+1)/denom) for t,n in query.items())
        got=max(sorted(values),key=values.get)
        scores.append((row["id"],row["skill_id"],got))
    top=sum(actual==got for _,actual,got in scores)
    return dict(development_roleplays=len(train), skills=len(by_skill), heldout_skill_cases=len(tests),
                separate_heldout_dialogue_cases=len(holdouts), unapproved_fact_candidates=len(facts),
                no_exact_train_holdout_match=True, learned_router_top1=top, majority_baseline=max(counts.values())/len(train),
                cases=[dict(id=i,expected=e,predicted=g) for i,e,g in scores],
                runtime_enabled=False, note="tiny classifier trial; not avatar or language-model training")

def fixtures(root, ffmpeg):
    out={}
    for case in ("NS-F01","NS-F02","NS-F03"):
        scene=json.loads((root/(case+".json")).read_text(encoding="utf8"))
        trace=rows(root/(case+".labels.jsonl"))
        n=scene["frame_count"]
        assert len(trace)==n and scene["fps"]==25
        assert [v["yaw"] for v in scene["cameras"]]==[0,45]
        assert all(a["frame"]==i and a["time_ms"]==40*i and set(a["projected_xy"])=={"0","45"} for i,a in enumerate(trace))
        assert all(len(a["joints_xyz"])==42 for a in trace)
        decoded={}
        for v in scene["cameras"]:
            mp4=root/(case+"-"+v["file"])
            proc=subprocess.run([str(ffmpeg),"-hide_banner","-nostdin","-v","error","-xerror","-i",str(mp4),
                                 "-map","0:v:0","-progress","pipe:1","-f","null","NUL"],
                               capture_output=True,text=True,timeout=75)
            if proc.returncode: raise ValueError(f"{case} {v['yaw']}: decoder failed")
            frames=[int(x) for x in re.findall(r"^frame=(\d+)",proc.stdout,re.M)]
            assert frames and frames[-1]==n,(case,v["yaw"],frames[-1])
            decoded[str(v["yaw"])]=frames[-1]
        chapter={a["label"]:a["time_ms"] for a in scene.get("chapters",[])}
        sample={"frames_per_view":n,"decoded_frames":decoded,"fps":25,"annotation_ticks_ms":40}
        if case=="NS-F01":
            cut=chapter["Buyer interrupts"]; yield_ms=chapter["Seller yields and settles hands"]
            assert 0 <= yield_ms-cut <= 250 and scene["yield_event_ms"]==cut
            sample["authored_speech_cut_ms"]=cut
            sample["authored_hand_settle_after_cut_ms"]=yield_ms-cut
        elif case=="NS-F02":
            assert scene["yield_event_ms"] is None
            assert chapter["Short buyer backchannel"] < chapter["Seller continues"] < chapter["Buyer takes the floor"]
        elif case=="NS-F03":
            assert chapter["Buyer refuses any follow-up"] < chapter["Seller acknowledges and ends"] < chapter["End / neutral hold"]
        out[case]=sample
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace",type=Path)
    p.add_argument("ffmpeg",type=Path)
    args=p.parse_args()
    evidence={"sales_router_probe":probe(args.workspace), "gesture_qa_only":fixtures(args.workspace,args.ffmpeg),
              "source_real_motion_training":False}
    (args.workspace/"evaluation.json").write_text(json.dumps(evidence,indent=2)+"\n",encoding="utf8")
    print(json.dumps(evidence,indent=2))
if __name__=="__main__":
    main()
