"""The secrets of other programs (sealed.py): sealed, opened only for what they were sealed for, never on a server without a key."""
from __future__ import annotations

import importlib

import pytest

from school.modules.links import sealed
from school.problems import Refused


def test_in_and_out_again():
    kept = sealed.close("s3cret-שלום", "source/a")
    assert "s3cret" not in kept and sealed.open_(kept, "source/a") == "s3cret-שלום"
    with pytest.raises(sealed.Locked):  # somebody copied it into the row of another school
        sealed.open_(kept, "source/b")
    assert sealed.close("", "source/a") == "" == sealed.open_("", "source/a")
    sealed.forget(kept)


def test_a_server_without_a_key_keeps_nothing(monkeypatch):
    if importlib.util.find_spec("school.vault"):
        pytest.skip("vault.py is there: its own tests say what a server without a key does")
    kept = sealed.close("s3cret", "source/a")
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    with pytest.raises(Refused) as no:
        sealed.close("s3cret", "source/a")
    assert no.value.problem.code == "not_ready"
    with pytest.raises(sealed.Locked):  # and a practice file counts for nothing there
        sealed.open_(kept, "source/a")


def test_no_way_out_of_the_folder():
    for name in ("practice:../../x", "practice:", "practice:" + "a" * 31, "practice:" + "A" * 32, "../x"):
        with pytest.raises(Exception) as e:
            sealed.open_(name, "x")
        assert isinstance(e.value, (sealed.Locked, ValueError))
