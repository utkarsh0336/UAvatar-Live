"""Every sentence that an avatar can say without the language model, in the order of use, for a voice that is too slow to be made in the call on a small PC.

    python -m benchmark.voices.ready list              VOICES_READY/list.json, from the profiles and the approved cards (KNOWLEDGE_DIR)
    python -m benchmark.voices.ready missing           what is not there yet, and what was left out
    <python of VoxCPM2> -m benchmark.voices.ready_make 18:12      makes them, until that time (ready_make.py)

`key` is the text as voices.Voiced gets it in the call (`clean_for_speech(spoken(...))`), `say` is how VoxCPM2 has to read it, `text` is the caption.
Not in the list: what holds the name of the caller, and "Do you mean the A or the B?", which is put together in the call.
All of it is private: the list, the index and the sound stay in the folder VOICES_READY, outside of the repository.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

from .lines import AVATARS, FEELING, said  # noqa: F401 - lines.py also makes the backend known to Python

BLOCK = 10  # so many sentences of one avatar, then the same of the other
RARE = ("shelf_life", "packing", "storage", "certificate", "intended_use", "feature", "codes")
KIND = FEELING | {"warm": "friendly, warm and smiling", "care": "serious, calm and caring", "plain": "calm and friendly"}


def folder() -> Path:
    return Path(os.environ["VOICES_READY"])


def key_of(text: str) -> str:
    from uav_backend.brain import spoken
    from uav_backend.speech import clean_for_speech
    return clean_for_speech(spoken(text))


def say_of(key: str) -> str:
    """Kokoro needs "veenus" and "Ackew", VoxCPM2 does not; it says "UBASIS" now and then where a U stands before a word in capitals; and an inch is a word."""
    return re.sub(r"(\d)\s?(?:''|\")", r"\1 inch", said(key).replace("veenus", "venous").replace("Ackew-", "Accu-").replace("UBOSS", "U-Boss"))


def talk(brain) -> list[tuple[str, str]]:
    """(sentence, how): what needs no card. The welcome, the goodbye, small talk, the fixed answers, regret and complaint."""
    from uav_backend import brain as b, conversation, safety
    p, names = brain.profile, list(dict.fromkeys((brain.profile.company, *(x.company_title() or brain.profile.company for x in brain.packs))))
    calls = {n: next(iter(brain._contact_for(x.by.get("company", {}).get("contact", []), "phone")), None) for n, x in ((x.company_title() or p.company, x) for x in brain.packs)}
    small = [(w, {"bye": "goodbye", "trouble": "regret", "sad": "regret", "missed": "regret", "sorry": "warm"}.get(why, "plain" if why in ("hold", "hear", "here", "stop", "no", "okay", "language") else "warm"))
             for ways in (0, 1, 2) for why, all_ways in b.WAYS.items() for w in all_ways[ways:ways + 1]]
    rows = [(p.welcome(), "warm"), (p.goodbye, "goodbye"), *((x, "plain") for x in brain.leads), (p.identity, "plain"), (p.identity.replace("I am an ", f"I am {p.name}, an ", 1), "plain"), *small,
            ("What would you like to know?", "question"), ("How can I help you?", "question"), *((f"Good {x}!", "warm") for x in ("morning", "afternoon", "evening")), *((x, "warm") for x in (*b.ONCE_MORE, *b.SAID_BEFORE)),
            ("I do not have a confirmed answer to that.", "regret"), *((f"The {n} team can tell you: {c.say}", "code") for n, c in calls.items() if c), *((f"The {n} team can tell you.", "plain") for n in names),
            *((v.format(company=n), "plain") for n in names for v in b.FIXED.values()), (brain.without_model(), "plain"),
            *((x, "regret") for x in b.REGRET), *((f"Please tell the {n} team directly: {c.say}", "code") for n, c in calls.items() if c), *((x.format(company=n), "regret") for n in names for x in b.TELL_THEM),
            *((v.format(company=n), "plain") for n in names for ways in b.AGAIN_FIXED.values() for v in ways),
            (safety.CARE, "care"), (safety.URGENT, "care"), (safety.NOT_THIS, "plain"), (safety.NO_ADVICE, "plain"), (conversation.FALLBACK_REPLY, "regret"),
            *((x, "plain") for x in ("You have not told me your name yet.", "All right. What else can I tell you?", "Each one has its own use, so I do not call one of them better.", "That depends on the product.", "Which one do you mean?",
                                     "Which product do you mean?", "They are on your screen.", "I have more than one code for that.", "Shall I name the first ones on your screen?", "The others are on your screen.")),
            *((x, "plain") for x in brain.fixed_lines())]
    return rows


def cards(brain) -> list[tuple[str, str]]:
    """The companies and how to reach them; then of each product what it is, whether it is sterile, its sizes; then the rest, single codes last."""
    from uav_backend.brain import Brain, Memory
    from uav_backend.knowledge import Pack
    how = lambda c: "code" if c.field in ("codes", "contact") else "number" if re.search(r"\d", c.say) else "names"  # noqa: E731
    firm = [c for f in ("company", "contact") for p in brain.packs for c in p.by.get("company", {}).get(f, [])]
    ask, rows, known = Brain(brain.profile, brain.packs, pick=lambda x: x[0], varied=False), [], {c.say: c for p in brain.packs for c in p.cards}

    def asked(question: str) -> None:
        ask.memory = Memory()
        found = ask.decide(question)
        if found.lane == "card":
            rows.extend((s, how(known[s]) if s in known else "number") for s in found.sentences)
    for p in brain.packs:
        for what in ("what is", "what is the phone number of", "what is the email of", "what is the website of", "where is", "who is the managing director of"):
            asked(f"{what} {p.company_title()}")
    rows += [(c.say, how(c)) for c in firm]
    for p in brain.packs:
        for product in p.by:
            for what in ("what is the", "is it sterile, the", "which sizes of the") if product != "company" else ():
                asked(f"{what} {Pack.title(product)}")
    rows += [(c.say, how(c)) for f in ("sterile", "sizes", *RARE) for p in brain.packs for c in p.cards if c.field == f]
    return rows + [(c.say, how(c)) for p in brain.packs for c in p.cards]


def names_in(text: str, brands: set[str]) -> list[str]:
    from .hear import plain
    t = f" {plain(text)} "
    return [b for b in ("spm", "uboss", *sorted(brands)) if f" {b} " in t]


def plan(profiles: dict, packs: list) -> list[dict]:
    """All sentences of all avatars, none twice, the avatars in turns."""
    from uav_backend.brain import Brain
    each = {}
    for avatar in AVATARS:
        brain, rows = Brain(profiles[avatar], packs), {}
        brands = {b for p in packs for b in p.brands.values()}
        for part, found in (("talk", talk(brain)), ("card", cards(brain))):
            for text, how in found:
                key = key_of(text)
                rows.setdefault(key, {"avatar": avatar, "part": part, "key": key, "text": text, "say": say_of(key), "how": KIND[how], "names": names_in(text, brands),
                                      "file": hashlib.sha256(key.encode()).hexdigest()[:16] + ".flac"})
        each[avatar] = list(rows.values())
    out = []
    for at in range(0, max(map(len, each.values())), BLOCK):
        for rows in each.values():
            out += rows[at:at + BLOCK]
    return out


def index(avatar: str) -> dict:
    file = folder() / avatar / "index.json"
    return json.loads(file.read_text("utf-8")) if file.is_file() else {}


def main(what: str) -> int:
    file = folder() / "list.json"
    if what == "list":
        from uav_backend import profiles
        from uav_backend.knowledge import Pack
        packs = [Pack.load(n, Path(os.environ["KNOWLEDGE_DIR"])) for n in ("spm", "uboss")]
        rows = plan(profiles.load(), packs)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(rows, indent=0, ensure_ascii=False), "utf-8")
    rows = json.loads(file.read_text("utf-8"))
    for avatar in AVATARS:
        own, done = [r for r in rows if r["avatar"] == avatar], index(avatar)
        good = [r for r in own if done.get(r["key"], {}).get("state") == "good"]
        print(f"{AVATARS[avatar]}: {len(good)} of {len(own)} ({sum(r['part'] == 'talk' for r in good)} of {sum(r['part'] == 'talk' for r in own)} without a card), "
              f"{sum(v['state'] == 'left out' for v in done.values())} left out, {sum(v['seconds'] for v in done.values() if v['state'] == 'good') / 60:.1f} minutes")
        if what == "missing":
            for r in own:
                if (state := done.get(r["key"], {}).get("state", "missing")) != "good":
                    print(f"  {state}: {r['text']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
