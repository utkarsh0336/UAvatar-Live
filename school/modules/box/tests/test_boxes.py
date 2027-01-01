"""A classroom box and the centre (module 9, tasks 9.1 and 9.2): who may come, what goes down, what comes up, and that nothing is lost and nothing is twice."""
from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from school import db, events, offers
from school.boxed import sync
from school.modules.box import rows as r
from school.people import by_email

ADMIN = {"X-Stand-In": "admin@haifa"}
TEACHER = {"X-Stand-In": "teacher@haifa"}


def rows(sql: str, *values) -> list[dict]:
    with db.pool().connection() as c:
        return c.execute(sql, values).fetchall()


def class_of(name: str, school: str = "haifa") -> str:
    return str(rows("select k.id from core.class k join core.person p on p.id = k.in_charge where k.name = %s and p.email = %s", name, f"teacher@{school}.example")[0]["id"])


def new_box(client, name: str, classes: list[str], **more) -> dict:
    made = client.post("/box/boxes", headers=ADMIN, json={"name": name, "class_ids": classes} | more)
    assert made.status_code == 201, made.text
    return made.json()


def one(client, box) -> dict:
    """The box as the office sees it."""
    return next(b for b in client.get("/box/boxes", headers=ADMIN).json() if b["id"] == box.id)


@pytest.fixture(scope="module")
def box(request, client, a_box):
    """The box of class 8A, joined and filled."""
    room = str(rows("select id from core.device where name = 'Room 12' and school_id = %s", by_email("admin@haifa.example").school_id)[0]["id"])
    made = new_box(client, "Box of room 12" if request.module.__name__.endswith("test_boxes") else f"Box for {request.module.__name__[-20:]}", [class_of("8A")], room_id=room)
    a_box.join(made["code"])
    a_box.id = made["id"]
    assert a_box.round()
    yield a_box
    with db.pool().connection() as c:  # the tests of the others count the rows of the practice school
        held = [x["id"] for x in c.execute("select session_id as id from box.held where box_id = %s", (a_box.id,)).fetchall()]
        c.execute("delete from core.event where session_id = any(%s)", (held,))
        c.execute("delete from core.session where id = any(%s)", (held,))
        c.execute("delete from core.device where id = (select device_id from box.box where id = %s)", (a_box.id,))


def begin(box, headers=TEACHER) -> str:
    """A class that is planned and started on the box, by the teacher in the room."""
    kid, lesson = class_of("8A"), str(box.rows("select id from core.lesson limit 1")[0]["id"])
    with box.here():
        ahead = box.client.post("/classroom/sessions", headers=headers, json={"class_id": kid, "lesson_id": lesson})
        assert ahead.status_code == 201, ahead.text
        sid = ahead.json()["id"]
        started = box.client.post(f"/classroom/sessions/{sid}/do", headers=headers, json={"what": "start"})
        assert started.status_code == 200, started.text
    return sid


def act(box, sid: str, what: str) -> None:
    with box.here():
        said = box.client.post(f"/classroom/sessions/{sid}/do", headers=TEACHER, json={"what": what})
        assert said.status_code == 200, said.text


def compare(box, sid: str) -> dict[str, int]:
    """Row by row: what the box has of this lesson is in the centre, the same, and nothing else."""
    counts = {}
    for table, skip in (("core.session", {"changed_at", "device_id"}), ("classroom.run", {"changed_at"}), ("classroom.participant", {"changed_at"}), ("classroom.question", {"changed_at"}), ("classroom.talk", {"changed_at"}), ("classroom.answer", {"changed_at"}),
                        ("core.event", {"changed_at", "came_at", "device_id"}), ("learning.answer", {"changed_at"})):
        where = "id" if table == "core.session" else "session_id"
        here, there = ({str(x["id"]): {k: v for k, v in x.items() if k not in skip} for x in found} for found in
                       (box.rows(f"select * from {table} where {where} = %s", sid), rows(f"select * from {table} where {where} = %s", sid)))
        assert here == there, table
        counts[table] = len(here)
    return counts


# ---- who may come

