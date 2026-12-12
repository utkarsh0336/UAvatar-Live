"""Write the scripted caller lines as 16 kHz WAVs (local Kokoro voice am_michael) for browser tests.

    python -m tests.make_voice_fixture <out_dir>
"""
from __future__ import annotations

import sys
from pathlib import Path

import soundfile as sf

from tests.fixture_call import SCRIPT, synth_lines

if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    lines = synth_lines(None)
    for key, text in SCRIPT:
        sf.write(out / f"{key}.wav", lines[key], 16000, subtype="PCM_16")
        print(f"{key}.wav  {len(lines[key]) / 16000:.2f}s  {text}")
