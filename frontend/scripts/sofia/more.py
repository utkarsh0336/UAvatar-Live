"""Records her lines of v4 into public/assets/sofia/v4/v: the English ones of more.js, the Hindi and Spanish ones of say.js. Her voice (Supertonic 3, speaker 2), the times of her lips and the movement
of her head, all on the processor. Hebrew has no voice here and is not recorded.

    python scripts/sofia/more.py --model /path/to/extracted-model [names]        without names: what is not there yet; es: all Spanish ones

The same code makes the sentences of the server while she answers live, so both sound alike.
"""
import argparse
import base64
import io
import json
import os
import re
import sys
from pathlib import Path

import soundfile as sf

HERE = Path(__file__).resolve().parent
V4 = HERE.parents[1] / "public/assets/sofia/v4"
sys.path.insert(0, str(HERE.parents[2] / "backend"))
from uav_backend.sofia_answers import Request, Speaker  # noqa: E402


def lines():
    table = (V4 / "more.js").read_text("utf-8").split("export const MORE = {")[1].split("\n};")[0]
    out = {k: ("en", v.replace("\\'", "'")) for k, v in re.findall(r"^  (\w+): '((?:[^'\\]|\\.)*)'", table, re.M)}
    for line in (V4 / "say.js").read_text("utf-8").split("const T = `")[1].split("`;")[0].split("\n"):
        name, texts = line.split(": ", 1)
        hindi, spanish, _ = texts.split("|")
        out |= {f"hi_{name}": ("hi", hindi), f"es_{name}": ("es", spanish)}
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("names", nargs="*")
    p.add_argument("--model", default=os.getenv("SOFIA_VOICE_DIR"), required=not os.getenv("SOFIA_VOICE_DIR"))
    args = p.parse_args()
    table, out = lines(), V4 / "v"
    names = [k for k in table if any(k == n or k.startswith(n + "_") and n in ("hi", "es") for n in args.names)] if args.names else [k for k in table if not (out / f"{k}.mp3").exists()]
    speaker = Speaker(args.model)
    speaker.tongues = True
    out.mkdir(exist_ok=True)
    for k in names:
        tongue, text = table[k]
        speaker.tongue_of = lambda _, t=tongue: t
        try:
            made = speaker.render(Request(""), text)
        except ValueError as e:
            print("NOT MADE", k, e, flush=True)
            continue
        x, rate = sf.read(io.BytesIO(base64.b64decode(made["audio"])), dtype="float32")
        sf.write(out / f"{k}.mp3", x, rate, format="MP3", bitrate_mode="VARIABLE", compression_level=.6)
        small = {n: [round(float(v), 3) for v in m] if isinstance(m, list) else m for n, m in made["motion"].items()}
        (out / f"{k}.json").write_text(json.dumps({"seconds": round(len(x) / rate, 3), "track": made["track"], "motion": small}, default=float, separators=(",", ":")), "utf-8")
        print(k, round(len(x) / rate, 2), "s", flush=True)


if __name__ == "__main__":
    main()
