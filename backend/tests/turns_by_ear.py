"""Taking turns, with the real ear: made-up lines in other voices of Kokoro go through the real call path at the speed of a call. Nothing is sent anywhere.

    KNOWLEDGE=<packs> KNOWLEDGE_DIR=<folder> python -X utf8 -m tests.turns_by_ear pauses|held|fresh|complete|fresh_whole|stops [--interaction listen,stop,pause] [--part 1/3] [--face 1.8] [--out file.jsonl]

pauses, held, fresh    lines with 0.5 to 2 s of thinking inside: does the avatar speak into them, and are all words in the question that is answered? (`fresh`: lines that no rule was made from)
complete, fresh_whole  whole questions: how long until the answer begins
stops                  words, noises and small sounds over an answer: what stops it, and how soon after the word
`--interaction`: with these parts of UAV_INTERACTION; then an answer is stopped by words at once. Noises are never words: what they stop is a false stop, a word that does not stop him is a missed one.
`--face`: an answer is heard so many seconds after it is sent, as in a video call; what counts then is what the caller hears.
The avatar's voice is a stand-in that takes no time, so the numbers are those of the turn-taking and the ear alone. To compare two versions, set PYTHONPATH to the other backend and run this file by its path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

PAUSES = (0.5, 0.8, 1.0, 1.2, 1.5, 1.8, 2.0)
VOICES = ("bf_emma", "am_adam", "af_bella", "bm_george")
# "|": here the caller thinks. "~": the first part is spoken for itself, as somebody does who does not know yet how it goes on; else the whole line is cut open there.
THINKS = """I want to know about | the insulin syringe.
Can you tell me | what a stopcock is?
What is the shelf life of the | insulin syringe?
So the thing is | we need something for feeding a patient.
My question is | who is the managing director?
Um | what do you make?
~I was wondering if | you have gloves?
Do you have | suction catheters?
Which sizes of the | flush syringe do you have?
Is the insulin syringe | sterile?
~I am looking for something to | clean the mouth of a patient.
Tell me about | UCXO.
What is the difference between | UBOSS and SPM Medicare?
~I need syringes, | gloves, and catheters.
How long can I | keep the insulin syringe?
Where is your | factory?
~Uh, let me think. | What was the name of the director?
I have a question | about the feeding tube.
~Okay so | how do I contact you?
Who is the | director of the company?
Does the software | work on a phone?
~We are a hospital in Delhi and | we need surgical gloves.
Can I get | a sample of it?
~Hello, um, | what is UPingMe?
What are the modules | of UCXO?
~I have one more question. | Do you export to Europe?
The other thing is | the packing of the syringe.
How is the insulin syringe | packed?
~Actually, | tell me about the flush syringe.
Is there a | demo of the software?
~Can you explain | how UCXO helps a factory?
What is the shelf life | of the flush syringe?
Which certificates | do you have?
Do you make syringes | for insulin?
~Yes, and | what is the price?
~The first thing is | the size of the catheter.
~Well, you know, | we already have a supplier.
I would like to | talk to somebody in sales.
~It is for my hospital, | so it must be sterile.
~Maybe you can | tell me about the company first.
Could you please | repeat that?
What happens if | I leave it in the sun?
~Hmm, | which one is for children?
Are your gloves | free of latex?
~So basically | I want to compare two products.
~Can you | tell me the phone number?
What kind of | company is UBOSS?
~I think | I need the bigger one.
~One is for insulin, | one is for flushing.
Please tell me | the storage conditions.
How many | products do you have?
~And also | the code of the ten millilitre one.
Do you know | when the company was founded?
~Sorry, I mean | the feeding tube.
~If I order today, | can I talk to somebody?
What is | the website of UBOSS?
~I am calling from a hospital. | We use a lot of syringes.
Is it possible | to see a demo?
~The question is, | is it safe for children?
What does the | balloon do?
~I wanted to ask you | something about the needles.
Can we use the software | without internet?
~Because | the last one was broken.
How does | the attendance module work?""".split("\n")
HELD = """~I just wanted to | ask about your masks.
Which of your | products are sterile?
~Um, so, | is there a trial?
What can you tell me | about the flush syringe?
~We need tubes, | syringes, and some gloves.
How do I | reach your office?
~Right, so my question is | how it is sterilised.
Is there anything | for closing a wound?
~I am not sure how to | say this.
What is the code | of the insulin syringe?
~There is another thing | I want to ask.
Do you sell | in Germany?
~You know, | I forgot the name of it.
Who do I | talk to about an order?
~Let me see. | The feeding tube, which sizes are there?
Does UCXO have | a payroll module?
~My name is Rahul and | I work in a hospital.
Can the syringe | be used twice?
~What about the | storage?
What is the biggest | size that you have?
~Erm, | what was I going to ask?
Tell me the | shelf life of the gloves.
~It is about | the invoice.
Where can I | see all the products?""".split("\n")
# Written when the rules were done, and never used for them (the ear's lines of HELD had been read before the last rule).
FRESH = """~Good morning, I am looking for | a syringe for my father.
Which material is the | needle made of?
~Is that | the only size?
~Oh, and one other thing, | do you have a catalogue?
What should I do if | the box is open?
~We have about | two hundred beds.
Do I need a | doctor for that?
~I read on your website that | you make feeding tubes.
How many syringes are | in one box?
~No, not that one, | the bigger one.
Can your software | send messages to parents?
~Hi, so, | who am I talking to?
When was | the company founded?
~I would say | it is urgent.
Are there any | side effects?
~The reason I am calling is | that we need a new supplier.
What are the storage | conditions of the gloves?
~Hmm, okay, and | how long does it keep?
Could you explain the | difference between the two?
~First of all | thank you for your time.
Does it come with a | needle or without?
~My colleague told me to | ask for Jarvis.
Why do I | need a flush syringe?
~Maybe a catheter, | or a feeding tube.""".split("\n")
FRESH_WHOLE = """What are the storage conditions?
Do you have a catalogue?
Can I get a sample?
What does the company do?
Is there a warranty?
Which one is better?
How do I use it?
Who made you?
Where can I buy it?
When was the company founded?
Does it work without internet?
Okay, and what is the address?
Nice to meet you.
No, thanks.
Tell me about your products.
I have to go now, bye.""".split("\n")
COMPLETE = """What is the shelf life of the insulin syringe?
Who is the managing director?
What do you make?
Is the insulin syringe sterile?
Hello, can you hear me?
How are you today?
What is UCXO?
Tell me about the flush syringe.
Where is your factory?
Do you have surgical gloves?
Thank you very much.
What is a stopcock?
How can I contact you?
Are you a real person?
Which certificates do you have?
What does UPingMe do?
Can you repeat that?
Yes, please.
How much does it cost?
Is there a demo of the software?
Tell me more.
What is the difference between SPM and UBOSS?
Who are you?
Do you export to Europe?
How do I store it?
What are you waiting for?
Which sizes are there?
Okay, thank you.
Goodbye.
What is it for?
What material is it made of?
Is it free of latex?
Can I talk to somebody in sales?
I need a feeding tube.
We are looking for surgical gloves.
Good morning.
What is your name?
Where are you from?
Who do you work for?
That is all, thank you.""".split("\n")
STOPS = ["Stop.", "Wait.", "No.", "Hold on.", "Stop please.", "Wait a moment.", "No, no.", "Okay, stop.", "Excuse me.", "Sorry.", "Jarvis, stop.", "Enough."]
SMALL = ["Mm-hmm.", "Uh-huh.", "Yeah.", "Okay.", "Right.", "I see.", "Hmm.", "Oh wow."]
WORDS = ["What about the price?", "Which sizes do you have?", "And the shelf life?", "Tell me about the gloves.", "Now I need the code.", "Nobody told me that.", "Is there no other size?", "What is a stopcock?"]
HUMS = tuple(f"{what} {who}" for what in ("mm-hmm", "hmm", "mm") for who in ("low", "middle", "high"))  # made of pulses through the filter of closed lips: Kokoro reads "Mm-hmm" as "em em hum"
NOISES = ("bump", "knocks", "keys", "cough", "scrape", "fan", "chord", "babble", "ring", "breath", "clap", "echo")
ANSWER = "The insulin syringe is for giving insulin under the skin. It comes in a box, and every syringe is packed alone. The needle is fixed, and it has a cap."


def scale(x: np.ndarray, db: float) -> np.ndarray:
    return (x * (10 ** (db / 20) / (np.sqrt(np.mean(x * x)) + 1e-9))).astype(np.float32)


class Lab:
    """The callers' voices (kept in a folder) and the ear."""

    def __init__(self, folder: Path):
        from uav_backend.config import load_settings
        from uav_backend.speech import KokoroTTS, WhisperSTT
        self.s = load_settings()
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.ear = WhisperSTT(self.s.whisper_model_dir, self.s.whisper_device, self.s.whisper_compute_type)
        self.ear.warm()
        self._voice = None
        self.make = lambda: KokoroTTS(self.s.kokoro_model, self.s.kokoro_voices)

    def says(self, text: str, voice: str) -> np.ndarray:
        """16 kHz, without the silence around it, about as loud as a caller."""
        file = self.folder / f"{hashlib.sha1(f'{voice}|{text}'.encode()).hexdigest()[:16]}.npy"
        if not file.exists():
            self._voice = self._voice or self.make()
            x = self._voice.synthesize_styled(text, voice=voice)[0]
            x = np.interp(np.arange(0, len(x), 1.5), np.arange(len(x)), x).astype(np.float32)
            loud = np.flatnonzero(np.abs(x) > 0.02 * np.abs(x).max())
            np.save(file, scale(x[loud[0]:loud[-1] + 1], -22))
        return np.load(file)

    def cut(self, first: str, second: str, voice: str) -> tuple[np.ndarray, np.ndarray]:
        """The whole line in one breath, opened at the quietest place where the ear hears the second part begin."""
        x = self.says(f"{first} {second}", voice)
        words = [w for seg in self.ear.model.transcribe(x, language="en", beam_size=5, word_timestamps=True)[0] for w in seg.words]
        n = len(first.split())
        at = int(16000 * (words[n].start if n < len(words) else len(x) / 16000 * len(first) / (len(first) + len(second))))
        a, b = max(800, at - 1600), min(len(x) - 800, at + 1600)
        power = np.convolve(x[a:b] ** 2, np.ones(240), "same")
        at = a + int(np.argmin(power))
        fade = np.linspace(1, 0, 160, dtype=np.float32)
        one, two = x[:at].copy(), x[at:].copy()
        one[-160:] *= fade
        two[:160] *= fade[::-1]
        return one, two

    @staticmethod
    def hum(what: str, rng) -> np.ndarray:
        kind, who = what.split()
        f0 = {"low": 105, "middle": 150, "high": 215}[who]
        parts, tune = {"mm-hmm": (((.18, 1, 0), (.07, .02, 1), (.28, 1, 0)), (1, .95, 1.15, 1.05)), "hmm": (((.06, .02, 1), (.42, 1, 0)), (1.05, 1, .9, .85)), "mm": (((.35, 1, 0),), (1, 1.05, 1, .9))}[kind]  # seconds, voice, breath
        loud, breath = (np.concatenate([np.full(int(p[0] * 16000), p[i], float) for p in parts]) for i in (1, 2))
        n = len(loud)
        soft = np.hanning(480) / np.hanning(480).sum()
        pitch = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, 4), f0 * np.array(tune)) * (1 + .01 * np.cumsum(rng.standard_normal(n)) / np.sqrt(np.arange(1, n + 1)))
        x = np.diff(np.floor(np.cumsum(pitch) / 16000), prepend=0) * np.convolve(loud, soft, "same") + .02 * rng.standard_normal(n) * np.convolve(breath, soft, "same")
        f = np.fft.rfftfreq(n, 1 / 16000)
        lips = 1 / (1 + (f / 280) ** 2) + sum(a * np.exp(-((f - at) / wide) ** 2) for a, at, wide in ((.1, 1000, 120), (.05, 2200, 200), (.02, 3000, 300)))
        return scale(np.fft.irfft(np.fft.rfft(x) * lips, n), -22)

    def noise(self, kind: str, rng) -> np.ndarray:
        n = 16000
        t, white = np.arange(n * 2) / n, rng.normal(size=n * 2)
        low = np.convolve(white, np.ones(24) / 24, "same")
        if kind == "bump":
            return scale(low[:n] * np.exp(-t[:n] * 9), -24)
        if kind == "knocks":
            return scale(sum(np.roll(np.concatenate([low[:2400] * np.exp(-t[:2400] * 40), np.zeros(n * 2 - 2400)]), int(k * 0.28 * n)) for k in range(4)), -26)
        if kind == "keys":
            return scale(sum(np.roll(np.concatenate([white[:500] * np.exp(-t[:500] * 300), np.zeros(n * 2 - 500)]), int(k * n)) for k in rng.uniform(0, 1.9, 14)), -32)
        if kind == "cough":
            env = np.exp(-((t - 0.12) / 0.07) ** 2) + 0.8 * np.exp(-((t - 0.5) / 0.09) ** 2)
            return scale((np.convolve(white, np.ones(6) / 6, "same") * env)[:n], -22)
        if kind == "scrape":
            return scale((white * (0.4 + 0.6 * np.sin(2 * np.pi * 23 * t) ** 2))[: int(n * 1.2)], -26)
        if kind == "fan":
            return scale(low, -28)
        if kind == "chord":
            return scale(sum(np.sin(2 * np.pi * f * t) / k for f in (220, 277, 330) for k in (1, 2, 3)) * np.exp(-t), -24)
        if kind == "babble":
            parts = [self.says(line, v) for line, v in zip(("They went to the market yesterday and it was closed.", "I said that he was on the train to the city.", "Did you bring the big box from the car?"), ("af_sarah", "am_michael", "bf_isabella"))]
            out = np.zeros(max(map(len, parts)), np.float32)
            for p in parts:
                out[: len(p)] += p
            return scale(out, -36)
        if kind == "ring":
            return scale(np.sign(np.sin(2 * np.pi * 950 * t)) * (np.sin(2 * np.pi * 12 * t) > 0) * (t % 1 < 0.6), -28)
        if kind == "breath":
            return scale((np.convolve(white, np.ones(3) / 3, "same") * np.sin(np.pi * np.minimum(t / 0.9, 1)))[: int(0.9 * n)], -34)
        if kind == "clap":
            return scale(white[:3200] * np.exp(-t[:3200] * 60), -20)
        return scale(self.says("It comes in a box, and every syringe is packed alone.", "am_fenrir"), -34)  # his own voice out of the speakers


