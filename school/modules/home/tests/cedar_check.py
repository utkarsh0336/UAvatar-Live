"""Runs in a process of its own with a new, empty database (test_home.py starts it): the service builds Cedar Hill by itself when it starts, and every start page counts
the same. Prints what it found as JSON; the test compares it."""
from __future__ import annotations

import json
import sys

from fastapi.testclient import TestClient

from school import db, demo
from school.app import application


def main() -> int:
    db.migrate()
    demo.build()  # as `python -m school` does before it starts the service
    found: dict = {}
    with TestClient(application(), raise_server_exceptions=False) as client:  # `with` runs the start of the service, as uvicorn does
        for who in ("principal", "admin", "trustee", "teacher", "teacher4", "student1", "parent"):
            answer = client.get("/home/start", headers={"X-Stand-In": f"{who}@cedar"})
            found[who] = answer.json() if answer.status_code == 200 else {"status": answer.status_code, "text": answer.text}
        found["platform"] = client.get("/home/start", headers={"X-Stand-In": "platform@uavatar"}).json()
        from school.modules.learning import practice as quiz_data  # demo.py puts it in when the app starts, and no test does
        quiz_data.build()
        quizzes = client.get("/learning/quizzes", headers={"X-Stand-In": "teacher@cedar"}).json()
        found["ready"] = sum((q["class_name"], q["place"], q["state"]) == ("8A", "class", "ready") for q in quizzes)
        found["haifa_principal"] = client.get("/home/start", headers={"X-Stand-In": "principal@haifa"}).json()
    with db.pool().connection() as c:
        found["made"] = c.execute("select made from home.practice").fetchone()["made"]
        found["schools"] = c.execute("select count(*) as n from core.school").fetchone()["n"]
    with TestClient(application(), raise_server_exceptions=False):  # a second start builds nothing more
        pass
    with db.pool().connection() as c:
        found["schools_after_second_start"] = c.execute("select count(*) as n from core.school").fetchone()["n"]
    from school.modules.people.api import practising  # module 3's sign-in page lists Cedar Hill's people too
    found["sign_in"] = [p.stand_in for p in practising() if p.stand_in.endswith("@cedar")]
    db.close()
    print("CEDAR " + json.dumps(found, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
