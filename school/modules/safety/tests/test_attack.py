"""The attack test (14.3, first round): every call of every module, found by itself, as nobody, as the people of one school with the other school's ids and
hostile input, and as UAvatar's admin. It fails only on what is new; what is known stands in KNOWN with the place where its module has it under Faults."""
from __future__ import annotations

import pytest

from school.modules.safety import attack

# What the attack found and its module knows (docs/school/status/<module>.md, Faults), or what is so on purpose. (kind, call) -> why it stands here.
KNOWN: dict[tuple[str, str], str] = {
    ("leak", "GET /people/ways"): "on purpose, practice only: the sign-in page of a PC lists the practice people of both schools; on a server the list is empty (module 3)",
    # [core], told to the lead on 27 Dec; docs/school/status/M03.md and docs/school/security/faults.md. PostgreSQL keeps no NUL byte in a text, so a text with one
    # that reaches the database ends as 500 "mistake" instead of 422: POST /people/sign-in, /people/start, /pattern/notices. Low: nothing is read or changed.
    ("mistake", "a NUL byte in a text"): "faults.md F1",
}


@pytest.fixture(scope="module")
def report(client, tmp_path_factory):
    """Module 1 is never asked: the practice teacher of module 2 answers, as in its own tests."""
    with pytest.MonkeyPatch.context() as m:
        m.setenv("CLASSROOM_TEACHER", "practice")
        m.setenv("UAVATAR_TRAINER_DATA", str(tmp_path_factory.mktemp("trainer")))
        m.setenv("TRAINER_URL", "http://127.0.0.1:9")
        return attack.run(client)


def test_every_module_was_attacked(report):
    assert report.routes > 20 and {"people", "safety"} <= report.modules
    print("\n" + attack.text(report))


def test_nothing_new_was_found(report):
    new = [f for f in report.findings if f.key not in KNOWN and f.kind != "untested"]
    assert not new, "The attack found something new. Write it under Faults of the module and into KNOWN, or repair it:\n" + attack.text(attack.Report(findings=new))


def test_what_was_repaired_leaves_the_list(report):
    found = {f.key for f in report.findings}
    gone = [k for k in KNOWN if k not in found]
    assert not gone or attack.full(), f"Repaired, take it out of KNOWN: {gone}"
