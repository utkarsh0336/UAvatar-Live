"""What an avatar of a public call makes of the signs that the visitor's own browser sends: "nods", "looks away", "holds a phone" (frontend/src/seeing).

No picture comes here, ever: the browser looks at its own camera picture and sends a few words with a number each. Only after the visitor's yes, and only while SEES=1.
The signs are guesses about a moment. So they never become a fact, an order or a remark about a person:
- the language model gets them as one short, uncertain hint for its tone and its length, and `judges` drops a sentence in which it speaks of looks or feelings all the same,
- the avatar reacts as a polite person does: says a thing in other words when somebody seems puzzled, waits when nobody is there, takes a nod for a yes to its own question,
- it says at most one thing of this kind in a while, and it answers "can you see me?" honestly.
Everything here lives as long as the call, in memory. Nothing of it goes into a log, a count or a file.
"""
from __future__ import annotations

import re
import time
from collections.abc import Callable

# The words that may come, and nothing else. They are those of frontend/src/seeing/signs.ts. No feeling is among them.
NAMES = frozenset(("here", "gone", "several", "screen", "away", "down", "nod", "shake", "smile", "puzzled", "surprised", "phone", "drink", "hand", "wave", "near"))
STALE_S = 6.0  # the page says something at least every second or two; after this silence nothing is known any more
SURE = 0.5  # below it a sign does nothing
REMARK_GAP_S = 45.0  # one remark of this kind in so many seconds at most...
REMARKS = 4  # ...and so many in a call
GONE_S = 3.5  # nobody is there for so long: the sentence is finished, and then he waits. But not...
SPOKE_S = 12.0  # ...for somebody whose voice was heard so lately: he is there, and only his camera does not find him (a dark room, a covered lens). In a call an answer ended after its first sentence because of it
QUESTION_S = 15.0  # how long a yes or a nod belongs to the question before it

HELLO_BACK = "Hello to you too!"
REWORD_IT = "Shall I say that in other words?"
GO_ON = "Welcome back. Shall I say the last part again?"
BACK = "Welcome back."
HAND = "Yes, please?"
WAITING = "I will wait a moment. Just speak when you want to go on."
ALL_RIGHT = "All right. What would you like to know?"
YES_SEES = "In a simple way, yes. Your own browser turns the camera picture into a few hints, such as a nod or a look to the side."
NO_PICTURE = "The picture itself never reaches me, and the hints can be wrong."
NO_SEES = "No, I cannot see you. I only hear you, and your camera picture is shown only to you."
NOT_JUDGED = "I do not judge how somebody looks or feels, and nobody is recognised here."
ONLY_HINTS = "I only get a few hints, such as a nod or a raised hand."
NO_HINT = "Right now there is nothing special in my hints."
LINES = (HELLO_BACK, REWORD_IT, GO_ON, BACK, HAND, WAITING, ALL_RIGHT, YES_SEES, NO_PICTURE, NO_SEES, NOT_JUDGED, ONLY_HINTS, NO_HINT)

# What may be told to somebody who asks "what am I doing?": what the hands and the head do, nothing else.
TOLD = {"phone": "you hold a phone", "drink": "you have something to drink", "hand": "you have a hand up", "nod": "you nod", "shake": "you shake your head",
        "away": "you look to the side", "down": "you look down", "several": "you are not alone"}
# The same for the language model, in the words of a guess.
HINTS = {"puzzled": "may not have followed the last answer", "surprised": "may find this new", "smile": "may be smiling", "away": "may be looking somewhere else", "down": "may be reading or writing",
         "phone": "may be busy with a phone", "several": "may not be alone", "near": "may be leaning in to read", "nod": "may have nodded", "shake": "may have shaken the head"}

_YES = re.compile(r"^\W*(?:yes|yeah|yep|sure|please|ok(?:ay)?|go ahead|of course)\b(?:\W+\w+){0,3}\W*$", re.I)
_NO = re.compile(r"^\W*(?:no|nope|not now)\b(?:\W+\w+){0,3}\W*$", re.I)
_ME = r"(?:me|us|my (?:face|camera|video|picture))"
_CAN_SEE = re.compile(rf"\b(?:can|do|could|are) you (?:\w+ )?(?:see(?:ing)?|watch(?:ing)?|look(?:ing)? at|view(?:ing)?) {_ME}\b|\bam i (?:visible|on camera)\b|\bis my (?:camera|video) (?:on|working|visible)\b"
                      r"|\bare you (?:watching|recording|filming)\b|\bdo you have (?:eyes|a camera)\b", re.I)
