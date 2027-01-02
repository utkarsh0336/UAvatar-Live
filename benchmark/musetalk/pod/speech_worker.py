"""GPU speech worker for the Live Video Call pod: the SAME English-only Whisper base.en and Kokoro v1.0 (af_heart) the
backend uses, run on the GPU, served on 127.0.0.1:<port> (reached only through the backend's SSH tunnel).

It reuses uav_backend.speech (WhisperSTT, KokoroTTS, STT prompt, term fixes) so transcripts and voice match the CPU
path exactly; only the device changes (CUDA float16 for Whisper, CUDAExecutionProvider for Kokoro).
--languages small puts a Whisper of many languages beside it (MIT): with "languages" in H the ear of that connection chooses between English and Hindi.
--ear large-v3-turbo takes the larger Whisper instead (MIT); if it is missing or does not start on the card, base.en is used.

Framing (both directions): <u32 len><u8 type> payload
  client -> worker   S <u32 id> PCM16 LE mono 16 kHz          transcribe
                     U <u32 line> PCM16                         the caller's sound while he still speaks (when H said "ahead"); no answer.
                                                                Another number begins a new line of his
                     R <u32 id> <u32 line> <u32 bytes> PCM16    transcribe the first bytes of that line and the sound that comes with this
                     K <u32 id> JSON {"text": ...}              synthesize
                     H <u32 id> JSON {"hints","voice","languages"}   optional, first on a connection: names that may be said, the
                                                                voice, and whether he may speak another language, for every later request on it. Never logged
                     I <u32 line> <u32 rev>                     what is understood so far of the line that U brings (when H said "partials"). Only the
                                                                newest question is answered, and S and R of every connection go before it
                     P <json>                                   ping (echoed, plus "device": cuda|cpu and "ear")
  worker -> client   T <u32 id> JSON {"text","avg_logprob","compression_ratio","no_speech_prob","ms"}, with "language" when it may choose
                     W <u32 id> <u32 sample_rate> <f32 ms> PCM16 LE mono
                     H <u32 id> JSON {"voice","ahead":true}     the voice that is used now; "partials": true when it answers I,
                                                                "languages": true when it can choose; "tongues": other languages for which it has voices
                     i JSON {"line","rev","text","stable","to","words"}   a guess (uav_backend/interim.py): `stable` characters at its beginning are sure, `to` samples
                                                                were heard, `words` [[word, how sure], ...] of the newest ones. Or {"line","rev","error"}. Never logged
                     X <u32 id> JSON {"error": ...}
One connection per use (the backend opens one for STT and one for TTS); requests on a connection are served in order.

  python speech_worker.py --backend-src /workspace/uav-mt/backend --models /workspace/uav-mt/speech-models --port 8792
  python speech_worker.py ... --cpu        (local rehearsal on CPU)
"""
from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import threading
import time
from pathlib import Path

import numpy as np


DEVICE = "unknown"  # set in main(); reported in ping replies
EAR = "base.en"
WIDE, WIDE_EAR = None, ""  # the ear of many languages (--languages), and which one it is
MOST_HINTS = 400  # characters
MOST_SOUND = 32000 * 60  # bytes: a minute

def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def rx(c: socket.socket, n: int) -> bytes:
    b = bytearray()
    while len(b) < n:
        x = c.recv(n - len(b))
        if not x:
            raise ConnectionError("closed")
        b += x
    return bytes(b)


def tx(c: socket.socket, lock: threading.Lock, typ: bytes, payload: bytes) -> None:
    with lock:
        c.sendall(struct.pack("<I", len(payload) + 1) + typ + payload)


def speaker(tts, voice: str):
    """voice -> what says a sentence with it. "mix:am_michael=0.7,am_fenrir=0.3" is the voice kokoro-best of uav_backend/voice_choice.py."""
    if voice.startswith("mix:"):
        from uav_backend.voice_choice import Mixed, parts_of
        parts = parts_of(voice)
        if not set(parts) <= set(tts.k.get_voices()):
            raise ValueError("no such voice")
        return Mixed(tts, parts).make
    if voice and voice not in tts.k.get_voices():
        raise ValueError("no such voice")
    return (lambda text, **pace: tts.synthesize_styled(text, voice=voice, **pace)) if voice else (lambda text, **pace: tts.synthesize_styled(text, **pace))


