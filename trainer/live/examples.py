"""The examples from which the small model learns which neutral movement fits a sentence. Written by hand as patterns; the gaps are filled from subjects.

    python -m trainer.live.examples FILE.jsonl       about 1,000 examples, one a line: group, pose, sentence, seconds, board, mood, last, want

What each movement says, and so when it fits:
    talk_open    both palms up: here it is. A result, a start, a summary, something for everybody.
    talk_beat    small beats of the hand with the stylus: a rule, an order of steps, a warning, a word that counts.
    talk_left    the open left hand explains one thing: what it is, what it is called, a detail, a reason.
    talk_both    both hands, relaxed: a story, how something goes on, a longer line of thought.
    talk_offer   the hand goes towards the class: "you", an invitation, a picture to imagine, help, comfort.
    talk_aside_1 beside the board, the open left hand: what is seen there. talk_aside_2: beats, a rule or steps.
    wait_1       calm: an easy, short question. wait_2 shifts the weight: the class gets a longer time.
    wait_3       turns the stylus: a question to work out. wait_4 a deeper breath: the last question, or a serious subject.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

SUBJECTS = [  # thing, its part, another thing, a number, a person, an action
    ("a fraction", "the denominator", "a whole", "one half", "Euclid", "divide"),
    ("the cell", "the nucleus", "the membrane", "forty-six", "Robert Hooke", "grow"),
    ("a verb", "the ending", "the subject", "three", "the first teachers", "change the ending"),
    ("the triangle", "the right angle", "the longest side", "ninety degrees", "Pythagoras", "measure"),
    ("a volcano", "the crater", "the lava", "one thousand degrees", "Pliny", "erupt"),
    ("the heart", "the left chamber", "the blood", "seventy beats", "William Harvey", "pump"),
    ("electric current", "the switch", "the battery", "twelve volts", "Volta", "close the circuit"),
    ("the river", "the source", "the sea", "six thousand kilometres", "Herodotus", "flow"),
    ("a chemical reaction", "the atom", "the molecule", "two", "Marie Curie", "react"),
    ("the planet", "its axis", "the sun", "twenty-four hours", "Galileo", "turn"),
    ("the poem", "the first verse", "the rhyme", "fourteen lines", "Shakespeare", "read"),
    ("the market", "the price", "the buyer", "ten percent", "Adam Smith", "trade"),
    ("a program", "the loop", "the variable", "zero", "Ada Lovelace", "run"),
    ("the painting", "the background", "the light", "five colours", "Vermeer", "mix the colours"),
]

TALK = {
    "talk_open": [
        "And there we have it: {n}.", "So that is {t}.", "Today we talk about {t}.", "Welcome back, everyone.", "This is what we know so far.",
        "And that is the whole secret of {t}.", "So now {p} and {o} belong together.", "Everything we need is already here.", "That is all there is to it.",
        "Our result is {n}.", "Let us begin with {t}.", "In short, {t} is not difficult at all.", "And here is the answer: {n}.", "Good, now we have both parts.",
        "So the answer is clear.", "That brings us to {t}.", "All of this is {t}.", "Here is what we will do today.", "Now we have found {p}.", "It works, and it always gives {n}.",
        "Now the picture of {t} is complete.",
    ],
    "talk_beat": [
        "Always look at {p} first.", "Remember: {p} never changes.", "First {p}, then {o}, and only then the rest.", "This is the most important rule about {t}.",
        "Be careful with {p} here.", "It is exactly {n}, not more and not less.", "Never forget {p}.", "Step one: we {a}. Step two: we check.", "Without {o}, nothing works.",
        "Every single time we {a}, we check again.", "There are three rules, and this is the first.", "Do not mix up {p} and {o}.", "It must be {n}.", "Only {p} counts here, nothing else.",
        "Write it down: {n}.", "One thing is certain: {t} needs {o}.", "The rule is simple: first {a}, then stop.", "We do it in this order, and only in this order.",
        "This word matters: {p}.", "A common mistake is to forget {o}.", "Again: {p} comes before {o}.",
    ],
    "talk_left": [
        "We call this {p}.", "This part is {p}, and it holds {o}.", "The reason for this lies in {p}.", "{T} has a part that is called {p}.", "Here {p} means something special.",
        "The small part in the middle is {p}.", "What we see here is {o}.", "{P} is the part that decides.", "That happens because of {o}.", "A closer look shows {p}.",
        "The value of {p} is {n}.", "It is called {p} because it lies next to {o}.", "This little detail explains {t}.", "On this side there is {o}.", "{P} is a part of {t}.",
        "The word for this is {p}.", "This one belongs to {o}.", "It was {w} that gave it this name.", "The difference lies in {p}.", "One example of this is {t}.", "Look closely, this is {p}.",
    ],
    "talk_both": [
        "A long time ago, in the days of {w}, people saw {t} very differently.", "Slowly, {p} moves on, and after a while it meets {o}.", "It goes on like this, again and again, until nothing is left.",
        "Over the years {t} changed, little by little.", "While {p} does its work, {o} keeps moving.", "Then {w} had an idea, and everything went on from there.",
        "In daily life we meet {t} all the time, often without noticing it.", "It starts with {p}, goes through {o}, and comes back again.", "And so the story of {t} goes on.",
        "People have thought about {t} for hundreds of years.", "Between {p} and {o} there is a constant exchange.", "Some of it stays, some of it moves on, and the rest disappears.",
        "This is how it goes, day after day.", "At first nothing seems to happen, but then {p} begins to {a}.", "From there it spreads out and reaches {o}.",
        "One thing leads to another, and in the end there is {o}.", "Many people worked on this, with {w} and after.", "All the while, {p} and {o} influence each other.",
        "Bit by bit the parts come together and form {t}.", "That is why {t} looks a little different every time.", "Usually {t} behaves quite calmly, with small ups and downs.",
    ],
    "talk_offer": [
        "Imagine that you stand beside {w}.", "You already know {p} from the last lesson.", "Try it yourself at home with {t}.", "Think of {t} the next time you go for a walk.", "If you are not sure, just look at {p} again.",
        "Don't worry if this is new for you.", "Picture {o} in front of you.", "You can {a} as often as you like.", "Let me give you an example with {t}.", "Take your time with {p}.",
        "Maybe you have seen {t} before.", "Here is a small trick for you.", "Suppose you want to {a}.", "Come with me, we look at {t} together.", "You will see, it is easier than it looks.",
        "Let us try it together with {n}.", "Ask yourself what {p} does.", "You may use {o} for this.", "I will help you with {p}.", "What would you do with {o}? I will show you one way.",
        "Now it is your turn.",
    ],
}
ASIDE = {
    "talk_aside_1": ["Here you see {t}.", "This side shows {p}.", "Look at {p} in the picture.", "The part on the left is {o}.", "In this drawing, {o} lies next to {p}.", "On the board we have {t}.",
                     "That is {p}, and beside it is {o}.", "The picture shows {t}.", "This line stands for {o}.", "We can see {n} here.", "What we have here is {t}.", "The drawing makes it clear."],
    "talk_aside_2": ["First {p}, then {o}.", "This must always be {n}.", "Be careful: {p} is not {o}.", "Remember this line, we need it again.", "Step by step: we {a}, then we check.", "Only {p} counts here.",
                     "The rule never changes.", "Do not forget {o}.", "Once more: {p} comes first.", "Exactly {n}, every time.", "We do this in the right order.", "This is the important line."],
}
WAIT = {
    "wait_1": ["What is this called?", "Is it {p} or {o}?", "Do you see {p}?", "Which one is {p}?", "Yes or no?", "Who remembers {p}?", "Is that right?", "Where is {o}?", "What colour is it?", "Do we need {o} here?"],
    "wait_2": ["Take a minute and think about {t}.", "Talk to your neighbour about {p}. What do you find?", "Write down three examples of {t}.", "Think for a moment: why does it {a}?", "Look at it calmly. What do you notice?",
               "Try it in your exercise book first.", "Take your time. What could {p} mean?", "Read it once more, quietly. What is it about?", "Collect some ideas about {o}.", "Close your eyes and picture {t}. What do you see?"],
    "wait_3": ["How much is {n} times two?", "How do we find {p}?", "What do we have to do next?", "What comes after {n}?", "How can we work out {p}?", "What is left if we take away {o}?", "Which step is missing?",
               "How many are there if we start with {n}?", "What do we get if we do it twice?", "How would you solve this?"],
    "wait_4": ["Do you have a question?", "Is there anything that is not clear yet?", "What have we learned about {t} today?", "Any questions before we finish?", "Why did so many people suffer from this?", "What does this loss mean for {w}?",
               "How do you feel about this?", "Is everything clear so far?", "What do you take with you from today?", "Shall we stop here for a moment?"],
}
BOARDS = [(), (), ("3x", " + 5"), ("A = b · h",), ("H", "2", "O"), ("1", "2", "3")]


def fill(pattern: str, s: tuple[str, ...]) -> str:
    t, p, o, n, w, a = s
    text = pattern.format(t=t, p=p, o=o, n=n, w=w, a=a, T=t[0].upper() + t[1:], P=p[0].upper() + p[1:])
    return text[0].upper() + text[1:]


def examples(seed: int = 0) -> list[dict]:
    """Each sentence once. Last movements, mood and board are at random: they are there, but the sentence decides."""
    luck, seen, out = random.Random(seed), set(), []
    for group, pose, lists, many in (("talk", "ready", TALK, 8), ("talk", "aside", ASIDE, 7), ("wait", "ready", WAIT, 8)):
        names = list(lists)
        for want, patterns in lists.items():
            for pattern in patterns:
                for s in luck.sample(SUBJECTS, many) if "{" in pattern else SUBJECTS[:1]:
                    sentence = fill(pattern, s)
                    if sentence in seen:
                        continue
                    seen.add(sentence)
                    last = luck.sample([n for n in names if n != want], min(luck.randint(0, 3), len(names) - 1))
                    out.append({"group": group, "pose": pose, "sentence": sentence, "seconds": round(len(sentence.split()) * 0.38 + 0.3, 1), "board": list(luck.choice(BOARDS)),
                                "mood": "serious" if luck.random() < 0.2 else "cheerful", "last": last, "want": want})
    luck.shuffle(out)
    return out


if __name__ == "__main__":
    all_of_them = examples()
    Path(sys.argv[1]).write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in all_of_them), "utf-8")
    print(len(all_of_them), "examples")
