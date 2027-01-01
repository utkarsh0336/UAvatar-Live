"""A school that asks for longer passwords gets them, and never shorter ones than ours (module 12: um.sign_rule)."""
from __future__ import annotations

from school.modules.people import api, guard
from school.people import by_email


def test_the_rule_of_the_school_counts(client, as_):
    me = by_email("teacher@haifa.example")
    assert api._shortest(me) == guard.SHORTEST
    assert client.put("/um/sign-rules", headers=as_("admin@haifa"), json={"shortest": 16, "idle_minutes": 120, "longest_hours": 12}).status_code == 200
    try:
        assert api._shortest(me) == 16
        assert guard.password_problem("violet kettle", shortest=16) == "password_short"
        assert guard.password_problem("violet kettle storm", shortest=16) == ""
        assert client.put("/um/sign-rules", headers=as_("admin@haifa"), json={"shortest": 4, "idle_minutes": 120, "longest_hours": 12}).status_code == 422
        assert api._shortest(by_email("teacher@bergen.example")) == guard.SHORTEST
    finally:
        client.put("/um/sign-rules", headers=as_("admin@haifa"), json={"shortest": 12, "idle_minutes": 120, "longest_hours": 12})


def test_ours_is_the_least():
    assert guard.password_problem("violet kett", shortest=4) == "password_short"
