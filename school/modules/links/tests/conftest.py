"""The practice schools of the tests have no licence. UAvatar's admin switches the interface on for a test, on the way he has for it (module 12), and off again."""
from __future__ import annotations

import pytest

from school.people import by_email


@pytest.fixture
def interface(client, as_):
    """interface("haifa", False): on or off for a practice school. Both are on when the test begins."""
    def put(school: str, on: bool) -> None:
        done = client.put(f"/licences/schools/{by_email(f'admin@{school}.example').school_id}/switches/api", headers=as_("platform@uavatar"), json={"on": on})
        assert done.status_code == 200, done.text

    for school in ("haifa", "bergen"):
        put(school, True)
    yield put
    for school in ("haifa", "bergen"):
        put(school, False)
