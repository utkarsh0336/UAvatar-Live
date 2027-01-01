"""In the middle of a lesson the service and its database are killed hard, as when the power goes. Every answer that a student was told is saved is there afterwards, once; and
the lesson goes on (PDF 13, task 14.2). A service of its own with real calls over HTTP, a database of its own, and only the programs that this test started are ended."""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from school import __main__ as start
from school import db
from school.settings import REPO, postgres

BUILD = "from school import db, demo; db.migrate(); demo.build(); from school.modules.learning import practice; practice.build()"


class Service:
    """The service with its own port, the login of the service, and nothing of the owner."""

    def __init__(self, folder):
        import pixeltable_pgserver.utils
        pixeltable_pgserver.utils.POSTGRES_VERSIONS[16] = postgres()
        (folder / "database").mkdir(parents=True)
        self.folder = folder
        self.database = pixeltable_pgserver.get_server(folder / "database", cleanup_mode="stop")
        self.program = None

    def env(self, **more):
        kept = {k: v for k, v in os.environ.items() if k not in ("SCHOOL_DATABASE", "SCHOOL_DATABASE_OWNER")}
        return kept | start.UTF8 | {"UAVATAR_SCHOOL_DATA": str(self.folder), "MACHINES_WATCH": "0", "HOME_PRACTICE_SCHOOL": "0", "CLASSROOM_TEACHER": "practice"} | more

    def begin(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.program = subprocess.Popen([sys.executable, "-c", start.SERVICE], cwd=REPO, stdin=subprocess.PIPE,
                                        env=self.env(SCHOOL_PORT=str(self.port), SCHOOL_DATABASE=make_conninfo(self.database.get_uri(), user=db.SERVICE)))
        until = time.monotonic() + 90
        while time.monotonic() < until and self.program.poll() is None:
            try:
                if self.call("GET", "/health")[0] == 200:
                    return
            except OSError:
                time.sleep(0.2)
        raise AssertionError("the service does not answer")

    def call(self, how, path, who="teacher@haifa", body=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=how, data=None if body is None else json.dumps(body).encode(), headers={"X-Stand-In": who, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=20) as a:
                return a.status, json.loads(a.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"null")

    def good(self, *args, **more):
        code, said = self.call(*args, **more)
        assert code < 300, (args, code, said)
        return said

    def power_off(self):
        """First the database, so that nobody can end anything in good order, then the service."""
        os.kill(self.database.get_pid(), signal.SIGTERM if os.name == "nt" else signal.SIGKILL)  # on Windows this is TerminateProcess: no goodbye either
        self.program.kill()
        self.program.wait()

    def end(self):
        if self.program and self.program.poll() is None:
            self.program.kill()
            self.program.wait()
        self.database.cleanup()


@pytest.fixture
def service(tmp_path):
    s = Service(tmp_path / "own")
    try:
        done = subprocess.run([sys.executable, "-c", BUILD], cwd=REPO, env=s.env(SCHOOL_DATABASE_OWNER=s.database.get_uri()), capture_output=True, text=True, encoding="utf-8")
        assert done.returncode == 0, done.stderr[-2000:]
        yield s
    finally:
        s.end()


def test_no_answer_is_lost_when_the_power_goes(service):
    s = service
    s.begin()
    today = s.good("GET", "/classroom/today")
    group = next(k for k in today["classes"] if k["name"] == "8A")
    lesson = s.good("POST", "/classroom/sessions", body={"class_id": group["id"], "lesson_id": today["lessons"][0]["id"]})
    s.good("POST", f"/classroom/sessions/{lesson['id']}/do", body={"what": "start"})
    topics = [t["id"] for t in s.good("GET", "/learning/choices")["topics"]]
    quiz = s.good("POST", "/learning/quizzes", body={"class_id": group["id"], "title": "In the middle", "place": "class", "topics": topics[:20], "count": 20, "session_id": lesson["id"]})
    s.good("POST", f"/learning/quizzes/{quiz['id']}/do", body={"what": "open"})
    s.good("POST", f"/learning/quizzes/{quiz['id']}/do", body={"what": "show", "n": quiz["questions"]})
    students = [w for w in (f"student{i}@haifa" for i in range(1, 30)) if s.call("POST", f"/classroom/sessions/{lesson['id']}/enter", who=w)[0] == 200]
    assert len(students) >= 3
    sent, saved, hands, lock = {}, {}, [], threading.Lock()

    def works(who):
        items = s.good("GET", f"/learning/quizzes/{quiz['id']}/play", who=who)["items"]
        try:
            for item in items:
                given = {"choice": 0} if "choices" in item["body"] or "options" in item["body"] else {"text": "7"}
                answer = {"id": str(uuid.uuid4()), "question_id": item["id"], "way": "text", "given": given}
                with lock:
                    sent[answer["id"]] = (who, answer)
                code, said = s.call("POST", f"/learning/quizzes/{quiz['id']}/answers", who=who, body=answer)
                with lock:
                    if code == 201:
                        saved[answer["id"]] = who
                    elif code < 500:
                        sent.pop(answer["id"])  # refused, such as a number where a word belongs: it was never to be saved
        except (OSError, ValueError):
            pass

    def waves(who):
        try:
            while True:  # until the line is dead
                if s.call("POST", f"/classroom/sessions/{lesson['id']}/hand", who=who, body={"up": True})[0] == 200:
                    with lock:
                        hands.append(who)
        except (OSError, ValueError):
            pass

    class_ = [threading.Thread(target=does, args=(w,)) for w in students for does in (works, waves)]
    for t in class_:
        t.start()
    until = time.monotonic() + 60
    while time.monotonic() < until and not (len(saved) >= 2 * len(students) and len(hands) >= 20):
        time.sleep(0.01)
    s.power_off()
    for t in class_:
        t.join(30)
    told = (len(saved), len(hands))
    assert told[0] >= 2 * len(students) and told[1] >= 20, told

    began = time.monotonic()
    s.database.start()
    s.begin()
    back = time.monotonic() - began
    with psycopg.connect(s.database.get_uri()) as c:
        there = [str(i) for (i,) in c.execute("select id from learning.answer where quiz_id = %s", (quiz["id"],)).fetchall()]
        marks = c.execute("select count(distinct answer_id) from learning.mark m join learning.answer a on a.id = m.answer_id where a.quiz_id = %s", (quiz["id"],)).fetchone()[0]
        events = c.execute("select count(*) from core.event where session_id = %s and kind = 'answer.given'", (lesson["id"],)).fetchone()[0]
        raised = c.execute("select count(*) from core.event where session_id = %s and kind = 'hand.raised'", (lesson["id"],)).fetchone()[0]
    print(f"told saved: {told[0]} answers and {told[1]} raised hands; there afterwards: {len(there)} and {raised}; back after {back:.1f} s")
    assert set(saved) <= set(there), "an answer that was told to be saved is lost"
    assert set(there) <= set(sent) and len(there) == len(set(there)), "only what somebody sent, each once"
    assert marks == events == len(there), "an answer is there with its mark and its event, or not at all"
    assert told[1] <= raised <= told[1] + len(students), "each student had at most one hand on its way"

    later = 0
    for id, (who, answer) in sent.items():  # the phones send again what they do not know to be saved, and here also what they know
        code, said = s.call("POST", f"/learning/quizzes/{quiz['id']}/answers", who=who, body=answer)
        assert code == 201 and said["already"] == (id in there) or code == 422 and id not in there, (code, said)
        later += code == 201 and not said["already"]
    with psycopg.connect(s.database.get_uri()) as c:
        assert c.execute("select count(*) from learning.answer where quiz_id = %s", (quiz["id"],)).fetchone()[0] == len(there) + later
    assert s.good("GET", f"/classroom/sessions/{lesson['id']}")["state"] == "running"
    assert s.good("POST", f"/classroom/sessions/{lesson['id']}/do", body={"what": "end"})["state"] == "ended"
