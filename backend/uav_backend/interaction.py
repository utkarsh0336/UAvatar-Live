"""The call while the person still speaks: UAV_INTERACTION, parts `listen`, `stop` and `pause` (docs/STRICT_INTERACTION.md). Without the switch, and for a page that did not answer, this file is not used.

  listen   the face answers each part of his sentence, on the guesses of the rolling ear (interim.py) and the rules for clauses (clauses.py)
  stop     words over the answer stop it at once; "mm-hmm", a noise and the avatar's own echo do not
  pause    how long he may be silent before he is answered (patience.py), and a small "hmm" that is ready in the page

A guess moves the face or stops the sound. It is never answered, never remembered, and never written into a log: there stand numbers only.
"""
from __future__ import annotations

import queue
import random
import re
import threading
import time

import numpy as np

from . import language
from .interim import AGAIN_S, REST, Guess, Here, RollingEar
from .patience import OPEN, Habit, wait

V = 2
RATE = 16000
LOOK_S = 0.2  # of voice over the answer before the first look: in less the ear hears no word
LOOK_AGAIN_S = 0.1  # and then whenever there is so much more
OVER_WINDOWS = 3  # so many silent windows of 32 ms: the sound over the answer is over, more words do not come
SOFT_S = 0.55  # the page has made him softer, and the ear of the server has heard no voice since: back to loud
LOUD_S = 0.8  # a sound that goes on so long without words of the caller: back to loud, and it is listened to further
HM_LEAST_S, HM_REST_S = 5.0, 30.0  # "hmm" only after a thought of some seconds, and not again so soon
HM_AFTER_S, HM_LONG_S = 0.75, 0.5  # ...so long after his last sound, and so long is it at most

# ---------- words over the answer, as language.words() writes them
_CALL = r"(?:(?:ok|okay|hey|please|oh|arre|are|haan|no|jarvis|nancy|sofia|sir|madam|actually|sorry) )*"
STOP_NOW = re.compile(rf"^{_CALL}(stop(?! ?cock)\w*|wait|hold|pause|enough|no|nope|listen|sorry|excuse me|one (?:moment|second|minute)|just a (?:moment|second|minute)|"
                      r"ruko|rukiye|rukiyega|ruk(?: (?:jao|jaiye|ja))?|thoda ruk\w*|ek (?:minute|minat|second|min)|suno|suniye|suniyega|bas|chup|nahi)\b")
ONLY_STOP = re.compile(rf"^{_CALL}(?:stop(?: (?:it|now|please|talking|there))?|wait(?: (?:a )?(?:moment|second|minute|please))?|hold on|pause|enough|one (?:moment|second|minute)|just a (?:moment|second|minute)|"
                       r"(?:thoda )?ruko(?: (?:zara|please|thoda))?|(?:thoda )?rukiye(?:ga)?|ruk (?:jao|jaiye)|ek (?:minute|minat|second|min)(?: (?:ruko|rukiye|please))?|suno|suniye|bas(?: karo| kijiye)?|chup)(?: please)?$")
# "I am listening": he goes on. Also with a second one ("yes, okay").
_SMALL = r"(?:m+|m+ ?h+[uo]?m+|h+m+|uh|huh|uh ?huh|m+ ?hu+h|mhm|ah+|oh+|aha|wow|yeah|yes|yep|ya|ok|okay|right|sure|i see|got it|alright|all right|cool|nice|great|true|exactly|interesting|good|perfect|indeed|really|haan|ji|accha|theek hai|theek|sahi hai|sahi|bilkul|hmm ?hmm)"
SMALL = re.compile(rf"^(?:{_SMALL} ?){{1,4}}$")
# What the small ear makes of a closed mouth: "M M", "Emma", "mama", "am I", "and". All of it can be said with the lips closed, so it is no reason to stop; who means it goes on, and then other letters come.
_NO_WORDS = re.compile(r"^(?:[mhaeiouy ]+|and|the|so|you|it|thank you|thanks|er+)$")

