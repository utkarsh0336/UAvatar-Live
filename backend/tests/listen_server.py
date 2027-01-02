"""The real server with UAV_INTERACTION=all, and stand-ins for everything that is rented, for frontend/scripts/verify-interaction.mjs: does he listen while the caller speaks, and stop at once?

    UAV_INTERACTION=all SAID=<folder> FACE=<folder> python -m tests.listen_server <port> <dist> <seconds of a call>

What is real: the server, its voice detector, the rolling ear's book-keeping (interim.py), the rules for clauses, the messages. What is made up, and may be quicker or slower than the real one:
  the ear     it knows the sentences of SAID (words.json: [word, second of its end]; <name>.wav) and finds by correlation where in them a sound lies. One look takes EAR_S (0.12 s), the last hearing 0.25 s
  the voice   pieces of SAID/av*.wav, as long as the words need; TONE=1: a steady tone, to see how loud it is at each moment
  the face    the face server of late_face_server.py with pictures of a made-up person: FACE/listens/*.jpg there and back, FACE/speaks/*.jpg for the lips, which do not fit the words.
              POINTS=1: with FACE/points.json, as index.json of real clips would have it (session/steer.ts)
EARS=card: the ears are the real ones, on the graphics card of this computer (nothing else may use it then).
With FACE_PORT (and SPEECH_PORT) in the environment the face (the ear and the voice) are those of a real card behind these ports of this computer, and only the caller and the language model are made up.
Hebrew and Spanish: the made-up voice also says the Spanish answer; for Hebrew there is none, as on this computer, so the answer stands in writing.
No model, no network, no GPU. SAID and FACE are private folders, never in git.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import wave
from dataclasses import replace
from pathlib import Path

import numpy as np

from uav_backend.config import load_settings
from uav_backend.conversation import Conversation
from uav_backend.live_provider import StaticLiveProvider
from uav_backend.llm import FixtureLLM
from uav_backend.server import App, serve
from uav_backend.language import kind
from uav_backend.speech import Transcript

from . import late_face_server as late
from .visitors_server import visitor

SAID = Path(os.environ["SAID"])


def sound(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768, w.getframerate()


def low(x: np.ndarray, rate: int) -> np.ndarray:
    """4 kHz, enough to know a sound again."""
    n, k = int(len(x) * 4000 / rate), rate // 4000
    return np.interp(np.arange(n) * rate / 4000, np.arange(len(x)), np.convolve(x, np.ones(k) / k, "same")).astype(np.float32)


def tongue(text: str) -> str:
    return "he" if any("\u05d0" <= c <= "\u05ea" for c in text) else kind(text)[:2] if kind(text)[:2] in ("es", "hi") else "en"


REPLIES = {"en": "I see what you mean. Let us look at both of them, one after the other. The first one is quick, and the second one needs a few days. Which one is more important to you?",
           "es": "Entiendo. Veamos las dos cosas, una después de la otra. Primero el pedido y después la entrega. ¿Cuál es más importante para usted?",
           "hi": "Theek hai. Dono cheezein ek ek karke dekhte hain. Pehle order, phir delivery. Aapke liye kya zyada zaroori hai?",
           "he": "מובן. אפשר לעבור על שני הדברים, אחד אחרי השני. קודם ההזמנה ואחר כך המשלוח. מה חשוב יותר כרגע?"}
if os.environ.get("LONG") == "1":  # every written answer but the welcome is as long as one can be: more than a small screen has room for. Only its text is a stand-in
    LONG = {"he": "מובן. אפשר לעבור על הדברים לפי הסדר. " + " ".join(f"{n}: כדאי לבדוק מה הוזמן, מתי זה אושר ומי מקבל את המשלוח של Norvelo Devices ב-12:30." for n in ("הדבר הראשון", "הדבר השני", "הדבר השלישי", "הדבר הרביעי", "הדבר החמישי")) + " מה חשוב יותר כרגע?",
            "es": "Entiendo. Veamos las cosas por orden. " + " ".join(f"{n}: conviene revisar qué se pidió, cuándo se aprobó y quién recibe la entrega de Norvelo Devices a las 12:30." for n in ("Lo primero", "Lo segundo", "Lo tercero", "Lo cuarto", "Lo quinto")) + " ¿Qué es más importante ahora?"}
    said_short = Conversation.with_language
    Conversation.with_language = lambda self, turn, obj: {**o, "text": LONG[o["lang"]]} if (o := said_short(self, turn, obj)).get("written") and turn.fallback != "local_greeting" and o["lang"] in LONG else o


class Mind(FixtureLLM):
    """Answers in the language of the last line of the caller, always the same."""

    def stream(self, messages, cancel, stats):
        self.reply = REPLIES[tongue(next((m.content if hasattr(m, "content") else m["content"] for m in reversed(messages) if (m.role if hasattr(m, "role") else m["role"]) == "user"), ""))]
        return super().stream(messages, cancel, stats)


class Ear:
    names = "languages" in os.environ.get("UAV_INTERACTION", "") or os.environ.get("UAV_INTERACTION") == "all"  # as the real one: only then it says which language it was
    LOOK_S = float(os.environ.get("EAR_S", "0.12"))

    def __init__(self):
        self.words = json.loads((SAID / "words.json").read_text("utf-8"))
        self.known = {name: low(*sound(SAID / f"{name}.wav")) for name in self.words}

    def warm(self):
        pass

    def find(self, x: np.ndarray) -> list[tuple[str, float, float]]:
        """Where does the end of this sound lie in one of the sentences? Then the words up to there are known."""
        loud = np.flatnonzero(np.abs(x) > max(0.012, 0.15 * float(np.abs(x).max(initial=0))))
        if len(loud) < 200:
            return []
        end, piece = loud[-1] + 1, x[max(loud[0], loud[-1] - 2000):loud[-1] + 1]
        best = (0.0, "", 0)
        for name, whole in self.known.items():
            a = np.concatenate([np.zeros(len(piece), np.float32), whole, np.zeros(len(piece), np.float32)])
            n = 1 << int(np.ceil(np.log2(len(a) + len(piece))))
            c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(piece, n)), n)[: len(a) - len(piece)]
            e = np.sqrt(np.maximum(np.convolve(a * a, np.ones(len(piece)), "valid")[: len(c)], 1e-6))
            c = c / e / max(1e-6, float(np.linalg.norm(piece)))
            at = int(np.argmax(c))
            best = max(best, (float(c[at]), name, at))
        if best[0] < 0.45:
            return []
        begin = (best[2] - end) / 4000  # the second of the sentence at which this sound begins; below 0: a silence before it
        until = best[2] / 4000
        return [(w, s - begin, 0.93) for w, s in self.words[best[1]] if s > begin + 0.05 and s <= until + 0.06]

    def partial(self, pcm: np.ndarray):
        time.sleep(self.LOOK_S)
        return self.find(low(pcm, 16000))

    def glance(self, pcm: np.ndarray):
        time.sleep(0.05)
        return " ".join(w for w, *_ in self.find(low(pcm, 16000))), -0.1

    def transcribe(self, pcm, rate):
        time.sleep(0.25)
        x = low(np.frombuffer(pcm, "<i2").astype(np.float32) / 32768 if isinstance(pcm, bytes) else pcm, rate)
        parts, step = [], 4000 * 2  # a long line has pauses: piece by piece, and each word once
        for to in [*range(step, len(x), step), len(x)]:
            parts = max(parts, self.find(x[:to]), key=len)
        text = " ".join(w for w, *_ in parts)
        return Transcript(text, language=tongue(text) if self.names else "")


def ears():
    """EARS=card: base.en and whisper small on the graphics card of this computer, as a call would have them. Else the made-up ear."""
    if os.environ.get("EARS") != "card":
        return Ear()
    from uav_backend.speech import WhisperSTT, both_languages
    s = load_settings(Path("none"))
    quick = WhisperSTT(s.whisper_model_dir, "cuda", "float16", escalate_dir="")
    if quick.device != "cuda":
        raise SystemExit("EARS=card: no graphics card for the ear")
    both = both_languages(quick, s.whisper_languages_dir)
    both.warm()
    return both


class Voice:
    sample_rate = 24000

    def __init__(self):
        self.all, self.n = np.concatenate([sound(f)[0] for f in sorted(SAID.glob("av*.wav"))]), 0

    def warm(self):
        pass

    def synthesize(self, text: str) -> np.ndarray:
        n = int(24000 * 0.065 * len(text))
        if os.environ.get("TONE") == "1":
            return (0.12 * np.sin(np.arange(n) * 2 * np.pi * 300 / 24000)).astype(np.float32)
        time.sleep(0.12)
        self.n = (self.n + 7919 * 24) % len(self.all)
        return np.resize(np.roll(self.all, -self.n), n).copy()


class House(App):
    def voice_in(self, avatar: str, tongue: str):
        return self.tts if tongue == "es" and os.environ.get("MUTE_ES") != "1" else None


PICTURES = Path(os.environ.get("FACE", "none"))


class Face(late.Face):
    POINTS = json.loads((PICTURES / "points.json").read_text()) if os.environ.get("POINTS") == "1" else None
    LISTENS = [f.read_bytes() for f in sorted((PICTURES / "listens").glob("*.jpg"))]

    def send(self, typ: bytes, body: bytes) -> None:
        if typ == b"M" and self.POINTS and (m := json.loads(body)).get("type") in ("hello", "avatar"):
            body = json.dumps({**m, "points": self.POINTS}).encode()
        super().send(typ, body)

    def listening(self) -> None:
        at, k, all_ = time.perf_counter(), 0, self.LISTENS + self.LISTENS[-2:0:-1]
        try:
            while self.alive:
                at += 1 / 25
                if not self.seen:
                    self.picture(0, 0, k, all_[k % len(all_)])
                    k += 1
                time.sleep(max(0, at - time.perf_counter()))
        except OSError:
            pass


class Lips:
    def __init__(self, folder: Path):
        files = [f.read_bytes() for f in sorted(folder.glob("*.jpg"))]
        self.all = files + files[-2:0:-1]

    def __getitem__(self, k: int) -> bytes:
        return self.all[k % len(self.all)]


def main() -> None:
    port, dist, seconds = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])
    face, speech = int(os.environ.get("FACE_PORT") or 0), int(os.environ.get("SPEECH_PORT") or 0) or None
    if not face:
        late.SPEAKS, late.DRAWS_S = Lips(PICTURES / "speaks"), 0.35
        face = late.open_port(Face)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        (Path(d) / "spm").mkdir()
        (Path(d) / "spm" / "cards.json").write_text((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"), "utf-8")
        app = House(replace(load_settings(Path("none")), port=port, knowledge="spm", knowledge_dir=d, static_dir=dist, media_dir="", trust_proxy=True, public_calls=os.environ.get("ROOM") != "1", public_call_s=seconds,  # ROOM: the other call screen, for whoever has the code
                         
                          visitors_file=str(Path(d) / "visitors.json"), llm_provider="fixture", sales_nancy=False), ears(), Voice(),
                  llm=Mind(0.3, 0))
        if app.visitors:
            app.visitors.gap_s = 0
        app.live_provider = StaticLiveProvider(face, speech, label="rehearsal")
        srv = serve(app.settings, app, {f"http://127.0.0.1:{port + n}" for n in range(2)})
        visitor(port + 1, port, "203.0.113.1")
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print("ready", app.settings.interaction, flush=True)
        sys.stdin.read()
        srv.shutdown()


if __name__ == "__main__":
    main()
