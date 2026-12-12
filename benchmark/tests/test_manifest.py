import tempfile
import unittest
from pathlib import Path

from _helpers import write_silent_wav

from uavbench.manifest import CONSENT_UNKNOWN, ManifestError, build_manifest, sha256_file, verify_manifest

ABC_SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_known_hash(self):
        p = self.tmp / "abc.bin"
        p.write_bytes(b"abc")
        self.assertEqual(sha256_file(p), (ABC_SHA256, 3))

    def test_synthetic_wav_metadata(self):
        p = self.tmp / "synthetic_silence.wav"  # SYNTHETIC fixture, not corpus audio
        write_silent_wav(p, seconds=0.5, rate=16000, channels=1)
        m = build_manifest("audio", [("A01-en-short", str(p))])
        wav = m["files"][0]["wav"]
        self.assertEqual((wav["sample_rate_hz"], wav["channels"], wav["frames"]), (16000, 1, 8000))
        self.assertAlmostEqual(wav["duration_s"], 0.5)
        self.assertEqual(m["files"][0]["file_name"], "synthetic_silence.wav")
        self.assertNotIn(str(self.tmp), str(m))  # no absolute/personal paths stored

    def test_consent_unknown_unless_supplied(self):
        p = self.tmp / "photo.jpg"
        p.write_bytes(b"\xff\xd8 synthetic bytes")
        m = build_manifest("avatar_asset", [("reference_image", str(p))])
        self.assertIsNone(m["consent_record_id"])
        self.assertEqual(m["consent_status"], CONSENT_UNKNOWN)
        m2 = build_manifest("avatar_asset", [("reference_image", str(p))], consent_record_id="user-ref-1")
        self.assertEqual(m2["consent_status"], "reference_supplied")

    def test_missing_path_rejected(self):
        with self.assertRaises(ManifestError) as cm:
            build_manifest("audio", [("A01-en-short", str(self.tmp / "missing.wav"))])
        self.assertIn("file not found", str(cm.exception))

    def test_non_wav_audio_rejected(self):
        p = self.tmp / "not_audio.wav"
        p.write_bytes(b"this is not a RIFF file")
        with self.assertRaises(ManifestError):
            build_manifest("audio", [("A01-en-short", str(p))])

    def test_audio_label_must_be_corpus_case(self):
        p = self.tmp / "x.wav"
        write_silent_wav(p)
        with self.assertRaises(ManifestError):
            build_manifest("audio", [("Z99", str(p))], corpus_case_ids={"A01-en-short"})

    def test_verify_detects_change(self):
        p = self.tmp / "x.wav"
        write_silent_wav(p)
        m = build_manifest("audio", [("A01-en-short", str(p))])
        self.assertEqual(verify_manifest(m, self.tmp), [])
        write_silent_wav(p, seconds=0.6)
        self.assertTrue(verify_manifest(m, self.tmp))


if __name__ == "__main__":
    unittest.main()
