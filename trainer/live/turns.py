"""When a student begins and has finished, what kind of turn it was, and how he answers it in short sentences with pauses (HIS TALK, docs/school/modules/M20.md).

Plain rules without a model, the same on the laptop and on the rented GPU:
- `Listener`: the loudness of every 20 ms against the noise of the room. A student begins after 0.1 s of voice; a cough is no turn.
- `needed`: how long a pause has to be before his turn is over. After a whole sentence a short one; after "and", "the", "um" or half a sentence a long
  one, because that is a pause for thinking. A student who often thinks aloud gets more time.
- `kind`: greeting, goodbye, thanks, a name, "okay", "stop", "say it again", "slower", or a question for the knowledge.
- `Signs`: the small sign that he heard: a look, a nod, a short "hm"; never the same twice in a row.
- `word_in`, `heard_name`, `bye_like`: a question about one word of his; a name and a goodbye that were heard a little wrongly, understood from their place.
- `lines`: an answer as he says it: short sentences; the pauses follow the sense: short inside a thought, longer before something important.
- `heard_enough`: was most of a sentence heard when he was cut? Then the next whole thought, else the sentence again.
"""
from __future__ import annotations

import random
import re
from collections.abc import Collection
from collections import deque
from dataclasses import dataclass

RATE, FRAME = 16000, 320  # 16 bit, one channel, 20 ms a piece: what the microphone of the page sends
BEGIN = 5  # pieces of voice (0.1 s) until a student begins. With the 0.08 s of fading out in the page (FADE) he is silent within 0.25 s
FADE = 0.08  # seconds in which he falls silent when he is interrupted: no word is cut hard (the page: asking.ts, the recordings: students.py)
GO_ON = 3  # pieces of voice after a pause: the student goes on
PAUSE = 15  # pieces of silence (0.3 s): a pause. Then the ear hears what was said so far, while the pause goes on
SHORTEST = 0.2  # seconds of voice: shorter is a cough or a chair, no turn, unless the ear understood words in it
LONGEST = 30.0  # seconds: the ear hears no more than that
BEFORE = 15  # pieces kept from before the beginning (0.3 s), so the first word is whole

AT_NAME = 0.45  # seconds of silence after a name that answers his question: he greets at once
SOON = 0.45  # after "bye", "hello" and "okay": a greeting needs no thinking
POLITE = 0.6  # after "thank you"
QUICK, NORMAL, LONG = 0.6, 1.0, 2.2  # seconds of silence after a whole sentence, after something short, after a word that leads on
MORE = 0.8  # at most so much more for a student who thinks aloud
# A sentence that ends in one of these, or has no other words, still lacks its verb or its object: "why do we've", "how do I", "we have".
NOT_WHOLE = set("""i've we've you've they've we're you're they're i'd we'd you'd they'd he's she's there's what's that's
have has had get make take put find give tell show use solve need want""".split())
QUESTION_WORDS = set("why what how when where who which whose do does did can could is are was were will would should".split())
WARM, STEADY = 25, 100  # frames: the first half second learns the room; two seconds of the same loudness are a noise
HANGING = set("""and or but so because if then when while that which who whom whose what where why how the a an of to in on at for with from by about as than
is are was were be been am do does did can could will would should shall may might must my your his her our their this these those its it's i i'm
we you they he she
um uh er erm hmm mm like also not very really just plus minus times equals over""".split())

