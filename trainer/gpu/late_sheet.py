"""For the eye: a film before and after the late pass beside each other. No graphics card; it runs on this PC after the fetch.

    <private>/rented/modal/runs/late-<run>/sheet/index.html     everything on one page
    ... <film>.mp4                  before and every strength beside each other, with his voice
    ... <film>-<second>.png         the same moment of each: the whole, the face, the mouth, the hands

and numbers for each strength: whether the lips and the eyes still move as in the film (how alike, and by how many pictures shifted), and whether the colours stay."""
from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

from ..checks import seeing
from ..steps import late_program as program
from . import cloud, speaking

MOMENTS = {"board-21": (0.0, 0.96, 1.16, 1.24, 1.28, 1.6, 1.92, 2.96, 3.24, 3.44, 3.68, 3.76, 4.32, 5.64), "close-21": (0.0, 0.8, 1.04, 1.28, 1.6, 1.92, 2.4, 3.16)}  # seconds: the bad ones and some others
MOUTH, LIDS = ((13, 14), (78, 308)), ((159, 145, 33, 133), (386, 374, 362, 263))  # points of the face mesh
HIGH = 640  # pixels of one film in the page


def sheet(run: str) -> dict:
    root = cloud.folder() / "runs" / run
    from_run = run.removeprefix("late-")
    results = [json.loads(f.read_text("utf-8")) for f in sorted((root / "came/done").glob("*/result.json"))]
    late = [r for r in results if r.get("pictures") and r.get("box")]
    if not late:
        raise cloud.Refused(f"No film of {run} is on this PC: python -m trainer gpu fetch {run}")
    pieces = {p["id"]: p for p in json.loads((cloud.folder() / "runs" / from_run / "jobs/pieces.json").read_text("utf-8"))}
    out = root / "sheet"
    out.mkdir(exist_ok=True)
    rows, said = [], {}
    for of in dict.fromkeys(r["order"]["of"] for r in late):
        some = sorted((r for r in late if r["order"]["of"] == of), key=lambda r: r["sigma"])
        films = [("before", cloud.folder() / "runs" / from_run / "came/done" / of / "raw.mkv")] + [(f"{r['sigma']:.2f}, {r['steps']} steps" + (" PRACTICE" if r["practice"] else ""),
                                                                                                  root / "came/done" / r["id"] / "large.mkv") for r in some]
        if (mended := root / "jobs/films" / f"{of}.mkv").is_file() and some[0]["order"].get("source", "").startswith("repaired"):
            films.insert(1, ("repaired", mended))
        many = max(r["pictures"] for r in some)
        size = tuple(some[-1]["worked_at"])
        voice = cloud.folder() / "runs" / from_run / "jobs" / pieces[of]["voice"] if pieces[of].get("voice") else None
        beside(films, voice, many / program.RATE, size, out / f"{of}.mp4")
        seams = np.cumsum([n - program.AGAIN for n in some[-1]["chunks"][:-1]]) / program.RATE if len(some[-1]["chunks"]) > 1 else []
        moments = sorted({t for t in (*MOMENTS.get(of, tuple(np.linspace(0, many / program.RATE - 0.04, 8))), *seams) if t * program.RATE < many})
        said[of] = {}
        before = None
        kept: dict[int, list] = {round(t * program.RATE): [] for t in moments}
        for name, film in films:
            moving = []
            for n, picture in enumerate(program.pictures_of(imageio_ffmpeg.get_ffmpeg_exe(), film, size, 0, many)):
                if n in kept:
                    kept[n].append((name, picture.copy()))
                moving.append(_moves(picture))
            now = {k: np.array([m[k] for m in moving], np.float64) for k in ("mouth", "eyes", "red", "green", "blue")}
            if before is None:
                before = now
            else:
                said[of][name] = {k: _alike(before[k][:len(now[k])], now[k]) for k in ("mouth", "eyes")} | {
                    "colour of the face, away from the film's at most": round(float(np.nanmax([np.abs(before[c][:len(now[c])] - now[c]) for c in ("red", "green", "blue")])), 1)}
        shown = []
        for n, pictures in kept.items():
            if pictures:
                file = f"{of}-{n / program.RATE:.2f}.png"
                _moment(pictures).save(out / file)
                shown.append(file)
        rows.append((of, films, said[of], shown))
    (out / "index.html").write_text(_page(run, rows), "utf-8")
    (out / "numbers.json").write_text(json.dumps(said, indent=1), "utf-8")
    return {"page": str(out / "index.html"), "numbers": said}


def beside(films: list[tuple[str, Path]], voice: Path | None, seconds: float, size: tuple[int, int], to: Path) -> None:
    high = HIGH
    wide = round(size[0] * high / size[1] / 2) * 2
    ins, ways = [], []
    for n, (_, film) in enumerate(films):
        ins += ["-i", str(film)]
        ways.append(f"[{n}:v]scale={wide}:{high}:flags=lanczos:in_color_matrix=bt709:in_range=tv:out_color_matrix=bt709:out_range=tv,setsar=1[v{n}]")
    ways.append("".join(f"[v{n}]" for n in range(len(films))) + f"hstack=inputs={len(films)}[out]")
    sound = ["-i", str(voice)] if voice and voice.is_file() else []
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", *ins, *sound, "-filter_complex", ";".join(ways), "-map", "[out]", *(["-map", f"{len(films)}:a", "-c:a", "aac"] if sound else []),
                    "-t", f"{seconds:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                    "-color_range", "tv", "-movflags", "+faststart", str(to)], check=True)


