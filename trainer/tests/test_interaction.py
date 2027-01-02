"""He listens while a student speaks (trainer/live/interaction.py, docs/STRICT_INTERACTION.md): the switch, and that without it every byte on the line is as before.
The clock is one that the test moves, so a talk of a minute takes a moment and no chance of the PC is in it. The student is a hum, the ear knows what was said: stand-ins."""
from __future__ import annotations

import asyncio
import json
import os
import unittest
from unittest import mock

from ..contract.models import Reaction
from ..live import frame, interaction, knowledge, reactions, session, stopping, turns
from ..live.call import Call, CallNews, Hands
from ..live.speech import Spoken
from .test_call import hum, quiet


class Loop(asyncio.SelectorEventLoop):
    """Time passes only when nobody has anything to do."""

    second = 0.0

    def time(self) -> float:
        return self.second

    def _run_once(self) -> None:
        if not self._ready and self._scheduled:
            self.second = max(self.second, self._scheduled[0]._when)
        super()._run_once()


def mind(question: str, said: list[str], before=()) -> knowledge.Reply:
    if "three x" in question:
        return knowledge.Reply(kind="about the lesson", sure=True, sentences=["Three x means three times x.", "It is x, plus x, plus x."])
    if "both sides" in question:
        return knowledge.Reply(kind="about the lesson", sure=True, sentences=["Think of the scale again.", "If we take five from only one side, the scale tips over.", "If we take five from both sides, it stays level."])
    return knowledge.Reply(kind="about the lesson", sure=False)


class Talk:
    """One talk in the clock of the test. `script`: seconds of silence, words of the student, or a function that gets this talk. `ear`: seconds that the ear needs."""

    def __init__(self, parts=(), seed: int = 2, think=mind, ear: float = 0.15, word: float = 0.3, hear=None, greet: bool = False, guesses=None, lesson_says=lambda: [], **how) -> None:
        self.loop, self.out, self.pieces, self.heard, self.parts, self.ear, self.word, self.hears = Loop(), [], 0, [], frozenset(parts), ear, word, hear
        self.manner = how.pop("manner", None)
        self.greet, self.think, self.seed, self.how = greet, think, seed, how
        self.lesson_says = lesson_says
        self.asked_ear, self.guessed, self.guesses = [], [], guesses

    def run(self, *script) -> Talk:
        async def thread(work, *a, **k):
            if work == self._hear:
                await asyncio.sleep(self.ear)
            elif work == self._guess:
                await asyncio.sleep(self.ear)
            return work(*a, **k)
        with mock.patch.object(asyncio, "to_thread", thread):
            self.loop.run_until_complete(self._talks(script))
        self.loop.close()
        return self

    def _words(self, upto: int) -> str:
        """What was said since the last long silence, up to this piece: a word counts when its sound is over."""
        words, last = [], None
        for at, until, word in self.heard:
            if until > upto:
                break
            if last is not None and at - last > 200:
                words = []
            words.append(word)
            last = until
        return " ".join(words)

    def _hear(self, sound: bytes) -> tuple[str, float]:
        self.asked_ear.append((round(self.loop.time(), 2), len(sound)))
        size = len(sound) // 640
        words = [w for at, until, w in self.heard if until > self.pieces - size - 20 and at <= self.pieces]
        text = " ".join(words)
        return (self.hears(text) if self.hears else text), 1.0 if words else 0.0

    def _guess(self, sound: bytes) -> str:
        """What the quick ear makes of it: the words whose sound is over, out of this part of the line."""
        since = self.pieces - len(sound) // 640
        self.guessed.append(round(self.loop.time(), 2))
        text = " ".join(w for at, until, w in self.heard if at >= since - 3 and until <= self.pieces - round(self.ear * 50))
        return self.guesses(text) if self.guesses else text

    async def _talks(self, script) -> None:
        def speak(text, tone, take=0, pace=1.0):
            return Spoken(b"", round(self.word * len(text.split()) * pace, 3), tuple((w, i * self.word, self.word) for i, w in enumerate(text.split())))

        async def send(m, sound):
            self.out.append((round(self.loop.time(), 3), m))
        more = {"parts": self.parts} if self.parts else {}
        self.call = Call(Hands(hear=self._hear, guess=self._guess if "listen" in self.parts else None, think=self.think, speak=speak, practice="test", lesson_says=self.lesson_says), send, seed=self.seed, clock=self.loop.time, manner=self.manner, **more, **self.how)
        await self.call.open(greet=self.greet)
        for what in script:
            if callable(what):
                made = what(self)
                if asyncio.iscoroutine(made):
                    await made
            elif isinstance(what, str):
                await self.says(what)
            else:
                await self.feed(quiet(what))
        await self.call.close()
        await asyncio.sleep(0)

    async def says(self, text: str, each: float = 0.25, loud: float = 0.3) -> None:
        for w in text.split():
            n = round(each * 50)
            self.heard.append((self.pieces, self.pieces + n, w))
            await self.feed(hum(each, loud))

    async def into(self, text: str, each: float = 0.25, after: float = 0.4, playing: bool = False, page: bool = True) -> None:
        """Into his sentence, as the page hears it too: softer after 60 ms of voice, silent after 160. `playing`: the lesson runs and he does not answer."""
        await self.feed(quiet(after))
        if not playing:
            for _ in range(600):
                if self.call._speaks() and self.call.saying and self.loop.time() - self.call.saying[-1][1] > 0.3:
                    break
                await self.feed(quiet(0.02))
        self.onset = self.loop.time()
        sounds = [(w, p) for w in text.split() for p in hum(each)]
        for w in dict.fromkeys(text.split()):
            at = self.pieces + next(i for i, (x, _) in enumerate(sounds) if x == w)
            self.heard.append((at, at + round(each * 50), w))
        for i, (_, p) in enumerate(sounds):
            if page and i in (3, 8):
                self.call.soft(silent=i == 8, playing=playing)
            await self.feed([p])

    async def feed(self, pieces) -> None:
        for p in pieces:
            self.call.piece(p)
            self.pieces += 1
            await asyncio.sleep(0.02)

    # --- what came out ---
    def sent(self, kind: str) -> list:
        return [(at, m) for at, m in self.out if getattr(m, "type", "") == kind]

    def events(self, what: str) -> list:
        return [(at, d) for at, w, d in self.call.record.events if w == what]

    def says_(self) -> list[str]:
        return [d["text"] for _, d in self.events("says")]