_ASKS = re.compile("^(?:how|why|what|when|where|who|which|kya|kyun|kab|kahan|kaise|kaun|kitna|kitne|kitni|que|cuanto|cuanta|cuantos|como|cuando|quien|cual|donde|\u05de\u05d4|\u05db\u05de\u05d4|\u05d0\u05d9\u05da|\u05de\u05ea\u05d9|\u05de\u05d9|\u05dc\u05de\u05d4|\u05d0\u05d9\u05e4\u05d4)$")
STEADY = 0.4  # one word, three looks in a row
_HUM = re.compile(r"^(?:[mnhaeiouy]+|\d+|.)$")  # one "word" that lips nearly closed can make ("Amen", "name"), and "10", which was written for a hum
WORD_S = 0.45  # of voice before a single word counts: "Got it" begins as "God"
_LAST_STOP = re.compile(r"^(?:\w+ ){1,2}(?:stop|ruko|rukiye)$")  # the name before it was heard wrong: "Jovis, stop"
WORDS_S = 0.3  # of voice before other words than "stop" count: in less a hum was written as "It's my"
CLEAR, CLEAR_ALL = 0.5, 0.7  # how sure the ear must be of the first word, and of all of them together
STOP_SURE, AFTER_OH = 0.12, 0.5  # "stop", "wait" sound like nothing else. But "oh wow" was once written as "oh wait", and "uh-huh" as "oh no"


def words_over(words, seconds: float, over: bool = False, saying: str = "", asks: bool = False, again: int = 0, tongue: str = "") -> str:
    """What a sound over the answer is, by the guess of the ear: "stop" (he wants to say something), "small" ("mm-hmm", "yes"), "echo" (the avatar's own words), "none", or "" (not clear yet).
    `words`: (text, how sure); `seconds`: of voice so far; `over`: the sound has ended; `saying`: what the avatar says around now; `asks`: he has just asked, so a "yes" is an answer; `again`: so many looks before this one began with the same word; `tongue`: the language of the talk."""
    text = " ".join(w for w, _ in words)
    said = language.words(text)
    line = " ".join(said)
    if not said or not words:
        return "none" if over or seconds > LOUD_S else ""
    sure = [p for _, p in words]
    of = meant(text, tongue)
    if "stop" in of and max(sure[:2]) >= STOP_SURE and not _said_by(said, saying):
        return "stop" if seconds >= LOOK_S or over else ""
    if (m := STOP_NOW.match(line)) and not _said_by(said, saying):
        at = min(len(line[:m.start(1)].split()), len(sure) - 1)  # which of them is the word to stop
        if max(sure[at:at + 2]) >= (AFTER_OH if at and said[0] in ("oh", "no") else STOP_SURE):
            return "stop" if seconds >= LOOK_S or over else ""
    if _LAST_STOP.match(line) and sure[-1] >= 2 * STOP_SURE and not _said_by(said, saying):
        return "stop"
    if SMALL.match(line) or "listening" in of:
        return "stop" if asks and over else "small"
    if _said_by(said, saying):
        return "echo" if len(said) >= 3 or over else ""
    if _NO_WORDS.match(line):
        return "none" if over or seconds > LOUD_S else ""
    if len(words) < 2:  # "Actually ...", "How ...": of one word the small ear is never sure, but it writes the same one at each look. A sound of closed lips is another word each time
        steady = again >= 2 and sure[0] >= STEADY or again and (sure[0] >= CLEAR_ALL or sure[0] >= STOP_SURE and _ASKS.match(line))
        return "stop" if steady and (seconds >= WORD_S or over) and not _HUM.match(line) else ""
    whole = sure if over else sure[:-1] if len(sure) > 2 else sure  # without the last word, which may be half of one
    if sum(whole) / len(whole) >= CLEAR_ALL and (sure[0] >= CLEAR or len(words) >= 4):
        return "stop" if seconds >= WORDS_S else ""
    return ""