class Mouth:
    """The avatar's voice: no sound and no waiting, but as long as real speech."""
    sample_rate = 24000

    def synthesize(self, text):
        return np.zeros(int(24000 * max(0.5, 0.062 * len(text))), dtype=np.float32)


class Page:
    """The browser: notes when everything came, and says when the voice began and ended."""

    face = 0.03  # seconds until what was sent is heard

    def __init__(self):
        self.log, self.conv, self.ends, self.turns = [], None, {}, []

    def send_text(self, s):
        m = json.loads(s)
        self.log.append((time.perf_counter(), m))
        if m["type"] == "interrupt":
            self.ends.pop(m["turn_id"], None)
        elif m["type"] == "turn_audio_done" and m["turn_id"] in self.ends:
            self.ends[m["turn_id"]][1] = True

    def send_bytes(self, b):
        n, seconds = int.from_bytes(b[:4], "little"), (len(b) - 8) / 48000
        if n in self.ends:
            self.ends[n][0] += seconds
        else:
            self.ends[n] = [time.perf_counter() + self.face + seconds, False]
            threading.Thread(target=self._plays, args=(n,), daemon=True).start()

    def _plays(self, n):
        time.sleep(self.face)
        if n not in self.ends:
            return  # taken back before anybody heard it
        self.log.append((time.perf_counter(), {"type": "_audio", "turn_id": n}))
        self.conv.on_playback({"type": "playback", "event": "started", "turn_id": n})
        while n in self.ends:
            end, done = self.ends[n]
            if done and time.perf_counter() >= end:
                self.ends.pop(n, None)
                self.conv.on_playback({"type": "playback", "event": "ended", "turn_id": n})
                return
            time.sleep(0.02)

    def close(self, *a):
        pass


