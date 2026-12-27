"""The practice entries stay in the database, and the attack test changes the practice data of the first school while it tries every call: both run after all other
tests of the run, in this order, so that they disturb nobody, and so that the attack meets a log with lines in it."""
from __future__ import annotations


def pytest_collection_modifyitems(session, config, items):
    last = [i for name in ("test_practice", "test_attack") for i in items if name in i.nodeid and "safety" in i.nodeid]
    items[:] = [i for i in items if i not in last] + last
