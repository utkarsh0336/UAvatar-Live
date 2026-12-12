"""InfiniteTalk geometry, clip scheduling and live-feasibility arithmetic.

Mirrors the pinned InfiniteTalk code (commit 50aa0a94184315407a991ae804d9b58d6d311ba8) so the
numbers can be checked locally without weights or a GPU. Every constant below cites the upstream
line it copies. Nothing here runs the model.

Facts from the pinned code (audited 2026-12-11):
- Only two size buckets exist: ``infinitetalk-480`` and ``infinitetalk-720``
  (wan/configs/__init__.py:57). The actual H x W is the aspect bucket closest to the source
  image's h/w ratio (wan/multitalk.py:438-448, wan/utils/multitalk_utils.py:26-41).
  There is no 3840x2160 bucket; changing a size flag cannot produce native UHD.
- The source image is resized so it covers the bucket, then centre-cropped (no padding)
  (wan/multitalk.py:54-91).
- Video is produced in clips of ``frame_num`` = 81 frames. Every clip after the first reuses the
  last ``motion_frame`` = 9 frames of the previous clip as conditioning, so each later clip adds
  72 new frames (wan/multitalk.py:503-510, 784-803; generate_infinitetalk.py defaults).
- Each output frame t uses audio embeddings for frames t-2..t+2 (wan/multitalk.py:497, 521-528).
- The first frame is only available after the whole first clip has been denoised (all steps run
  on all 81 frames together) and VAE-decoded (wan/multitalk.py:741-779).
- Full-utterance dependencies: loudness normalisation uses the integrated loudness of the
  whole file (generate_infinitetalk.py:283-289) and wav2vec2 embeddings are computed over the
  whole speech array on CPU (generate_infinitetalk.py:323-345, 551, 616-617). The audio
  embedding must be longer than 81 frames or the run asserts (wan/multitalk.py:478-482).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

PINNED_COMMIT = "50aa0a94184315407a991ae804d9b58d6d311ba8"
FPS = 25                      # generate_infinitetalk.py:325 ("Assume the video fps is 25")
FRAME_NUM = 81                # generate_infinitetalk.py --frame_num default
MOTION_FRAME = 9              # generate_infinitetalk.py --motion_frame default
AUDIO_CONTEXT_FRAMES = 2      # wan/multitalk.py:497  indices = arange(5) - 2
NEW_FRAMES_PER_LATER_CLIP = FRAME_NUM - MOTION_FRAME  # 72

# wan/utils/multitalk_utils.py:26-41, values are (h, w)
ASPECT_RATIO_627 = {
    '0.26': (320, 1216), '0.38': (384, 1024), '0.50': (448, 896), '0.67': (512, 768),
    '0.82': (576, 704), '1.00': (640, 640), '1.22': (704, 576), '1.50': (768, 512),
    '1.86': (832, 448), '2.00': (896, 448), '2.50': (960, 384), '2.83': (1088, 384),
    '3.60': (1152, 320), '3.80': (1216, 320), '4.00': (1280, 320)}
ASPECT_RATIO_960 = {
    '0.22': (448, 2048), '0.29': (512, 1792), '0.36': (576, 1600), '0.45': (640, 1408),
    '0.55': (704, 1280), '0.63': (768, 1216), '0.76': (832, 1088), '0.88': (896, 1024),
    '1.00': (960, 960), '1.14': (1024, 896), '1.31': (1088, 832), '1.50': (1152, 768),
    '1.58': (1216, 768), '1.82': (1280, 704), '1.91': (1344, 704), '2.20': (1408, 640),
    '2.30': (1472, 640), '2.67': (1536, 576), '2.89': (1664, 576), '3.62': (1856, 512),
    '3.75': (1920, 512)}
BUCKETS = {"infinitetalk-480": ASPECT_RATIO_627, "infinitetalk-720": ASPECT_RATIO_960}

UHD = (3840, 2160)


@dataclass(frozen=True)
class NativeFrame:
    size: str
    width: int
    height: int
    ratio_key: str
    resized_w: int        # source after the cover-resize, before the centre crop
    resized_h: int
    crop_x: int           # pixels removed on each side, in resized-image pixels
    crop_y: int
    source_crop: tuple[float, float, float, float]  # kept region in source pixels (x0, y0, x1, y1)


def native_frame(src_w: int, src_h: int, size: str) -> NativeFrame:
    """Native generation size for a source image, exactly as the pinned code picks it."""
    table = BUCKETS[size]
    ratio = src_h / src_w
    key = sorted(table.keys(), key=lambda k: abs(float(k) - ratio))[0]
    th, tw = table[key]
    scale = max(th / src_h, tw / src_w)
    rh, rw = math.ceil(scale * src_h), math.ceil(scale * src_w)
    # torchvision center_crop: top = round((h - th) / 2), left = round((w - tw) / 2)
    cy, cx = int(round((rh - th) / 2.0)), int(round((rw - tw) / 2.0))
    sx0, sy0 = cx / scale, cy / scale
    return NativeFrame(size, tw, th, key, rw, rh, cx, cy, (sx0, sy0, sx0 + tw / scale, sy0 + th / scale))


@dataclass(frozen=True)
class Delivery:
    native_w: int
    native_h: int
    scale: float
    scaled_w: int
    scaled_h: int
    pad_x: int            # per side, added (letterbox/pillarbox), no generated content lost
    pad_y: int
    encoded_w: int
    encoded_h: int
    integer_scale: bool


def uhd_delivery(native_w: int, native_h: int, target=UHD) -> Delivery:
    """Fit native frames into 3840x2160 without stretching or cropping generated content.

    The frame is scaled by one factor so it fits inside the target, then padded. When the native
    aspect is within 2% of 16:9 the padding is a thin band; otherwise it is reported as such.
    """
    tw, th = target
    scale = min(tw / native_w, th / native_h)
    sw, sh = round(native_w * scale), round(native_h * scale)
    # Encoders need even sizes.
    sw -= sw % 2
    sh -= sh % 2
    return Delivery(native_w, native_h, scale, sw, sh, (tw - sw) // 2, (th - sh) // 2, tw, th,
                    abs(scale - round(scale)) < 1e-9)


@dataclass(frozen=True)
class Clip:
    index: int
    first_frame: int          # first output frame this clip contributes
    new_frames: int           # frames it adds to the output
    window_start: int         # audio-embedding window [start, end)
    window_end: int
    audio_needed_until_s: float  # audio that must exist before this clip can start


def clip_schedule(audio_s: float) -> list[Clip]:
    """Clips the streaming mode generates for ``audio_s`` seconds of speech (wan/multitalk.py)."""
    total = int(audio_s * FPS)
    clips, start, i = [], 0, 0
    while True:
        end = start + FRAME_NUM
        new = FRAME_NUM if i == 0 else FRAME_NUM - MOTION_FRAME
        first = 0 if i == 0 else start + MOTION_FRAME
        need = min(end + AUDIO_CONTEXT_FRAMES, max(total, FRAME_NUM + 1)) / FPS
        clips.append(Clip(i, first, new, start, end, need))
        if end >= total:
            break
        start += FRAME_NUM - MOTION_FRAME
        i += 1
    return clips


@dataclass(frozen=True)
class Throughput:
    label: str
    gpus: int
    gen_s: float
    video_s: float
    frames: int

    @property
    def generated_fps(self) -> float:
        return self.frames / self.gen_s

    @property
    def realtime_factor(self) -> float:
        return self.video_s / self.gen_s

    def speedup_needed(self, fps: float = 25.0) -> float:
        return fps / self.generated_fps

    def seconds_per_clip(self) -> float:
        """Average wall time per clip in this run (clips are sequential)."""
        return self.gen_s / len(clip_schedule(self.video_s))


# Measured in Avtar (outputs/test_videos/2026-12-11_infinitetalk_live/README.md): 480 bucket
# (native 896x448), lightx2v 4-step LoRA, warm worker on 4x RTX PRO 6000, Ulysses 4, no offload.
AVTAR_4X_PRO6000_480 = Throughput("4x RTX PRO 6000, infinitetalk-480 (896x448)", 4, 324.0, 20.3, 508)


def live_verdict(t: Throughput, target_fps: float = 25.0, response_budget_s: float = 1.0) -> dict:
    """Plain numbers for the live question. First-frame time assumes a warm worker and counts
    only the first clip's generation, never less than the measured average per clip."""
    first_clip = t.seconds_per_clip()
    return {
        "throughput": t.label,
        "generated_fps": round(t.generated_fps, 3),
        "realtime_factor": round(t.realtime_factor, 4),
        "speedup_needed_for_%dfps" % target_fps: round(t.speedup_needed(target_fps), 1),
        "first_clip_wall_s": round(first_clip, 1),
        "first_clip_audio_s": FRAME_NUM / FPS,
        "min_first_frame_after_audio_s": round(first_clip, 1),
        "response_budget_s": response_budget_s,
        "live_feasible": t.generated_fps >= target_fps and first_clip <= response_budget_s,
    }
