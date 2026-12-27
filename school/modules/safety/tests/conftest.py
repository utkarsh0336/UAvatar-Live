"""The attack test changes the practice data of the first school while it tries every call: it runs after all other tests of the run, so that it disturbs nobody."""
from __future__ import annotations


def pytest_collection_modifyitems(session, config, items):
    last = [i for i in items if "test_attack" in i.nodeid and "safety" in i.nodeid]
    items[:] = [i for i in items if i not in last] + last
