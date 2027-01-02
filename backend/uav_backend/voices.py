"""One voice for each avatar on the one Kokoro of the server. Sentences that every call needs are laid ready; the sentence of a card
is kept after it was said once (`cards`), and in idle time the sentences of the cards are laid ready too. Nothing that a caller said or that was made for one caller is kept.
With VOICE_KEPT_DIR these sentences also lie on the disk: a new start makes none of them again (400 of them took a laptop more than half an hour, with all its cores)."""
from __future__ import annotations

import contextlib
import hashlib
import os
import threading
import time
from collections import OrderedDict
from pathlib import Path

import numpy as np

from .speech import clean_for_speech

KEPT = 300  # sentences of cards, about a quarter of a megabyte each
LAID = 200  # so many of them are laid ready in idle time
LONGEST_S = 2.5  # about the time to make one sentence on the processor
_HOLDS: dict[int, float] = {}  # call: from when on its caller may speak. All voices share one processor, so one call stops it for all


def _wait_until_idle() -> None:
    while any(t <= time.monotonic() for t in list(_HOLDS.values())):
        time.sleep(0.05)


def _small(pcm: np.ndarray) -> np.ndarray:
    return (np.clip(pcm, -1, 1) * 32767).astype(np.int16)


class Voiced:
    hindi = False  # the part `languages` of UAV_INTERACTION (voice_choice.choose): Hindi words of an answer are said as Hindi

    def __init__(self, tts, voice: str, cards: frozenset[str] = frozenset()):
        self.cards, self.kept, self.lock = cards, OrderedDict(), threading.Lock()
        self.tts, self.voice, self.sample_rate = tts, voice, tts.sample_rate
        self.ready: dict = {}
        self.paced: OrderedDict[tuple[str, float], np.ndarray] = OrderedDict()  # sentences of cards at another pace (reactions.py)
        self.folder: Path | None = None  # VOICE_KEPT_DIR, see voice_choice.choose
        self._begun = False

    def _file(self, text: str, pace: float = 1.0) -> Path | None:
        """`made_as`: everything that changes the sound of a sentence."""
        said = self.as_said(text)
        return self.folder and self.folder / (hashlib.sha1(f"{getattr(self, 'made_as', self.voice)}|{said}{'' if pace == 1.0 else f'|{pace:g}'}".encode()).hexdigest() + ".npy")

    def _read(self, text: str, pace: float = 1.0) -> np.ndarray | None:
        try:
            pcm = np.load(f, allow_pickle=False) if (f := self._file(text, pace)) and f.is_file() else None
            return pcm if pcm is not None and pcm.dtype == np.int16 and pcm.ndim == 1 and len(pcm) else None
        except (OSError, ValueError, EOFError):  # half a file: it is made again
            return None

    def _write(self, text: str, small: np.ndarray, pace: float = 1.0) -> None:
        if (f := self._file(text, pace)) and not f.is_file():
            part = f.with_name(f"{f.stem}.{threading.get_ident()}.part")
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                with open(part, "wb") as out:
                    np.save(out, small, allow_pickle=False)
                os.replace(part, f)
            except OSError:  # a full disk ends no call, nor a folder that may only be read (there even the clean-up is refused)
                with contextlib.suppress(OSError):
                    part.unlink()

    def laid(self, text: str) -> np.ndarray | None:
        """This sentence, if it was made before: no work, and no way to a card and back."""
        if (pcm := self.ready.get(text)) is not None:
            return pcm
        with self.lock:
            if (small := self.kept.get(text)) is not None:
                self.kept.move_to_end(text)
        if small is None and text in self.cards and (small := self._read(text)) is not None:
            self._remember(text, small)
        return None if small is None else small.astype(np.float32) / 32767

    def _remember(self, text: str, small: np.ndarray) -> None:
        with self.lock:
            self.kept[text] = small
            while len(self.kept) > KEPT:
                self.kept.popitem(last=False)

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
                    if (small := self._read(key)) is not None:
                        pcm = small.astype(np.float32) / 32767
                    else:
                        _wait_until_idle()
                        try:
                            pcm = self._say(key)[0].copy()
                        except Exception:  # noqa: BLE001 - only a head start
                            return
                        self._write(key, _small(pcm))
                    pcm.setflags(write=False)
                    self.ready[key] = pcm
            place = {key: i for i, key in reversed(list(enumerate(clean_for_speech(spoken(x)) for x in likely())))}
            for key in sorted(self.cards - skip, key=lambda t: (place.get(t, len(place)), t.startswith("The code of"), len(t)))[:LAID]:  # single codes are asked for least
                if self.laid(key) is not None:
                    continue
                _wait_until_idle()
                try:
                    self.synthesize_styled(key)
                except Exception:  # noqa: BLE001 - only a head start
                    return
        threading.Thread(target=make, daemon=True, name=f"voice-{self.voice}").start()

    def as_said(self, text: str) -> str:
        """The text for the voice: what the caption calls "delivery mein problem hai" has its Hindi words in Hindi letters here (speakable.py). An English sentence stays as it is."""
        if not self.hindi:
            return text
        from .speakable import speakable
        return speakable(text)

    def _say(self, text: str, cancel=None, rate_scale: float = 1.0):
        text = self.as_said(text)
        styled = getattr(self.tts, "synthesize_styled", None)
        if styled is None:  # a stand-in of the tests
            return self.tts.synthesize(text), 0.0
        return styled(text, cancel, rate_scale=rate_scale, voice=self.voice)

    def synthesize_styled(self, text: str, cancel=None, *, rate_scale: float = 1.0):
        if rate_scale == 1.0 and (pcm := self.laid(text)) is not None:
            return pcm, 0.0
        if rate_scale != 1.0 or text not in self.cards:
            return self._say(text, cancel, rate_scale)
        pcm, waited = self._say(text, cancel)
        if len(pcm) and not (cancel is not None and cancel.is_set()):
            self.keep(text, pcm)
        return pcm, waited

    def laid_paced(self, text: str, pace: float) -> np.ndarray | None:
        """As `laid`, a little slower or faster (reactions.py). If only the usual pace lies ready, that one: nobody waits for a nuance."""
        with self.lock:
            small = self.paced.get((text, pace))
        if small is None and text in self.cards and (small := self._read(text, pace)) is not None:
            self._keep_paced(text, pace, small)
        return self.laid(text) if small is None else small.astype(np.float32) / 32767

    def _keep_paced(self, text: str, pace: float, small: np.ndarray) -> None:
        with self.lock:
            self.paced[text, pace] = small
            while len(self.paced) > KEPT // 4:
                self.paced.popitem(last=False)

    def synthesize_paced(self, text: str, cancel=None, *, pace: float):
        """The same voice at another pace. What is kept of it has the pace in its name, so it is never taken for the usual sound of this sentence."""
        if pace == 1.0:
            return self.synthesize_styled(text, cancel)
        if (pcm := self.laid_paced(text, pace)) is not None:
            return pcm, 0.0
        pcm, waited = self._say(text, cancel, pace)
        if len(pcm) and not (cancel is not None and cancel.is_set()):
            self.keep(text, pcm, pace)
        return pcm, waited

    def keep(self, text: str, pcm: np.ndarray, pace: float = 1.0) -> None:
        """Only the sentence of a card. Also one that was made at the GPU with the same voice (remote_speech.py)."""
        if text not in self.cards:
            return
        small = _small(pcm)
        self._remember(text, small) if pace == 1.0 else self._keep_paced(text, pace, small)
        self._write(text, small, pace)

    def synthesize_cancelable(self, text: str, cancel=None):
        return self.synthesize_styled(text, cancel)

    def synthesize_timed(self, text: str):
        return self.synthesize_styled(text)

    def synthesize(self, text: str):
        return self.synthesize_styled(text)[0]

    def warm(self) -> None:
        self._say("Hello.")