def _moves(rgb: np.ndarray) -> dict:
    """How far the mouth and the eyes are open, in shares of their width, and the middle colour of the cheeks."""
    nothing = dict.fromkeys(("mouth", "eyes", "red", "green", "blue"), np.nan)
    picture = Image.fromarray(rgb)
    face = next(iter(seeing.faces(picture) or []), None)
    found = face and seeing.mesh(picture, face)
    if not found:
        return nothing
    p = found[0][:, :2]
    far = lambda a, b: float(np.linalg.norm(p[a] - p[b]))  # noqa: E731
    colours = []
    for point in (50, 280, 9):  # both cheeks and between the brows
        x, y = np.clip(p[point].astype(int), 6, np.array(rgb.shape[1::-1]) - 7)
        colours.append(rgb[y - 6:y + 7, x - 6:x + 7].reshape(-1, 3).mean(0))
    red, green, blue = np.mean(colours, 0)
    return {"mouth": far(*MOUTH[0]) / max(1e-6, far(*MOUTH[1])), "eyes": float(np.mean([far(a, b) / max(1e-6, far(c, d)) for a, b, c, d in LIDS])), "red": red, "green": green, "blue": blue}


def _alike(a: np.ndarray, b: np.ndarray) -> dict:
    """How alike two movements are (1: the same), and by how many pictures the second one comes later where they fit best."""
    out = {}
    for late in range(-4, 5):
        x, y = (a[:len(a) - late], b[late:]) if late >= 0 else (a[-late:], b[:late])
        there = np.isfinite(x) & np.isfinite(y)
        if there.sum() > 10 and x[there].std() > 1e-6 and y[there].std() > 1e-6:
            out[late] = float(np.corrcoef(x[there], y[there])[0, 1])
    if not out:
        return {"alike": None}
    best = max(out, key=out.get)
    return {"alike": round(out.get(0, float("nan")), 3), "best_shift_in_pictures": best, "alike_there": round(out[best], 3)}


def _moment(pictures: list[tuple[str, np.ndarray]]) -> Image.Image:
    """Four rows, a column for each film: the whole, the face, the mouth, the lower half with the hands. Every film is cut at the same places, those of the first one."""
    wide, columns = 520, []
    first = Image.fromarray(pictures[0][1])
    face = next(iter(seeing.faces(first) or []), None)
    x, y, w, h = face.row[:4] if face else (first.width * 0.35, first.height * 0.15, first.width * 0.3, first.height * 0.3)
    side = 1.5 * max(w, h)
    left, top = x + w / 2 - side / 2, y + h / 2 - side / 2
    lips = face.row[10:14].reshape(2, 2).mean(0) if face else (x + w / 2, y + 0.8 * h)
    mouth = (lips[0] - 0.4 * w, lips[1] - 0.25 * w, lips[0] + 0.4 * w, lips[1] + 0.25 * w)
    him = np.asarray(first, np.float32)
    columns_of_him = np.flatnonzero((program.greener(him) < 40).any(0)) if program.has_wall(np.asarray(first)) else np.arange(first.width)
    a, b = int(columns_of_him[0]), int(columns_of_him[-1]) + 1
    for name, rgb in pictures:
        p = Image.fromarray(rgb)
        parts = [p.crop((a, 0, b, p.height)), p.crop(tuple(map(round, (left, top, left + side, top + side)))), p.crop(tuple(map(round, mouth))), p.crop((a, round(p.height * 0.55), b, p.height))]
        parts = [q.resize((wide, round(q.height * wide / q.width)), Image.LANCZOS) for q in parts]
        column = Image.new("RGB", (wide, 26 + sum(q.height for q in parts)), "white")
        ImageDraw.Draw(column).text((6, 6), name, fill="black")
        down = 26
        for q in parts:
            column.paste(q, (0, down))
            down += q.height
        columns.append(column)
    out = Image.new("RGB", (sum(c.width + 6 for c in columns), max(c.height for c in columns)), "white")
    at = 0
    for c in columns:
        out.paste(c, (at, 0))
        at += c.width + 6
    return out


def _page(run: str, rows: list) -> str:
    parts = [f"<!doctype html><meta charset=utf-8><title>{html.escape(run)}</title><style>body{{font:16px system-ui;margin:24px;max-width:2200px}}video,img{{max-width:100%;display:block;margin:8px 0}}"
             "td,th{padding:4px 14px 4px 0;text-align:left}</style>", f"<h1>{html.escape(run)}: before and after</h1>"]
    for of, films, numbers, shown in rows:
        parts.append(f"<h2>{html.escape(of)}</h2><p>From left to right: {', '.join(html.escape(n) for n, _ in films)}</p><video controls loop src=\"{of}.mp4\"></video><table>")
        for name, n in numbers.items():
            parts.append(f"<tr><th>{html.escape(name)}</th>" + "".join(f"<td>{html.escape(k)}: {html.escape(json.dumps(v))}</td>" for k, v in n.items()) + "</tr>")
        parts.append("</table>" + "".join(f"<h3>{f.rpartition('-')[2].removesuffix('.png')} s</h3><img loading=lazy src=\"{f}\">" for f in shown))
    return "".join(parts)
