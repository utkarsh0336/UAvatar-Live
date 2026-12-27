"""The real checks: a photo (size, light, one person, side, hands, same face, doubles), a clip (its six checks without a GPU) and a voice.

The rules are tested everywhere. With the kit and the small models on this device, Eitan's and Noa's pictures and the clips drawn from Eitan's
cut-outs are tested too: they are what prompt 5 measured.
"""
import base64
import io
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageOps

from .. import small_models
from ..checks import clips, photos, problem, seeing, voice
from ..settings import data
from ..video import cv2
from . import drawn_clips
from .helper import KIT, MODELS, drawn

NOA = data() / "site-media/studio/noa"  # the photos of the preview's second person, 720 pixels: too small for an upload, good for a comparison
MODELS_HERE = not small_models.missing()
# A grey HEIC picture of 1100 x 1300 pixels, 1.5 KB. pi-heif only reads, so it was written once with another program.
HEIC = base64.b64decode(
    "AAAAHGZ0eXBoZWljAAAAAG1pZjFoZWljbWlhZgAAAVltZXRhAAAAAAAAACFoZGxyAAAAAAAAAABwaWN0AAAAAAAAAAAAAAAAAAAAACJpbG9jAAAAAERAAAEA"
    "AQAAAAABfQABAAAAAAAABEsAAAAjaWluZgAAAAAAAQAAABVpbmZlAgAAAAABAABodmMxAAAAAA5waXRtAAAAAAABAAAA2WlwcnAAAAC6aXBjbwAAAHtodmND"
    "AQNwAAAAkAAAAAAAePAA/P34+AAADwNgAAEAGEABDAH//wNwAAADAJAAAAMAAAMAeLoCQGEAAQAuQgEBA3AAAAMAkAAAAwAAAwB4oAIogBRnd5bqSSmubgIa"
    "DAgAAAMAyAAAAwAIQGIAAQAHRAHBcrBiQAAAABNjb2xybmNseAABAA0ABoAAAAAUaXNwZQAAAAAAAARMAAAFFAAAABBwaXhpAAAAAAMICAgAAAAXaXBtYQAA"
    "AAAAAAABAAEEgQIDBAAABFNtZGF0AAAERygBrxMKm+yxxvvttttssssssssssubIaFPqHzhU+UYaBykUz9P9moMXQAAGsAANUAC3AAADAAADAAADAAADAAAD"
    "AAADAAADAAADAAADAAADAAC4gKMZ6xboAAD2AALMABvAAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAAJKJMAAREAC0AAAAMAAAMAAAMAAAMA"
    "AAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAIyAhwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAvIAAAAMAAAMAAAMA"
    "AAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAxoAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAyIAAAAMA"
    "AAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAecAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAAxYAAA"
    "AwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAeMAAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAAAMAANGA"
    "AAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAFNAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAHT"
    "AAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAMWAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAR0"
    "AAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAX8AAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAd8"
    "AAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAooAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAwo"
    "AAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAzIAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADAAADABBQ"
    "AMJ8gAAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAA"
    "AwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAAAwAFbA=="
)


def setUpModule():
    """The networks would take every processor, and the other tests run beside these: two are enough."""
    cv2.setNumThreads(2)


def grey(width: int, height: int, light: int) -> Image.Image:
    return Image.new("RGB", (width, height), (light, light, light))


def say(picture: Image.Image, found: int | None = 1, place="head_front") -> str:
    with mock.patch.object(photos, "see", return_value=photos.Seen(faces=found)):
        return problem(photos.check(picture, place))


def face(height=300) -> seeing.Face:
    return seeing.Face(np.array([100, 100, height * 0.8, height, *[0] * 10, 0.9], np.float32))


def seen(degrees: float | None, sure=1.0, frame="head", faces=1) -> photos.Seen:
    s = photos.Seen(faces=faces, face=face() if faces else None, turn=None if degrees is None else (degrees, sure), frame=frame)
    s.view = photos._view(s)
    return s


