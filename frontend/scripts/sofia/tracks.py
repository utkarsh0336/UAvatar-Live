"""Generate offline speech tracks from the actual MP3s. Run after recording, from any directory."""
from hashlib import sha256
import json
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[1] / "public/assets/sofia/v1"
sys.path.insert(0, str(HERE.parents[2] / "backend"))
from uav_backend.sofia_lips import LipTimes
from uav_backend.sofia_motion import FaceMotion


def save(path, data):
    # Short decimals also for numpy float32 values converted to Python floats.
    def compact(x):
        if isinstance(x, dict):
            return {k: compact(v) for k, v in x.items()}
        if isinstance(x, list):
            return [compact(v) for v in x]
        return round(float(x), 3) if isinstance(x, (float, np.floating)) else x

    path.write_text(json.dumps(compact(data), separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")


def aligner():
    lips = LipTimes(str(HERE / "lexicon/cmudict.txt"))
    lips.sounds.update(ai="EY1 AY1".split(), aitahn="EY1 T AA0 N".split(), maths="M AE1 TH S".split(), supertonic="S UW2 P ER0 T AA1 N IH0 K".split())
    return lips


def by_sentence(pcm, rate, text):
    """Retry a rejected transcript in smaller utterances separated by actual pauses."""
    phrases = re.split(r"(?<=[.!?]) +", text)
    if len(phrases) < 2:
        return None
    speech = np.flatnonzero(np.abs(pcm) > .008)
    gaps = np.flatnonzero(np.diff(speech) > rate * .14)
    if len(gaps) < len(phrases) - 1:
        return None
    # Match internal pauses to text boundaries in order, with a wider
    # tolerance for short words than for whole phrases.
    counts = np.array([len(LipTimes.words(s)) for s in phrases])
    midpoints = (speech[gaps] + speech[gaps + 1]) // 2
    cuts = [0]
    for target in np.cumsum(counts)[:-1] / counts.sum():
        pos = midpoints[np.argmin(np.abs(midpoints / len(pcm) - target))]
        if pos <= cuts[-1] or abs(pos / len(pcm) - target) > .2:
            return None
        cuts.append(int(pos))
    cuts.append(len(pcm))
    result = {"phones": [], "words": []}
    for phrase, start, end in zip(phrases, cuts, cuts[1:]):
        part = aligner().track(pcm[start:end], rate, phrase)
        if not part:
            return None
        for name in result:
            for item in part[name]:
                for field in ("start", "end"):
                    item[field] = round(item[field] + start / rate, 3)
                result[name].append(item)
    return result


def main(ids):
    lines = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
    lips = aligner()
    if not ids or "idle" in ids:
        save(SITE / "idle.json", FaceMotion(seed=5).silence(60))
    face = FaceMotion(seed=7)
    failed = []
    for i, key in enumerate(ids or lines):
        if key == "idle":
            continue
        text = re.sub(r"\[\w+\] ?", "", lines[key]).replace("UAvatar", "You Avatar").replace("Eitan", "Aitahn")
        audio = SITE / f"v/{key}.mp3"
        pcm, rate = sf.read(audio, dtype="float32")
        track = lips.track(pcm, rate, text)
        if not track or [w["text"] for w in track["words"]] != lips.words(text):
            # A failed decoder can no longer be used for subsequent lines.
            lips = aligner()
            track = lips.track(pcm, rate, text) or by_sentence(pcm, rate, text)
            if not track or [w["text"] for w in track["words"]] != lips.words(text):
                failed.append(key)
                continue
        save(SITE / f"v/{key}.json", {
            "audioSha256": sha256(audio.read_bytes()).hexdigest(),
            "seconds": len(pcm) / rate,
            "track": track,
            "motion": face.sentence(pcm, rate),
        })
        if i % 10 == 0:
            print(i + 1, key, flush=True)

    if failed:
        raise ValueError(f"Incomplete alignment for {failed}")


if __name__ == "__main__":
    main(sys.argv[1:])