def call(lab: Lab, packs):
    from uav_backend.brain import Brain
    from uav_backend.conversation import Conversation
    from uav_backend.llm import FixtureLLM
    from uav_backend.profiles import load
    page = Page()
    conv = Conversation(page, lab.ear, Mouth(), FixtureLLM(0, 0, "That is a good thing to talk about."), lab.s, log=lambda *_: None,
                        brain_for=lambda a: (Brain(load()["eitan"], packs), Mouth()))
    conv.greeting_started = True
    page.conv, report = conv, conv.finish_metrics
    conv.ways = [page.face]  # as after the welcome
    conv.finish_metrics = lambda turn: (page.turns.append(dict(turn.m)), report(turn))
    conv.on_message({"type": "hello", "avatar": "eitan"})
    if getattr(lab.s, "interaction", ()):
        conv.on_message({"type": "reactions", "v": 1})
        conv.on_message({"type": "interaction", "v": 2, "parts": list(lab.s.interaction)})
    return conv, page


def stream(conv, x: np.ndarray) -> float:
    """The microphone, 20 ms at a time. Returns when its first sample was spoken."""
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    begin = time.perf_counter()
    for i in range(0, len(pcm) - 319, 320):
        wait = begin + (i + 320) / 16000 - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
        conv.on_audio(pcm[i:i + 320].tobytes())
    return begin


