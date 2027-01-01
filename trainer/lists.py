"""The lists of the kit in trainer/data: poses, movements, expressions, rules, sample lesson, texts, checks, models, prices. They lead, the code follows.

They are checked at every start of the service. A wrong list stops it with one clear sentence. `python -m trainer.lists` only checks them.
"""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from fnmatch import filter as matching
from functools import cache
from pathlib import Path

from .settings import REPO, data

NAMES = ("aloud_examples", "checks", "choice_rules", "costs", "expressions", "languages", "models", "movements", "picture_texts", "poses", "sample_lesson", "spoken", "test_sentences", "voice")


class WrongList(ValueError):
    """A list cannot be used. The message says why, in one sentence."""


@cache
def load(name: str) -> dict:
    """One list. Do not change what you get: everybody gets the same one."""
    try:
        return json.loads((REPO / "trainer/data" / f"{name}.json").read_text("utf-8"))
    except (OSError, ValueError) as e:
        raise WrongList(f"The list trainer/data/{name}.json cannot be read: {e}.") from None


def check(lists: dict[str, dict] | None = None, practice: Path | None = None) -> None:
    """Stops at the first mistake. `practice`: the private folder with the sounds of the sample lesson."""
    try:
        for say in _mistakes(lists or {name: load(name) for name in NAMES}, practice or data() / "practice"):
            raise WrongList(say)
    except KeyError as e:
        raise WrongList(f"In a list of trainer/data something has no {e}.") from None


def _mistakes(lists: dict[str, dict], practice: Path) -> Iterator[str]:
    from . import contract, names  # only here: everything else in this file also works without the packages

    entries = {name: lists[name][key] for name, key in (("movements", "movements"), ("expressions", "expressions"), ("poses", "poses"),
                                                        ("picture_texts", "pictures"), ("voice", "voices"))}
    ids = {name: [e["id"] for e in some] for name, some in entries.items()}
    for name, many in (("movements", 80), ("expressions", 16), ("poses", 8), ("picture_texts", 27), ("voice", 4)):
        if len(ids[name]) != many or len(set(ids[name])) != many:
            yield f"{name}.json needs {many} entries with different names, but has {len(set(ids[name]))}."
    if set(ids["picture_texts"]) != set(names.PICTURES):
        yield f"picture_texts.json and trainer/names.py do not name the same pictures: {', '.join(set(ids['picture_texts']) ^ set(names.PICTURES))}."

    for piece, text in lists["picture_texts"]["clothes"].items():
        if "{colour}" not in text or " " in piece:
            yield f"picture_texts.json: the clothes “{piece}” need one word as their name and a place for the colour."

    # Movements: the right number in every group, and a way between all poses of the board view.
    moves, groups = entries["movements"], lists["movements"]["groups"]
    for m in moves:
        if m["group"] not in groups:
            yield f"movements.json: “{m['id']}” belongs to the group “{m['group']}”, which does not exist."
        if strange := {m["from"], m["to"]} - set(ids["poses"]):
            yield f"movements.json: “{m['id']}” uses the pose “{strange.pop()}”, which poses.json does not have."
        usual = groups[m["group"]]["frames"]  # one number, or several: he points longer than he underlines
        if m["frames"] not in (usual if isinstance(usual, list) else [usual]):
            yield f"movements.json: “{m['id']}” has {m['frames']} pictures, but its group has {' or '.join(map(str, usual)) if isinstance(usual, list) else usual}."
    for name, group in groups.items():
        if (many := sum(m["group"] == name for m in moves)) != group["clips"]:
            yield f"movements.json: the group “{name}” needs {group['clips']} movements, but has {many}."
    board = [p for p in ids["poses"] if p != "face"]  # the close-up is another view: a cut leads there, not a movement
    for start in board:
        reached, todo = {start}, [start]
        while todo:
            here = todo.pop()
            todo += (new := {m["to"] for m in moves if m["from"] == here} - reached)
            reached |= new
        if missing := [p for p in board if p not in reached]:
            yield f"movements.json: no movements lead from the pose “{start}” to “{missing[0]}”."
    if strange := set(lists["movements"]["first_test"]) - set(ids["movements"]):
        yield f"movements.json: the first test names “{strange.pop()}”, which does not exist."
    if strange := set(lists["movements"]["short"]) - set(ids["movements"]):
        yield f"movements.json: the short set names “{strange.pop()}”, which does not exist."

    # Rules: every movement and every expression that they name exists.
    known = ids["movements"] + ids["expressions"]
    rules = lists["choice_rules"]["rules"]
    for rule in rules:
        body = re.findall(r"[a-z]+\d?[\w{}]*_[\w{}*]+", rule.get("body", ""))
        for name in [*(w.replace("{height}", h) for w in body for h in "1234"), *rule.get("off", []), rule.get("expression", "smile")]:
            if not matching(known, name):
                yield f"choice_rules.json: the rule “{rule['event']}” names “{name}”, which does not exist."

    # The sample lesson: its form, its rules, and every sound.
    try:
        lesson = contract.Lesson.model_validate(lists["sample_lesson"])
    except contract.ValidationError as e:
        yield f"sample_lesson.json has a mistake at {contract.sentence(e)}"
    for step in lesson.steps:
        if step.event not in {r["event"] for r in rules}:
            yield f"sample_lesson.json: for “{step.event}” in {step.id} there is no rule in choice_rules.json."
        if step.expression and step.expression not in ids["expressions"]:
            yield f"sample_lesson.json: {step.id} names the expression “{step.expression}”, which does not exist."
    for sound in lesson.sounds():
        if not (practice / sound).is_file() or not (practice / sound).stat().st_size:
            yield (f"The sound {sound} of the sample lesson is missing in {practice}. "
                   "Put avatar-trainer-kit.zip into your Downloads folder and run the setup command of trainer/README.md again.")

    for c in lists["checks"]["checks"]:
        try:
            contract.Limit.model_validate(c["limit"])
        except contract.ValidationError as e:
            yield f"checks.json: the limit of “{c['what']}, {c['name']}” has a mistake at {contract.sentence(e)}"
    if strange := {p["id"] for p in lists["costs"]["places"]} ^ set(contract.words(contract.PlaceId)):
        yield f"costs.json and the contract do not name the same places: {', '.join(strange)}."


if __name__ == "__main__":
    try:
        check()
    except WrongList as e:
        sys.exit(str(e))
    print("The lists are right: 80 movements, 16 expressions, a way between all poses, every sound of the sample lesson.")
