"""Where the face is in the listening clips: from index.json on the face server to the page, which may then move it a little (frontend/src/session/steer.ts). Made-up clips, no model, no card."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from uav_backend.live_avatar import with_points_of

from tests.test_flashhead_face_library import load_idle_lib

POINTS = {"eyes": [[0.43, 0.32], [0.57, 0.32]], "brows": [[0.42, 0.27], [0.58, 0.27]], "mouth": [[0.45, 0.44], [0.55, 0.44]], "head": [0.5, 0.3, 0.21, 0.3], "neck": [0.5, 0.6]}


class TheLibrary(unittest.TestCase):
    def library(self, **more):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "index.json").write_text(json.dumps({"segments": [{"file": "0.mp4"}], **more}))
            return load_idle_lib()(Path(folder), 4)

    def test_points_only_where_they_were_written(self):
        self.assertIsNone(self.library().points)
        self.assertIsNone(self.library(points="x").points)
        self.assertEqual(self.library(points=POINTS).points, POINTS)


class TheLine(unittest.TestCase):
    def test_they_follow_the_face_that_is_shown(self):
        plain = {"type": "hello", "renderer": "made up", "can_change": True}
        self.assertIs(with_points_of(plain, {"ok": True}), plain, "without points the page gets what it always got")
        self.assertIsNone(with_points_of(None, {"ok": True, "points": POINTS}))
        self.assertEqual(with_points_of({**plain, "points": POINTS}, {"ok": True}), plain, "another face must not be moved with the points of the first one")
        self.assertEqual(with_points_of(plain, {"ok": True, "points": POINTS}), {**plain, "points": POINTS})
        self.assertEqual(with_points_of({**plain, "points": POINTS}, {"ok": False}), {**plain, "points": POINTS})


if __name__ == "__main__":
    unittest.main()
