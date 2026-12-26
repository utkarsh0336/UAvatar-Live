"""The stylus that the video model loses while a hand rises (trainer/steps/held.py), and the two halves of a turn. All pictures are drawn, so the right place is known."""
import unittest

import numpy as np

from trainer.steps import finish as f, held
from trainer.video import cv2

SKIN, SHIRT, WHITE = (205, 140, 115), (125, 150, 190), (250, 246, 250)


def at(i: int) -> tuple[np.ndarray, float]:
    """Where the stylus leaves the hand in picture i, and its angle."""
    part = min(1.0, max(0.0, (i - 1) / 8))
    return np.array([200.0 + 10 * np.sin(part * 3), 520 - 95 * part]), float(np.interp(i, [1, 12, 16], [-4, 12, 30]))


def picture(i: int, stylus: str) -> np.ndarray:
    """A shirt, a hand that comes to a point at the top, and the stylus: "up", "front" or nothing."""
    p = np.zeros((640, 640, 4), np.uint8)
    p[250:, 90:420] = (*SHIRT, 255)
    out, angle = at(i)
    x, y = out
    way = held._way(angle)
    line = lambda a, b, thick: cv2.line(p, tuple((a * 16).astype(int).tolist()), tuple((b * 16).astype(int).tolist()), (*WHITE, 255), thick, cv2.LINE_AA, 4)
    if stylus == "up":
        line(out - way * 36, out + way * 24, 7)
    cv2.fillPoly(p, [np.int32([[x - 5, y - 3], [x + 5, y - 3], [x + 38, y + 40], [x + 30, y + 88], [x - 30, y + 88], [x - 38, y + 40]])], (*SKIN, 255), cv2.LINE_AA)
    if stylus == "up":
        line(out, out + way * 24, 7)
    if stylus == "front":
        line(out - way * 10, out - way * 3, 5)
        line(out + way * 11, out + way * 92, 7)
    return p


def clip(lost: range, upto: int = 17) -> np.ndarray:
    return np.stack([picture(i, "" if i in lost else "up" if i < lost.start else "front") for i in range(upto)])


class TheLostStylus(unittest.TestCase):
    def test_it_is_put_where_the_hand_holds_it(self):
        layers = clip(range(2, 11))
        found, _, _ = held.places(layers, 16)
        self.assertEqual(sorted(found), list(range(2, 16)))
        for i, p in found.items():
            place, angle = at(i)
            self.assertLess(np.linalg.norm(p.out - place), 4.5, i)
            self.assertLess(abs(p.angle - angle), 5, i)
        self.assertEqual([found[i].front for i in (2, 9, 10, 11, 12, 15)], [0, 0, 0.3, 0.65, 1, 1])  # the hand uncovers it bit by bit
        whole, drawn = held.put_back(layers, 16)
        self.assertEqual(drawn, sorted(found))
        for i in (5, 9):
            x, y = (found[i].out - held._way(found[i].angle) * found[i].above * 0.5).round().astype(int)
            self.assertGreater(int(whole[i, y, x, :3].min()), 200, i)  # above the hand it is white now
            self.assertLess(int(layers[i, y, x, :3].min()), 150, i)
        for i in (0, 1, 16):
            np.testing.assert_array_equal(whole[i], layers[i])

    def test_a_whole_stylus_is_not_touched(self):
        layers = np.stack([picture(i, "front") for i in range(17)])
        whole, drawn = held.put_back(layers, 16)
        self.assertEqual(drawn, [])
        self.assertIs(whole, layers)

    def test_it_is_refused_where_the_place_is_not_sure(self):
        for name, layers in (("no stylus in the middle", clip(range(2, 17))), ("none at the beginning", clip(range(0, 11)))):
            with self.subTest(name), self.assertRaises(held.Lost):
                held.put_back(layers, 16)
        gone = clip(range(2, 11))
        gone[6, ..., :3] = SHIRT
        with self.assertRaises(held.Lost):
            held.put_back(gone, 16)
        same, check, drawn = f.with_stylus(gone, False)
        self.assertEqual((same is gone, check.ok, drawn), (True, False, []))

    def test_backwards_it_is_the_same(self):
        layers = clip(range(2, 11))
        layers = np.concatenate([layers, np.repeat(layers[-1:], 16, 0)])
        there, _, drawn = f.with_stylus(layers, False)
        back, check, other = f.with_stylus(layers[::-1], True)
        np.testing.assert_array_equal(there, back[::-1])
        self.assertTrue(check.ok)
        self.assertEqual(other, [32 - i for i in drawn][::-1])


class TheTwoHalves(unittest.TestCase):
    def test_a_step_in_the_light_is_shared_out(self):
        one = np.zeros((160, 160, 4), np.uint8)
        one[40:, 40:120] = (120, 140, 170, 255)
        for jump in (16, 17):  # forwards, backwards
            layers = np.stack([one] * 33)
            layers[jump:, 40:, 40:120, :3] = (144, 168, 204)
            even = f.no_step(layers, 16)
            light = even[:, 100, 80, 0].astype(int)
            self.assertLess(np.abs(np.diff(light)).max(), 6)
            np.testing.assert_array_equal(even[[0, 32]], layers[[0, 32]])


class ASleeveAtTheEdge(unittest.TestCase):
    def turn(self, most: float) -> np.ndarray:
        """A round elbow that goes `most` pixels out of the picture in the middle of the clip."""
        layers = np.zeros((33, 640, 640, 4), np.uint8)
        for i in range(33):
            x = 40 - (40 + most) * np.sin(np.pi * i / 32) ** 8
            cv2.circle(layers[i], (int((x + 60) * 16), 550 * 16), 60 * 16, (*SHIRT, 255), -1, cv2.LINE_AA, 4)
        return layers

    def test_it_gets_free_room_and_the_ends_stay(self):
        layers = self.turn(2)
        moved = f.inside(layers)
        self.assertTrue((layers[16, :, 0, 3] > 128).any())
        self.assertFalse((moved[:, :, :2, 3] > 128).any())
        np.testing.assert_array_equal(moved[[0, -1]], layers[[0, -1]])
        first = [int((p[..., 3] > 128).any(0).argmax()) for p in moved[12:21]]
        self.assertLess(np.abs(np.diff(first)).max(), 14)

    def test_too_much_or_too_long_is_left_for_the_check(self):
        for layers in (self.turn(14), np.repeat(self.turn(2)[16:17], 33, 0)):
            self.assertIs(f.inside(layers), layers)


if __name__ == "__main__":
    unittest.main()
