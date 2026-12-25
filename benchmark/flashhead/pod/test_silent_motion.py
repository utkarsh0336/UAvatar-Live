from __future__ import annotations

import json
import socket
import struct
import threading
import unittest
from types import SimpleNamespace

import numpy as np

from fh_stream_server import CachedSilentMotion, IdleLib, Session


class SilentMotionTests(unittest.TestCase):
    def test_cache_encodes_once_and_turns_without_skipping_endpoints(self):
        calls = []
        frames = [np.full((2, 2, 3), i, np.uint8) for i in range(4)]
        def encode(frame):
            calls.append(int(frame[0, 0, 0]))
            return bytes([calls[-1]])
        cache = CachedSilentMotion(frames, encode)
        self.assertEqual([cache.next()[1][0] for _ in range(8)], [0, 1, 2, 3, 2, 1, 0, 1])
        self.assertEqual(calls, [0, 1, 2, 3])

    def test_presence_changes_only_at_a_segment_boundary(self):
        lib = IdleLib.__new__(IdleLib)
        lib.clips, lib.states, lib.hd_ok = [[0, 1], [10, 11]], ["idle", "listening"], False
        lib.rng = np.random.default_rng(7)
        lib.cur, lib.i, lib.state = [(0, 0), (0, 1)], 0, "idle"
        self.assertEqual(lib.next(), (0, None))
        lib.set_presence("listening")
        self.assertEqual(lib.next(), (1, None))
        self.assertEqual(lib.next(), (10, None))
        lib.set_presence("thinking")  # no thinking clip in this minimal library
        self.assertIn(0, [lib.next()[0] for _ in range(4)])

    def test_cached_idle_wire_frames_do_not_call_gpu(self):
        counter = []
        def fail_step(audio):
            counter.append(audio)
            raise AssertionError("idle must not call the GPU")
        lib = CachedSilentMotion([np.zeros((2, 2, 3), np.uint8)] * 4, lambda _: b"test")
        a, b = socket.socketpair()
        with a, b, b.makefile("rb") as f:
            b.settimeout(2)
            worker = SimpleNamespace(lib=lib, model_type="pro", idle_source="FlashHead cached silent motion",
                                     hd=None, load_s=0, slice=28, step_s=0.5, step=fail_step)
            session = Session(a, worker, SimpleNamespace())
            t = threading.Thread(target=session.run)
            t.start()
            try:
                n, = struct.unpack("<I", f.read(4))
                hello = f.read(n)
                self.assertEqual(json.loads(hello[1:])["idle"], "FlashHead cached silent motion")
                for _ in range(3):
                    n, = struct.unpack("<I", f.read(4))
                    frame = f.read(n)
                    self.assertEqual(frame[:2], b"F\x00")
                self.assertEqual(counter, [])
            finally:
                b.shutdown(socket.SHUT_RDWR)
                t.join(2)
                self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()
