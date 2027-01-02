"""A profession by settings (M13, 13.7): UMaster fills in a form and has an AI receptionist, a trainer of new employees or an adviser for a product. No code is written for it.

    GET/POST  /professions/own                 UAvatar's people: all of them, a new one
    GET       /professions/own/choices         the avatars that were made, and one filled-in example (made up)
    PUT/DELETE /professions/own/{id}           change it, switch it to ready, take it away
    POST      /professions/own/{id}/try        ask it something before anybody else can
    GET       /professions/ready               open: those that UMaster has switched to ready: role, company, languages, greeting
    POST      /professions/ready/{id}/ask      open: a question of a visitor, counted as one of his demo visit. No word of it is kept

It says only sentences that stand in its settings, word for word; what it does not find there it does not know, and says so. What no avatar ever does is asked at the one
place for it (masters.allowed). That it is an AI stands on the page and is the answer to "are you real?". No language model, no voice of its own yet: text.
The Hebrew and Arabic sentences here and in example.json have not been read by a native speaker.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from school import db, events
from school.languages import Language
from school.offers import ask
from school.people import Person, need
from school.problems import Refused

from . import visits, words

router = APIRouter()
OPEN = {"x-open": True}  # as in api.py: no sign-in, nothing of a school, nothing kept
SAY = {
    "ai": {"en": "I am an AI, the {role} of {company}. I am not a human.", "he": "אני בינה מלאכותית, {role} של {company}. אני לא בן אדם.", "ar": "أنا ذكاء اصطناعي، {role} في {company}. أنا لست إنسانًا."},
    "unsure": {"en": "I do not know that. Please ask a person of {company}.", "he": "את זה אני לא יודע. בבקשה שאלו אדם מ-{company}.", "ar": "لا أعرف ذلك. اسأل شخصًا من {company} من فضلك."},
    "not_mine": {"en": "I cannot help with this here. Please talk to a person of {company}.", "he": "בזה אני לא יכול לעזור כאן. בבקשה דברו עם אדם מ-{company}.", "ar": "لا أستطيع المساعدة في هذا هنا. تحدث مع شخص من {company} من فضلك."},
}
# Words that say nothing about the subject of a question.
SMALL = {"en": set("the a an is are was do does did i you we it to of in on at for and or my your our me us can could may must should will would how what when where who why which there here this that please tell have has get be from with about if so not".split()),
         "he": set("את של על אני אתה אנחנו הוא היא זה זאת זו מה מתי איפה איך מי למה האם יש אין לי לך לנו אפשר צריך עם או גם כן לא בבקשה הם".split()),
         "ar": set("في من علي الي عن انا انت نحن هو هي هذا هذه ما ماذا متي اين كيف لماذا هل يمكن يمكنني لي لك لنا مع او نعم لا فضلك ان".split())}
CUT = {"en": r"(?:ing|ed|es|s)$", "he": r"^[והבלמשכ]{1,2}(?=\w{3})", "ar": r"^(?:و|ف)?(?:ال|بال|لل|ب|ل)?(?=\w{3})"}
ENOUGH = 0.5  # so much of the question has to stand in the words of the fact

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]


class Fact(BaseModel):
    asks: Line
    """How somebody asks for it: a question, and other words for the same."""
    says: Line
    """The answer, word for word."""


class Words(BaseModel):
    greeting: Line
    goal: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    """With this sentence an answer ends: what the talk is for."""
    facts: list[Fact] = Field(min_length=1, max_length=200)


class Settings(BaseModel):
    role: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]
    company: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    avatar: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z0-9_-]{1,60}$")]
    avatar_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] = "AI"
    languages: list[Language] = Field(min_length=1, max_length=3)
    words: dict[Language, Words]
    not_topics: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]] = Field([], max_length=40)
    ready: bool = False
    practice: bool = False

    @field_validator("languages")
    @classmethod
    def _once(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    @model_validator(mode="after")
    def _all_said(self) -> Settings:
        if missing := [x for x in self.languages if x not in self.words]:
            raise ValueError(f"words: nothing is filled in for {', '.join(missing)}")
        return self


class Profession(Settings):
    id: UUID


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    language: Language = "en"


class VisitorAsks(Question):
    visit: UUID


class Answer(BaseModel):
    kind: Literal["fact", "hello", "ai", "danger", "not_mine", "unsure"]
    language: str
    sentences: list[str]
    fact: str = ""
    """Which line of the settings it was: for UMaster, who tries it."""
    left: int | None = None


# ---- the answer

def _roots(text: str, language: str) -> set[str]:
    from school.modules.masters.offers import plain_words

    return {re.sub(CUT[language], "", w)[:6] for w in plain_words(text) if w not in SMALL[language] and (len(w) > 1 or w.isdigit())}


def answer(p: dict, text: str, page: str) -> Answer:
    """`p`: a row of professions.profession. Only what stands there, word for word."""
    spoken = words.language_of(text, page)
    language = spoken if spoken in p["languages"] else page if page in p["languages"] else p["languages"][0]
    own, say = p["words"][language], lambda key: SAY[key][language].format(role=p["role"], company=p["company"])
    said = ask("masters.allowed", None, None, text, language, limits={"not_topics": p["not_topics"]}, stand_in={"ok": False, "why": "danger", "say": words.SAY[language]["care"][0]})
    if not said["ok"]:
        return Answer(kind="danger", language=language, sentences=words.SAY[language]["care"]) if said["why"] == "danger" else Answer(kind="not_mine", language=language, sentences=[say("not_mine")])
    if words.asks_who(text):
        return Answer(kind="ai", language=language, sentences=[say("ai")])
    if words.is_hello(text):
        return Answer(kind="hello", language=language, sentences=[own["greeting"]])
    asked, best, most = _roots(text, language), None, 0.0
    for fact in own["facts"] if asked else []:
        there = asked & _roots(fact["asks"], language)
        score = len(there) + 0.5 * len((asked - there) & _roots(fact["says"], language))
        if there and score / len(asked) >= ENOUGH and score > most:
            best, most = fact, score
    if not best:
        return Answer(kind="unsure", language=language, sentences=[say("unsure")])
    return Answer(kind="fact", language=language, sentences=[best["says"], *([own["goal"]] if own.get("goal") else [])], fact=best["asks"])


# ---- UMaster

def _row(c, id: UUID) -> dict:
    row = c.execute("select * from professions.profession where id = %s", (id,)).fetchone()
    if not row:
        raise Refused(404, "There is no such profession.", code="no_profession")
    return row


def _keep(c, me: Person, new: Settings, id: UUID | None) -> Profession:
    known = {a["avatar"]: a["name"] for a in _avatars(c)}
    if new.avatar not in known:
        raise Refused(422, "There is no such avatar.", "Choose one that was made.", code="no_avatar", field="avatar")
    values = (new.role, new.company, new.avatar, known[new.avatar], new.languages, Jsonb({k: v.model_dump() for k, v in new.words.items()}), new.not_topics, new.ready, new.practice)
    if id:
        _row(c, id)
        row = c.execute("""update professions.profession set role = %s, company = %s, avatar = %s, avatar_name = %s, languages = %s, words = %s, not_topics = %s, ready = %s, practice = %s
                           where id = %s returning *""", (*values, id)).fetchone()
    else:
        row = c.execute("""insert into professions.profession (role, company, avatar, avatar_name, languages, words, not_topics, ready, practice, made_by)
                           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning *""", (*values, me.id)).fetchone()
    events.audit(c, me, "professions.changed" if id else "professions.added", str(row["id"]), languages=new.languages, ready=new.ready, facts=sum(len(w.facts) for w in new.words.values()))
    return Profession(**row)


def _avatars(c) -> list[dict]:
    """[{"avatar", "name"}]: the avatars that were made, and Eitan, who is UAvatar's own."""
    found = {"eitan": "Eitan"} | {a["avatar"]: a["name"] for a in ask("knowledge.avatars", c, stand_in=[]) if re.fullmatch(r"[a-z0-9_-]{1,60}", a["avatar"])}
    return [{"avatar": k, "name": v} for k, v in sorted(found.items(), key=lambda x: x[1].lower())]


