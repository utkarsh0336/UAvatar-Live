"""One example of each thing in the contract. Nothing here is measured or real: it only shows the form."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .. import names
from ..lists import load
from . import models as m

BEGAN = datetime(2026, 12, 25, 9, 0, tzinfo=timezone.utc)
later = lambda minutes: BEGAN + timedelta(minutes=minutes)  # noqa: E731

dark = m.Check(name="light", ok=False, value=31, limit=m.Limit(min=50, max=238), say="Too dark")
face = m.Check(name="same face", ok=True, value=0.63, limit=m.Limit(min=0.5))
good = m.Photo(id="p1", place="head_front", file="photos/p1.jpg", size=(1024, 1024), checks=[m.Check(name="light", ok=True, value=171, limit=dark.limit)])
bad = m.Photo(id="p2", place="head_45_right", file="photos/p2.jpg", size=(1024, 1024), checks=[dark], problem="Too dark")
problem = m.Problem(say="The limit of ₹1,000 is reached. 57 of 110 parts are finished and kept.", do="go_on", button="Go on with a new limit")
voice = m.Voice(id="calm", name="Calm", state="done", file="voices/calm/try-01/voice.mp3", tries=1, about="A man with a warm, calm and clear voice", says=load("voice")["sample_sentence"])
moves = {x["id"]: x for x in load("movements")["movements"]}
clip = m.Clip(id="write2_1", name="Writing 4", group=load("movements")["groups"]["write"]["name"], seconds=81 / 16, state="done", file="clips/write2_1/try-02/clip.mp4",
              preview="clips/write2_1/try-02/clip.webp", tries=2, again="a finger was wrong", checks=[face])
pose = m.Result(id="write2", name="Writing at height 2", state="waiting", file="poses/write2/try-01/pose.png", tries=1, checks=[face], closer=[m.Closer(what="hand", left=0.78, top=0.3, width=0.2)],
                word="again", wrong="A hand is not right")
smile = m.Clip(id="smile", name="Smile", group="Facial expressions", seconds=81 / 16, state="running", tries=1)
cost = m.Cost(phase="training", place="practice", gpus=6, limit_inr=1000, began=BEGAN, seconds=6300, gpu_seconds=37800, inr=980, example=True)
progress = m.Progress(percent=52, seconds_left=2400, now=["Writing 5", "Smile"])
state = {"upload": ("done", 2, 2, ""), "check": ("done", 29, 29, "27 pictures, all sides"), "look": ("done", 9, 9, "Face match 0.63, needs 0.50"),
         "movements": ("running", 57, 80, ""), "voice": ("done", 3, 3, "97 % of the words understood, needs 95 %"), "face": ("running", 11, 17, "")}
short = dict(id="noor-3f2a", name="Noor", state="training", percent=52, face="photos/p1.jpg", changed=later(105), practice=True)
estimate = m.Estimate(gpus=6, seconds=9380, inr=2518, reserve_inr=504)
lesson = load("sample_lesson")
at = m.At(step="s09", part=2, stroke=1)
writing = m.Writing(**lesson["steps"][3]["parts"][0])
cue = m.Cue(at=12.4, seconds=81 / 16, step="s04", what="movement", id="write1_1", why="board.write")
for_teacher = m.ForTeacher(asked=later(90), lesson="equation-1", step="s09", question="Who will win the football game tonight?", why="another subject")
sound = m.Sound(type="sound", id="q1-answer1", at=31.2, seconds=1.9, words=[m.SpokenWord(word="Three", at=31.2, seconds=0.3)])

avatar = m.Avatar(
    **short, look="woman", created=BEGAN, voice_words="calm, about 35", voice="calm", yes=m.Yes(first=later(20)), progress=progress,
    steps=[m.Step(id=id, name=name, text=text, **dict(zip(("state", "done", "total", "result"), state.get(id, ())))) for id, (name, text) in names.STEPS.items()],
    parts=[m.Part(id=id, name=name, at="first" if id in ("pictures", "voices") else "second") for id, name in names.PARTS.items()], costs=[cost], photos=[good, bad],
    pictures=[m.Picture(id="head_front", name=names.PICTURES["head_front"], state="done", file="photos/p1.jpg", by_me=True, word="good"),
              m.Picture(id="head_back", name=names.PICTURES["head_back"], state="done", file="pictures/head_back/try-01/picture.jpg", tries=1)],
    voices=[voice], poses=[pose], movements=[clip], expressions=[smile],
    others=[m.Result(id="look", name=names.OTHERS["look"][1], state="done", file="look/try-01/look.safetensors", tries=1)])

head = m.Head(x=0.5, y=0.48, size=0.5, angle=-0.9)
EXAMPLES: dict[str, m.Model] = {type(e).__name__: e for e in (
    # an avatar
    avatar, m.Short(**short), problem, dark.limit, dark, bad, m.Upload(file="IMG_2041.HEIC", photo=bad, problem="Too dark"), pose, pose.closer[0], avatar.pictures[1], voice, clip,
    avatar.steps[3], m.Part(id="writing", name=names.PARTS["writing"], at="second", state="done", word="again", wrong="The hand covers the last sign.", items=["write2_1"], again=1),
    cost, progress, estimate,
    m.Place(id="runpod", name="RunPod, RTX 5090", about="Rented. It runs only while it works.", ready=False, why="Comes with prompt 13.", inr_per_hour=129.14, most_gpus=8,
            best_gpus=6, needs_limit=True, checking=m.Estimate(gpus=1, seconds=1400, inr=63, reserve_inr=13), training=[estimate]),
    m.Stopped(place="runpod", stopped=2, left=0, say="RunPod lists no machine of the Avatar Trainer any more."),
    for_teacher, m.Consent(file="consent/form.pdf", at=BEGAN, rented=False), avatar.yes,
    m.Event(id=214, at=later(105), kind="again", say="Writing 4 is made again: a finger was wrong.", state="training", progress=progress, item="movements/write2_1"),
    m.Leads(leads=[m.Lead(movement="to_board", name="Turning to the board", clips=3, there=True, on=False, at=BEGAN, seconds=3.1)], missing="The video model that follows a film is not at the rented place yet."), m.Lead(movement="to_board", name="Turning to the board", clips=3, there=True, on=False, at=BEGAN, seconds=3.1),
    # what a page sends
    m.UseLead(on=True),
    m.MovePhoto(place="head_45_left"), m.Delete(name="Noor"), m.StartCheck(), m.Approve(which="first", voice="calm"), m.Train(place="practice", gpus=6, limit_inr=1000),
    m.GoOnWith(limit_inr=2000), m.Verdict(part="writing", word="again", wrong="The hand covers the last sign.", items=["write2_1"]), m.Look(item="poses/write2", word="again", wrong="A hand is not right"), m.Export(what="everything"),
    # a job
    m.Job(id="noor-3f2a.movements.write2_1.2", avatar="noor-3f2a", place="desktop", kind="clip.make", step="movements", item="write2_1", name="Writing 4", attempt=2, needs=["poses/write2"],
          inputs={"first": "write2.png", "last": "write2.png"}, settings={"text": moves["write2_1"]["text"], "frames": 81, "size": 640, "seed": 2}, memory_gb=8, minutes=2),
    m.JobResult(job="noor-3f2a.movements.write2_1.2", files={"clip": "clip.mp4"}, checks=[face], place="desktop", gpu="RTX 3050", seconds=1290, memory_gb=7.4),
    # a lesson, cut short
    m.Lesson(**lesson | {"steps": lesson["steps"][:4], "questions": lesson["questions"][:1]}), m.LessonStep(**lesson["steps"][3]), m.LessonQuestion(**lesson["questions"][0]),
    m.LessonPlace(step="s09", part=2), writing, m.Spoken(**lesson["when_not_sure"]),
    # the browser in a live lesson
    at, m.Hello(type="hello", lesson="equation-1", at=at, face=True), m.Ready(type="ready", until=18), m.Stroke(type="stroke", at=at),
    m.Question(type="question", id="q1", at=at, text="What does 3x mean?"), m.Clear(type="clear", question="q1", clear=True), m.Pause(type="pause", at=at), m.GoOn(type="go_on"),
    m.Back(type="back"), m.Bye(type="bye"),
    # the server in a live lesson
    cue, m.Plan(type="plan", start=12, until=20, cues=[cue]), m.Line(type="line", step="s04", page=1, line=1, color="white", parts=[writing]), sound.words[0], sound,
    m.Caption(type="caption", at=31.2, seconds=1.9, text="Three x means three times x."),
    m.FacePicture(type="face", sound="s09", at=1.24, expression="neutral", label="Practice face", head=head), head,
    m.View(type="view", at=30, view="close"),
    m.Answer(type="answer", question="q1", heard="what does three x mean", sentences=["Three x means three times x.", "It is x, plus x, plus x."], sure=True, about_lesson=True,
             passed_on=False, sources=["equation-1"]),
    m.React(type="react", what="movement", id="listen_1", why="student.speaks, from the present pose"),
    m.Reaction(type="reaction", session_id="talk-1", turn_id=3, clause_id=0, phase="speaking", reaction="brow_raise", emotion="curious", intensity=0.45, attack_ms=200, hold_ms=600,
               release_ms=400, clock="output", offset_samples=26400, sample_rate=24000, expires_ms=800, confidence=0.9, source="answer_text", answer="call3", expression="waiting"),
    m.SideNote(type="side_note", question="q1", text="3x = x + x + x", at=33.5), m.Status(type="status", now="answering"), m.LiveProblem(type="problem", problem=m.Problem(
        say="The live face does not answer. The lesson goes on with recorded movements.")),
)}
