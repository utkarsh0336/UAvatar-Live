"""The setup notices a website package that a folder does not have yet, also when the others are there."""
from __future__ import annotations

import json
from pathlib import Path

from school.prepare import missing


def test_a_new_package_is_noticed(tmp_path: Path):
    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {"react": "1"}, "devDependencies": {"vite": "1", "axe-core": "1"}}))
    assert sorted(missing(tmp_path)) == ["axe-core", "react", "vite"]
    for name in ("react", "vite"):
        (tmp_path / "node_modules" / name).mkdir(parents=True)
        (tmp_path / "node_modules" / name / "package.json").write_text("{}")
    assert missing(tmp_path) == ["axe-core"]