def room(seconds: float, rng) -> np.ndarray:
    return (rng.normal(size=int(seconds * 16000)) * 10 ** (-62 / 20)).astype(np.float32)


def heard(page) -> list[tuple[float, str]]:
    return [(t, m["text"]) for t, m in page.log if m["type"] == "caption" and m["speaker"] == "user" and m["final"]]


def share(want: str, got: str) -> float:
    words = lambda s: re.findall(r"[a-z0-9]+", s.lower())  # noqa: E731
    w, g = words(want), words(got)
    return sum(x in g for x in w) / max(1, len(w))


def thinking(lab, packs, line: str, i: int) -> dict:
    voice, pause = VOICES[i % len(VOICES)], PAUSES[i % len(PAUSES)]
    first, second = (x.strip() for x in line.lstrip("~").split("|"))
    one, two = (lab.says(first if re.search(r"[.,!?]$", first) else first + ",", voice), lab.says(second, voice)) if line[0] == "~" else lab.cut(first, second, voice)
    rng = np.random.default_rng(i)
    x = np.concatenate([np.zeros(12800, np.float32), one, np.zeros(int(pause * 16000), np.float32), two, np.zeros(16000 * 4, np.float32)]) + room(0.8 + pause + 4 + (len(one) + len(two)) / 16000 + 1, rng)[: 12800 + len(one) + int(pause * 16000) + len(two) + 64000]
    conv, page = call(lab, packs)
    t0 = stream(conv, x)
    stops, goes_on, over = t0 + 0.8 + len(one) / 16000, t0 + 0.8 + len(one) / 16000 + pause, t0 + 0.8 + (len(one) + len(two)) / 16000 + pause
    sounds = [t for t, m in page.log if m["type"] == "_audio"]
    into = [t for t in sounds if stops < t < goes_on + 0.25]
    after = [t for t in sounds if t >= goes_on + 0.25]
    texts = [x for _, x in heard(page)]
    conv.closed = True
    return {"line": line, "voice": voice, "pause": pause, "into": bool(into), "after_s": round(into[0] - stops, 2) if into else None, "words": round(share(f"{first} {second}", texts[-1] if texts else ""), 2),
            "all_words": round(share(f"{first} {second}", " ".join(texts)), 2), "wait": round(after[0] - over, 2) if after and not into else None, "heard": texts}


