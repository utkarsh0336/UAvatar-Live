"""One voice for each avatar on the one Kokoro of the server. Sentences that every call needs are laid ready; the sentence of a card
is kept after it was said once (`cards`). Nothing that a caller said or that was made for one caller is kept."""
from __future__ import annotations

import threading
from collections import OrderedDict

import numpy as np

from .speech import clean_for_speech

KEPT = 300  # sentences of cards, about a quarter of a megabyte each


class Voiced:
    def __init__(self, tts, voice: str, cards: frozenset[str] = frozenset()):
        self.cards, self.kept, self.lock = cards, OrderedDict(), threading.Lock()
        self.tts, self.voice, self.sample_rate = tts, voice, tts.sample_rate
        self.ready: dict = {}
        self._begun = False

    def lay_ready(self, lines) -> None:
        """Beside the call, once: until a sentence is ready it is made when it is needed."""
        if self._begun:
            return
        self._begun = True

        def make() -> None:
            from .brain import spoken
            for line in lines:
                key = clean_for_speech(spoken(line))
                if key not in self.ready:
                    try:
                        pcm = self._say(key)[0].copy()
                    except Exception:  # noqa: BLE001 - only a head start
                        return
                    pcm.setflags(write=False)
                    self.ready[key] = pcm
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
            with self.lock:
                self.kept[text] = (np.clip(pcm, -1, 1) * 32767).astype(np.int16)
                while len(self.kept) > KEPT:
                    self.kept.popitem(last=False)
        return pcm, waited

    def synthesize_cancelable(self, text: str, cancel=None):
        return self.synthesize_styled(text, cancel)

    def synthesize_timed(self, text: str):
        return self.synthesize_styled(text)

    def synthesize(self, text: str):
        return self.synthesize_styled(text)[0]

    def warm(self) -> None:
        self._say("Hello.")
