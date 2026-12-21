"""Fit a semantic Sales move head offline; do not send any buyer data to a model API."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from phase2_offline_training import CRITICAL, SKILLS, lines, tokens, verify_train


EXPECTED = {"model.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
            "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"}


def normalized(x):
    return x / np.maximum(1e-8, np.linalg.norm(x, axis=-1, keepdims=True))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("dev", type=Path)
    p.add_argument("eval", type=Path)
    p.add_argument("encoder", type=Path)
    p.add_argument("out", type=Path)
    a=p.parse_args()
    for name,digest in EXPECTED.items():
        if hashlib.sha256((a.encoder/name).read_bytes()).hexdigest()!=digest:
            raise ValueError(f"pinned encoder file mismatch: {name}")
    t=Tokenizer.from_file(str(a.encoder/"tokenizer.json"))
    t.enable_padding()
    t.enable_truncation(max_length=128)
    o=ort.SessionOptions()
    o.intra_op_num_threads=4
    o.inter_op_num_threads=1
    s=ort.InferenceSession(str(a.encoder/"model.onnx"),sess_options=o,providers=["CPUExecutionProvider"])

    def encode(texts):
        batch=t.encode_batch(texts)
        mask=np.asarray([x.attention_mask for x in batch],dtype=np.int64)
        inputs={"input_ids":np.asarray([x.ids for x in batch],dtype=np.int64),"attention_mask":mask,
                "token_type_ids":np.asarray([x.type_ids for x in batch],dtype=np.int64)}
        h=s.run(None,inputs)[0]
        return normalized((h*mask[...,None]).sum(axis=1)/np.maximum(mask.sum(axis=1,keepdims=True),1))

    train=lines(a.dev)
    verify_train(train)
    labels=sorted(SKILLS)
    text=[r["messages"][0]["content"] for r in train]
    X=encode(text)
    Y=np.asarray([[float(l==r["skill"]) for l in labels] for r in train])
    # Kernel form of ridge: stable with a small number of examples and many features.
    W=X.T@np.linalg.solve(X@X.T+.7*np.eye(len(X)),Y)
    a.out.mkdir(exist_ok=True,parents=True)
    np.savez_compressed(a.out/"sales_move_head_offline_candidate.npz", weights=W, labels=np.asarray(labels))

    held=lines(a.eval)
    key={tuple(tokens(x)) for x in text}
    if any(r["split"]!="heldout" or tuple(tokens(r["user_input"])) in key for r in held):
        raise ValueError("no probe is permitted in fit inputs")
    scored=[]
    for r,values in zip(held,encode([r["user_input"] for r in held])@W):
        top,second=np.argsort(values)[-2:][::-1]
        label=labels[top] if values[top]>=.12 and values[top]-values[second]>=.025 else None
        scored.append({"case":r["id"],"expected":r["skill"],"candidate":label})
    correct=sum(x["expected"]==x["candidate"] for x in scored)
    routed=sum(x["candidate"] is not None for x in scored)
    critical=sum(x["expected"] in CRITICAL and x["candidate"] not in (None,x["expected"]) for x in scored)
    result={"train_examples":len(train),"regression_examples":len(held),"correct":correct,"routed":routed,
            "critical_misroutes":critical,"candidate_gate_pass":bool(held and correct/len(held)>=.75 and
                routed/len(held)>=.80 and critical==0),"deployed":False,
            "scope":"small supervised action head; this previously seen regression does not certify reply quality or a generative fine-tune"}
    (a.out/"semantic_sales_report.json").write_text(json.dumps({**result,"cases":scored},indent=2))
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