class Guesses:
    """Of one connection: what is understood of a line that still goes on. In a thread of its own, so that the sound comes in meanwhile and the next look hears it."""

    def __init__(self, stt, answer):
        self.stt, self.answer = stt, answer
        self.asked, self.working = None, False
        self.lock = threading.Lock()
        self.line, self.rolling = None, None

    def ask(self, line: int, rev: int, sound) -> None:
        """`sound()`: every sample of the line until now, PCM16."""
        with self.lock:
            self.asked = line, rev, sound  # the one before is forgotten, if nobody has begun with it
            if self.working:
                return
            self.working = True
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        from uav_backend.interim import Rolling, one_line
        while True:
            with self.lock:
                if self.asked is None:
                    self.working = False
                    return
                (line, rev, sound), self.asked = self.asked, None
            said = {"line": line, "rev": rev}
            try:
                until = time.perf_counter() + 1.0
                while getattr(self.stt, "lock", None) and self.stt.lock.locked() and time.perf_counter() < until:
                    time.sleep(0.003)  # the last ear is at work: it goes first
                if line != self.line:
                    self.line, self.rolling = line, Rolling((lambda look: lambda x: look(x.astype(np.float32) / 32768))(one_line(self.stt)))
                heard = np.frombuffer(sound(), "<i2")
                text, stable, words = self.rolling.look(heard)
                said.update(text=text, stable=stable, to=len(heard), words=[[w[0], w[2]] for w in words])
            except Exception as e:  # noqa: BLE001  report, keep serving
                said["error"] = f"{type(e).__name__}: {str(e)[:200]}"
            try:
                self.answer(json.dumps(said).encode())
            except OSError:
                return


def guesses(stt) -> bool:
    """A bundle without interim.py, or an ear without partial(): then the greeting does not offer it."""
    try:
        from uav_backend.interim import one_line  # noqa: F401
    except ImportError:
        return False
    return hasattr(stt, "partial")


def serve(c: socket.socket, stt, tts) -> None:
    lock = threading.Lock()
    guess = Guesses(stt, lambda body: tx(c, lock, b"i", body))
    hints, voice, say, line, sound, ear = "", "", speaker(tts, ""), None, bytearray(), stt  # of this connection
    try:
        while True:
            n = struct.unpack("<I", rx(c, 4))[0]
            body = rx(c, n)
            typ, p = body[:1], body[1:]
            if typ == b"P":
                try:
                    body = json.loads(p or b"{}")
                except ValueError:
                    body = {}
                body["device"], body["ear"] = DEVICE, EAR
                if WIDE_EAR:
                    body["languages_ear"] = WIDE_EAR
                tx(c, lock, b"P", json.dumps(body).encode())
                continue
            rid = struct.unpack("<I", p[:4])[0]
            if typ == b"U":
                if rid != line:
                    line, sound = rid, bytearray()
                if len(sound) < MOST_SOUND:
                    sound += p[4:]
                continue
            if typ == b"I":
                guess.ask(rid, struct.unpack("<I", p[4:8])[0], (lambda s: lambda: bytes(s))(sound if rid == line else bytearray()))
                continue
            try:
                t0 = time.perf_counter()
                if typ in (b"S", b"R"):
                    said = p[4:]
                    if typ == b"R":
                        of, n = struct.unpack("<II", said[:8])
                        if of != line or len(sound) < n:
                            raise ValueError("this sound is not here")
                        said = bytes(sound[:n]) + said[8:]
                    tr = ear.transcribe(said, 16000, **({"hints": hints} if hints else {}))
                    out = {"text": tr.text, "avg_logprob": tr.avg_logprob, "compression_ratio": tr.compression_ratio,
                           "no_speech_prob": tr.no_speech_prob, "ms": round((time.perf_counter() - t0) * 1000, 1), **({"language": tr.language} if getattr(tr, "language", "") else {})}
                    tx(c, lock, b"T", struct.pack("<I", rid) + json.dumps(out).encode())
                elif typ == b"K":
                    said = json.loads(p[4:])
                    audio = say(said["text"], **({"rate_scale": float(said["pace"])} if said.get("pace") else {}))[0]  # only within speech.Style.PACE, else an error
                    ms = (time.perf_counter() - t0) * 1000
                    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
                    tx(c, lock, b"W", struct.pack("<IIf", rid, int(tts.sample_rate), ms) + pcm)
                elif typ == b"H":
                    said = json.loads(p[4:])
                    want = str(said.get("voice") or "")
                    say = speaker(tts, want)
                    hints, voice = str(said.get("hints") or "")[:MOST_HINTS], want
                    if said.get("languages") and WIDE is not None:
                        from uav_backend.speech import TwoEars
                        ear = guess.stt = TwoEars(stt, WIDE)
                    tx(c, lock, b"H", struct.pack("<I", rid) + json.dumps({"voice": voice or tts.voice, "ahead": True, "paces": True, **({"partials": True} if guesses(stt) else {}), **({"languages": True} if ear is not stt else {}),
                                                                                        **({"tongues": ["es"]} if "ef_dora" in (tts.k.get_voices() if hasattr(getattr(tts, "k", None), "get_voices") else ()) else {})}).encode())
                else:
                    raise ValueError(f"unknown request type {typ!r}")
            except Exception as e:  # noqa: BLE001  report, keep serving
                tx(c, lock, b"X", struct.pack("<I", rid) + json.dumps({"error": str(e)[:300]}).encode())
    except (ConnectionError, OSError):
        pass
    finally:
        c.close()


