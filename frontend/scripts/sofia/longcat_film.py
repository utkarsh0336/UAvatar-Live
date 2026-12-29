"""Single-user offline comparison, 25 fps, with a local LongCat Avatar node checkout.
Use only local safetensors and an idle, approved card. No server or network.
"""
import argparse
import gc
import importlib
import json
import logging
import os
from pathlib import Path
import sys
import time
import wave

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("models", type=Path)
parser.add_argument("image", type=Path)
parser.add_argument("wav", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--pack", default="lc-small")
parser.add_argument("--stage", choices=["voice","prompt","film"], required=True)
parser.add_argument("--side", type=int, choices=[256,320,384,448,512], default=384)
parser.add_argument("--seconds", type=int, choices=[3,10], default=3)
parser.add_argument("--approved", action="store_true")
args = parser.parse_args()
if not args.approved:
    parser.error("GPU permission required")
root, out = args.models.resolve(), args.output.resolve()
repo = Path(__file__).resolve().parents[3]
if repo == out or repo in out.parents:
    parser.error("Choose a private folder outside this clone")
out.mkdir(parents=True, exist_ok=True)
stop = out.parent / "stop-gpu"
if stop.exists():
    sys.exit("Stop requested")
logging.basicConfig(level=logging.INFO)
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
sys.dont_write_bytecode = True
import comfy.options
comfy.options.enable_args_parsing()
sys.argv = [sys.argv[0], "--lowvram", "--disable-dynamic-vram", "--disable-pinned-memory",
            "--disable-async-offload", "--reserve-vram", "2.1", "--use-pytorch-cross-attention"]
import torch
import numpy as np
from PIL import Image
from safetensors.torch import save_file, load_file
torch.set_num_threads(3)
torch.set_num_interop_threads(1)
free, total = torch.cuda.mem_get_info()
if free < 5700 * 2**20:
    sys.exit("Insufficient free GPU memory")
torch.cuda.set_per_process_memory_fraction(min(.79, (free-512*2**20)/total))
import comfy.sd
import comfy.audio_encoders.audio_encoders as enc
import comfy.model_management as mm
import node_helpers
lc = importlib.import_module(args.pack + ".nodes")


def weight(name):
    path = root / (name+".safetensors")
    if not path.is_file():
        raise FileNotFoundError(path)
    return str(path)


def progress(*event):
    print(*event, "MB", round(torch.cuda.max_memory_allocated()/2**20),
          "elapsed", round(time.perf_counter()-start,1), flush=True)
    if stop.exists():
        sys.exit("Stopping after last completed work")


def release():
    mm.unload_all_models()
    gc.collect()
    mm.soft_empty_cache()


def voice():
    with wave.open(str(args.wav)) as src:
        if src.getparams()[:3] != (1, 2, 16000):
            raise ValueError("Expected mono 16 kHz PCM16")
        raw = src.readframes(16000*args.seconds)
    signal = np.frombuffer(raw, "<i2").astype(np.float32)/32768
    if len(signal)!=16000*args.seconds:
        raise ValueError("Short sound")
    audio = dict(sample_rate=16000,waveform=torch.from_numpy(signal)[None,None,:])
    model = enc.load_audio_encoder_from_sd(comfy.utils.load_torch_file(
                weight("whisper_large_v3_encoder_fp16"),safe_load=True))
    features = lc.LongCatAvatarAudioEncode.execute(model,audio)[0]["features"]
    save_file({"features":features.cpu().contiguous()},str(out / "voice.safetensors"))
    progress("Audio", features.shape)


def prompt():
    clip = comfy.sd.load_clip([weight("umt5_xxl_int8_convrot")],clip_type=comfy.sd.CLIPType.WAN)
    tokens = clip.tokenize("A woman speaks to the camera in a video call. Natural eye contact, "
        "soft expression and occasional blinks. Subtle head and shoulder movement. Still camera, soft window light.")
    data = clip.encode_from_tokens_scheduled(tokens)[0]
    saved = {"prompt":data[0].cpu().contiguous()}
    for key,value in data[1].items():
        if isinstance(value, torch.Tensor):
            saved[key] = value.cpu().contiguous()
    save_file(saved,str(out / "prompt.safetensors"))
    progress("Text",saved["prompt"].shape)


def film():
    if list(out.glob("part-*.rgb")):
        raise ValueError("Keep earlier output. Use a fresh folder.")
    positive = load_file(str(out / "prompt.safetensors"))
    cond = [[positive.pop("prompt"),positive]]
    speech = load_file(str(out / "voice.safetensors"))
    photo = torch.from_numpy(np.asarray(Image.open(args.image).convert("RGB")).astype(np.float32)/255)[None]
    vae = comfy.sd.VAE(sd=comfy.utils.load_torch_file(weight("wan_2.1_vae"),safe_load=True))
    model = lc.load_longcat_avatar(weight("longcat_video_avatar_1.6_w4a8"),disable_dynamic=True)
    guider = lc.DistillGuider(model,weight("longcat_video_avatar_1.6_dmd_lora_bf16"),
                              weight("longcat_video_avatar_1.6_opsd_lora_bf16"),4,1.0)
    sigmas = lc.release_sigmas(model,8,"distilled")
    sampler = lc.comfy.samplers.sampler_object("euler")
    progress("Ready")
    began = time.perf_counter()
    count, side = 25*args.seconds, args.side
    length = 77 if count==75 else 93
    report = dict(fps=25, side=side, setup=began-start, parts=[])
    previous = None
    done = 0
    for seg in range(lc.segment_count(count,length)):
        before = time.perf_counter()
        values, latent, trim = lc.segment_conditioning(vae,speech,side,side,length,seg,13,
                                                      lc.REF_INDEX,photo,previous)
        guider.set_conds(node_helpers.conditioning_set_values(cond,values))
        noise = lc.comfy.sample.prepare_noise(latent,42+seg)
        progress("Sampling",seg)
        samples = guider.sample(noise,latent,sampler,sigmas,disable_pbar=True,seed=42+seg,
                                callback=lambda i,*_:progress("Step",i+1))
        samples = samples.cpu()
        save_file({"samples": samples.contiguous()}, str(out/f"latent-{seg}.safetensors"))
        release()
        progress("Decoding")
        decoded = vae.decode_tiled(samples,tile_x=32,tile_y=32,overlap=4,tile_t=12,overlap_t=4)
        images = decoded.reshape(-1,*decoded.shape[-3:]).cpu()
        if images.shape!=(length,side,side,3) or not torch.isfinite(images).all():
            raise ValueError(f"Invalid frames {images.shape}")
        frames = images[trim:trim+count-done]
        frames.mul(255).round().clamp(0,255).byte().contiguous().numpy().tofile(out / f"part-{done:04d}.rgb")
        previous = images[-13:].clone()
        report["parts"].append([done,len(frames),time.perf_counter()-before])
        done += len(frames)
        report.update(frames=done, seconds=time.perf_counter()-began,
                      peak_mib=torch.cuda.max_memory_allocated()/2**20)
        (out/"timing.json").write_text(json.dumps(report,indent=2))
        progress("Saved",done)
    if done!=count:
        raise ValueError("Incomplete film")
    from portrait_film import export_video
    export_video(out,args.wav)


start = time.perf_counter()
with torch.inference_mode():
    {"prompt":prompt,"voice":voice,"film":film}[args.stage]()
