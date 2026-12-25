"""The real checks: size, light, one person, and the green behind a clip."""
import io
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import numpy as np
from PIL import Image

from ..gpu.practice import Practice
from ..settings import big
from ..steps import checks
from .client import drawn


def say(picture: Image.Image, found: int | None = 1, place="head_front") -> str:
    with mock.patch.object(checks, "count_faces", return_value=found):
        return checks.problem(checks.photo(picture, place))


class Photos(unittest.TestCase):
    def test_size_and_light(self):
        good = Image.new("RGB", (1024, 700), (128, 128, 128))
        self.assertEqual(say(good), "")
        self.assertEqual(say(good.resize((1023, 1000))), "Too small: 1,023 pixels")
        self.assertEqual(say(Image.new("RGB", (1200, 1200), (49, 49, 49))), "Too dark")
        self.assertEqual(say(Image.new("RGB", (1200, 1200), (240, 240, 240))), "Too bright")

    def test_one_person(self):
        photo = Image.new("RGB", (1200, 1200), (128, 128, 128))
        self.assertEqual(say(photo, 0), "No face found")
        self.assertEqual(say(photo, 3), "3 people in the picture")
        self.assertEqual(say(photo, 0, "head_back"), "")  # from behind there is no face
        with mock.patch.object(checks, "count_faces", return_value=None):
            found = checks.photo(photo, "head_front")
        self.assertIsNone(found[2]["ok"])
        self.assertTrue(checks.passed(found))  # it could not be checked: that is said, but it does not stop anything

    def test_a_phone_photo_is_upright_and_forgets_where_it_was_taken(self):
        notes = Image.Exif()
        notes[0x0112] = 6  # turned by 90 degrees
        notes[0x010F] = "A phone"
        photo = checks.open_photo(drawn((1200, 900), exif=notes))
        self.assertEqual(photo.size, (900, 1200))
        out = io.BytesIO()
        photo.save(out, "JPEG")
        self.assertNotIn(b"A phone", out.getvalue())

    def test_what_is_no_photo(self):
        for data in (b"", b"%PDF-1.7", drawn(kind="GIF"), drawn()[:300]):
            self.assertIsNone(checks.open_photo(data))
        self.assertIsNotNone(checks.open_photo(drawn(kind="PNG")))

    @unittest.skipUnless((big("models") / checks.FACES).is_file() and Practice().kit.is_dir(), "needs the face finder and the kit")
    def test_the_real_face_finder_on_the_kit(self):
        front, back = (Image.open(Practice().kit / f"photos/{n}.png").convert("RGB") for n in ("head_front", "head_back"))
        two = Image.fromarray(np.hstack([np.asarray(front)] * 2))
        self.assertEqual([checks.count_faces(p) for p in (front, back, two)], [1, 0, 2])


    @unittest.skipUnless((big("models") / checks.FACES).is_file(), "the face finder is missing on this device")
    def test_two_avatars_are_checked_at_the_same_time(self):
        photo = Image.new("RGB", (1024, 1024), (128, 128, 128))
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(set(pool.map(checks.count_faces, [photo] * 80)), {0})


class Clips(unittest.TestCase):
    def test_the_green_has_to_stay_clean(self):
        both = Practice()._frame("nobody")  # without the kit: the drawn figure
        self.assertTrue(checks.passed(checks.clip_picture(np.asarray(both))))
        dirty = both.copy()
        dirty.paste((150, 140, 130), (400, 20, 460, 60))
        self.assertEqual(checks.problem(checks.clip_picture(np.asarray(dirty))), "the background was not clean")

    def test_a_photo_without_a_cut_out_is_not_blamed(self):
        photo = np.full((960, 480, 3), 255, np.uint8)  # the mask says: the teacher is everywhere
        self.assertEqual([c["ok"] for c in checks.clip_picture(photo)], [None])
