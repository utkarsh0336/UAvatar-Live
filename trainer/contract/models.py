"""What the pages, the service, the jobs and the live lesson say to each other: docs/avatar-trainer/PLAN.md, sections 3, 5, 7 and 10.

One class for each thing. The text below a field says what it means. Both go into openapi.json, and the types of the pages are made from that.
"""
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", use_attribute_docstrings=True, json_schema_serialization_defaults_required=True)


type Time = AwareDatetime
type Rupees = Annotated[float, Field(ge=0)]
type Seconds = Annotated[float, Field(ge=0)]
type AvatarId = Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$", description="The name of its folder. It never changes, also when the avatar gets a new name.")]
type FilePath = Annotated[str, Field(description='A path in the folder of the avatar, for GET /avatars/{id}/files/{path}. "": there is none yet. A new version always has a new path.')]
type State = Annotated[Literal["draft", "checking", "first_yes", "training", "second_yes", "ready", "stopped", "failed"], Field(
    description="first_yes and second_yes wait for me. stopped (by me or by my limit) and failed (with a reason) can come from any working state.")]
type Phase = Annotated[Literal["checking", "training"], Field(description="checking makes the missing pictures and four voices, training does everything after the first yes.")]
type StepId = Literal["upload", "check", "look", "movements", "voice", "face", "teach", "publish"]
type PartId = Annotated[Literal["pictures", "voices", "look", "movements", "expressions", "voice", "writing", "questions"], Field(
    description="pictures and voices belong to the first yes, the other six to the second.")]
type PlaceId = Literal["practice", "desktop", "amd", "modal", "runpod"]
type Word = Annotated[Literal["", "good", "again"], Field(description='My word on it. "": I have not judged it yet.')]


# --- sections 3 and 5: an avatar ---
class Problem(Model):
    """One plain sentence, and the one button that helps. Every answer with a status from 400 on has this form."""

    say: str
    do: Literal["", "go_on", "photos", "consent", "check", "approve", "train", "places", "setup"] = ""
    """Where the button leads. "": there is nothing to press."""
    button: str = ""


class Limit(Model):
    """What a value has to keep, as in trainer/data/checks.json: a number, or words."""

    min: float | None = None
    max: float | None = None
    unit: str = ""
    must: str = ""
    note: str = ""


class Check(Model):
    """One check of a photo or of a result."""

    name: str
    """As in trainer/data/checks.json, for example "same face"."""
    ok: bool | None
    """null: it could not be made on this device, or it needs my own eyes."""
    value: float | None = None
    limit: Limit = Limit()
    say: str = ""
    """One sentence for me. "": all is well."""


class Photo(Model):
    """A photo that I uploaded. Place, time and camera are removed from the file before it is stored."""

    id: str
    place: str = ""
    """Which of the 27 pictures it is, for example "head_45_left". "": the program is not sure, I choose."""
    by_me: bool = False
    """I chose this place myself."""
    file: FilePath
    size: tuple[int, int]
    """Width and height in pixels."""
    checks: list[Check] = []
    problem: str = ""
    """What is wrong with it. "": it is good."""


class Upload(Model):
    """What became of one file that I sent."""

    file: str
    """Its name on my device."""
    photo: Photo | None = None
    """null: it was not taken in."""
    problem: str = ""


class Closer(Model):
    """A part of a picture that I look at in large before I say "good": the eyes and the hands are wrong most often."""

    what: Literal["eyes", "hand"]
    left: float
    """As parts of the width of the picture, 0 to 1. The eyes are twice as wide as high, a hand is a square."""
    top: float
    """As part of the height."""
    width: float


class Result(Model):
    """What the pages show of everything that the module makes."""

    id: str
    name: str
    """In plain words."""
    state: Literal["missing", "waiting", "running", "done", "failed"] = "missing"
    file: FilePath = ""
    """The version that was chosen."""
    preview: FilePath = ""
    """A small still picture of a clip."""
    at: Time | None = None
    """When this version was finished."""
    practice: bool = False
    """A stand-in from practice mode. The page says so."""
    tries: int = 0
    refused: int = 0
    """So many tries in a row were not good enough. After eight a clip is given up."""
    again: str = ""
    """Why it was made again, for example "a finger was wrong"."""
    problem: str = ""
    """Why no try was good enough."""
    checks: list[Check] = []
    closer: list[Closer] = []
    word: Word = ""
    wrong: str = ""
    """What is wrong with this one, in my words. It is made again with the next start."""