def whole(lab, packs, line: str, i: int) -> dict:
    x = lab.says(line, VOICES[i % len(VOICES)])
    conv, page = call(lab, packs)
    pad = np.concatenate([np.zeros(12800, np.float32), x, np.zeros(16000 * 4, np.float32)])
    t0 = stream(conv, pad + room(len(pad) / 16000 + 1, np.random.default_rng(i))[: len(pad)])
    over, sounds = t0 + 0.8 + len(x) / 16000, [t for t, m in page.log if m["type"] == "_audio"]
    conv.closed = True
    held = max((m.get("unfinished_hold_s", 0) for m in (*page.turns, conv.turn.m if conv.turn else {})), default=0)  # by the rules alone: the other times depend on how busy the machine is
    return {"line": line, "wait": round(sounds[0] - over, 2) if sounds else None, "held": held, "heard": [x for _, x in heard(page)]}


def over_answer(lab, packs, kind: str, what: str, i: int, noisy: bool) -> dict:
    from uav_backend.conversation import Turn
    rng = np.random.default_rng(100 + i)
    x = lab.noise(what, rng) if kind == "noise" else lab.hum(what, rng) if kind == "hum" else lab.says(what, VOICES[i % len(VOICES)])
    conv, page = call(lab, packs)
    conv.vad.speaker_db = -20.0  # he has spoken before
    turn = Turn(1, user_text="What is it for?")
    turn.said_text, turn.chunks_sent, turn.audio_done, turn.utter = ANSWER, 1, True, np.zeros(16000, np.float32)
    for sentence in re.findall(r"[^.]+\.", ANSWER) if hasattr(turn, "said_at") else ():
        turn.said_at.append((turn.sent_s, sentence.strip()))
        turn.sent_s += .062 * len(sentence)
    conv.turn, conv.turn_seq, conv.nancy_text = turn, 1, ANSWER
    conv.set_state("speaking")
    pad = np.concatenate([np.zeros(16000, np.float32), x, np.zeros(int(16000 * 2.2), np.float32)])
    turn.m["playback_started"] = time.perf_counter() - (turn.said_at[1][0] - 1 if getattr(turn, "said_at", ()) else 0)  # the sound comes in his second sentence: the echo is that one
    t0 = stream(conv, pad + room(len(pad) / 16000 + 1, rng)[: len(pad)] * (10 if noisy else 1))
    begin, over = t0 + 1, t0 + 1 + len(x) / 16000
    at = next((t for t, m in page.log if m["type"] == "interrupt"), None)
    done = any(m["type"] == "finish" for _, m in page.log)
    conv.closed = True
    if getattr(conv, "inter", None):
        conv.inter.close()
    return {"kind": kind, "what": what, "noisy": noisy, "long": round(len(x) / 16000, 2), "stopped": at is not None, "finish": done,
            "from_start": round(at - begin, 2) if at else None, "from_end": round(at - over, 2) if at else None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("pauses", "held", "fresh", "complete", "fresh_whole", "stops"))
    ap.add_argument("--face", type=float, default=Page.face), ap.add_argument("--part", default="1/1"), ap.add_argument("--out", type=Path), ap.add_argument("--voices", type=Path, default=Path("turns-voices")), ap.add_argument("--interaction", default=""), ap.add_argument("--only", default="", help="of stops: these kinds")
    a = ap.parse_args()
    Page.face = a.face
    from uav_backend.brain import packs_from
    import uav_backend
    lab = Lab(a.voices)
    if a.interaction:
        from uav_backend.config import parts_of
        lab.s.interaction = parts_of("--interaction", a.interaction)
        lab.s.reactions = "listen" in lab.s.interaction
    packs = packs_from(lab.s)
    k, n = map(int, a.part.split("/"))
    if a.what == "stops":
        todo = [(("stop", w), v, noisy) for v in range(4) for noisy in (False, True) for w in STOPS] + [((kind, w), v, noisy) for v in range(2) for noisy in (False, True) for kind, ws in (("small", SMALL), ("words", WORDS), ("noise", NOISES)) for w in ws]
        todo += [(("hum", w), v, noisy) for v in range(2) for noisy in (False, True) for w in HUMS]
        todo = [t for t in todo if not a.only or t[0][0] in a.only.split(",")]
        run = lambda i: over_answer(lab, packs, *todo[i][0], todo[i][1], todo[i][2])  # noqa: E731
    else:
        todo = {"pauses": THINKS, "held": HELD, "fresh": FRESH, "complete": COMPLETE, "fresh_whole": FRESH_WHOLE}[a.what]
        run = (lambda i: whole(lab, packs, todo[i], i)) if a.what in ("complete", "fresh_whole") else (lambda i: thinking(lab, packs, todo[i], i))
    rows = []
    for i in range(k - 1, len(todo), n):
        rows.append(run(i))
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
        if a.out:
            with a.out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rows[-1], ensure_ascii=False) + "\n")
    print("code:", Path(uav_backend.__file__).parent, file=sys.stderr)
    return 0