SCRIPT = (0.3, "Hello my name is Dana.", 3.0, "Why do we have to do it on both sides?", 2.5, "Okay.", 4.0, "What does three x mean?", 1.5, "Wait.", 4.0, "Slower please.", 7.0, "Why do we", 1.3, "write it down?",
          6.0, "Thanks a lot.", 3.0, "Can you say that again?", 7.0, "Bye.", 3.0)


class TheSwitch(unittest.TestCase):
    def test_the_list_of_parts(self):
        for said, parts in (("", ()), ("all", interaction.PARTS), ("stop, pause", ("stop", "pause")), ("listen,nonsense", ("listen",)), ("off", ()), ("1", ())):
            with mock.patch.dict(os.environ, {interaction.ON: said}):
                self.assertEqual(interaction.parts(), frozenset(parts), said)
        with mock.patch.dict(os.environ):
            os.environ.pop(interaction.ON, None)
            self.assertEqual(interaction.parts(), frozenset())

    def test_only_what_both_sides_can_do(self):
        with mock.patch.dict(os.environ, {interaction.ON: "stop,pause,listen"}):
            self.assertEqual(interaction.agreed({"interaction": {"v": 2, "parts": ["stop", "listen", "fly"]}}), {"stop", "pause", "listen"}, "what the page has no part in counts also without its word")
            for old in ({}, {"interaction": 1}, {"interaction": {"v": 1, "parts": ["stop"]}}, {"interaction": {"v": 2, "parts": "stop"}}):
                self.assertEqual(interaction.agreed(old), {"pause"}, old)
        with mock.patch.dict(os.environ, {interaction.ON: ""}):
            self.assertEqual(interaction.agreed({"interaction": {"v": 2, "parts": ["stop"]}}), frozenset())

    def test_listening_brings_the_reactions_along(self):
        with mock.patch.dict(os.environ, {interaction.ON: "listen", reactions.ON: ""}):
            self.assertTrue(reactions.on())
        with mock.patch.dict(os.environ, {interaction.ON: "stop", reactions.ON: ""}):
            self.assertFalse(reactions.on())


