"""Build the warm-worker command exactly as Avtar does it (it_server_start.sh + InfiniteTalkAdapter.build_cmd).

Settings = Avtar configs/bench/experiments/live_infinitetalk_480.json (copied below, unchanged) with one override
taken from Avtar's own 1-GPU path (demo_generate.sh fallback = the natural-motion A/B run): offload_model True.
1 GPU -> no torchrun, no Ulysses.

    python worker_cmd.py --root /root/uav-it            # prints the shell command
    python worker_cmd.py --root /root/uav-it --json     # prints the argv list
"""
from __future__ import annotations

import argparse
import json
import shlex
from pathlib import Path

# Avtar configs/bench/experiments/live_infinitetalk_480.json (without "_doc"); lora path re-rooted below.
LIVE_480 = {"size": "infinitetalk-480", "steps": 4, "seed": 42,
            "lora": "{W}/lightx2v/loras/Wan21_I2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors",
            "lora_scale": 1.0, "text_guide": 1.0, "audio_guide": 2.0, "shift": 2,
            "offload_model": "False", "max_frame_num": 2000}
ONE_GPU_OVERRIDES = {"offload_model": "True"}  # Avtar demo_generate.sh: "fallback = the 1-GPU path verified in the A/B"
DEFAULT_PROMPT = ("A person is speaking naturally to the camera with subtle head movements and natural blinking, "
                  "realistic, photorealistic, high detail, soft natural lighting.")


def settings(root: str) -> dict:
    w = f"{root}/ckpt"
    s = {**LIVE_480, **ONE_GPU_OVERRIDES}
    s["lora"] = s["lora"].replace("{W}", w)
    return s


def build_cmd(root: str, python: str = "python") -> tuple[list[str], dict]:
    """Mirror of InfiniteTalkAdapter.build_cmd (Avtar neural/inference/adapters/infinitetalk.py), with
    generate_infinitetalk.py replaced by it_server.py as it_server_start.sh does."""
    s = settings(root)
    w = f"{root}/ckpt"
    cfg = f"{root}/srv/cfg"
    inp = {"prompt": s.get("prompt", DEFAULT_PROMPT), "cond_video": f"{root}/srv/none.png",
           "cond_audio": {"person1": f"{root}/srv/none.wav"}}
    cmd = [python, "-m", "neural.optimization.sdpa_launch", f"{root}/it_server.py",
           "--ckpt_dir", s.get("ckpt_dir", f"{w}/Wan2.1-I2V-14B-480P"),
           "--wav2vec_dir", s.get("wav2vec_dir", f"{w}/chinese-wav2vec2-base"),
           "--infinitetalk_dir", s.get("infinitetalk_dir", f"{w}/InfiniteTalk/single/infinitetalk.safetensors"),
           "--input_json", f"{cfg}/input.json", "--size", s.get("size", "infinitetalk-720"),
           "--mode", "streaming", "--motion_frame", str(s.get("motion_frame", 9)),
           "--base_seed", str(s.get("seed", 42)), "--save_file", f"{cfg}/native"]
    cmd += ["--sample_steps", str(int(s.get("steps", 40)))]
    if s.get("lora"):
        cmd += ["--lora_dir", s["lora"], "--lora_scale", str(s.get("lora_scale", 1.0)),
                "--sample_text_guide_scale", str(s.get("text_guide", 1.0)),
                "--sample_audio_guide_scale", str(s.get("audio_guide", 2.0)),
                "--sample_shift", str(s.get("shift", 2))]
    if s.get("use_teacache"):
        cmd.append("--use_teacache")
    for key in ("offload_model", "max_frame_num", "ulysses_size"):
        if s.get(key) is not None:
            cmd += [f"--{key}", str(s[key])]
    return cmd, inp


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/root/uav-it")
    ap.add_argument("--python", default="python")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write-input", action="store_true", help="write <root>/srv/cfg/input.json")
    a = ap.parse_args()
    cmd, inp = build_cmd(a.root, a.python)
    if a.write_input:
        p = Path(a.root) / "srv" / "cfg"
        p.mkdir(parents=True, exist_ok=True)
        (p / "input.json").write_text(json.dumps(inp))
    print(json.dumps(cmd) if a.json else " ".join(shlex.quote(c) for c in cmd))


if __name__ == "__main__":
    main()
