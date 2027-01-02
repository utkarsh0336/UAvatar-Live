"""A call with a person who speaks by a script, for tests: every packet of his sound says where in the script it is, so the stand-ins for the voice detector and for the ear know what they hear.
No model, no card, no microphone. What is green with it is the logic, never the live picture.

    script = said(0.5, "we got the order but", 0.9, "delivery is a problem")   # seconds of silence and words in turn
    call = Talk(("listen", "stop"), script); call.goes(3.0); call.sent("reaction")
"""
from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import dataclass, replace

import numpy as np

from uav_backend.brain import Brain
from uav_backend.config import Settings
from uav_backend.conversation import Conversation
from uav_backend.knowledge import Pack
from uav_backend.llm import FixtureLLM
from uav_backend.profiles import load
from uav_backend.speech import Transcript, Word
from uav_backend.vad import StreamingVAD

RATE, PACKET = 16000, 320
CARDS = [{"id": f"b{n}", "product": p, "names": names, "field": field, "value": say, "variant": "", "say": say, "source": "made up", "status": "approved"} for n, (p, names, field, say) in enumerate((
    ("brisk-syringe", ["Brisk Flow", "brisk syringe"], "shelf_life", "The Brisk syringe has a shelf life of 4 years."),
    ("brisk-syringe", ["Brisk Flow", "brisk syringe"], "sizes", "The Brisk syringe comes in 5 and 10 millilitres."),
    ("company", ["Norvelo"], "contact", "Norvelo customer care is on +00-1234567890.")))]


@dataclass
class Said:
    text: str
    begin: float
    end: float
    sure: float = .95
    before: tuple = ()  # ((until this second, what the ear writes until then), ...): it corrects itself


def said(*parts, pace: float = .3) -> list[Said]:
    """Numbers are seconds of silence, texts are spoken, `pace` seconds for a word."""
    out, t = [], 0.0
    for p in parts:
        if isinstance(p, (int, float)):
            t += p
        else:
            for w in p.split():
                out.append(Said(w, t, t + pace))
                t += pace
    return out


def _places(pcm16) -> np.ndarray:
    return np.unique(np.frombuffer(pcm16, "<i2")) if isinstance(pcm16, bytes) else np.unique(np.round(np.asarray(pcm16) * 32767).astype(int))


class Ear:
    """Writes the words of the script. `noise`: (begin, end) of sounds that are no words."""
    takes_hints = False

    def __init__(self, script, noise=(), slow=0.0, last_slow=0.0):
        self.script, self.noise, self.slow, self.last_slow = script, noise, slow, last_slow
        self.lock, self.looks, self.lasts = threading.Lock(), [], []

    def voiced(self, t: float) -> bool:
        return any(s.begin <= t < s.end for s in self.script) or any(a <= t < b for a, b in self.noise)

    def partial(self, x):
        places = _places(x)
        places = places[places > 0]
        if not len(places):
            return []
        time.sleep(self.slow)
        begin, end = (places[0] - 1) * PACKET / RATE, places[-1] * PACKET / RATE
        self.looks.append((begin, end))
        words = []
        for s in self.script:
            if s.begin < begin - .03 or s.begin >= end - .1:
                continue
            text = next((w for until, w in s.before if end < until), s.text)
            words.append(Word(text, min(s.end, end) - begin, s.sure if end >= s.end else s.sure / 2))
        return words

    def transcribe(self, pcm16, sample_rate, **_):
        with self.lock:
            time.sleep(self.last_slow)
            places = set(_places(pcm16).tolist())
            self.lasts.append(len(pcm16) / 32000)
            words = [s.text for s in self.script if int((s.begin + s.end) / 2 * RATE / PACKET) + 1 in places]
        return Transcript(" ".join(words), -.2, 1.0, .05) if words else Transcript("", -1.2, 1.0, .7)


class Session:
    """Instead of the model of the voice detector: voice is where the script has it."""

    def __init__(self, voiced):
        self.voiced = voiced

    def run(self, _, x):
        place = round(float(x["input"][0, -1]) * 32768)
        return np.array([[.99 if place > 0 and self.voiced((place - .5) * PACKET / RATE) else .01]]), x["h"], x["c"]


class Voice:
    """Silence as long as the sentence would be."""
    sample_rate = 24000

    def __init__(self):
        self.said = []

    def synthesize(self, text):
        self.said.append(text)
        return np.zeros(int(24000 * max(.5, .062 * len(text))), dtype=np.float32)


