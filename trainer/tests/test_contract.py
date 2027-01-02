"""The contract: every call of the plan, one example of each thing, and a place for everything that the studio pages show today."""
import json
import re
import unittest
from pathlib import Path

from pydantic import TypeAdapter

from .. import contract, names
from ..contract import models
from ..contract.__main__ import HERE, TYPES, files, first_line
from ..contract.calls import app
from ..contract.examples import EXAMPLES
from ..lists import load
from ..settings import REPO

THINGS = {n: c for n, c in vars(models).items() if isinstance(c, type) and issubclass(c, models.Model) and c is not models.Model}
CALLS = """POST /avatars, PATCH /avatars/{id}, DELETE /avatars/{id}, GET /avatars, GET /avatars/{id}, POST /avatars/{id}/photos, PATCH /avatars/{id}/photos/{photo},
    DELETE /avatars/{id}/photos/{photo}, POST /avatars/{id}/check, POST /avatars/{id}/approve, POST /avatars/{id}/train, POST /avatars/{id}/verdict,
    POST /avatars/{id}/look, POST /avatars/{id}/stop, POST /avatars/{id}/go-on, GET /avatars/{id}/events, GET /avatars/{id}/questions, GET /avatars/{id}/files/{path}, POST /avatars/{id}/export, POST /avatars/import,
    GET /leads, POST /leads, PATCH /leads/{movement}, DELETE /leads/{movement}, GET /places, POST /places/stop-all, GET /avatars/{id}/live"""


class Contract(unittest.TestCase):
    def test_every_call_of_the_plan(self):
        doc = json.loads(files()["openapi.json"])
        self.assertEqual({f"{verb.upper()} {path}" for path, calls in doc["paths"].items() for verb in calls}, set(re.split(r",\s+", CALLS)))
        plan = (REPO / "docs/avatar-trainer/PLAN.md").read_text("utf-8").split("## 5. Calls and states")[1].split("States:")
        said = set(re.findall(r"/[a-z/{}-]+", plan[0]))
        for path in doc["paths"]:
            self.assertTrue({path, "/" + path.rsplit("/", 1)[1]} & said, f"{path} is not in the plan")  # the plan shortens some: "/avatars/{id}/stop   /go-on"
        for words in said:
            self.assertTrue(any(path.endswith(words) for path in doc["paths"]), f"{words} of the plan is missing")
        self.assertEqual(set(re.findall(r"`(\w+)`", plan[1].split("At the first yes")[0])), set(contract.words(contract.State)))

    def test_the_files_are_as_new_as_the_models(self):
        for name, text in files().items():
            self.assertEqual((HERE / name).read_text("utf-8"), text, f"{name} is old: python -m trainer contract")
        self.assertEqual(TYPES.read_text("utf-8").split("\n")[0], first_line(files()["openapi.json"]), "the types of the pages are old: python -m trainer contract")

    def test_one_example_of_each(self):
        self.assertEqual(set(THINGS), set(EXAMPLES))
        for name, example in json.loads(files()["examples.json"]).items():
            self.assertEqual(THINGS[name].model_validate(example), EXAMPLES[name])

    def test_every_message_of_a_live_lesson(self):
        for kind, words in ((models.FromBrowser, "hello ready stroke question clear pause go_on back bye"),
                            (models.FromServer, "plan line sound caption face view answer side_note react reaction status problem")):
            mine = {e.type: e for e in EXAMPLES.values() if hasattr(e, "type")}
            for word in words.split():
                self.assertEqual(TypeAdapter(kind).validate_json(mine[word].model_dump_json()), mine[word])
            self.assertEqual(len(TypeAdapter(kind).json_schema()["oneOf"]), len(words.split()))

    def test_wrong_values_are_named_in_one_sentence(self):
        for thing, value, words in ((models.Train, {"place": "practice", "gpus": 9}, "gpus: .* 8"), (models.Train, {"place": "moon", "gpus": 1}, "place: "),
                                    (models.Approve, {"which": "third"}, "which: "), (models.Delete, {"nme": "x"}, "name: "),
                                    (models.Train, {"place": "modal", "gpus": 1, "limit_inr": -1}, "limit_inr"), (models.MovePhoto, {"place": "head_back", "key": 1}, "key: ")):
            with self.subTest(value), self.assertRaises(contract.ValidationError) as e:
                thing.model_validate(value)
            self.assertRegex(contract.sentence(e.exception), words)

    def test_the_eight_steps_and_the_parts_have_names(self):
        self.assertEqual(list(names.STEPS), contract.words(contract.StepId))
        self.assertEqual(list(names.PARTS), contract.words(contract.PartId))