def test_a_code_works_once_and_only_for_a_day(client, box):
    code = new_box(client, "Box for a try", [class_of("8B")])
    assert client.post("/box/centre/join", json={"code": "WRNG-CDE0", "key_hash": "a" * 64}).json()["code"] == "wrong_box_code"
    typed = code["code"].lower().replace("-", " ")
    first = client.post("/box/centre/join", json={"code": typed, "key_hash": "a" * 64})
    assert first.status_code == 200 and first.json()["name"] == "Box for a try"
    assert client.post("/box/centre/join", json={"code": typed, "key_hash": "b" * 64}).status_code == 404, "the code is gone"
    again = client.post(f"/box/boxes/{code['id']}/code", headers=ADMIN).json()
    with db.pool().connection() as c:
        assert c.execute("select key_hash from core.device where name = 'Box for a try'").fetchone()["key_hash"] is None, "the old PC is not known any more"
        c.execute("update box.box set code_until = now() - interval '1 minute' where id = %s", (code["id"],))
    assert client.post("/box/centre/join", json={"code": again["code"], "key_hash": "b" * 64}).status_code == 404, "a day is over"


def test_only_the_office_sets_boxes_up_and_only_its_own(client, as_, box):
    body = {"name": "Strange box", "class_ids": [class_of("8A")]}
    for who in ("teacher@haifa", "student1@haifa", "parent@haifa", "trustee@haifa", "platform@uavatar"):
        assert client.post("/box/boxes", headers=as_(who), json=body).status_code == 403, who
        assert client.get("/box/boxes", headers=as_(who)).status_code == 403, who
        assert client.post(f"/box/boxes/{box.id}/block", headers=as_(who)).status_code == 403, who
    assert client.post("/box/boxes", headers=as_("admin@bergen"), json=body).status_code == 404, "a class of another school"
    for method, path in (("post", "/block"), ("post", "/code"), ("get", "/log")):
        assert getattr(client, method)(f"/box/boxes/{box.id}{path}", headers=as_("admin@bergen")).status_code == 404
    assert client.patch(f"/box/boxes/{box.id}", headers=as_("admin@bergen"), json=body).status_code == 404
    assert client.post("/box/boxes", headers=ADMIN, json={"name": "box of ROOM 12", "class_ids": [class_of("8A")]}).json()["code"] == "twice"


def test_the_key_of_a_box_opens_only_the_calls_of_a_box(client, as_, box):
    head = box.line.head
    assert client.get("/box/centre/lessons", headers=head).status_code == 200
    for path in ("/me", "/box/boxes", "/box/state", "/classroom/today", "/learning/quizzes", "/people/accounts"):
        assert client.get(path, headers=head).status_code == 401, path
    for who in ("admin@haifa", "teacher@haifa", "student1@haifa", "platform@uavatar"):
        assert client.post("/box/centre/down", headers=as_(who), json={"now": datetime.now(UTC).isoformat()}).status_code == 403, who
    name, key = head["X-Box-Key"].split(".")
    for wrong in (f"{name}.{key}x", f"{name}.", key, "", f"D-0000-0000.{key}"):
        assert client.get("/box/centre/lessons", headers={"X-Box-Key": wrong}).status_code == 401
    assert rows("select key_hash from core.device where uid = %s", name)[0]["key_hash"] != key


# ---- down

def test_only_the_classes_of_the_room_lie_on_the_box(box):
    mine = {str(x["person_id"]) for x in rows("select person_id from core.class_student where class_id = %s", class_of("8A"))}
    here = box.rows("select id, kind, email, shown_name from core.person")
    assert {str(p["id"]) for p in here if p["kind"] == "student"} == mine and len(mine) == 8
    assert not [p for p in here if p["kind"] == "student" and p["email"]], "a student's e-mail is not needed there"
    assert {p["email"] for p in here if p["kind"] == "staff"} == {"teacher@haifa.example"}, "only who teaches there"
    assert [x["name"] for x in box.rows("select name from core.class")] == ["8A"]
    assert len(box.rows("select id from core.school")) == 1 and not box.rows("select 1 as x from core.guardian_of") and not box.rows("select 1 as x from core.event")
    assert not box.rows("select 1 as x from core.lesson where state <> 'approved'") and box.rows("select 1 as x from core.lesson")
    assert not box.rows("select 1 as x from core.device where key_hash is not null")
    held = {str(x["person_id"]) for x in rows("select person_id from box.holds where box_id = %s and gone_at is null", box.id)}
    assert held == {str(p["id"]) for p in here}, "the school knows whose data lies on the box"