class Picture(Result):
    """One of the 27 pictures of an avatar."""

    by_me: bool = False
    """My own photo. Otherwise the module made it."""


class Voice(Result):
    """One of the four voices to choose from."""

    about: str
    """The description from which it was made."""
    says: str
    """The sentence in the sound file."""


class Clip(Result):
    """One of the 80 movements or 16 facial expressions."""

    group: str
    """In plain words, for example "Talking with the hands"."""
    seconds: Seconds


class Step(Model):
    """One of the eight steps."""

    id: StepId
    name: str
    text: str
    """What happens in it."""
    state: Literal["waiting", "running", "done", "failed"] = "waiting"
    done: int = 0
    total: int = 0
    result: str = ""
    """What came out, for example "Face match 0.63, needs 0.50"."""


class Part(Model):
    """One thing that I judge as a whole."""

    id: PartId
    name: str
    at: Literal["first", "second"]
    """At which yes."""
    state: Literal["waiting", "running", "done"] = "waiting"
    word: Word = ""
    wrong: str = ""
    """What is wrong, in my words."""
    items: list[str] = []
    """The single items that I named. None: the whole part."""
    made: list[str] = []
    """Everything that belongs to it, as in the field `item` of an Event."""
    new: bool = False
    """It was made again and I have not judged the new version yet."""
    again: int = 0
    most_again: int = 3


class Cost(Model):
    """One run: where, how long, for how much. In the list of an avatar the newest is the last one; it grows while it runs."""

    phase: Phase
    place: PlaceId
    gpus: int
    limit_inr: Rupees | None = None
    """My limit, a wall. null: this place costs nothing."""
    began: Time
    ended: Time | None = None
    end: Literal["", "done", "me", "limit", "failed"] = ""
    """Who or what ended it."""
    seconds: Seconds = 0
    gpu_seconds: Seconds = 0
    inr: Rupees = 0
    example: bool = False
    """Practice: the rupees are examples, nothing is charged."""


class Progress(Model):
    """How far the present run is."""

    percent: Annotated[int, Field(ge=0, le=100)]
    seconds_left: Seconds
    """An estimate."""
    now: list[str] = []
    """What is being made at this moment, one entry for each GPU."""


class Estimate(Model):
    """Time and cost of the open work of an avatar on so many GPUs."""

    gpus: int
    seconds: Seconds
    inr: Rupees
    """With the reserve."""
    reserve_inr: Rupees


class Place(Model):
    """Where jobs can run."""

    id: PlaceId
    name: str
    about: str
    ready: bool
    why: str = ""
    """Why it is not ready."""
    example: bool = False
    """Practice: time and rupees are examples, nothing is charged."""
    inr_per_hour: Rupees
    """For one GPU."""
    most_gpus: int
    best_gpus: int
    """The number that the page suggests."""
    needs_limit: bool
    """Rented: it never starts without my limit in rupees."""
    running: int = 0
    """Machines that are at work now."""
    checking: Estimate | None = None
    """For the avatar that was asked for. null: nothing is open."""
    training: list[Estimate] = []
    """For 1, 2, 3 ... GPUs."""
    training_short: Estimate | None = None
    """The same for one GPU, with `short`. null: nothing of it is open."""


class Stopped(Model):
    """The proof after "stop everything": what the provider itself says."""

    place: PlaceId
    stopped: int
    left: int
    """Machines that the provider still lists. It has to be 0."""
    say: str


class Consent(Model):
    """The signed form of a real person."""

    file: FilePath
    at: Time
    rented: bool
    """The form allows it that rented machines get the photos."""


class Yes(Model):
    """My two approvals, with their time."""

    first: Time | None = None
    second: Time | None = None


class Short(Model):
    """One avatar in the list."""

    id: AvatarId
    name: str
    state: State
    percent: int = 0
    face: FilePath = ""
    changed: Time
    practice: bool = False
    """Some of its results are stand-ins from practice mode."""
    example: bool = False
    """The sample avatar of the kit."""


