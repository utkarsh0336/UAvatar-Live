"""Google and Microsoft, prepared: the settings are kept, the state honestly says "account needed", and nothing is sent anywhere."""
from __future__ import annotations

import socket

import pytest

from school import db
from school.people import by_email

GOOGLE = {"domain": "School.Example.org", "client_id": "123456789-abcdefghij0123456789.apps.googleusercontent.com", "sign_in": True, "rosters": True, "classes": False}
MICROSOFT = {"domain": "school.example.org", "tenant": "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0", "client_id": "11111111-2222-3333-4444-555555555555", "sign_in": True}


@pytest.fixture
def no_line(monkeypatch):
    """Any try to reach the internet fails the test."""
    def refused(*_, **__):
        raise AssertionError("something tried to go online")
    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(socket, "getaddrinfo", refused)


def test_settings_are_kept_and_the_state_says_account_needed(client, as_, no_line):
    me = as_("admin@haifa")
    first = client.get("/links/accounts", headers=me).json()
    assert [a["provider"] for a in first] == ["google", "microsoft"] and all(a["state"] == "account_needed" for a in first)
    saved = client.put("/links/accounts/google", headers=me, json=GOOGLE)
    assert saved.status_code == 200, saved.text
    assert saved.json()["domain"] == "school.example.org" and saved.json()["state"] == "account_needed" and saved.json()["sign_in"]
    assert client.put("/links/accounts/microsoft", headers=me, json=MICROSOFT).json()["tenant"] == MICROSOFT["tenant"]
    assert client.get("/links/accounts", headers=as_("admin@bergen")).json()[0]["domain"] == "", "another school sees its own only"
    with db.school(by_email("admin@haifa.example")) as c:
        assert c.execute("select count(*) as n from core.audit where what = 'account.saved'").fetchone()["n"] >= 2


@pytest.mark.parametrize("provider, change, code", [
    ("google", {"domain": "not a domain"}, "wrong_input"),
    ("google", {"domain": "localhost"}, "bad_domain"),
    ("google", {"client_id": "11111111-2222-3333-4444-555555555555"}, "bad_client"),
    ("google", {"tenant": "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"}, "bad_tenant"),
    ("microsoft", {"tenant": "my-school"}, "bad_tenant"),
    ("microsoft", {"client_id": "a\x00b"}, "wrong_input"),
])
def test_wrong_settings_are_refused(client, as_, provider, change, code):
    answer = client.put(f"/links/accounts/{provider}", headers=as_("admin@haifa"), json=(GOOGLE if provider == "google" else MICROSOFT) | change)
    assert answer.status_code == 422 and answer.json()["code"] == code


def test_only_the_office(client, as_):
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "platform@uavatar"):
        assert client.get("/links/accounts", headers=as_(who)).status_code == 403, who
        assert client.put("/links/accounts/google", headers=as_(who), json=GOOGLE).status_code == 403, who
    assert client.put("/links/accounts/yahoo", headers=as_("admin@haifa"), json=GOOGLE).status_code == 422


def test_the_overview(client, as_):
    seen = client.get("/links/overview", headers=as_("admin@haifa")).json()
    assert seen["students"] == 12 and seen["accounts_needed"] == 2 and seen["example_class"].startswith("C-")
    assert client.get("/links/overview", headers=as_("teacher@haifa")).status_code == 403


def test_our_admin_reads_the_addresses_that_he_enters_at_google_and_microsoft(client, as_):
    ways = client.get("/links/ways-back", headers=as_("platform@uavatar")).json()
    assert ways == [{"provider": a["provider"], "redirect": a["redirect"]} for a in client.get("/links/accounts", headers=as_("admin@haifa")).json()]
    assert client.get("/links/ways-back", headers=as_("admin@haifa")).status_code == 403