def test_the_password_goes_and_the_second_factor_stays(client, box):
    who = by_email("teacher@haifa.example")
    with db.pool().connection() as c:
        c.execute("insert into people.secret (school_id, person_id, password, factor, factor_on, spare, start_code) values (%s, %s, 'scrypt$x', 'v1.secret', true, '{a}', 'code')", (who.school_id, who.id))
    assert box.round()
    row = box.rows("select * from people.secret where person_id = %s", who.id)[0]
    assert (row["password"], row["factor"], row["factor_on"], row["spare"], row["start_code"]) == ("scrypt$x", "", False, [], "")
    with box.pool.connection() as c:  # the teacher sets a second factor up on the box
        c.execute("update people.secret set factor = 'v1.of-the-box', factor_on = true where person_id = %s", (who.id,))
    with db.pool().connection() as c:
        c.execute("update people.secret set password = 'scrypt$new' where person_id = %s", (who.id,))
    assert box.round()
    row = box.rows("select * from people.secret where person_id = %s", who.id)[0]
    assert (row["password"], row["factor"], row["factor_on"]) == ("scrypt$new", "v1.of-the-box", True)
    with db.pool().connection() as c:
        c.execute("delete from people.secret where person_id = %s", (who.id,))
    assert box.round() and not box.rows("select 1 as x from people.secret")


def test_changes_go_down_and_what_is_gone_goes(client, box):
    student = by_email("student8@haifa.example")
    other = by_email("student9@haifa.example")
    with db.pool().connection() as c:
        c.execute("update core.person set shown_name = 'Ronit' where id = %s", (student.id,))
        c.execute("update core.class_student set class_id = %s where person_id = %s", (class_of("8A"), other.id))  # moves into the class: the person's own row does not change
    try:
        assert box.round()
        assert box.rows("select shown_name from core.person where id = %s", student.id)[0]["shown_name"] == "Ronit"
        assert box.rows("select 1 as x from core.person where id = %s", other.id)
        calls = box.line.calls
        assert box.round() and box.line.calls - calls == 1, "nothing new: one short question"
        with db.pool().connection() as c:
            c.execute("update core.class_student set class_id = %s where person_id = %s", (class_of("8B"), other.id))
        assert box.round() and not box.rows("select 1 as x from core.person where id = %s", other.id), "a student who left the class leaves the box"
        assert rows("select gone_at from box.holds where box_id = %s and person_id = %s", box.id, other.id)[0]["gone_at"]
    finally:
        with db.pool().connection() as c:
            c.execute("update core.person set shown_name = %s where id = %s", (student.name, student.id))


def test_a_question_is_answered_on_the_box_from_the_books_of_the_school(client, box):
    """Without internet the same answer with the same book and page as in the centre, and none any more when the knowledge admin has taken the set away."""
    from school.modules.knowledge.tests import test_knowledge as books
    eitan = str(rows("select id from core.avatar where trainer_id = 'eitan' limit 1")[0]["id"])

    def said(where: str) -> dict:
        with db.school(by_email("teacher@haifa.example")) as c:
            return offers.ask("knowledge.answer", c, "What is a variable?", avatar_id=eitan, language="en", stand_in={"where": where})
    try:
        s = books.a_set(client, books.approved(client))
        books.attach(client, s)
        assert box.round()
        there = said("centre")
        box.line.cut = lambda n, path: "before"
        with box.here():
            here = said("box")
        assert there["sure"] and here["sure"] and here["sentences"] == there["sentences"] and here["sources"] == there["sources"] == ["Practice Maths 8, page 1"], (here, there)
        box.line.cut = lambda n, path: ""
        assert client.delete(f"/knowledge/admin/avatars/eitan/sets/{s['id']}", headers=books.ADMIN).status_code == 200
        assert box.round()
        with box.here():
            assert not said("box")["sure"]
    finally:
        box.line.cut = lambda n, path: ""
        with db.pool().connection() as c:
            c.execute("delete from knowledge.attached; delete from knowledge.set_book; delete from knowledge.kset; delete from knowledge.passage; delete from knowledge.book")


# ---- up