class Avatar(Short):
    """Everything about one avatar. avatar.json in its folder has this form too."""

    person: Literal["ai", "real"] = "ai"
    look: Literal["man", "woman"] = "man"
    """How the texts for the picture and video models call the person."""
    about: str = ""
    created: Time
    version: int = 0
    """Counts up each time that I publish it."""
    voice_words: str = ""
    """My own words about the voice."""
    clothes: str = ""
    """What he wears: a piece and a colour of trainer/data/picture_texts.json, for example "shirt navy". Empty: what he wears on my photos."""
    short: bool = False
    """Only what a class with the one fixed camera cannot do without (18 of the 80 movements, and the calm face). He is ready with these; the others can follow with a later run."""
    without: list[str] = []
    """Movements and faces that did not succeed, and that I left out: he is ready without them, and the lesson does something else there."""
    voice: str = ""
    """The voice that I chose."""
    consent: Consent | None = None
    yes: Yes = Yes()
    before: Phase | None = None
    """After a stop: what go_on leads back to."""
    problem: Problem | None = None
    progress: Progress | None = None
    """null: nothing runs."""
    steps: list[Step] = []
    parts: list[Part] = []
    costs: list[Cost] = []
    photos: list[Photo] = []
    pictures: list[Picture] = []
    voices: list[Voice] = []
    poses: list[Result] = []
    movements: list[Clip] = []
    expressions: list[Clip] = []
    others: list[Result] = []
    """What is made without a page of its own: the look add-on, the parts of the voice, the lips, the sample lesson."""


class Event(Model):
    """One line of GET /avatars/{id}/events. After a lost connection the browser sends the last number it has seen, and the rest follows."""

    id: int
    at: Time
    kind: Literal["state", "progress", "result", "again", "lost", "info", "gone"]
    """state, result, again: ask for the avatar again. lost: a GPU dropped out. gone: the avatar was deleted."""
    say: str = ""
    """One plain sentence for the page. "": there is nothing to say."""
    state: State
    progress: Progress | None = None
    item: str = ""
    """The result that is new, for example "movements/point_2"."""


# --- section 5: what a page sends ---
class MovePhoto(Model):
    """Another place for a photo."""

    place: str


class Lead(Model):
    """One large movement, and the film of a real adult that leads it. The film is not kept: only the points of the joints, and the signed form."""

    movement: str
    """As in trainer/service/leads.py, for example "to_board"."""
    name: str
    clips: int
    """So many of his movements follow it."""
    there: bool
    on: bool
    """It leads at a real place. Never tried with the real model yet, so nothing switches it on by itself."""
    at: Time | None = None
    seconds: float = 0.0


class Leads(Model):
    leads: list[Lead]
    missing: str = ""
    """Why no film can lead yet: the video model for it is not at the rented place. "": nothing is missing."""


class UseLead(Model):
    on: bool


class Delete(Model):
    """Everything of the avatar goes. It needs the name, typed by me."""

    name: str


class StartCheck(Model):
    """Step 2: the missing pictures and four voices."""

    place: PlaceId = "practice"
    limit_inr: Rupees | None = None


class Approve(Model):
    """The first yes needs the voice that I chose. The second publishes."""

    which: Literal["first", "second"]
    voice: str = ""


class Train(Model):
    """My yes to this one run. A rented place does not start without a limit."""

    place: PlaceId
    gpus: Annotated[int, Field(ge=1, le=8)]
    limit_inr: Rupees | None = None


class GoOnWith(Model):
    """Goes on where it was stopped. null: as before."""

    place: PlaceId | None = None
    gpus: Annotated[int, Field(ge=1, le=8)] | None = None
    limit_inr: Rupees | None = None
    leave_out: bool = False
    """After a training that broke off because some movements or faces did not succeed: without them."""


class Verdict(Model):
    """My word on a part, or on single items of it. "again" leads back to checking or training, only for this. Every other word takes a mark back."""

    part: PartId
    word: Word
    """"": I take my word back."""
    wrong: Annotated[str, Field(max_length=300)] = ""
    items: list[str] = []
    """None: the whole part."""
    start: bool = True
    """false: "again" only marks. The next check or training makes everything that is marked, in one run."""