SAY = {  # what he says, in short sentences. One of the choices, never the same as the last time
    "hello": ("Hello{name}! I am {teacher}.", "Hi{name}! Good to see you.", "Hello{name}, nice to meet you."),
    "hello_again": ("Hi again{name}.", "Yes, I am here{name}."),
    "name": ("Hello, {who}.", "Nice to meet you, {who}.", "Hi, {who}. Good to have you here."),
    "name_right": ("{who}, is that right?", "{who}, did I hear that right?"),
    "welcome": ("Hello! Good to have you here.", "Hi! Nice to meet you."),  # the name was not understood: he greets, and does not ask twice
    "bye": ("Goodbye{name}. It was good to learn with you.", "Bye{name}! See you next time.", "Goodbye{name}. Well done today."),
    "thanks": ("You are welcome.", "Gladly.", "Any time."),
    "again": ("Of course. Once more.", "Sure, once again.", "Yes, listen."),
    "slower": ("Sure, I will go slower.", "Of course, more slowly now.", "Yes, let us take it slowly."),
    "other_words": ("Let me say it in other words.", "Let me try it another way.", "Then let us look at it differently."),
    "stop": ("Okay.", "All right.", "Sure."),
    "unclear": ("Sorry, I did not catch that. Could you say it once more?", "I am not sure I heard you right. Say it again, please?",
                "Sorry, once more, please?"),
    "mean": ("Do you mean: {heard}?", "Did you ask: {heard}?"),
    "not_known": ("I do not know that from our lessons.", "Our books do not tell me that.", "Honestly, I do not know that from our lessons."),
    "word_not_known": ("I have no good words for that one yet.", "That word is hard to explain well."),
    "passed_on": ("I will ask your teacher for you.", "Your teacher can help with that. I will tell them.", "Let us ask your teacher later."),
    "another subject": ("That is not part of our lesson.", "That is a question for another time.", "That is a different subject."),
    "personal": ("I would rather not talk about that here.", "That is a personal question. Please ask your teacher."),
    "an order": ("I cannot do that.", "No, I will stay with our lesson."),
    "no_lessons": ("I have no lessons yet, so I cannot teach you anything today.",),
    "back": ("Now, back to our lesson.", "So, back to where we were.", "Let us go on with the lesson."),
    "resume": ("As I was saying,", "So, as I said,", "Where was I? Yes,"),
    "said_before": ("As I said before,", "Like before,"),  # the beginning of his first sentence, never a sentence of its own (`joined`)
    "nudge": ("Take your time.", "It is fine not to know. Would a hint help?", "Just say what you think."),
    "together": ("Let us look at it together.",),
    "name_again": ("Sorry, I did not catch your name. What is it?", "Sorry, what was your name?"),
    "open": ("What would you like to know?", "Ask me anything about our lesson.", "What shall we look at?"),
    # A short beginning, made before the talk, while the answer is still being made. The first one only when it is a question about the lesson
    "begin": ("Good question.", "Hm, let me see.", "Let me think.", "Okay, let us see.", "Well, let us look."),
    # The answer still takes long (call.py, WHEN): a second beginning of another kind, then something true, and at last he comes back to it later
    "second": ("Let me think how to say it.", "Give me a second.", "I want to say it simply."),  # short, so that something true comes within 5 s
    "have_it": ("Yes, now I have it.", "Now I know how to say it."),  # the answer is there, only his voice is not
    "our_lesson": ("One thing we know from our lesson:", "From our lesson we know:"),  # with a sentence of the lesson (`from_the_lesson`)
    "later": ("Let me come back to that.", "I will come back to that in a moment."),
    "meanwhile": ("What else would you like to know?", "Is there something else you would like to know?"),
    "still": ("I am still thinking about that one.", "That one still needs a moment."),
    "to_before": ("Now, to your question from before.", "And now your question from before."),
    "hm": ("Hm.",),  # now and then before an explanation, only when it is there (call.py, `_alive`)
    "open_question": ("I will ask your teacher about your open question.",),
}
WAITING = ("begin", "second", "later", "meanwhile", "have_it", "to_before", "hm")  # what he says while an answer is being made: laid ready first
KIND_OF = {"Good question.": "praise", "Let me think.": "think", "Let me think how to say it.": "think", "Give me a second.": "wait",
           "I want to say it simply.": "words"}  # of a short beginning; the others look ("Hm, let me see."). Never two of the same kind one after the other
PARTS = ("As I said before,", "Like before,", "As I was saying,", "So, as I said,", "Where was I? Yes,", "One thing we know from our lesson:", "From our lesson we know:")  # never alone
FIXED = tuple(dict.fromkeys(s for what in (*WAITING, *SAY) for s in SAY[what] if "{" not in s and s not in PARTS))  # laid ready in his own voice before the talk

# Small signs that he heard, at once: some only the body, some a short sound. ("what", what it is, the expression, the movement)
SIGNS = (("look", "", "listening", "listen"), ("hm", "Hm.", "thinking", ""), ("nod", "", "yes", ""), ("mhm", "Mhm.", "listening", ""),
         ("tilt", "", "check_that", "listen"), ("okay", "Okay.", "go_on", ""), ("see", "I see.", "thinking", ""))
NO_NOD = {"nod", "okay"}  # before an answer of a student is checked: no nod (rules.py)


