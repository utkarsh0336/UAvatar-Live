"""Compose the MP4 of a call recorded by record-live-call.mjs (Point 19 live-call recording).

    python compose-live-call.py <recDir> <wavDir> <out.mp4> [label]

Video: the CDP screencast frames, placed on their own wall-clock timestamps and resampled to 25 fps CFR (a frame is
held until the next one arrives; nothing is interpolated). Audio: the tap of the page's speaker output (Nancy) plus the
user's WAV lines at the wall-clock times they were played into the simulated microphone. No time is cut or sped up.
"""
import json
import subprocess
import sys
from pathlib import Path

rec, wav, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
label = sys.argv[4] if len(sys.argv) > 4 else ""
fr = json.loads((rec / "frames.json").read_text())
ev = json.loads((rec / "events.json").read_text())
t0 = fr[0]["t"]
end = fr[-1]["t"] + 0.5
# ffconcat with per-frame durations (VFR), then fps=25 in the filter
lines = ["ffconcat version 1.0"]
for a, b in zip(fr, fr[1:] + [{"t": end}]):
    lines += [f"file 'frames/{a['name']}'", f"duration {max(b['t'] - a['t'], 0.001):.6f}"]
lines.append(f"file 'frames/{fr[-1]['name']}'")
(rec / "frames.ffconcat").write_text("\n".join(lines) + "\n")
dur = end - t0
inputs = ["-f", "concat", "-safe", "0", "-i", str(rec / "frames.ffconcat")]
filt = []
amix = []
k = 1
a0 = ev.get("audioStart")
if a0 and (rec / "nancy_audio.webm").stat().st_size > 0:
    inputs += ["-i", str(rec / "nancy_audio.webm")]
    d = max(0.0, a0["t"] - t0)
    filt.append(f"[{k}:a]aresample=48000,adelay={int(d * 1000)}:all=1[a{k}]"); amix.append(f"[a{k}]"); k += 1
for e in ev["events"]:
    if e["what"] != "user line":
        continue
    inputs += ["-i", str(wav / e["wav"])]
    d = max(0.0, e["start"] - t0)
    filt.append(f"[{k}:a]aresample=48000,volume=0.95,adelay={int(d * 1000)}:all=1[a{k}]"); amix.append(f"[a{k}]"); k += 1
filt.append("".join(amix) + f"amix=inputs={len(amix)}:normalize=0,alimiter=limit=0.89,apad,atrim=0:{dur:.3f}[aout]")
v = "[0:v]fps=25,format=yuv420p"
if label:
    import os
    font = os.environ.get("LABEL_FONT", "C:/Windows/Fonts/segoeui.ttf").replace("\\", "/").replace(":", "\\:")
    txt = label.replace(":", "\\:").replace("'", "")
    v += f",drawtext=fontfile='{font}':text='{txt}':x=24:y=h-44:fontsize=24:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=8"
filt.append(v + "[vout]")
cmd = ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filt), "-map", "[vout]", "-map", "[aout]",
       "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-c:a", "aac", "-b:a", "192k",
       "-movflags", "+faststart", "-t", f"{dur:.3f}", str(out)]
subprocess.run(cmd, check=True)
print(f"{out}: {dur:.2f} s, {len(fr)} source frames ({len(fr) / dur:.1f} fps captured), audio inputs {len(amix)}")