class Look(Model):
    """My word on one result, while I look at them one after the other. "again" only marks: the next check or training makes it, together with the others."""

    item: str
    """As in the field `item` of an Event, for example "poses/ready"."""
    word: Word
    wrong: Annotated[str, Field(max_length=300)] = ""


class Export(Model):
    """The whole avatar as one zip for the other device, or only what was chosen."""

    what: Literal["chosen", "everything"] = "chosen"


# --- section 7: jobs ---
type JobKind = Literal["picture.make", "pose.make", "look.train", "clip.make", "clip.finish", "voice.make", "voice.read", "voice.train", "voice.prove",
                       "face.film", "lesson.make"]


class Job(Model):
    """job.json: one piece of work. `python -m trainer.run_job <folder>` does it, the same way on every place."""

    id: str
    avatar: AvatarId
    place: PlaceId
    """Where it is done. practice: only a stand-in is made."""
    kind: JobKind
    step: StepId
    item: str
    """What it makes: a picture, a pose, a movement, an expression, a voice."""
    name: str
    """In plain words."""
    attempt: Annotated[int, Field(ge=1)]
    """Which try this is."""
    needs: list[str] = []
    """Results that have to be there first, for example "poses/write2"."""
    inputs: dict[str, str] = {}
    """Name of the input: file in the folder in/."""
    settings: dict[str, JsonValue] = {}
    memory_gb: float
    minutes: float
    """Expected."""


class JobResult(Model):
    """result.json. It is written last: a job folder that has one is complete. A check that failed is normal work, not an error."""

    job: str
    error: str = ""
    """What broke, in one sentence. "": it worked."""
    files: dict[str, str] = {}
    """Name of the result: file in the folder out/."""
    checks: list[Check] = []
    closer: list[Closer] = []
    place: PlaceId
    gpu: str = ""
    seconds: Seconds
    memory_gb: float = 0
    practice: bool = False


# --- section 10: a lesson, in the form of trainer/data/sample_lesson.json ---
type LessonEvent = Literal["lesson.start", "lesson.end", "speak", "speak.together", "speak.apart", "speak.bigger", "speak.smaller", "speak.equal", "speak.steps",
                           "board.write", "board.point", "board.underline", "board.circle", "board.new_page", "board.show", "ask.class"]


class Writing(Model):
    """A few signs on the board, and the words that are spoken with them."""

    say: str
    write: str
    at: Seconds
    """The second in the sound file at which the words begin. Its strokes start there."""
    speech_seconds: Seconds
    write_seconds: Seconds


class LessonStep(Model):
    """One small step of a lesson. Its event chooses the movement, after choice_rules.json."""

    id: str
    event: LessonEvent
    say: str = ""
    audio: str = ""
    """Its sound file."""
    seconds: Seconds
    line: Annotated[int, Field(ge=1, le=5)] | None = None
    """The line on the page of the board."""
    height: Annotated[int, Field(ge=1, le=4)] | None = None
    """The pose in which he writes."""
    color: Literal["", "white", "yellow", "blue"] = ""
    parts: list[Writing] = []
    target: str = ""
    """What he points at."""
    wait: Seconds = 0
    """So long he waits after a question to the class."""
    expression: str = ""
    """Another facial expression than the rule would take."""


class LessonPlace(Model):
    step: str
    part: int | None = None


class LessonQuestion(Model):
    """A question that is asked in the sample lesson, with its answer."""

    id: str
    student: str
    at: LessonPlace
    about: Literal["the lesson", "something else"]
    question: str
    shown: str = ""
    """How the question is written, if not as it is spoken."""
    ready_sentence: str | None = None
    """What he says at once, while the answer is being made."""
    answer: list[str]
    side_note: str = ""
    then: str | None = None
    note: str = ""
    question_audio: str
    ready_sentence_audio: str = ""
    answer_audio: list[str]
    then_audio: str = ""
    seconds: Seconds


class Spoken(Model):
    say: str
    audio: str


