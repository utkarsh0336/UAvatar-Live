"""What every picture of FlashHead Pro gets before it is sent (Clear in fh_stream_server.py). Made-up pictures, no model, no card."""
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark/flashhead/pod"))
from fh_stream_server import LOOK, Clear, Detail  # noqa: E402

SKIN, TIE, TOOTH = (120, 160, 210), (90, 120, 60), (190, 225, 195)  # blue, green, red


def portrait() -> np.ndarray:
    p = np.full((512, 512, 3), SKIN, np.uint8)
    p[420:, 230:290] = TIE
    return p


class ClearPictureTests(unittest.TestCase):
    def test_green_teeth_lose_the_green_and_a_green_tie_keeps_it(self):
        p = portrait()
        p[240:260, 230:290] = TOOTH
        b, g, r = Clear(portrait()).one(p)[250, 260].astype(int)
        self.assertLessEqual(g, max(b, r) + 2)
        np.testing.assert_allclose(Clear(portrait()).one(p)[470, 260], TIE, atol=2)

    def test_the_tie_may_move_with_him(self):
        moved = np.roll(portrait(), 18, axis=1)
        np.testing.assert_allclose(Clear(portrait()).one(moved)[470, 300], TIE, atol=2)

    def test_even_skin_stays_and_a_soft_line_gets_clearer_without_new_corners(self):
        p = np.full((512, 512, 3), SKIN, np.uint8)
        np.testing.assert_allclose(Clear(portrait()).one(p), p, atol=2)
        cv2.line(p, (100, 100), (200, 300), (80, 110, 150), 3, cv2.LINE_AA)
        soft = cv2.GaussianBlur(p, (0, 0), 1.2)
        out = Clear(portrait()).one(soft)
        self.assertLess(out[200, 150].sum(), soft[200, 150].sum())  # the dark line is darker
        self.assertLess(np.abs(out.astype(int) - soft)[:, 230:].max(), 3)  # and nothing appears where nothing was

    def test_all_pictures_of_a_step_in_order_and_the_given_ones_stay_as_they_are(self):
        step = np.stack([np.full((512, 512, 3), n, np.uint8) for n in (10, 60, 110)])
        before = step.copy()
        self.assertEqual([int(p[0, 0, 0]) for p in Clear(portrait())(step)], [10, 60, 110])
        np.testing.assert_array_equal(step, before)
        small = np.zeros((64, 64, 3), np.uint8)
        self.assertIs(Clear(portrait()).one(small), small)

    def test_pro_gets_this_and_lite_keeps_the_texture_of_the_portrait(self):
        self.assertEqual(LOOK, {"lite": Detail, "pro": Clear})


if __name__ == "__main__":
    unittest.main()
