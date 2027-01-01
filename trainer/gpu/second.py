"""A second provider, as a stand-in only: a machine that is reached over SSH and not through the words of one provider (byhand.py), here in a folder of this PC.

It shows that nothing above trainer/gpu/base.py knows at which provider it works: the same avatar, the same button, the same jobs and the same books as at Modal. No account of a second
provider exists, nothing is rented, and no real machine has ever been tried with it. It is there only while TRAINER_SECOND_PLACE names a folder (tests/test_second_place.py)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .base import Order
from .byhand import HOME, Amd, Local


class Second(Amd):
    ends = True  # its "machine" is this PC
    start_seconds = 1

    def __init__(self, order: Order) -> None:
        root = Path(os.environ["TRAINER_SECOND_PLACE"])
        (root / HOME).mkdir(parents=True, exist_ok=True)
        super().__init__(order, shell=Local(root))
        self.python = f'"{Path(sys.executable).as_posix()}"'
        self.runner = f"{self.python} -X utf8 -m trainer.run_job"

    @classmethod
    def why_not(cls) -> str:
        return ""
