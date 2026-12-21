"""A stopped turn must not start shared CPU inference once a prior turn frees it."""
import threading
import unittest
from unittest.mock import Mock

from uav_backend.speech import KokoroTTS, WhisperSTT


class CpuCancellationTests(unittest.TestCase):
    def wait_cancelled(self, model, call):
        turn = threading.Event()
        done = threading.Event()
        entered = threading.Event()
        results = []
        def run():
            entered.set()
            try:
                results.append(call(turn))
            finally:
                done.set()
        with model.lock:
            t = threading.Thread(target=run, daemon=True)
            t.start()
            self.assertTrue(entered.wait(1))
            self.assertFalse(done.wait(0.05))
            turn.set()
            self.assertTrue(done.wait(1), "waiting turn did not yield while the CPU was busy")
        t.join(1)
        self.assertFalse(t.is_alive())
        return results[0]

    def test_interrupted_tts_never_starts_queued_synthesis(self):
        tts = KokoroTTS.__new__(KokoroTTS)
        tts.lock = threading.Lock()
        tts.k = Mock()
        audio, _ = self.wait_cancelled(tts, lambda cancel: tts.synthesize_cancelable("Queued reply.", cancel))
        self.assertEqual(audio.size, 0)
        tts.k.create.assert_not_called()

    def test_discarded_stt_never_starts_queued_decode(self):
        stt = WhisperSTT.__new__(WhisperSTT)
        stt.lock = threading.Lock()
        stt.model = Mock()
        tr = self.wait_cancelled(stt, lambda cancel: stt.transcribe_cancelable(bytes(16000), 16000, cancel))
        self.assertEqual(tr.text, "")
        stt.model.transcribe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
