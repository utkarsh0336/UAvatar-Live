"""The power goes, or a program dies: service and worker are killed hard in the middle of the work. The run goes on, and nothing that was finished is made twice."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time

from ..contract import Avatar
from ..jobs.plan import LISTS
from ..service.overview import of_phase
from .helper import QUICK, Asked, Programs, job_list

KILL = getattr(signal, "SIGKILL", signal.SIGTERM)  # on Windows every signal ends a program at once


class Killed(Programs):
    def worker(self) -> int:
        """The process that has a job now, as its lease says."""
        end = time.monotonic() + 20
        while time.monotonic() < end:
            for lease in (self.data / "work/jobs").glob("*/lease"):
                try:
                    return json.loads(lease.read_text())["worker"]
                except (OSError, ValueError):  # just given back, or half written
                    continue
            time.sleep(0.005)
        raise AssertionError("no job is at work")

    def gone(self, process: int) -> bool:
        try:
            if os.name != "nt":
                os.kill(process, 0)
                return False
            return str(process) not in subprocess.run(["tasklist", "/fi", f"pid eq {process}", "/nh"], capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except ProcessLookupError:
            return True

    def test_at_three_moments_and_then_each_of_them_alone(self):
        self.env |= QUICK | {"TRAINER_PRACTICE_PACE": "0.12"}
        service, ask = self.started()
        id = ask.new()
        ask.send(id, "head_front")
        ask("check", id, json={})
        middle = 0

        def both_die(at) -> Asked:
            nonlocal middle
            ask.until(id, at)
            os.kill(self.worker(), KILL)
            service.kill()
            service.wait()
            middle += sum(not (lease.parent / "result.json").exists() for lease in (self.data / "work/jobs").glob("*/lease"))
            before = Avatar.model_validate_json((self.data / "avatars" / id / "avatar.json").read_bytes())
            new, ask_ = self.started()
            after = ask_.avatar(id)
            self.assertEqual(after.state, before.state)  # it goes on by itself
            for phase in LISTS:
                was = {r.id: r.file for r in of_phase(before, phase) if r.state == "done"}
                self.assertEqual({r.id: r.file for r in of_phase(after, phase) if r.id in was}, was)
            self.assertGreaterEqual(after.costs[-1].inr, before.costs[-1].inr)  # what it had cost is not forgotten
            return new, ask_

        service, ask = both_die(lambda a: a.state == "checking" and sum(r.state == "done" for r in a.pictures) >= 9)  # in the middle of the check
        self.assertEqual(ask.until(id).state, "first_yes")
        ask("approve", id, json={"which": "first", "voice": "calm"})
        ask.train(id, limit_inr=5000)
        service, ask = both_die(lambda a: a.percent >= 5)  # while the poses are made
        service, ask = both_die(lambda a: a.percent >= 35)  # in the middle of the clips

        ask.until(id, lambda a: a.percent >= 55)
        dead = self.worker()
        os.kill(dead, KILL)  # only the worker: the service starts a new one
        ask.until(id, lambda a: a.percent >= 65)
        alive = self.worker()
        self.assertNotEqual(alive, dead)
        service.kill()  # only the service: the worker ends by itself, nothing costs any more
        service.wait()
        end = time.monotonic() + 5
        while not self.gone(alive) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertTrue(self.gone(alive))
        service, ask = self.started()

        a = ask.until(id)
        self.assertEqual((a.state, a.costs[-1].end, len(a.costs)), ("second_yes", "done", 2))  # one run, not five
        self.assertEqual({r.state for phase in LISTS for r in of_phase(a, phase)}, {"done"})
        self.assertLess(a.costs[-1].inr, 5000)
        jobs = job_list(self.data)  # looks that nothing that was finished began again
        tries = sum(r.tries for phase in LISTS for r in of_phase(a, phase))
        self.assertLessEqual(abs(tries - sum(words.count("finished") for words in jobs.values())), 4)  # it can die between a result and its line
        self.assertEqual((len(jobs), sum(len(list(f.glob("result.json"))) for f in (self.data / "avatars" / id).rglob("try-*"))), (tries, tries))
        again = [job for job, words in jobs.items() if words.count("began") > 1]
        self.assertGreaterEqual(middle, 3)  # jobs were really broken off in the middle
        self.assertGreaterEqual(len(again), 3)  # and these were begun once more
        events = [json.loads(line)["say"] for line in (self.data / "avatars" / id / "events.jsonl").read_text("utf-8").splitlines()]
        self.assertEqual(events.count("The service was started again. The run goes on where it was."), 4)
        self.assertEqual([f for f in (self.data / "work/jobs").iterdir()], [])
        self.assertEqual(ask.judge(id)["state"], "ready")