def meant(text: str, tongue: str) -> frozenset:
    """What a Hebrew or Spanish line is for the course of the talk (clauses.talk). Empty for the others, whose words are here."""
    from .clauses import talk
    of = "he" if re.search(r"[\u05d0-\u05ea]", text) else "es" if "es" in (tongue, language.kind(text)[:2]) and language.kind(text)[:2] != "en" else ""
    return talk(text, of) if of else frozenset()


def _said_by(heard: list[str], saying: str) -> bool:
    """These words stand one after the other in what the avatar says now: his echo. The last one may be only half heard, and the first is often heard wrong ("He comes in a")."""
    his = language.words(saying)
    for own in (heard, heard[1:]) if len(heard) > 1 else (heard,):
        n = len(own)
        for i in range(len(his) - n + 1):
            if his[i:i + n - 1] == own[:-1] and (his[i + n - 1] == own[-1] or (n > 2 or len(own[-1]) > 2) and his[i + n - 1].startswith(own[-1])):
                return True
    pairs, own = set(zip(his, his[1:])), list(zip(heard, heard[1:]))
    return len(own) > 2 and sum(p in pairs for p in own) >= .65 * len(own)


def heard_of(said_at: list[tuple[float, str]], sent_s: float, played_s: float) -> tuple[str, int]:
    """What the person has heard of an answer after so many seconds of it -> (the words, how many whole sentences). The sentence that was cut is counted by its length, rather a word too few."""
    words, whole = [], 0
    for i, (begin, text) in enumerate(said_at):
        end = said_at[i + 1][0] if i + 1 < len(said_at) else sent_s
        if played_s >= end - .15 and end > begin:
            words.append(text)
            whole += 1
            continue
        if played_s > begin and end > begin:
            part = text.split()
            words.append(" ".join(part[:int(len(part) * (played_s - begin) / (end - begin))]))
        break
    return " ".join(w for w in words if w), whole


