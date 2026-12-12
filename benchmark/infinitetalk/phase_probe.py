"""Per-phase timing probe for pinned InfiniteTalk (one warm process, several short jobs).

Answers, with real numbers, what the 324 s / 20.3 s Avtar run does not break down:
  - load time; wav2vec2 embedding time; per-clip wall time; per-step DiT time; VAE encode/decode
  - first-clip time (= earliest possible first frame for a warm worker)
  - whether the emotion phrase in the prompt changes the face at the reference settings
Settings = Avtar live config (configs/bench/experiments/live_infinitetalk_480.json): 4 steps,
lightx2v LoRA 1.0, text guide 1.0, audio guide 2.0, shift 2, motion_frame 9, seed 42, bf16.

Run single-GPU (torchrun is not needed for 1 GPU):
  python phase_probe.py --code /workspace/it/code --ckpt /workspace/it/ckpt --image ref.png \
      --audio speech_4s.wav --size infinitetalk-480 --out /workspace/it/probe
UNTESTED: written locally without weights or a GPU; first run is the test.
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import sys
import time
from types import SimpleNamespace

EMOTIONS = {
    "neutral": "calm, attentive expression",
    "happy": "warm, friendly smile",
    "sad": "gentle, sympathetic expression with softened eyes",
    "surprised": "raised eyebrows and slightly widened eyes, pleasantly surprised",
    "excited": "bright, enthusiastic smile with lively eyes",
    "angry": "slightly furrowed brow, serious and firm expression",
}
BASE = "A professional woman with long blonde hair talks to the camera in a bright office"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", required=True)
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--audio", required=True)
    ap.add_argument("--size", default="infinitetalk-480", choices=["infinitetalk-480", "infinitetalk-720"])
    ap.add_argument("--emotions", default="neutral,happy,sad,surprised,excited,angry")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sys.path.insert(0, a.code)
    os.chdir(a.code)
    if not hasattr(inspect, "ArgSpec"):  # same compatibility fix as Avtar sdpa_launch.py
        inspect.ArgSpec = inspect.FullArgSpec
    import torch
    import wan
    from wan.configs import WAN_CONFIGS
    from wan.utils.multitalk_utils import save_video_ffmpeg
    import generate_infinitetalk as gi

    T: dict = {}
    t0 = time.perf_counter()
    cfg = WAN_CONFIGS["infinitetalk-14B"]
    c = a.ckpt
    pipe = wan.InfiniteTalkPipeline(
        config=cfg, checkpoint_dir=f"{c}/Wan2.1-I2V-14B-480P", quant_dir=None, device_id=0, rank=0,
        t5_fsdp=False, dit_fsdp=False, use_usp=False, t5_cpu=False,
        lora_dir=[f"{c}/lightx2v/loras/Wan21_I2V_14B_lightx2v_cfg_step_distill_lora_rank64.safetensors"],
        lora_scales=[1.0], quant=None, dit_path=None,
        infinitetalk_dir=f"{c}/InfiniteTalk/single/infinitetalk.safetensors")
    T["load_s"] = round(time.perf_counter() - t0, 2)

    # Timers around the expensive calls.
    ev: list[tuple[str, float]] = []

    def wrap(obj, name, tag):
        f = getattr(obj, name)

        def g(*x, **k):
            torch.cuda.synchronize(); s = time.perf_counter()
            r = f(*x, **k)
            torch.cuda.synchronize(); ev.append((tag, time.perf_counter() - s))
            return r
        setattr(obj, name, g)

    wrap(pipe.model, "forward", "dit_forward")
    wrap(pipe.vae, "decode", "vae_decode")
    wrap(pipe.vae, "encode", "vae_encode")

    fe, enc = gi.custom_init("cpu", f"{c}/chinese-wav2vec2-base")
    s = time.perf_counter()
    speech = gi.audio_prepare_single(a.audio)
    emb = gi.get_embedding(speech, fe, enc)
    T["wav2vec_cpu_s"] = round(time.perf_counter() - s, 2)
    emb_path = os.path.join(a.out, "emb.pt")
    torch.save(emb, emb_path)

    args = SimpleNamespace(use_teacache=False, teacache_thresh=0.2, size=a.size, use_apg=False,
                           apg_momentum=-0.75, apg_norm_threshold=55)
    jobs = []
    for i, e in enumerate(a.emotions.split(",")):
        ev.clear()
        torch.cuda.reset_peak_memory_stats()
        s = time.perf_counter()
        video = pipe.generate_infinitetalk(
            {"prompt": f"{BASE}, {EMOTIONS[e]}.", "cond_video": a.image, "cond_audio": {"person1": emb_path}},
            size_buckget=a.size, motion_frame=9, frame_num=81, shift=2, sampling_steps=4,
            text_guide_scale=1.0, audio_guide_scale=2.0, seed=42, offload_model=False,
            max_frames_num=2000, color_correction_strength=1.0, extra_args=args)
        torch.cuda.synchronize()
        wall = time.perf_counter() - s
        path = os.path.join(a.out, f"{i:02d}_{e}")
        save_video_ffmpeg(video, path, [a.audio], high_quality_save=False)
        by = {}
        for tag, d in ev:
            by.setdefault(tag, []).append(d)
        jobs.append({"emotion": e, "wall_s": round(wall, 2), "frames": int(video.shape[1]),
                     "generated_fps": round(int(video.shape[1]) / wall, 3), "native_hw": list(video.shape[-2:]),
                     "dit_forwards": len(by.get("dit_forward", [])),
                     "dit_forward_mean_s": round(sum(by.get("dit_forward", [0])) / max(len(by.get("dit_forward", [])), 1), 3),
                     "vae_decode_s": [round(x, 2) for x in by.get("vae_decode", [])],
                     "vae_encode_s": [round(x, 2) for x in by.get("vae_encode", [])],
                     "peak_vram_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1),
                     "note": "job 0 includes first-call warmup" if i == 0 else ""})
        print(json.dumps(jobs[-1]), flush=True)
    T["gpu"] = torch.cuda.get_device_name(0)
    T["jobs"] = jobs
    json.dump(T, open(os.path.join(a.out, "probe.json"), "w"), indent=2)
    print("PROBE_DONE")


if __name__ == "__main__":
    main()
