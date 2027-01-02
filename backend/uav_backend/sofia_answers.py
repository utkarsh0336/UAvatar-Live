"""Local sentence streaming. The request owns its Ollama connection and history."""
import base64
import io
import json
import re
import socket
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

from .sofia_policy import FACTS, PROMPT, SITE, checked, direct, guard, norm

OPTIONS = {"num_gpu": 0, "num_thread": 2, "num_ctx": 2048}
LEXICON = Path(__file__).resolve().parents[2] / "frontend/scripts/sofia/lexicon/cmudict.txt"

WHICH = "Which product do you mean?"


class Cancelled(Exception):
    pass


def context(question, history):
    """Select turns relevant to a follow-up, without anchoring a new topic to the old one."""
    recent = history[-8:]
    s = norm(question)
    if re.search(r"\b(my|our|earlier|as before|said before|discussed|previous|remember|mentioned|we said|i said|told you|first question)\b", s):
        return recent
    if re.search(r"\b(it|its|them|they|their|this|that|those|these|there|he|she|his|her|same|another|instead|also)\b", s) or re.match(
            r"^(why$|how$|how so|and |what about|how about|explain (again|more|further)|tell me more|more\b|give me an example)", s):
        return recent[-2:]
    return []


class Request:
    """The way to her small local model. `base` empty: there is none, and she has her prepared lines and the approved cards."""
    def __init__(self, base, stopped=lambda: False):
        url, self.model = urlsplit(base), bool(base)
        if base and (url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1", "ollama", "sofia-ollama")):
            raise ValueError("Local Ollama only")
        self.host, self.port, self.stopped = url.hostname, url.port or 11634, stopped
        self.socket = None

    def check(self):
        if self.stopped():
            raise Cancelled

    def cancel(self):
        conn = self.socket
        if conn:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def send(self, path, **request):
        self.check()
        conn = HTTPConnection(self.host, self.port, timeout=35)
        try:
            conn.connect()
            self.socket = conn.sock
            self.check()
            conn.request("POST", "/api/" + path, json.dumps(request), {"Content-Type": "application/json"})
            with conn.getresponse() as res:
                if res.status != 200:
                    raise OSError("Local answer unavailable")
                for line in res:
                    self.check()
                    yield json.loads(line)
        finally:
            self.socket = None
            conn.close()

    def embed(self, items):
        return next(self.send("embed", model="all-minilm:22m", input=items,
                              options=OPTIONS, keep_alive="15m"))["embeddings"]

    def generate(self, question, history):
        # For a closed factual question, repeating the question costs
        # both generation and speech time. Keep explanations for why/how.
        short = re.match(r"^(which|what|where|how many)\b", norm(question)) and not re.search(
            r"\b(why|explain|describe|meaning|difference|happens|cause|makes|would|if|define)\b", norm(question))
        instruction = "Sofia, AI. Give only the answer, one to four words. Child-safe. No guesses." if short else PROMPT
        messages = [{"role": "system", "content": instruction}]
        for turn in context(question, history):
            if guard(turn[0]) or guard(turn[1]):
                continue
            for role, value in zip(("user", "assistant"), turn):
                messages.append({"role": role, "content": value[:260]})
        messages.append({"role": "user", "content": question})
        buffer = ""
        finished = False
        for event in self.send("chat", model="qwen3.5:2b", messages=messages, think=False,
                               options={**OPTIONS, "temperature": .1, "presence_penalty": 0, "num_predict": 66, "seed": 42},
                               stream=True, keep_alive="15m"):
            finished = event.get("done_reason") == "stop"
            buffer += event.get("message", {}).get("content", "")
            while match := re.search(r"[.!?](?=\s|$)", buffer):
                # A trailing point after a digit can be the first half of a decimal.
                if match.end() == len(buffer) and re.search(r"\d\.$", buffer) and not finished:
                    break
                yield buffer[:match.end()].strip()
                buffer = buffer[match.end():]
            if len(buffer) > 300:
                return
        if buffer.strip() and finished:
            yield buffer.strip() + "."


class Answers:
    """Only the reference questions, never visitor queries, are cached."""
    def __init__(self, profile=None, packs=(), learned=None, parts=()):
        self.reference = None
        self.parts = frozenset(parts) & {"manner", "languages"}  # of SOFIA_INTERACTION (sofia_manner.py); none: every answer as before
        self.profile, self.packs, self.learned = profile, list(packs), learned
        self.can = None  # her voice is recordings only: which sentences lie there

    @classmethod
    def of(cls, settings):
        """With the approved cards of KNOWLEDGE, or as before without it."""
        parts = getattr(settings, "sofia_interaction", ())
        if not settings.knowledge:
            return cls(parts=parts)
        from .brain import packs_from
        from .profiles import load
        profile, packs = load(kind="guide")["sofia"], {p.name: p for p in packs_from(settings)}
        from .learned import Learned
        return cls(profile, [packs[n] for n in profile.knowledge if n in packs], Learned.load(settings.knowledge_dir, list(packs.values())), parts)

    def own_sentences(self):
        """What the cards and the fixed answers say, word for word."""
        if self.parts:
            from .sofia_manner import lines
            return self._of_the_cards() | frozenset(lines(self.parts))
        return self._of_the_cards()

    def _of_the_cards(self):
        if not self.packs:
            return frozenset()
        from .brain import FIXED
        names = {p.company_title() or self.profile.company for p in self.packs} | {self.profile.company}
        phones = [c.say for p in self.packs for c in p.cards if c.product == "company" and c.field == "contact"]
        unknown = {"I do not have a confirmed answer to that."} | {f"The {n} team can tell you{end}" for n in names for end in (".", *(f": {x}" for x in phones))}
        unknown.add(WHICH)
        return frozenset(s for p in self.packs for s in p.lines()) | {line.format(company=n) for line in FIXED.values() for n in names} | unknown

    def first_sentences(self, products=False):
        """Her answers to what is asked first about each company, by the same way as a visitor's question."""
        from .sofia_company import Company
        for p in self.packs:
            name = p.company_title() or self.profile.company
            for q in (f"What does {name} make?", f"How can I contact {name}?", f"Which certificates does {name} have?", f"What is the price of a product of {name}?"):
                said = Company(self.profile, self.packs, [], self.learned).answer(q)
                yield from said.sentences if said else ()
        for p in self.packs if products else ():
            from .knowledge import Pack
            name = p.company_title() or self.profile.company
            for ask in ("Which modules does {} have?", "Which countries does {} serve?", "Is there a demo of {}?", "Is there a trial of {}?", "What does {} stand for?", "Who runs {}?", "Where is {}?", "Who owns {}?"):
                said = Company(self.profile, self.packs, [], self.learned).answer(ask.format(name))
                yield from said.sentences if said else ()
            for product in (x for x in p.by if x != "company"):
                for ask in ("What is the shelf life of the {}?", "What is the {}?", "What sizes does the {} come in?", "How do I store the {}?", "Is the {} sterile?", "How is the {} packed?", "What is the {} made of?", "Is there a trial of the {}?", "Is there a demo of the {}?"):
                    said = Company(self.profile, self.packs, [], self.learned).answer(ask.format(Pack.title(product)))
                    yield from said.sentences if said else ()
        if products and self.parts:
            from .sofia_manner import lines
            yield from lines(self.parts)
        from .talks import sentences
        for single in (False, True) if products else ():  # what the papers explain, in the wording that she says first; single facts last
            for p in self.packs[::-1]:
                for t in p.talks.all:
                    if t.id.startswith("fact-") == single:
                        ways = t.ways(self.profile.id)
                        yield from sentences(ways[sum(map(ord, self.profile.id)) % len(ways)])

    def sayable(self, said):
        """An answer is said whole or not at all: the sentence that is missing could be the one that limits the others."""
        if not self.can or self.can(said.sentences):
            return said.sentences
        if len(said.sentences) == 1 and said.sentences[0].startswith("Do you mean ") and self.can((WHICH,)):  # put together of two names: no recording can have that
            return (WHICH,)
        return ("busy_live",)

    def stream(self, request, question, history, own=None):
        """Her answer, sentence by sentence. `own` comes only from a page that knows the parts of SOFIA_INTERACTION. True: the page has a line of its own for this and only asks
        whether he speaks of himself. Two words more may come then, for the page and not for her voice: "himself" before an answer to that, "yours" when it is none."""
        if not self.parts or own is None:
            yield from self._stream(request, question, history)
            return
        from .sofia_manner import Manner
        him = Manner(self.parts, history, self.profile, self.packs, self.can and (lambda s: self.can(s, quiet=True)))
        meant = him.meant(question)
        if him.danger(question):
            yield "crisis_live"
            return
        if said := him.answer(question):
            yield from ("himself", *said)
            return
        if own:
            yield "yours"
            return
        first = True
        for s in self._stream(request, meant, [(him.meant(q), him.as_written(a)) for q, a in history], him):
            if s in FACTS or s.endswith("_live"):
                heard = him.heard(question) if first and s in ("unsure_live", "safe_live") else ()
                yield from ("himself", *heard) if heard else (s,)
                return
            yield from him.aloud(s, first)
            first = False

    def _stream(self, request, question, history, him=None):
        company = None
        if self.packs:
            from .sofia_company import UNSURE, Company
            if not Company.final(question):
                company = Company(self.profile, self.packs, history, self.learned, self.can)
        block = guard(question)
        if company and company.asked(question) and (said := company.answer(question)):
            yield from self.sayable(said)
            return
        if block:
            yield block
            return
        exact = direct(question, history)
        if exact and not (company and exact == "unsure_live"):
            yield exact  # Authored facts and checked arithmetic, never generated prose.
            return
        if not getattr(request, "model", True):
            said = company and (company.answer(question) or company.rest(question))
            yield from self.sayable(said) if said else ("unsure_live",)
            return
        if self.reference is None:
            self.reference = request.embed(list(FACTS.values()))
        vector = request.embed([question])[0]
        ranked = sorted((sum(a*b for a, b in zip(vector, row)), key)
                        for key, row in zip(FACTS, self.reference))
        score, key = ranked[-1]
        if score >= .82 and score - ranked[-2][0] > .045:
            yield key
            return
        if company and (said := company.answer(question)):
            yield from self.sayable(said)
            return
        if SITE.search(norm(question)) or (company and (exact or UNSURE.search(norm(question)))):
            yield "unsure_live"
            return
        remaining, count, asked = 45, 0, False
        for sentence in request.generate(question, history):
            line = checked(sentence)
            if line and company:
                line = company.brain.guard(line)
            if not line or len(line.split()) > remaining or him and not him.fits(line, asked):
                break
            asked = asked or "?" in line
            yield line
            remaining -= len(line.split())
            count += 1
            if count == 2 or remaining < 2:
                return
        if not count:
            yield "unsure_live"


class Speaker:
    def __init__(self, folder):
        from .sofia_voice import Voice
        from .sofia_motion import FaceMotion
        self.voice = Voice(Path(folder))
        # Share the full five refinement steps with the recorded voice, even for one word.
        self.face = FaceMotion()
        self.lips = self.aligner()

    tongues = False  # SOFIA_INTERACTION has the part "languages"

    @staticmethod
    def tongue_of(text):
        from .sofia_tongues import tongue_of
        return tongue_of(text)

    def in_tongue(self, text, tongue):
        """Spanish or Hindi in the same voice, with the times of its words."""
        from .sofia_tongues import Lips, aloud
        lips = self.__dict__.setdefault("others", {})
        lips.setdefault(tongue, None)
        speed = self.voice.settings.speed
        try:
            for self.voice.settings.speed in (speed, .88, .98):  # another pace can help where the times were not found
                lips[tongue] = lips[tongue] or Lips(tongue)
                pcm, rate = self.voice.render(aloud(text, tongue), tongue)
                track = lips[tongue].track(pcm, rate, text)
                if track:
                    return pcm, rate, track
                lips[tongue] = None
        finally:
            self.voice.settings.speed = speed
        raise ValueError("Alignment unavailable")

    @staticmethod
    def aligner():
        from .sofia_lips import LipTimes
        lips = LipTimes(str(LEXICON))
        lips.sounds.update(ai="EY1 AY1".split(), maths="M AE1 TH S".split())
        return lips

    def segment(self, request, text):
        """On an alignment failure, synthesize shorter phrases, keeping audio and word times together."""
        request.check()
        pcm, rate = self.voice.render(text)
        request.check()
        track = self.lips.track(pcm, rate, text)
        if track and [item["text"] for item in track["words"]] == self.lips.words(text):
            return pcm, rate, track
        # Changing the acoustic pacing can rescue a short phrase that the
        # decoder couldn't align. Always measure the newly spoken take.
        request.check()
        original = self.voice.settings.speed
        try:
            self.voice.settings.speed = .83
            pcm, rate = self.voice.render(text)
        finally:
            self.voice.settings.speed = original
        request.check()
        track = self.lips.track(pcm, rate, text)
        if track and [w["text"] for w in track["words"]] == self.lips.words(text):
            return pcm, rate, track
        words = text.split()
        if len(words) < 6:
            self.lips = self.aligner()
            raise ValueError("Alignment unavailable")
        import numpy as np
        middle = len(words) // 2
        split = min(range(3, len(words)-2), key=lambda j: abs(j-middle) - 3*words[j-1].endswith(","))
        left, rate, track = self.segment(request, " ".join(words[:split]))
        right, _, tail = self.segment(request, " ".join(words[split:]))
        for k in ("words", "phones"):
            for part in tail[k]:
                for field in ("start", "end"):
                    part[field] = round(part[field] + len(left)/rate, 4)
            track[k].extend(tail[k])
        return np.concatenate([left, right]), rate, track

    def render(self, request, text, company=False):
        import soundfile as sf
        request.check()
        tongue = self.tongues and self.tongue_of(text)
        if tongue and tongue != "en":
            pcm, rate, track = self.in_tongue(text, tongue)
        elif company:  # the caption stays as written, the voice reads codes and numbers out
            from .sofia_company import captioned, parts
            pieces = parts(text)
            pcm, rate, track = self.segment(request, " ".join(say for _, say in pieces))
            track = captioned(track, pieces, self.lips.words)
        else:
            pcm, rate, track = self.segment(request, text)
        request.check()
        audio = io.BytesIO()
        sf.write(audio, pcm, rate, format="WAV", subtype="PCM_16")
        motion = self.face.live_sentence(pcm, rate)
        request.check()
        return {"text": text, "audio": base64.b64encode(audio.getvalue()).decode("ascii"),
                "track": track, "motion": motion, **({"tongue": tongue} if tongue and tongue != "en" else {})}