@router.get("/own")
def own(me: Person = need("platform_admin")) -> list[Profession]:
    with db.platform() as c:
        return [Profession(**r) for r in c.execute("select * from professions.profession order by made_at desc limit 200").fetchall()]


@router.get("/own/choices")
def choices(me: Person = need("platform_admin")) -> dict:
    with db.platform() as c:
        return {"avatars": _avatars(c), "example": json.loads(Path(__file__).with_name("example.json").read_text("utf-8"))}


@router.post("/own", status_code=201)
def add(new: Settings, me: Person = need("platform_admin")) -> Profession:
    with db.platform() as c:
        return _keep(c, me, new, None)


@router.put("/own/{id}")
def change(id: UUID, new: Settings, me: Person = need("platform_admin")) -> Profession:
    with db.platform() as c:
        return _keep(c, me, new, id)


@router.delete("/own/{id}", status_code=204)
def take_away(id: UUID, me: Person = need("platform_admin")) -> None:
    with db.platform() as c:
        _row(c, id)
        c.execute("delete from professions.profession where id = %s", (id,))
        events.audit(c, me, "professions.deleted", str(id))


@router.post("/own/{id}/try")
def try_it(id: UUID, asked: Question, me: Person = need("platform_admin")) -> Answer:
    with db.platform() as c:
        return answer(_row(c, id), asked.text, asked.language)


# ---- a visitor

@router.get("/ready", openapi_extra=OPEN)
def ready() -> list[dict]:
    with db.visitor() as c:
        rows = c.execute("select id, role, company, avatar, avatar_name, languages, words, practice from professions.profession where ready order by role limit 50").fetchall()
    return [{k: r[k] for k in ("id", "role", "company", "avatar", "avatar_name", "languages", "practice")} | {"greeting": {x: r["words"][x]["greeting"] for x in r["languages"]},
                                                                                                          "tries": {x: [f["asks"].split("?")[0].split("؟")[0] + ("؟" if x == "ar" else "?") for f in r["words"][x]["facts"][:3] if re.search("[?؟]", f["asks"])] for x in r["languages"]}} for r in rows]


@router.post("/ready/{id}/ask", openapi_extra=OPEN)
def asked_by_a_visitor(id: UUID, asked: VisitorAsks) -> Answer:
    with db.visitor() as c:
        row = _row(c, id)
    left = visits.question(asked.visit)
    return answer(row, asked.text, asked.language).model_copy(update={"left": left, "fact": ""})