def test_who_looked_at_what_reaches_the_log_of_the_centre(box):
    """A teacher opens everything that can be opened on the box. Reading writes lines into the log (who saw the report of a student): none of them may be refused in the centre."""
    with box.here():
        paths = [p for p, ways in box.client.get("/openapi.json").json()["paths"].items() if "get" in ways and "{" not in p]
        broken = [p for p in paths if box.client.get(p, headers=TEACHER).status_code >= 500]
    assert len(paths) > 80 and not broken, broken
    lines = {str(x["id"]): x["what"] for x in box.rows("select id, what from core.audit")}
    assert "report.read" in lines.values() and box.round()
    assert not box.rows("select of_table, no from boxed.sent where no <> ''")
    assert {str(x["id"]) for x in rows("select id from core.audit")} >= set(lines)
    counts = lambda found: {(str(x["person_id"]), x["hour"], x["call"]): x["n"] for x in found}  # and what was refused: the office sees who tried it
    sql = "select person_id, hour, call, n from safety.refused"
    here, there = counts(box.rows(sql)), counts(rows(sql))
    assert len(here) > 10 and all(there.get(k, 0) >= n for k, n in here.items())


def test_a_class_on_the_box_is_in_the_centre_afterwards(client, as_, box):
    box.line.cut = lambda n, path: "before"
    sid = begin(box)
    with box.here():
        assert box.client.post(f"/classroom/sessions/{sid}/enter", headers=box.student("student1@haifa")).status_code == 200
        assert box.client.post(f"/classroom/sessions/{sid}/hand", headers=box.student("student1@haifa"), json={"up": True}).status_code == 200
        asked = box.client.post(f"/classroom/sessions/{sid}/ask", headers=box.student("student1@haifa"), json={"way": "text", "text": "What does three x mean?"})
        assert asked.status_code == 201, asked.text
    assert not box.round() and not rows("select 1 as x from core.session where id = %s", sid), "no line"
    assert box.rows("select waiting, line from boxed.state")[0]["waiting"] > 5
    box.line.cut = lambda n, path: "after" if n % 2 else ""
    for _ in range(6):
        box.round()
    box.line.cut = lambda n, path: ""
    act(box, sid, "end")
    assert box.round()
    counts = compare(box, sid)
    assert counts["classroom.participant"] == 1 and counts["classroom.question"] == 1 and counts["core.event"] >= 5
    assert box.rows("select waiting, line from boxed.state")[0] == {"waiting": 0, "line": True}, box.rows("select * from boxed.round order by id desc limit 5")
    assert one(client, box)["state"] == "here" and one(client, box)["waiting"] == 0
    held = rows("select both_places from box.held where session_id = %s", sid)
    assert [h["both_places"] for h in held] == [False]
    with db.pool().connection() as c:  # the chain of the log is whole
        assert not c.execute("select 1 as x from core.audit a where hash <> core.audit_hash(a)").fetchall()


def test_a_thousand_rows_and_ten_cuts_none_lost_none_twice(box):
    """Ten cuts at random moments: before the centre hears anything, or after it has saved and before the answer is back."""
    chance, sid = random.Random(9), begin(box)
    people = [str(x["id"]) for x in box.rows("select id from core.person where kind = 'student'")]
    teacher = by_email("teacher@haifa.example")
    with box.here(), db.school(teacher) as c:
        for n in range(1000):
            events.record(c, teacher, "answer.given", session=sid, person=people[n % 8], data={"question": f"practice-{n}", "topic": "equations.balance", "right": n % 3 > 0, "points": 1, "of": 1, "way": "text"})
    cuts = {n: chance.choice(("before", "after")) for n in chance.sample(range(2, 14), 10)}
    begun = box.line.calls
    box.line.cut = lambda n, path: cuts.pop(n - begun, "")
    tries = 0
    while not box.round(down=False) or cuts:
        tries += 1
        assert tries < 40, box.rows("select * from boxed.round order by id desc limit 5")
        cuts = {n: how for n, how in cuts.items() if n > box.line.calls - begun}
    box.line.cut = lambda n, path: ""
    act(box, sid, "end")
    assert box.round() and compare(box, sid)["core.event"] >= 1002