class Off(unittest.TestCase):
    """Without the switch, and also with the reactions alone, nothing on the line has changed."""

    def test_a_reaction_has_no_new_word(self):
        m = Reaction(type="reaction", session_id="s", turn_id=1, clause_id=0, phase="listening", reaction="nod", emotion="neutral", intensity=0.4, attack_ms=180, hold_ms=120, release_ms=320, clock="input",
                     offset_samples=5, sample_rate=16000, expires_ms=1200, confidence=0.6, source="words")
        sent = json.loads(session.as_sent(m))
        self.assertFalse({"line", "rev", "stable"} & set(sent), sent)
        self.assertEqual(json.loads(session.as_sent(m.model_copy(update={"line": 3, "rev": 1, "stable": 900})))["line"], 3)

    def test_the_news_have_no_new_word(self):
        self.assertEqual(session.as_sent(CallNews(now="open")), '{"type":"call","now":"open","hush":false,"heard":"","lesson":"","practice":"","pong":false,"voice":"","door":""}')

    def test_no_new_message_without_the_switch(self):
        talk = Talk(seed=4).run(*SCRIPT)
        self.assertLessEqual({m.type for _, m in talk.out}, {"call", "status", "react", "sound"})
        self.assertTrue(any(m.hush for _, m in talk.sent("call")), "an interruption as it was: hushed at once")


def into(text: str, **how):
    return lambda talk: talk.into(text, **how)


