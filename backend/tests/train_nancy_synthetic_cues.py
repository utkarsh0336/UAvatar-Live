"""CPU fit for a synthetic gesture-control probe. Not a human renderer or pose retargeter."""
import json
import os
from pathlib import Path
import numpy as np

ROOT=Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"
SRC=ROOT/"v4-reviewed-subset"
OUT=ROOT/"cpu-finetune"
OUTPUTS=("mouth_open","blink","look_offset","nod","gesture")

def sample(case):
    scene=json.loads((SRC/(case+".json")).read_text(encoding="utf8"))
    if not scene["source"].startswith("original synthetic"):
        raise ValueError("Only original procedural fixtures are eligible for this experiment.")
    trace=[json.loads(x) for x in (SRC/(case+".labels.jsonl")).read_text(encoding="utf8").splitlines()]
    xs=[]; ys=[]
    for i,row in enumerate(trace):
        assert row["frame"]==i and row["time_ms"]==40*i
        sample=row["time_ms"]*scene["guide_sample_rate"]//1000
        active=next((l for l in scene["guide_audio_lines"] if l["start_sample"]<=sample<l["end_sample_exclusive"]),None)
        buyer=float(bool(active and active["role"]=="buyer"))
        seller=float(bool(active and active["role"]=="seller"))
        age=(sample-active["start_sample"])/scene["guide_sample_rate"] if active else 0.
        elapsed=min(1.,age)
        xs.append([1,buyer,seller,buyer*elapsed,seller*elapsed,buyer*(1-elapsed)**2,seller*(1-elapsed)**2])
        ys.append([row["controls"][k] for k in OUTPUTS])
    return np.asarray(xs),np.asarray(ys)
def main():
    source=[sample("NS-F01"),sample("NS-F02")]
    tx=np.vstack([x for x,y in source]); ty=np.vstack([y for x,y in source])
    vx,vy=sample("NS-F03")
    coeff=np.linalg.solve(tx.T@tx+.1*np.eye(tx.shape[1]),tx.T@ty)
    pred=vx@coeff
    err={k:round(float(n),5) for k,n in zip(OUTPUTS,np.sqrt(((pred-vy)**2).mean(axis=0)))}
    base={k:round(float(n),5) for k,n in zip(OUTPUTS,np.sqrt(((ty.mean(axis=0)-vy)**2).mean(axis=0)))}
    result={"train_scenes":["NS-F01","NS-F02"],"test_scene":"NS-F03","train_ticks":len(tx),
            "heldout_ticks":len(vx),"learned_RMSE":err,"constant_RMSE":base,"deployed":False,
            "note":"Five synthetic cue signals only. No portrait animation, hand/body renderer, or real human training."}
    OUT.mkdir(parents=True,exist_ok=True)
    np.savez(OUT/"synthetic-cue-probe.npz",coefficients=coeff)
    (OUT/"gesture-probe-report.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