def test_the_centre_takes_nothing_of_another_class_or_school(client, box):
    sid, kid = str(uuid.uuid4()), class_of("8B")
    stranger, mine = by_email("student12@haifa.example"), by_email("student1@haifa.example")
    here = rows("select * from core.session where class_id = %s and state = 'ended' limit 1", class_of("8A"))[0]
    own = str(here["id"])
    event = lambda **v: {"id": str(uuid.uuid4()), "at": datetime.now(UTC).isoformat(), "kind": "student.joined", "session_id": own, "person_id": mine.id, "data": {"way": "qr"}, "school_id": str(by_email("admin@bergen.example").school_id)} | v
    session = {"id": sid, "class_id": kid, "subject_id": str(here["subject_id"]), "state": "ended", "mode": "offline", "started_at": datetime.now(UTC).isoformat(), "ended_at": datetime.now(UTC).isoformat()}
    of_bergen = str(rows("select s.id from core.session s join core.school h on h.id = s.school_id where h.name like 'Bergen%%' limit 1")[0]["id"])
    sent = {"core.session": [session], "core.event": [event(person_id=stranger.id), event(session_id=of_bergen), event(kind="nobody.knows"), good := event(), event(at="not a time")],
            "core.person": [{"id": mine.id, "shown_name": "Somebody else"}]}
    said = client.post("/box/centre/up", headers=box.line.head, json={"now": datetime.now(UTC).isoformat(), "rows": sent})
    assert said.status_code == 200, said.text
    got = said.json()
    assert list(got["refused"]["core.session"].values()) == ["not_of_this_room"]
    assert sorted(got["refused"]["core.event"].values()) == ["no_kind", "not_of_this_room", "wrong_input"]
    assert list(got["later"]) == ["core.event"], "a lesson of another school looks like one that is not there"
    assert got["saved"] == {"core.event": [good["id"]]}
    assert str(rows("select school_id from core.event where id = %s", good["id"])[0]["school_id"]) == mine.school_id, "the school is that of the key, never what the box says"
    assert rows("select shown_name from core.person where id = %s", mine.id)[0]["shown_name"] == mine.name
    with db.pool().connection() as c:
        c.execute("delete from core.event where id = %s", (good["id"],))


def test_a_stolen_key_writes_no_marks_and_no_words_into_the_log(client, box):
    """The guard's look at it: with the key of a box nobody lays a mark over the teacher's, and nobody writes other words into the log or the events than a class makes."""
    mine, teacher = by_email("student1@haifa.example"), by_email("teacher@haifa.example")
    own = str(rows("select id from core.session where class_id = %s and state = 'ended' limit 1", class_of("8A"))[0]["id"])
    now = datetime.now(UTC).isoformat()
    line = lambda **v: {"id": str(uuid.uuid4()), "person_id": teacher.id, "what": "people.signed_in", "target": teacher.uid, "detail": {"step": "password"}, "at": now} | v
    event = lambda **v: {"id": str(uuid.uuid4()), "at": now, "kind": "student.joined", "session_id": own, "person_id": mine.id, "data": {"way": "qr"}} | v
    sent = {"core.audit": [good := line(), line(what="safety.may_changed"), line(what="people.start_code_made"), line(detail={"x": "y" * 5000})],
            "core.event": [event(kind="homework.done", data={}), early := event(at="2020-01-01T10:00:00+00:00"), late := event(at=(datetime.now(UTC) + timedelta(days=30)).isoformat())]}
    got = client.post("/box/centre/up", headers=box.line.head, json={"now": now, "rows": sent}).json()
    assert got["saved"] == {"core.audit": [good["id"]], "core.event": [early["id"], late["id"]]} and len(got["refused"]["core.audit"]) == 3 and len(got["refused"]["core.event"]) == 1
    kept = rows("select detail from core.audit where id = %s", good["id"])[0]["detail"]
    assert kept["device"] == "Box of room 12" and kept["written"] == now
    first, last = (rows("select at from core.event where id = %s", e["id"])[0]["at"] for e in (early, late))
    assert datetime.now(UTC) - timedelta(days=2) < first < last <= datetime.now(UTC), "before the box was there, and tomorrow: moved to what can be"
    with db.pool().connection() as c:
        c.execute("delete from core.event where id = any(%s::uuid[])", ([early["id"], late["id"]],))


