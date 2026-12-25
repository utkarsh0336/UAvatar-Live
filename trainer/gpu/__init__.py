"""The places where jobs can run."""
from __future__ import annotations

from .base import Amd, Desktop, Modal, Place, RunPod
from .practice import Practice

PLACES: dict[str, type[Place]] = {p.id: p for p in (Practice, Desktop, Amd, Modal, RunPod)}