class Stops(unittest.TestCase):
    """L05 and L06 in the service: a word stops him, "mm-hmm" and a chair do not."""

    QUESTION = (0.3, "Why do we have to do it on both sides?")
    WHOLE = ["Think of a scale.", "If we take five from only one side, the scale tips over.", "If we take five from both sides, it stays level."]

    def told(self, talk: Talk) -> list[str]:
        return [t for t in talk.says_() if t in self.WHOLE]

    def test_a_word_stops_him_and_nothing_old_comes_later(self):
        for text in ("Actually I mean the other number there", "What does three x mean?", "No wrong"):
            with self.subTest(text):
                talk = Talk({"stop"}).run(*self.QUESTION, into(text, after=1.0), 0.0, 6.0)
                hushed = [at for at, m in talk.sent("call") if m.hush]
                self.assertTrue(hushed, talk.call.record.events)
                self.assertLess(hushed[0] - talk.onset, 1.0, "the page was silent long before (the ear of the page, below 0.25 s); now the rest is dropped too")
                first = talk.events("student ends")[0][1] and talk.sent("sound")[0][1].question
                self.assertFalse([m for at, m in talk.sent("sound") if at > hushed[0] and m.question == first], "nothing of the old answer after it")
                self.assertFalse(talk.sent("loud"))
                self.assertIn(text, [d["heard"] for _, d in talk.events("student ends")], "and every word of it was heard")

    def test_mhm_does_not_stop_him(self):
        for text in ("mm-hmm", "haan", "okay", "yeah", "haan haan", "Accha.", ""):
            with self.subTest(text):
                talk = Talk({"stop"}, hear=lambda t, text=text: t if len(t.split()) > 4 else text).run(*self.QUESTION, into("hm hm2" if " " in text else "hm", after=1.0), 12.0)
                self.assertFalse([1 for _, m in talk.sent("call") if m.hush], talk.call.record.events)
                self.assertEqual(len(talk.sent("loud")), 1)
                self.assertEqual(self.told(talk), self.WHOLE, "each sentence once, in its order, none again")
                self.assertEqual(len(talk.events("student ends")), 1, "it is no turn of its own")

    def test_he_goes_on_where_he_stopped_and_the_next_sentence_waits_for_him(self):
        plain, held = (Talk({"stop"}, hear=lambda t: t if len(t.split()) > 4 else "mm-hmm").run(*self.QUESTION, *some, 12.0) for some in ((1.4,), (into("hm", after=1.0),)))
        silent = held.events("loud")[0][1]["silent"]
        self.assertGreater(silent, 0.2)
        begins = [{d["text"]: d["at"] for _, d in t.events("says")} for t in (plain, held)]
        self.assertAlmostEqual(begins[1][self.WHOLE[2]] - begins[0][self.WHOLE[2]], silent, delta=0.06)

    def test_a_chair(self):
        async def chair(talk: Talk) -> None:
            await talk.into("x", each=0.06, after=1.0, page=False)
        talk = Talk({"stop"}).run(*self.QUESTION, chair, lambda t: t.call.soft(silent=False, playing=False), 12.0)
        self.assertEqual(len(talk.sent("loud")), 1)
        self.assertLess(talk.sent("loud")[0][0] - talk.onset, 0.45)
        self.assertFalse([1 for _, m in talk.sent("call") if m.hush])
        self.assertEqual(self.told(talk), self.WHOLE)

    def test_yes_to_his_own_question_is_an_answer(self):
        think = lambda q, said, before=(): knowledge.Reply(kind="about the lesson", sure=True, sentences=["Do we have to take five from this side too?"])  # noqa: E731
        talk = Talk({"stop"}, think=think).run(*self.QUESTION, into("yes", after=0.2), 4.0)
        self.assertTrue([1 for _, m in talk.sent("call") if m.hush])
        self.assertIn("yes", [d["heard"] for _, d in talk.events("student ends")])

    def test_wait_means_wait(self):
        """Until now "wait" was "I know it, go on": he said "Okay." and went on."""
        for text in ("wait", "ruko", "ek minute", "hold on", "stop"):
            with self.subTest(text):
                talk = Talk({"stop"}).run(*self.QUESTION, into(text, after=1.0), 5.0)
                n = len(self.told(talk))
                self.assertLess(n, 3)
                after = [d["text"] for at, d in talk.events("says") if at > talk.onset]
                self.assertLessEqual(len(after), 1, after)
                self.assertFalse([m for _, m in talk.sent("call") if m.lesson])
                more = Talk({"stop"}).run(*self.QUESTION, into(text, after=1.0), 5.0, "Okay go on.", 12.0)
                self.assertTrue(more.says_()[-1].endswith("it stays level."), more.says_())

    def test_a_question_that_is_only_announced(self):
        """"I have a question": he asks for it and the lesson waits. Until now it went to the books, or he said that he listens and taught on."""
        every = ("listen", "stop", "pause", "languages", "manner")
        for text in ("I have a question.", "Wait, I have another question.", "Can I ask something?", "One more question, please.", "Ek sawaal hai.", "Mera ek aur sawaal hai.", "Kya main kuch pooch sakta hoon?",
                     "Tengo una pregunta.", "Espera, tengo otra pregunta.", "¿Puedo preguntar algo?", "יש לי שאלה.", "יש לי עוד שאלה.", "אפשר לשאול משהו?"):
            with self.subTest(text):
                talk = Talk(every, in_lesson=True).run(1.0, lambda t: t.call.stopped(True), text, 8.0)
                self.assertFalse([m.lesson for _, m in talk.sent("call") if m.lesson], "the lesson waits for the question")
                self.assertEqual(len(talk.says_()), 1, talk.says_())
                self.assertIn(talk.says_()[0], {s for en in turns.SAY["open"] for s in (en, *(frame.SAID[c][en] for c in frame.SAID))})
        for text in ("I have a question about the scale.", "What does three x mean?", "Can I ask why we take away five?", "Dono taraf kyun karte hain?", "¿Qué significa tres x?", "Is that a question?", "Mujhe samajh nahi aaya."):
            self.assertFalse(stopping.announces(text), "a question of its own")

    def test_nobody_asks_for_a_page_that_has_gone(self):
        """Each question to a paid door costs: none any more when the talk is over, and never more than ten at a time."""
        asked = []
        call = Call(Hands(hear=lambda s: ("", 0.0), think=lambda q, s: asked.append(q) or mind(q, s), speak=None), None)
        call.ended = True
        self.assertFalse(call._look("What does three x mean?", []).sure)
        self.assertEqual(asked, [])

        async def many():
            call.ended, go = False, asyncio.Event()

            async def slow(work, question, *_):
                asked.append(question)
                await go.wait()
                return mind(question, [])
            with mock.patch.object(asyncio, "to_thread", slow):
                tasks = [call._think(f"What is number {i} in the list of Eitan?") for i in range(50)]
                await asyncio.sleep(0.05)
                self.assertLessEqual(len(asked), 10)
                go.set()
                await asyncio.gather(*tasks)
                asked.clear()
                await call._think("What is number 49 in the list of Eitan?")
                self.assertEqual(len(asked), 1, "one that found no room is asked when it comes again")
        asyncio.run(many())

    def test_skip_still_goes_on_with_the_next_sentence(self):
        talk = Talk({"stop"}, in_lesson=True).run(0.3, lambda t: t.call.soft(silent=False, playing=True), into("I know this", playing=True), 4.0)
        self.assertEqual([m.lesson for _, m in talk.sent("call") if m.lesson], ["next"])

    def test_two_in_a_row(self):
        talk = Talk({"stop"}, in_lesson=True).run(0.3, into("What does three x mean?", playing=True), 0.9, into("Why do we do it on both sides?", after=0.3), 20.0)
        self.assertEqual([m.lesson for _, m in talk.sent("call") if m.lesson], ["again"], "the lesson goes on once, after both")
        self.assertIn("If we take five from both sides, it stays level.", talk.says_())
        self.assertEqual(talk.says_()[-1].split()[0] in ("Now,", "So,", "Let"), True, talk.says_())