class Page:
    """The browser: notes everything with its time, and plays what it gets."""

    def __init__(self, face: float = .03):
        self.log, self.conv, self.face, self.playing, self.place = [], None, face, {}, lambda: 0.0

    def send_text(self, s):
        m = json.loads(s)
        self.log.append((self.place(), m))
        if m["type"] == "interrupt":
            self.playing.pop(m["turn_id"], None)
        elif m["type"] == "turn_audio_done" and m["turn_id"] in self.playing:
            self.playing[m["turn_id"]][1] = True

    def send_bytes(self, b):
        n, seconds = int.from_bytes(b[:4], "little"), (len(b) - 8) / 48000
        if n in self.playing:
            self.playing[n][0] += seconds
        else:
            self.playing[n] = [time.perf_counter() + self.face + seconds, False]
            threading.Thread(target=self._plays, args=(n,), daemon=True).start()

    def _plays(self, n):
        time.sleep(self.face)
        if n not in self.playing:
            return
        self.log.append((self.place(), {"type": "_sounds", "turn_id": n}))
        self.conv.on_playback({"type": "playback", "event": "started", "turn_id": n})
        while n in self.playing:
            end, done = self.playing[n]
            if done and time.perf_counter() >= end:
                self.playing.pop(n, None)
                self.conv.on_playback({"type": "playback", "event": "ended", "turn_id": n})
                return
            time.sleep(.01)

    def recv(self):
        raise OSError

    def close(self, *_):
        pass


class Talk:
    """`live`: at the speed of a call. Otherwise as fast as it goes: then the seconds are those of his sound, and the rolling ear looks after every packet, in this thread."""

    def __init__(self, parts=(), script=(), *, noise=(), page=True, live=False, avatar="eitan", reactions=False, settings=None, slow=0.0, last_slow=0.0, face=.03, hms=None, answers="yes", brain=Brain):
        s = settings or Settings()
        s.interaction = tuple(parts)
        s.reactions = reactions or "listen" in s.interaction
        self.live, self.place, self.ear, self.voice, self.page = live, 0, Ear(list(script), noise, slow, last_slow), Voice(), Page(face)
        self.lines = []
        pack, profile = Pack("made-up", CARDS), load()[avatar]
        self.conv = conv = Conversation(self.page, self.ear, self.voice, FixtureLLM(0, 0, "That is a good thing to talk about. It is a lovely day."), s, log=self.lines.append,
                                        brain_for=lambda a: (brain(profile, [pack], parts=s.interaction), self.voice), hms=hms)
        self.page.conv, self.page.place = conv, lambda: self.place * PACKET / RATE
        conv.greeting_started = True
        conv.ways = [face]
        conv.vad = StreamingVAD.__new__(StreamingVAD)
        v = conv.vad
        v.session, v.threshold, v.neg_threshold, v.min_speech_windows, v.min_silence_windows, v.pause_windows = Session(self.ear.voiced), .5, .35, 3, round(600 / 32), round(130 / 32)
        v.level_gate, v.noise, v.speaker_db, v.strict = False, __import__("collections").deque(maxlen=94), None, False
        v.reset()
        conv.run()  # sends the first message, then the line "ends"
        conv.closed = False
        self.ready = next(m for _, m in self.page.log if m["type"] == "ready")
        if page and reactions | ("listen" in s.interaction):
            conv.on_message({"type": "reactions", "v": 1})
        if page and "interaction" in self.ready:
            conv.on_message({"type": "interaction", "v": 2, "session_id": self.ready["interaction"]["session_id"], "parts": self.ready["interaction"]["parts"]} if page is True else page)
        conv.on_message({"type": "hello", "avatar": avatar})
        if conv.inter and conv.inter.rolling and not live:
            r = conv.inter.rolling
            r.more = lambda: r.ear and r.once(r.ear)
            conv.inter._ask = conv.inter._does
        self.at = time.perf_counter()

    def goes(self, until: float):
        """He speaks on until this second of the script."""
        begun, first = time.perf_counter(), self.place
        while self.place * PACKET / RATE < until - 1e-6:
            if self.live and (wait := begun + (self.place + 1 - first) * PACKET / RATE - time.perf_counter()) > 0:
                time.sleep(wait)
            self.place += 1
            self.conv.on_audio(np.full(PACKET, self.place, "<i2").tobytes())
        return self

    def speaks(self, *sentences, user="What is the shelf life?"):
        """The avatar is in the middle of an answer."""
        from uav_backend.conversation import Turn, now
        c = self.conv
        c.turn_seq += 1
        turn = c.turn = Turn(c.turn_seq, user_text=user)
        turn.utter, turn.chunks_sent, turn.audio_done = np.zeros(16000, np.float32), len(sentences), True
        for s in sentences:
            turn.said_at.append((turn.sent_s, s))
            turn.sent_s += .062 * len(s)
            turn.spoken_text.append(s)
        c.nancy_text = " ".join(sentences)
        turn.m["playback_started"] = now()
        c.set_state("speaking")
        return turn

    def sent(self, *kinds):
        return [m for _, m in self.page.log if m["type"] in kinds]

    def when(self, kind, **has):
        """Seconds of the script at which such a message came."""
        return [t for t, m in self.page.log if m["type"] == kind and all(m.get(k) == v for k, v in has.items())]

    def until(self, check, seconds=3.0):
        end = time.monotonic() + seconds
        while not check() and time.monotonic() < end:
            time.sleep(.01)
        return check()

    def over(self):
        self.conv.closed = True
        if self.conv.inter:
            self.conv.inter.close()