def gpu_ear(make, whisper: Path, ear: str):
    """The chosen Whisper on the card, else base.en. -> (stt, its name)"""
    if ear != "base.en":
        try:
            stt = make(str(whisper / ear), "cuda", "float16")
            if stt.device == "cuda":  # WhisperSTT falls to the processor by itself: too slow there for the large one
                return stt, ear
            why = "it did not start on the card"
        except Exception as e:  # noqa: BLE001  a missing or broken model
            why = type(e).__name__
        log(f"ear {ear} not used ({why}); base.en instead")
    return make(str(whisper / "base.en"), "cuda", "float16"), "base.en"


def many_languages(make, folder: Path, device: str):
    """The ear of many languages, or None: then the greeting does not offer it, and every line is heard as English."""
    try:
        stt = make(str(folder), device, "int8" if device == "cpu" else "float16", escalate_dir="")
        if stt.device != device:
            raise RuntimeError("it did not start on the card")
        stt.hears(np.zeros(16000, np.float32))
        return stt
    except Exception as e:  # noqa: BLE001  a missing or broken model
        log(f"languages not offered: {type(e).__name__}: {str(e)[:120]}")
        return None


def languages_ear(make, whisper: Path, want: str, device: str, same=None):
    """The wished ear of many languages, else the small one. `same`: it is loaded already as the usual ear. -> (stt or None, its name)"""
    for name in dict.fromkeys((want, "small")):
        if same is not None and name == want:
            return same, name
        if (stt := many_languages(make, whisper / name, device)) is not None:
            return stt, name
    return None, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend-src", required=True, type=Path, help="dir containing the uav_backend package")
    ap.add_argument("--models", required=True, type=Path, help="dir with whisper/base.en and kokoro/{onnx,voices}")
    ap.add_argument("--port", type=int, default=8792)
    ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--ear", choices=("base.en", "large-v3-turbo"), default="base.en", help="folder in whisper/; on the card only")
    ap.add_argument("--languages", choices=("", "small", "large-v3-turbo"), default="", help="folder in whisper/ with a model of many languages; small is taken when the larger one is missing or does not start")
    ap.add_argument("--cpu", action="store_true", help="rehearsal on CPU (no GPU)")
    args = ap.parse_args()
    sys.path.insert(0, str(args.backend_src.resolve()))
    from uav_backend.speech import KokoroTTS, WhisperSTT  # same classes as the backend

    global DEVICE, EAR, WIDE, WIDE_EAR
    t0 = time.time()
    m = args.models.resolve()
    if args.cpu:
        stt = WhisperSTT(str(m / "whisper" / "base.en"), "cpu", "int8")
        tts = KokoroTTS(str(m / "kokoro" / "kokoro-v1.0.onnx"), str(m / "kokoro" / "voices-v1.0.bin"), args.voice)
    else:
        import onnxruntime as ort
        from kokoro_onnx import Kokoro

        if hasattr(ort, "preload_dlls"):  # use the CUDA/cuDNN libraries shipped with the image's torch wheels
            ort.preload_dlls()

        stt, EAR = gpu_ear(WhisperSTT, m / "whisper", args.ear)
        tts = KokoroTTS.__new__(KokoroTTS)  # same class, GPU session
        sess = ort.InferenceSession(str(m / "kokoro" / "kokoro-v1.0.onnx"),
                                    providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
        log("kokoro providers:", sess.get_providers())
        if sess.get_providers()[0] != "CUDAExecutionProvider":  # never report GPU while running Kokoro on CPU
            raise SystemExit("KOKORO_NOT_ON_GPU: " + str(sess.get_providers()))
        log("whisper device:", stt.model.model.device if hasattr(stt, "model") else "cuda (requested)")
        tts.k, tts.voice, tts.speed, tts.lock = Kokoro.from_session(sess, str(m / "kokoro" / "voices-v1.0.bin")), \
            args.voice, 1.0, threading.Lock()
    if args.languages:
        WIDE, WIDE_EAR = languages_ear(WhisperSTT, m / "whisper", args.languages, "cpu" if args.cpu else "cuda", stt if EAR == args.languages else None)
    t1 = time.time()
    stt.warm()
    tts.warm()
    for s in ("Hi there, I'm Nancy.", "Sure, I can help with that."):  # settle kernels for short first chunks
        tts.synthesize(s)
    DEVICE = "cpu" if args.cpu else "cuda"
    log(f"speech models loaded {t1 - t0:.1f}s, warm {time.time() - t1:.1f}s, ear={EAR}, device={'cpu' if args.cpu else 'cuda'}")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", args.port))
    srv.listen(4)
    log(f"SPEECH READY port {args.port}")
    while True:
        c, _ = srv.accept()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=serve, args=(c, stt, tts), daemon=True).start()


if __name__ == "__main__":
    raise SystemExit(main())