class Photos(unittest.TestCase):
    def test_a_blurred_photo_and_one_without_a_person(self):
        from PIL import ImageFilter
        sharp = grey(1200, 1200, 128)
        for i in range(12):  # shapes with sharp edges, as a face and its background have
            ImageDraw.Draw(sharp).ellipse((60 + 80 * i, 100 + 60 * i, 400 + 60 * i, 500 + 50 * i), fill=(30 + 18 * i,) * 3)
        self.assertTrue(photos.sharp(sharp).ok)
        self.assertEqual(photos.sharp(sharp.filter(ImageFilter.GaussianBlur(12))).say, "Too blurred")
        self.assertIsNone(photos.sharp(grey(1200, 1200, 128)).ok)  # one colour: nothing to judge, and it stops nothing
        self.assertEqual(say(grey(1200, 1200, 128), found=0, place=""), "No person found")  # nobody knows the place, and nothing is there
        self.assertEqual(say(grey(1200, 1200, 128), found=0, place="head_back"), "")  # from behind there may be no face

    def test_a_picture_bomb_is_never_decoded(self):
        import struct
        import zlib
        from io import BytesIO
        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        for side, said in ((12000, "12,000 × 12,000"), (20000, "more than 200 million pixels")):  # once and twice the limit: Pillow would only warn at 12,000
            ihdr = struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)
            bomb = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\0" * 64)) + chunk(b"IEND", b"")
            self.assertEqual(photos.too_many_pixels(BytesIO(bomb)), said)
            self.assertIsNone(photos.open_photo(BytesIO(bomb)))
        self.assertIsNone(photos.too_many_pixels(BytesIO(b"no picture")))

    def test_size_and_light(self):
        self.assertEqual(say(grey(1024, 700, 128)), "")
        self.assertEqual(say(grey(1023, 1000, 128)), "Too small: 1,023 pixels")
        self.assertEqual([say(grey(1200, 1200, light)) for light in (49, 50, 238, 240)], ["Too dark", "", "", "Too bright"])

    def test_one_person(self):
        photo = grey(1200, 1200, 128)
        self.assertEqual([say(photo, found) for found in (0, 1, 3)], ["No face found", "", "3 people in the picture"])
        self.assertEqual([say(photo, 0, place) for place in ("head_back", "body_back", "hand_with_stylus")], [""] * 3)  # no face
        self.assertEqual(say(photo, 0, ""), "No person found")  # nobody knows yet what it shows, and there is no face, no body, no hand (the studio's review, 27 Dec 2026)
        self.assertEqual(say(photo, 2, "head_back"), "2 people in the picture")
        with mock.patch.object(photos, "see", return_value=photos.Seen(faces=None)):
            found = photos.check(photo, "head_front")
        self.assertEqual((found[2].ok, found[2].value, problem(found)), (None, None, ""))  # it could not be checked: that is said, but it does not stop anything
        self.assertIn("the face finder is missing", found[2].say)
        self.assertEqual([(c.name, c.limit.min, c.limit.max) for c in found],
                         [("size", 1024, None), ("light", 50, 238), ("one person", 1, 1), ("right side", None, None), ("hands", None, 2)])

    def test_what_is_a_photo(self):
        for kind in ("JPEG", "PNG", "WEBP"):
            with self.subTest(kind):
                self.assertEqual(photos.open_photo(io.BytesIO(drawn(kind=kind))).size, (1100, 1300))
        heic = photos.open_photo(io.BytesIO(HEIC))
        self.assertEqual((heic.size, heic.getpixel((9, 9))), ((1100, 1300), (170, 170, 170)))
        for data_ in (b"", b"%PDF-1.7", drawn(kind="GIF"), drawn(kind="TIFF"), drawn()[:300], drawn(kind="PNG")[:2000], HEIC[:700]):
            self.assertIsNone(photos.open_photo(io.BytesIO(data_)))

    def test_it_stands_upright_and_has_no_notes(self):
        exif = Image.Exif()
        exif[0x0112], exif[0x010F] = 6, "A phone"  # turned by 90 degrees
        photo = photos.open_photo(io.BytesIO(drawn(exif=exif.tobytes(), comment=b"a note")))
        self.assertEqual((photo.size, photo.info, dict(photo.getexif())), ((1300, 1100), {}, {}))

    def test_colours_with_a_profile(self):
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        for profile in (srgb, b"not a profile"):  # a profile that cannot be read leaves the colours as they are
            with self.subTest(len(profile)):
                photo = photos.open_photo(io.BytesIO(drawn(light=(200, 120, 40), icc_profile=profile)))
                self.assertEqual(photo.info, {})
                self.assertLessEqual(max(abs(a - b) for a, b in zip(photo.getpixel((5, 5)), (200, 120, 40))), 3)

    def test_doubles(self):
        photo = grey(1100, 1300, 150)
        ImageDraw.Draw(photo).ellipse((300, 200, 800, 900), fill=(90, 60, 50))
        again = io.BytesIO()
        photo.resize((550, 650)).save(again, "WEBP", quality=60)
        other = photo.copy()
        ImageDraw.Draw(other).rectangle((0, 1000, 1099, 1299), fill=(40, 40, 40))
        prints = [photos.fingerprint(p) for p in (photo, Image.open(again).convert("RGB"), other)]
        self.assertEqual((photos.double(prints[0], prints[1]), photos.double(prints[0], prints[2])), (True, False))

    def test_the_side_of_the_head(self):
        """Left and right are the sides of the picture: a face that looks to the left edge has negative degrees."""
        views = [seen(d).view for d in (0, -14, 14, -30, 30, -50, 50)]
        self.assertEqual(views, ["front", "front", "front", "45_left", "45_right", "90_left", "90_right"])
        self.assertEqual((seen(20, sure=0.1).view, seen(None, faces=0).view), ("back", ""))  # hair that the mesh does not believe; nothing at all
        ok = lambda s, place: photos._side(s, place).ok  # noqa: E731
        self.assertEqual([ok(seen(-30), "head_45_left"), ok(seen(30), "head_45_left"), ok(seen(0), "head_45_left"), ok(seen(-50), "head_45_left")], [True, False, False, False])
        self.assertEqual([ok(seen(-50), p) for p in ("head_90_left", "head_135_left", "body_90_right")], [True, True, False])  # 90 and 135 degrees pass for each other
        self.assertEqual([ok(seen(30), p) for p in ("board_pointing", "board_looking_back", "board_explaining")], [True, True, False])
        self.assertIsNone(ok(seen(30), "hand_with_stylus"))
        self.assertEqual(photos._side(seen(30), "head_45_left").say, "This photo shows the head from 45° right, not from 45° left")

    def test_the_place_that_the_program_chooses(self):
        self.assertEqual([seen(d).place for d in (0, -30, 50)], ["head_front", "head_45_left", "head_90_right"])
        self.assertEqual((seen(0, frame="half").place, seen(None, faces=0, frame="").place), ("", ""))  # at the board, or nothing seen: I choose

    def test_same_face(self):
        front, close, far = np.array([1.0, 0, 0]), np.array([0.8, 0.6, 0]), np.array([0.3, 0.95, 0])
        same = lambda mine, place, front=front, view="": photos.same_face(mine, True, view, place, front)  # noqa: E731
        self.assertEqual([(c.name, c.ok) for c in (same(close, "head_45_left"), same(far, "head_45_left"), same(far, "head_90_left"))],
                         [("same face", True), ("same face", False), ("same face from the side", False)])
        self.assertEqual(same(np.array([0.45, 0.89, 0]), "body_90_right").ok, True)  # 0.45: enough from the side, not from the front
        self.assertEqual(same(np.array([0.45, 0.89, 0]), "body_45_right").say, "This looks like another person: face score 0.45, at least 0.50")
        self.assertEqual([same(far, p) for p in ("head_front", "head_back", "head_135_left", "board_writing", "hand_with_stylus")], [None] * 5)  # itself, or no face to compare
        self.assertEqual((same(far, "head_neutral", None).ok, same(far, "head_neutral", None).say), (None, "Not checked yet: first a photo from the front"))
        self.assertEqual(same(close, "", view="45_right").name, "same face")  # without a place, what the program saw counts

    @unittest.skipUnless((MODELS / photos.FACES).is_file(), "the face finder is missing on this device")
    def test_the_real_face_finder(self):
        with ThreadPoolExecutor(8) as pool:  # many photos at the same time
            self.assertEqual(set(pool.map(photos.count_faces, [grey(1024, 1024, 128)] * 80)), {0})
        if KIT.is_dir():
            front, back = (Image.open(KIT / f"photos/{name}.png").convert("RGB") for name in ("head_front", "head_back"))
            two = Image.fromarray(np.hstack([np.asarray(front)] * 2))
            self.assertEqual([photos.count_faces(p) for p in (front, back, two)], [1, 0, 2])

    @unittest.skipUnless(MODELS_HERE and KIT.is_dir() and NOA.is_dir(), "the kit or the small models are missing on this device")
    def test_eitan_and_noa(self):
        """Prompt 5: Eitan's 27 pictures pass, each at its place. Noa's pictures against Eitan's front photo are another person."""
        front = photos.face_print(photos.open_photo(KIT / "photos/head_front.png"))
        for file in sorted((KIT / "photos").glob("*.png")):
            with self.subTest(file.stem):
                found = photos.check(photos.open_photo(file), file.stem, front)
                self.assertEqual([c.name for c in found if c.ok is False], [])
                self.assertTrue(file.stem == "hand_with_stylus" or next(c for c in found if c.name == "right side").ok)
        scores = []
        for file in sorted(NOA.glob("*.jpg")):
            place = file.stem.replace("-", "_").replace("head_front", "head_neutral")  # her front photo too: against his
            same = [c for c in photos.check(photos.open_photo(file), place, front) if c.name in photos.SAME]
            if same:
                scores.append(same[0].value)
                self.assertEqual((same[0].ok, same[0].say[:31]), (False, "This looks like another person:"), file.stem)
        self.assertEqual(len(scores), 19)  # all with a face from the front, at 45 or at 90 degrees


