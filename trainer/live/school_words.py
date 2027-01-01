"""The messages of a class of the school to the avatar's service, `WS /avatars/{id}/class` (trainer/live/school.py). In a file of its own, without the tools for pictures: the tests of
the school check their own messages against it."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter


class ClassHello(BaseModel):
    type: Literal["hello"]
    face: str = Field("", pattern=r"^(practice|[\w.-]{1,120}:\d{2,5})?$")
    small: bool = False


class ClassSound(BaseModel):
    id: str = Field(max_length=80)
    file: str = Field(max_length=200)
    at: float = Field(ge=0)
    seconds: float = Field(ge=0)
    expression: str = Field("", max_length=40)


class ClassPlan(BaseModel):
    type: Literal["plan"]
    folder: str = Field("", max_length=120)
    mood: Literal["cheerful", "serious"] = "cheerful"
    sounds: list[ClassSound] = Field(max_length=500)


class ClassClock(BaseModel):
    type: Literal["clock"]
    t: float = Field(ge=0)
    playing: bool
    wait: float = Field(0, ge=0)
    rate: float = Field(1, ge=0.5, le=1.5)


class ClassAnswer(BaseModel):
    type: Literal["answer"]
    id: str = Field(max_length=80)
    file: str = Field("", max_length=200)
    expression: str = Field("", max_length=40)


class ClassHush(BaseModel):
    type: Literal["hush"]


FromClass = TypeAdapter(Annotated[ClassHello | ClassPlan | ClassClock | ClassAnswer | ClassHush, Field(discriminator="type")])
