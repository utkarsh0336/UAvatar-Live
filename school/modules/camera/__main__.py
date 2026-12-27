"""python -m school.modules.camera fetch: loads the two small models of the camera (10 MB) once, with their hashes checked. Needs the internet only this once."""
from __future__ import annotations

import sys

from . import models

if __name__ == "__main__":
    if sys.argv[1:] != ["fetch"]:
        sys.exit("Use: python -m school.modules.camera fetch")
    loaded = models.fetch()
    print(f"Loaded: {', '.join(loaded)}" if loaded else "Both models are there already.", f"Folder: {models.folder()}")