class Clips(unittest.TestCase):
    """Clips drawn as in drawn_clips.py: one good one, and one for each mistake."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="clips-"))
        self.addCleanup(shutil.rmtree, self.folder, True)

    def judge(self, pose, mistake="", front=None, **extra):
        file = drawn_clips.write(self.folder / f"{mistake or 'good'}.mp4", lambda: drawn_clips.pictures(pose, mistake, **extra))
        first = drawn_clips.on_green(pose)
        return clips.check(file, first, first, front)

    def test_a_drawn_teacher(self):
        """Without the kit: a plain figure. The checks of the face and of the hands find nothing to judge here."""
        figure = Image.new("RGBA", (drawn_clips.SIDE, drawn_clips.SIDE))
        ImageDraw.Draw(figure).rounded_rectangle((330, 300, 630, 1000), radius=120, fill=(90, 110, 160, 255))
        ImageDraw.Draw(figure).ellipse((400, 120, 560, 300), fill=(200, 160, 130, 255))
        pose, other = np.asarray(figure).copy(), np.asarray(figure.transpose(Image.Transpose.FLIP_TOP_BOTTOM)).copy()
        good = self.judge(pose)
        self.assertEqual([c.name for c in good if c.ok is False], [])
        self.assertEqual([c.name for c in good if c.ok], ["first and last picture", *(["hands"] if MODELS_HERE else []), "background", "inside the frame", "no jump"])
        for mistake in ("end", "jump", "background", "frame"):
            with self.subTest(mistake):
                found = self.judge(pose, mistake, other=other)
                self.assertEqual(next(c.name for c in found if c.ok is False), drawn_clips.MISTAKES[mistake])

    def test_a_face_turned_to_the_board_is_compared_with_photos_from_there(self):
        """The numbers are those of 26 December 2026: at 36 degrees a good turn has 0.47 against the photo from the front and 0.75 against his half turned photo."""
        photo = lambda score: np.float32([score, (1 - score * score) ** 0.5, 0])  # noqa: E731  a face that has this score against (1, 0, 0)
        front, beside, picture = np.float32([1, 0, 0]), np.float32([0, 1, 0]), Image.new("RGB", (8, 8))
        for degrees, of_front, of_beside, wanted in ((36, 0.47, 0.75, ("same face half turned", True)), (36, 0.39, 0.55, ("same face half turned", False)),
                                                     (20, 0.58, 0.40, ("same face", True)), (20, 0.47, 0.75, ("same face", False)), (-36, 0.47, 0.75, ("same face", False))):
            with self.subTest(degrees=degrees, beside=of_beside), mock.patch.object(clips.seeing, "faces", return_value=[mock.Mock(height=200)]), \
                    mock.patch.object(clips.seeing, "turn", return_value=(degrees, 1.0)), \
                    mock.patch.object(clips.seeing, "face_print", return_value=np.float32([of_front, of_beside, (1 - min(1, of_front ** 2 + of_beside ** 2)) ** 0.5])):
                found = clips._same([clips._face(picture, front, beside)], front)
                self.assertEqual([(c.name, c.ok) for c in found if c.ok is not None], [wanted])
                alone, = clips._same([clips._face(picture, front)], front)  # without such photos everything is compared with the front, as before
                self.assertEqual((alone.name, alone.ok), ("same face", of_front >= 0.5))
        self.assertAlmostEqual(clips.seeing.same(front, photo(0.6)), 0.6, 5)
        self.assertEqual([c.ok for c in clips._same([("same face", 0.6), ("same face", 0.49), ("same face", 0.6)], front)], [False])  # one picture is enough

    @unittest.skipUnless(MODELS_HERE and KIT.is_dir() and NOA.is_dir(), "the kit or the small models are missing on this device")
    def test_two_photos_from_the_front_tell_him_from_another_person(self):
        face = lambda file: photos.face_print(photos.open_photo(file))  # noqa: E731
        head, body = (face(KIT / f"photos/{name}.png") for name in ("head_front", "body_front"))
        middle, names = clips.between([head, body]), ("head_neutral", "head_speaking", "head_listening")
        mine = [clips.seeing.same(middle, face(KIT / f"photos/{name}.png")) for name in names]
        hers = [clips.seeing.same(middle, face(NOA / f"{name.replace('_', '-')}.jpg")) for name in names]
        self.assertGreater(min(mine), 0.6)
        self.assertLess(max(hers), 0.45)

    @unittest.skipUnless(MODELS_HERE and KIT.is_dir() and NOA.is_dir(), "the kit or the small models are missing on this device")
    def test_another_person_turned_to_the_board_is_refused(self):
        mine = [photos.face_print(photos.open_photo(KIT / f"photos/{name}.png")) for name in ("head_45_right", "body_45_right")]
        middle, scores = clips.between(mine), {}
        for file in sorted(NOA.glob("*45*.jpg")):  # her photos to the left are mirrored, so there are more of them
            picture = photos.open_photo(file)
            for name, seen in ((file.stem, picture), (f"{file.stem} mirrored", ImageOps.mirror(picture))):
                if (found := clips._face(seen, mine[0], middle)) and found[0] == clips.TURNED:
                    scores[name] = found[1]
        self.assertGreaterEqual(len(scores), 3)
        self.assertLess(max(scores.values()), 0.55, scores)
        self.assertGreater(min(clips.seeing.same(middle, m) for m in mine), 0.9)

    def test_a_clip_that_cannot_be_read(self):
        (self.folder / "broken.mp4").write_bytes(b"no clip")
        self.assertEqual(problem(clips.check(self.folder / "broken.mp4")), "The clip cannot be read")

    @unittest.skipUnless(MODELS_HERE and KIT.is_dir() and NOA.is_dir(), "the kit or the small models are missing on this device")
    def test_clips_of_eitan(self):
        """Prompt 5: every bad clip is refused for its own reason, the good one passes."""
        ready = drawn_clips.stage(KIT / "cutouts/ready.png")
        front = photos.face_print(photos.open_photo(KIT / "photos/head_front.png"))
        explaining = Image.open(KIT / "photos/board_explaining.png").convert("RGB")
        extra = {"other": drawn_clips.stage(KIT / "cutouts/listen.png"), "face": drawn_clips.other_face(ready, Image.open(NOA / "head-front.jpg").convert("RGB")),
                 "hands": drawn_clips.two_more_hands(explaining, (54, 647, 498, 874), (520, 40), 420)}
        good = self.judge(ready, "", front, **extra)
        self.assertEqual([(c.name, c.ok) for c in good], [(n, True) for n in ("first and last picture", "same face", "hands", "background", "inside the frame", "no jump")])
        for mistake, check in drawn_clips.MISTAKES.items():
            with self.subTest(mistake):
                found = self.judge(ready, mistake, front, **extra)
                self.assertEqual(next(c.name for c in found if c.ok is False), check)


class Voice(unittest.TestCase):
    def test_words(self):
        self.assertEqual(voice.understood("Two plus 3 is five.", "two plus three is 5"), 1.0)
        self.assertEqual(voice.understood("The angle is ninety degrees", "the angle is degrees"), 0.8)
        self.assertEqual(voice.missing("The angle is ninety degrees", "the angle is degrees"), ["ninety"])
        self.assertEqual(voice.understood("", "anything"), 1.0)

    def test_numbers_as_the_hearing_writes_them(self):
        for said, heard in (("Three x plus five minus five equals twenty minus five.", "3x plus 5 minus 5 equals 20 minus 5"), ("X equals fifteen divided by three.", "X = 15 ÷ 3."),
                            ("Two hundred and five", "200 and 5"), ("Six thousand forty-one kilometres", "6,041 kilometres"), ("Two point five percent", "2.5%")):
            self.assertEqual(voice.missing(said, heard), [], said)
        self.assertEqual(voice.missing("Three x equals twenty.", "3x equals 12"), ["twenty"])

    def test_a_name_may_be_written_in_another_way(self):
        self.assertEqual(voice.missing("Hello, class. I'm Eitan.", "Hello class, I'm Aton.", ["Eitan"]), [])
        self.assertEqual(voice.missing("Hello, class. I'm Eitan.", "Hello class, I'm Aton."), ["eitan"])
        self.assertEqual(voice.missing("Hello, class. I'm Eitan.", "Hello class, I'm", ["Eitan"]), ["eitan"], "but it has to be spoken")

    def test_the_check(self):
        said = {"a.wav": "Look at the board.", "b.wav": "Now we add the two angles together."}
        right = voice.check([(Path(f), s) for f, s in said.items()], lambda f: said[f.name])
        self.assertEqual((right.ok, right.value), (True, 1.0))
        wrong = voice.check([(Path(f), s) for f, s in said.items()], lambda f: "look at the board" if f.name == "a.wav" else "now we add")
        self.assertEqual((wrong.ok, round(wrong.value, 3)), (False, 0.636))  # 7 of 11 words
        self.assertIn("Now we add the two angles together.", wrong.say)
        self.assertIsNone(voice.check([(Path("a.wav"), "Hello.")], lambda f: None).ok)

    def test_without_the_model(self):
        with mock.patch.object(voice, "big", return_value=Path(tempfile.gettempdir()) / "no-models-here"):
            voice._model.cache_clear()
            self.assertIsNone(voice.hear(Path("a.wav")))
        voice._model.cache_clear()
