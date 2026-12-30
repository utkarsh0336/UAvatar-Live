"""One voice for each avatar on the one Kokoro of the server. Sentences that every call needs are laid ready; the sentence of a card
is kept after it was said once (`cards`), and in idle time the sentences of the cards are laid ready too. Nothing that a caller said or that was made for one caller is kept."""
from __future__ import annotations

import threading
import time
from collections import OrderedDict

import numpy as np

from .speech import clean_for_speech

KEPT = 300  # sentences of cards, about a quarter of a megabyte each
LAID = 200  # so many of them are laid ready in idle time
LONGEST_S = 2.5  # about the time to make one sentence on the processor
_HOLDS: dict[int, float] = {}  # call: from when on its caller may speak. All voices share one processor, so one call stops it for all


def _wait_until_idle() -> None:
    while any(t <= time.monotonic() for t in list(_HOLDS.values())):
        time.sleep(0.05)


class Voiced:
    def __init__(self, tts, voice: str, cards: frozenset[str] = frozenset()):
        self.cards, self.kept, self.lock = cards, OrderedDict(), threading.Lock()
        self.tts, self.voice, self.sample_rate = tts, voice, tts.sample_rate
        self.ready: dict = {}
        self._begun = False

    def hold(self, call) -> None:
        """This caller may speak, or waits for an answer: ear and voice need the processor."""
        _HOLDS[id(call)] = 0.0

    def release(self, call, seconds: float | None = None) -> None:
        """The avatar speaks for so many seconds and nothing else is to be done. None: the call is over."""
        if seconds is None:
            _HOLDS.pop(id(call), None)
        else:
            _HOLDS[id(call)] = time.monotonic() + max(0.0, seconds - LONGEST_S)

    def lay_ready(self, lines, likely=tuple, skip=frozenset()) -> None:
        """Beside the call, once: until a sentence is ready it is made when it is needed. `likely`: gives the sentences of cards that are asked for most, the first ones first (called in the idle time, it takes a moment). `skip`: cards that somebody else has."""
        if self._begun:
            return
        self._begun = True

        def make() -> None:
            from .brain import spoken
            for line in lines:
                key = clean_for_speech(spoken(line))
                if key not in self.ready:
                    _wait_until_idle()
                    try:
                        pcm = self._say(key)[0].copy()
                    except Exception:  # noqa: BLE001 - only a head start
                        return
                    pcm.setflags(write=False)
                    self.ready[key] = pcm
            place = {key: i for i, key in reversed(list(enumerate(clean_for_speech(spoken(x)) for x in likely())))}
            for key in sorted(self.cards - skip, key=lambda t: (place.get(t, len(place)), t.startswith("The code of"), len(t)))[:LAID]:  # single codes are asked for least
                _wait_until_idle()
                with self.lock:
                    if key in self.kept:
                        continue
                try:
                    self.synthesize_styled(key)
                except Exception:  # noqa: BLE001 - only a head start
                    return
        threading.Thread(target=make, daemon=True, name=f"voice-{self.voice}").start()

    def _say(self, text: str, cancel=None, rate_scale: float = 1.0):
        styled = getattr(self.tts, "synthesize_styled", None)
        if styled is None:  # a stand-in of the tests
            return self.tts.synthesize(text), 0.0
        return styled(text, cancel, rate_scale=rate_scale, voice=self.voice)

    def synthesize_styled(self, text: str, cancel=None, *, rate_scale: float = 1.0):
        if rate_scale == 1.0 and (pcm := self.ready.get(text)) is not None:
            return pcm, 0.0
        if rate_scale != 1.0 or text not in self.cards:
            return self._say(text, cancel, rate_scale)
        with self.lock:
            if (small := self.kept.get(text)) is not None:
                self.kept.move_to_end(text)
        if small is not None:
            return small.astype(np.float32) / 32767, 0.0
        pcm, waited = self._say(text, cancel)
        if len(pcm) and not (cancel is not None and cancel.is_set()):
            self.keep(text, pcm)
        return pcm, waited

    def keep(self, text: str, pcm: np.ndarray) -> None:
        """Only the sentence of a card. Also one that was made at the GPU with the same voice (remote_speech.py)."""
        if text not in self.cards:
            return
        with self.lock:
            self.kept[text] = (np.clip(pcm, -1, 1) * 32767).astype(np.int16)
            while len(self.kept) > KEPT:
                self.kept.popitem(last=False)

    def synthesize_cancelable(self, text: str, cancel=None):
        return self.synthesize_styled(text, cancel)

    def synthesize_timed(self, text: str):
        return self.synthesize_styled(text)

    def synthesize(self, text: str):
        return self.synthesize_styled(text)[0]

    def warm(self) -> None:
        self._say("Hello.")