class Lesson(Model):
    """A lesson: a list of small steps. The timeline gives every sentence, stroke and pose its time."""

    id: str
    title: str
    teacher: str
    language: str
    direction: Literal["ltr", "rtl"]
    mood: Literal["cheerful", "serious"]
    """In a serious lesson nobody smiles, praises or laughs."""
    about: str = ""
    sound_minutes: float
    with_turns: str = ""
    practice_voice: str = ""
    stroke_seconds: str = ""
    when_not_sure: Spoken
    steps: list[LessonStep]
    questions: list[LessonQuestion] = []

    def sounds(self) -> list[str]:
        """Every sound file that it needs."""
        asked = [s for q in self.questions for s in (q.question_audio, q.ready_sentence_audio, *q.answer_audio, q.then_audio)]
        return [s for s in (*(step.audio for step in self.steps), *asked, self.when_not_sure.audio) if s]


# --- section 10: live messages from the browser ---
class At(Model):
    """An exact place in the lesson."""

    step: str
    part: int = 0
    stroke: int = 0


class Hello(Model):
    """The first message."""

    type: Literal["hello"]
    lesson: str
    at: At | None = None
    """After a lost connection: go on here. null: from the beginning."""
    face: bool = False
    """Send the pictures of the live face too."""


class Ready(Model):
    """The clips and sounds up to this second of the lesson are loaded."""

    type: Literal["ready"]
    until: Seconds


class Stroke(Model):
    """This stroke is drawn."""

    type: Literal["stroke"]
    at: At


class Question(Model):
    """The lesson has stopped in the browser already. A typed question has its text. A spoken one is a message with "begins", then its sound as binary
    messages (16 bit, 16,000 values a second, one channel), then a message with "ends"."""

    type: Literal["question"]
    id: str
    at: At
    text: str = ""
    sound: Literal["", "begins", "ends"] = ""


class Clear(Model):
    """The answer to "Is it clear now?"."""

    type: Literal["clear"]
    question: str
    clear: bool


class Pause(Model):
    type: Literal["pause"]
    at: At


class GoOn(Model):
    type: Literal["go_on"]


class Back(Model):
    """One step back."""

    type: Literal["back"]


class Bye(Model):
    type: Literal["bye"]


type FromBrowser = Annotated[Hello | Ready | Stroke | Question | Clear | Pause | GoOn | Back | Bye, Field(discriminator="type")]


# --- section 10: live messages from the server. All seconds are those of the clock of the lesson, which the browser has. ---
class Cue(Model):
    """One row of the timeline: what begins at which second."""

    at: Seconds
    seconds: Seconds
    step: str
    what: Literal["say", "write", "movement", "expression", "view", "page", "wait"]
    id: str = ""
    """Which movement, expression or view."""
    speed: float = 1
    """Turning, walking and raising the stylus may play up to 1.3 times as fast."""
    why: str = ""
    """The rule that chose it."""


class Plan(Model):
    """What comes next, at least two seconds ahead. It replaces what was planned from `start` to `until`."""

    type: Literal["plan"]
    start: Seconds
    until: Seconds
    """Up to here everything is planned: the browser waits there if no newer plan has come. The end of the lesson in its last plan."""
    cues: list[Cue]


class Line(Model):
    """What he writes into one line of the board."""

    type: Literal["line"]
    step: str
    page: int
    line: int
    color: Literal["white", "yellow", "blue"]
    parts: list[Writing]


class SpokenWord(Model):
    word: str
    at: Seconds
    seconds: Seconds


class Sound(Model):
    """One sentence."""

    type: Literal["sound"]
    id: str
    at: Seconds
    seconds: Seconds
    file: FilePath = ""
    """"": the sound follows as the next binary message (WAV)."""
    words: list[SpokenWord] = []
    question: str = ""
    """It belongs to the answer to this question. While the lesson stands still, its clock does too: these sounds are played one after the other as they
    come, `at` is 0, and the seconds of the words count from the beginning of the sound."""
    text: str = ""
    """The sentence, for the caption of an answer."""
    silent: bool = False
    """This device has no voice: no binary message follows. The text is shown for `seconds`."""


class Caption(Model):
    type: Literal["caption"]
    at: Seconds
    seconds: Seconds
    text: str
    who: str = ""
    """"": the teacher."""


class Head(Model):
    """Where a head is in a picture or a clip. All as shares of the width of the picture."""

    x: float
    """The middle between forehead and chin."""
    y: float
    size: float
    """From the forehead to the chin, as with a closed mouth."""
    angle: float = 0
    """To one shoulder, in degrees; clockwise is positive."""


