"""Version D review clips (fullscreen, the improved player only) + an OFFLINE listening->speaking->idle preview.

usage: idle_review_d.py IDLE_CACHE_DIR AVATAR_JSON LIBRARY_DIR SPEAKING_MP4 OUT_DIR
Writes (25 fps):
  C_D_idle_60s_fullscreen.mp4         LibraryIdleState in "idle" for 60 s
  D_D_listening_30s_fullscreen.mp4    "listening" for 30 s
  E_D_thinking_demo.mp4               idle 4 s -> listening 6 s -> thinking 3 s -> idle 6 s (state shown top-left)
  F_OFFLINE_listening_to_speaking_preview.mp4
      listening 6 s -> thinking 1.2 s -> a SAVED MuseTalk speaking clip (with its audio) -> settle -> idle 6 s.
      OFFLINE PREVIEW: it reuses an old rendered reply; it is not a live renderer test. The hand-off reproduces the
      live server's rules (hard switch to speech frames; after speech: settle walk over cached frames, crossfade
      into the library), so a pose step at speech start, if any, is visible here.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pod"))
from lib_idle import IdleLibrary, LibraryIdleState  # noqa: E402
from still_idle import FPS, StillIdle  # noqa: E402

cache, avatar_json, lib_dir, speak_mp4, out = (Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]),
                                               Path(sys.argv[5]))
out.mkdir(parents=True, exist_ok=True)
frames = [cv2.imread(str(cache / f"{i:05d}.jpg")) for i in range(149)]
box = json.load(open(avatar_json))["face_box_first"]
FF = imageio_ffmpeg.get_ffmpeg_exe()
H, W = frames[0].shape[:2]


def encode(img):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def decode(j):
    return cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR)


si = StillIdle(frames, 6, [124, 125, 126, 127], box, encode)
lib = IdleLibrary(lib_dir, encode)


def tag(img, text, color=(255, 255, 255)):
    img = img.copy()
    cv2.putText(img, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 0), 4)
    cv2.putText(img, text, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, color, 2)
    return img


def ffw(path):
    return subprocess.Popen([FF, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                             str(path)], stdin=subprocess.PIPE)


def frame_of(st):
    jpeg, base, img = st.next()
    if img is not None:
        return img
    return decode(jpeg) if jpeg is not None else frames[base]


def plain(state, seconds, name, seed):
    st = LibraryIdleState(si, lib, seed=seed)
    st.set_presence(state)
    p = ffw(out / name)
    for _ in range(int(seconds * FPS)):
        p.stdin.write(tag(frame_of(st), f"Version D - {state}").tobytes())
    p.stdin.close()
    p.wait()


def thinking_demo():
    st = LibraryIdleState(si, lib, seed=11)
    p = ffw(out / "E_D_thinking_demo.mp4")
    for state, secs in (("idle", 4), ("listening", 6), ("thinking", 3), ("idle", 6)):
        st.set_presence(state)
        for _ in range(int(secs * FPS)):
            p.stdin.write(tag(frame_of(st), f"Version D - state: {state}").tobytes())
    p.stdin.close()
    p.wait()


def transition_preview():
    cap = cv2.VideoCapture(str(speak_mp4))
    speech = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        speech.append(f)
    st = LibraryIdleState(si, lib, seed=23)
    silent = out / "_F_video.mp4"
    p = ffw(silent)
    note = "OFFLINE PREVIEW (saved MuseTalk reply) - not a live test"
    for state, secs in (("listening", 6.0), ("thinking", 1.2)):
        st.set_presence(state)
        for _ in range(int(secs * FPS)):
            p.stdin.write(tag(frame_of(st), f"{state}  |  {note}").tobytes())
    t_speech = 7.2
    for f in speech:
        p.stdin.write(tag(f, f"speaking  |  {note}", (180, 255, 180)).tobytes())
    # after speech: the live server settles from the last speech base frame; pick the cached frame closest to the
    # clip's last frame (face region) as that base
    x1, y1, x2, y2 = box
    last = cv2.cvtColor(speech[-1][y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).astype(np.float32)
    base = int(np.argmin([np.abs(cv2.cvtColor(fr[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY) - last).mean() for fr in frames]))
    st.set_presence("idle")
    st.settle_from(base)
    for _ in range(int(7 * FPS)):
        p.stdin.write(tag(frame_of(st), f"idle (after reply)  |  {note}").tobytes())
    p.stdin.close()
    p.wait()
    subprocess.run([FF, "-loglevel", "error", "-y", "-i", str(silent), "-itsoffset", str(t_speech), "-i", str(speak_mp4),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-af", "apad",
                    "-shortest", str(out / "F_OFFLINE_listening_to_speaking_preview.mp4")], check=True)
    silent.unlink()
    return {"speech_start_s": t_speech, "speech_frames": len(speech), "settle_base": base}


plain("idle", 60, "C_D_idle_60s_fullscreen.mp4", 31)
plain("listening", 30, "D_D_listening_30s_fullscreen.mp4", 37)
thinking_demo()
info = transition_preview()
print("written", sorted(x.name for x in out.iterdir()), json.dumps(info))
