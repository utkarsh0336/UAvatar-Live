"""Build a private side-by-side review next to two or more local film samples.

Example (run outside the public repository):
python compare_films.py review --film "Pro" "Saamne" cache/pro29a Sofia-Pro.mp4 \\
    --film "Pro" "Paas se" cache/pro29b Sofia-Close.mp4
"""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--film", nargs=4, action="append", required=True,
                        metavar=("MODEL", "LABEL", "JOB_DIRECTORY", "MP4_NAME"))
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[3]
    folder = args.directory.resolve()
    if folder == repo or repo in folder.parents or len(args.film) < 2:
        parser.error("Provide at least two films in a private folder outside the clone")
    items = []
    for model, label, job, name in args.film:
        path = (folder / name).resolve()
        if path.parent != folder or path.suffix.lower() != ".mp4" or not path.is_file():
            parser.error("Supply a local MP4 file name")
        timing = json.loads((Path(job) / "timing.json").read_text())
        frames = timing["frames"]
        if timing["fps"] != 25 or frames not in (75, 250) or timing["seconds"] <= 0:
            parser.error("Only completed 3 or 10 second trials at 25 fps can be compared")
        cost = timing["seconds"] * 25 / frames
        items.append(dict(title=model+" · "+label, model=model, file=path.name, per=round(cost, 2),
                          hours=round(cost*330/3600, 2), length=frames/25, side=timing.get("side", 512)))
    data = json.dumps(items).replace("<", r"\u003c")
    template = Path(__file__).with_name("compare_template.html").read_text(encoding="utf8")
    target = folder / "part3.html"
    target.write_text(template.replace("/* FILMS */ []", data), encoding="utf8")
    print(target)


if __name__ == "__main__":
    main()