class FacePicture(Model):
    """One picture of the live face. The JPEG is the next binary message. A picture that comes too late is dropped."""

    type: Literal["face"]
    sound: str
    """The id of the sentence that he speaks in it."""
    at: Seconds
    """From the beginning of this sentence. After its end a few more follow, until the mouth is closed."""
    expression: str
    label: str = ""
    """"Practice face": a stand-in that moves only the mouth of the still picture with the loudness."""
    head: Head | None = None
    """Where his head is in this picture, to put the face on the moving body."""


class View(Model):
    type: Literal["view"]
    at: Seconds
    view: Literal["close", "board", "full"]


class Answer(Model):
    """The answer to a question. Its sentences are spoken as sounds."""

    type: Literal["answer"]
    question: str
    heard: str
    """What was understood of a spoken question."""
    sentences: list[str]
    sure: bool
    about_lesson: bool
    passed_on: bool
    """It is on the list for the human teacher."""
    sources: list[str] = []


class SideNote(Model):
    """A short note beside the lesson on the board."""

    type: Literal["side_note"]
    question: str
    text: str
    at: Seconds


class React(Model):
    """What his body or his face does while the lesson stands still, from the present pose."""

    type: Literal["react"]
    what: Literal["movement", "expression"]
    id: str
    why: str


class Reaction(Model):
    """One small reaction while he listens, thinks or speaks, timed by the sound (docs/REACTIONS.md). Only with TRAINER_REACTIONS=1, and only to a page that said
    that it can read it. The last three fields say what this avatar has for it; who does not know them draws the reaction in his own way."""

    type: Literal["reaction"]
    v: Literal[1] = 1
    session_id: str = Field(min_length=1, max_length=64)
    turn_id: int = Field(ge=0)
    clause_id: int = Field(ge=0)
    phase: Literal["listening", "thinking", "speaking"]
    reaction: Literal["nod", "double_nod", "slow_lids", "brow_raise", "warm_smile", "soft_concern", "brief_surprise", "head_tilt", "still", "firm", "focused"]
    """focused: attentive, the brows a little together, for a difficulty with the matter. No sadness in it."""
    emotion: Literal["neutral", "glad", "serious", "surprised", "curious"]
    """His own manner. Never a statement about a student."""
    intensity: float = Field(ge=0, le=1)
    attack_ms: int = Field(ge=60, le=1500)
    hold_ms: int = Field(ge=0, le=8000)
    release_ms: int = Field(ge=80, le=3000)
    clock: Literal["input", "output"]
    """input: the sound of the student since the talk was opened. output: what was heard of this answer."""
    offset_samples: int = Field(ge=0)
    sample_rate: int = Field(ge=8000, le=48000)
    expires_ms: int = Field(ge=100, le=5000)
    confidence: float = Field(ge=0, le=1)
    source: Literal["words", "pause", "opt_in_sign", "lesson", "answer_text"]
    answer: str = ""
    """The answer whose sound is the clock (Sound.question); "" for the clock input."""
    expression: str = ""
    """The id of the expression that comes nearest to it."""
    movement: str = ""
    """The id of a movement from the present pose, or "": only the face."""
    line: int | None = None
    """Only while the student still speaks (TRAINER_INTERACTION=listen), else not sent: which line of his it belongs to, from 1. Then `clause_id` counts inside the line."""
    rev: int | None = None
    """The number of the guess of the ear, rising."""
    stable: int | None = None
    """The sample up to which the words are sure."""


class ForTeacher(Model):
    """A question that he could not answer. It waits for the human teacher. No name and no sound is kept."""

    asked: Time
    lesson: str
    step: str
    question: str
    why: str


class Status(Model):
    type: Literal["status"]
    now: Literal["loading", "teaching", "listening", "thinking", "answering", "paused", "ended"]
    say: str = ""


class LiveProblem(Model):
    """Something does not work. The lesson goes on in a simpler way where it can."""

    type: Literal["problem"]
    problem: Problem


type FromServer = Annotated[Plan | Line | Sound | Caption | FacePicture | View | Answer | SideNote | React | Reaction | Status | LiveProblem, Field(discriminator="type")]
