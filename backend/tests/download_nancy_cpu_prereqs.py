"""Bounded HTTP ranges for pinned public model/CPU wheel only."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

ROOT=Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"/"cpu-finetune"
REV=(ROOT/"base-revision.txt").read_text(encoding="utf8").strip()
WHEEL="torch-2.8.0+cpu-cp312-cp312-win_amd64.whl"
PYTORCH="https://download.pytorch.org/whl/cpu/"
MODEL=f"https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/resolve/{REV}/model.safetensors"
SOURCES=(
    (MODEL,ROOT/"base-smollm2"/"model.safetensors",269060552),
    (PYTORCH+WHEEL.replace("+","%2B"),ROOT/WHEEL,619352539),
)

def progress(stage,note,done,total):
    p=ROOT/"download-progress.tmp"
    p.write_text(json.dumps({"stage":stage,"note":note,"step":done,"total":total}),encoding="utf8")
    for _ in range(5):
        try:
            p.replace(ROOT/"progress.json")
            return
        except PermissionError:
            time.sleep(.1)

def part(url,start,stop):
    for _ in range(3):
        try:
            q=Request(url,headers={"Range":f"bytes={start}-{stop-1}","User-Agent":"Mozilla/5.0","Accept-Encoding":"identity"})
            with urlopen(q,timeout=40) as r:
                match=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",r.headers.get("Content-Range",""))
                if r.status!=206 or not match or tuple(map(int,match.groups()[:2]))!=(start,stop-1):
                    raise ValueError("Public host returned a different byte range")
                b=r.read(stop-start+1)
                if len(b)!=stop-start:
                    raise OSError("Partial range")
                return start,b
        except OSError:
            time.sleep(.7)
    raise OSError("Public range failed three times")

def download(url, dest, size):
    if dest.exists() and dest.stat().st_size==size:
        return
    scratch=dest.with_suffix(dest.suffix+".range")
    block=2*1024*1024
    ranges=[(i,min(i+block,size)) for i in range(0,size,block)]
    with scratch.open("wb") as f,ThreadPoolExecutor(max_workers=8) as pool:
        f.truncate(size)
        for n,(start,b) in enumerate(pool.map(lambda t:part(url,*t),ranges),1):
            f.seek(start); f.write(b)
            if n%4==0 or n==len(ranges):
                progress("Downloading public CPU prerequisites",dest.name,n,len(ranges))
                print(f"{dest.name}: {n}/{len(ranges)}",flush=True)
    scratch.replace(dest)

if __name__=="__main__":
    for url,p,size in SOURCES:
        download(url,p,size)
    index=PYTORCH+"torch/"
    with urlopen(index,timeout=30) as r:
        html=r.read(15_000_000).decode()
    match=re.search(r"torch-2\.8\.0(?:\+|%2B)cpu-cp312-cp312-win_amd64\.whl#sha256=([a-f0-9]{64})",html,re.I)
    if not match: raise ValueError("Could not verify the official CPU wheel checksum")
    with SOURCES[1][1].open("rb") as f:
        digest=hashlib.file_digest(f,"sha256").hexdigest()
    if digest!=match[1].lower(): raise ValueError("CPU wheel checksum mismatch")
    progress("Installing CPU prerequisites","Public model and authenticated wheel downloaded.",0,0)
