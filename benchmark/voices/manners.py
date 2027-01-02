"""The manner of a sentence: what is said, how it is told to VoxCPM2, and what should be heard of it. All texts are made up: no client, no price, no person.

A manner is one of the reaction contract (docs/REACTIONS.md: `emotion`, `intensity`) and a pace. `EXPECT` was written before the first clip was made; nothing in it was changed after looking at a result.
Only the standard library: every Python of the voices reads this file.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

WHO = {"jarvis": "Jarvis", "nancy": "Nancy", "teacher": "AI teacher"}  # the voices: made from a description by VoxCPM2, none is a copy of a person
EMOTIONS = ("neutral", "glad", "serious", "surprised", "curious")
PACES = ("slow", "normal", "quick")


@dataclass(frozen=True)
class Line:
    id: str
    title: str  # on the page of the owner
    say: str
    manner: str
    tone: str = "calm"  # how the lesson says it today (trainer/data/voice.json, style_for_tone)
    who: tuple[str, ...] = tuple(WHO)  # on whose page it stands; all three say all lines for the numbers
    must: tuple[tuple[str, ...], ...] = ()  # a name or number, in the ways in which an ear may write it


@dataclass(frozen=True)
class Manner:
    emotion: str
    intensity: float
    pace: str
    words: str  # short, as the maker writes them: "(slightly faster, cheerful tone)"
    full: str  # the same in a whole phrase
    strong: str  # more of it
    sound: str  # not the feeling, but the sound of it: pace, height, loudness
    expect: dict[str, int]  # which number should go up (1) or down (-1) against the same line without a manner


CALL = ("jarvis", "nancy")
LINES = (
    Line("hello", "Namaste", "Hello, and welcome. It is good to see you today.", "welcome", "lead"),
    Line("good", "Achhi khabar", "You got the job? Congratulations, that is wonderful news!", "glad", "praise"),
    Line("bad", "Buri khabar", "I am so sorry to hear that. Please take all the time you need.", "sorry", "serious"),
    Line("surprise", "Hairani", "Forty kilometres on foot? I did not expect that!", "surprised", "praise", must=(("40", "forty"),)),
    Line("slow", "Dheere samjhana", "First the water gets warm. Then it turns into steam, and the steam pushes the wheel.", "explain"),
    Line("story", "Kahani", "So we walked up to the old house, and the door was open. Inside, it was completely dark. And then, somebody said my name.", "story"),
    Line("against", "Izzat se na kehna", "I see it differently. The date was agreed by both sides, and I would like to keep it.", "firm", "serious"),
    Line("back", "Wapas sawaal", "Do you mean the blue one, or the one next to the window?", "curious", "question"),
    Line("check", "Dekh kar batata hoon", "Let me check that for you. One moment, please.", "attentive", who=CALL),
    Line("number", "Number", "There are two hundred and forty-seven seats on three floors.", "clear", "numbers", must=(("2 hundred and 47", "2 hundred 47", "247"),)),
    Line("product", "Product ka naam", "The Blue Heron Mini, model B4, fits into any small room.", "clear", "lead", CALL, (("Blue Heron",), ("B4", "before"))),
    Line("trouble", "Shikayat", "I understand, and I am sorry about the trouble. Let us put it right.", "sorry", "serious", CALL),
    Line("praise", "Teacher: shabash", "Yes, exactly right! You found it all by yourself.", "glad", "praise", ("teacher",)),
    Line("correct", "Teacher: pyaar se sudhaar", "Not quite. You are very close, so look at the second step once more.", "gentle", "calm", ("teacher",)),
    Line("class", "Teacher: class se sawaal", "Who can tell me why the ice floats on the water?", "curious", "question", ("teacher",)),
    Line("plain", "Aam baat", "Most people come for a short visit first, and then they decide together what fits best.", "neutral", "calm"),
)
SAME = "The door is open, and the train leaves at ten."  # says nothing of a feeling: what differs here comes from the manner alone

# quick: words a second while he speaks; high: middle height; wide: how far the height moves; loud: before all clips are made equally loud; pauses: seconds of silence inside;
# bright: the upper part of the sound against the lower (a smile has more, a soft voice less); ends: whether the height rises at the end
MANNERS = {
    "neutral": Manner("neutral", .2, "normal", "calm and friendly", "speaking in a calm and friendly way, like in a normal conversation", "completely calm and even", "normal pace, even and friendly voice", {}),
    "welcome": Manner("glad", .35, "normal", "friendly and warm, with a small smile", "speaking in a friendly and warm way with a small smile", "very warm and smiling", "normal pace, bright, warm and smiling voice", {"high": 1, "wide": 1}),
    "glad": Manner("glad", .8, "quick", "truly happy, smiling, a little faster", "speaking with real joy and a big smile, lively and a little faster", "overjoyed, excited and laughing with happiness", "fast pace, high and bright voice, very cheerful", {"quick": 1, "high": 1, "wide": 1, "loud": 1}),
    "sorry": Manner("serious", .7, "slow", "soft, slow and sincerely sorry", "speaking softly and slowly, sincerely sorry, with calm sympathy", "very soft, very slow, deeply sad", "very slow pace, low and quiet voice, very sad and gentle", {"quick": -1, "high": -1, "wide": -1, "loud": -1}),
    "surprised": Manner("surprised", .8, "normal", "surprised, with wide eyes, lively", "speaking with sudden honest surprise, lively, the voice goes up", "astonished, can hardly believe it", "high-pitched and loud, astonished, a big jump up in the voice", {"high": 1, "wide": 1, "loud": 1}),
    "explain": Manner("neutral", .3, "slow", "calm, patient and slow, with short pauses", "speaking slowly and patiently, explaining step by step with short pauses", "very slow and patient, with a long pause after each part", "very slow pace, long pauses, calm voice", {"quick": -1, "pauses": 1}),
    "story": Manner("curious", .6, "slow", "telling a story, quiet and full of suspense, with pauses", "telling a story in a quiet voice full of suspense, with pauses before the important words", "whispering a mysterious story with long pauses", "slow pace, very quiet and low voice, long pauses, mysterious", {"quick": -1, "pauses": 1, "loud": -1}),
    "firm": Manner("serious", .5, "normal", "firm, calm and polite", "speaking firmly and calmly, polite but decided", "very firm and serious, decided", "steady pace, low and firm voice, serious", {"high": -1, "wide": -1}),
    "curious": Manner("curious", .5, "normal", "curious and friendly, asking a question", "asking a real question, curious and friendly, the voice goes up at the end", "very curious, full of wonder", "bright voice that rises at the end, curious", {"high": 1, "ends": 1}),
    "attentive": Manner("neutral", .35, "normal", "attentive and helpful, a little quieter", "speaking attentively and helpfully, a little quieter, as if looking at a screen", "busy and thoughtful, speaking half to himself", "quiet voice, thoughtful", {"loud": -1}),
    "clear": Manner("neutral", .3, "slow", "clear and a little slower", "speaking very clearly and a little slower, every word easy to understand", "very slow and very clear, word by word", "very slow pace, every word very clear", {"quick": -1}),
    "gentle": Manner("neutral", .4, "slow", "gentle, patient and encouraging", "speaking gently and patiently, kind and encouraging", "very gentle and tender", "slow pace, quiet and very gentle voice", {"quick": -1, "loud": -1}),
}
# After the main run: with "sound" one "sorry" came back as silence, two lost their first word, and the voice moved away. Other words for the same manner, with seeds of their own
SORRY = {"try-sound": MANNERS["sorry"].sound, "try-soft": "slow pace, soft and warm voice, sincerely sorry", "try-kind": "slow pace, gentle voice, serious and kind", "try-little": "a little slower and softer, with sympathy"}
AGAIN = range(21, 27)
WAYS = ("plain", "words", "full", "strong", "sound", "clip", "clip+words")  # clip: the reference is a clip of the same voice in this manner, instead of the calm one

# What a clip says from which a manner is taken: about five seconds, and its words fit
CLIPS = {
    "glad": "Oh, that is such good news! I am so happy for you, you really did it!",
    "sorry": "I am very sorry. That must be hard for you, and I am here if you need me.",
    "surprised": "Really? No, that cannot be true! I never thought that would happen!",
    "explain": "Look at this part first. It is small, but it holds everything together.",
}


def about(manner: str, way: str) -> str:
    """The words in front of the sentence."""
    m = MANNERS[manner]
    return {"plain": "", "clip": "", "clip+words": m.words}[way] if way in ("plain", "clip", "clip+words") else getattr(m, way)


def folder() -> Path:
    return Path(os.environ.get("VOICES_FOLDER") or "voices-folder-is-not-set")


def rows(file: Path) -> dict[str, dict]:
    """{name: row} of a file with one JSON line for each clip; the last line for a name counts."""
    if not file.is_file():
        return {}
    return {r["name"]: r for line in file.read_text("utf-8").splitlines() if line.strip() for r in (json.loads(line),)}


def add(file: Path, row: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def name_of(who: str, line: str, way: str, seed: int) -> str:
    return f"{who}/{line}/{way}/{seed}"


def parts(name: str) -> tuple[str, str, str, int]:
    who, line, way, seed = name.split("/")
    return who, line, way, int(seed)


PILOT, MAIN = range(1, 4), range(11, 16)  # the seeds. The way of telling was chosen with the first ones, so they do not count for the result


def fresh(all_: dict[str, dict]) -> dict[str, dict]:
    """Only what was made after the way had been chosen. Kokoro says a sentence always in the same way: its one try counts."""
    return {n: r for n, r in all_.items() if parts(n)[3] in MAIN or parts(n)[2] == "kokoro"}


def text_of(line: str) -> str:
    """`same-sorry`: the sentence without a feeling, in that manner. `clip-sorry`: the text of a reference clip."""
    if line.startswith("same-"):
        return SAME
    if line.startswith("clip-"):
        return CLIPS[line.removeprefix("clip-")]
    return next(x.say for x in LINES if x.id == line)


def manner_of(line: str) -> str:
    return line.split("-", 1)[1] if "-" in line else next(x.manner for x in LINES if x.id == line)