def test_marks_by_hand_stay_those_of_the_centre(client, box):
    mine, teacher, now = by_email("student1@haifa.example"), by_email("teacher@haifa.example"), datetime.now(UTC)
    with db.pool().connection() as c:
        one = lambda sql, *v: str(c.execute(f"{sql} returning id", v).fetchone()["id"])
        school, maths = teacher.school_id, c.execute("select id from core.subject where code = 'maths' and school_id = %s", (teacher.school_id,)).fetchone()["id"]
        topic = one("insert into learning.topic (school_id, subject_id, grade, code, names) values (%s, %s, 8, 'box.try', '{\"en\": \"Try\"}')", school, maths)
        question = one("""insert into learning.question (school_id, topic_id, kind, level, language, text, body, key, marks, source, state) values (%s, %s, 'one', 1, 'en', 'Which?', '{"options": ["a", "b"]}', '{"right": 0}', 1,
                          'Practice', 'draft')""", school, topic)
        quiz = one("insert into learning.quiz (school_id, class_id, subject_id, title, language, place, state) values (%s, %s, %s, 'Try', 'en', 'class', 'open')", school, class_of("8A"), maths)
        c.execute("insert into learning.quiz_question (school_id, quiz_id, question_id, n) values (%s, %s, %s, 1)", (school, quiz, question))
    answer = {"id": str(uuid.uuid4()), "quiz_id": quiz, "question_id": question, "person_id": mine.id, "way": "text", "given": {"choice": 1}, "at": now.isoformat()}
    mark = lambda how, **v: {"id": str(uuid.uuid4()), "answer_id": answer["id"], "points": 0, "out_of": 1, "correct": False, "how": how, "final": True, "at": now.isoformat()} | v
    up = lambda **sent: client.post("/box/centre/up", headers=box.line.head, json={"now": datetime.now(UTC).isoformat(), "rows": {f"learning.{k}": v for k, v in sent.items()}}).json()
    try:
        assert list(up(answer=[answer], mark=[mark("key")])["saved"]) == ["learning.answer", "learning.mark"]
        with db.pool().connection() as c:
            c.execute("insert into learning.mark (school_id, answer_id, points, out_of, correct, how, final, person_id) values (%s, %s, 1, 1, true, 'teacher', true, %s)", (teacher.school_id, answer["id"], teacher.id))
        said = up(mark=[mark("key"), mark("teacher", points=0, person_id=teacher.id)])
        assert len(said["had"]["learning.mark"]) == 1 and list(said["refused"]["learning.mark"].values()) == ["only_centre"]
        assert rows("select how, points from learning.mark where answer_id = %s order by at desc limit 1", answer["id"])[0]["how"] == "teacher"
    finally:
        with db.pool().connection() as c:
            c.execute("delete from learning.quiz where id = %s", (quiz,))
            c.execute("delete from learning.question where id = %s", (question,))
            c.execute("delete from learning.topic where id = %s", (topic,))


def test_who_runs_the_school_has_no_password_on_a_box(box):
    who = by_email("teacher@haifa.example")
    with db.pool().connection() as c:
        c.execute("insert into people.secret (school_id, person_id, password) values (%s, %s, 'scrypt$x')", (who.school_id, who.id))
        c.execute("insert into core.role (person_id, school_id, role, position) values (%s, %s, 'school_admin', '')", (who.id, who.school_id))
    try:
        assert box.round() and not box.rows("select 1 as x from people.secret where password <> ''") and not box.rows("select 1 as x from core.role where role = 'school_admin'")
    finally:
        with db.pool().connection() as c:
            c.execute("delete from core.role where person_id = %s and role = 'school_admin'", (who.id,))
            c.execute("delete from people.secret where person_id = %s", (who.id,))
    assert box.round()


def test_a_wrong_clock_is_put_right(client, box):
    mine, own = by_email("student1@haifa.example"), str(rows("select id from core.session where class_id = %s and state = 'ended' limit 1", class_of("8A"))[0]["id"])
    wrong = datetime.now(UTC) - timedelta(days=400)
    e = {"id": str(uuid.uuid4()), "at": (wrong - timedelta(minutes=10)).isoformat(), "kind": "student.joined", "session_id": own, "person_id": mine.id, "data": {"way": "qr"}}
    assert client.post("/box/centre/up", headers=box.line.head, json={"now": wrong.isoformat(), "rows": {"core.event": [e]}}).json()["saved"]
    at = rows("select at from core.event where id = %s", e["id"])[0]["at"]
    assert abs((datetime.now(UTC) - timedelta(minutes=10) - at).total_seconds()) < 5
    assert abs(one(client, box)["clock_off"]) > 30_000_000
    with db.pool().connection() as c:
        c.execute("delete from core.event where id = %s", (e["id"],))


