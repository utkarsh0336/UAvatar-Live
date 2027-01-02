"""The rolling ear: what was understood of a line that still goes on (docs/STRICT_INTERACTION.md, "The way of a word"). Only with UAV_INTERACTION.

A guess moves the face, and while the avatar speaks it says whether somebody really wants to say something. It is never answered, never remembered, never written into a log and never sent to
anybody else. The last ear hears the whole line as before, and it always goes first.

  Rolling     one line: the window that is listened to, which words are sure, and what is cut off in front, so that a look never costs more than some seconds of sound
  RollingEar  one call: a thread of its own that asks about the newest sound only
  Here, There what it asks: the ear of this computer, or the worker at the GPU (remote_speech.py) over a connection of its own
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass

import numpy as np

RATE = 16000
WINDOW_S = 7.0  # a longer window is cut in front...
KEEP_S = 2.5  # ...so that so much is left, at the end of a sure word
MOST_S = 10.0  # and if nothing is sure, it is cut here all the same
AGAIN_S = 0.2  # so much new sound before the next look
REST = 0.5  # a slow computer rests half as long as it has worked, so that the ear never takes a whole processor
LATE = 3  # so often in a row the ear at the GPU may not answer at all. One late answer, at the start of the video, once took it away for a whole call: interruptions then needed 2 s instead of 0.7
SLOW_S = 1.2  # an ear that needs so long for a look is no help: the face would answer what was said long ago
SURE, SURE_AFTER_S = 0.9, 0.2  # a word of which the ear is so sure, and after which so much was heard, does not wait for the next look


@dataclass(frozen=True)
class Guess:
    line: int  # the person's line, from 1
    rev: int  # the number of the guess, rising within the line
    text: str  # the whole line so far
    stable: int  # characters at its beginning that are sure
    to: int  # samples of the line that were heard for it
    words: tuple = ()  # (text, how sure) of the newest words, for the question whether somebody interrupts


def same(a: str, b: str) -> bool:
    bare = lambda s: re.sub(r"[^\w']", "", s.lower())  # noqa: E731
    return bare(a) == bare(b)


class Rolling:
    """`look(sound)` with the whole line so far -> (text, how many characters are sure, the words of the window). The ear is asked about the window only."""

    def __init__(self, partial):
        self.partial = partial
        self.front: list[str] = []  # the words that were cut off: never listened to again
        self.cut = 0  # the sample where the window begins
        self.words: list[tuple[str, float, float]] = []  # of the last look: word, second of the line where it ends, how sure
        self.sure = 0  # so many of them

    def look(self, sound: np.ndarray) -> tuple[str, int, list]:
        heard = len(sound) / RATE
        if heard - self.cut / RATE > MOST_S:  # nothing was sure for so long (many voices, a radio)
            self._cut_at(heard - KEEP_S, all_of_them=True)
        begin = self.cut / RATE
        words = [(w[0], begin + w[1], w[2]) for w in self.partial(sound[self.cut:])]
        sure = 0
        for i, (word, end, p) in enumerate(words):
            again = i < len(self.words) and same(word, self.words[i][0])  # twice in a row the same, and it is not the one that is just being said
            if not (again and (i + 1 < len(words) or heard - end >= SURE_AFTER_S) or p >= SURE and heard - end >= SURE_AFTER_S):
                break
            sure = i + 1
        self.words, self.sure = words, sure
        said = " ".join([*self.front, *(w[0] for w in words)])
        stable = len(" ".join([*self.front, *(w[0] for w in words[:sure])]))
        if heard - self.cut / RATE > WINDOW_S:
            self._cut_at(heard - KEEP_S)
        return said, stable, words

    def _cut_at(self, second: float, all_of_them: bool = False) -> None:
        """The window begins behind the last sure word that ended before this second. A sentence is not torn if it has an end there."""
        ends = [i + 1 for i, w in enumerate(self.words[: None if all_of_them else self.sure]) if w[1] <= second]
        if not ends:
            if all_of_them:
                self.cut, self.words, self.sure = int(second * RATE), [], 0
            return
        stops = [n for n in ends if self.words[n - 1][0][-1:] in ".?!" and self.words[n - 1][1] > self.cut / RATE + 1]
        n = (stops or ends)[-1]
        self.front += [w[0] for w in self.words[:n]]
        self.cut = int(self.words[n - 1][1] * RATE)
        self.words, self.sure = self.words[n:], max(0, self.sure - n)


def one_line(stt):
    """What an ear is asked with during one line. An ear of two languages stays with one of them in it (speech.TwoEars)."""
    return stt.a_line() if hasattr(stt, "a_line") else stt.partial


class OldWorker(RuntimeError):
    """The worker at the GPU knows nothing of guesses: everything is as before."""


class Here:
    """The ear of this computer."""
    ready = True

    def __init__(self, stt):
        self.stt = stt
        self.line, self.rolling = None, None

    def look(self, line: int, rev: int, sound: np.ndarray):
        if line != self.line:
            self.line, self.rolling = line, Rolling(one_line(self.stt))
        said, stable, words = self.rolling.look(sound)
        return said, stable, [(w[0], w[2]) for w in words], len(sound)

    def close(self) -> None:
        pass


class RollingEar:
    """One for each call. `sound()` gives (line, the samples of it so far), or None when nobody speaks or a look is not wanted now; `told(guess)` gets each guess, in this thread.
    There is no queue: whoever asks late hears the newest sound, and what came meanwhile is not looked at one by one."""

    lately: dict[bool, list[float]] = {}  # for the ear of this computer (True) and the one at the GPU

    def __init__(self, ear, sound, told, log=print, again_s: float = AGAIN_S, clock=time.perf_counter, instead=None):
        self.ear, self.sound, self.told, self.log, self.again_s, self.clock = ear, sound, told, log, again_s, clock
        self.instead = instead or (lambda: None)  # which ear takes over when the one at the GPU has gone
        self.news = threading.Event()
        self.over = False
        self.at, self.rev, self.heard = None, 0, 0  # the present line, its guesses, and how much of it was heard for the last one
        self.took: list[float] = list(self.lately.get(self.here, ()))  # seconds of the last looks; a new call knows from the one before how fast this ear is
        self.slow, self.rest, self.late = 0, REST, 0
        self.thread = threading.Thread(target=self._run, daemon=True, name="rolling-ear")
        self.thread.start()

    @property
    def here(self) -> bool:
        """It is the ear of this computer, which has to hear the line in the end too."""
        return isinstance(self.ear, Here)

    def use(self, ear) -> None:
        """Another ear from the next look on: the one at the GPU when the video begins, the one of this computer when it is gone. None: no guesses."""
        old, self.ear, self.at, self.slow, self.late = self.ear, ear, None, 0, 0
        if ear is not None and isinstance(old, Here) != isinstance(ear, Here):
            self.took = list(self.lately.get(self.here, ()))  # the seconds of the other ear say nothing about this one
        if old is not None and old is not ear:
            old.close()
        self.news.set()  # the thread opens the line to it now, and not with the first word

    def more(self) -> None:
        """There is new sound. Called for every packet, so it does no work."""
        self.news.set()

    def close(self) -> None:
        self.over = True
        self.news.set()
        self.use(None)

    def _run(self) -> None:
        while not self.over:
            self.news.wait()
            self.news.clear()
            if self.over:
                return
            ear = self.ear
            if ear is None:
                continue
            try:
                if not ear.ready:
                    ear.open()
                took = self.once(ear)
                self.late = 0 if took else self.late
            except Exception as e:  # noqa: BLE001  the call goes on with the last ear alone, as before
                if self.ear is ear and not self.over:
                    self.late += 1 if ear.ready else 2  # no line at all: once more, then it is gone
                    if not self.here and isinstance(e, OSError) and self.late < LATE:  # the line, not the ear: it is opened anew
                        ear.ready, self.at = False, None
                        self.log(f"the ear at the GPU did not answer ({type(e).__name__}): asked again")
                        self.news.set()
                        continue
                    other = None if self.here or isinstance(e, OldWorker) else self.instead()
                    self.log(f"{'the ear of this computer guesses now' if other else 'no guesses while he speaks'}: {type(e).__name__}: {str(e)[:120]}")
                    self.use(other)
                continue
            if took:
                self.slow = self.slow + 1 if took > SLOW_S else 0
                if self.slow >= 5 and self.ear is ear:
                    self.log(f"no guesses while he speaks: one look takes {took:.1f} s")
                    self.use(None if self.here else self.instead())
                elif self.here:
                    time.sleep(min(1.0, took * self.rest))

    def once(self, ear) -> float:
        """One look, if there is enough new sound. -> the seconds it took, 0 for none"""
        now = self.sound()
        if now is None:
            return 0.0
        line, sound = now
        if line != self.at:
            self.at, self.rev, self.heard = line, 0, 0
        if len(sound) - self.heard < self.again_s * RATE:
            return 0.0
        begun = self.clock()
        said, stable, words, to = ear.look(line, self.rev + 1, sound)
        took = self.clock() - begun
        self.took = [*self.took[-99:], took]
        self.lately[self.here] = self.took[-9:]
        self.rev, self.heard = self.rev + 1, len(sound)
        if not self.over and self.ear is ear:
            self.told(Guess(line, self.rev, said, stable, to, tuple(words)))
        return max(took, 1e-6)
