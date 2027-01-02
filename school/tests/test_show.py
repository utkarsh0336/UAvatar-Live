"""The show is a frozen copy: nothing of it may be shared with a session. `python -m school.show make` itself is tried by hand: it copies packages and makes a shortcut."""
from __future__ import annotations

import json
import os
import subprocess

from school import show
from school.settings import REPO, home


def test_the_show_shares_nothing_with_a_session():
    own = show.own()
    ports = {show.SERVICE, show.PAGE, show.TRAINER}
    assert len(ports) == 3 and not ports & {base + n for base in (8900, 5300) for n in range(100)} and not ports & {8787, 8788, 8798, 5173, 5183}
    for name in ("UAVATAR_SCHOOL_DATA", "UAVATAR_TRAINER_DATA"):
        assert str(home() / "show") in own[name]
    assert REPO not in show.PLACE.parents


def test_the_double_click_finds_what_make_wrote():
    said = (REPO / "school/show.cmd").read_bytes()
    assert said.isascii() and b"python.txt" in said and rb"%LOCALAPPDATA%\UAvatar-school\show" in said, "old Windows reads other letters wrongly"
    assert show.PYTHON == show.PLACE / "python.txt" and (REPO / "school/show.ico").read_bytes()[:4] == b"\0\0\1\0"


def test_one_npm_command_starts_the_same_show():
    assert json.loads((REPO / "frontend/package.json").read_text("utf-8"))["scripts"]["show"] == "node scripts/show.mjs"
    said = (REPO / "frontend/scripts/show.mjs").read_text("utf-8")
    assert "python.txt" in said and '"-m", "school.show"' in said and "UAVATAR_SCHOOL_HOME" in said


def test_a_read_only_folder_of_the_old_show_goes_too(tmp_path):
    """Windows does not delete a folder that is read-only, and those of node_modules are: the old show was half deleted, and the new one never came."""
    inner = tmp_path / "old" / "types"
    inner.mkdir(parents=True)
    (inner / "a.txt").write_text("x")
    if os.name == "nt":
        for one in (inner / "a.txt", inner):
            subprocess.run(["attrib", "+R", str(one)], check=True)
    show._gone(tmp_path / "old")
    show._gone(tmp_path / "old")  # nothing there: nothing to do
    assert not (tmp_path / "old").exists()
