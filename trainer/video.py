"""Clips as files: H.264 in an MP4, which every browser plays, and sounds of any kind as numbers. ffmpeg does it as a program of its own; the package imageio-ffmpeg
brings it along."""
from __future__ import annotations

import os
import subprocess
from collections.abc import Iterable, Iterator
from pathlib import Path

import imageio_ffmpeg
import numpy as np

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2  # noqa: E402

COLOURS = ("bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv")  # written into the file, so that no player has to guess


def write_clip(file: Path, pictures: Iterable[np.ndarray], size: tuple[int, int], rate: float, quality: int = 20, whole_every: int = 0) -> None:
    """`pictures`: RGB, all of the same size (width, height). `rate`: pictures a second. `quality`: a smaller number is better, and a larger file.
    `whole_every`: a whole picture at least after so many, so that a player finds any place at once."""
    program = subprocess.Popen(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(*size), "-r", str(rate), "-i", "-",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(quality), *(["-g", str(whole_every)] if whole_every else []), "-pix_fmt", "yuv420p", "-threads", "2",
         "-colorspace", *COLOURS, "-movflags", "+faststart", str(file)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for picture in pictures:
            program.stdin.write(picture.tobytes())
    except OSError:
        pass  # it has given up already, and says why
    except BaseException:
        program.kill()
        program.communicate()
        raise
    said = program.communicate()[1].decode(errors="replace").strip()
    if program.returncode:
        raise RuntimeError(f"The clip could not be written: {said.splitlines()[-1] if said else 'ffmpeg ended'}.")


def read_clip(file: Path, every: int = 1) -> Iterator[np.ndarray]:
    """Its pictures as RGB, all of them or only every second, third ..."""
    film, number = cv2.VideoCapture(str(file)), 0
    try:
        while film.grab():
            if number % every == 0:
                yield film.retrieve()[1][..., ::-1]
            number += 1
    finally:
        film.release()


def read_sound(file: Path, rate: int) -> np.ndarray:
    """One channel, `rate` values a second, between -1 and 1."""
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(file), "-f", "f32le", "-ac", "1", "-ar", str(rate), "-"], capture_output=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode or not done.stdout:
        raise RuntimeError(f"The sound {file.name} cannot be read.")
    return np.frombuffer(done.stdout, "<f4")
