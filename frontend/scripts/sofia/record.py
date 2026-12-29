"""Build the browser's prepared clips with Sofia's selected Supertonic 3 voice (B)."""
import argparse
import json
import os
from pathlib import Path
import sys
import soundfile as sf

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[1] / "public/assets/sofia/v1"


sys.path.insert(0, str(HERE.parents[2] / "backend"))
from uav_backend.sofia_voice import Voice, spoken


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--new", action="store_true")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--model", default=os.getenv("SOFIA_VOICE_DIR"))
    args = parser.parse_args()
    lines = json.loads((HERE / "lines.json").read_text(encoding="utf-8"))
    ids = args.ids or [k for k in lines if args.all or (args.new and not (SITE / f"v/{k}.mp3").exists())]
    if not ids or not args.model or not set(ids).issubset(lines):
        parser.error("Provide valid line ids, --new or --all, and --model DIRECTORY")
    voice = Voice(Path(args.model))
    (HERE / "wav").mkdir(exist_ok=True)
    for key in ids:
        text = spoken(lines[key])
        x, rate = voice.render(text)
        sf.write(HERE / f"wav/{key}.wav", x, rate, subtype="PCM_16")
        sf.write(SITE / f"v/{key}.mp3", x, rate, format="MP3")
        print(key, round(len(x) / rate, 3), len(text.replace("You Avatar", "UAvatar").split()), flush=True)


if __name__ == "__main__":
    main()
