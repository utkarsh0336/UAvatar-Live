"""The number of a module comes from the name of its folder, or from the file .module in the copy of an agent."""
from __future__ import annotations

from pathlib import Path

from school.settings import number_of


def test_the_name_of_the_folder(tmp_path: Path):
    folder = tmp_path / "M05-quizzes"
    folder.mkdir()
    assert number_of(folder) == 5
    (folder / ".module").write_text("19")
    assert number_of(folder) == 5  # the name wins


def test_the_file_module_in_every_writing(tmp_path: Path):
    folder = tmp_path / "agent-a1b2c3"
    folder.mkdir()
    assert number_of(folder) == 0
    for raw in (b"19", b"19\r\n", "19".encode("utf-8-sig"), "19\r\n".encode("utf-16"), "19".encode("utf-16-le"), "19".encode("utf-16-be")):
        (folder / ".module").write_bytes(raw)
        assert number_of(folder) == 19, raw
    (folder / ".module").write_bytes(b" 7 ")
    assert number_of(folder) == 7
    for raw in (b"", b"none", "\ufeff".encode("utf-16")):
        (folder / ".module").write_bytes(raw)
        assert number_of(folder) == 0, raw
