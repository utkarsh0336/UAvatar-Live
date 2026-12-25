"""The real checks of an uploaded photo: is it a picture, size, light, one person."""
import io
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import numpy as np
from PIL import Image

from ..checks import photos, problem
from .helper import KIT, MODELS, drawn


def say(picture: Image.Image, found: int | None = 1, place="head_front") -> str:
    with mock.patch.object(photos, "count_faces", return_value=found):
        return problem(photos.check(picture, place))


def grey(width: int, height: int, light: int) -> Image.Image:
    return Image.new("RGB", (width, height), (light, light, light))


class Photos(unittest.TestCase):
    def test_size_and_light(self):
        self.assertEqual(say(grey(1024, 700, 128)), "")
        self.assertEqual(say(grey(1023, 1000, 128)), "Too small: 1,023 pixels")
        self.assertEqual([say(grey(1200, 1200, light)) for light in (49, 50, 238, 240)], ["Too dark", "", "", "Too bright"])

    def test_one_person(self):
        photo = grey(1200, 1200, 128)
        self.assertEqual([say(photo, found) for found in (0, 1, 3)], ["No face found", "", "3 people in the picture"])
        self.assertEqual([say(photo, 0, place) for place in ("head_back", "body_back", "hand_with_stylus", "")], [""] * 4)  # no face, or nobody knows yet what it shows
        self.assertEqual(say(photo, 2, "head_back"), "2 people in the picture")
        with mock.patch.object(photos, "count_faces", return_value=None):
            found = photos.check(photo, "head_front")
        self.assertEqual((found[2].ok, found[2].value, problem(found)), (None, None, ""))  # it could not be checked: that is said, but it does not stop anything
        self.assertIn("the face finder is missing", found[2].say)
        self.assertEqual([(c.name, c.limit.min, c.limit.max) for c in found], [("size", 1024, None), ("light", 50, 238), ("one person", 1, 1)])

    def test_what_is_a_photo(self):
        for kind in ("JPEG", "PNG", "WEBP", "HEIF"):
            with self.subTest(kind):
                self.assertEqual(photos.open_photo(io.BytesIO(drawn(kind=kind))).size, (1100, 1300))
        for data in (b"", b"%PDF-1.7", drawn(kind="GIF"), drawn(kind="TIFF"), drawn()[:300], drawn(kind="PNG")[:2000]):
            self.assertIsNone(photos.open_photo(io.BytesIO(data)))

    def test_it_stands_upright_and_has_no_notes(self):
        exif = Image.Exif()
        exif[0x0112], exif[0x010F] = 6, "A phone"  # turned by 90 degrees
        photo = photos.open_photo(io.BytesIO(drawn(exif=exif.tobytes(), comment=b"a note")))
        self.assertEqual((photo.size, photo.info, dict(photo.getexif())), ((1300, 1100), {}, {}))

    @unittest.skipUnless((MODELS / photos.FACES).is_file(), "the face finder is missing on this device")
    def test_the_real_face_finder(self):
        with ThreadPoolExecutor(8) as pool:  # many photos at the same time
            self.assertEqual(set(pool.map(photos.count_faces, [grey(1024, 1024, 128)] * 80)), {0})
        if KIT.is_dir():
            front, back = (Image.open(KIT / f"photos/{name}.png").convert("RGB") for name in ("head_front", "head_back"))
            two = Image.fromarray(np.hstack([np.asarray(front)] * 2))
            self.assertEqual([photos.count_faces(p) for p in (front, back, two)], [1, 0, 2])
