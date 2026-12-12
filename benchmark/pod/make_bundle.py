"""Build the non-private tools bundle uploaded to the test Pod.

Contains only repository code: bench.py, uavbench/*.py, pod/*.py, pod/*.sh.
Never includes photos, audio, manifests, configs with authorization, or results.
Private inputs are uploaded separately by the user (see docs/FIRST_GPU_RUN.md).

Usage: python benchmark/pod/make_bundle.py [--out benchmark/runs/bundle/uav_tools.zip]
On the Pod: python3 -m zipfile -e uav_tools.zip /workspace/uav/tools
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
PATTERNS = ["bench.py", "uavbench/*.py", "pod/*.py", "pod/*.sh"]
FIXED_TIME = (2026, 1, 1, 0, 0, 0)  # stable zip entries -> reproducible hash


def files() -> list[Path]:
    out: list[Path] = []
    for pat in PATTERNS:
        out.extend(sorted(BENCH.glob(pat)))
    return out


def build(out: Path) -> str:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files():
            rel = f.relative_to(BENCH).as_posix()
            info = zipfile.ZipInfo(rel, FIXED_TIME)
            info.external_attr = (0o755 if f.suffix == ".sh" else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            data = f.read_bytes()
            if f.suffix == ".sh":
                data = data.replace(b"\r\n", b"\n")  # bash on the Pod needs LF endings
            z.writestr(info, data)
    return hashlib.sha256(out.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=str(BENCH / "runs" / "bundle" / "uav_tools.zip"))
    args = p.parse_args(argv)
    digest = build(Path(args.out))
    for f in files():
        print("  " + f.relative_to(BENCH).as_posix())
    print(f"wrote {args.out}\nsha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
