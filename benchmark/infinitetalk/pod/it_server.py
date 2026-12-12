# VENDORED for UAvatar-Live from Avtar scripts/cloud/pod/it_server.py (Avtar commit f43b4ebd, sha256 4d63421c...),
# copied read-only. Only change: the default SRV path. Job protocol, pipeline construction and generate call unchanged.
"""Warm InfiniteTalk worker (D-48): the model is loaded ONCE per pod; 1 GPU or N GPUs (upstream USP/Ulysses).

Same job protocol as la_server.py / la_server_tpp.py, so demo_generate.sh and the web backend talk to it unchanged:
  queue <SRV>/<id>.job (JSON {"dir", "prompt"}) -> <dir>/native.mp4 (+ audio) + <dir>/server.json; <SRV>/READY; <SRV>/alive.
Same upstream code path as generate_infinitetalk.py@50aa0a9 generate() (single person, localfile audio, streaming):
pipeline construction, USP init and generate_infinitetalk() arguments are copied from it; only the per-job part loops.

Launch (cwd = InfiniteTalk repo), see it_server_start.sh:
  python -m torch.distributed.run --nproc_per_node=N -m neural.optimization.sdpa_launch it_server.py <upstream args>
Rank 0 owns the queue and broadcasts each job to all ranks. Any error -> exit 3: READY disappears and
demo_generate.sh falls back to the per-job CLI.
"""
import json
import os
import sys
import time
import traceback
from datetime import timedelta
from pathlib import Path

SRV = Path(os.environ.get("AVTAR_LA_SRV", "/root/uav-it/srv"))  # UAvatar-Live: default root changed only


def beat(state: str) -> None:
    (SRV / "alive").write_text(json.dumps({"pid": os.getpid(), "t": time.time(), "state": state, "model": "infinitetalk"}))