QUESTIONS = ("Why do we have to do it on both sides?", "What does three x mean?", "What is three x?", "Can you tell me what three x is?")


class Pauses(unittest.TestCase):
    """L04 and L07 in the service: a short pause in the middle stays empty, a thought that leads on gets time, a whole question no more than today."""

    def sounds_in_pauses(self, parts) -> list:
        found = []
        for seed in range(8):
            for first, rest in (("Why do we have to do it", "on both sides?"), ("I understand the first part.", "But what does three x mean?"), ("What does three x mean?", "And why both sides?"),
                                ("Hello.", "What does three x mean?"), ("Okay.", "I have a question about three x.")):
                for silence in (0.3, 0.5, 0.7, 0.8, 0.9):
                    talk = Talk(parts, seed=seed)
                    at = []
                    talk.run(0.3, first, lambda t: at.append(t.loop.time()), silence, lambda t: at.append(t.loop.time()), rest, 3.0)  # noqa: B023
                    found += [(first, silence, m.text) for when, m in talk.sent("sound") if at[0] <= when < at[1] and m.text]
        return found

    def test_no_sound_falls_into_a_short_pause(self):
        self.assertTrue(self.sounds_in_pauses(()), "today some do: that is what this part is for")
        self.assertEqual(self.sounds_in_pauses({"pause"}), [])

    def first_sounds(self, parts, question: str) -> list[float]:
        return sorted(Talk(parts, seed=seed).run(0.3, question, 5.0).call.first["sound"][0] for seed in range(24))

    def test_a_whole_question_waits_no_longer_than_today(self):
        for question in QUESTIONS:
            today, now = self.first_sounds((), question), self.first_sounds({"pause"}, question)
            self.assertGreaterEqual(now[0], 0.9, question)
            self.assertLessEqual(now[22], today[22] + 0.02, (question, today, now))  # p95
            self.assertLessEqual(now[12], max(today[12], 0.95) + 0.02, (question, today, now))  # the middle: today's, or as soon as a short pause is over

    def test_a_thought_that_leads_on(self):
        for first, rest in (("I want to know about", "the other side."), ("We moved the five, but", "the scale tips over."), ("Mujhe yeh samajhna hai ki", "both sides kyun."), ("Three x matlab", "x plus x?"),
                            ("The scale is level lekin", "why both sides?")):
            with self.subTest(first):
                talk = Talk({"pause"}).run(0.3, first, 2.0, rest, 3.0)
                self.assertEqual([d["heard"] for _, d in talk.events("student ends")], [f"{first} {rest}"])
                waits = Talk({"pause"}).run(0.3, first, 6.0)
                self.assertLess(waits.events("student ends")[0][1]["waited"], 3.2, "but not for ever")

    def test_more_time_after_his_own_question(self):
        async def asked(talk: Talk) -> None:
            talk.call.asked_student = True
        waited = [Talk({"pause"}).run(0.3, *some, "The left side", 4.0).events("student ends")[0][1]["waited"] for some in ((), (asked,))]
        self.assertGreater(waited[1], waited[0] + 0.3)
        self.assertLess(Talk({"pause"}).run(0.3, asked, "Yes.", 4.0).events("student ends")[0][1]["waited"], 1.0, "a yes is whole")


if __name__ == "__main__":
    unittest.main()
