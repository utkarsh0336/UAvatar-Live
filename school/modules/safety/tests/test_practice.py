"""The practice entries: once, labelled, on a PC only. In a database of its own way: everything is put into one check here and stays, as on a PC."""
from __future__ import annotations

from school.modules.safety import practice


def test_never_on_a_server(monkeypatch):
    monkeypatch.setenv("SCHOOL_LIVE", "1")
    assert practice.build() == []
