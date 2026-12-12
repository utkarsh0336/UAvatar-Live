"""Tests for input format checks and the tools bundle. All files are SYNTHETIC fixtures."""

import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

from _helpers import BENCH_DIR, write_silent_wav

sys.path.insert(0, str(BENCH_DIR / "pod"))

import make_bundle  # noqa: E402

from uavbench.inputs import check_audio, check_image  # noqa: E402


def png_header(w, h):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr
            + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr)))


def jpeg_header(w, h):
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


class InputCheckTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_audio_ok(self):
        p = self.d / "ok.wav"
        write_silent_wav(p, seconds=6.0)
        info, errors, _ = check_audio(p)
        self.assertEqual(errors, [])
        self.assertEqual(info["sample_rate_hz"], 16000)

    def test_audio_wrong_format_and_short(self):
        p = self.d / "bad.wav"
        write_silent_wav(p, seconds=1.0, rate=44100, channels=2)
        _, errors, _ = check_audio(p)
        joined = " ".join(errors)
        self.assertIn("channels", joined)
        self.assertIn("sample_rate_hz", joined)
        self.assertIn("shorter", joined)

    def test_audio_not_wav(self):
        p = self.d / "x.wav"
        p.write_bytes(b"not a wav")
        _, errors, _ = check_audio(p)
        self.assertTrue(errors)

    def test_png_square_ok_and_wide_warns(self):
        sq = self.d / "sq.png"
        sq.write_bytes(png_header(768, 768))
        info, errors, warnings = check_image(sq)
        self.assertEqual((info["format"], info["width"], info["height"]), ("png", 768, 768))
        self.assertEqual((errors, warnings), ([], []))
        wide = self.d / "wide.png"
        wide.write_bytes(png_header(1000, 400))
        _, _, warnings = check_image(wide)
        self.assertTrue(any("aspect" in w for w in warnings))
        self.assertTrue(any("below" in w for w in warnings))

    def test_jpeg_size(self):
        p = self.d / "p.jpg"
        p.write_bytes(jpeg_header(640, 720))
        info, errors, warnings = check_image(p)
        self.assertEqual((info["format"], info["width"], info["height"]), ("jpeg", 640, 720))
        self.assertEqual(errors, [])
        self.assertTrue(any("EXIF" in w for w in warnings))

    def test_missing_files_reported_not_raised(self):
        _, errors, _ = check_audio(self.d / "missing.wav")
        self.assertTrue(errors)
        _, errors, _ = check_image(self.d / "missing.png")
        self.assertTrue(errors)

    def test_not_an_image(self):
        p = self.d / "x.png"
        p.write_bytes(b"GIF89a....")
        _, errors, _ = check_image(p)
        self.assertTrue(errors)


class BundleTests(unittest.TestCase):
    def test_bundle_contents_reproducible_and_lf(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = make_bundle.build(Path(tmp) / "a.zip")
            b = make_bundle.build(Path(tmp) / "b.zip")
            self.assertEqual(a, b)
            with zipfile.ZipFile(Path(tmp) / "a.zip") as z:
                names = z.namelist()
                self.assertIn("pod/smoke_flashhead_pro.sh", names)
                self.assertIn("bench.py", names)
                for n in names:
                    self.assertTrue(n.endswith((".py", ".sh")), n)
                    self.assertNotIn("runs/", n)
                    self.assertNotIn("tests/", n)
                self.assertNotIn(b"\r\n", z.read("pod/smoke_flashhead_pro.sh"))


if __name__ == "__main__":
    unittest.main()
