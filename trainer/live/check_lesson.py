"""The check of a lesson before he teaches it (prompt 16, part 3): python -m trainer.live.check_lesson <lesson.json> [folder of the avatar]

It says what is wrong, what is only worth a look, and what is missing, one line each with the step it is about:

    the form        the steps, their names, a line of the board without words
    the board       signs that his hand cannot write, a line that is wider than the board, more lines than fit on a page, a target that is not there
    the sums        worked out by SymPy: on the board, in his sentences and in the prepared answers
    the words       for the voice: a sign or a letter that the voice would skip or spell, a sentence that is too long for one breath
    the time        how long it is, how long he speaks without asking the class anything
    the files       with the folder of the avatar: every sound, film and movement that the lesson needs and that is not there

It ends with 1 when something is wrong or missing, so that a program can ask it too: `check(lesson, folder)` gives the same as a list.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from ..contract import Lesson, LessonStep
from ..languages import CODES
from ..lists import load
from ..settings import REPO
from . import sums, timeline
from .spoken import spoken, tongue

SIGNS = REPO / "frontend/src/teacher/board/signs.ts"  # the one list of what his hand can write; it is read and never copied
LONG_SENTENCE = 30  # words: longer ones are hard to follow, and the voice has no breath for them
LONG_SPEECH = 90.0  # seconds without a question to the class
LONGEST = 45  # minutes
NUMBER_WORD = re.compile(r"\d")
LEFT = re.compile(r"[^\w\s.,;:?!'\"“”‘’()\-–—…]|_")


@dataclass(frozen=True)
class Found:
    kind: Literal["wrong", "missing", "look"]
    step: str
    """Its id, or the id of a question; "": the whole lesson."""
    say: str

    def __str__(self) -> str:
        return f"{self.kind:8}{self.step or 'lesson':8}{self.say}"


def signs() -> dict[str, float]:
    """Each sign that his hand can write, with its width on a height of 100: read from the page's own list."""
    text = SIGNS.read_text("utf-8")
    shapes = text[text.index("export const SIGNS"):text.index("export const SAME")]
    out = {" ": 40.0 - 13}
    for quoted, bare, shape in re.findall(r'(?:"(.)"|(?<![\w"])(\w)): "([^"]+)"', shapes):
        xs = [x for group in re.findall(r"\(([^)]+)\)", shape) for x in (float(group.split(",")[0]) + float(group.split(",")[2]),)]
        xs += [float(p.split(",")[0]) for p in re.sub(r"\([^)]+\)", "", shape).split() if "," in p]
        out[quoted or bare] = max(xs)
    for raw, like in re.findall(r'"(.)": "(.)"', text[text.index("export const SAME"):text.index("export const RAISED")]):
        out[raw] = out[like]
    for raw, like, size in re.findall(r'"(.)": \["(.)", ([\d.]+)', text[text.index("export const RAISED"):]):
        out[raw] = out[like] * float(size)
    return out


def _line(step: LessonStep) -> str:
    return "".join(p.write for p in step.parts)


def _form(data: dict) -> tuple[Lesson | None, list[Found]]:
    try:
        lesson = Lesson.model_validate(data)
    except ValidationError as e:
        steps = data.get("steps") if isinstance(data.get("steps"), list) else []
        out = []
        for x in e.errors()[:20]:
            at = x["loc"]
            step = steps[at[1]] if len(at) > 1 and at[0] == "steps" and isinstance(at[1], int) and at[1] < len(steps) else {}
            out.append(Found("wrong", str(step.get("id", "")) if isinstance(step, dict) else "", f"{'.'.join(map(str, at))}: {x['msg']}"))
        return None, out
    out, seen = [], set()
    for s in lesson.steps:
        if s.id in seen:
            out.append(Found("wrong", s.id, "two steps have this name"))
        seen.add(s.id)
        if s.event == "board.write" and not _line(s).strip():
            out.append(Found("wrong", s.id, "he goes to the board and writes nothing"))
        if s.event == "ask.class" and s.wait < 2:
            out.append(Found("look", s.id, f"the class has {s.wait:g} s to think"))
        if s.event != "board.write" and s.event != "board.new_page" and not s.say.strip():
            out.append(Found("wrong", s.id, "he says nothing"))
    if not lesson.steps:
        out.append(Found("wrong", "", "the lesson has no step"))
    elif not any(s.event == "ask.class" for s in lesson.steps):
        out.append(Found("look", "", "he asks the class nothing"))
    return lesson, out


