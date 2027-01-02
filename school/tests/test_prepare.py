"""The setup notices a website package that a folder does not have yet, also when the others are there."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from school.prepare import missing


def test_a_new_package_is_noticed(tmp_path: Path):
    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {"react": "1"}, "devDependencies": {"vite": "1", "axe-core": "1"}}))
    assert sorted(missing(tmp_path)) == ["axe-core", "react", "vite"]
    for name in ("react", "vite"):
        (tmp_path / "node_modules" / name).mkdir(parents=True)
        (tmp_path / "node_modules" / name / "package.json").write_text("{}")
    assert missing(tmp_path) == ["axe-core"]


def test_a_pc_without_internet_is_ready_without_the_models_of_the_camera(tmp_path: Path, monkeypatch):
    from school import prepare
    from school.modules.camera import models

    monkeypatch.setenv("UAVATAR_CAMERA_MODELS", str(tmp_path))
    models._checked.clear()

    def no_line(*_, **__):
        raise OSError("no line")
    monkeypatch.setattr(models.urllib.request, "urlopen", no_line)
    said = prepare.camera()
    assert said.startswith("are missing") and "python -m school.modules.camera fetch" in said
    models._checked.clear()


def test_an_unknown_word_loads_nothing(monkeypatch):
    from school import prepare

    monkeypatch.setattr(prepare.sys, "argv", ["prepare", "--help"])
    for step in ("packages", "website", "camera"):
        monkeypatch.setattr(prepare, step, lambda step=step: pytest.fail(f"{step} began"))
    with pytest.raises(SystemExit, match="--without-pages"):
        prepare.main()