# What the studio pages show today, and where it comes from. "-": only the preview needs it, or it is a fixed text of the page.
PAGES = {
    "data.ts": """
        media Avatar.photos            PLACES Avatar.photos           PLACES.id Photo.place          PLACES.label Picture.name      PLACES.sample Short.example
        PLACES.better Short.example    PlaceId Photo.place            PICTURES Avatar.pictures       PHOTO_RULES Check.limit
        PLANS Place.training           PLANS.cards Estimate.gpus      PLANS.time Estimate.seconds    PLANS.cost Estimate.inr        RECOMMENDED Place.best_gpus
        CARD_PRICE Place.inr_per_hour  MOMENTS Avatar.progress        MOMENTS.label Cost.seconds     MOMENTS.done Progress.percent  MOMENTS.left Progress.seconds_left
        MOMENTS.cost Cost.inr          MOMENTS.note Estimate.reserve_inr
        StepState Step.state           TRAINING Avatar.steps          TRAINING.name Step.name        TRAINING.text Step.text        TRAINING.state Step.state
        TRAINING.count Step.done       TRAINING.result Step.result
        VOICES Avatar.voices           VOICES.name Voice.name         VOICES.file Voice.file         VOICE_TEXT Voice.says
        NOA_VOICE Avatar.voices        NOA_VOICE.file Voice.file      NOA_VOICE.text Voice.says
        NEW_MOVES Avatar.movements     NEW_MOVES.file Clip.preview    NEW_MOVES.text Clip.name       NEW_MOVES.again Clip.again
        MOVEMENTS Clip.group           EXPRESSIONS Avatar.expressions PARTS Avatar.parts             Part Part.name                 TRIES Part.most_again
        Scene Lesson.steps             Scene.picture LessonStep.event Scene.alt Clip.name            Scene.sound LessonStep.audio   Scene.who LessonQuestion.student
        Scene.text LessonStep.say
        LESSON Lesson.steps            LESSON.picture LessonStep.event   LESSON.alt Clip.name        LESSON.sound LessonStep.audio  LESSON.text LessonStep.say
        QUESTION Lesson.questions      QUESTION.picture LessonStep.event QUESTION.alt Clip.name      QUESTION.sound LessonQuestion.question_audio
        QUESTION.who LessonQuestion.student                           QUESTION.text LessonQuestion.answer
        NOA_LESSON Lesson.steps        NOA_LESSON.picture LessonStep.event  NOA_LESSON.alt Clip.name NOA_LESSON.sound LessonStep.audio  NOA_LESSON.text LessonStep.say
        GALLERY Avatar.pictures        GALLERY.file Picture.file      GALLERY.text Picture.name""",
    "store.ts": """
        Photo Avatar.photos            Photo.url Photo.file           Photo.problem Photo.problem    Photo.sample Short.example
        Stage Avatar.state             STAGE Avatar.state             STAGE.draft Avatar.state       STAGE.training Avatar.state    STAGE.check Avatar.state
        STAGE.ready Avatar.state
        Own Avatar.id                  Own.id Avatar.id               Own.name Avatar.name           Own.stage Avatar.state         Own.noa Avatar.example
        Own.photos Avatar.photos       Own.person Avatar.person       Own.consent Consent.file       Own.voiceWords Avatar.voice_words
        Own.cards Cost.gpus            Own.voice Avatar.voice         Own.moment Progress.percent    Own.verdict Part.word          Own.redoing Part.state
        Own.redone Part.new            Own.tries Part.again
        useAvatars -                   find -                         change -                       remove -                       create -
        isTheirs Short.example         called Avatar.name             release -                      samplePhotos Short.example     checkPhoto Photo.checks""",
}


def shown(text: str) -> set[str]:
    """Everything that a file of the pages exports, and the fields of its objects."""
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", re.sub(r'"(?:[^"\\\n]|\\.)*"|`[^`]*`', '""', text), flags=re.S)
    found = set()
    for kind, name, body in re.findall(r"^export (?:async )?(const|type|interface|function) (\w+)(.*?)(?=^(?:export|const|let|function|type|async)\b|\Z)", text, re.S | re.M):
        found.add(name)
        if kind != "function" and "=>" not in body:
            found |= {f"{name}.{field}" for field in re.findall(r"(?:^|[{\[,;\n])\s*(\w+)\??:", body)}
    return found


class Pages(unittest.TestCase):
    studio = REPO / "frontend/src/studio"

    def test_everything_that_the_pages_show_has_its_place_in_the_contract(self):
        for file, table in PAGES.items():
            words = table.split()
            places = dict(zip(words[::2], words[1::2]))
            self.assertEqual(shown((self.studio / file).read_text("utf-8")), set(places), f"{file} shows something else than this table says")
            for what, place in places.items():
                if place != "-":
                    thing, field = place.split(".")
                    self.assertIn(field, THINGS[thing].model_fields, f"{what} of {file}")

    def test_the_numbers_of_the_pages_are_those_of_the_lists(self):
        text = (self.studio / "data.ts").read_text("utf-8")
        block = lambda name: re.search(rf"^export const {name}\b.*?= (.*?);$", text, re.S | re.M)[1]
        texts = lambda name, field="": re.findall(rf'{field and field + ": "}"([^"]+)"', block(name))
        self.assertEqual([(file.replace("-", "_"), words) for file, words in re.findall(r'\["([^"]+)", "([^"]+)"\]', block("GALLERY"))], list(names.PICTURES.items()))
        self.assertEqual(int(block("PICTURES")), len(names.PICTURES))
        self.assertEqual(len(texts("PLACES", "id")), len(names.UPLOAD))
        self.assertEqual([int(n) for n in re.findall(r'", (\d+)\]', block("MOVEMENTS"))], [g["clips"] for g in load("movements")["groups"].values()])
        self.assertEqual(len(texts("EXPRESSIONS")), len(load("expressions")["expressions"]))
        self.assertEqual(texts("TRAINING", "name"), [name for name, _ in names.STEPS.values()])
        self.assertEqual(texts("PARTS"), list(names.PARTS.values())[2:])
        self.assertEqual(texts("VOICES", "name"), [v["name"] for v in load("voice")["voices"]])
        self.assertEqual(json.loads(block("VOICE_TEXT")), load("voice")["sample_sentence"])
        self.assertEqual(int(block("TRIES")), names.MOST_AGAIN)
        most = next(m.le for m in models.Train.model_fields["gpus"].metadata if hasattr(m, "le"))
        self.assertEqual([int(n) for n in re.findall(r"cards: (\d)", block("PLANS"))], list(range(1, most + 1)))