def _board(lesson: Lesson) -> list[Found]:
    known, stage, out, page = signs(), load("poses")["stage"], [], {}
    wide, size = stage["text_area"]["right"] - stage["text_area"]["left"], stage["text_area"]["letter_height"] / 100
    typed = tongue(" ".join(_line(s) for s in lesson.steps)) != "en"
    for s in lesson.steps:
        if s.event == "board.new_page":
            page = {}
        elif s.event == "board.write":
            text = _line(s).strip()
            strange = sorted({c for c in text if c not in known})
            if strange:
                out.append(Found("look" if typed else "wrong", s.id, f"his hand cannot write {' '.join(strange)}" + (" yet: the school's pages show such a line in a typeface" if typed else "")))
            needs = sum((known.get(c, 55) * 1.08 + 13) for c in text) * size
            if needs > wide:
                out.append(Found("wrong", s.id, f"“{text}” is wider than the board: about {needs:.0f} of {wide} pixels"))
            row = s.line or len(page) + 1
            if row > len(stage["text_area"]["lines_y"]):
                out.append(Found("wrong", s.id, f"line {row}: only {len(stage['text_area']['lines_y'])} fit on a page. He needs a new page first"))
            elif row in page:
                out.append(Found("wrong", s.id, f"line {row} is taken by “{page[row]}”"))
            page[row] = text
        elif s.event in timeline.MARKS:
            there = page.get(s.line) if s.line else None
            plain = lambda x: re.sub(r"\s", "", x)  # noqa: E731
            if s.target and not any(plain(s.target) in plain(t) for t in ([there] if there else page.values())):
                out.append(Found("wrong", s.id, f"he points at “{s.target}”, which is not on the board" + (f" in line {s.line}" if there else "")))
            elif not page:
                out.append(Found("wrong", s.id, "he points at an empty board"))
    return out


def _sums(lesson: Lesson) -> list[Found]:
    lines = [(s.id, _line(s).strip()) for s in lesson.steps if _line(s).strip()]
    board = [t for _, t in lines]
    told = [*lines, *((s.id, s.say) for s in lesson.steps if s.say), *((q.id, a) for q in lesson.questions for a in q.answer)]
    out = []
    for id, text in told:
        if sums.wrong([text], board):
            out.append(Found("wrong", id, f"this sum is not right: “{text}”"))
    values = {str(x): v for line in board for found in _values(line) for x, v in found.items()}
    for id, text in lines:  # two lines of one riddle that do not fit: each is a right equation by itself
        for found in _values(text):
            for x, v in found.items():
                if values.get(str(x)) != v and not sums.EXAMPLE.search(text):
                    out.append(Found("look", id, f"here {x} is {v}, and later in the lesson it is {values[str(x)]}"))
    return out


def _values(line: str) -> list[dict]:
    try:
        got = sums._solved(sums.equations(line))
    except Exception:  # noqa: BLE001 - what SymPy cannot solve is not judged
        return []
    return got if len(got) == 1 else []


def _words(lesson: Lesson) -> list[Found]:
    out = []
    texts = [(s.id, t) for s in lesson.steps for t in (s.say, " ".join(p.say for p in s.parts)) if t.strip()]
    texts += [(q.id, t) for q in lesson.questions for t in (*q.answer, q.then or "") if t and t.strip()]
    for id, text in texts:
        aloud, of = spoken(text), tongue(text)
        if left := sorted(set(LEFT.findall(aloud))):
            out.append(Found("look", id, f"the voice may skip {' '.join(left)} in “{text[:60]}”"))
        if of == "en" and NUMBER_WORD.search(aloud):
            out.append(Found("look", id, f"a number stays a figure for the voice: “{aloud[:60]}”"))
        for sentence in re.split(r"(?<=[.!?؟])\s+", text):
            if (n := len(sentence.split())) > LONG_SENTENCE:
                out.append(Found("look", id, f"a sentence of {n} words: “{sentence[:50]}…”"))
        if lesson.language in CODES and of != lesson.language and re.search(r"[^\W\d_]{3}", text):
            out.append(Found("look", id, f"this is not in the language of the lesson ({lesson.language}): “{text[:50]}”"))
    for s in lesson.steps:
        if s.parts and any(p.write.strip() and not p.say.strip() for p in s.parts):
            out.append(Found("look", s.id, "he writes something here that he does not say"))
    return out


def _time(lesson: Lesson) -> list[Found]:
    out, since = [], 0.0
    try:
        cues = timeline.plan(lesson)
    except (ValueError, IndexError) as e:
        return [Found("wrong", "", f"the lesson cannot be put on the clock: {e}")]
    whole = timeline.length(cues)
    told = False
    for c in cues:
        if c.what == "wait":
            since, told = c.at + c.seconds, False
        elif not told and c.what == "say" and c.at + c.seconds - since > LONG_SPEECH:
            told = True
            out.append(Found("look", c.step, f"he speaks for more than {LONG_SPEECH:.0f} s without asking the class anything"))
    if whole > LONGEST * 60:
        out.append(Found("look", "", f"{whole / 60:.0f} minutes are longer than a school lesson"))
    return out