def test_begun_in_both_places_loses_nothing(client, as_, box):
    """The line is cut before the class: the same planned lesson is begun in the centre by one, and on the box by another."""
    planned = client.post("/classroom/sessions", headers=TEACHER, json={"class_id": class_of("8A"), "lesson_id": str(box.rows("select id from core.lesson limit 1")[0]["id"])})
    sid = planned.json()["id"]
    assert box.round() and box.rows("select state from core.session where id = %s", sid)[0]["state"] == "planned", "a planned lesson goes down"
    assert client.post(f"/classroom/sessions/{sid}/do", headers=TEACHER, json={"what": "start"}).status_code == 200
    act(box, sid, "start")
    with box.here():
        assert box.client.post(f"/classroom/sessions/{sid}/enter", headers=box.student("student2@haifa")).status_code == 200
    assert client.post(f"/classroom/sessions/{sid}/enter", headers=as_("student3@haifa")).status_code == 200
    assert box.round()
    who = {str(x["person_id"]) for x in rows("select person_id from classroom.participant where session_id = %s", sid)}
    assert who == {by_email("student2@haifa.example").id, by_email("student3@haifa.example").id}
    assert rows("select both_places from box.held where session_id = %s", sid)[0]["both_places"] and rows("select state from core.session where id = %s", sid)[0]["state"] == "running"
    act(box, sid, "end")
    assert client.post(f"/classroom/sessions/{sid}/do", headers=TEACHER, json={"what": "end"}).status_code == 200
    assert box.round() and box.rows("select waiting from boxed.state")[0]["waiting"] == 0


# ---- clean and the end

def test_only_what_is_saved_and_old_goes_from_the_box(client, box):
    sid = begin(box)
    act(box, sid, "end")
    with box.pool.connection() as c:
        c.execute("update core.session set started_at = now() - interval '20 days', ended_at = now() - interval '20 days' where id = %s", (sid,))
    box.line.cut = lambda n, path: "before"
    box.round()
    assert box.rows("select 1 as x from core.session where id = %s", sid), "not saved yet: it stays, however old it is"
    box.line.cut = lambda n, path: ""
    young = str(box.rows("select id from core.session where ended_at > now() - interval '1 day' limit 1")[0]["id"])
    assert box.round() and not box.rows("select 1 as x from core.session where id = %s", sid) and not box.rows("select 1 as x from core.event where session_id = %s", sid)
    assert box.rows("select 1 as x from core.session where id = %s", young), "14 days are not over"
    assert rows("select 1 as x from core.session where id = %s", sid) and rows("select 1 as x from core.event where session_id = %s", sid), "in the centre it stays"


def test_every_table_that_a_class_writes_is_on_the_list(box):
    """A table that a class on the box writes and that is not in rows.UP would stay there and be lost. These stay by intention: the messages to the screens, sign-ins, the camera's sign of life."""
    stay = {"classroom.message", "people.session", "people.attempt", "people.secret", "camera.run", "box.word", "core.tombstone", "public.migration", "languages.choice", "safety.log_end",
            "machines.place_rule"}  # the switch for graphics cards, of the operator of the centre
    tables = [x["t"] for x in box.rows("select schemaname || '.' || relname as t from pg_stat_user_tables where schemaname not in ('boxed')")]
    down = {d.table for d in r.DOWN}
    filled = {t for t in tables if box.rows(f"select 1 as x from {t} limit 1")}
    assert filled <= {u.table for u in r.UP} | down | stay, filled - {u.table for u in r.UP} - down - stay
    with box.pool.connection() as c:
        assert all(set(u.sets) | set(u.times) <= set(r._columns(c, u.table)) for u in r.UP)


def test_a_blocked_box_is_told_so_and_a_new_code_makes_it_strange(client, box):
    again = client.post(f"/box/boxes/{box.id}/code", headers=ADMIN)
    assert again.status_code == 200
    with pytest.raises(sync.Unknown):
        box.round()
    box.join(again.json()["code"])
    assert box.round()
    assert client.post(f"/box/boxes/{box.id}/block", headers=ADMIN).json()["state"] == "blocked"
    with pytest.raises(sync.Blocked):
        assert box.round(), box.rows("select wrong from boxed.round order by id desc limit 1")[0]["wrong"]
    log = client.get(f"/box/boxes/{box.id}/log", headers=ADMIN).json()
    assert {x["way"] for x in log} >= {"up", "down", "join"}
