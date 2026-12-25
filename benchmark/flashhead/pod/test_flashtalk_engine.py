"""CPU-only checks of the FlashTalk engine wiring with a fake model. Not evidence of FlashTalk quality or speed."""
from __future__ import annotations

import os
import queue
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from flashtalk_engine import CMD_STEP, SPF, FlashTalk, valid_frame_num  # noqa: E402


class FakeTensor:
    def __init__(self, a):
        self.a = np.array(a)

    def __getitem__(self, k):
        return FakeTensor(self.a[k])

    def item(self):
        return self.a.reshape(-1)[0].item()

    def to(self, _dev):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self.a


def fake_torch():
    t = types.SimpleNamespace(int64=np.int64, float32=np.float32)
    t.tensor = lambda v, dtype=None, device=None: FakeTensor(np.array(v, dtype=dtype))
    t.from_numpy = lambda a: FakeTensor(a.copy())
    t.empty = lambda n, dtype=None, device=None: FakeTensor(np.zeros(n, dtype=dtype))
    t.cuda = types.SimpleNamespace(synchronize=lambda: None)
    return t


def fake_ft(calls, h=8, w=4):
    params = {"frame_num": 33, "motion_frames_num": 5, "tgt_fps": 25, "sample_rate": 16000,
              "cached_audio_duration": 8, "height": h, "width": w}

    class Pipe:
        device = "cpu"

    def run_pipeline(pipe, emb):
        calls.append(float(emb[-1]))
        n = params["frame_num"]
        # RGB frames whose red channel encodes the frame index, green the last audio sample
        frames = np.zeros((n, h, w, 3), np.float32)
        frames[..., 0] = np.arange(n)[:, None, None]
        frames[..., 1] = 200
        return FakeTensor(frames)

    return types.SimpleNamespace(
        infer_params=params,
        get_pipeline=lambda **kw: Pipe(),
        get_base_data=lambda pipe, **kw: None,
        get_audio_embedding=lambda pipe, arr, s, e: arr,
        run_pipeline=run_pipeline,
    )


class FakeDist:
    """Two in-process ranks: rank 0's broadcast fills each follower's queue."""

    def __init__(self):
        self.q = queue.Queue()

    def for_rank(self, rank):
        outer = self

        class D:
            def broadcast(self, tensor, src=0):
                if rank == 0:
                    outer.q.put(tensor.a.copy())
                else:
                    tensor.a[...] = outer.q.get(timeout=5)
        return D()


def make(rank=0, world=1, dist=None, calls=None, **kw):
    env = {"WORLD_SIZE": str(world), "RANK": str(rank)}
    with patch.dict(os.environ, env):
        return FlashTalk(Path("."), Path("ckpt"), Path("w2v"), Path("nancy.png"), 7, ft=fake_ft(calls if calls is not None else []),
                         torch_mod=fake_torch(), dist=dist, **kw)


class FlashTalkEngineTests(unittest.TestCase):
    def test_single_gpu_chunk_shape_order_and_colour(self):
        calls = []
        ft = make(calls=calls)
        self.assertEqual(ft.slice, 28)
        self.assertEqual(len(calls), 4)  # 3 warm-up + 1 colour sample, all before serving
        out = ft.step(np.full(28 * SPF, 0.5, np.float32))
        self.assertEqual(out.shape, (28, 8, 4, 3))
        self.assertEqual(out.dtype, np.uint8)
        self.assertEqual(out[0, 0, 0, 2], 5)  # motion frames dropped; RGB red index lands in BGR channel 2
        self.assertEqual(out[0, 0, 0, 1], 200)
        self.assertEqual(calls[-1], 0.5)  # newest audio is at the end of the rolling window
        with self.assertRaises(ValueError):
            ft.step(np.zeros(100, np.float32))

    def test_shorter_chunk_must_be_valid_for_the_vae(self):
        self.assertTrue(valid_frame_num(17, 5))
        self.assertFalse(valid_frame_num(16, 5))
        self.assertFalse(valid_frame_num(5, 5))
        self.assertEqual(make(frame_num=17).slice, 12)
        with self.assertRaises(ValueError):
            make(frame_num=20)

    def test_two_ranks_run_identical_steps_in_lockstep(self):
        fd = FakeDist()
        follower_calls = []
        follower = make(rank=1, world=2, dist=fd.for_rank(1), calls=follower_calls)
        self.assertIsNone(follower.sample)  # helpers never warm up on their own
        t = threading.Thread(target=follower.follow, daemon=True)
        t.start()
        leader_calls = []
        leader = make(rank=0, world=2, dist=fd.for_rank(0), calls=leader_calls)
        leader.step(np.full(28 * SPF, 0.25, np.float32))
        leader.stop()
        t.join(timeout=5)
        self.assertFalse(t.is_alive(), "follower must exit on stop")
        self.assertEqual(leader_calls, follower_calls)
        self.assertEqual(len(leader_calls), 5)
        self.assertEqual(leader_calls[-1], 0.25)

    def test_step_command_constant(self):
        self.assertEqual(CMD_STEP, 1)


if __name__ == "__main__":
    unittest.main()