class Interaction:
    """One for each call, made when the page has answered what it can do. The call tells what happens; here is decided what is shown."""

    def __init__(self, conv, parts, sounds: dict | None = None, clock=time.perf_counter):
        self.conv, self.parts, self.clock = conv, frozenset(parts), clock
        self.listen, self.stop, self.pauses = ("listen" in self.parts), ("stop" in self.parts), ("pause" in self.parts)
        self.face = self.reacts = self.tones = None
        self.line = 0  # his line, from 1: what belongs together, also when he was silent in it for so long that an answer was already on its way
        self.open = False  # the face answers it now
        self.gone = True  # it was no line, or there was none yet
        self.part = 0  # which sound of the call it is now (Conversation.lines_begun)
        self.front, self.text = "", ""  # of this line: what was understood before this sound, and all of it so far
        self.soft = 0  # the answer that the page has made softer
        self.before = (None, 0)  # (which sound, its first word) of the last look at words over an answer, and how often it was the same
        self.habit, self.sounds, self.hm_at = Habit(), dict(sounds or {}), -1e9
        self.random = random.Random(conv.reactions_id)
        self.paused_at: int | None = None
        self.block: list[np.ndarray] = []
        if self.listen and conv.brain:
            if conv.reacts is None:
                from .reactions import Reactions
                conv.reacts = Reactions(conv.reactions_id)
            self.reacts, self.todo = conv.reacts, queue.SimpleQueue()
            threading.Thread(target=self._works, daemon=True, name="listening-face").start()
            self.face = self.reacts.listen(*(() if "languages" in conv.settings.interaction else (("en",),)))
            self._ask(lambda: self.face.dropped())  # reads its rules now and not with his first word
        if self.listen or self.pauses:
            from .prosody import Ear
            self.tones = Ear(RATE)
        self.rolling = RollingEar(None, self._sound, self.guessed, conv.log, instead=lambda: self._near(conv.local_stt)) if self.listen or self.stop else None
        self.use(conv.stt)

    def use(self, stt) -> None:
        """Which ear is asked while he speaks: the one that also hears the line in the end."""
        if self.rolling:
            self.rolling.use(stt.rolling() if hasattr(stt, "rolling") else self._near(stt))

    @staticmethod
    def _near(stt):
        return Here(stt) if hasattr(stt, "partial") or hasattr(stt, "a_line") else None

    @property
    def tongue(self) -> str:
        return self.conv.brain.tongue if self.conv.talks else "en"

    def close(self) -> None:
        if self.rolling:
            self.rolling.close()
        if self.reacts:
            self.todo.put(None)

    @property
    def quick(self) -> bool:
        """A sound over the answer is looked at from its first words on. Not without a rolling ear (an old worker at the GPU): then it is as before."""
        ear = self.rolling and self.rolling.ear
        return bool(self.stop and ear and ear.ready)

    # ---------- what the call tells
    def sound(self, pcm: np.ndarray) -> None:
        """Every packet of his, in the thread that receives it."""
        if self.tones:
            self.block.append(pcm)
            if sum(map(len, self.block)) >= 1600:
                self.tones.feed(np.concatenate(self.block))
                self.block = []
        if self.rolling and self.conv.utter_start_sample is not None:
            self.rolling.more()

    def starts(self, sample: int, turn) -> None:
        """A sound of his while nothing of an answer can be heard. `turn`: an answer to what he said just before, which is taken back now: so he only goes on."""
        at = self.conv.on_line(sample)
        goes_on = turn is not None and turn.utter is not None
        if goes_on and turn.line[1]:
            self.habit.cut((at - turn.line[1]) / RATE)
        self.begins(at, self.conv.lines_begun, goes_on)

    def begins(self, at: int, part: int, goes_on: bool = False) -> None:
        """He speaks and the avatar listens. `goes_on`: nobody heard the answer to his line, so it is the same line."""
        self.part, self.open = part, True
        if self.tones and not goes_on:
            self.tones.begins()
        if goes_on and self.line and not self.gone:
            self.front = self.text
            self._tell("goes_on", at)
            self._ask(lambda: self.face.goes_on(at))
            return
        self.line, self.gone, self.front, self.text = self.line + 1, False, "", ""
        self._tell("begins", at)
        self._ask(lambda: self.face.begins(self.line, self.conv.turn_seq + 1, at))

    def pause(self, sample: int) -> None:
        self.paused_at = sample
        if self.open:
            at = self.conv.on_line(sample)
            self._tell("pause", at)
            self._ask(lambda: self.face.pause(at))

    def goes_on(self, sample: int) -> None:
        if self.paused_at is not None:
            self.habit.paused((sample - self.paused_at) / RATE)
            self.paused_at = None
        if self.open:
            at = self.conv.on_line(sample)
            self._tell("goes_on", at)
            self._ask(lambda: self.face.goes_on(at))

    def ends(self, at: int, text: str) -> None:
        """His line is over and it is answered now. He may still go on before he has heard anything (`starts`), so the face is not told: the last ear has told it all words (Reactions.hears)."""
        if self.open:
            self.open, self.text = False, text
            self._tell("ends", at)

    def dropped(self) -> None:
        """It was no line of his: noise, an echo, or the microphone was switched off."""
        if self.open:
            self.open, self.gone, self.front, self.text = False, True, "", ""
            self._ask(lambda: self.face.dropped())
            self._tell("dropped", self.conv.line_samples)

    def _tell(self, state: str, at: int) -> None:
        self.conv.send({"type": "hearing", "session_id": self.conv.reactions_id, "line": self.line, "state": state, "at": int(at)})

    def _ask(self, what) -> None:
        """What the face does now: asked in a thread of its own, one after the other, so that his sound never waits for it."""
        if self.face:
            self.todo.put(what)

    def _works(self) -> None:
        while (what := self.todo.get()) is not None:
            self._does(what)

    def chooses(self) -> bool:
        """The last ear asks the same chooser, in the way to the answer. If it hangs, the face is given up and not the answer."""
        if not self.reacts or self.reacts.lock.acquire(timeout=.3):
            if self.reacts:
                self.reacts.lock.release()
            return True
        self.conv.log("the face no longer answers: its rules take too long")
        self.face = None
        return False

    def _does(self, what) -> None:
        """A fault in it never costs an answer."""
        if not self.face:
            return
        try:
            with self.reacts.lock:
                shown = what() or []
        except Exception as exc:  # noqa: BLE001
            self.conv.log(f"the face no longer answers while he speaks: {type(exc).__name__}: {str(exc)[:120]}")
            self.face = None
            return
        self.conv.show(shown)

    # ---------- the rolling ear
    def _sound(self):
        """(which sound, all of it so far) when a look is wanted now."""
        c = self.conv
        start, part, hold = c.utter_start_sample, c.lines_begun, c.barge_hold
        if start is None or (not self.stop if hold else not (self.open and self.face)):
            return None
        if hold:
            if c.samples_in - hold[1] < LOOK_S * RATE:
                return None
        elif self.rolling.here and (turn := c.turn) is not None and "ear_from" in turn.m and "ear_done" not in turn.m and not turn.cancel.is_set():
            return None  # the last ear of this computer is at work: it goes first
        self.rolling.again_s, self.rolling.rest = (LOOK_AGAIN_S, 0.0) if hold else (AGAIN_S, REST)
        if c.vad.silent_run > OVER_WINDOWS + 1 and self.rolling.at == part and self.rolling.heard >= c.vad.last_voiced_end - start + 1600:
            return None  # he is silent, and everything before that was heard
        sound = c.utterance(start, c.samples_in)
        return (part, sound) if c.utter_start_sample == start else None

    def guessed(self, guess: Guess) -> None:
        c = self.conv
        start, hold = c.utter_start_sample, c.barge_hold
        if guess.line != c.lines_begun or start is None:
            return  # this sound is over, the last ear has it
        if hold:
            if self.stop:
                self.over_answer(hold, guess, start)
        elif self.open and self.part == guess.line:
            self._guess(guess, start)

    def _guess(self, guess: Guess, start: int) -> None:
        if not guess.text:
            return
        front = self.front + " " if self.front else ""
        self.text = front + guess.text
        text, stable, at, tone = self.text, len(front) + guess.stable, self.conv.on_line(start + guess.to), self.tones and self.tones.tone()
        self._ask(lambda: self.face.heard(text, stable, at, tone))

    # ---------- words over the answer
    def over_answer(self, hold, guess: Guess, start: int) -> None:
        c, (turn, onset) = self.conv, hold
        heard_to = start + guess.to
        over = c.vad.silent_run >= OVER_WINDOWS and heard_to >= c.vad.last_voiced_end
        seconds = (min(heard_to, c.vad.last_voiced_end) - onset) / RATE
        first = (guess.line, (language.words(guess.text) or [""])[0])
        what = self.judged(turn, words_over(guess.words, seconds, over, self.saying(turn), self.asks(turn), again=self.before[1] if self.before[0] == first and first[1] else 0, tongue=self.tongue), guess.text)
        self.before = (first, self.before[1] + 1 if self.before[0] == first else 1)
        if what == "stop":
            self.interrupt(hold, guess, start, seconds)
        elif what in ("small", "echo", "none") and (over or seconds > LOUD_S):
            self.loud(turn)

    def judged(self, turn, what: str, text: str) -> str:
        """The welcome says that he is an AI: that much is always said, except to "stop". And "hello" over it is no reason to stop."""
        if what != "stop" or turn.fallback != "local_greeting":
            return what
        from .conversation import _GREETING_ONLY
        if _GREETING_ONLY.match(text):
            return "small"
        return what if STOP_NOW.match(" ".join(language.words(text))) or "stop" in meant(text, self.tongue) or self.heard(turn)[1] else ""

    def interrupt(self, hold, guess: Guess, start: int, seconds: float) -> None:
        c, (turn, onset) = self.conv, hold
        with c.lock:
            if c.barge_hold != hold or c.turn is not turn or turn.cancel.is_set():
                return
            c.barge_hold = None
            self.soft = 0
            turn.m["words_after_s"] = round(seconds, 2)
            c.log(f"turn {turn.turn_id} he has something to say: known after {seconds:.2f} s of his voice, {self.clock() - c.time_of_sample(onset):.2f} s after its first sound")
            self.begins(c.on_line(onset), guess.line)
            c.cancel_turn(notify=True, reason="barge_in")
        self._guess(guess, start)

    def over_ended(self, turn, text: str, sound: str, line: tuple) -> None:
        """A sound over the answer has ended before it was clear what it is, and the last ear has read it. `sound`: why it is no reason to stop, "" for words (Conversation._listen)."""
        c = self.conv
        if not sound and words_over([(w, 1.0) for w in text.split()], 1.0, True, self.saying(turn), self.asks(turn), tongue=self.tongue) in ("small", "echo", "none"):
            sound = "small"  # also "haan", "accha"
        if sound or self.judged(turn, "stop", text) == "small":
            turn.m["barge_ignored"] = turn.m.get("barge_ignored", 0) + 1
            c.barge_onset_t = None
            c.log(f"turn {turn.turn_id} goes on over a sound: {sound or 'greeting'}")
            self.loud(turn)
            return
        if not self.judged(turn, "stop", text):  # words over the first sentence of the welcome, which says that he is an AI
            turn.m["words_over_welcome"] = True
            self.loud(turn)
            c._answer_after(turn, line, 15)
            return
        with c.lock:
            self.soft = 0
            if c.turn is turn:
                self.begins(c.line_end, c.lines_begun)
                c.cancel_turn(notify=True, reason="barge_in")
            if c.utter_start_sample is not None:  # he goes on already: one question with what comes now
                c.carry_audio = (line[0], line[2])
                c.barge_hold = None
                self.front = self.text = text
                return
        c.start_turn(line[0], line[1], line[2], level_db=line[3])

    def cut(self, turn) -> None:
        """An answer was stopped. Only what was heard of it is remembered as said."""
        if turn.fallback or "playback_started" not in turn.m:
            return
        words, whole = self.heard(turn)
        turn.m["heard_s"] = round(max(0.0, min(self.played(turn), turn.sent_s)), 2)
        self.conv.remember(turn.user_text, words and words + " \u2026")
        if hasattr(self.conv.brain, "cut"):
            self.conv.brain.cut(whole)

    def cue(self, text: str) -> str | None:
        """Over the answer he said only "stop", "ruko": that is done, and now he is listened to."""
        return "caller_hold" if self.stop and (ONLY_STOP.match(" ".join(language.words(text))) or "only_stop" in meant(text, self.tongue)) else None

    def softened(self, msg: dict) -> None:
        """The page has heard something and made him softer by itself."""
        c, turn = self.conv, self.conv.turn
        if not self.stop or turn is None or msg.get("turn_id") != turn.turn_id:
            return
        self.soft = turn.turn_id

        def still() -> None:
            if not c.closed and self.soft == turn.turn_id and c.barge_hold is None:
                self.loud(turn)
        timer = threading.Timer(SOFT_S, still)
        timer.daemon = True
        timer.start()

    def loud(self, turn) -> None:
        if self.soft == turn.turn_id:
            self.soft = 0
            self.conv.send({"type": "loud", "turn_id": turn.turn_id})

    def played(self, turn) -> float:
        """So many seconds of this answer were heard until now."""
        return self.clock() - turn.m["playback_started"] - turn.m.get("client_wait_ms", 0) / 1000 if "playback_started" in turn.m else 0.0

    def heard(self, turn) -> tuple[str, int]:
        return heard_of(turn.said_at, turn.sent_s, self.played(turn))

    def saying(self, turn) -> str:
        """What he says around now: only that can be his echo. Before the page has said when it began: all of it."""
        if not turn.said_at:
            return self.conv.nancy_text
        if "playback_started" not in turn.m:
            return " ".join(text for _, text in turn.said_at)
        now, out = self.played(turn), []
        for i, (begin, text) in enumerate(turn.said_at):
            end = turn.said_at[i + 1][0] if i + 1 < len(turn.said_at) else turn.sent_s
            if begin - 1 < now < end + 2.5:
                out.append(text)
        return " ".join(out)

    def asks(self, turn) -> bool:
        """He has asked, and nothing comes after it: "yes" is then an answer."""
        return bool(turn.said_at) and turn.audio_done and turn.said_at[-1][1].rstrip().endswith("?") and self.played(turn) > turn.sent_s - .4

    # ---------- how long he may be silent
    def waits(self, text: str, usual: float) -> float:
        """`usual`: by his words alone (Brain.patience)."""
        if not self.pauses:
            return usual
        return wait(text, usual, rising=self.tones.tone().rising, habit=self.habit, asked=self.conv.nancy_text)

    def hm(self, turn, seconds: float) -> None:
        """He thinks, and there is room for a small "hmm": the page says it, if he is still silent then. Seldom, never after bad news, never when an answer comes soon."""
        c = self.conv
        if not (self.pauses and self.sounds and seconds >= OPEN and self.clock() - self.hm_at > HM_REST_S):
            return
        if turn.m.get("utter_s", 0) + turn.m.get("merged_s", 0) < HM_LEAST_S or turn.mood == "serious" or self.face and (self.face.grave or self.face.bad):
            return
        begin = max(HM_AFTER_S, self.clock() - turn.m["speech_end"] + .1)
        if begin + HM_LONG_S + .5 > seconds or self.random.random() < .4:
            return
        mine = sorted(k for k in self.sounds if k.startswith(c.brain.profile.id + "-"))
        if not mine:
            return  # another voice would be worse than none
        self.hm_at = self.clock()
        end = turn.line[1]  # his last sample
        c.send({"type": "hm", "line": self.line, "at": end + int(begin * RATE), "until": end + int((begin + .4) * RATE), "sound": self.random.choice(mine)})