def _files(lesson: Lesson, folder: Path, avatar: Path) -> list[Found]:
    """`folder`: where the lesson lies, its sounds are named from there. `avatar`: the folder of the avatar, with avatar.json."""
    out = []
    names = [(s.id, s.audio, bool(s.say or _line(s))) for s in lesson.steps]
    names += [(q.id, a, True) for q in lesson.questions for a in (q.question_audio, q.ready_sentence_audio, *q.answer_audio, q.then_audio) if a]
    names.append(("", lesson.when_not_sure.audio, True))
    for id, audio, speaks in names:
        if not audio:
            out += [Found("missing", id, "no sound" if id else "no sound for “I am not sure”")] if speaks else []
        elif not (folder / audio).is_file():
            out.append(Found("missing", id, f"the sound {audio}"))
    try:
        told = json.loads((avatar / "avatar.json").read_text("utf-8"))
    except (OSError, ValueError):
        return [*out, Found("missing", "", f"avatar.json in {avatar}")]
    there = {m["id"] for m in told.get("movements", []) if m.get("file") and m.get("state") == "done" and m.get("word") != "again" and (avatar / m["file"]).is_file()}
    practice = {m["id"] for m in told.get("movements", []) if m.get("practice")}
    needs: dict[str, str] = {}
    for c in timeline.plan(lesson):
        if c.what == "movement":
            needs.setdefault(c.id, c.step)
    for id, step in needs.items():
        if id not in there:
            out.append(Found("missing", step, f"the movement {id}: there he is a still picture"))
        elif id in practice:
            out.append(Found("look", step, f"the movement {id} is only practice"))
    poses = {p["id"] for p in told.get("poses", []) if p.get("file") and (avatar / p["file"]).is_file()}
    wanted = {"ready": "", **{timeline.pose_for(s): s.id for s in lesson.steps if s.event in timeline.BOARD and s.event not in ("board.show", "board.new_page")}}
    out += [Found("missing", step, f"the picture {pose}") for pose, step in wanted.items() if pose not in poses]
    return out + _films(lesson, folder)


def _films(lesson: Lesson, folder: Path) -> list[Found]:
    """Where his lips follow the words without a live face: speaking.json beside the lesson, if he was filmed for it."""
    try:
        films = json.loads((folder / "speaking.json").read_text("utf-8"))["films"]
    except (OSError, ValueError, KeyError, TypeError):
        return [Found("look", "", "no films in which he speaks: without the live face his lips stand still")]
    said = {" ".join(s["text"].split()) for f in films if f.get("what") == "speak" for s in f.get("sentences", [])}
    out = [Found("missing", str(f.get("id", "")), f"the film {f.get('file')}") for f in films if not (folder / str(f.get("file", ""))).is_file()]
    return out + [Found("look", s.id, "nobody filmed this sentence") for s in lesson.steps if s.say and s.event not in timeline.BOARD and " ".join(s.say.split()) not in said]


def check(data: dict, folder: Path | None = None, avatar: Path | None = None) -> list[Found]:
    """Everything that was found, what is wrong first."""
    lesson, out = _form(data)
    if lesson and lesson.steps:
        out += _board(lesson) + _sums(lesson) + _words(lesson) + _time(lesson)
        if folder and avatar:
            out += _files(lesson, folder, avatar)
    order = {"wrong": 0, "missing": 1, "look": 2}
    return sorted(dict.fromkeys(out), key=lambda f: order[f.kind])


def main(words: list[str]) -> int:
    if not words or len(words) > 2:
        print("python -m trainer.live.check_lesson <lesson.json> [folder of the avatar]")
        return 2
    file = Path(words[0])
    try:
        data = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError) as e:
        print(f"{file} cannot be read: {e}")
        return 2
    found = check(data, file.parent, Path(words[1]) if len(words) == 2 else None)
    for f in found:
        print(f)
    n = {k: sum(f.kind == k for f in found) for k in ("wrong", "missing", "look")}
    steps = data.get("steps") or []
    try:
        long = f"{timeline.length(timeline.plan(Lesson.model_validate(data))) / 60:.1f} minutes"
    except (ValueError, IndexError):  # also a lesson without a step
        long = "not on the clock"
    print(f"{data.get('title', '')}: {len(steps)} steps, {long}. {n['wrong']} wrong, {n['missing']} missing, {n['look']} to look at." + ("" if len(words) == 2 else " Sounds, films and movements were not looked at: name the folder of the avatar too."))
    return 1 if n["wrong"] or n["missing"] else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
