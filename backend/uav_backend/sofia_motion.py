"""Head, shoulders, brows, eyelids, eyes and smile for Sofia, from the sound of her voice.

callable-lipsync (Apache 2.0, https://github.com/callabledev/callable-lipsync, the model is inside the pip package) has learned from real people how a
face and a head move while someone talks. It runs on one processor core, about 18 to 36 times faster than speech.

    face = FaceMotion()
    motion = face.sentence(pcm, rate)      # pcm: mono samples between -1 and 1; call it for one sentence after the other: she goes on moving
    idle   = FaceMotion(seed=5).silence(60)  # 60 seconds of quiet listening: small movements and blinks, for the time when she does not speak

Each result: {"fps": 25, "yaw": [...], "pitch": [...], "roll": [...], "brow": [...], "blink": [...], "gx": [...], "gy": [...], "smile": [...], "squint": [...],
              "x": [...], "y": [...], "z": [...], "turn": [...], "tilt": [...]}
Head in degrees (pitch: + is up), eyes in degrees, the others 0 to 1. The last five are her chest: x, y, z in millimetres (to the right of the picture, down, towards the
viewer), turn and tilt in degrees (turn: + is to the right of the picture, tilt: + is clockwise). apply_motion.js puts it on the face. Her lips do NOT come from here: lip_times.py is more exact.
"""
from __future__ import annotations

import numpy as np

AHEAD = 0.64                                                             # seconds of sound the model wants to see ahead, so that nods land on the words


def to_16k(x: np.ndarray, rate: int) -> np.ndarray:
    if rate == 16000:
        return np.asarray(x, np.float32)
    blocks = -(-len(x) * 100 // rate)
    return (np.fft.irfft(np.fft.rfft(x, blocks * rate // 100)[: blocks * 80 + 1], blocks * 160) * (16000 / rate)).astype(np.float32)


class FaceMotion:
    def __init__(self, seed: int | None = None):
        from callable_lipsync import Arkit, LipSync
        self.engine, self.arkit, self.seed = LipSync("tiny", threads=1), Arkit("tiny"), seed
        self.at = {n: i for i, n in enumerate(self.arkit.names)}
        self.before = np.zeros(32000, np.float32)                         # the last two seconds that were heard: the movement goes on from there

    def _frames(self, sound: np.ndarray) -> np.ndarray:
        # Reuse the loaded CPU network, but start each utterance with fresh state.
        self.engine.reset(seed=self.seed)
        return np.concatenate((self.engine(sound), self.engine.flush()))

    def live_sentence(self, pcm: np.ndarray, rate: int) -> dict:
        # A live request belongs to one visitor. Start from rest instead of
        # replaying the previous clip. The browser blends from its current pose.
        x = to_16k(np.asarray(pcm, np.float32), rate)
        n = (len(x) + 639) // 640
        lead = 6
        audio = np.pad(x, (lead * 640, n * 640 - len(x)))
        try:
            return self._values(self._frames(audio)[lead:lead + n])
        finally:
            self.engine.reset()

    def sentence(self, pcm: np.ndarray, rate: int) -> dict:
        x = to_16k(np.asarray(pcm, np.float32), rate)
        n, lead = int(np.ceil(len(x) / 640)), len(self.before) // 640
        F = self._frames(np.concatenate([self.before, x, np.zeros(int(16000 * AHEAD) + 640, np.float32)]))[lead: lead + n]
        self.before = np.concatenate([self.before, x])[-32000:]
        return self._values(F)

    def silence(self, seconds: float) -> dict:
        rng = np.random.default_rng(self.seed)
        return self._values(self._frames((rng.normal(0, 2e-4, int(seconds * 16000))).astype(np.float32)))

    def _values(self, F: np.ndarray) -> dict:
        W = self.arkit(F)
        mean = lambda *names: np.mean([W[:, self.at[n]] for n in names], 0)
        head = np.degrees(F[:, 106:109] + 0.6 * F[:, 100:103])            # neck, and a part of the chest
        head = head - np.median(head, 0) * 0.8                             # she looks into the camera most of the time
        def calm(x: np.ndarray, k: int) -> np.ndarray:                    # a head has weight: no turn within one picture
            w = np.hanning(k + 2)[1:-1]
            return np.convolve(np.pad(x, k // 2, mode="edge"), w / w.sum(), "valid") if len(x) > 1 else x
        head = np.stack([calm(head[:, 0], 5), calm(head[:, 1], 9), calm(head[:, 2], 9)], 1)
        soft = lambda x, top: top * np.tanh(x / top)                       # far turns become smaller, small ones stay as they are
        chest, way = np.degrees(F[:, 100:103]), F[:, 115:118] * 1000        # the upper body: how it turns, and where it goes
        chest, way = chest - np.median(chest, 0) * 0.8, way - np.median(way, 0) * 0.9
        body = {"x": soft(calm(way[:, 0], 9), 9.0), "y": soft(-calm(way[:, 1], 9) * 1.25, 6.0), "z": soft(calm(way[:, 2], 13), 24.0),
                "turn": soft(calm(chest[:, 1], 9), 8.0), "tilt": soft(-calm(chest[:, 2], 9) * 0.75, 1.7)}
        out = {"yaw": soft(head[:, 1], 8.5), "pitch": soft(-head[:, 0] * 1.6, 4.5), "roll": soft(head[:, 2] * 0.8, 3.5),
               "brow": mean("browInnerUp", "browOuterUpLeft", "browOuterUpRight"), "blink": mean("eyeBlinkLeft", "eyeBlinkRight"),
               "gx": np.degrees(F[:, 110]), "gy": np.degrees(F[:, 109]), "smile": mean("mouthSmileLeft", "mouthSmileRight"), "squint": mean("eyeSquintLeft", "eyeSquintRight"), **body}
        return {"fps": 25, **{k: np.round(v, 3).tolist() for k, v in out.items()}}