_TIMES = ("line", "turn_id", "onset_ms", "attentive_ms", "last_sound_ms", "last_lips_ms", "out_ms", "over_ms", "soft_ms")


def numbers_of(msg: dict) -> dict:
    """What the page has measured about one line (UAV_INTERACTION_LOG=1): numbers and the names of the movements, never a text of the page."""
    from .reactions import REACTIONS

    def number(x):
        return round(x, 1) if isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 1e9 else None
    shown = msg.get("reactions") if isinstance(msg.get("reactions"), list) else []
    return {**{k: number(msg.get(k)) for k in _TIMES},
            "reactions": [{"reaction": r["reaction"], **{k: number(r.get(k)) for k in ("clause_id", "rev", "due_ms", "drawn_ms")}} for r in shown[:40] if isinstance(r, dict) and r.get("reaction") in REACTIONS]}


HM_SAYS = ("Hmm.", "Hm.")


def hm_sound(avatar: str, voice):
    """(name, WAV) of the small sounds of one avatar, made with his voice: shorter than HM_LONG_S and about half as loud as he speaks. A voice that only has recordings has none."""
    import io
    import wave

    from .voice_choice import trimmed
    for n, text in enumerate(HM_SAYS, 1):
        pcm = trimmed(np.asarray(voice.synthesize(text), dtype=np.float32))
        if not 2400 < len(pcm) < 24000:
            continue
        top = float(np.abs(pcm).max())
        body = io.BytesIO()
        with wave.open(body, "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", ""))
            w.writeframes((np.clip(pcm * min(1.0, .2 / max(top, 1e-4)), -1, 1) * 32767).astype("<i2").tobytes())
        yield f"{avatar}-{n}", body.getvalue()