_DOING = re.compile(r"\bwhat (?:am i|are we) (?:doing|holding)\b|\bwhat do you see\b|\bwhat can you see\b|\bwhat do i have in my hands?\b", re.I)
_JUDGE = re.compile(r"\b(?:how|what) (?:do|does|did) (?:i|we|my \w+) look\b|\bdo i (?:look|seem|appear)\b|\bam i (?:sad|happy|tired|angry|bored|nervous|stressed|smiling|pretty|beautiful|handsome|ugly|old|young|fat|sick|ill)\b"
                    r"|\b(?:guess|tell me|how old|what is) (?:is )?(?:my age|am i)\b(?! (?:doing|holding))|\bhow (?:am i|do i) (?:feel|feeling)\b|\bwhat (?:is|'s) my (?:mood|age|gender)\b"
                    r"|\b(?:am i|do i look like) (?:a )?(?:man|woman|boy|girl|male|female)\b|\bdo you (?:recogni[sz]e|know) (?:me|my face|who i am)\b|\bwhat am i wearing\b", re.I)
_FEELS = r"(?:sad|upset|unhappy|happy|glad|tired|sleepy|angry|annoyed|nervous|anxious|bored|stressed|worried|confused|puzzled|surprised|frustrated|excited|distracted|lonely|ill|sick|unwell)"
_JUDGES = re.compile(rf"\byou(?:'re|’re| are)? (?:\w+ )?(?:look|looks|looking|seem|appear|sound) (?!(?:at|for|up|into|forward|after|to (?:buy|order|use|find|learn|know|get))\b)|\bi (?:can |could )?(?:see|notice|noticed|saw) (?:that )?you(?:r|'re|’re|\b)"
                     rf"|\byour (?:\w+ )?(?:face|smile|eyes|eye|hair|skin|age|expression|looks?|mood|feelings?|glasses|beard|clothes|shirt|dress|outfit|posture|gender)\b|\byou(?:'re|’re| are) (?:\w+ )?{_FEELS}\b|\b(?:put|lay) (?:down |away )?your phone\b|\bon camera\b|\bwebcam\b", re.I)
# A sentence with one of these is never left out of an answer that gets shorter.
_KEPT = re.compile(r"\bplease\b|\bmust\b|\bonly\b|\bnot?\b|\bnever\b|\binstructions?\b|\bmedical\b|\bdoctor\b|\bstaff\b|\bpatients?\b|\bteam\b|\bsterile\b|\bwarn\w*|\bcare\b|[+(]?\d{3,}", re.I)


def judges(sentence: str) -> bool:
    """Does it say something about how the caller looks or feels, or that he is watched?"""
    return bool(_JUDGES.search(sentence))


def shorter(sentences: tuple[str, ...]) -> tuple[str, ...]:
    """The first two sentences of a prepared answer, and of the others those that nobody may leave out: a warning, a number, who to ask."""
    return tuple(s for i, s in enumerate(sentences) if i < 2 or _KEPT.search(s))


