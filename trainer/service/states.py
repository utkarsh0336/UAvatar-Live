"""The states of an avatar and the allowed changes between them. Only this table knows them.

What is not in the table is refused with 409, and one sentence says what has to happen first.
"""
from __future__ import annotations

from ..contract import Avatar, Yes
from .problems import Refused

BEFORE = ("draft", "first_yes", "first_yes given", "stopped checking", "failed checking")
AFTER = ("second_yes", "ready", "stopped training", "failed training")
ALL = (*BEFORE, "checking", "training", *AFTER)

#   what happens         in which state: which state comes then
TABLE: dict[str, dict[str, str]] = {
    "photos":            dict.fromkeys(BEFORE, "draft"),  # also the look and my words about the voice: what was made before may not fit any more
    "check":             dict.fromkeys(("draft", "first_yes", "first_yes given", "second_yes", "ready", "stopped training", "failed training"), "checking"),  # later: for real after practice
    "first yes":         {"first_yes": "first_yes", "first_yes given": "first_yes"},
    "train":             dict.fromkeys(("first_yes given", "second_yes", "ready"), "training"),
    "second yes":        {"second_yes": "ready"},
    "good":              {"first_yes": "first_yes", "first_yes given": "first_yes", "second_yes": "second_yes"},
    "again":             {"first_yes": "checking", "first_yes given": "checking", "second_yes": "training", "ready": "training"},
    "mark":              {"first_yes": "first_yes", "first_yes given": "first_yes", "second_yes": "second_yes", "ready": "second_yes"},  # it is made with the next run
    "voice":             {"second_yes": "second_yes", "ready": "second_yes"},  # another one of his four
    "look at":           {here: here.split()[0] for here in ALL if here not in ("draft", "checking", "training")},  # single pictures and poses, also when not everything is there yet
    "stop":              {"checking": "stopped", "training": "stopped"},
    "go on":             {"stopped checking": "checking", "failed checking": "checking", "stopped training": "training", "failed training": "training"},
    "everything is made": {"checking": "first_yes", "training": "second_yes"},
    "limit":             {"checking": "stopped", "training": "stopped"},
    "failed":            {"checking": "failed", "training": "failed"},
    "export":            {here: here.split()[0] for here in (*BEFORE, *AFTER)},
}

# What has to happen first, and the button that leads there.
FIRST = {
    "draft": ("First add photos and start the check.", "check", "Start the check"),
    "checking": ("The missing pictures and the voices are being made. Wait until they are ready, or stop it.",),
    "first_yes": ("First look at the pictures, choose a voice and say yes.", "approve", "Look at the pictures"),
    "first_yes given": ("Your first yes is there. Now start the training.", "train", "Start the training"),
    "training": ("The training is running. Wait until it is finished, or stop it.",),
    "second_yes": ("First judge the six parts and say yes.", "approve", "Judge the parts"),
    "ready": ("This avatar is published. First mark a part that has to be made again.", "approve", "Look at the parts"),
    "stopped": ("It was stopped. First let it go on.", "go_on", "Go on"),
    "failed": ("It broke off. First let it go on.", "go_on", "Go on"),
}
# Where that would not help.
INSTEAD = {
    "photos": (("training", *AFTER), "This avatar is trained with the photos that it has. Create a new avatar for other photos."),
    "stop": (tuple(set(ALL) - {"checking", "training"}), "Nothing is running."),
    "go on": (tuple(here for here in ALL if not here.startswith(("stopped", "failed"))), "It was not stopped, so there is nothing to go on with."),
}


def where(a: Avatar) -> str:
    """The state, and what it depends on besides: what was stopped, and whether my first yes is there."""
    if a.state in ("stopped", "failed"):
        return f"{a.state} {a.before}"
    return "first_yes given" if a.state == "first_yes" and a.yes.first else a.state


def may(a: Avatar, what: str) -> str:
    """The state that comes then. Refuses what is not allowed now."""
    here = where(a)
    if here in TABLE[what]:
        return TABLE[what][here]
    states, say = INSTEAD.get(what, ((), ""))
    raise Refused(409, *((say,) if here in states else FIRST.get(here) or FIRST[a.state]))


def change(a: Avatar, what: str) -> None:
    """The only place where the state of an avatar changes."""
    to = may(a, what)
    if to in ("stopped", "failed"):
        a.before = a.state
    else:
        a.before = a.problem = None
    if to in ("draft", "checking") or (what, to) == ("mark", "first_yes"):  # other photos or pictures: I have to look at them again
        a.yes = Yes()
    elif to == "training" or what == "mark":
        a.yes.second = None
    a.state = to
