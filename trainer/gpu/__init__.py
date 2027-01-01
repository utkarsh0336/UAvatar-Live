"""The places where jobs can run."""
from __future__ import annotations

import os

from .base import Amd, Place, RunPod
from .desktop import Desktop
from .modal_place import Modal
from .practice import Practice

PLACES: dict[str, type[Place]] = {p.id: p for p in (Practice, Desktop, Amd, Modal, RunPod)}
if os.environ.get("TRAINER_SECOND_PLACE"):  # a stand-in of a second provider, only for the tests
    from .second import Second
    PLACES[Second.id] = Second
