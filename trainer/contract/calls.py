"""Every call of the service (PLAN.md, section 5), as functions without a body. trainer/service gives them one: same names, same paths, same forms."""
from typing import Annotated, Literal

from fastapi import FastAPI, Form, Header, UploadFile, WebSocket
from fastapi.responses import FileResponse, StreamingResponse

from .models import (Approve, Avatar, AvatarId, Delete, Export, ForTeacher, GoOnWith, Lead, Leads, Look, MovePhoto, Place, Problem, Short, StartCheck, Stopped, Train, Upload, UseLead, Verdict)


def empty() -> FastAPI:
    """An app without calls. The contract and the service begin with the same one."""
    return FastAPI(title="Avatar Trainer", version="1", summary="Photos of one person become a teacher at a smart board. Only for the pages on this PC.",
                   responses={"4XX": {"model": Problem, "description": "One plain sentence, and what helps."}}, generate_unique_id_function=lambda route: route.name,
                   docs_url=None, redoc_url=None, telemetry={"tracing": False, "metrics": False, "logs": False})  # nothing from the internet, and nothing goes there


app = empty()

NAME, WORDS = Form(max_length=20), Form(max_length=80, description="Words about the voice.")
PERSON = Form(description="A real person: no photo is taken in without the signed form as `consent`.")
CLOTHES = Form(max_length=30, description="A piece and a colour of trainer/data/picture_texts.json, for example `shirt navy`; `own`: what he wears on my photos.")
RENTED = Form(description="The signed form allows it that rented machines get the photos.")


@app.post("/avatars", status_code=201)
def create(name: Annotated[str, NAME] = "", person: Annotated[Literal["ai", "real"], PERSON] = "ai", look: Annotated[Literal["man", "woman"], Form()] = "man",
           voice_words: Annotated[str, WORDS] = "", clothes: Annotated[str, CLOTHES] = "", rented: Annotated[bool, RENTED] = False, consent: UploadFile | None = None) -> Avatar:
    """A new avatar: a draft."""


@app.get("/avatars")
def avatars() -> list[Short]:
    """All avatars on this device."""


@app.post("/avatars/import", status_code=201)
def import_avatar(file: UploadFile) -> Avatar:
    """An avatar from the other device, as export wrote it. It never overwrites one that is here."""


@app.get("/avatars/{id}")
def avatar(id: AvatarId) -> Avatar:
    """State, eight steps, parts, checks, costs, problem, files."""


@app.patch("/avatars/{id}")
def change(id: AvatarId, name: Annotated[str | None, NAME] = None, person: Annotated[Literal["ai", "real"] | None, PERSON] = None,
           look: Annotated[Literal["man", "woman"] | None, Form()] = None, voice_words: Annotated[str | None, WORDS] = None, clothes: Annotated[str | None, CLOTHES] = None,
           voice: Annotated[str | None, Form(max_length=40, description="Another one of his four voices. What was made with the one before waits to be made again.")] = None,
           short: Annotated[bool | None, Form(description="Only the movements that a class cannot do without. It can be changed before every run.")] = None,
           rented: Annotated[bool | None, RENTED] = None, consent: UploadFile | None = None) -> Avatar:
    """A new name, and another one of his voices. Until the training also the rest. What is left out stays as it is."""


@app.delete("/avatars/{id}", status_code=204)
def delete(id: AvatarId, typed: Delete) -> None:
    """Everything of it goes."""


@app.post("/avatars/{id}/photos")
def photos(id: AvatarId, files: list[UploadFile], place: Annotated[str, Form()] = "") -> list[Upload]:
    """One or more photos. The answer says for each file which place it has and what the checks found. With `place` it is one photo for this place, and what was there
    goes. Without it the service finds the places."""


@app.patch("/avatars/{id}/photos/{photo}")
def move_photo(id: AvatarId, photo: str, to: MovePhoto) -> Avatar:
    """Another place for a photo."""


@app.delete("/avatars/{id}/photos/{photo}")
def delete_photo(id: AvatarId, photo: str) -> Avatar:
    """The photo goes."""


@app.post("/avatars/{id}/check")
def check(id: AvatarId, how: StartCheck) -> Avatar:
    """Step 2 begins: the missing pictures and four voices."""


@app.post("/avatars/{id}/approve")
def approve(id: AvatarId, yes: Approve) -> Avatar:
    """My first or my second yes."""


@app.post("/avatars/{id}/train")
def train(id: AvatarId, how: Train) -> Avatar:
    """Steps 3 to 7 begin. Only after the first yes."""


@app.post("/avatars/{id}/verdict")
def verdict(id: AvatarId, my: Verdict) -> Avatar:
    """A part is good, or has to be made again."""


@app.post("/avatars/{id}/look")
def look(id: AvatarId, my: Look) -> Avatar:
    """One picture or pose is good, or has to be made again, with my reason. Also after a stop, when not everything is there yet."""


@app.post("/avatars/{id}/stop")
def stop(id: AvatarId) -> Avatar:
    """Stops everything of this avatar. What is finished stays."""


@app.post("/avatars/{id}/go-on")
def go_on(id: AvatarId, how: GoOnWith) -> Avatar:
    """Goes on where it was stopped."""


@app.get("/avatars/{id}/events", response_class=StreamingResponse, responses={
    200: {"description": "Server-sent events. The data of each is one Event.", "content": {"text/event-stream": {"schema": {"$ref": "#/components/schemas/Event"}}}}})
def events(id: AvatarId, last_event_id: Annotated[int, Header()] = 0):
    """Progress while it happens. A new page first gets the last twenty sentences; after a lost connection it goes on behind the last number that the browser has seen."""


@app.get("/avatars/{id}/files/{path:path}", response_class=FileResponse)
def file(id: AvatarId, path: str, range: Annotated[str, Header()] = ""):
    """One picture, sound or clip. With ranges, so that a video can be jumped through. The sample lesson is a JSON file in the form of Lesson; its sounds lie beside it."""


@app.get("/avatars/{id}/questions")
def questions(id: AvatarId) -> list[ForTeacher]:
    """What this avatar could not answer in its lessons: the list for the human teacher, newest first."""


@app.post("/avatars/{id}/export", response_class=StreamingResponse, responses={200: {"description": "One zip.", "content": {"application/zip": {}}}})
def export_avatar(id: AvatarId, how: Export):
    """The avatar for the other device."""


@app.get("/leads")
def leads() -> Leads:
    """The large movements, and which of them have the film of a real adult to follow."""


@app.post("/leads", status_code=201)
def add_lead(movement: Annotated[str, Form(max_length=30)], film: UploadFile, consent: UploadFile, adult: Annotated[bool, Form(description="The person in the film is an adult.")]) -> Lead:
    """A film of this one movement, 1 to 8 seconds, and the form signed by the person in it. It takes the place of the one before, and leads only after it was switched on."""


@app.patch("/leads/{movement}")
def use_lead(movement: str, how: UseLead) -> Lead:
    """Whether the next clips of this movement follow the film."""


@app.delete("/leads/{movement}", status_code=204)
def delete_lead(movement: str) -> None:
    """The points and the form go, for example because the person takes the consent back."""


@app.get("/places")
def places(avatar: AvatarId | None = None) -> list[Place]:
    """Price, ready or why not, and an estimate for this avatar."""


@app.post("/places/stop-all")
def stop_all() -> list[Stopped]:
    """Ends every rented machine, and asks the providers for the proof."""


@app.websocket("/avatars/{id}/live")
def live(socket: WebSocket, id: AvatarId):
    """The live lesson. The browser sends FromBrowser, the server FromServer."""
