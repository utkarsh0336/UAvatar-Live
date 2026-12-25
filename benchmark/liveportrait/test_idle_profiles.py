"""CPU checks for the authored facial motion controls, not visual acceptance."""
import unittest

import numpy as np

from idle_behaviour import generate


class IdleProfileTests(unittest.TestCase):
    def test_motion_bounds_and_neutral_transitions(self):
        for state, duration in (("idle", 30), ("listening", 30), ("thinking", 4)):
            for seed in range(24):
                with self.subTest(state=state, seed=seed):
                    track = generate(state, duration, seed)
                    self.assertTrue(all(np.isfinite(x).all() for x in track.ch.values()))
                    self.assertTrue(track.neutral_frames()[0] and track.neutral_frames()[-1])
                    self.assertLessEqual(track.ch["smile"].max(), (0.27 if state == "listening" else 0.4) + 1e-8)
                    self.assertLessEqual(track.ch["brow"].max(), 0.63 + 1e-8)
                    self.assertLess(max(np.max(np.abs(np.diff(track.ch[k]))) for k in ("pitch", "yaw", "roll")), 0.75)


if __name__ == "__main__":
    unittest.main()
