"""Entry point: python benchmark/bench.py <command> --help"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uavbench.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
