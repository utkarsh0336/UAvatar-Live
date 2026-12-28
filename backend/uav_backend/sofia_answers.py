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


class Cancelled(Exception):
    pass


class Request:
    def __init__(self, base, stopped=lambda: False):
        url = urlsplit(base)
        if url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1", "ollama", "sofia-ollama"):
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
        messages = [{"role": "system", "content": PROMPT}]
        for turn in history[-8:]:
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
    def __init__(self):
        self.reference = None

    def stream(self, request, question, history):
        block = guard(question)
        if block:
            yield block
            return
        exact = direct(question, history)
        if exact:
            yield exact  # Authored facts and checked arithmetic, never generated prose.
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
        if SITE.search(norm(question)):
            yield "unsure_live"
            return
        remaining, count = 45, 0
        for sentence in request.generate(question, history):
            line = checked(sentence)
            if not line or len(line.split()) > remaining:
                break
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
        # Same speaker and tempo as the prepared clips, fewer refinement steps on CPU.
        self.voice.settings.num_steps = 3
        self.face = FaceMotion()
        self.lips = self.aligner()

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
        self.lips = self.aligner()
        words = text.split()
        if len(words) < 6:
            # One fresh alignment attempt, with a clean decoder.
            track = self.lips.track(pcm, rate, text)
            if not track or [w["text"] for w in track["words"]] != self.lips.words(text):
                self.lips = self.aligner()
                raise ValueError("Alignment unavailable")
            return pcm, rate, track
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

    def render(self, request, text):
        import soundfile as sf
        request.check()
        pcm, rate, track = self.segment(request, text)
        request.check()
        audio = io.BytesIO()
        sf.write(audio, pcm, rate, format="WAV", subtype="PCM_16")
        motion = self.face.sentence(pcm, rate)
        request.check()
        return {"text": text, "audio": base64.b64encode(audio.getvalue()).decode("ascii"),
                "track": track, "motion": motion}