class Sight:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.on = False  # the visitor said yes, and his camera is on
        self.signs: dict[str, tuple[float, float]] = {}  # how sure, since when
        self.heard = -1e9  # when the page said something last
        self.question: tuple[str, float] | None = None  # what was asked last here, and when
        self.remarks: list[float] = []
        self.left: float | None = None  # since when nobody is there
        self.found = False  # somebody was seen in this call: who was never seen cannot have gone
        self.cut = False  # an answer was broken off because nobody was there any more
        self.after = ""  # what is said when the sentence under way is over
        self.done: dict[str, float] = {}  # when each kind of reaction was there last

    # ---------- what the page says
    def take(self, msg: dict) -> bool:
        """One message of the page: {"on": bool, "signs": [[name, how sure, for how many seconds], ...]}. Everything that is not expected is left out. True: it was one."""
        now, on = self.clock(), msg.get("on")
        if on is False:
            self.__init__(self.clock)
            return True
        signs = msg.get("signs")
        if on is not True or not isinstance(signs, list):
            return False
        self.on, self.heard, self.signs = True, now, {}
        for one in signs[:len(NAMES)]:
            if not (isinstance(one, list) and len(one) == 3 and one[0] in NAMES and all(isinstance(n, (int, float)) and not isinstance(n, bool) and n == n for n in one[1:])):
                continue
            self.signs[one[0]] = (max(0.0, min(0.9, float(one[1]))), now - max(0.0, min(3600.0, float(one[2]))))
        return True

    @property
    def sees(self) -> bool:
        return self.on and self.clock() - self.heard < STALE_S

    def has(self, name: str, seconds: float = 0.0, sure: float = SURE) -> bool:
        """This sign holds now, for at least so many seconds."""
        found = self.signs.get(name) if self.sees else None
        return bool(found and found[0] >= sure and self.clock() - found[1] >= seconds)

    # ---------- for an answer
    def hint(self) -> str:
        """For the language model, one line behind its rules. "" when there is nothing to say."""
        found = [HINTS[n] for n in HINTS if self.has(n)][:2]
        if not found:
            return ""
        short = " Answer in one short sentence." if self.has("away", 4) or self.has("phone", 4) else ""
        return (f" A rough guess of the caller's own browser, often wrong: the caller {' and '.join(found)}. Let it change only your tone and your length. Never mention it, never speak of looks, feelings, age, "
                f"gender, health or origin, and never say that you see the caller.{short}")

    def busy(self) -> bool:
        """He has looked away for long, or is busy with a phone: an answer may be shorter."""
        return self.has("away", 8) or self.has("phone", 6)

    def meant(self, text: str) -> str | tuple[str, ...]:
        """What the caller's line means after a question that was asked here: other words for the brain, or the sentences to say. Otherwise the line itself."""
        asked, self.question = self.question, None
        if asked and self.clock() - asked[1] < QUESTION_S:
            if _YES.match(text):
                return "Can you say that in other words?" if asked[0] == "reword" else "Can you repeat that, please?"
            if _NO.match(text):
                return (ALL_RIGHT,)
        return text

    def answer(self, text: str) -> tuple[str, ...] | None:
        """"Can you see me?", "What am I doing?", "Do I look tired?": answered here, always in the same true words. None: he asked something else."""
        if _JUDGE.search(text):
            return (NOT_JUDGED, ONLY_HINTS if self.sees else NO_SEES)
        if _CAN_SEE.search(text):
            return (YES_SEES, NO_PICTURE) if self.sees else (NO_SEES,)
        if _DOING.search(text):
            if not self.sees:
                return (NO_SEES,)
            found = [TOLD[n] for n in TOLD if self.has(n)][:2]
            return (f"I only get rough hints. It seems that {' and '.join(found)}, but that may be wrong.",) if found else (ONLY_HINTS, NO_HINT)
        return None

    # ---------- what the avatar does by itself
    def _may(self, kind: str, gap: float) -> bool:
        return self.clock() - self.done.get(kind, -1e9) >= gap

    def _remark(self, kind: str, line: str, asks: str = "") -> tuple[str, str] | None:
        """One sentence of its own accord, unless there was one a short while ago."""
        now = self.clock()
        if len(self.remarks) >= REMARKS or (self.remarks and now - self.remarks[-1] < REMARK_GAP_S):
            return None
        self.remarks.append(now)
        self.done[kind] = now
        self.question = (asks, now) if asks else None
        return "say", line

    def next(self, *, speaking: bool, quiet_s: float, asks: bool, can_reword: Callable[[], bool], caller_speaks: bool, spoke_s: float = 1e9) -> tuple[str, str] | None:
        """What to do now: ("finish", "") the sentence under way and then wait; ("say", line); ("word", "Yes."): the caller's nod answers a question.
        `quiet_s`: since when nobody speaks. `asks`: the avatar's last sentence was a question that a yes or a no answers. `spoke_s`: since when
        the caller's voice was not heard. Called with each message of the page."""
        if not self.sees or caller_speaks:
            return None
        now = self.clock()
        self.found = self.found or self.has("here", 1.0)
        if self.has("gone"):
            if not self.found or spoke_s < max(SPOKE_S, now - self.signs["gone"][1]):  # he spoke lately, or while the camera said that nobody is there: then the camera is wrong
                return None
            if self.left is None:
                self.left = self.signs["gone"][1]
            if speaking and not self.cut and self.has("gone", GONE_S):
                self.cut, self.after = True, ""
                return "finish", ""
            return None
        if self.left is not None and not speaking and self.has("here", 0.6):
            away, cut, self.left, self.cut = now - self.left, self.cut, None, False
            if cut:
                return self._remark("back", GO_ON, "again") or self._remark("back", BACK)
            return self._remark("back", BACK) if away >= 8 else None
        if speaking:
            if self.has("hand", 0.8) and not self.has("wave") and self._may("hand", 12):
                self.done["hand"], self.after = now, HAND
                return "finish", ""
            if self.has("phone", 5) and (self.has("down", 3) or self.has("away", 3)) and "phone" not in self.done:
                self.done["phone"], self.after = now, WAITING
                return "finish", ""
            return None
        if self.after:
            line, self.after = self.after, ""
            if line == HAND or not self.remarks or now - self.remarks[-1] >= REMARK_GAP_S:
                return "say", line
            return None
        if quiet_s < 0.3:
            return None
        question = self.question and now - self.question[1] < QUESTION_S or asks and quiet_s < QUESTION_S
        for sign, word in (("nod", "Yes."), ("shake", "No.")):
            if question and self.has(sign, sure=0.6) and self.signs[sign][1] > now - quiet_s and self._may("word", 3):
                self.done["word"] = now
                return "word", word
        if self.has("wave") and "wave" not in self.done and quiet_s > 1:
            self.done["wave"] = now
            return "say", HELLO_BACK
        # the browser does not say "puzzled" at the moment (a frown is seen too seldom: docs/school/modules/M10.md); a shaken head after an answer says the same and is seen well
        sign = next((s for s in ("puzzled", "shake") if self.has(s, 0.0 if s == "shake" else 0.8)), "")
        if sign and 0.8 <= quiet_s <= 12 and self.signs[sign][1] > now - quiet_s - 4 and can_reword():
            return self._remark(sign, REWORD_IT, "reword")
        return None