def told(rows: list[dict]) -> str:
    """The numbers of one run, for a report."""
    if "kind" in rows[0]:
        out = []
        for kind in ("stop", "small", "words", "noise", "hum"):
            of = [r for r in rows if r["kind"] == kind]
            if not of:
                continue
            late = sorted(r["from_end"] for r in of if r["stopped"])
            out.append(f"{kind}: stopped {sum(r['stopped'] for r in of)} of {len(of)}" + (f", {statistics.median(late):.2f} s after its end (from {late[0]:.2f} to {late[-1]:.2f})" if late else "") + f", finishes the sentence {sum(r['finish'] for r in of)}")
        return "\n".join(out)
    waits = sorted(r["wait"] for r in rows if r["wait"] is not None)
    out = f"{len(rows)} lines; wait median {statistics.median(waits):.2f} s, longest {waits[-1]:.2f}, over 1 s: {sum(w > 1 for w in waits)}" if waits else f"{len(rows)} lines"
    if "held" in rows[0]:
        out += f", {sum(r['held'] > 0 for r in rows)} waited on purpose"
    if "into" in rows[0]:
        out = f"spoke into the pause {sum(r['into'] for r in rows)} of {len(rows)}; words kept in the last question {statistics.mean(r['words'] for r in rows):.2f}; " + out
    return out


if __name__ == "__main__":
    sys.exit(main())
