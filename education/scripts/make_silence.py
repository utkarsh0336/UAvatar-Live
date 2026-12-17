"""Near-silent wavs (very low room noise) used to drive idle / listening clips, and the
yaw-direction test job."""
import json, sys
import numpy as np, soundfile as sf
E = "/mnt/c/Users/USER/Documents/UAvatar-private/edu-gpu"
rng = np.random.default_rng(7)
for name, secs in [("sil3", 3.0), ("sil8", 8.0), ("sil12", 12.0)]:
    a = (rng.standard_normal(int(16000 * secs)) * 2e-4).astype(np.float32)
    sf.write(f"{E}/build/tts/{name}.wav", a, 16000)
T = f"{E}/build/tts"
json.dump([{"id": "test_yaw_pos", "wav": f"{T}/sil3.wav", "silent": True, "look": [[0.3, 2.6, 18, 0, 0]]}],
          open(f"{E}/build/jobs_test.json", "w"), indent=1)
print("ok")