def main() -> None:
    rank, local_rank = int(os.environ.get("RANK", 0)), int(os.environ.get("LOCAL_RANK", 0))
    world = int(os.environ.get("WORLD_SIZE", 1))
    if rank == 0:
        SRV.mkdir(parents=True, exist_ok=True)
        (SRV / "READY").unlink(missing_ok=True)
        beat("loading")
    t0 = time.time()
    import generate_infinitetalk as gi          # cwd = repo (on sys.path via sdpa_launch); main() is not run
    import torch
    import torch.distributed as dist
    import wan
    args = gi._parse_args()
    gi._init_logging(rank)
    logging = gi.logging
    if args.offload_model is None:
        args.offload_model = False if world > 1 else True
    if world > 1:
        torch.cuda.set_device(local_rank)
        dist.init_process_group(backend="nccl", init_method="env://", rank=rank, world_size=world,
                                timeout=timedelta(minutes=60))
    if args.ulysses_size > 1 or args.ring_size > 1:
        assert args.ulysses_size * args.ring_size == world
        from xfuser.core.distributed import init_distributed_environment, initialize_model_parallel
        init_distributed_environment(rank=dist.get_rank(), world_size=dist.get_world_size())
        initialize_model_parallel(sequence_parallel_degree=dist.get_world_size(), ring_degree=args.ring_size,
                                  ulysses_degree=args.ulysses_size)
    cfg = gi.WAN_CONFIGS[args.task]
    if args.ulysses_size > 1:
        assert cfg.num_heads % args.ulysses_size == 0
    pipe = wan.InfiniteTalkPipeline(
        config=cfg, checkpoint_dir=args.ckpt_dir, quant_dir=args.quant_dir, device_id=local_rank, rank=rank,
        t5_fsdp=args.t5_fsdp, dit_fsdp=args.dit_fsdp, use_usp=(args.ulysses_size > 1 or args.ring_size > 1),
        t5_cpu=args.t5_cpu, lora_dir=args.lora_dir, lora_scales=args.lora_scale, quant=args.quant,
        dit_path=args.dit_path, infinitetalk_dir=args.infinitetalk_dir)
    if args.num_persistent_param_in_dit is not None:
        pipe.vram_management = True
        pipe.enable_vram_management(num_persistent_param_in_dit=args.num_persistent_param_in_dit)
    fe, enc = gi.custom_init("cpu", args.wav2vec_dir)
    load_s = round(time.time() - t0, 1)
    if rank == 0:
        (SRV / "READY").write_text(json.dumps({"load_s": load_s, "t": time.time(), "gpus": world,
                                               "model": "infinitetalk"}))
        logging.info(f"InfiniteTalk warm server ready, load {load_s} s, {world} GPU(s)")
    n = 0
    while True:
        spec = [None]
        if rank == 0:
            beat("idle")
            jobs = sorted(SRV.glob("*.job"))
            if jobs:
                run_file = jobs[0].with_suffix(".running")
                jobs[0].rename(run_file)
                spec = [{**json.loads(run_file.read_text()), "run_file": str(run_file)}]
            else:
                time.sleep(1)
        if world > 1:
            dist.broadcast_object_list(spec, src=0)
        job = spec[0]
        if job is None:
            continue
        d = Path(job["dir"])
        if rank == 0:
            beat("busy")
        t1 = time.time()
        res = {"ok": False, "load_s": load_s, "job_index": n, "gpus": world, "model": "infinitetalk"}
        torch.cuda.reset_peak_memory_stats()
        try:
            speech = gi.audio_prepare_single(str(d / "speech.wav"))
            emb = gi.get_embedding(speech, fe, enc)
            emb_path, sum_audio = d / f"emb_r{rank}.pt", d / f"sum_r{rank}.wav"
            torch.save(emb, emb_path)
            gi.sf.write(str(sum_audio), speech, 16000)
            clip = {"prompt": job.get("prompt") or args.prompt, "cond_video": str(d / "ref.png"),
                    "cond_audio": {"person1": str(emb_path)}, "video_audio": str(sum_audio)}
            video = pipe.generate_infinitetalk(
                clip, size_buckget=args.size, motion_frame=args.motion_frame, frame_num=args.frame_num,
                shift=args.sample_shift, sampling_steps=args.sample_steps,
                text_guide_scale=args.sample_text_guide_scale, audio_guide_scale=args.sample_audio_guide_scale,
                seed=args.base_seed, offload_model=args.offload_model,
                max_frames_num=args.frame_num if args.mode == "clip" else args.max_frame_num,
                color_correction_strength=args.color_correction_strength, extra_args=args)
            gen_s = time.time() - t1
            if rank == 0:
                # original speech.wav (24 kHz) as the soundtrack, cropped to the video length by upstream's saver
                gi.save_video_ffmpeg(video, str(d / "native"), [str(d / "speech.wav")], high_quality_save=False)
                res.update(ok=(d / "native.mp4").is_file(), generate_s=round(gen_s, 1),
                           total_s=round(time.time() - t1, 1),
                           peak_vram_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2),
                           frames=int(video.shape[1]))
            del video
            torch.cuda.synchronize()
        except Exception as ex:  # noqa: BLE001
            res.update(error=f"rank {rank}: {type(ex).__name__}: {ex}", trace=traceback.format_exc()[-3000:])
            logging.info(f"JOB FAILED on rank {rank}:\n{traceback.format_exc()[-3000:]}")
            (d / f"server_r{rank}.json").write_text(json.dumps(res))
            if rank == 0:
                (d / "server.json").write_text(json.dumps(res))
            Path(job["run_file"]).unlink(missing_ok=True)
            (SRV / "READY").unlink(missing_ok=True)
            sys.exit(3)
        if rank == 0:
            (d / "server.json").write_text(json.dumps(res))
        if world > 1:
            dist.barrier()
        if rank == 0:
            Path(job["run_file"]).unlink(missing_ok=True)
        n += 1


if __name__ == "__main__":
    main()
