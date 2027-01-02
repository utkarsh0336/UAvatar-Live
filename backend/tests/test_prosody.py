"""How a person speaks just now against his own last seconds (prosody.py). Made sounds whose truth is known, and voices that lie on this computer (Kokoro, Windows): no microphone, no card."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

import numpy as np

from uav_backend.config import MODELS
from uav_backend.prosody import Ear, Tone

RATE = 16000
PAGE = Path(__file__).resolve().parents[2] / "frontend/src/session/clauses.js"


def voice(seconds=3.0, pitch=140.0, loud=.1, syllables=4.0, end=0.0, seed=1):
    """A made voice: harmonics with a little melody, in syllables. `end`: so many half tones up (or down) in its last third of a second."""
    t = np.arange(int(seconds * RATE)) / RATE
    tones = .7 * np.sin(2 * np.pi * .45 * t + seed) + end * np.clip((t - (seconds - .35)) / .35, 0, 1)
    phase = 2 * np.pi * np.cumsum(pitch * 2 ** (tones / 12)) / RATE
    x = sum(np.sin(k * phase) / k ** 1.2 for k in range(1, 12))
    wave_ = .12 + .88 * np.abs(np.sin(np.pi * syllables * t)) ** .7
    wave_[-int(.35 * RATE):] = .9  # the last syllable is a long one
    return (x / np.abs(x).max() * wave_ * loud).astype(np.float32)


def quiet(seconds, level=.0015, seed=5):
    return np.random.default_rng(seed).normal(0, level, int(seconds * RATE)).astype(np.float32)


def hear(*sounds, noise=.0015, ear=None, packet=640):
    ear, x = ear or Ear(), np.concatenate(sounds)
    x = x + quiet(len(x) / RATE, noise)[:len(x)]
    for i in range(0, len(x), packet):
        ear.feed(x[i:i + packet])
    return ear.tone()


class Made(unittest.TestCase):
    def test_as_usual_is_nothing(self):
        t = hear(quiet(.5), voice(4))
        for x in (t.loud, t.pitch, t.pace):
            self.assertLess(abs(x), .25, t)

    def test_louder_higher_and_their_opposites(self):
        for more, name in ((dict(loud=.25), "loud"), (dict(pitch=185), "pitch")):
            self.assertGreater(getattr(hear(quiet(.5), voice(4), voice(.8, **more)), name), .4, name)
        for less, name in ((dict(loud=.035), "loud"), (dict(pitch=108), "pitch")):
            self.assertLess(getattr(hear(quiet(.5), voice(4), voice(.8, **less)), name), -.4, name)

    def test_loud_is_not_high_and_high_is_not_loud(self):
        self.assertLess(abs(hear(quiet(.5), voice(4), voice(.8, loud=.25)).pitch), .2)
        self.assertLess(abs(hear(quiet(.5), voice(4), voice(.8, pitch=185)).loud), .25)

    def test_faster_and_slower(self):
        self.assertGreater(hear(quiet(.5), voice(6, syllables=3.5), voice(1.6, syllables=6.5)).pace, .25)
        self.assertLess(hear(quiet(.5), voice(6, syllables=5.5), voice(1.6, syllables=2.5)).pace, -.25)

    def test_the_end_goes_up_or_down(self):
        for pitch in (100, 140, 210, 260):
            for end, least, most in ((4, .4, 1), (-4, -1, -.4), (0, -.35, .35)):
                t = hear(quiet(.5), voice(3, pitch=pitch, end=end), quiet(.2))
                self.assertIsNotNone(t.rising)
                self.assertTrue(least <= t.rising <= most, (pitch, end, t))

    def test_noise_of_a_room_changes_little(self):
        for level in (.002, .006, .012):  # the last one is only about 15 dB under the voice
            up = hear(quiet(1, level), voice(4), voice(.8, pitch=185), noise=level)
            self.assertGreater(up.pitch, .4, level)
            end = hear(quiet(1, level), voice(3, end=4), noise=level)
            self.assertTrue(end.rising is None or end.rising > .3, (level, end))

    def test_noise_silence_and_too_little_say_nothing(self):
        for sound in (quiet(4, .05), np.zeros(4 * RATE, np.float32), voice(.4)):
            self.assertEqual(hear(sound, noise=0), Tone())
        self.assertEqual(Ear().tone(), Tone())

    def test_a_question_long_ago_is_no_end(self):
        self.assertIsNone(hear(quiet(.5), voice(3, end=4), quiet(1.5)).rising)

    def test_what_is_usual_goes_on_over_the_lines(self):
        ear = Ear()
        hear(quiet(.5), voice(4), ear=ear)
        ear.begins()
        self.assertGreater(hear(voice(.8, pitch=185), ear=ear).pitch, .4)

    def test_it_is_always_within_its_bounds_and_the_packets_do_not_matter(self):
        x = np.concatenate([quiet(.5), voice(3), voice(1, pitch=300, loud=.9, end=9)])
        found = [hear(x, packet=n) for n in (640, 333, 1600, 48000)]
        self.assertEqual(len(set(map(str, found))), 1)
        self.assertTrue(all(-1 <= y <= 1 for y in (found[0].loud, found[0].pitch, found[0].pace, found[0].rising)))

    def test_it_costs_less_than_two_milliseconds_for_a_tenth_of_a_second(self):
        ear, x = Ear(), np.concatenate([quiet(.5), voice(9)])
        hear(x, ear=ear)
        took = []
        for i in range(60):
            part = x[i * 1600:i * 1600 + 1600]
            t = time.perf_counter()
            ear.feed(part)
            ear.tone()
            took.append((time.perf_counter() - t) * 1000)
        print(f"\nprosody: {sorted(took)[30]:.2f} ms (p50), {sorted(took)[57]:.2f} ms (p95) for 100 ms of sound")
        self.assertLess(sorted(took)[30], 2)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_page_hears_the_same(self):
        sounds = [np.concatenate([quiet(.5), voice(3)] + [voice(.9, **x)]) for x in (dict(pitch=185), dict(loud=.3), dict(syllables=7), dict(end=5), dict(end=-5, loud=.03))]
        with tempfile.TemporaryDirectory() as folder:
            for i, x in enumerate(sounds):
                x.astype("<f4").tofile(Path(folder) / f"{i}.f32")
            code = (f"import {{Ear}} from {json.dumps(PAGE.as_uri())}; import {{readFileSync}} from 'node:fs'; const out=[];"
                    f"for (let i=0;i<{len(sounds)};i++){{const b=readFileSync(process.argv[1]+'/'+i+'.f32'); const x=new Float32Array(b.buffer.slice(b.byteOffset,b.byteOffset+b.length)); const e=new Ear();"
                    "for(let k=0;k<x.length;k+=640)e.feed(x.subarray(k,k+640)); out.push(e.tone());} console.log(JSON.stringify(out));")
            page = json.loads(subprocess.run(["node", "--input-type=module", "-e", code, folder], capture_output=True, text=True, check=True).stdout)
        for x, there in zip(sounds, page):
            ear = Ear()
            for i in range(0, len(x), 640):
                ear.feed(x[i:i + 640])
            here = ear.tone()
            for name in ("loud", "pitch", "pace", "rising"):
                a, b = getattr(here, name), there[name]
                self.assertTrue(a is b is None or abs(a - b) < 1e-6, (name, a, b))


def other(x, factor):
    """The same voice higher and faster (or lower and slower)."""
    return np.interp(np.arange(0, len(x) - 1, factor), np.arange(len(x)), x).astype(np.float32)


class Voices(unittest.TestCase):
    """Real melodies. What is known here is only how the same voice was changed."""

    def check(self, x, who):
        x = x / np.abs(x).max() * .3
        part = x[-int(2.3 * RATE):-int(1.3 * RATE)]  # from the middle: at the very end these voices only creak
        usual = hear(quiet(.5), x, part)
        higher, lower = hear(quiet(.5), x, other(part, 1.3)), hear(quiet(.5), x, other(part, .78))
        self.assertGreater(higher.pitch, usual.pitch + .25, (who, usual, higher))
        self.assertLess(lower.pitch, usual.pitch - .25, (who, usual, lower))
        self.assertGreater(hear(quiet(.5), x, part * 3).loud, usual.loud + .4, who)
        self.assertLess(hear(quiet(.5), x, part / 3).loud, usual.loud - .4, who)

    @unittest.skipUnless((MODELS / "kokoro" / "kokoro-v1.0.onnx").is_file(), "the voice is not on this computer")
    def test_voices_of_kokoro(self):
        os.environ.setdefault("KOKORO_CPU_THREADS", "6")
        from uav_backend.speech import KokoroTTS
        tts = KokoroTTS(str(MODELS / "kokoro" / "kokoro-v1.0.onnx"), str(MODELS / "kokoro" / "voices-v1.0.bin"))
        for who in ("af_heart", "am_michael", "bm_george"):
            def say(text):
                a, rate = tts.k.create(text, voice=who, lang="en-us")
                return np.interp(np.arange(0, len(a) - 1, rate / RATE), np.arange(len(a)), a).astype(np.float32)
            self.check(say("We put the boxes into the small room, and in the evening somebody takes them to the office."), who)

    @unittest.skipUnless(sys.platform == "win32", "only on Windows")
    def test_voices_of_windows(self):
        with tempfile.TemporaryDirectory() as folder:
            script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                      "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono'); $i = 0; "
                      "foreach ($v in $s.GetInstalledVoices()) { if ($v.VoiceInfo.Culture.Name -like 'en*') { $s.SelectVoice($v.VoiceInfo.Name); $s.SetOutputToWaveFile(\"$env:SPOKEN\\$i.wav\", $f); "
                      "$s.Speak('We put the boxes into the small room, and in the evening somebody takes them to the office.'); $s.SetOutputToNull(); $i++ } }")
            done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env={**os.environ, "SPOKEN": folder}, capture_output=True, timeout=60)
            files = sorted(Path(folder).glob("*.wav"))
            if done.returncode or not files:
                self.skipTest("no voice of Windows here")
            for f in files:
                with wave.open(str(f)) as w:
                    x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
                self.check(x[np.flatnonzero(np.abs(x) > .01)[0]:np.flatnonzero(np.abs(x) > .01)[-1]], f.name)
