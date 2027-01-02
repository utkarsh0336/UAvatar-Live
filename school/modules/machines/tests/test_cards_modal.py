"""The provider "modal" of the places (cards_modal.py) with a small program in the place of module 1's: it starts, says what runs, and everything ends when it or this service ends. No card."""
from __future__ import annotations

import json
import sys
import time

import pytest

from school.modules.machines import cards_modal, places

PROGRAM = '''
import json, sys
cards, log = {}, open(sys.argv[1], "a")
def note(*w): log.write(" ".join(map(str, w)) + "\\n"); log.flush()
note("begins")
print("a line that is no answer", flush=True)
for line in sys.stdin:
    said = json.loads(line)
    note(line.strip())
    if said.get("start") == "no":
        print(json.dumps({"problem": "no limit was given for this month"}), flush=True); continue
    if said.get("start") == "dies":
        sys.exit(3)
    if "start" in said: cards[said["start"]] = {"state": "ready", "address": "127.0.0.1:5"}
    if "stop" in said: cards.pop(said["stop"], None)
    print(json.dumps({"cards": cards} if "running" in said else {"ok": True}), flush=True)
note("ends with", len(cards))
'''


@pytest.fixture
def modal(tmp_path, monkeypatch):
    (tmp_path / "cards.py").write_text(PROGRAM, "utf-8")
    monkeypatch.setenv("MACHINES_CARDS", json.dumps([sys.executable, str(tmp_path / "cards.py"), str(tmp_path / "log")]))
    monkeypatch.setenv("UAVATAR_TRAINER_DATA", str(tmp_path / "data"))
    (tmp_path / "data/rented/modal/classes").mkdir(parents=True)
    made = cards_modal.Modal()
    made.log = lambda: (tmp_path / "log").read_text("utf-8").splitlines() if (tmp_path / "log").is_file() else []
    made.trial = lambda **said: (tmp_path / "data/rented/modal/class-trial.json").write_text(json.dumps(said), "utf-8")
    made.left = lambda name, **said: (tmp_path / f"data/rented/modal/classes/{name}.json").write_text(json.dumps(said), "utf-8")
    yield made
    made._end()


def until(true, seconds: float = 15) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end
        time.sleep(0.02)


def test_only_after_a_good_trial_can_it_be_chosen(modal):
    assert not modal.can()
    for good in (None, False, "true"):
        modal.trial(good=good)
        assert not modal.can()
    modal.trial(good=True)
    assert modal.can()
    assert "modal" in places.PROVIDERS


def test_start_look_stop_and_the_input_ends_it(modal):
    assert modal.running() == {} and modal.log() == [], "nothing was started, so no program is needed to say so"
    modal.start("one", 3600, 60)
    assert modal.running() == {"one": places.Card("ready", "127.0.0.1:5")}
    modal.stop("one")
    assert modal.running() == {}
    assert json.loads(modal.log()[1]) == {"start": "one", "longest_s": 3600, "silent_s": 60}
    modal._end()
    until(lambda: modal.log()[-1] == "ends with 0")
    assert modal.log().count("begins") == 1


def test_a_refusal_and_a_program_that_dies_are_faults_and_the_next_round_begins_anew(modal):
    with pytest.raises(OSError, match="no limit was given"):
        modal.start("no", 3600, 60)
    with pytest.raises(OSError, match="has ended"):
        modal.start("dies", 3600, 60)
    modal.start("one", 3600, 60)
    assert list(modal.running()) == ["one"]
    assert modal.log().count("begins") == 2


def test_a_card_of_an_earlier_run_is_asked_for(modal):
    modal.left("haifa", confirmed=True)
    assert modal.running() == {} and modal.log() == []
    modal.left("bergen", confirmed=False)
    assert modal.running() == {} and modal.log() == ["begins", '{"running": true}'], "it may still run, so the program looks"
