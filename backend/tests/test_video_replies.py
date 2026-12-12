"""Offline checks for Video replies: render queue rules, conversation flow, worker contract, pod command.

`python -m tests.test_video_replies` from backend/. No network, no GPU. Uses ffmpeg and a local fake worker
(benchmark/infinitetalk/pod/fake_worker.py, a test double of the it_server.py file protocol, NOT InfiniteTalk).
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

from tests.test_units import _FakeSTT, _FakeTTS, _FakeWS, check, load_settings
from uav_backend.infinitetalk_remote import (AVTAR_DEMO_PROMPT, InfiniteTalkRemoteRenderer, LocalPod, SshPod,
                                             parse_status)
from uav_backend.video_replies import (MIN_RENDER_AUDIO_S, ClipStore, FixtureClipRenderer, RenderJob, RenderResult,
                                       VideoReplyQueue, write_wav_24k)

REPO = Path(__file__).resolve().parents[2]
POD = REPO / "benchmark" / "infinitetalk" / "pod"
AVTAR = Path(os.environ.get("AVTAR_DIR", REPO.parent / "Avtar"))
UPSTREAM = Path.home() / ".cache" / "uavatar-live" / "it-src-50aa0a9"
PRESENTER = Path(load_settings().presenter_image)


class _SlowRenderer:
    """Not cancellable once started (like the GPU worker). Records the order of renders."""
    name, label, is_fixture = "slow", "slow test renderer", True

    def __init__(self, s: float = 0.4):
        self.s, self.order, self.active, self.max_active = s, [], 0, 0
        self.lock = threading.Lock()

    def render(self, job: RenderJob) -> RenderResult:
        with self.lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            self.order.append(job.turn_id)
        time.sleep(self.s)
        with self.lock:
            self.active -= 1
        return RenderResult(ok=True, clip=job.job_dir / "x.mp4", render_s=self.s)


def _job(tmp: Path, turn: int) -> RenderJob:
    d = tmp / f"j{turn}"
    d.mkdir(parents=True, exist_ok=True)
    return RenderJob(job_id=f"job-{turn}", turn_id=turn, job_dir=d, text="hi")


def test_queue() -> None:
    print("Render queue")
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        r, states, results = _SlowRenderer(), [], []
        q = VideoReplyQueue(r, lambda tid, s, d: states.append((tid, s, d.get("waiting_for_previous"))),
                            lambda j, res: results.append(j.turn_id), log=lambda *_: None)
        q.submit(_job(tmp, 1))
        time.sleep(0.1)
        check(q.cancel(1) == "cancel_requested", "cancelling a running render asks the renderer (cannot stop it)")
        q.submit(_job(tmp, 2))
        check(states[-1] == (2, "rendering", True), "a new render waits while the old job still runs")
        q.submit(_job(tmp, 3))  # supersedes 2 before it starts
        check(q.wait_idle(5), "queue drains")
        check(r.max_active == 1, "never more than one render at a time")
        check(r.order == [1, 3], "superseded waiting turn never reaches the renderer")
        check(results == [3], "late result of the invalidated turn is discarded; only the current turn is delivered")
        outcomes = [(h["turn_id"], h["outcome"]) for h in q.history]
        check((1, "stale_result_discarded") in outcomes and (2, "superseded_before_start") in outcomes
              and (3, "delivered") in outcomes, "every job has a recorded outcome")
        q.submit(_job(tmp, 4))
        check(q.cancel(4) in ("dropped_pending", "cancel_requested"), "cancel right after submit is handled")
        q.close()
        check(q.wait_idle(5) and 4 not in results, "end of call: nothing delivered afterwards")


def _conv(video_renderer, tmp: Path, reply: str = "[[EMO:happy]] Hello! Nice to meet you."):
    from uav_backend.conversation import Conversation, Turn
    from uav_backend.llm import FixtureLLM
    from uav_backend.speech import Transcript
    ws = _FakeWS()
    conv = Conversation(ws, _FakeSTT(Transcript("Hello Nancy, who are you?", -0.1, 0.9, 0.0)), _FakeTTS(),
                        FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply=reply), load_settings(),
                        log=lambda *_: None, video_renderer=video_renderer, clips=ClipStore(), presenter=PRESENTER,
                        video_dir=tmp)
    conv.on_message({"type": "hello", "sampleRate": 16000, "mode": "video"})
    return conv, ws, Turn


def test_conversation_video() -> None:
    print("Conversation in video replies mode (fixture renderer)")
    if not PRESENTER.is_file():
        print("  SKIP: presenter image not found")
        return
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        fx = FixtureClipRenderer(PRESENTER, render_delay_s=0.2, queue_wait_s=0.05)
        conv, ws, Turn = _conv(fx, tmp)
        check(any(m["type"] == "mode" and m["mode"] == "video" and m["fixture"] for m in ws.sent),
              "hello mode=video switches the session and says the renderer is a fixture")
        turn = Turn(1)
        conv.turn = turn
        turn.m["speech_end"] = time.perf_counter()
        conv.reply_state(turn, "transcribing")
        conv.run_turn(turn, np.ones(16000, dtype="float32") * 0.01)
        conv.video_queue.wait_idle(20)
        types = [m["type"] for m in ws.sent]
        check("_audio" not in types, "no reply audio frames are sent in video mode")
        st = [m["state"] for m in ws.sent if m["type"] == "reply_state"]
        check(st == ["transcribing", "preparing", "rendering", "ready"], f"real state sequence ({st})")
        vids = [m for m in ws.sent if m["type"] == "video"]
        check(len(vids) == 1 and vids[0]["url"].startswith("/api/clip/") and vids[0]["fixture"],
              "clip URL sent once, marked fixture")
        token = vids[0]["url"][len("/api/clip/"):-4]
        clip = conv.clips.get(token)
        check(clip is not None and clip.is_file() and clip.stat().st_size > 1000, "clip exists and is served by token")
        caps = [m["text"] for m in ws.sent if m["type"] == "caption" and m["speaker"] == "avatar"]
        check(caps == ["Hello! Nice to meet you."], "only the final reply caption, sent with the clip")
        jd = clip.parent
        meta = json.loads((jd / "job.json").read_text())
        check(meta["emotion"] == "happy" and meta["reply_text"] == "Hello! Nice to meet you.", "job metadata saved")
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(jd / "speech.wav")], capture_output=True, text=True).stdout)
        check(abs(dur - max(MIN_RENDER_AUDIO_S, meta["reply_audio_s"])) < 0.01 and
              meta["trailing_silence_pad_s"] == round(max(0, MIN_RENDER_AUDIO_S - meta["reply_audio_s"]), 3),
              f"short reply padded with trailing silence to {MIN_RENDER_AUDIO_S} s (and recorded)")
        conv.on_message({"type": "playback", "event": "started", "turn_id": 1, "wait_ms": 0})
        check(conv.state == "speaking", "clip playback start -> speaking")
        conv.on_message({"type": "playback", "event": "ended", "turn_id": 1})
        m = [x for x in ws.sent if x["type"] == "metrics"][-1]
        check(m["mode"] == "video" and m["eos_to_video_playing_ms"] is not None and m["render_s"] is not None,
              "metrics carry speech-end -> playable video and render time")
        check(conv.state == "listening" and conv.turn is None, "after the clip ends: listening")
        check(conv.history[-1]["content"] == "Hello! Nice to meet you.", "delivered reply is remembered")

        # failure path
        fx.fail_turns = {2}
        turn = Turn(2)
        conv.turn = turn
        turn.m["speech_end"] = time.perf_counter()
        conv.run_turn(turn, np.ones(16000, dtype="float32") * 0.01)
        conv.video_queue.wait_idle(20)
        st2 = [m for m in ws.sent if m["type"] == "reply_state" and m["turn_id"] == 2]
        check(st2[-1]["state"] == "failed" and "Simulated" in st2[-1]["error"], "render failure is reported")
        check(conv.turn is None and conv.state == "listening", "failure returns to listening")

        # interruption while rendering: stale result rejected, next render waits for the old job
        fx.render_delay_s = 0.8
        turn = Turn(3)
        conv.turn = turn
        turn.m["speech_end"] = time.perf_counter()
        conv.run_turn(turn, np.ones(16000, dtype="float32") * 0.01)
        time.sleep(0.3)  # the job is now "running"
        conv.barge_onset_t = time.perf_counter()
        conv.cancel_turn(notify=True, reason="barge_in")
        check(any(m["type"] == "interrupt" and m["turn_id"] == 3 for m in ws.sent), "interrupt sent for turn 3")
        turn4 = Turn(4)
        conv.turn = turn4
        turn4.m["speech_end"] = time.perf_counter()
        conv.run_turn(turn4, np.ones(16000, dtype="float32") * 0.01)
        r4 = [m for m in ws.sent if m["type"] == "reply_state" and m["turn_id"] == 4 and m["state"] == "rendering"]
        check(r4 and r4[0]["waiting_for_previous"], "turn 4 waits for the still-running turn-3 job")
        conv.video_queue.wait_idle(20)
        check(not [m for m in ws.sent if m["type"] == "video" and m["turn_id"] == 3], "turn 3 clip never sent")
        check([m for m in ws.sent if m["type"] == "video" and m["turn_id"] == 4], "turn 4 clip delivered")
        oc = {h["turn_id"]: h["outcome"] for h in conv.video_queue.history}
        check(oc.get(3) == "stale_result_discarded", "turn 3 result discarded as stale")
        m3 = [x for x in ws.sent if x["type"] == "metrics" and x["turn_id"] == 3][-1]
        check(m3.get("render_cancel") == "cancel_requested" and m3.get("interrupted") == "barge_in",
              "interrupted turn metrics record the cancel attempt")
        conv.video_queue.close()


def test_contract_with_fake_worker() -> None:
    print("Worker contract (LocalPod + fake_worker.py; same files as it_server.py)")
    if not PRESENTER.is_file():
        print("  SKIP: presenter image not found")
        return
    with tempfile.TemporaryDirectory() as t:
        root, tmp = Path(t) / "pod", Path(t) / "local"
        (root / "srv").mkdir(parents=True)
        pod = LocalPod(root)
        rr = InfiniteTalkRemoteRenderer(pod, poll_s=0.1, log=lambda *_: None)

        def job(n: int) -> RenderJob:
            d = tmp / f"uav-t{n}"
            d.mkdir(parents=True)
            write_wav_24k(d / "speech.wav", np.zeros(24000 * 4, dtype=np.float32))
            (d / "ref.png").write_bytes(PRESENTER.read_bytes())
            return RenderJob(job_id=f"uav-t{n}", turn_id=n, job_dir=d, text="x")

        # 1) withdraw while still queued (worker not started yet)
        j0 = job(0)
        j0.cancel.set()
        res = rr.render(j0)
        check(res.cancelled_before_start, "cancel before upload never touches the pod")
        j1 = job(1)
        th = threading.Thread(target=lambda: setattr(j1, "res", rr.render(j1)))
        th.start()
        time.sleep(0.5)
        spec = json.loads((root / "srv" / "uav-t1.job").read_text())
        check(spec == {"dir": str(root / "jobs" / "uav-t1"), "prompt": AVTAR_DEMO_PROMPT},
              "job file = {dir, prompt} with the Avtar demo prompt")
        check((root / "jobs/uav-t1/ref.png").is_file() and (root / "jobs/uav-t1/speech.wav").is_file(),
              "inputs staged as ref.png + speech.wav in the job dir")
        j1.cancel.set()
        th.join(5)
        check(j1.res.cancelled_before_start and not (root / "srv/uav-t1.job").exists(),
              "queued job withdrawn by removing <id>.job")
        # 2) worker running: success, failure
        w = subprocess.Popen([sys.executable, str(POD / "fake_worker.py"), str(root), "--gen-s", "0.5",
                              "--fail-ids", "uav-t3"])
        try:
            j2 = job(2)
            res = rr.render(j2)
            check(res.ok and (j2.job_dir / "native.mp4").stat().st_size > 1000, "clip retrieved from the job dir")
            check((j2.job_dir / "server.json").is_file() and res.info.get("started_s") is not None,
                  "server.json retrieved; queue/start/done marks recorded")
            j3 = job(3)
            res = rr.render(j3)
            check(not res.ok and "simulated failure" in res.error, "worker failure (ok=false) surfaces its error")
            j4 = job(4)
            th = threading.Thread(target=lambda: setattr(j4, "res", rr.render(j4)))
            th.start()
            for _ in range(50):
                if (root / "srv/uav-t4.running").exists():
                    break
                time.sleep(0.05)
            j4.cancel.set()
            th.join(10)
            check(j4.res.ok and not j4.res.cancelled_before_start,
                  "a running job cannot be withdrawn: it finishes (the queue then discards it)")
        finally:
            (root / "srv" / "STOP").write_text("")
            w.wait(10)


def test_ssh_and_status() -> None:
    print("SSH transport and status parsing")
    p = SshPod("203.0.113.7", 41022, Path("C:/k/id_it_pod"), Path("C:/k/known_hosts"))
    argv = p.ssh_argv("true")
    check(argv[:3] == ["ssh", "-i", "C:\\k\\id_it_pod"] or argv[:3] == ["ssh", "-i", "C:/k/id_it_pod"],
          "ssh uses the per-pod key file (path only, never its contents)")
    check("BatchMode=yes" in argv and "-p" in argv and "41022" in argv and argv[-2] == "root@203.0.113.7",
          "non-interactive ssh to the pod's mapped port")
    st = parse_status('PHASE=done\nSERVER={"ok": true, "generate_s": 300.1}\nALIVE={"pid": 1, "t": 5}\nREADY=1\n')
    check(st.phase == "done" and st.server["generate_s"] == 300.1 and st.ready and st.alive["pid"] == 1,
          "status output parsed")
    check(parse_status("garbage").phase == "lost", "unparseable status = lost")


def test_pod_command() -> None:
    print("Pod worker command vs Avtar (pins and arguments)")
    sys.path.insert(0, str(POD))
    import worker_cmd
    cmd, inp = worker_cmd.build_cmd("/root/uav-it")
    if (AVTAR / "neural" / "inference" / "adapters" / "infinitetalk.py").is_file():
        sys.dont_write_bytecode = True  # read Avtar without writing __pycache__ into it
        sys.path.insert(0, str(AVTAR))
        try:
            from types import SimpleNamespace as S
            from neural.inference.adapters.infinitetalk import InfiniteTalkAdapter
            s = json.loads((AVTAR / "configs/bench/experiments/live_infinitetalk_480.json").read_text())
            s.pop("_doc", None)
            s["offload_model"] = "True"  # Avtar's own 1-GPU path (demo_generate.sh fallback)
            with tempfile.TemporaryDirectory() as t:
                a, _ = InfiniteTalkAdapter().build_cmd(S(image_path="/root/avtar/srv/none.png"),
                                                       S(audio_path="/root/avtar/srv/none.wav"), t,
                                                       {"model_settings": s})
            a = [x.replace("/root/avtar/ckpt", "/root/uav-it/ckpt") for x in a]
            norm = lambda c: [x for x in c[2:] if "input.json" not in x and not x.endswith("native")
                              and "generate_infinitetalk" not in x and "it_server" not in x]
            check(norm(a) == norm(cmd), "same arguments as Avtar's adapter (live 480 config, 1-GPU offload)")
        finally:
            sys.path.remove(str(AVTAR))
            sys.dont_write_bytecode = False
    else:
        print("  SKIP: Avtar checkout not found")
    for k, v in [("--size", "infinitetalk-480"), ("--sample_steps", "4"), ("--sample_shift", "2"),
                 ("--sample_text_guide_scale", "1.0"), ("--sample_audio_guide_scale", "2.0"), ("--base_seed", "42"),
                 ("--mode", "streaming"), ("--motion_frame", "9"), ("--offload_model", "True")]:
        check(cmd[cmd.index(k) + 1] == v, f"{k} {v}")
    man = json.loads((POD / "weights_manifest.json").read_text())
    revs = {e["repo"]: e["revision"] for e in man["entries"]}
    check(revs.get("MeiGen-AI/InfiniteTalk", "").startswith("d59847ebda") and
          revs.get("Wan-AI/Wan2.1-I2V-14B-480P", "").startswith("6b73f84e66") and
          all(("sha256" in f) or ("blob_sha1" in f) for e in man["entries"] for f in e["files"]),
          "weights pinned by commit, every file has a checksum")
    src = UPSTREAM / "generate_infinitetalk.py"
    if not src.is_file():
        print("  SKIP: upstream generate_infinitetalk.py @50aa0a9 not cached")
        return
    tree = ast.parse(src.read_text(encoding="utf-8"))
    fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    mod = ast.Module(body=[fns["_parse_args"], fns["_validate_args"]], type_ignores=[])
    import argparse
    import random
    sizes = {"infinitetalk-480": (640, 640), "infinitetalk-720": (960, 960)}
    g = {"argparse": argparse, "random": random, "WAN_CONFIGS": {"infinitetalk-14B": None}, "SIZE_CONFIGS": sizes,
         "SUPPORTED_SIZES": {"infinitetalk-14B": ("infinitetalk-480", "infinitetalk-720")},
         "str2bool": lambda v: str(v).lower() in ("true", "1", "yes")}
    exec(compile(mod, str(src), "exec"), g)
    old = sys.argv
    sys.argv = ["it_server.py", *cmd[4:]]
    try:
        args = g["_parse_args"]()
    finally:
        sys.argv = old
    check(args.size == "infinitetalk-480" and args.sample_steps == 4 and args.sample_shift == 2
          and args.offload_model is True and args.mode == "streaming" and args.max_frame_num == 2000
          and args.lora_scale in ([1.0], 1.0),
          "pinned upstream parser (50aa0a9) accepts every argument with the intended values")
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    check({"audio_prepare_single", "get_embedding", "custom_init", "_init_logging"} <= names,
          "functions it_server.py calls exist at the pinned commit")


if __name__ == "__main__":
    test_queue()
    test_ssh_and_status()
    test_pod_command()
    test_conversation_video()
    test_contract_with_fake_worker()
    print("done")
