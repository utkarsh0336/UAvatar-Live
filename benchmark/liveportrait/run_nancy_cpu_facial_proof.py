"""Local CPU-only Nancy still animation, with performance evidence. This is not live lip-sync."""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import json
import os
from statistics import median
import subprocess
import time

import cv2
import imageio_ffmpeg
import numpy as np
import torch

from lp_face import NancyLP, Pose


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--portrait", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--expected-sha256", required=True)
    p.add_argument("--max-frames",type=int,default=36)
    a=p.parse_args()
    face_id=hashlib.sha256(a.portrait.read_bytes()).hexdigest()
    if not os.environ.get("UAV_LIVEPORTRAIT_ROOT") or face_id != a.expected_sha256 or not 25<=a.max_frames<=75:
        p.error("Official local checkout, exact approved input hash and bounded frames are required.")
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    cv2.setNumThreads(2)
    src=cv2.imread(str(a.portrait))
    if src is None or max(src.shape[:2])>2048:
        raise ValueError("Unexpected portrait dimensions.")
    gray=cv2.cvtColor(src,cv2.COLOR_BGR2GRAY)
    detect=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
    faces=detect.detectMultiScale(gray,1.1,5,minSize=(60,60))
    ordered=sorted(faces,key=lambda box:box[2]*box[3],reverse=True)
    if not ordered or (len(ordered)>1 and ordered[1][2]*ordered[1][3]>.45*ordered[0][2]*ordered[0][3]):
        raise ValueError("Cannot verify one main face with the local detector.")
    x,y,w,h=map(int,ordered[0])
    hh,ww=src.shape[:2]
    src=src[:hh//2*2,:ww//2*2].copy()
    hh,ww=src.shape[:2]
    t0=time.perf_counter()
    lp=NancyLP(src,[x,y,x+w,y+h],cpu=True)
    warm_s=time.perf_counter()-t0
    a.out.mkdir(parents=True,exist_ok=False)
    mp4=a.out/"Nancy-CPU-Facial-Proof.mp4"
    cmd=[imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-y","-f","rawvideo",
         "-pixel_format","bgr24","-video_size",f"{ww}x{hh}","-framerate","25","-i","-",
         "-an","-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-crf","18",str(mp4)]
    timings,delta = [],[]
    first,last=None,None
    outside=lp.mask <= 0
    if outside.ndim == 2: outside=outside[..., None]
    assert np.any(outside)
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as pack:
        for i in range(a.max_frames):
            u=i/(a.max_frames-1)
            nod=(np.sin(np.pi*u)**4)
            blink=max(0, 1-abs((u-.38)/.10))
            pose=Pose(pitch=1.7*nod,eye_open=1-.85*blink,smile=.24*nod,brow=1.3*nod)
            t0=time.perf_counter()
            frame=lp.render(pose)
            timings.append(time.perf_counter()-t0)
            localdiff=np.abs(frame.astype(np.int16)-src)
            delta.append(float(localdiff[y:y+h,x:x+w].mean()))
            assert np.max(localdiff*outside)==0, "pixels outside portrait face mask changed"
            if i in {0,int(a.max_frames*.38),int(a.max_frames*.56),a.max_frames-1}:
                cv2.imwrite(str(a.out/f"frame-{i:02d}.png"),frame)
            if first is None:first=frame
            last=frame
            display=frame.copy()
            cv2.rectangle(display,(0,0),(ww,47),(13,16,22),-1)
            cv2.putText(display,"OFFLINE FACIAL EXPRESSION TEST  |  NOT LIVE",(16,29),
                        cv2.FONT_HERSHEY_SIMPLEX,.65,(245,245,245),1,cv2.LINE_AA)
            pack.stdin.write(display.tobytes())
            if i % 6 == 0:
                print(f'face inference {i+1}/{a.max_frames}: {timings[-1]:.2f}s',flush=True)
        pack.stdin.close()
        if pack.wait(timeout=35)!=0:raise RuntimeError("MP4 encode failed.")
    diff_endpoint=float(np.abs(first.astype(np.int16)-last).mean())
    report={"renderer":"LivePortrait","device":"CPU","offline":True,"lip_sync":False,
            "frames":len(timings),"playback_fps":25,"duration_s":len(timings)/25,
            "warm_s":round(warm_s,3),"render_median_ms":round(median(timings)*1000,2),
            "render_fps":round(len(timings)/sum(timings),2),
            "peak_mean_face_change":round(max(delta),4),"first_last_mean_change":round(diff_endpoint,5),
            "outside_face_mask_exact":True,"portrait_sha256":face_id}
    assert max(delta)>0.3 and diff_endpoint<.1
    (a.out/"measurements.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps(report),flush=True)
if __name__=="__main__":
    main()