class Listener:
    """The loudness of each piece against the noise of the room, which it learns while nobody speaks. `piece()` says "begins", "pause" or "goes_on"."""

    def __init__(self) -> None:
        self.floor = 0.003
        self.voice = self.quiet = 0
        self.speaking = False
        self.paused = False
        self.before: deque[bytes] = deque(maxlen=BEFORE)
        self.turn = bytearray()
        self.voiced = 0.0  # seconds with voice in this turn
        self.loud = 1.0  # raised while he speaks himself: what is left of his voice in the microphone is no student
        self.first: list[float] = []  # the first half second: only the noise of the room is learned
        self.paused_for = 0.0  # seconds of the longest pause in this turn, or in the last one
        self.levels: deque[float] = deque(maxlen=STEADY)  # the loudness during a turn: a voice goes up and down, a fan or a street does not

    def level(self, piece: bytes) -> float:
        import numpy as np  # only where a sound is heard: the school reads the rules of a lesson without it (tests/test_imports.py)
        s = np.frombuffer(piece[:len(piece) // 2 * 2], "<i2").astype(np.float32) / 32768
        return float(np.sqrt(np.mean(s * s))) if len(s) else 0.0

    def is_voice(self, level: float) -> bool:
        return level > max(2.2 * self.floor, 0.008) * self.loud

    def piece(self, piece: bytes) -> str | None:
        import numpy as np
        level = self.level(piece)
        if len(self.first) < WARM:  # the first half second: the quieter part of it is the room, also when somebody speaks already
            self.first.append(level)
            self.floor = max(float(np.percentile(self.first, 20)), 0.001)
        voice = self.is_voice(level)
        if self.speaking:
            self.levels.append(level)
            if len(self.levels) == STEADY and np.std(self.levels) < 0.3 * np.mean(self.levels):  # two seconds without syllables: a noise, no student
                self.floor, self.voice = float(np.mean(self.levels)), 0
                self.levels.clear()
                voice = False
        if not self.speaking:
            if self.loud == 1.0:  # while he speaks, his own voice in the microphone is not the room
                self.floor = 0.97 * self.floor + 0.03 * min(level, (4 if not voice else 1.6) * self.floor)  # the noise of the room, slowly; a steady noise too
            self.before.append(piece)
            self.voice = self.voice + 1 if voice else max(0, self.voice - 1)  # the "k" in "okay" is a short silence in a word, no new beginning
            if self.voice >= BEGIN:
                self.speaking, self.paused, self.quiet = True, False, 0
                self.levels.clear()
                self.turn = bytearray(b"".join(self.before))
                self.voiced, self.paused_for = self.voice * FRAME / RATE, 0.0
                return "begins"
            return None
        if len(self.turn) < LONGEST * RATE * 2:
            self.turn.extend(piece)
        if voice:
            self.voiced += FRAME / RATE
            self.voice += 1
            if self.paused and self.voice >= GO_ON:
                self.paused_for = max(self.paused_for, self.quiet * FRAME / RATE)
                self.paused, self.quiet = False, 0
                return "goes_on"
            if self.voice >= GO_ON:
                self.quiet = 0
            return None
        self.voice = 0
        self.quiet += 1
        if self.quiet == PAUSE:
            self.paused = True
            return "pause"
        return None

    @property
    def silent(self) -> float:
        """Seconds of silence at the end of the turn."""
        return self.quiet * FRAME / RATE if self.speaking else 0.0

    def end(self) -> bytes:
        """The turn is over: its sound, without the silence at its end."""
        sound = bytes(self.turn[:max(0, len(self.turn) - self.quiet * FRAME * 2 + 6 * FRAME * 2)])
        self.speaking, self.paused, self.voice, self.quiet = False, False, 0, 0
        self.turn = bytearray()
        self.before.clear()
        return sound


def words(text: str) -> list[str]:
    """Small letters, without signs. An ear writes "3x": these are two words, "3" and "x"."""
    return re.findall(r"[a-z0-9']+", re.sub(r"(?<=\d)(?=[xyzn]\b)", " ", text.lower().replace("’", "'")))


NUMBERS = dict(zip("0 1 2 3 4 5 6 7 8 9 10 11 12".split(), "zero one two three four five six seven eight nine ten eleven twelve".split()))


def key(question: str) -> str:
    """The same question, also when the ear wrote "3x" once and "three x" the other time."""
    return " ".join(NUMBERS.get(w, w) for w in words(question))


def joined(lead: str, sentence: str) -> str:
    """"Like before," and "Think of the scale again.": one flowing sentence."""
    first = sentence.split(maxsplit=1)[0] if sentence.split() else ""
    return f"{lead} {sentence if first == 'I' or first.startswith(chr(73) + chr(39)) or first in KNOWN.values() else sentence[:1].lower() + sentence[1:]}"


def syllables(text: str) -> int:
    """About as many as a voice needs for this text."""
    return sum(max(1, len(re.findall(r"[aeiouy]+|\d", re.sub(r"(?<=[^aeiouy])e$", "", w)))) for w in words(text))


def even_flow(text: str) -> bool:
    """A sentence without a stop inside: only from these one can say how fast he speaks."""
    return syllables(text) >= 4 and not re.search(r"[,;:.!?]\s", text)


def needed(text: str, habit: float = 0.0) -> float:
    """Seconds of silence before the turn is over, from what was said so far. `habit`: how much longer this student usually thinks."""
    w = words(text)
    if not w:
        return LONG  # something was heard, but no word: wait
    leads_on = w[-1] in HANGING or w[-1] in NOT_WHOLE or w[-2:] == ["i", "mean"] or text.rstrip().endswith(("-", ",", "..."))
    leads_on = leads_on or all(x in HANGING or x in NOT_WHOLE or x in QUESTION_WORDS for x in w)  # an open start: "why do we", "what if", "how do I"
    if kind(text) == "thanks":
        return POLITE
    if kind(text) in ("bye", "yes", "hello") and w[-1] not in ("and", "but", "so", "um", "uh", "the", "a"):
        return SOON
    if kind(text) in ("no", "stop", "again", "slower") and w[-1] not in ("and", "but", "so", "um", "uh", "the", "a"):
        return QUICK  # "Bye.", "Can you say that again?": whole, also from somebody who thinks long
    if leads_on:
        return LONG + habit
    if w[0] in QUESTION_WORDS and len(w) <= 4:
        return NORMAL + habit  # a short question: "What is x?" is whole, "Why do we" waits longer because of "we"
    if len(w) >= 4:
        return QUICK + habit
    return NORMAL + habit


GREETINGS = ("hello", "hi", "hey", "how are you", "good morning", "good afternoon", "good evening", "shalom", "salam", "marhaba", "שלום", "مرحبا", "السلام")
GOODBYES = ("bye", "goodbye", "good bye", "see you", "i have to go", "i need to go", "that's all", "that is all", "good night", "להתראות", "مع السلامة", "باي")
THANKS = ("thank you", "thanks", "thank", "תודה", "شكرا")
YES = {"okay", "ok", "yes", "yeah", "yep", "mhm", "uh-huh", "right", "sure", "got", "i see", "alright", "all right", "go on", "continue", "fine", "cool", "nice", "aha"}
MAKES_SENSE = re.compile(r"([a-z']+ )?now i (get|see|understand)( it)?|((ah|oh|okay|ok|yes|hm|great|well) )*((that|it|this) makes sense|(now )?i (get|see|understand)( it| that)?|(that's|that is|it's) (clear|good|nice|cool|great|easy))( now)?")
NO = {"no", "nope", "no no", "not really", "not that", "no that's not it", "that's not it", "wrong"}
STOP = ("stop", "wait", "enough", "skip", "move on", "i know this", "i know that", "i got it", "never mind", "forget it", "let's go on", "next")
AGAIN = ("again", "repeat", "say that again", "what did you say", "pardon", "come again", "one more time", "once more")
SLOWER = ("slower", "too fast", "slow down", "more slowly", "not so fast", "slowly please")
NOT_CLEAR = re.compile(r"((sorry|but|hm|um|no|wait) )*(what (does|do|did) (that|this|it|you) mean|i (still )?(don't|do not|didn't|did not) (really |quite )?(understand|get)( (it|that|this|you))?( yet)?|"
                       r"(it's|it is|that's|that is|this is)? ?(still )?not (so |very |really )?clear( (to|for) me)?|i'm (lost|confused)|i am (lost|confused)|"
                       r"(can|could) you explain (it|that)( (again|differently|another way|in another way|in other words))?( please)?)")
NAME = re.compile(r"\b(?:name is|i am|i'm|im|call me|this is|it's|its)\s+([a-z][a-z'-]+)\b", re.I)
NOT_NAMES = set(("a an the not so very really here sorry confused lost fine good ok okay ready back done new still also from in on at going trying asking "
 "zero one two three four five six seven eight nine ten eleven twelve x y bye hi hello thanks yes no what why how").split())


# Small words before a question: "Wait, what does three x mean?" is a question, also when it falls into his sentence, and no "stop"
LEAD = re.compile(r"(?:\W*\b(?:wait|stop|sorry|(?:it's |that's )?(?:okay|ok)|no|yes|yeah|hey|hi|hello|eitan|um|uh|hm|hmm|oh|ah|but|and|so|well|now|then|thanks|thank you|please|excuse me|hold on|"
                  r"(?:just )?(?:a|one) (?:moment|second|minute)|(?:a|one|my|next|another) question(?: is)?)\b)+\W*", re.I)
WH = {"what", "why", "how", "when", "where", "who", "which", "whose"}


def question_in(text: str) -> str:
    """The question itself, without the small words before it; "" when there are none or when no question follows them."""
    m = LEAD.match(text)
    rest = text[m.end():].strip() if m else ""
    w = words(rest)
    return rest if w and (w[0] in QUESTION_WORDS and len(w) >= 3 or w in (["why"], ["how"], ["why", "not"], ["how", "come"])) and _kind(rest) == "question" else ""


FILLER = r"(?:(?:sorry|wait|um|uh|hm|hmm|oh|ah|but|and|okay|ok|please|excuse me|pardon|eitan) )*"
WORD_ASKED = (  # "what does that mean, the scale?", "what do you mean by level?", "what does the word level mean?". An ear may write its first word in another way
    re.compile(r"(?:[a-z']+ ){0,3}what (?:does|did|do) (?:that|this|it|you) mean(?: by| with)?(?: the word)?(?: the| a| an)? (?P<w>[a-z']+(?: [a-z']+)??)"),
    re.compile(FILLER + r"what (?:does|is|do) (?:the word|the words) (?P<w>[a-z']+(?: [a-z']+)??)(?: mean)?"),
    re.compile(FILLER + r"(?:the |a |an )?(?P<w>[a-z']+(?: [a-z']+)??),? what (?:is|does|was) (?:that|it)(?: mean)?"),
)
WORD_MAYBE = (  # "what does level mean?", "what is a scale?", "the scale?", "which scale?": only about a word that he has just used
    re.compile(FILLER + r"what does (?:the |a |an )?(?P<w>[a-z']+(?: [a-z']+)??) mean"),
    re.compile(FILLER + r"what(?:'s| is| are| was)(?: a| an| the)? (?P<w>[a-z']+)"),
    re.compile(FILLER + r"(?:the|a|an|what|which) (?P<w>[a-z']+)"),
)
NO_WORD = set(("x y z that this it you he she they one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen twenty thirty plus minus times "
               "answer result number question lesson name time next first last capital problem you're is are does do").split())


def word_in(text: str, said: Collection[str] = ()) -> str:
    """The word of his that this question is about, else "". `said`: the words that he used a moment ago. "What does three x mean?" is a question to the lesson."""
    t = " ".join(words(text))
    for patterns, must in ((WORD_ASKED, False), (WORD_MAYBE, True)):
        for p in patterns:
            if m := p.fullmatch(t):
                w = [x for x in m["w"].split() if x not in ("the", "a", "an", "word")]
                if w and not set(w) & NO_WORD and w[-1] not in HANGING - {"equals"} and (not must or w[-1] in said):
                    return " ".join(w)
    if m := re.fullmatch(r"(.+) what (?:does|do) (?:that|it) mean", t):  # "wait, of the scale, what does that mean": the ear wrote the beginning a little wrongly
        his = [x for x in m[1].split() if x in said and x not in NO_WORD and x not in HANGING and len(x) > 3]
        return his[-1] if his and len(m[1].split()) <= 5 else ""
    return ""


# Names that an ear knows how to write: a name that was heard a little wrongly ("bem") is one of these. Only for hearing; who the student is stays his word.
NAMES = """Aaron Abed Abigail Abraham Adam Adi Ahmad Ahmed Aisha Alex Alice Ali Alma Amal Amina Amir Amit Amy Ana Andrew Anna Anne Ari Ariel Asaf Aviv Aya Ayala Ayman Barak Bella Ben
Benjamin Carmel Charlie Chloe Chris Clara Dalia Dan Dana Daniel Danny Daria David Deena Dina Dor Eden Ehud Eitan Elena Eli Elia Elias Eliana Elijah Ella Emil Emily Emma Eran Esther Eva
Eyal Fadi Farah Fatima Gabriel Gal George Gil Grace Guy Hadas Hala Hana Hannah Hassan Heba Henry Hila Huda Ibrahim Ido Ilan Iman Inbal Isaac Isabella Itai Jack Jacob Jad Jamal James
Jana Jasmine Joel John Jonah Jonathan Joseph Joshua Judy Julia Karen Karim Kate Khaled Kim Laila Lara Laura Lea Leah Leila Leo Leon Liam Lian Lina Lior Lisa Lucas Lucy Luna Mai Maria
Mariam Mark Mary Matan Max May Maya Mia Michael Michal Mike Mila Mira Miriam Moaz Mohammed Mona Nadav Nadia Naomi Natalie Nathan Nina Nir Noa Noah Noam Nora Nour Noya Ofer Olivia Omar
Omer Or Oren Orly Osama Paul Peter Rachel Rami Ran Rana Rania Reem Rina Robert Roi Ron Roni Rotem Ruth Sahar Salma Sam Sami Sammy Samuel Sara Sarah Shai Shaked Shani Sharon Shira
Simon Sofia Sophia Tal Tala Tali Tamar Tamer Thomas Tim Tom Tomer Uri Victor William Yael Yair Yasmin Yoav Yonatan Yosef Yossi Yousef Yuval Zain Zeina Ziad Zoe Zohar""".split()
# The ear cannot know how a name is written that sounds the same: then the form of our practice names (school/modules/home/practice.py, students.py)
SAME_SOUND = {"noah": "Noa", "sarah": "Sara", "leah": "Lea", "hanna": "Hannah", "hana": "Hannah", "mya": "Maya", "maia": "Maya", "aia": "Aya", "ayah": "Aya", "itay": "Itai",
              "talya": "Talia", "shirah": "Shira", "dahlia": "Dalia", "deena": "Dina", "deana": "Dina", "yusef": "Yousef", "yusuf": "Yousef", "youssef": "Yousef", "layla": "Laila",
              "gall": "Gal", "eitam": "Eitan", "roney": "Roni", "ronnie": "Roni", "lynna": "Lina", "leena": "Lina", "myra": "Mira", "elli": "Eli", "danna": "Dana", "ramy": "Rami"}
KNOWN = {n.lower(): SAME_SOUND.get(n.lower(), n) for n in NAMES} | SAME_SOUND


def names_right(text: str) -> str:
    """"My name is Noah." as we write it: "My name is Noa.", in the text on the page and in his mouth. Only a word that the ear wrote as a name."""
    return re.sub(r"\b[A-Z][a-z]+\b", lambda m: SAME_SOUND.get(m[0].lower(), m[0]), text)


def names_of(text: str) -> tuple[str, ...]:
    """The names in one of his sentences: the ear that checks his voice may write them in another way ("Noah"), and that is no missing word (speech.py)."""
    return tuple(dict.fromkeys(m for m in re.findall(r"\b[A-Z][a-z]+\b", text) if m.lower() in KNOWN or re.search(rf"[a-z,] {m}\b", text)))


def without_lead(text: str) -> str:
    """"Felt a th and why do we do it on both sides": from the first question word on, when at most four words stand before it. For a second look, when the whole was not known."""
    w = words(text)
    at = next((i for i, x in enumerate(w) if x in QUESTION_WORDS), 0)
    return " ".join(w[at:]) if 0 < at <= 4 and len(w) - at >= 4 else ""


def edits(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            before, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, before + (x != y))
    return row[-1]


def heard_name(text: str) -> tuple[str, bool]:
    """The answer to "What is your name?": the name, and whether it is certain. "I'm bem" may be Ben: not certain, so he asks "Ben, is that right?"."""
    w = words(text)
    while w and w[0] in ("hello", "hi", "hey", "um", "uh", "it's", "well", "and"):
        w = w[1:]
    told = NAME.search(text)
    if told:
        name = told[1]
    elif len(w) == 1:
        name = w[0]
    else:
        name = ""
    if name and name.lower() not in NOT_NAMES and name.lower() not in HANGING:
        small = name.lower()
        written = re.search(rf"\b{re.escape(name)}\b", text, re.I)[0]
        if small in KNOWN:
            return KNOWN[small], True
        if told and written[:1].isupper():  # the ear wrote it as a name
            return small[:1].upper() + small[1:], True
    else:
        small = ""
    tries = [small] if small else [w[-1], "".join(w[-2:])] if len(w) >= 2 else []
    for t in tries:
        if t in KNOWN and t not in NOT_NAMES:
            return KNOWN[t], False
    near = [(edits(t, k), -len(t), k) for t in tries if len(t) >= 3 and t not in NOT_NAMES and t not in HANGING for k in KNOWN if t[0] == k[0] and abs(len(t) - len(k)) <= 1]
    best = min(near, default=(9, 0, ""))
    if best[0] <= 1:
        return KNOWN[best[2]], False
    return (small[:1].upper() + small[1:], True) if small and told else ("", False)


BYE_SOUNDS = {"by", "buy", "bi", "bai", "fife", "byes"}  # nothing else is said like that alone
BYE_PERHAPS = {"five", "hi", "pie", "bike", "bite", "boy", "my", "why", "bay", "fine"}  # a goodbye only at the end of a talk


def bye_like(text: str, closing: bool) -> bool:
    """"By.", "good five", "thanks fife": a goodbye that was heard a little wrongly. `closing`: the student has just thanked, stopped him or said okay, and nothing was asked."""
    w = words(text)
    if closing and len(w) == 2 and w[0] in ("by", "buy", "bi"):
        return True  # "by Iten.": "Bye, Eitan!", as the ear of the card wrote it
    if not w or len(w) > 3 or not (len(w) == 1 or all(x in ("good", "ok", "okay", "well", "thanks", "thank", "you", "bye", "by", "and", "then") for x in w[:-1])):
        return False
    return w[-1] in BYE_SOUNDS or w[-1] in BYE_PERHAPS and (closing or w[0] in ("good", "thanks", "thank", "bye"))


def name_in(text: str) -> str:
    m = NAME.search(text)
    if not m or m[1].lower() in NOT_NAMES or m[1].lower() in HANGING:
        return ""
    return KNOWN.get(m[1].lower(), m[1][:1].upper() + m[1][1:].lower())


def kind(text: str) -> str:
    """What kind of turn this is. Everything else is a question or a remark for the knowledge. A question after "wait", "okay" or "thanks" is a question."""
    if question_in(text):
        return "question"
    lead = LEAD.match(text)
    return "again" if lead and words(text[lead.end():]) in (["what"], ["what", "was", "that"], ["pardon"]) else _kind(text)


def _kind(text: str) -> str:
    t = " ".join(words(text))
    w = t.split()
    if not w:
        return "nothing"
    has = lambda *some: any(re.search(rf"(^|\s){re.escape(s)}($|\s)", t) for s in some)  # noqa: E731
    if has(*GOODBYES) or bye_like(text, False):
        return "bye"
    if has(*THANKS) and len(w) <= 5:
        return "thanks"
    if has(*SLOWER):
        return "slower"
    if word_in(text):
        return "word"
    if NOT_CLEAR.fullmatch(t):
        return "not_clear"
    if has(*AGAIN) and len(w) <= 7 or t in ("sorry what", "what", "sorry", "what was that"):
        return "again"
    if name_in(text) and len(w) <= 8:
        return "name"
    if has(*GREETINGS) and len(w) <= 4:
        return "hello"
    if has(*STOP) and len(w) <= 5 and not (w[0] in WH and len(w) >= 3) or re.match(r"((stop|wait|okay|ok|yes|no) )*i (already )?know (what|how|why|that|this|it)\b", t):
        return "stop"  # not "What is the next step?"
    if MAKES_SENSE.fullmatch(t):
        return "yes"
    if (t in YES or all(x in YES or x in ("i", "see", "got", "it", "on", "go") for x in w)) and len(w) <= 3:
        return "yes"
    if t in NO:
        return "no"
    return "question"


@dataclass
class Choice:
    """One of several sentences, never the same as the last time."""

    rng: random.Random
    last: dict

    def __call__(self, what: str, **fill: str) -> str:
        options = SAY[what]
        fresh = [o for o in options if o != self.last.get(what)] or list(options)
        said = self.rng.choice(fresh)
        self.last[what] = said
        return said.format(**fill)


class Signs:
    """The small sign that he heard, never the same twice in a row, and not the same kind (a sound, or only the body) three times in a row."""

    def __init__(self, rng: random.Random) -> None:
        self.rng, self.given, self.seen = rng, [], ""

    def next(self, answer_of_student: bool = False, serious: bool = False, silent: bool = False) -> tuple[str, str, str, str]:
        """`silent`: only a sign of the face or the head, for a pause in which the student may go on."""
        options = [s for s in SIGNS if not (answer_of_student and s[0] in NO_NOD) and not (serious and s[0] == "okay") and not (silent and s[1])]
        if self.given:
            options = [s for s in options if s[0] not in (self.given[-1], self.seen)]  # `seen`: the last one of the head, also when a sound came between
        if len(self.given) >= 2 and bool(_sound(self.given[-1])) == bool(_sound(self.given[-2])):
            other = [s for s in options if bool(s[1]) != bool(_sound(self.given[-1]))]
            options = other or options
        sign = self.rng.choice(options)
        self.given.append(sign[0])
        self.seen = self.seen if sign[1] else sign[0]
        return sign


def _sound(what: str) -> str:
    return next(s[1] for s in SIGNS if s[0] == what)


@dataclass(frozen=True)
class Line:
    text: str
    pause: float  # seconds of silence before it
    tone: str = "calm"
    pace: float = 1.0  # so many times as long as usual: 1.2 after "slower"
    manner: str = ""  # what the moment adds to the tone (reactions.voice): only with TRAINER_REACTIONS=1


RESULT = re.compile(r"\b(so|that means|which means|then|the answer is|equals|is)\b[^,.]*\b(\d+|zero|one|two|three|four|five|six|seven|eight|nine|ten|"
                    r"eleven|twelve|fifteen|twenty)\b[.!]?$", re.I)


IMPORTANT = re.compile(r"^(so remember|remember|the answer|that is the (rule|answer|secret|whole)|always|never|and that is)\b", re.I)
GOES_ON = re.compile(r"^(it|that|this|they|both|all|and|which|x|he|she|then|there|because)\b", re.I)  # the same thought: he hardly stops
NEW_PICTURE = re.compile(r"^(if|imagine|think|suppose|but|now|for example|take|picture|let us|let me)\b", re.I)


def pause_before(sentence: str, before: str, rng: random.Random) -> float:
    """Seconds of silence between two of his sentences, by the sense. The soft end and beginning of the sentences themselves (sound.py) add 0.15."""
    if RESULT.search(sentence) or IMPORTANT.search(sentence):
        return rng.uniform(0.52, 0.7)  # he pauses before something important
    if before.rstrip().endswith("?"):
        return rng.uniform(0.4, 0.5)
    if GOES_ON.search(sentence) or len(before.split()) <= 3:
        return rng.uniform(0.06, 0.14)
    if NEW_PICTURE.search(sentence):
        return rng.uniform(0.3, 0.42)
    return rng.uniform(0.2, 0.3)


APART = 0.08  # seconds: two pauses one after the other are never closer than that


def lines(sentences: list[str], rng: random.Random, first: bool = True, pace: float = 1.0) -> list[Line]:
    """Short sentences as he says them. A long one is cut at a comma or an "and"; the pause before each follows the sense (pause_before), and no two in a row are alike."""
    out: list[Line] = []
    before = ""
    for i, sentence in enumerate(s.strip() for s in sentences if s.strip()):
        parts = [sentence]
        if len(sentence.split()) > 12:
            parts = [p.strip() for p in re.split(r"(?<=,)\s+|\s+(?=\b(?:and then|because|but|so that)\b)", sentence) if p.strip()]
            for k in range(len(parts) - 1, 0, -1):  # "As I said before," or "So," never stands alone: the voice would say it as a sentence of its own
                if len(parts[k - 1].split()) < 5 or len(parts[k].split()) < 3:
                    parts[k - 1:k + 1] = [f"{parts[k - 1]} {parts[k]}"]
        for j, part in enumerate(parts):
            if i == 0 and j == 0:
                pause = 0.0 if first else rng.uniform(0.3, 0.45)
            elif j == 0:
                pause = pause_before(part, before, rng)
                if out[-1].pause and abs(pause - out[-1].pause / (1.4 if pace > 1.1 else 1)) < APART:
                    pause += APART if pause < 0.45 else -APART
            else:
                pause = rng.uniform(0.04, 0.12)
            if pace > 1.1:
                pause *= 1.4  # after "slower" the pauses are longer too
            tone = "question" if part.rstrip().endswith("?") else "numbers" if re.search(r"\d|[=+×÷−-]", part) else "calm"
            out.append(Line(part, round(pause, 2), tone, pace))
        before = sentence
    return out


WEEK = re.compile(r"\b(today|tomorrow|week|weeks|weekend|month|year|hours?|minutes?|days?|monday|tuesday|wednesday|thursday|friday|saturday|sunday|pages?|slides?|tasks?|reports?|percent|people|customers)\b", re.I)  # a number of his own day, no sum
# In every talk about anything: such a word alone does not say that somebody means the lesson
ORDINARY = frozenset("think thinks take takes give gives want need look come goes work works help start begin finish find keep show talk feel call turn today tomorrow time times people always really maybe next last still same other others both away left right long small large little better best hard easy today every each back part place left over under after before very well like than they them their there".split())
_SMALL = HANGING | QUESTION_WORDS | set(NUMBERS.values()) | set("x y z n number do doing make thing things way get say said tell know mean means again one some any all always never ever just only good much many more first".split())
POINTS = re.compile(r"\b(this|here|look|today|now|hello|well done|next lesson|its|we put|let us)\b|\?$", re.I)  # a sentence that needs the board or its place in the lesson


def _stem(word: str) -> str:
    return re.sub(r"(ing|ed|es|e|s)$", "", word) if len(word) > 4 else word


stem, SMALL = _stem, _SMALL


def from_the_lesson(question: str, said: list[str]) -> str:
    """The lesson's own sentence that has to do with this question: true, checked by a person, and there already. "": none has. `said`: what the lesson says, step by step."""
    sentences = list(dict.fromkeys(s.strip() for text in said for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()))
    content = [{_stem(w) for w in words(s) if w not in _SMALL and not w.isdigit()} for s in sentences]
    asked = {_stem(w) for w in words(question) if w not in _SMALL and not w.isdigit()}
    often = {w: sum(w in c for c in content) for w in asked}
    best = max(((sum(1 / often[w] for w in asked & c if often[w] <= 3), -i) for i, (s, c) in enumerate(zip(sentences, content)) if len(words(s)) >= 4 and not POINTS.search(s)),
               default=(0, 0))
    return re.sub(r"^(but|so|and|so remember:)\s+", "", sentences[-best[1]], flags=re.I) if best[0] > 0 else ""


PHRASE = set("and but because so if then that which from on with of to in at for until when".split())  # a phrase begins with it
OBJECT = set("means is are equals stays gives mean makes needs has have take takes".split())  # and after it


def heard_enough(text: str, words_at: Collection[tuple[str, float, float]], heard: float) -> bool:
    """He was cut after `heard` seconds of this sentence. Most of it was heard: he goes on with the next whole thought. Else he begins the sentence again; never only the rest
    of it ("three times x."), which sounds like a tape that runs on."""
    ends = [b + 0.6 * max(s, 0.05) for _, b, s in words_at]
    many = sum(e <= heard for e in ends)
    return bool(ends) and (many >= 0.6 * len(ends) or len(ends) - many <= 1)


def places(text: str) -> list[int]:
    """Where somebody who speaks slowly stops for a moment: the numbers of the words that begin a new part. At least two words stand in each part."""
    said, out = text.split(), []
    for i in range(2, len(said) - 1):
        now, before = re.sub(r"\W", "", said[i].lower()), re.sub(r"\W", "", said[i - 1].lower())
        if i - (out[-1] if out else 0) >= 2 and (said[i - 1][-1:] in ",:;" or now in PHRASE or before in OBJECT):
            out.append(i)
    if not out and len(said) >= 6:  # no small word to stop at: in the middle
        out = [len(said) // 2]
    return out


ONCE_MORE = re.compile(r"^(Think of|Imagine|Picture|Remember) the ([a-z]+) again\b")


def first_time(sentence: str, said: Collection[str]) -> str:
    """"Think of the scale again." only when a scale was spoken of before, else "Think of a scale."."""
    m = ONCE_MORE.match(sentence)
    return f"{m[1]} {'an' if m[2][0] in 'aeiou' else 'a'} {m[2]}{sentence[m.end():]}" if m and m[2] not in said else sentence
