"""UAV_INTERACTION in the call of Nancy and Jarvis: the switch, the rolling ear, words over the answer, pauses (docs/STRICT_INTERACTION.md, L01, L02, L04 to L07).
The person speaks by a script and the ear is a stand-in (tests/talking.py), so this is the logic. The real ear with real sounds: tests/turns_by_ear.py. The live picture: not here."""
import importlib.util
import json
import socket
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tests.talking import RATE, Ear, Said, Talk, said
from uav_backend.config import PARTS, Settings, load_settings, parts_of
from uav_backend.interaction import ONLY_STOP, Interaction, heard_of, numbers_of, words_over
from uav_backend.interim import OldWorker, Rolling, RollingEar
from uav_backend.patience import MAYBE, OPEN, WHOLE, Habit, hindi, patience, wait
from uav_backend.remote_speech import RemoteSTT
from uav_backend.speech import Word

ORDER = said(.5, "we got the order but delivery is a big problem for all of us here")
ANSWER = ("The Brisk syringe has a shelf life of four years.", "It is packed in a blister.", "You can keep it in a dry room.")


def worker():
    """The program at the GPU, as it is today."""
    spec = importlib.util.spec_from_file_location("speech_worker", Path(__file__).resolve().parents[2] / "benchmark/musetalk/pod/speech_worker.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def together(talk, cases):
    """Talks at the speed of a call, several at once: they only wait."""
    with ThreadPoolExecutor(8) as pool:
        return list(zip(cases, pool.map(talk, cases)))


class Switch(unittest.TestCase):
    def test_a_list_of_parts(self):
        self.assertEqual(parts_of("X", ""), ())
        for off in ("0", "off", "None", " "):
            self.assertEqual(parts_of("X", off), ())
        self.assertEqual(parts_of("X", "stop, listen"), ("listen", "stop"))
        self.assertEqual(parts_of("X", "all"), PARTS)
        with self.assertRaisesRegex(ValueError, "UAV_INTERACTION.*'lisen'"):
            parts_of("UAV_INTERACTION", "lisen")

    def test_from_the_settings_file(self):
        with tempfile.TemporaryDirectory() as folder:
            off = load_settings(Path(folder) / "none")
            (Path(folder) / "env").write_text("UAV_INTERACTION=listen,stop\nSOFIA_INTERACTION=all\n")
            on = load_settings(Path(folder) / "env")
        self.assertEqual((off.interaction, off.sofia_interaction, off.reactions, off.interaction_log), ((), (), False, False))
        self.assertNotIn("interaction", off.describe())
        self.assertEqual((on.interaction, on.sofia_interaction), (("listen", "stop"), PARTS))
        self.assertTrue(on.reactions, "listen brings the reactions along")

    def test_the_first_message(self):
        self.assertNotIn("interaction", Talk().ready)
        t = Talk(("listen", "pause"), hms={"eitan-1": "/api/hm/eitan-1.wav"})
        self.assertEqual(t.ready["interaction"], {"v": 2, "session_id": t.conv.reactions_id, "parts": ["listen", "pause"], "hm": {"eitan-1": "/api/hm/eitan-1.wav"}})
        self.assertEqual(t.ready["reactions"]["session_id"], t.conv.reactions_id)
        t.over()
        t = Talk(("stop",), hms={"eitan-1": "/api/hm/eitan-1.wav"})
        self.assertNotIn("hm", t.ready["interaction"])
        self.assertNotIn("reactions", t.ready, "only listen brings them along")
        t.over()

    def test_only_what_both_can_do(self):
        for page, can in (({"type": "interaction", "v": 2, "parts": ["stop", "fly"]}, {"stop"}), ({"type": "interaction", "v": 1, "parts": ["stop"]}, None), ({"type": "interaction", "v": 2}, None),
                          ({"type": "interaction", "v": 2, "parts": []}, None), (False, None)):
            t = Talk(("listen", "stop"), page=page)
            self.assertEqual(set(t.conv.inter.parts) if t.conv.inter else None, can, page)
            t.over()

    def test_a_page_switches_on_nothing_that_it_was_not_offered(self):
        t = Talk(("stop",), [])
        self.assertNotIn("reactions", t.ready)
        t.conv.on_message({"type": "reactions", "v": 1})
        reacts = t.conv.reacts
        t.over()
        self.assertIsNone(reacts)

    def test_an_old_page_is_served_as_before(self):
        """All that goes to it after the first message, for the same talk."""
        def talk(parts):
            t = Talk(parts, said(.5, "what is the shelf life of the brisk syringe"), page=False, live=True)
            t.goes(4.5)
            self.assertTrue(t.until(lambda: t.when("_sounds") and t.conv.turn is None, 8))
            t.over()
            return [m for _, m in t.page.log[1:] if m["type"] != "metrics"]
        self.assertEqual(talk(()), talk(("listen", "stop", "pause")))


class TheRollingEar(unittest.TestCase):
    def rolling(self, looks):
        looks = iter(looks)
        return Rolling(lambda x: next(looks))

    def test_a_word_is_sure_when_it_was_heard_twice_or_clearly(self):
        r = self.rolling([[Word("We", .2, .5), Word("go", .4, .3)], [Word("We", .2, .5), Word("got", .5, .5), Word("the", .6, .4)], [Word("We", .2, .5), Word("got", .5, .5), Word("the", .6, .5), Word("odor", 1, .95)],
                          [Word("We", .2, .5), Word("got", .5, .5), Word("the", .6, .5), Word("order.", 1, .95)]])
        second = np.zeros(RATE, np.float32)
        self.assertEqual(r.look(second[:8000])[:2], ("We go", 0))
        self.assertEqual(r.look(second[:10400])[:2], ("We got the", 2))
        self.assertEqual(r.look(np.zeros(17000, np.float32))[:2], ("We got the odor", 10), "the last word may still change")
        self.assertEqual(r.look(np.zeros(20000, np.float32))[:2], ("We got the order.", 17))

    def test_a_long_line_never_costs_more_than_some_seconds(self):
        script = said(0, " ".join(f"w{n}" for n in range(200)))
        seen = []

        def partial(x):
            seen.append(len(x) / RATE)
            begin = now - len(x) / RATE
            return [Word(s.text, s.end - begin, .95) for s in script if begin - .01 <= s.begin and s.end <= now]
        r = Rolling(partial)
        for k in range(3, 300):
            now = k * .2
            text, stable, _ = r.look(np.zeros(int(now * RATE), np.float32))
        self.assertLessEqual(max(seen), 7.3)
        self.assertEqual(text.split(), [s.text for s in script if s.end <= now], "no word is lost and none comes twice")
        self.assertGreater(stable, len(text) - 6)

    def test_sixty_seconds_without_a_sure_word_do_not_grow(self):
        seen = []
        r = Rolling(lambda x: seen.append(len(x) / RATE) or [Word("noise", len(x) / RATE, .1)])
        for k in range(1, 300):
            r.partial = lambda x, k=k: seen.append(len(x) / RATE) or [Word(f"x{k}", len(x) / RATE, .1)]
            r.look(np.zeros(int(k * .2 * RATE), np.float32))
        self.assertLessEqual(max(seen), 10.1)

    def test_only_the_newest_sound_is_asked(self):
        heard, sound, told = [], [0], []

        class Slow:
            ready = True

            def look(self, line, rev, x):
                time.sleep(.12)
                heard.append(len(x))
                return "a", 0, [], len(x)

            def close(self):
                pass
        ear = RollingEar(Slow(), lambda: (1, np.zeros(sound[0], np.float32)), told.append, lambda *_: None, again_s=.02)
        begun = time.monotonic()
        for _ in range(30):
            sound[0] += 320
            ear.more()
            time.sleep(.02)
        time.sleep(.3)
        ear.close()
        self.assertLessEqual(len(heard), (time.monotonic() - begun) / .12 + 1)
        self.assertEqual(heard, sorted(set(heard)))
        self.assertEqual([g.rev for g in told], list(range(1, len(told) + 1)))

    def test_one_late_answer_of_the_ear_at_the_gpu_does_not_take_it_away(self):
        """The owner's call of 2 January 2027: the first look timed out as the video began, and the slow ear of the computer guessed for the whole call."""
        class Far:
            def __init__(self, faults):
                self.faults, self.ready, self.opened = faults, False, 0

            def open(self):
                self.ready, self.opened = True, self.opened + 1

            def look(self, line, rev, x):
                if self.faults:
                    raise self.faults.pop(0)
                return "stop", 4, [("stop", .9)], len(x)

            def close(self):
                pass

        def guesses(faults):
            told, lines, sound, far = [], [], [0], Far(faults)
            ear = RollingEar(far, lambda: (1, np.zeros(sound[0], np.float32)), told.append, lines.append, again_s=.02)
            for _ in range(12):
                sound[0] += 640
                ear.more()
                time.sleep(.02)
            time.sleep(.1)
            still = ear.ear is far
            ear.close()
            return still, len(told), far.opened, lines
        late = lambda: TimeoutError("timed out")  # noqa: E731
        still, told, opened, lines = guesses([late(), late()])
        self.assertTrue(still and told, lines)
        self.assertEqual((opened, sum("asked again" in x for x in lines)), (3, 2), "the line is opened anew each time")
        self.assertFalse(guesses([late(), late(), late()])[0], "three in a row: it is gone")
        self.assertFalse(guesses([RuntimeError("the ear broke")])[0], "a fault of the ear itself is no late answer")

    def test_a_fault_ends_the_guesses_and_nothing_else(self):
        t = Talk(("listen",), said(.5, "what is the shelf life of the brisk syringe"), live=True)
        t.ear.partial = lambda x: 1 / 0
        t.goes(4.5)
        self.assertTrue(t.until(lambda: t.when("_sounds")))
        self.assertTrue(any("no guesses" in x for x in t.lines))
        t.over()

    def test_the_last_ear_goes_first(self):
        t = Talk(("listen",), said(.5, "we got the order"), live=True, last_slow=.5)
        t.goes(2.2)
        begun = .5 + 4 * .3 + .13
        self.assertFalse([end for _, end in t.ear.looks if begun + .06 < end < begun + .5], "no look while the last ear of this computer is at work")
        t.over()


class L01L02(unittest.TestCase):
    def test_he_is_answered_while_he_speaks(self):
        t = Talk(("listen",), ORDER)
        t.goes(4.7)  # he still speaks
        self.assertEqual([m["state"] for m in t.sent("hearing")], ["begins"])
        self.assertLess(t.when("hearing")[0] - .5, .15, "three windows of 32 ms after his first sound")
        shown = t.sent("reaction")
        self.assertIn("focused", [m["reaction"] for m in shown])
        clear = next(s.end for s in ORDER if s.text == "problem")
        at = t.when("reaction", reaction="focused")[-1]
        self.assertLess(at, .5 + 14 * .3, "before he has finished")
        self.assertLess(at - clear, .8)
        for m in shown:
            self.assertEqual(m["line"], 1)
            self.assertLessEqual(m["stable"], t.conv.line_samples)
        self.assertFalse(t.sent("caption", "_audio", "metrics", "mood"), "a guess moves the face and nothing else")
        self.assertFalse(t.conv.history)
        self.assertFalse([x for x in t.lines if "order" in x or "delivery" in x], "no word of his in the log")
        t.over()

    def test_a_guess_that_was_wrong_is_taken_back(self):
        script = said(.5, "we got the order yesterday and then we went home with all of it")
        script[3].before = ((99, "order"),)
        script = said(.5, "my father died his hair blue and it looks great to me and to everybody")
        script[3:4] = [Said("last", script[3].begin, script[3].end, before=())]
        t = Talk(("listen",), script)
        t.ear.script[2].before = ()
        t.goes(1.8)
        first = [m["reaction"] for m in t.sent("reaction")]
        self.assertIn("soft_concern", first)
        t.ear.script = said(.5, "my father tied his hair with a blue band and it looks great to me and everybody")
        t.goes(3)
        self.assertTrue(t.sent("reaction_off"))
        self.assertEqual(t.sent("reaction_off")[0]["line"], 1)
        t.over()

    def test_noise_takes_everything_back(self):
        t = Talk(("listen",), [], noise=((.5, 1.4),), live=True)
        t.goes(2.6)
        self.assertEqual([m["state"] for m in t.sent("hearing")], ["begins", "pause", "dropped"])
        t.over()

    def test_mute_in_the_middle(self):
        t = Talk(("listen",), ORDER)
        t.goes(2)
        t.conv.on_message({"type": "mic", "enabled": False})
        self.assertEqual(t.sent("hearing")[-1]["state"], "dropped")
        t.conv.on_message({"type": "mic", "enabled": True})
        t.goes(3)
        self.assertEqual([m["state"] for m in t.sent("hearing")][-1], "begins")
        self.assertEqual(t.sent("hearing")[-1]["line"], 2)
        t.over()

    def test_the_numbers_of_the_lines_and_samples(self):
        t = Talk(("listen",), said(.5, "hello there", 6.0, "i have a question about the brisk syringe"), live=True)  # after his answer to the hello, which is not always equally long
        t.goes(10.1)
        begins = [m for m in t.sent("hearing") if m["state"] == "begins"]
        self.assertEqual([m["line"] for m in begins], [1, 2])
        for m, want in zip(begins, (.5, 7.1)):
            self.assertAlmostEqual(m["at"] / RATE, want, delta=.1)
        t.over()


class L04L07(unittest.TestCase):
    """Nothing is said into his pauses, and a question does not wait longer than today."""

    def pauses(self, first, second, silent, parts=("listen", "stop", "pause")):
        script = said(.5, first, silent, second)
        t = Talk(parts, script, live=True)
        goes_on = next(s.begin for s in script if s.text == second.split()[0] and s.begin > .5 + silent)
        t.goes(script[-1].end + 3.6)
        t.until(lambda: t.when("_sounds"))
        into = [x for x in t.when("_sounds") if x < script[-1].end]
        last = [m["text"] for m in t.sent("caption") if m["speaker"] == "user" and m["final"]]
        t.over()
        return into, last, t, goes_on

    def test_short_pauses(self):
        for silent, (into, heard, t, _) in together(lambda silent: self.pauses("I want to know about", "the brisk syringe please", silent), (.3, .5, .7, .9)):
            self.assertFalse(into, silent)
            self.assertEqual(heard[-1:], ["I want to know about the brisk syringe please"], silent)
            self.assertEqual({m["line"] for m in t.sent("hearing")}, {1}, "one line, however long he thinks in it")

    def test_after_the_endpoint_it_is_still_his_line(self):
        into, heard, t, goes_on = self.pauses("we got the order but", "the delivery is a problem", 1.5)
        self.assertFalse(into)
        self.assertEqual(heard[-1:], ["we got the order but the delivery is a problem"])
        self.assertEqual([m["state"] for m in t.sent("hearing")], ["begins", "pause", "goes_on", "pause", "ends"])
        self.assertTrue(t.conv.inter.habit.pauses)

    def test_mixed_language(self):
        for (first, second), (into, heard, t, _) in together(lambda x: self.pauses(*x, 1.2), (("humein order mil gaya lekin", "delivery late hai"), ("mujhe brisk syringe ke baare mein", "janna hai"), ("matlab woh", "price kya hai"))):
            self.assertFalse(into, first)
            self.assertEqual(heard[-1:], [f"{first} {second}"])

    def test_a_whole_question_waits_no_longer(self):
        def waits(case):
            line, parts = case
            t = Talk(parts, said(.5, line), live=True)
            end = t.ear.script[-1].end
            t.goes(end + 1.6)
            t.over()
            return t.when("_sounds")[0] - end if t.when("_sounds") else 99
        found = dict(together(waits, [(line, parts) for line in ("what is the shelf life of the brisk syringe?", "who are you?", "thank you very much.") for parts in ((), ("listen", "stop", "pause"))]))
        for (line, parts), seconds in found.items():
            self.assertLess(seconds, 1.0, (line, parts))
            self.assertLess(seconds, found[line, ()] + .15, (line, parts))

    def test_he_does_not_wait_for_ever(self):
        t = Talk(("listen", "pause"), said(.5, "the thing is that i want to know about the"), live=True)
        end = t.ear.script[-1].end
        t.goes(end + 4)
        self.assertTrue(t.when("_sounds"))
        self.assertLess(t.when("_sounds")[0] - end, 3.5)
        t.over()


class Waiting(unittest.TestCase):
    def test_hindi_and_mixed(self):
        for line in ("order mil gaya lekin", "mujhe brisk syringe ke baare mein", "humein aur", "main yeh jaanna chahta hoon ki", "matlab", "delivery ka", "haan woh"):
            self.assertEqual(hindi(line), OPEN, line)
        for line in ("iska price kya hai?", "aap kaun hain", "haan ji", "theek hai", "brisk syringe ki shelf life kitni hai", "mujhe price bataiye", "nahi", "delivery kab hogi"):
            self.assertEqual(hindi(line), WHOLE, line)
        for line in ("What is the price?", "I want to know about", "Tell me more."):
            self.assertIsNone(hindi(line), line)

    def test_english_as_before_when_nothing_else_is_known(self):
        for line in ("What is the shelf life?", "I want to know about", "I have a question.", "Yes.", "We got the order but", "We are a hospital in the north"):
            self.assertEqual(wait(line, patience(line)), patience(line), line)

    def test_his_voice(self):
        line, usual = "We are a hospital in the north", MAYBE
        self.assertLess(wait(line, usual, rising=-.8), usual)
        self.assertGreater(wait(line, usual, rising=.8), usual)
        for rising in (-1, 0, 1):
            self.assertEqual(wait("What is the price?", WHOLE, rising=rising), WHOLE)
            self.assertEqual(wait("I want to know about", OPEN, rising=rising), OPEN, "the words say it already")

    def test_his_habit(self):
        slow, quick = Habit(), Habit()
        for _ in range(4):
            slow.paused(1.1), quick.paused(.3)
        self.assertGreater(wait("We are a hospital", MAYBE, habit=slow), MAYBE)
        self.assertLess(wait("We are a hospital", MAYBE, habit=quick), MAYBE)
        self.assertLessEqual(wait("I want to know about the", OPEN, habit=slow), 3.2)
        self.assertEqual(wait("I want to know about the", OPEN, habit=quick), OPEN, "a thought that stops in the air gets its time")
        self.assertEqual(wait("What is the price?", WHOLE, habit=slow), WHOLE)
        once = Habit()
        once.cut(1.4)
        self.assertEqual(once.factor, 1.0, "one pause is no habit")
        once.cut(1.4)
        self.assertGreater(once.factor, 1.2)

    def test_what_he_was_asked(self):
        self.assertLess(wait("About fifty", MAYBE, asked="How many do you need?"), 1.0)
        self.assertEqual(wait("About fifty", MAYBE, asked="It is packed in a blister."), MAYBE)
        self.assertEqual(wait("It is for the", OPEN, asked="What is it for?"), OPEN)


class Harm(unittest.TestCase):
    """What a page or a strange sound could do to all other calls (a review on 2 January 2027)."""

    def test_many_soft_messages_are_one_thread(self):
        t = Talk(("listen", "stop"), [])
        turn = t.speaks("The brisk syringe has a shelf life of four years.")
        before = threading.active_count()
        for n in range(300):
            t.conv.on_message({"type": "soft", "turn_id": turn.turn_id, "at": n})
        self.assertLessEqual(threading.active_count(), before + 1)
        self.assertTrue(t.until(lambda: t.sent("loud")), "he is loud again, once")
        time.sleep(.1)
        self.assertEqual(len(t.sent("loud")), 1)
        t.conv.on_message({"type": "soft", "turn_id": turn.turn_id, "at": 9})
        self.assertTrue(t.until(lambda: len(t.sent("loud")) == 2), "and the next sound has its own")
        t.over()

    def test_a_long_hum_takes_no_time(self):
        for line in ("m" * 299 + "x", "m" * 200 + " so", "h" * 300, "uh " * 120 + "x", "o" * 250 + "h?", "haan " * 90 + "x", "no " * 150, "a b " * 90):
            began = time.perf_counter()
            words_over([(line, .9)], .6, True)
            self.assertLess(time.perf_counter() - began, .05, line[:12])
        self.assertEqual(words_over([("mmmmmmmmmmmmmm", .9)], .6, True), "small")

    def test_what_is_no_message_is_left_out(self):
        t = Talk((), [])
        said = [b"[1]", b"7", b'"bye"', b"null", b"{", b'{"type":"playback","turn_id":[1]}', b'{"type":"playback","event":"started","turn_id":{}}', b'{"type":"avatar_stats","turn_id":[2]}',
                b'{"type":"playback","turn_id":1,"event":"started","wait_ms":"x"}', b'{"type":"ping"}']
        t.page.recv = lambda: (1, said.pop(0)) if said else (_ for _ in ()).throw(OSError("over"))
        t.conv.run()
        self.assertFalse(said, "all of them were read, and the call went on")

    def test_the_log_has_a_limit(self):
        t, lines = Talk(("stop",), [], settings=Settings(interaction_log=True)), []
        t.conv.log = lines.append
        for _ in range(2100):
            t.conv.on_message({"type": "measured", "line": 1})
        t.over()
        self.assertEqual(len(lines), 2000)


class WordsOver(unittest.TestCase):
    """The judging alone. The guesses are what base.en really wrote of spoken and made sounds."""
    SAY = " ".join(ANSWER)

    def judged(self, words, seconds=.5, over=False, **more):
        return words_over([(w.rstrip("0123456789."), float("." + w.rsplit(".", 1)[1])) if "." in w else (w, .9) for w in words.split()], seconds, over, self.SAY, **more)

    def test_one_word_and_then_silence(self):
        """"Actually ...", "How ...": of a single word the small ear is never sure, but it writes the same one at each look. Numbers of made-up voices."""
        for word, sure, seconds, over, again, want in (
                ("Actually", .5, .7, False, 0, ""), ("Actually", .5, .7, False, 2, "stop"), ("But", .46, .4, True, 2, "stop"), ("How?", .15, .4, True, 1, "stop"), ("price", .47, .5, False, 2, "stop"),
                ("How?", .1, .5, False, 3, ""), ("God", .82, .35, False, 1, ""), ("10", .6, .5, True, 4, ""), ("Amen", .77, .5, False, 3, ""), ("Emma", .5, .6, True, 3, "none"), ("yeah", .9, .6, True, 3, "small")):
            self.assertEqual(words_over([(word, sure)], seconds, over, again=again), want, (word, again))

    def test_a_small_word_and_half_of_the_next(self):
        """Guesses of the ears for made-up voices that stopped him wrongly: "oh, really", "I see, okay", "oh, nice", "aha", "oh wow", "hmm"."""
        for words, more, want in (((("Oh,", .75), ("real", .66)), {}, ""), ((("I", .79), ("see", .97), ("you", .41)), {}, ""), ((("Oh,", .39), ("no.", .58)), {"before": ("oh", "no")}, ""), ((("No", .31),), {}, ""),
                                  ((("Oh", .69), ("well", .76)), {}, "small"), ((("IC", .73),), {}, "small"), ((("Tell", .57), ("me.", .99)), {}, ""), ((("No", .15), ("way.", .54)), {}, ""),
                                  ((("No,", .75), ("no.", .81)), {}, "stop"), ((("excuse", .35),), {}, "stop"), ((("one", .46), ("sec", .9)), {}, "stop"),
                                  ((("No", .5),), {}, "stop"), ((("No", .31),), {"before": ("no",)}, "stop"), ((("Oh", .6), ("no", .6), ("wait", .7)), {}, "stop"), ((("Okay,", .8), ("stop", .5)), {}, "stop"),
                                  ((("Yes,", .8), ("but", .7), ("how", .8)), {}, "stop"), ((("Tell", .57), ("me.", .99)), {"again": 1}, "stop"), ((("Oh", .7), ("price", .8)), {"before": ("oh", "price"), "again": 1}, "stop")):
            self.assertEqual(words_over(words, .5, **more), want, words)

    def test_stop_it_is_no_echo(self):
        """He says "it is packed in a blister": one word of two is no echo of his."""
        for line, want in (("Stop it", "stop"), ("He is packed in a", "echo"), ("is packed in a", "echo")):
            self.assertEqual(self.judged(line, .5), want, line)

    def test_a_word_that_begins_with_two_sounds(self):
        """"Stop it." was "stuff it" for both ears, and "price" "prize". No small word begins so."""
        for word, seconds, again, want in (("stuff", .25, 1, "stop"), ("step", .2, 1, "stop"), ("stuff", .2, 0, ""), ("prize", .3, 1, "stop"), ("stuff", .15, 1, ""), ("sure", .3, 1, "small"), ("so", .3, 1, ""), ("actually", .48, 1, "stop")):
            self.assertEqual(words_over([(word, .3)], seconds, again=again), want, (word, seconds, again))

    def test_what_the_rolling_ear_did_not_find_is_no_reason_at_the_end(self):
        """"Uh-huh" of a made-up voice: the last ear writes "Like her." and is as sure as of real words. The rolling ear had heard all of it and was never sure."""
        for text, looks, ms, stops in (("Like her.", 5, 500, False), ("Stop.", 5, 500, True), ("Jarvis, stop.", 5, 900, True), ("Stuff it.", 5, 600, True), ("How much?", 5, 600, True), ("What is the price of it?", 5, 1500, True), ("Like her.", 1, 500, True)):
            t = Talk(("stop",), [])
            turn = t.speaks("It comes in a box, and every syringe is packed alone.")
            t.conv.inter.looks = [(t.conv.lines_begun, .2 + n * .2, ("x",)) for n in range(looks)]
            t.conv.inter.over_ended(turn, text, "", (np.zeros(8000, np.float32), 0.0, ms, -20.0))
            self.assertEqual(turn.cancel.is_set(), stops, (text, looks, ms))
            t.over()

    def test_small_at_every_look_is_small_at_the_end(self):
        """"Haan haan" was "haan haan" for the rolling ear and "How high?" for the last one."""
        for text, stops in (("How high?", False), ("Stop.", True)):
            t = Talk(("stop",), [])
            turn = t.speaks("It comes in a box, and every syringe is packed alone.")
            t.conv.inter.looks = [(t.conv.lines_begun, .2 + n * .2, ("haan", "haan")) for n in range(5)]
            t.conv.inter.over_ended(turn, text, "", (np.zeros(8000, np.float32), 0.0, 500, -20.0))
            self.assertEqual(turn.cancel.is_set(), stops, text)
            t.over()

    def test_a_hindi_sentence_is_one(self):
        """"Mujhe gloves chahiye": of Hindi the ear is never as sure as of English, and his question was lost."""
        said = "\u092e\u0941\u091c\u0947 \u0917\u0932\u0935\u094d\u0938 \u091a\u093e\u0939\u093f\u090f"  # as the ear wrote it
        self.assertEqual(words_over(list(zip(said.split(), (.70, .61, .70))), 1.2, again=3), "stop")
        self.assertEqual(words_over(list(zip(said.split(), (.50, .41, .70))), 1.2, again=3), "")
        for text, stops in ((said, True), ("And I'm home.", False), ("Is it very late?", True)):
            t = Talk(("stop",), [])
            turn = t.speaks("It comes in a box, and every syringe is packed alone.")
            t.conv.inter.looks = [(t.conv.lines_begun, .2 + n * .2, ("x",)) for n in range(6)]
            t.conv.inter.over_ended(turn, text, "", (np.zeros(8000, np.float32), 0.0, 900, -20.0))
            self.assertEqual(turn.cancel.is_set(), stops, text)
            t.over()

    def test_actually_and_the_next_word(self):
        """"Actually, I meant the other one": the first word is never sure, and the next ones are."""
        words = (("Actually", .49), ("I", .58), ("meant", .6))
        self.assertEqual([words_over(words, *x) for x in ((.5, False), (.2, False))], ["", ""])
        self.assertEqual(words_over(words, .5, again=1), "stop")
        self.assertEqual(words_over((("Actually", .05), ("I", .58)), .5, again=1), "")

    def test_the_same_word_is_counted_by_time_and_not_by_looks(self):
        of = SimpleNamespace(looks=[])
        since = lambda at, *said: Interaction.since(of, 1, at, said)  # noqa: E731
        self.assertEqual([since(.2 + n * .02, "how")[0] for n in range(5)], [0, 0, 0, 0, 0])
        self.assertEqual(since(.4, "how"), (2, ("how",)))
        self.assertEqual(since(.45, "however")[0], 0, "another word")
        self.assertEqual(Interaction.since(of, 2, .5, ("how",)), (0, ()), "another sound")

    def test_a_card_is_woken_before_the_sound_is_confirmed(self):
        """Its first look after a rest takes up to 0.3 s. That look counts for nothing: it belongs to no line of his."""
        vad = SimpleNamespace(run=[(51200, -30.0)])
        call = SimpleNamespace(vad=vad, samples_in=52000, state="speaking", lines_begun=3, utter_start_sample=None, barge_hold=None, utterance=lambda a, b: np.zeros(b - a, np.float32))
        me = SimpleNamespace(conv=call, stop=True, quick=True, fast=True, rolling=SimpleNamespace(at=3, again_s=.1, rest=1.0))
        self.assertTrue(Interaction.may_begin(me))
        line, sound = Interaction._early(me)
        self.assertLess(line, 0)
        self.assertEqual(len(sound), 4800)
        self.assertIsNone(Interaction.guessed(me, SimpleNamespace(line=line)))
        me.rolling.at = line
        self.assertIsNone(Interaction._early(me), "once for each run of voice")
        vad.run.clear()
        self.assertFalse(Interaction.may_begin(me))
        vad.run.append((60000, -30.0))
        for name, no in (("stop", False), ("fast", False), ("quick", False)):
            self.assertFalse(Interaction.may_begin(SimpleNamespace(**{**vars(me), name: no})), name)

    def test_a_fast_ear_is_asked_earlier_and_more_often(self):
        for took, want in (([.03] * 4, True), ([.3] * 4, False), ([.03], False), ([.03, .03, .03, .9], True)):
            self.assertEqual(Interaction.fast.fget(SimpleNamespace(rolling=SimpleNamespace(took=took))), want)

    def test_the_name_before_stop_was_heard_wrong(self):
        self.assertEqual(words_over([("Jovis", .49), ("stop", .25)], .75), "stop")
        self.assertEqual(words_over([("Oh", .12), ("wait", .43)], .35), "", "this was written for \"oh wow\"")

    def test_stop(self):
        for words in ("Stop", "Wait", "No.67", "Hold on", "Okay stop", "Jarvis stop", "Excuse me", "ruko", "rukiye", "ek minute", "suno", "nahi nahi", "arre ruko", "\u0932\u0941\u0915\u094b\u090f.5", "\u091c\u0941\u0916\u094b\u090f.5"):  # the last two: "ruko" as the ear writes it for some voices
            self.assertEqual(self.judged(words, .25), "stop", words)
        self.assertNotEqual(self.judged("stop cock.9 is", .4), "", )
        self.assertEqual(self.judged("Stop", .1), "", "too short to know it")

    def test_a_real_sentence(self):
        for words in ("What about the.9", "Actually I have a", "Which size.9 do", "I do not understand", "Can you tell", "mujhe price batao"):
            self.assertEqual(self.judged(words), "stop", words)

    def test_i_am_listening(self):
        for words in ("Yeah", "Okay yes", "I see", "Right", "haan", "haan ji", "accha", "theek hai", "Mm hmm", "uh huh"):
            self.assertEqual(self.judged(words, .5, True), "small", words)
        self.assertEqual(self.judged("yes", .4, True, asks=True), "stop", "he was asked")

    def test_closed_lips_and_half_words(self):
        for words in ("Emma.60", "I'm.55", "my.06", "Am.45 I.95", "the.05", "mama.64", "Emma.32 Hemmett.22", "Oh.31 so.38"):
            self.assertNotEqual(self.judged(words, .5, True), "stop", words)
        self.assertEqual(self.judged("It's.53 my.69 main.05", .23), "")

    def test_his_echo(self):
        for words in ("It is packed in", "He.26 is packed in a", "shelf life of four", "You can keep it in a dr"):
            self.assertNotEqual(self.judged(words), "stop", words)
        self.assertEqual(self.judged("It is packed in a", 1.0, True), "echo")
        self.assertEqual(self.judged("Is it packed with a needle"), "stop")

    def test_only_stop(self):
        for line in ("stop", "wait a moment", "hold on please", "ruko", "ek minute", "okay stop", "bas"):
            self.assertTrue(ONLY_STOP.match(line), line)
        for line in ("wait what is the price", "no", "stop the delivery", "ruko price kya hai"):
            self.assertFalse(ONLY_STOP.match(line), line)


class Hush(unittest.TestCase):
    """The part "hush": silent at the first sure voice, and he goes on when it was nothing. Only by its own name."""

    def over(self, script, until=3.0, parts=("listen", "stop", "hush"), fallback=None, **more):
        t = Talk(parts, script, live=True, **more)
        turn = t.speaks(*ANSWER)
        turn.fallback = fallback
        t.goes(until)
        self.addCleanup(t.over)
        return t, turn

    def test_all_does_not_contain_it(self):
        self.assertEqual(parts_of("X", "all"), PARTS)
        self.assertEqual(parts_of("X", "all,hush"), (*PARTS, "hush"))
        self.assertEqual(parts_of("X", "stop,hush"), ("stop", "hush"))
        with self.assertRaisesRegex(ValueError, "stop"):
            parts_of("X", "listen,hush")  # nobody should think that it is on
        with self.assertRaisesRegex(ValueError, "hush"):
            parts_of("SOFIA_INTERACTION", "all,hush", ())
        with self.assertRaisesRegex(ValueError, "hush"):
            parts_of("X", "hus")

    def test_a_small_word_silences_him_and_he_goes_on(self):
        t, turn = self.over(said(1, "mm-hmm"))
        self.assertFalse(turn.cancel.is_set())
        hush, loud = t.when("hush"), t.when("loud")
        self.assertEqual((len(hush), len(loud)), (1, 1))
        self.assertLess(hush[0] - 1, .2)
        self.assertLess(loud[0] - hush[0], .7)
        self.assertAlmostEqual(turn.m["silent_s"], loud[0] - hush[0], delta=.1)

    def test_a_question_stops_him(self):
        t, turn = self.over(said(1, "what is the price of it and which sizes do you have"), until=2.2)
        self.assertTrue(turn.cancel.is_set())
        self.assertLess(t.when("hush")[0], t.when("interrupt")[0])
        self.assertEqual(t.when("loud"), [])

    def test_not_twice_within_a_second(self):
        t, turn = self.over([*said(1, "mm-hmm"), *said(1.9, "mm-hmm"), *said(4, "mm-hmm")], until=5)
        self.assertEqual(len(t.when("hush")), 2, t.when("hush"))

    def test_without_the_part(self):
        t, _ = self.over(said(1, "mm-hmm"), parts=("listen", "stop"))
        self.assertEqual(t.when("hush"), [])
        t, _ = self.over(said(1, "mm-hmm"), parts=("listen", "hush"))
        self.assertEqual(t.when("hush"), [], "it belongs to stop")

    def test_the_welcome_is_said(self):
        t, _ = self.over(said(.6, "hello"), until=1.6, fallback="local_greeting")
        self.assertEqual(t.when("hush"), [])

    def test_nobody_knows_what_it_was(self):
        """A short sound is over and was no word that the quick ear knows: he does not wait for the last ear (0.6 s more)."""
        for silent, voiced, soon in ((10, 15, True), (3, 15, False), (10, 60, False)):
            sent = []
            me = Interaction.__new__(Interaction)
            me.clock, me.hushed, me.soft, me.hush_from = time.perf_counter, (4, time.perf_counter()), 4, 0.0
            me.conv = SimpleNamespace(closed=False, barge_hold=(1, 2), vad=SimpleNamespace(silent_run=silent, utt_voiced=voiced), send=sent.append)
            turn = SimpleNamespace(turn_id=4, m={}, cancel=threading.Event())
            thread = threading.Thread(target=me._hush_ends, args=(turn, me.hushed), daemon=True)
            thread.start()
            thread.join(.3)
            self.assertEqual([m["type"] for m in sent], ["loud"] if soon else [], (silent, voiced))
            turn.cancel.set()
            thread.join(1)

    def test_what_was_heard_of_him(self):
        """The seconds of silence do not count as heard."""
        now = [10.0]
        me = Interaction.__new__(Interaction)
        me.clock, me.hushed = (lambda: now[0]), None
        turn = SimpleNamespace(turn_id=4, m={"playback_started": 8.0})
        self.assertEqual(me.played(turn), 2.0)
        me.hushed = (4, 10.0)
        now[0] = 11.0
        self.assertEqual(me.played(turn), 2.0, "he is silent")
        me.hushed, turn.m["silent_s"] = None, 1.0
        now[0] = 12.0
        self.assertEqual(me.played(turn), 3.0)


class L05L06(unittest.TestCase):
    def over(self, script, noise=(), until=3.0, sentences=ANSWER, parts=("listen", "stop"), fallback=None, **more):
        t = Talk(parts, script, noise=noise, live=True, **more)
        turn = t.speaks(*sentences)
        turn.fallback = fallback
        t.goes(until)
        self.addCleanup(t.over)
        return t, turn

    def test_a_question_stops_him_at_once(self):
        t, turn = self.over(said(1, "what is the price of it and which sizes do you have"), until=2.2)
        self.assertTrue(turn.cancel.is_set(), "he still speaks")
        self.assertLess(t.when("interrupt")[0] - 1, .6, "two words of 0.3 s")
        self.assertEqual([m["state"] for m in t.sent("hearing")][:1], ["begins"])
        self.assertLessEqual(t.when("hearing")[0], t.when("interrupt")[0])
        kinds = [m["type"] for _, m in t.page.log]
        self.assertLess(kinds.index("hearing"), kinds.index("interrupt"))
        self.assertNotIn("finish", kinds)

    def test_what_was_not_heard_is_not_remembered(self):
        t, turn = self.over(said(1, "wait i have a question about it"), until=2.5)
        kept = [m["content"] for m in t.conv.history if m["role"] == "assistant"]
        self.assertEqual(len(kept), 1)
        self.assertTrue(ANSWER[0].startswith(kept[0].removesuffix(" …")), kept)
        self.assertNotIn("blister", kept[0])

    def test_stop_and_then_silence(self):
        t, turn = self.over(said(1, "stop"), until=3.2)
        self.assertTrue(turn.cancel.is_set())
        self.assertLess(t.when("interrupt")[0] - 1, .4)
        self.assertFalse(t.when("_sounds"), "he says nothing to it, and listens")
        self.assertEqual(t.conv.state, "listening")

    def test_what_does_not_stop_him(self):
        cases = (("fan", [], ((1, 2.4),)), ("cough", [], ((1, 1.3),)), ("mm-hmm", said(1, "mm hmm"), ()), ("yes", said(1, "yeah okay"), ()), ("haan", said(1, "haan accha"), ()),
                                    ("echo", said(1, "shelf life of four years"), ()))
        for (name, _, _), (t, turn) in together(lambda c: self.over(c[1], c[2], until=3.4), cases):
            with self.subTest(name):
                self.assertFalse(turn.cancel.is_set())
                self.assertFalse(t.when("interrupt"), name)
                self.assertFalse(t.sent("hearing", "finish"), "the face goes on speaking")
                self.assertTrue(t.until(lambda: turn.m.get("barge_ignored")), name)

    def test_softer_and_loud_again(self):
        t = Talk(("stop",), [], noise=((1, 1.3),), live=True)
        turn = t.speaks(*ANSWER)
        t.goes(1.1)
        t.conv.on_message({"type": "soft", "turn_id": turn.turn_id, "at": 17000})
        t.goes(2.2)
        self.assertEqual([m["turn_id"] for m in t.sent("loud")], [turn.turn_id])
        t.conv.on_message({"type": "soft", "turn_id": turn.turn_id, "at": 40000})  # the page heard something that is no voice for the server
        t.goes(3.2)
        self.assertEqual(len(t.sent("loud")), 2)
        t.conv.on_message({"type": "soft", "turn_id": 99, "at": 40000})
        time.sleep(.7)
        self.assertEqual(len(t.sent("loud")), 2, "of another answer")
        t.over()

    def test_softer_and_then_stopped_is_not_loud(self):
        t = Talk(("stop",), said(1, "what about the price of it"), live=True)
        turn = t.speaks(*ANSWER)
        t.goes(1.1)
        t.conv.on_message({"type": "soft", "turn_id": turn.turn_id, "at": 17000})
        t.goes(2.6)
        self.assertTrue(t.when("interrupt"))
        self.assertFalse(t.sent("loud"))
        t.over()

    def test_the_welcome_says_that_he_is_an_ai(self):
        welcome = ("I am Jarvis, an AI avatar.", "How can I help you today?")
        t, turn = self.over(said(.4, "i want to know the price of it"), until=1.4, sentences=welcome, fallback="local_greeting")
        self.assertFalse(t.when("interrupt"), "the first sentence is said")  # it counts as said 0.15 s before its end (heard_of), at 1.46: an ear that looks often stops him there
        t.goes(3)
        self.assertTrue(t.until(lambda: turn.cancel.is_set()))
        t, turn = self.over(said(.4, "stop"), until=1.5, sentences=welcome, fallback="local_greeting")
        self.assertTrue(t.when("interrupt"))
        t, turn = self.over(said(.4, "hello good morning"), until=2.2, sentences=welcome, fallback="local_greeting")
        self.assertFalse(t.when("interrupt"))

    def test_a_face_that_hangs_costs_no_answer(self):
        t = Talk(("listen",), said(.5, "what is the shelf life of the brisk syringe?"), live=True)
        t.conv.inter._ask(lambda: time.sleep(9))
        t.goes(5)
        self.assertTrue(t.until(lambda: t.when("_sounds")))
        self.assertLess(t.when("_sounds")[0], 4.6)
        t.over()

    def test_an_old_worker_or_no_rolling_ear(self):
        """Then it is as before: he finishes the sentence."""
        t = Talk(("listen", "stop"), said(1, "what is the price of it and which sizes are there"), live=True)
        t.conv.inter.rolling.use(None)
        turn = t.speaks(*ANSWER)
        self.assertFalse(t.conv.inter.quick)
        t.goes(2.6)
        self.assertTrue(t.sent("finish"))
        t.over()

    def test_a_new_question_in_the_middle_is_answered(self):
        t, turn = self.over(said(1, "what sizes of the brisk syringe are there"), until=4.5)
        self.assertTrue(t.until(lambda: t.when("_sounds")))
        said_now = " ".join(m["text"] for m in t.sent("caption") if m["speaker"] == "avatar")
        self.assertIn("millilitres", said_now)
        self.assertEqual([m["text"] for m in t.sent("caption") if m["speaker"] == "user" and m["final"]], ["what sizes of the brisk syringe are there"])


class Memory(unittest.TestCase):
    def test_what_was_heard(self):
        at = [(0.0, "One two three four."), (2.0, "Five six seven eight."), (4.0, "Nine.")]
        self.assertEqual(heard_of(at, 5, 0), ("", 0))
        self.assertEqual(heard_of(at, 5, 1), ("One two", 0))
        self.assertEqual(heard_of(at, 5, 3), ("One two three four. Five six", 1))
        self.assertEqual(heard_of(at, 5, 9), ("One two three four. Five six seven eight. Nine.", 3))

    def test_the_brain_is_told_how_much(self):
        t = Talk(("stop",), said(4, "wait"), live=True)
        told = []
        t.conv.brain.cut = told.append
        t.speaks(*ANSWER)
        t.goes(5)
        self.assertEqual(told, [1])
        t.over()


class SmallSounds(unittest.TestCase):
    def call(self, line, pace=.3, **more):
        t = Talk(("listen", "pause"), said(.5, line, pace=pace), live=True, hms={"eitan-1": "/api/hm/eitan-1.wav", "nancy-1": "/api/hm/nancy-1.wav"}, **more)
        t.conv.inter.random.random = lambda: .9
        t.goes(t.ear.script[-1].end + 1)
        t.over()
        return t

    def test_only_in_a_gap_after_a_long_thought(self):
        line = "we have been looking for a new supplier for our hospital for a long time and the thing is that we need the"
        t = self.call(line)
        one, = t.sent("hm")
        end = t.ear.script[-1].end
        self.assertEqual((one["line"], one["sound"]), (1, "eitan-1"))
        self.assertTrue(.6 < one["at"] / RATE - end < 1.3, one)
        self.assertLess(one["until"] / RATE - end, OPEN - .5)
        self.assertFalse(self.call("we need the").sent("hm"))
        self.assertFalse(self.call("my father died last week and we have been looking for somebody to help us all with the").sent("hm"))

    def test_not_again_so_soon(self):
        t = Talk(("pause",), hms={"eitan-1": "/x"})
        t.conv.inter.hm_at = t.conv.inter.clock() - 5
        from uav_backend.conversation import Turn, now
        turn = Turn(1)
        turn.m.update(utter_s=8, speech_end=now())
        t.conv.inter.random.random = lambda: .9
        t.conv.inter.hm(turn, OPEN)
        self.assertFalse(t.sent("hm"))
        t.conv.inter.hm_at = t.conv.inter.clock() - 31
        t.conv.inter.hm(turn, OPEN)
        self.assertTrue(t.sent("hm"))
        t.over()


class AtTheGpu(unittest.TestCase):
    """The real worker and the real line, with a stand-in for its ear."""

    class Ear(Ear):
        def warm(self):
            pass

    def worker(self, script, module=None, **more):
        ear = self.Ear(script, **more)
        w = module or worker()
        door = self.door = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(door.close)
        self.lines = []

        def goes():
            while True:
                try:
                    c = door.accept()[0]
                except OSError:
                    return
                self.lines.append(c)
                threading.Thread(target=w.serve, args=(c, ear, SimpleNamespace(voice="am_fenrir", synthesize_styled=None)), daemon=True).start()
        threading.Thread(target=goes, daemon=True).start()
        return ear, RemoteSTT(door.getsockname()[1], None, lambda *_: None)

    @staticmethod
    def sound(until):
        return np.repeat(np.arange(1, int(until * RATE / 320) + 1), 320).astype(np.float32) / 32767

    def test_a_guess_over_the_line(self):
        ear, far = self.worker(said(.5, "we got the order but delivery is a problem"))
        there = far.rolling()
        self.assertFalse(there.ready)
        there.open()
        self.assertTrue(there.ready)
        text, stable, words, to = there.look(1, 1, self.sound(1.7))
        self.assertEqual((text, to), ("We got the order".lower(), int(1.7 * RATE)))
        text, stable, words, to = there.look(1, 2, self.sound(3.2))
        self.assertEqual(text, "we got the order but delivery is a problem")
        self.assertGreater(stable, 30)
        self.assertEqual(words[0], ("we", .95))
        self.assertEqual(there.look(2, 3, self.sound(1.1))[0], "we got", "a new line of his")
        there.close()

    def test_the_last_ear_never_waits_for_a_guess(self):
        ear, far = self.worker(said(.5, "we got the order"), slow=.5)
        there = far.rolling()
        there.open()
        threading.Thread(target=there.look, args=(1, 1, self.sound(1.7)), daemon=True).start()
        time.sleep(.1)
        begun = time.perf_counter()
        self.assertEqual(far.transcribe((self.sound(1.7) * 32767).astype("<i2").tobytes(), RATE).text, "we got the order")
        self.assertLess(time.perf_counter() - begun, .3)
        self.assertEqual(len(self.lines), 2, "a line of its own")

    def test_a_guess_waits_for_the_last_ear(self):
        ear, far = self.worker(said(.5, "we got the order"), last_slow=.5)
        there = far.rolling()
        there.open()
        threading.Thread(target=far.transcribe, args=((self.sound(1.7) * 32767).astype("<i2").tobytes(), RATE), daemon=True).start()
        time.sleep(.15)
        begun = time.perf_counter()
        there.look(1, 1, self.sound(1.7))
        self.assertGreater(time.perf_counter() - begun, .2)

    def test_only_the_newest_question(self):
        w, answers, ear = worker(), [], self.Ear(said(.5, "we got the order but delivery is a problem"), slow=.2)
        g = w.Guesses(ear, lambda b: answers.append(json.loads(b)))
        for rev in range(1, 8):
            g.ask(1, rev, lambda: (self.sound(2) * 32767).astype("<i2").tobytes())
            time.sleep(.02)
        time.sleep(.7)
        self.assertEqual([a["rev"] for a in answers], [1, 7])

    def test_an_old_worker(self):
        """Its greeting does not say `partials`: nothing of it is used, and the call is as before."""
        w = worker()
        w.guesses = lambda stt: False
        ear, far = self.worker(said(.5, "what is the price"), module=w)
        with self.assertRaises(OldWorker):
            far.rolling().open()
        t = Talk(("listen", "stop"))
        self.assertTrue(t.conv.inter.quick)
        t.conv.inter.use(far)
        self.assertFalse(t.conv.inter.quick, "not before the worker has said that it can")
        self.assertTrue(t.until(lambda: t.conv.inter.rolling.ear is None))
        t.over()

    def test_a_bundle_without_the_file(self):
        w = worker()
        self.assertFalse(w.guesses(object()))

    def breaks(self, for_good):
        ear, far = self.worker(said(.5, "we got the order but delivery is a problem"))
        t = Talk(("listen",), ORDER, live=True)
        t.conv.inter.use(far)
        self.assertTrue(t.until(lambda: t.conv.inter.rolling.ear.ready))
        t.goes(1.5)
        if for_good:
            at = self.door.getsockname()
            self.door.close()
            try:
                socket.create_connection(at, .2).close()  # whoever waits in accept() wakes up
            except OSError:
                pass
        for c in self.lines:
            c.shutdown(socket.SHUT_RDWR)
        t.goes(4.7)
        self.assertIs(t.conv.inter.rolling.here, for_good)
        self.assertIn("focused", [m["reaction"] for m in t.sent("reaction")])
        t.over()

    def test_when_the_line_is_gone_this_computer_goes_on(self):
        self.breaks(True)

    def test_when_the_line_breaks_once_the_quick_ear_stays(self):
        self.breaks(False)


class Measured(unittest.TestCase):
    def test_numbers_only(self):
        raw = {"type": "measured", "line": 3, "turn_id": None, "onset_ms": 12.345, "attentive_ms": "password", "reactions": [{"reaction": "focused", "due_ms": 5, "drawn_ms": 9, "text": "secret"}, {"reaction": "my secret"}, 4],
               "out_ms": 1e99, "note": "secret"}
        out = json.dumps(numbers_of(raw))
        self.assertNotIn("secret", out)
        self.assertNotIn("password", out)
        self.assertEqual(numbers_of(raw)["onset_ms"], 12.3)
        self.assertEqual(len(numbers_of(raw)["reactions"]), 1)

    def test_only_with_the_log_on(self):
        s = Settings()
        t = Talk(("listen",), settings=s)
        self.assertNotIn("measure", t.ready["interaction"])
        t.conv.on_message({"type": "measured", "line": 1})
        self.assertFalse([x for x in t.lines if "measured" in x])
        t.over()
        s = Settings()
        s.interaction_log = True
        t = Talk(("listen",), settings=s)
        self.assertTrue(t.ready["interaction"]["measure"])
        t.conv.on_message({"type": "measured", "line": 1, "onset_ms": 3})
        self.assertTrue([x for x in t.lines if "measured" in x])
        t.over()


if __name__ == "__main__":
    unittest.main()
