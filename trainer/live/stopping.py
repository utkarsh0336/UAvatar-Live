"""Somebody makes a sound while he speaks: does it stop him? (L05 and L06 of docs/STRICT_INTERACTION.md, only with TRAINER_INTERACTION=stop.)

In the first fifth of a second a hummed "mm" and a "no" are the same sound (measured with ten voices: both low and with a pitch), so nobody can tell them apart in time. So the page does what a
person does: softer at once, silent as soon as it is a voice, and it keeps its place (frontend/src/teacher/player/hearing.ts). What it was decides the service, with the ear:
    his own words               the loudspeaker: he goes on, and the page does not hear itself again
    longer than REAL            somebody wants to speak. No ear is asked, everything that is left is dropped
    short, and a word           "wait", "ruko", "no": the same
    short, and only "mm-hmm"    he goes on at the same syllable. Nothing is dropped, nothing is said twice, and it is no turn
    no voice at all             a chair: back to the usual loudness
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass

from . import mixed, turns

REAL = 0.7  # seconds of voice: longer than "mm-hmm" and "haan haan"
ASK, SHORT = 6, 10  # pieces of silence (20 ms each) after which the ear is asked what the sound was, and after which it was really short
PATIENT = 20.0  # seconds after "wait": then he says once that he is still there
WHEN_YOU_WANT = "Tell me when we can go on."
CLICK, MOST = 0.24, 1.2  # seconds without a voice, and seconds of something that is neither voice nor silence: then he goes on
# "I am listening", in both languages and as an English ear writes them. Not "no", not "why", not "got it": these want something
FOLLOWS = set("""mm mhm hmm hm mmhmm uh huh uhhuh aha ah oh ok okay yes yeah yep yup right sure true ya good nice great fine cool wow
haan han hun hon ha hah hai ji accha acha theek thik sahi bilkul""".split())
WAITS = re.compile(r"\b(wait|stop|hold on|hang on|pause|not so fast|(?:one|a|just a) (?:moment|second|minute|sec))\b", re.I)
GOES_ON = re.compile(r"\b(skip|next|move on|go on|i know|i got it|never mind|forget it|enough)\b", re.I)

# "I have a question", "can I ask something": only announced, in the words of mixed.read (Hindi stays as it is, of a Spanish or Hebrew line some words may stay too)
_ONE = r"(?:(?:a|an|one|another|other|more|otra|otro|quick|small|little)\s+)+"
ANNOUNCES = re.compile(rf"""(?:\W*\b(?:wait|sorry|excuse\ me|but|and|so|hey|hi|um|uh|okay|ok|please|hold\ on|(?:one|a)\ (?:moment|second|minute)|ruko|rukiye|ek\ minute|suniye|suno|sir|teacher)\b)*\W*(?:
    (?:(?:i\ (?:still\ )?have|i've(?:\ got)?|i\ have\ got|i\ got|there\ is|there's)\ )?(?:just\ )?{_ONE}question
    |(?:can|could|may)\ i\ (?:just\ |please\ )?ask(?:\ you)?(?:\ (?:something|anything|{_ONE}(?:question|thing)))?
    |i\ (?:want|would\ like|wanted)\ to\ ask(?:\ you)?(?:\ (?:something|anything|{_ONE}(?:question|thing)))?
    |(?:(?:mera|mere\ paas|mujhe|ek|aur|bhi|chhota|chota)\ )*(?:sawaal|sawal|question)(?:\ (?:hai|tha|poochna\ hai|poochna\ tha))?
    |(?:(?:kya|main|mujhe|aapse|ek|aur)\ )*(?:kuch|sawaal|sawal|question|cheez|baat)\ (?:aur\ )?(?:pooch|puch|poochh|poochna|puchna)(?:\ (?:sakta|sakti|sakte|loon|lun|hai|tha|hoon|hun|hain))*
    )(?:\W+(?:please|sir|teacher))?\W*""", re.I | re.X)


@dataclass
class Maybe:
    """A sound in his sentence that nobody has judged yet."""

    at: int  # the sample at which it was noticed
    playing: bool = False  # the lesson was running
    asked: asyncio.Task | None = None


def only_follows(text: str) -> bool:
    """"Mm-hmm.", "haan haan", "okay", or no word at all: the student listens and wants nothing. "Right?" is a question."""
    w = mixed.language.plain(text).split()
    return not w or len(w) <= 3 and not text.rstrip().endswith("?") and all(x in FOLLOWS or x in mixed.FOLLOWS for x in w)


def his_own(text: str, line: str) -> bool:
    """One or two words, and he says both of them in this very sentence: his own voice out of the loudspeaker. Not "no" and not "wait", and "the scale?" asks."""
    w = mixed.language.plain(text).split()
    return 0 < len(w) <= 3 and not text.rstrip().endswith("?") and set(w) <= set(mixed.language.plain(line).split()) and not waits(text) and turns.kind(mixed.read(text)) != "no"


def announces(text: str) -> bool:
    """He wants to ask something and has not said what: then the teacher asks for it, and the lesson waits."""
    return bool(ANNOUNCES.fullmatch(mixed.meant(mixed.read(text)).strip()))


def waits(text: str) -> bool:
    """"Wait", "stop", "ruko", "one moment": he shall be quiet until the student wants to go on. "Skip this", "I know it" is something else: on with the next sentence."""
    meant = mixed.meant(mixed.read(text))
    return bool(WAITS.search(meant)) and not GOES_ON.search(meant) and not turns.question_in(meant) and len(turns.words(meant)) <= 5
