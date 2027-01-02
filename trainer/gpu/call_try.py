"""The live call, measured as it really is, on one rented card (row L11 of docs/STRICT_INTERACTION.md): Nancy, Jarvis and Eitan, the same script, twenty tries for each way.

    python -m trainer gpu call [--who nancy,jarvis,eitan] [--cost]    inside the limit t_call, at most 60 minutes, whatever the limit
    python -m trainer gpu call --table                                the table of what was measured, for docs/STRICT_INTERACTION.md

After them, with the picture of the first one: a talk in Spanish, in Hindi and in Hebrew (TALKS) with the better ear for all four (large-v3-turbo), the hum and the single words of five voices
over his answer, VoxCPM2 in the four languages, and the ears side by side (EARS, backend/modal_live/ears.py). Spanish and Hindi are spoken by Kokoro on the card. Every Hebrew sound, of the
person and of the avatar, is made by VoxCPM2 on the card, and VoxCPM2 speaks like a computer voice of Kokoro. No person is heard in this run, and nobody who speaks Hebrew, Spanish or Hindi
has read the sentences: it says what the card does, not whether a caller is understood.
small and small.en go to the Volume from our own copies; who has no copy on his PC measures the others.

The container is the one of the call (backend/modal_live/live_app.py): the face server, the ear and the voice of Nancy and Jarvis. Loading and compiling are told apart, in "warm".
Two ways for each of them: "face" alone, with sounds that were made before; and "all": the face speaks, while the ear hears a person with partial words (I and i of speech_worker.py)
and the voice makes the next sentence. What is measured here is the card and the line to this PC. What the page itself does (the first attentive picture, the softer voice, the sound
in the loudspeaker) only a browser can measure: frontend/scripts/verify-interaction.mjs --live, for Nancy and Jarvis, right after their calls. A try that did not stop him is counted apart, and the row fails.

The card is given back when the last try is done, after every fault, when this program ends, and at its limit. What was measured stays: the next start measures only what is missing.
Nancy's picture goes to the card only when her signed consent lies in the private folder; without it this refuses. A stand-in's numbers are never written into the table.
"""
from __future__ import annotations

import base64
import json
import math
import os
import queue
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from ..files import write
from ..settings import REPO, data, no_window
from . import cloud, keys
from .class_card import free_port

APP, LIVE = f"{cloud.NAME}-call", REPO / "backend/modal_live/live_app.py"
VOLUME = "uavatar-live-models"
MOST_MINUTES = 60
TRIES = 20
WAYS = ("face", "all")
RATE = 16000
FPS = 25
SPEAKS = 3.5  # seconds of a try in which the face speaks before it is stopped
LISTENS = 1.2  # seconds of listening after that
LEAST_LISTENING = round(FPS - 1 / LISTENS, 1)  # of 25 a second: in so short a time one picture more or less is no fault
ASKS = 0.25  # seconds between two questions for partial words
PERSON = "bf_emma"  # who speaks the lines of the person: a computer voice, and it is called so


LANGUAGES = ("en", "hi", "he", "es")  # of backend/uav_backend/language.py; a test holds both equal
# The ears that are compared: folder in whisper/, how it calculates, whether it knows all four. large-v3-turbo is the ear of the calls of today
EARS = (("small", "float16", True), ("small", "int8_float16", True), ("large-v3-turbo", "float16", True), ("small.en", "float16", False), ("base.en", "float16", False))
OWN = ("small", "small.en")  # only these are taken from this PC
PEOPLE = {"en": PERSON, "hi": "hf_alpha", "es": "ef_dora"}  # computer voices of Kokoro. Hebrew it cannot: VoxCPM2
HUMMERS = ("bf_emma", "am_adam", "af_bella", "bm_george", "af_heart")  # four of them are the voices of backend/tests/turns_by_ear.py, where five of 32 spoken hums stopped him wrongly
HUMS, WORDS = ("Uh-huh.", "Mm-hmm."), ("Actually,", "Wait.")
HEARD = {"en": ("The order came on Monday, but two parts are still missing.", "Can you send me the new list today?", "I think the second one is better for us.", "No, that is not what I wanted to say."),
         "hi": ("ऑर्डर मिल गया, लेकिन delivery तीन दिन late है।", "यह काम कल तक पूरा हो जाएगा, कोई बात नहीं।", "आप मुझे इसका price बता सकते हैं?", "नहीं, मैं कुछ और पूछना चाहता था।"),
         "he": ("ההזמנה הגיעה ביום שני, אבל חסרים שני חלקים.", "אפשר לשלוח לי היום את הרשימה החדשה?", "נראה לי שהשנייה מתאימה לנו יותר.", "לא, לא לזה הייתה הכוונה."),
         "es": ("El pedido llegó el lunes, pero faltan dos piezas.", "¿Me puede enviar hoy la lista nueva?", "Creo que la segunda es mejor para nosotros.", "No, eso no es lo que quería decir.")}


@dataclass(frozen=True)
class Talk:
    """As the English one, written by an AI and read by nobody who speaks the language. Of each clause the last word, in the ways in which an ear may write it."""
    name: str
    his: str  # the voice of Kokoro in which he speaks; "": VoxCPM2
    says: tuple[str, ...]
    lines: tuple
    stops: tuple


TALKS = {
    "es": Talk("Spanish", "em_alex", ("Claro, se lo explico despacio, un paso tras otro, para que no falte nada. Y si algo no queda claro, dígamelo enseguida y volvemos atrás.",
                                      "Es una buena pregunta. Primero miramos el pedido y después la entrega. Así sabrá qué está listo, qué falta y quién se encarga."),
               ((("Recibimos el pedido,", "pedido"), ("pero la entrega es un problema.", "problema")), (("El trabajo está terminado,", "terminado"), ("y ahora el cliente está enfadado.", "enfadado"))),
               (("Espere un momento,", "momento"), ("quiero preguntar otra cosa.", "cosa"))),
    "hi": Talk("Hindi", "am_fenrir", ("बिल्कुल, मैं आपको धीरे धीरे समझाता हूँ, एक के बाद एक, ताकि कुछ छूट न जाए। और अगर कुछ साफ़ न हो, तो तुरंत बताइए, हम वापस चलेंगे।",
                                       "अच्छा सवाल है। पहले हम order देखते हैं, फिर delivery। उसके बाद पता चलेगा कि क्या तैयार है, क्या बाकी है और कौन देखेगा।"),
               ((("ऑर्डर मिल गया,", "गया|gaya"), ("लेकिन delivery में problem है।", "problem|प्रॉब्लम|प्रोब्लम|समस्या")), (("काम पूरा हो गया,", "गया|gaya"), ("और अब customer नाराज़ है।", "नाराज़|naraz|naraaz"))),
               (("रुकिए, एक minute,", "minute|मिनट|मिनिट"), ("मुझे कुछ और पूछना है।", "पूछना|puchna|poochna"))),
    "he": Talk("Hebrew", "", ("בשמחה. אפשר לעבור על זה לאט, צעד אחרי צעד, כדי ששום דבר לא יישכח. ואם משהו לא ברור, אפשר לעצור אותי מיד ונחזור אחורה.",
                              "זו שאלה טובה. קודם נסתכל על ההזמנה, ואחר כך על המשלוח. ככה יהיה ברור מה מוכן, מה חסר ומי מטפל בזה."),
               ((("קיבלנו את ההזמנה,", "ההזמנה"), ("אבל יש בעיה עם המשלוח.", "המשלוח")), (("העבודה הסתיימה,", "הסתיימה"), ("ועכשיו הלקוח כועס.", "כועס"))),
               (("רגע אחד,", "אחד"), ("יש לי שאלה אחרת.", "אחרת"))),
}


@dataclass(frozen=True)
class Who:
    name: str
    folder: str  # of the portrait on the Volume
    voice: str  # of the worker
    real: bool = False  # a picture of a real person: only with the signed paper. None of the three is one today
    of_trainer: str = ""  # the avatar of the trainer whose photo is taken


# Nancy counted as a real person until 2 January 2027. The owner says that her picture is made by AI, and the file says so itself (the mark of its maker, C2PA: created, by AI, no picture it came from)
WHO = {"nancy": Who("Nancy", "nancy", "af_heart"), "jarvis": Who("Jarvis", "eitan", "am_fenrir"), "eitan": Who("Eitan", "teacher-eitan", "am_michael", of_trainer="eitan")}
# What he says: long enough to be spoken over
SAYS = ("Of course. Let me explain that to you slowly, one step after the other, so that nothing is left out. And if something is not clear, please say so at once, and we go back.", "That is a good question. We look at the order first, and then at the delivery. After that you know what is ready, what is missing, and who takes care of it.",
        "I understand. There are three ways to go on from here, and the first one is the simplest. The second one takes longer, but it costs less, and the third one is for later.", "Yes, we can do that. I only need two small things from you before we begin. The first one is the date, and the second one is the name of the product.")
# What the person says, clause by clause, and the last word of each: when it is there, the whole clause was understood
LINES = ((("We got the order,", "order"), ("but delivery is a problem.", "problem")), (("It was very good,", "good"), ("but the price is too high.", "high")),
         (("We finished the work,", "work"), ("and now the customer is angry.", "angry")))
STOPS = (("Actually, wait a moment,", "moment"), ("I want to ask something else.", "else"))  # and with this the person interrupts him
# what, unit, which way it may be better, the target of docs/STRICT_INTERACTION.md, and where it is measured
ROWS = (("sound_to_picture", "sound sent to first picture, s", None, "card and line"), ("text_to_sound", "text to the whole sentence, s", None, "card and line"),
        ("onset_to_words", "first loud sample to first partial word, s", None, "card and line"), ("clause_to_words", "end of a clause to its word, s", (0.4, 0.8), "card and line, without the picture"),
        ("onset_to_stop", "first loud sample to the stop, by the word, s", (None, 0.25), "card and line"), ("stop_to_last", "stop sent to his last picture, s", None, "card and line"),
        ("end_to_text", "end of the line to its text, s", None, "card and line"), ("lips", "lips against sound, ms", (None, 100), "in the pictures"),
        ("page_onset_to_picture", "first loud sample to first attentive picture, s", (None, 0.2), "in the page"), ("page_clause_to_picture", "clause to picture, s", (0.4, 0.8), "in the page"),
        ("page_onset_to_silence", "onset to silence, s", (None, 0.25), "in the page"), ("page_lips", "lips against sound, ms", (None, 100), "in the page"))


PAGE = REPO / "frontend/scripts/verify-interaction.mjs"
UNMOVED = ("page_onset_to_picture", "page_clause_to_picture")  # what moves in his picture while he listens. Nobody may move the picture of a real person without the signed consent
NO_CONSENT = "not measured, no consent"


# --- before anything is asked or paid ---
def consent(who: str) -> str:
    """"" or why this picture must not go to a rented card. The paper itself stays where it is; here only its name and the day are read."""
    if not WHO[who].real:
        return ""
    folder = Path(os.environ.get("TRAINER_CONSENT") or Path.home() / "Documents/UAvatar-private/consent/received")
    name = WHO[who].name
    need = f"{name} is a real person, and her signed consent is not there: nothing of her picture goes to a rented card. It needs {folder / (who + '.json')} with " \
           "{\"signed\": \"<day>\", \"paper\": \"<the signed file beside it>\", \"allows\": [\"generated video\", \"rented machine\"]}. Without her: --who jarvis,eitan"
    try:
        said = json.loads((folder / f"{who}.json").read_text("utf-8"))
        time.strptime(str(said["signed"]), "%Y-%m-%d")
        paper = folder / Path(str(said["paper"])).name
        return "" if paper.is_file() and paper.stat().st_size and {"generated video", "rented machine"} <= set(said["allows"]) else need
    except (OSError, ValueError, KeyError, TypeError):
        return need


def own_ears() -> Path:
    return Path(os.environ.get("UAVATAR_EARS") or Path.home() / ".cache/uavatar-live/models/whisper")


def ears_to_hear(so_far: dict) -> list[tuple[str, str, bool]]:
    """Those without numbers. One that would have to come from this PC, and is not here, is left out; the table says so."""
    return [e for e in EARS if not (so_far.get("ears", {}).get(f"{e[0]}/{e[1]}") or {}).get("times") and (e[0] not in OWN or (own_ears() / e[0] / "model.bin").is_file())]


def more_to_do(so_far: dict) -> list[str]:
    """The parts after the calls that have no numbers yet."""
    talks = so_far.get("talks", {})
    return [f"talk {x}" for x in TALKS if not talks.get(x, {}).get("tries")] + [x for x, what in (("small sounds", "rows"), ("voice", "times")) if not so_far.get(x, {}).get(what)]


def pages_to_do(so_far: dict, who: tuple[str, ...]) -> list[str]:
    """Whose call the page of this PC still has to measure. The teacher has a page of his own."""
    if not PAGE.is_file() or "FACE_PORT" not in PAGE.read_text("utf-8"):
        return []
    return [w for w in who if w != "eitan" and (so_far["blocks"].get(f"{w}/all") or {}).get("page_tries", 0) < TRIES]


def page_python() -> dict[str, str]:
    """With which Python the page's server and the caller's sounds are made, as settings for verify-interaction.mjs. On some PCs "python" is only the way to a shop, and the one of this program has
    no voice: then it takes the packages of backend/.venv. {} when there is none."""
    before, packages = os.environ.get("PYTHONPATH", ""), REPO / "backend/.venv/Lib/site-packages"
    ways = [(program, before) for program in (os.environ.get("PYTHON"), "python", sys.executable) if program]
    if packages.is_dir():
        ways.append((sys.executable, os.pathsep.join([str(packages), *([before] if before else [])])))
    for program, path in ways:
        try:
            if subprocess.run([program, "-c", "import kokoro_onnx, tests.caller_sounds, tests.late_face_server"], cwd=REPO / "backend", env=os.environ | {"PYTHONPATH": path}, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, creationflags=no_window()).returncode == 0:
                return {"PYTHON": program, "PYTHONPATH": path}
        except (OSError, subprocess.TimeoutExpired):
            continue
    return {}


def page_there(shown: Callable[[str], None]) -> dict[str, str]:
    """Everything that the page needs on this PC, before a card costs anything: its Python, node, and the sounds of the caller, which take a small PC half a minute. -> settings for the page."""
    without = "Nothing was started. Without the page half of the rows of the docs would stay empty"
    if not shutil.which("node") or not (REPO / "frontend/node_modules/playwright-core").is_dir():
        raise cloud.Refused(f"The page cannot be measured: node or frontend/node_modules is not on this PC. {without}.")
    if not (found := page_python()):
        raise cloud.Refused(f"The page cannot be measured: no Python of this PC has the voice of the caller (kokoro_onnx). PYTHON=<program> names one. {without}.")
    said = Path(tempfile.gettempdir()) / "uavatar-caller"
    if not (said / "words.json").is_file():
        shown("The sounds of the made-up caller are made on this PC, once. No card runs yet.")
        try:
            done = subprocess.run([found["PYTHON"], "-m", "tests.caller_sounds", str(said), "en"], cwd=REPO / "backend", env=os.environ | found, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=600, creationflags=no_window())
            why = "" if done.returncode == 0 else (done.stderr.strip().splitlines() or ["no reason was given"])[-1][:200]
        except subprocess.TimeoutExpired:
            why = "it took longer than ten minutes"
        if why:
            raise cloud.Refused(f"The sounds of the caller were not made: {why}. {without}.")
    return found | {"SAID": str(said), "GRAPHICS": "chip"}


def expected(who: tuple[str, ...] = tuple(WHO), missing: int | None = None, ears: int = len(EARS), more: int = len(TALKS) + 2, pages: int | None = None) -> dict:
    blocks = len(who) * len(WAYS) if missing is None else missing
    pages = len(pages_to_do({"blocks": {}}, who)) if pages is None else pages
    seconds = 210 + blocks / 2 * TRIES * (1 + SPEAKS + LISTENS) + blocks / 2 * TRIES * 9.5 + len(who) * 30 + ears * 30 + more * 125 + pages * 20 * TRIES  # the two ways: 5.7 and about 9.5 seconds for each try; an ear: loading, and 20 or 80 sentences; a talk: half of the tries; the page: about 15 s for a try on this PC, and it waits for 20
    return {"seconds_on_the_card": round(seconds), "dollars": round((seconds + 90) / 3600 * cloud.per_hour(cloud.rates(), gpu=True), 2), "tries": blocks * TRIES,
            "from": "the start took 192 to 217 s with a kept pack (measured); compiling anew adds about 560 s (measured); the tries themselves are counted, not measured"}


def _papers() -> Path:
    return cloud.folder() / "call-measured.json"


def measured() -> dict:
    try:
        kept, at = json.loads(_papers().read_text("utf-8")), _papers().stat().st_mtime
    except (OSError, ValueError):
        kept, at = {"blocks": {}}, 0.0
    for left in sorted((cloud.folder() / "runs").glob("call-*/so-far.json"), key=lambda f: f.stat().st_mtime, reverse=True)[:1]:  # its window was closed: the numbers until then were paid
        if left.stat().st_mtime > at and not (left.parent / "measured.json").exists():
            try:
                said = json.loads(left.read_text("utf-8"))
                if not said["stand_in"]:  # what it did not reach again (--again) stays as it was
                    kept = {"card": cloud.GPU} | kept | said | {k: {**kept[k], **v} for k, v in said.items() if isinstance(v, dict) and isinstance(kept.get(k), dict)}
            except (OSError, ValueError, KeyError):
                pass
    return kept


def step(shown: Callable[[str], None] = print, who: tuple[str, ...] = tuple(WHO), only_cost: bool = False, again: bool = False) -> list[dict]:
    from .speaking import left_of

    if only_cost:
        return [expected(who)]
    if strange := set(who) - set(WHO):
        raise cloud.Refused(f"Nobody here is called {', '.join(sorted(strange))}: {', '.join(WHO)}.")
    for one in who:
        if why := consent(one):
            raise cloud.Refused(why)
    so_far = {"blocks": {}} if again else measured()
    missing = [(w, way) for w in who for way in WAYS if f"{w}/{way}" not in so_far["blocks"]]
    ears, more, pages = ears_to_hear(so_far), more_to_do(so_far), pages_to_do(so_far, who)
    if not missing and not ears and not more and not pages:
        return [{"nothing": "everything asked for was measured already: call --table. Once more: --again"}]
    most = left_of("call", cloud.ledger(), "t")
    hour = cloud.per_hour(cloud.rates(), gpu=True)
    most = min(most, MOST_MINUTES / 60 * hour / cloud.SHARE)
    going = any(e.get("open") and e.get("word") == "call" for e in cloud.ledger()["steps"])
    page: dict[str, str] = {}
    if pages and not keys.made_up():
        try:
            page = page_there(shown)
        except cloud.Refused:
            if not going:
                raise
    if not going:
        portraits(who, shown)
        ears = ears_there(ears, shown)
        if not missing and not ears and not more and not pages:  # only an ear was left to hear, and there was no yes for it: a card would have nothing to do
            return [{"nothing": "only the ears without your yes are left. Nothing was started."}]
        if ears or {"talk he", "voice"} & set(more):
            voice_there()
        image_there(shown)
    run = f"call-{time.strftime('%Y%m%d-%H%M')}"
    root = cloud.folder() / "runs" / run
    root.mkdir(parents=True, exist_ok=True)
    shown(json.dumps({"run": run, "expected": expected(who, len(missing), len(ears), len(more), len(pages)), "wall": round(most, 2), "most_minutes": MOST_MINUTES}))
    ports = {name: free_port() for name in ("face", "speech", "card", "ears")}
    work = Measures(root, ports, missing, so_far, shown, ears, more, who[0], pages, page)
    entry = cloud.gpu_step("t", "call", {"run": run, "ports": ports, "portrait": WHO[missing[0][0] if missing else who[0]].folder, "start": run}, work.hears, dollars=most)
    if not entry.get("followed"):
        said = work.result(entry)
        if said["stand_in"]:
            entry = cloud.measured(entry, {"good": None, "why": "practice: a drawn face and a tone say nothing about a card"})
        else:
            write(_papers(), said)
            gone = [f"{w}/{way}" for w, way in missing if f"{w}/{way}" not in said["blocks"]]
            deaf = [f"{name}/{how}: {(said['ears'].get(f'{name}/{how}') or {}).get('problem', 'not reached')}" for name, how, _ in ears if not (said["ears"].get(f"{name}/{how}") or {}).get("times")]
            entry = cloud.measured(entry, {"good": not gone, "why": (f"not measured: {', '.join(gone)}. {said['problem']}" if gone else "measured; the table says what reached its target")
                                           + (f". The page did not come to {TRIES} tries for {', '.join(silent)}" if (silent := pages_to_do(said, tuple(pages))) else "") + (f". Ears without numbers: {'; '.join(deaf)}" if deaf else "") + (f". Also without numbers: {', '.join(left)}" if (left := more_to_do(said)) else "")})
        write(root / "measured.json", said)
    return [entry]


def as_live(order: dict, env: dict) -> tuple[list[str], dict]:
    """For cloud.run_app: the words and the settings of live_app.py for this order, as the server of the calls gives them (backend/uav_backend/modal_gpu.py)."""
    now, seconds = time.time(), int(order["deadline"])
    order = order | {"end_at": now + seconds - 30}
    return ["live", json.dumps(order)], env | {
        "UAV_LIVE_APP": APP, "UAV_LIVE_START": order["start"] + str(order.get("call", "")), "UAV_LIVE_END_AT": str(order["end_at"]), "UAV_LIVE_SECONDS": str(seconds), "UAV_LIVE_CARD": cloud.GPU,
        "UAV_LIVE_CPU": "4", "UAV_LIVE_MEMORY_GIB": "48", "UAV_LIVE_FACE": "flashhead-pro", "UAV_LIVE_FAST": "all", "UAV_LIVE_WIRE": "h264", "UAV_LIVE_KEEP": "1", "UAV_LIVE_EAR": "large-v3-turbo", "UAV_LIVE_LANGUAGES": "large-v3-turbo",
        "UAV_LIVE_PORTRAIT": order["portrait"], "UAV_LIVE_METER": "1", "UAV_LIVE_ROUTE": os.environ.get("UAV_LIVE_ROUTE") or "ap-south",  # as the live site: over Mumbai the door was 50 ms away, over Virginia 249 (31 December 2026)
         "UAV_MODAL_PROXY_KEY": env.get("UAVATAR_PROXY_KEY", ""), "UAV_MODAL_PROXY_SECRET": env.get("UAVATAR_PROXY_SECRET", "")}


def missing_models() -> list[str]:
    """What the calls need on their Volume. Only names are looked at; the program in the container compares the rest."""
    def names(path: str) -> set[str]:
        try:
            return {Path(e.get("filename", "")).name for e in json.loads(cloud.cli("volume", "ls", VOLUME, path, "--json", seconds=120) or "[]")}
        except (ValueError, cloud.Refused):
            return set()
    return [f"{folder}/{one}" for folder, wanted in {"face": ("Model_Pro", "VAE_Wan"), "ear": ("model.safetensors",), "speech/whisper": ("large-v3-turbo",), "speech/kokoro": ("kokoro-v1.0.onnx",)}.items()
            for one in sorted(set(wanted) - names("/" + folder))]


def portraits(who: tuple[str, ...], shown: Callable[[str], None]) -> None:
    """Each picture has to lie on the Volume of the calls. The ones of Nancy and Jarvis were put there for the calls; the one of Eitan, made by AI, goes there now. A list and a file: no container."""
    try:
        there = {Path(e.get("filename", "")).name for e in json.loads(cloud.cli("volume", "ls", VOLUME, "/portraits", "--json", seconds=120) or "[]")}
    except (ValueError, cloud.Refused):
        there = set()
    for one in who:
        w = WHO[one]
        if w.folder in there:
            continue
        if not w.of_trainer:
            raise cloud.Refused(f"The picture of {w.name} is not on the Volume of the calls ({VOLUME}/portraits/{w.folder}). It is put there with: "
                                f"cd backend, then python -m uav_backend.modal_gpu portrait <folder with portrait.png> {w.folder} --yes")
        photo = data() / "avatars" / w.of_trainer / "photos/head_front.png"
        if not photo.is_file():
            raise cloud.Refused(f"The photo of {w.name} is not on this PC: {photo}. Without him: --who {','.join(x for x in who if x != one)}")
        if cloud.ASKS and not cloud.ASKS(f"The picture of {w.name}, made by AI, goes from this PC to the Volume of the calls at Modal, into a folder of its own ({w.folder}), where it stays."):
            raise cloud.Refused(f"There was no yes. Nothing was started. Without him: --who {','.join(x for x in who if x != one)}")
        with tempfile.TemporaryDirectory() as room:
            shutil.copyfile(photo, Path(room) / "portrait.png")
            done = subprocess.run([cloud.python(), "-X", "utf8", LIVE, "portrait", room, w.folder, "--yes"], cwd=REPO, env=cloud.environment() | {"UAV_LIVE_APP": APP}, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, encoding="utf-8", timeout=300, creationflags=no_window())
        if done.returncode:
            raise cloud.Refused(f"The picture of {w.name} did not get to the Volume. Nothing was started.")
        shown(f"The picture of {w.name} lies on the Volume of the calls now.")


def voice_there() -> None:
    """VoxCPM2 lies on the Volume of the trainer. Without it there is no Hebrew sound at all: that is said before a card costs anything."""
    from .. import store

    folder = store.MODELS["voice"].folder
    try:
        there = {Path(e.get("filename", "")).name for e in json.loads(cloud.cli("volume", "ls", "uavatar-models", f"/{folder}", "--json", seconds=120) or "[]")}
    except (ValueError, cloud.Refused):
        there = set()
    if store.LIST not in there:
        raise cloud.Refused("VoxCPM2, the only voice for Hebrew, is not whole on the Volume uavatar-models. First: python -m trainer gpu fill voice (no card). Nothing was started.")


def image_there(shown: Callable[[str], None], program: Path = LIVE, env: dict | None = None) -> None:
    """The software of this run is put together at Modal before the card's time begins: that time has a fixed end, and building can take many minutes of it. When it lies there already, it is over in seconds.
    `program`, `env`: another program with the word "build", and its settings: the one of a live class (class_try.py)."""
    if cloud.ASKS and not cloud.ASKS("The software of this run is put together at Modal now, without a card. When it lies there already, that takes seconds, else perhaps 15 minutes."):
        raise cloud.Refused("There was no yes. Nothing was started.")
    shown("The software is put together. No card runs yet.")
    env = env or as_live({"deadline": 600, "start": "build", "portrait": ""}, cloud.environment())[1]
    seen = sys.stdout is not None and sys.stdout.isatty() and not keys.made_up()
    began = time.monotonic()
    try:
        done = subprocess.run([cloud.python(), "-X", "utf8", program, "build", "--yes"], cwd=REPO, env=env, stdin=subprocess.DEVNULL, stdout=None if seen else subprocess.PIPE, stderr=None if seen else subprocess.STDOUT, encoding="utf-8", errors="replace",
                              timeout=3600, creationflags=0 if seen else no_window())
        why = "" if done.returncode == 0 else "its program ended with a fault" + ("" if seen else f": {keys.hide(' | '.join((done.stdout or '').splitlines()[-3:]))[:400]}")
    except subprocess.TimeoutExpired:
        why = "it took longer than an hour"
    if why:
        raise cloud.Refused(f"The software was not put together: {why}. No card was started.")
    for _ in range(0 if keys.made_up() else 6):  # Modal still lists that program for a moment, and then no card would start
        if not cloud.ours_run(cloud.proof(tries=1, volumes=False)):
            break
        time.sleep(5)
    shown(f"The software lies at Modal, after {time.monotonic() - began:.0f} s.")


def ears_there(ears: list[tuple[str, str, bool]], shown: Callable[[str], None]) -> list[tuple[str, str, bool]]:
    """Our own copies go to the Volume of the calls, before a card costs anything, and only with a yes of their own; without it the others are measured. -> the ears to measure.
    live_app.py compares every checksum before it sends, and ears.py again before it hears with one."""
    mine = [name for name in OWN if any(e[0] == name for e in ears)]
    if not mine:
        return ears
    try:
        there = {Path(e.get("filename", "")).name for e in json.loads(cloud.cli("volume", "ls", VOLUME, "/speech/whisper", "--json", seconds=120) or "[]")}
    except (ValueError, cloud.Refused):
        there = set()
    for name in mine:
        if name in there and not any("checksum" in str(b.get("problem", "")) for k, b in measured().get("ears", {}).items() if k.startswith(f"{name}/")):
            continue
        size = sum(f.stat().st_size for f in (own_ears() / name).glob("*")) / 1e9
        if cloud.ASKS and not cloud.ASKS(f"The ear {name} ({size:.2f} GB) goes from this PC to the Volume of the calls at Modal, where it stays. Without a yes it is left out, and the others are measured."):
            shown(f"The ear {name} stays here and is not measured.")
            ears = [e for e in ears if e[0] != name]
            continue
        shown(f"The ear {name} goes from this PC to the Volume of the calls. It can take some minutes, and nothing is seen meanwhile. No card runs yet.")
        try:
            done = subprocess.run([cloud.python(), "-X", "utf8", LIVE, "ear", str(own_ears()), name, "--yes"], cwd=REPO, env=cloud.environment() | {"UAV_LIVE_APP": APP}, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, encoding="utf-8", timeout=3600, creationflags=no_window())
            why = "" if done.returncode == 0 else next((str(json.loads(x)["problem"]) for x in done.stdout.splitlines() if x.startswith('{"problem"')), "the line to Modal broke")
        except subprocess.TimeoutExpired:
            why = "it took longer than an hour"
        if why:
            raise cloud.Refused(f"The ear {name} did not get to the Volume: {why}. Nothing was started.")
    return ears


# --- the two lines to the container, as the server of the calls speaks them ---
class Wire:
    """<u32 length><type><body>, both ways."""

    def __init__(self, port: int, wait: float = 60) -> None:
        self.sock = socket.create_connection(("127.0.0.1", port), 20)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock.settimeout(wait)
        self.gate = threading.Lock()

    def send(self, kind: bytes, body: bytes) -> None:
        with self.gate:
            self.sock.sendall(struct.pack("<I", len(body) + 1) + kind + body)

    def _take(self, n: int) -> bytes:
        out = bytearray()
        while len(out) < n:
            piece = self.sock.recv(n - len(out))
            if not piece:
                raise ConnectionError("the line to the container ended")
            out += piece
        return bytes(out)

    def get(self) -> tuple[bytes, bytes]:
        body = self._take(struct.unpack("<I", self._take(4))[0])
        return body[:1], body[1:]

    def close(self) -> None:
        try:
            self.sock.shutdown(socket.SHUT_RDWR)  # Linux: while a thread still reads, closing alone tells the other side nothing, and the next line waits for ever
        except OSError:
            pass  # it has ended already
        self.sock.close()


class Face(Wire):
    """Every picture with the time at which it was here: (time, kind, turn, k). Their bytes are kept, for the lips: of a stream all of them, of single pictures those of his speaking."""

    def __init__(self, port: int) -> None:
        super().__init__(port)
        self.seen: list[tuple[float, int, int, int]] = []
        self.pictures: list[bytes] = []
        self.events: queue.Queue = queue.Queue()
        self.problem, self.stream = "", False
        self.news = threading.Condition()
        threading.Thread(target=self._reads, daemon=True).start()
        self.hello = self.event("hello")

    def _reads(self) -> None:
        try:
            while True:
                kind, body = self.get()
                if kind == b"F":
                    sort, turn, k = struct.unpack_from("<BII", body)
                    with self.news:
                        self.seen.append((time.monotonic(), sort, turn, k))
                        self.pictures.append(body[21:] if self.stream or sort == 1 else b"")
                        self.news.notify_all()
                elif kind == b"M":
                    said = json.loads(body)
                    self.stream = self.stream or said.get("wire") == "h264"
                    self.events.put(said)
        except (OSError, ValueError, struct.error) as e:
            with self.news:
                self.problem = f"{type(e).__name__}: {e}"
                self.news.notify_all()
            self.events.put({"type": "gone"})

    def event(self, kind: str, seconds: float = 30) -> dict:
        end = time.monotonic() + seconds
        while True:
            try:
                said = self.events.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                raise TimeoutError(f"the face server did not say “{kind}” within {seconds:.0f} s") from None
            if said.get("type") == "gone":
                raise ConnectionError(self.problem)
            if said.get("type") == kind:
                return said

    def until(self, true: Callable[[], object], seconds: float):
        """What `true` gives as soon as it gives something; None when the time is over. A broken line is a fault."""
        end = time.monotonic() + seconds
        with self.news:
            while not (found := true()):
                if self.problem:
                    raise ConnectionError(self.problem)
                if (left := end - time.monotonic()) <= 0:
                    return None
                self.news.wait(min(left, 0.5))
            return found

    def change(self, folder: str) -> None:
        if self.hello.get("can_change"):
            self.send(b"V", json.dumps({"avatar": folder}).encode())
            if not self.event("avatar", 60).get("ok"):
                raise RuntimeError(f"the face server has no picture {folder}")

    def speak(self, turn: int, sound: bytes) -> None:
        self.send(b"B", json.dumps({"turn": turn, "emotion": "neutral"}).encode())
        for n, at in enumerate(range(0, len(sound), 6400)):
            self.send(b"A", struct.pack("<II", turn, n) + sound[at:at + 6400])
        self.send(b"E", json.dumps({"turn": turn}).encode())

    def stop(self, turn: int) -> None:
        self.send(b"C", json.dumps({"turn": turn}).encode())

    def of(self, turn: int) -> list[tuple[float, int, int, int]]:
        return [f for f in self.seen if f[1] == 1 and f[2] == turn]


class Speech(Wire):
    """The worker for ear and voice. One question after the other on a connection."""

    def __init__(self, port: int, voice: str = "", languages: bool = False) -> None:
        super().__init__(port)
        self.n = 0
        self.ready = self.ask(b"H", json.dumps({"hints": "", "voice": voice} | ({"languages": True} if languages else {})).encode())[1]

    def ask(self, kind: bytes, body: bytes) -> tuple[bytes, dict | bytes]:
        self.n += 1
        self.send(kind, struct.pack("<I", self.n) + body)
        sort, said = self.get()
        if sort == b"X":
            raise RuntimeError(f"the worker says: {json.loads(said[4:]).get('error')}")
        return sort, said[4:] if sort == b"W" else json.loads(said[4:])

    def say(self, text: str) -> bytes:
        """The sentence, 16 kHz."""
        _, said = self.ask(b"K", json.dumps({"text": text}).encode())
        rate = struct.unpack_from("<I", said)[0]
        sound = np.frombuffer(said[8:], "<i2")
        if rate != RATE:
            at = np.arange(int(len(sound) * RATE / rate)) * rate / RATE
            sound = np.interp(at, np.arange(len(sound)), sound).astype("<i2")
        return sound.tobytes()


def loud(sound: bytes) -> tuple[int, int]:
    """The first and the last sample that can be heard."""
    at = np.flatnonzero(np.abs(np.frombuffer(sound, "<i2").astype(np.int32)) > 600)
    return (int(at[0]), int(at[-1])) if len(at) else (0, max(0, len(sound) // 2 - 1))


def plain(text: str) -> str:
    """Small letters without accents, without the dot under a Hindi letter and without Hebrew vowels: ears write them or leave them out."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not (c == "\u093c" or "\u0300" <= c <= "\u036f" or "\u0591" <= c <= "\u05c7"))


def spoken(clauses: list[tuple[bytes, str]]) -> tuple[bytes, int, list[tuple[int, str]]]:
    """One line of the person: its sound, the sample at which it is first loud, and for each clause the sample at which its last sound is over, with its word."""
    line, ends = b"", []
    for sound, word in clauses:
        ends.append((len(line) // 2 + loud(sound)[1], word))
        line += sound
    line += bytes(int((ASKS + 0.1) * RATE) * 2)  # he is silent at the end, and the ear is asked once more: else nobody would know when the last word was there
    return line, loud(line)[0], ends


# --- the tries ---
class Person:
    """A person who speaks into the ear at the pace of speech, and the partial words that come back. It runs beside the face."""

    def __init__(self, port: int, line: bytes, number: int, heard: Callable[[str], None], languages: bool = False, asks: float = ASKS) -> None:
        self.ear, self.line, self.number, self.heard, self.asks = Speech(port, languages=languages), line, number, heard, asks
        self.guesses: list[tuple[float, dict]] = []  # everything that came for a question, also nothing
        self.partial = bool(self.ear.ready.get("partials"))
        self.texts: list[tuple[float, str]] = []
        self.began, self.final, self.problem = 0.0, None, ""
        self.thread = threading.Thread(target=self._speaks, daemon=True)
        self.thread.start()

    def _speaks(self) -> None:
        try:
            piece, rev, asked, waiting = RATE // 50 * 2, 0, 0.0, False
            self.began = time.monotonic()
            answers: queue.Queue = queue.Queue()

            def reads() -> None:
                try:
                    while True:
                        kind, body = self.ear.get()
                        answers.put((time.monotonic(), kind, body))
                        if kind == b"i":
                            said = json.loads(body[4:] if body[:1] != b"{" else body)
                            self.guesses.append((time.monotonic(), said))
                            if text := str(said.get("text", "")).strip():
                                self.texts.append((time.monotonic(), text))
                                self.heard(text)
                except (OSError, ValueError, ConnectionError):
                    answers.put((time.monotonic(), b"", b""))
            threading.Thread(target=reads, daemon=True).start()
            for n, at in enumerate(range(0, len(self.line), piece)):
                if (wait := self.began + (n + 1) * 0.02 - time.monotonic()) > 0:  # a microphone gives a piece when it is over
                    time.sleep(wait)
                self.ear.send(b"U", struct.pack("<I", self.number) + self.line[at:at + piece])
                if self.partial and time.monotonic() - asked > self.asks:
                    rev, asked = rev + 1, time.monotonic()
                    self.ear.send(b"I", struct.pack("<II", self.number, rev))
            over = time.monotonic()
            self.ear.send(b"R", struct.pack("<III", 1_000_000 + self.number, self.number, len(self.line)))
            while True:
                at, kind, body = answers.get(timeout=20)
                if kind == b"T":
                    said = json.loads(body[4:])
                    self.final = (at - over, said.get("text", ""), said.get("language", "en"))
                    return
                if kind in (b"", b"X"):
                    raise RuntimeError("the ear did not give the text of the line")
        except (OSError, RuntimeError, queue.Empty) as e:
            self.problem = f"{type(e).__name__}: {e}"

    def close(self) -> None:
        self.thread.join(30)
        self.ear.close()


def block(face: Face, port: int, who: Who, way: str, tries: int, first_turn: int, made: dict, language: str = "") -> dict:
    """The twenty tries of one way. `made`: the sounds of this avatar and of the person, made before; "next": makes his next sentence. `language`: a talk in one of the four, with the ear that chooses."""
    heard = {"right": [0, 0], "texts": []}
    rows, late, many, listening, lips = [], 0, 0, [], []
    people: list[Person] = []
    speaking: list[float] = []  # seconds from picture to picture
    still: list[float] = []
    voice = Speech(port, who.voice) if way == "all" and "next" not in made else None
    nextly = made.get("next") or (lambda n: voice.say(SAYS[n % len(SAYS)]))
    partial = None
    try:
        for n in range(tries):
            turn, sound = first_turn + n, made["says"][n % len(made["says"])]
            row: dict = {"clause_to_words": [], "onset_to_words": [], "end_to_text": []}
            stopped = interrupts = None
            now = time.monotonic()
            face.speak(turn, sound)
            first = face.until(lambda: face.of(turn), 15)
            if not first:
                raise TimeoutError("no picture within 15 s")
            first = first[0][0]
            row["sound_to_picture"] = first - now

            def stop(text: str = "") -> None:
                nonlocal stopped
                if stopped is None:
                    stopped = time.monotonic()
                    face.stop(turn)

            if way == "all":
                for number, (line, onset, ends) in enumerate((made["lines"][n % len(made["lines"])], made["stops"])):
                    # he speaks, and the ear has work with partial words all the time; the first line only says what it costs, the second one stops him
                    person = Person(port, line, 2 * n + number + 1, stop if number else lambda text: None, bool(language))
                    people.append(person)
                    if not number:  # the voice makes the next sentence at the same time
                        asked = time.monotonic()
                        nextly(n + 1)
                        row["text_to_sound"] = time.monotonic() - asked
                    person.close()
                    if person.problem:
                        raise RuntimeError(person.problem)
                    partial = person.partial
                    row["end_to_text"].append(person.final[0])
                    if language:
                        heard = {"right": [heard["right"][0] + (person.final[2] == language), heard["right"][1] + 1], "texts": [*heard["texts"], person.final[1]]}
                    if number and partial:
                        row["stopped"] = bool(person.texts)  # he spoke and the ear wrote nothing: that is a miss, and not a missing number
                    if person.texts:
                        row["onset_to_words"].append(person.texts[0][0] - person.began - onset / RATE)
                        interrupts = person.began + onset / RATE if number else None
                    for end, word in ends:
                        if at := next((t for t, text in person.texts if any(plain(w) in plain(text) for w in word.split("|"))), None):
                            row["clause_to_words"].append(at - person.began - end / RATE)
                    row["clauses"] = row.get("clauses", 0) + (len(ends) if partial else 0)
                stop()
            else:
                time.sleep(max(0.0, first + SPEAKS - time.monotonic()))
                stop()
            quiet = max(stopped, time.monotonic() - 0.01)
            time.sleep(LISTENS)
            his = [f for f in face.of(turn)]
            last = his[-1][0]
            row["stop_to_last"] = max(0.0, last - stopped)
            if interrupts:
                row["onset_to_stop"] = max(last, stopped) - interrupts  # what is here already, the page throws away when it is told to stop
            his = [f for f in his if f[0] <= stopped + 0.05]
            base, speech = his[0], [f for f in his if f[3] >= 28]
            shown = [his[0][0]]
            for f in his[1:]:  # as the page shows them: 25 a second, or as soon as it is there
                shown.append(max(f[0], shown[-1] + 1 / FPS))
            speaking += [b - a for a, b in zip(shown, shown[1:])]
            late += sum(f[0] - base[0] > (f[3] - base[3] + 1) / FPS for f in his)
            many += len(his)
            if len(speech) > 1 and speech[-1][0] > base[0]:
                row["per_second"] = len(speech) / (speech[-1][0] - base[0])
            idle = [f for f in face.seen if f[1] == 0 and f[0] > quiet]
            listening.append(len(idle) / LISTENS)
            still += [b[0] - a[0] for a, b in zip(idle, idle[1:])]
            lips.append({"turn": turn, "sound": n % len(made["says"])})
            rows.append(row)
    finally:
        for person in people:
            person.ear.close()
        if voice:
            voice.close()
    return {"tries": len(rows), "rows": rows, "late": late, "pictures": many, "listening_per_second": round(float(np.median(listening)), 1), "interval_speaking": numbers(speaking), "interval_listening": numbers(still), "lips": lips, "partials": partial} | ({"language_right": heard["right"], "texts": heard["texts"]} if language else {})


def missed(stopped: list[bool]) -> list[int]:
    """[tries that did not stop him, tries]"""
    return [sum(not s for s in stopped), len(stopped)]


def summed(b: dict) -> None:
    b["not_stopped"] = {"words": missed([r["stopped"] for r in b["rows"] if "stopped" in r])}
    b["clauses"] = sum(r.get("clauses", 0) for r in b["rows"])
    b["numbers"] = {name: numbers([x for r in b["rows"] for x in (r[name] if isinstance(r.get(name), list) else [r[name]] if name in r else [])]) for name, *_ in ROWS if name != "lips"}
    b["per_second"] = numbers([-r["per_second"] for r in b["rows"] if "per_second" in r])
    b["per_second"] = {k: abs(v) for k, v in b["per_second"].items()}  # the slow ones are the bad ones: p95 is the speed that 95 of 100 tries reached


def numbers(values: list[float]) -> dict:
    """{"n", "p50", "p95", "most"}: the nearest measured value, nothing in between."""
    v = sorted(values)
    return {"n": len(v), "p50": round(v[math.ceil(0.5 * len(v)) - 1], 3), "p95": round(v[math.ceil(0.95 * len(v)) - 1], 3), "most": round(v[-1], 3)} if v else {"n": 0}


# --- the ears, side by side ---
class Ears:
    """backend/modal_live/ears.py: one JSON a line, one question after the other."""

    def __init__(self, port: int) -> None:
        self.sock = socket.create_connection(("127.0.0.1", port), 20)
        self.sock.settimeout(240)  # loading from the Volume, with the checksums
        self.both = self.sock.makefile("rwb")

    def ask(self, **what) -> dict:
        self.both.write(json.dumps(what).encode() + b"\n")
        self.both.flush()
        if not (said := self.both.readline()):
            raise ConnectionError("the ears ended")
        return json.loads(said)

    def close(self) -> None:
        self.both.close()
        self.sock.close()


class HeSpeaks:
    """His face speaks, as long as something beside it is measured: one answer after the other."""

    def __init__(self, face: Face, says: list[bytes], turn: int) -> None:
        self.face, self.says, self.turn, self.now, self.first = face, says, turn, 0, turn

    def on(self) -> None:
        his = self.face.of(self.now) if self.now else []
        # the server makes the pictures ahead, and then it is silent: then the next answer begins
        if his and his[-1][3] + 2 < len(self.says[self.now % len(self.says)]) * FPS // (2 * RATE) and time.monotonic() - his[-1][0] < 2:
            return
        self.now, self.turn = self.turn, self.turn + 1
        self.face.speak(self.now, self.says[self.now % len(self.says)])
        if not self.face.until(lambda: self.face.of(self.now), 15):
            raise TimeoutError("no picture within 15 s")

    def off(self) -> float | None:
        """-> the slowest of his answers, in pictures a second"""
        if not self.now:
            return None
        speed = []
        for turn in range(self.first, self.now + 1):
            his = self.face.of(turn)
            late = [f for f in his if f[3] >= 28]
            speed += [len(late) / (late[-1][0] - his[0][0])] if len(late) > 1 and late[-1][0] > his[0][0] else []
        self.face.stop(self.now)
        time.sleep(LISTENS)
        return round(min(speed), 1) if speed else None


def both_ways(he: HeSpeaks, languages: list[str], one: Callable[[str, str, int], None]) -> float | None:
    """`one(way, language, n)` for half of the tries while he listens, and for the other half while his face speaks: that is when a caller interrupts."""
    for way in ("listens", "speaks"):
        for language in languages:
            for n in range(half()):
                if way == "speaks":
                    he.on()
                one(way, language, n)
                time.sleep(0.05)
    return he.off()


def half() -> int:
    return max(1, TRIES // 2)


def one_ear(ears: Ears, he: HeSpeaks, ear: tuple[str, str, bool], sounds: dict[str, list[bytes]]) -> dict:
    got = ears.ask(ear=ear[0], compute=ear[1])
    if "problem" in got:
        return got
    times: dict[str, list[float]] = {}
    texts, right = {}, {}

    def one(way: str, language: str, n: int) -> None:
        said = ears.ask(hear=base64.b64encode(sounds[language][n % len(sounds[language])]).decode())
        if "problem" in said:
            raise RuntimeError(said["problem"])
        times.setdefault(f"{way}/{language}", []).append(said["ms"] / 1000)
        texts[HEARD[language][n % len(HEARD[language])]] = said["text"]
        now = right.setdefault(language, [0, 0])
        right[language] = [now[0] + (said["language"] == language), now[1] + 1]

    try:
        speed = both_ways(he, [x for x in LANGUAGES if x in sounds and (ear[2] or x == "en")], one)
    except RuntimeError as e:
        return got | {"problem": str(e)}
    return got | {"times": {k: numbers(v) for k, v in times.items()}, "texts": texts, "language_right": right, "memory_gb": ears.ask(now=True).get("memory_gb"), "at": time.strftime("%Y-%m-%d %H:%M"), "face_per_second": speed}


def one_voice(ears: Ears, he: HeSpeaks, got: dict) -> dict:
    """VoxCPM2 in the four languages. `got`: what loading it said."""
    found: dict[str, dict[str, list[float]]] = {}
    ends = {}

    def one(way: str, language: str, n: int) -> None:
        said = ears.ask(say=HEARD[language][n % len(HEARD[language])], **{"as": "him"})
        if "problem" in said:
            raise RuntimeError(said["problem"])
        for what in ("heard", "share", "gap"):
            found.setdefault(f"{way}/{language}", {}).setdefault(what, []).append(said[what])
        ends[language] = ends.get(language, 0) + bool(said.get("no_end"))

    try:
        speed = both_ways(he, list(LANGUAGES), one)
    except RuntimeError as e:
        return got | {"problem": str(e)}
    return got | {"times": {k: {what: numbers(x) for what, x in v.items()} for k, v in found.items()}, "no_end": ends, "memory_gb": ears.ask(now=True).get("memory_gb"), "at": time.strftime("%Y-%m-%d %H:%M"), "face_per_second": speed}


# --- small sounds and single words over his answer ---
def what_he_does(person: Person, onset: int, end: int, saying: str) -> str:
    """"stop" when the rule of the calls (backend/uav_backend/interaction.py words_over) would have stopped him for these guesses of the ear, else what it took the sound for."""
    import sys

    if (at := str(REPO / "backend")) not in sys.path:
        sys.path.append(at)
    from uav_backend import language
    from uav_backend.interaction import words_over

    before, last = ("", 0), ""
    for _, said in person.guesses:
        words, to = [(str(w[0]), float(w[1])) for w in said.get("words") or []], int(said.get("to", 0))
        if not words:
            continue
        first = (language.words(str(said.get("text", ""))) or [""])[0]
        what = words_over(words, max(0.0, (min(to, end) - onset) / RATE), to >= end + 3 * 512, saying, False, again=before[1] if before[0] == first and first else 0)
        before = first, before[1] + 1 if before[0] == first else 1
        if what == "stop":
            return "stop"
        last = what or last
    return last


def small_sounds(face: Face, port: int, says: list[bytes], sounds: dict[str, dict[str, bytes]], turn: int) -> dict:
    """Five computer voices hum and say single words while he speaks: how often the hum would stop him, and how often the word would not."""
    he, rows = HeSpeaks(face, says, turn), []
    for number, (voice, said) in enumerate(sounds.items()):
        for n, (text, sound) in enumerate(said.items()):
            he.on()
            rest = bytes(RATE // 5 * 2)
            line = rest + sound + rest * 3
            first, last = loud(line)
            person = Person(port, line, 5000 + 10 * number + n, lambda text: None, asks=0.1)
            person.close()
            if person.problem:
                raise RuntimeError(person.problem)
            rows.append({"voice": voice, "said": text, "does": what_he_does(person, first, last, SAYS[he.now % len(SAYS)]), "guesses": [str(g.get("text", "")) for _, g in person.guesses], "text": person.final[1]})
    speed = he.off()
    hums, words = [r for r in rows if r["said"] in HUMS], [r for r in rows if r["said"] in WORDS]
    return {"rows": rows, "wrong_stops": [sum(r["does"] == "stop" for r in hums), len(hums)], "missed_stops": [sum(r["does"] != "stop" for r in words), len(words)], "face_per_second": speed, "at": time.strftime("%Y-%m-%d %H:%M"), "turn": he.turn}


# --- the lips, looked at afterwards: no card waits for it ---
def opening(mouth: np.ndarray) -> np.ndarray:
    """For each picture of the region of the mouth one number: how far it is open. It is the change that explains most of what happens there, and more of it means darker."""
    flat = mouth.reshape(len(mouth), -1)
    flat = flat - flat.mean(axis=0)
    u, s, _ = np.linalg.svd(flat, full_matrices=False)
    way = u[:, 0] * s[0]
    return way if float(way @ flat.mean(axis=1)) <= 0 else -way


def lips_lag(mouth: np.ndarray, sound: bytes) -> float | None:
    """Milliseconds by which the mouth comes after the sound of its own picture. `mouth`: for picture 0, 1, 2 ... how far it is open. None: it does not say.
    A plain way, to a picture (40 ms), from the loudness alone: it finds lips that run behind. Whether they look right, only a person sees."""
    level = np.abs(np.frombuffer(sound, "<i2").astype(np.float32))
    level = np.sqrt([np.mean(level[i * RATE // FPS: (i + 1) * RATE // FPS] ** 2) if level[i * RATE // FPS: (i + 1) * RATE // FPS].size else 0 for i in range(len(mouth))])
    if len(mouth) < 40 or mouth.std() < 1e-6 or level.std() < 1e-6:
        return None
    found = []
    for lag in range(-10, 11):
        a, b = (mouth[lag:], level[:len(level) - lag]) if lag >= 0 else (mouth[:lag], level[-lag:])
        found.append((float(np.corrcoef(a, b)[0, 1]), lag))
    best = max(found)
    return None if best[0] < 0.3 else best[1] * 1000 / FPS


def small(pictures: list[bytes], h264: bool) -> list[np.ndarray]:
    """Every picture as 96 x 96 greys, in its order. One that was not kept is black."""
    if not h264:
        from io import BytesIO

        from PIL import Image

        black = np.zeros((96, 96), np.uint8)
        return [np.asarray(Image.open(BytesIO(p)).convert("L").resize((96, 96)), np.uint8) if p else black for p in pictures]
    import imageio_ffmpeg

    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "h264", "-i", "-", "-fps_mode", "passthrough", "-vf", "scale=96:96", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                          input=b"".join(pictures), capture_output=True, timeout=600, creationflags=no_window())
    return list(np.frombuffer(done.stdout[:len(done.stdout) // 9216 * 9216], np.uint8).reshape(-1, 96, 96))


def look_at_lips(said: dict, face: Face, sounds: dict[str, list[bytes]]) -> None:
    """Into each block "lips": {"n", "p50", ...} in milliseconds, without a sign. It needs as many pictures out of the stream as came in, else it says nothing."""
    try:
        greys = small(face.pictures, face.hello.get("wire") == "h264")
    except (OSError, ValueError, subprocess.SubprocessError):
        greys = []
    whole = len(greys) == len(face.seen)
    for name, b in said.items():
        found = []
        for try_ in b.pop("lips", []) if whole else ():
            at = [i for i, f in enumerate(face.seen) if f[1] == 1 and f[2] == try_["turn"]]
            if len(at) < 40:
                continue
            mouth = np.stack([greys[i][48:78, 28:68] for i in at]).astype(np.float32)
            lag = lips_lag(opening(mouth), sounds[name.split("/")[0]][try_["sound"]])
            found += [abs(lag)] if lag is not None else []
        b.pop("lips", None)
        b["numbers"]["lips"] = numbers(found)


# --- one run ---
class Measures:
    """Listens to what the program of the card says. When the card is ready it measures, and then closes the program's input: with it the card ends."""

    def __init__(self, root: Path, ports: dict[str, int], missing: list[tuple[str, str]], so_far: dict, shown: Callable[[str], None], ears: list[tuple[str, str, bool]], more: list[str], first: str, pages: list[str],
                 page: dict[str, str] | None = None) -> None:
        self.root, self.ports, self.missing, self.shown, self.ears, self.more, self.first, self.pages, self.page = root, ports, missing, shown, ears, more, first, pages, page or {}
        self.said = so_far | {"blocks": dict(so_far["blocks"]), "ears": dict(so_far.get("ears", {})), "problem": "", "stand_in": False}
        self.parts: dict = {}
        self.ready = 0.0
        self.work: threading.Thread | None = None
        self.meter: list[dict] = []
        self.mine: dict[str, dict] = {}

    def hears(self, line: str) -> None:
        self.shown(line)
        try:
            said = json.loads(line) if line.startswith("{") else {}
        except ValueError:
            return
        self.parts = said.get("parts") or self.parts
        if said.get("live") == "failed":
            self.said["problem"] = self.said["problem"] or said.get("problem", "the card failed")
            self._end()
        elif said.get("live") == "ready" and self.work is None:
            self.ready = time.monotonic()
            self.work = threading.Thread(target=self._measures, daemon=True)
            self.work.start()

    def _meters(self) -> None:
        try:
            with socket.create_connection(("127.0.0.1", self.ports["card"]), 20) as s, s.makefile() as lines:
                s.settimeout(None)
                for line in lines:
                    self.meter.append(json.loads(line) | {"here": time.monotonic()})
        except (OSError, ValueError):
            pass

    def _measures(self) -> None:
        face = second = None
        sounds: dict[str, list[bytes]] = {}
        try:
            threading.Thread(target=self._meters, daemon=True).start()
            face = Face(self.ports["face"])
            self.said["stand_in"] = bool(face.hello.get("fake") or face.hello.get("drawn"))
            self.said["renderer"], self.said["wire"] = face.hello.get("renderer", ""), face.hello.get("wire", "jpeg")
            person = Speech(self.ports["speech"], PERSON)
            lines = [spoken([(person.say(text), word) for text, word in clauses]) for clauses in (*LINES, STOPS)]
            person.close()
            turn = 1
            for who, way in self.missing:
                w = WHO[who]
                if who not in sounds:
                    face.change(w.folder)
                    voice = Speech(self.ports["speech"], w.voice)
                    sounds[who] = [voice.say(text) for text in SAYS]
                    voice.close()
                began = time.monotonic()
                b = block(face, self.ports["speech"], w, way, TRIES, turn, {"says": sounds[who], "lines": lines[:-1], "stops": lines[-1]})
                turn += TRIES
                b |= {"at": time.strftime("%Y-%m-%d %H:%M"), "seconds": round(time.monotonic() - began, 1)} | self._card(began)
                summed(b)
                self.said["blocks"][f"{who}/{way}"] = self.mine[f"{who}/{way}"] = b
                write(self.root / "so-far.json", self.said)  # what was measured stays, whatever comes now
                self.shown(json.dumps({"measured": f"{who}/{way}", "tries": b["tries"], "seconds": b["seconds"]}))
            face.close()  # the face server speaks with one caller at a time, and the next one is the page
            self._pages()
            if self.more or self.ears:
                second = Face(self.ports["face"])
                self._more(second, turn)
        except Exception as e:  # noqa: BLE001 - one fault ends the run and gives the card back; what was measured stays
            self.said["problem"] = f"{type(e).__name__}: {e}".splitlines()[0][:300]
        finally:
            self._end()
            if second:
                second.close()
            if face:
                try:
                    look_at_lips(self.mine, face, sounds)
                finally:
                    face.close()

    def _more(self, face: Face, turn: int) -> None:
        """After the calls, so that no fault here costs one of their numbers. One part that fails leaves the others; only a lost card or face ends all."""
        port, ears = self.ports["speech"], None

        def made(voice: str, texts) -> list[bytes]:
            line = Speech(port, voice)
            try:
                return [line.say(text) for text in texts]
            finally:
                line.close()

        def part(name: str, where: dict, do: Callable[[], dict]) -> None:
            nonlocal turn
            began = time.monotonic()
            try:
                found = do()
            except (TimeoutError, RuntimeError, ValueError, KeyError, ImportError) as e:
                found = {"problem": f"{type(e).__name__}: {e}".splitlines()[0][:300]}
                if his := [f[2] for f in face.seen[-500:] if f[1] == 1]:
                    face.stop(his[-1])  # he was in the middle of an answer: the next part begins while he listens
            turn = max([turn, *(f[2] + 1 for f in face.seen[-500:])], default=turn) + 1  # a part that broke off has used some numbers
            where[name] = found | self._card(began) if "memory_gb" not in found else found
            write(self.root / "so-far.json", self.said)
            self.shown(json.dumps({"measured": name} | ({"problem": found["problem"]} if "problem" in found else {})))

        def talk(code: str, say: Callable[[str, str], bytes]) -> dict:
            """`say(text, who)`: "him" or "person"."""
            t = TALKS[code]
            lines = [spoken([(say(text, "person"), word) for text, word in clauses]) for clauses in (*t.lines, t.stops)]
            b = block(face, port, WHO[self.first], "all", half(), turn, {"says": [say(x, "him") for x in t.says], "lines": lines[:-1], "stops": lines[-1], "next": lambda n: say(t.says[n % len(t.says)], "him")}, code)
            b.pop("lips", None)
            summed(b)
            return b | {"at": time.strftime("%Y-%m-%d %H:%M"), "voices": f"{PEOPLE[code]} and {t.his} of Kokoro" if t.his else "VoxCPM2, both"}

        def from_kokoro(code: str) -> Callable[[str, str], bytes]:
            return lambda text, who: made(TALKS[code].his if who == "him" else PEOPLE[code], (text,))[0]

        talks = self.said.setdefault("talks", {})
        face.change(WHO[self.first].folder)
        for code in ("es", "hi"):
            if f"talk {code}" in self.more:
                part(code, talks, lambda: talk(code, from_kokoro(code)))  # noqa: B023 - it is called at once
        says = made(WHO["jarvis"].voice, SAYS)
        if "small sounds" in self.more:
            part("small sounds", self.said, lambda: small_sounds(face, port, says, {v: dict(zip((*HUMS, *WORDS), made(v, (*HUMS, *WORDS)))) for v in HUMMERS}, turn))
        sounds = {code: made(voice, HEARD[code]) for code, voice in PEOPLE.items()}
        try:
            ears = Ears(self.ports["ears"])
            hebrew = "talk he" in self.more or self.ears
            loaded = ears.ask(voice={"him": base64.b64encode(says[0][:RATE * 2 * 8]).decode(), "person": base64.b64encode(sounds["en"][0]).decode()}) if hebrew or "voice" in self.more else {}

            def vox(text: str, who: str) -> bytes:
                said = ears.ask(say=text, **{"as": who})
                if "problem" in said:
                    raise RuntimeError(said["problem"])
                return base64.b64decode(said["sound"])

            if "problem" in loaded:
                self.said["voice"] = loaded
                if "talk he" in self.more:
                    talks["he"] = {"problem": f"no Hebrew voice: {loaded['problem']}"}
            else:
                if "talk he" in self.more:
                    part("he", talks, lambda: talk("he", vox))
                if "voice" in self.more:
                    part("voice", self.said, lambda: one_voice(ears, HeSpeaks(face, says, turn), loaded))
                if self.ears:
                    try:
                        sounds["he"] = [vox(text, "person") for text in HEARD["he"]]
                    except RuntimeError:
                        pass  # then no ear is asked for Hebrew, and the table says so
            for ear in self.ears:
                part(f"{ear[0]}/{ear[1]}", self.said["ears"], lambda: one_ear(ears, HeSpeaks(face, says, turn), ear, sounds))  # noqa: B023
        finally:
            if ears:
                ears.close()

    def _card(self, since: float) -> dict:
        mine = [m for m in self.meter if m["here"] >= since and "load" in m]
        return {"memory_gb": max((m["memory_gb"] for m in mine), default=None), "load": numbers([float(m["load"]) for m in mine])}

    def _pages(self) -> None:
        """The same call in a real browser with the page and the server of this PC. It gives {"tries": [{"page_...": seconds, "stopped": bool}]} for one avatar. The face server speaks with one
        caller at a time: nobody else may have its line now."""
        for who in self.pages:
            b = self.said["blocks"].get(f"{who}/all")
            if not b or self.said["stand_in"]:
                continue
            out = self.root / f"page-{who}.json"
            env = {k: v for k, v in os.environ.items() if not k.startswith("TRAINER_")} | self.page | {"FACE_PORT": str(self.ports["face"]), "SPEECH_PORT": str(self.ports["speech"]), "TRIES": str(TRIES), "OUT": str(out), "WHO": WHO[who].name}
            try:
                subprocess.run(["node", str(PAGE), "--live"], cwd=REPO / "frontend", env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=TRIES * 20 + 60, creationflags=no_window())
                seen = json.loads(out.read_text("utf-8"))
                rows = seen["tries"]
                if not rows:
                    raise ValueError("no try came out of the page")
                if len(rows) < b.get("page_tries", 0):
                    raise ValueError(f"only {len(rows)} tries this time; the {b['page_tries']} of before stay")
                b["numbers"] |= {name: numbers([float(r[name]) for r in rows if r.get(name) is not None]) for name, *_ in ROWS if name.startswith("page_")}
                b.setdefault("not_stopped", {})["page"] = missed([r["stopped"] for r in rows if "stopped" in r])
                b["page_tries"] = len(rows)
                b["page_graphics"] = str(seen.get("graphics", ""))[:160]  # drawn by the processor or by the graphics of this PC: that decides how soon a picture is there
                b.pop("page_problem", None)
            except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
                b["page_problem"] = f"{type(e).__name__}: {e}".splitlines()[0][:200]
            write(self.root / "so-far.json", self.said)
            self.shown(json.dumps({"measured": f"{who}/page"} | ({"problem": b["page_problem"]} if "page_problem" in b else {})))

    def _end(self) -> None:
        try:
            cloud.RUNNING["call"].stdin.close()
        except (KeyError, OSError):
            pass

    def result(self, entry: dict) -> dict:
        if self.work:
            self.work.join(900)
        elif not self.said["problem"]:
            self.said["problem"] = str((entry.get("answer") or {}).get("problem") or "the card was never ready")
        self.said["warm"] = {"parts": self.parts, "seconds": round(sum(self.parts.values()), 1)}
        self.said["run"], self.said["card"] = entry.get("run"), cloud.GPU
        self.said["rows"] = for_rows(self.said)
        return self.said


# --- the table ---
WHO_SAYS = "half of the tries, with the ear large-v3-turbo choosing the language. No person was heard: Spanish and Hindi are spoken by Kokoro, every Hebrew sound (the person and the avatar) by VoxCPM2 on the card. " \
           "The sentences were written by an AI and read by nobody who speaks the language."


def unmoved(who: str, what: str, v: dict) -> bool:
    """Whether this row of a real person has no number because nobody may move her picture. Without her paper a number that is there counts as little."""
    return WHO[who].real and what in UNMOVED and (not v["n"] or bool(consent(who)))


def unseen(b: dict, what: str) -> list[int]:
    """[how often it was seen, how often it had to be]: a word that the ear never wrote, a picture that never came. Without this they would only be missing numbers."""
    if what in b.get("unmoved", ()):  # a real person whom nobody may move
        return [0, 0]
    due = b.get("clauses", 0) if what == "clause_to_words" else b.get("page_tries", 0) if what in UNMOVED else 0
    n = ((b.get("numbers") or {}).get(what) or {"n": 0})["n"]
    return [n, due] if n < due else [0, 0]


def misses(b: dict, what: str) -> bool:
    """Whether this number of a call or a talk is not what docs/STRICT_INTERACTION.md asks for. What was not measured misses nothing."""
    v, target = (b.get("numbers") or {}).get(what) or {"n": 0}, next(t for name, _, t, _ in ROWS if name == what)
    return bool(not_stopped(b, what)[0] or unseen(b, what)[1]) or bool(v["n"] and target) and any(t is not None and v[p] > t for p, t in zip(("p50", "p95"), target))


def slow(b: dict) -> list[str]:
    """What of the pictures of a call misses its target, each with its number."""
    speed, late = b["per_second"].get("p95", 0), b.get("late", 0) / max(1, b.get("pictures", 0))
    lips = [(where, v["p95"]) for where, what in (("lips", "lips"), ("lips in the page", "page_lips")) if (v := (b.get("numbers") or {}).get(what) or {"n": 0})["n"] and v["p95"] > 100]
    return [f"{speed} pictures a second while he speaks"] * (speed < FPS) + [f"{b['listening_per_second']} while he listens"] * (b["listening_per_second"] < LEAST_LISTENING) \
        + [f"{100 * late:.1f} % late pictures"] * (late > 0.01) + [f"{where} {v} ms" for where, v in lips]


def few(n: int) -> str:
    """What reaches its target in too few tries is no proof."""
    return "PASS" if n >= TRIES else f"no PASS: only {n} of {TRIES}"


def not_stopped(b: dict, what: str) -> list[int]:
    return (b.get("not_stopped") or {}).get({"onset_to_stop": "words", "page_onset_to_silence": "page"}.get(what, ""), [0, 0])


def for_rows(said: dict) -> dict[str, str]:
    """{"L01": what this run knows about it}. NOT RUN is said, never left out."""
    def both(blocks: list[tuple[str, dict]], what: str) -> str:
        found = [f"{name} {v['p50']} / {v['p95']}" for name, b in blocks if (v := (b.get("numbers") or {}).get(what) or {"n": 0})["n"]]
        return ", ".join(found)
    calls = [(WHO[w].name, {"numbers": {what: v for what, v in b["numbers"].items() if not unmoved(w, what, v)}, "unmoved": [x for x in UNMOVED if unmoved(w, x, b["numbers"].get(x) or {"n": 0})]} | {k: v for k, v in b.items() if k != "numbers"} if b.get("numbers") else b)
             for w in WHO for b in (said["blocks"].get(f"{w}/all") or {},)]
    still = "".join(f"; {WHO[w].name} {NO_CONSENT}" for w in WHO if (b := said["blocks"].get(f"{w}/all")) and unmoved(w, UNMOVED[0], b["numbers"].get(UNMOVED[0]) or {"n": 0}))
    nobody = "".join(f"; {WHO[w].name} {NO_CONSENT if WHO[w].real and consent(w) else 'NOT RUN'}" for w in WHO if not said["blocks"].get(f"{w}/all"))

    def fails(blocks: list[tuple[str, dict]], *whats: str) -> str:
        found = []
        for what in whats:
            for name, b in blocks:
                if misses(b, what) and not not_stopped(b, what)[0]:
                    seen = unseen(b, what)
                    found.append(f"{name}, {next(words for n, words, *_ in ROWS if n == what)}" + (f", only {seen[0]} of {seen[1]} seen" if seen[1] else ""))
        return f"FAIL: {'; '.join(found)}. " if found else ""
    talks = [(t.name, (said.get("talks") or {}).get(code) or {}) for code, t in TALKS.items()]
    small, out = said.get("small sounds") or {}, {}
    page = both(calls, "page_onset_to_picture")
    out["L01"] = (fails(calls, "page_onset_to_picture") + f"first loud sample to the attentive picture, s (p50 / p95): {page}") if page else fails(calls, "page_onset_to_picture") or "NOT RUN: only the page knows it"
    out["L01"] += still + nobody
    words, page = both(calls + talks, "clause_to_words"), both(calls, "page_clause_to_picture")
    out["L02"] = fails(calls + talks, "clause_to_words", "page_clause_to_picture") + (f"end of a clause to its word, without the picture, s: {words}" if words else "NOT RUN") + (f"; to the picture: {page}" if page else "; to the picture: NOT RUN") + still + nobody
    out["L03"] = "NOT RUN: needs the page and a longer talk"
    out["L04"] = "NOT RUN: whether a sound leaves while the person speaks is decided by the server, and this run has none"
    stops = both(calls + talks, "onset_to_stop")
    quiet = both(calls, "page_onset_to_silence")
    lost = [f"{name}, {where}, {k} of {n}" for name, b in calls + talks for where, what in (("by the word", "onset_to_stop"), ("in the page", "page_onset_to_silence")) for k, n in (not_stopped(b, what),) if k]
    lost += [f"single words of computer voices, {small['missed_stops'][0]} of {small['missed_stops'][1]}"] if small.get("rows") and small["missed_stops"][0] else []
    out["L05"] = (f"FAIL: did not stop him: {'; '.join(lost)}. " if lost else "") + fails(calls + talks, "onset_to_stop", "page_onset_to_silence") + (f"onset to silence in the page, s: {quiet}; " if quiet else "in the page: NOT RUN; ") + (f"first loud sample to the stop, by the first word of the ear, s: {stops}" if stops else "NOT RUN") + (f"; single words that did not stop him: {small['missed_stops'][0]} of {small['missed_stops'][1]}" if small.get("rows") else "") + nobody
    out["L06"] = ("FAIL: " if small.get("rows") and small["wrong_stops"][0] else "") + f"hums that would have stopped him: {small['wrong_stops'][0]} of {small['wrong_stops'][1]} (five computer voices); noise and echo: NOT RUN" if small.get("rows") else "NOT RUN"
    out["L07"] = "NOT RUN: needs the whole call"
    out["L08"] = "NOT RUN: a person judges"
    right = ", ".join(f"{name} {b['language_right'][0]} of {b['language_right'][1]}" for name, b in talks if b.get("tries"))
    wrong = any(b["language_right"][0] < b["language_right"][1] for _, b in talks if b.get("tries"))
    out["L09"] = f"{'FAIL: not always the right one. ' if wrong else ''}Language recognised in a talk: {right}{''.join(f'; {name} NOT RUN' for name, b in talks if not b.get('tries'))}. Made voices, no person" if right else "NOT RUN"
    alike = [(name, b) for name, b in calls if b.get("tries")]
    out["L10"] = "NOT RUN: the talk of 2 to 5 minutes needs the whole call" + (f". The short tries were the same for {', '.join(name for name, _ in alike)}; pictures a second, p95: {', '.join(str(b['per_second'].get('p95')) for _, b in alike)}" if len(alike) > 1 else "")
    done, late = [name for name, b in calls if b.get("tries")], [f"{name}, {', '.join(why)}" for name, b in calls if b.get("tries") and (why := slow(b))]
    late += [f"{WHO[w].name}, the face alone, {', '.join(why)}" for w in WHO if (b := said["blocks"].get(f"{w}/face")) and b.get("tries") and (why := slow(b))]
    out["L11"] = (f"{'FAIL: ' + '; '.join(late) + '. ' if late else ''}Measured for {', '.join(done)}; the first table" if done else "NOT RUN") + nobody
    return out


def table(said: dict | None = None) -> str:
    """For docs/STRICT_INTERACTION.md. A target that was missed is FAIL with its number; what nobody measured is NOT RUN. Only numbers of a real card."""
    said = measured() if said is None else said
    if not said["blocks"] or said.get("stand_in"):
        raise cloud.Refused("There is nothing from a real card yet: no table. NOT RUN.")
    days = sorted({b["at"][:10] for b in said["blocks"].values()})
    out = [f"Measured on {', '.join(days)} on one {said.get('card', cloud.GPU)}, {TRIES} tries for each way, {said.get('renderer', '')}. Start and warming, apart, in seconds (some side by side): {', '.join(f'{k} {v:g}' for k, v in (said.get('warm') or {}).get('parts', {}).items()) or 'not known'}. "
           "The person is a computer voice.", "", "| Who, way | What | Where | n | p50 | p95 | Target | |", "|---|---|---|---|---|---|---|---|"]
    for who in WHO:
        for way in WAYS:
            b = said["blocks"].get(f"{who}/{way}")
            name = f"{WHO[who].name}, {'the face alone' if way == 'face' else 'face, ear and voice'}"
            if b is None:
                out.append(f"| {name} | everything | | 0 | | | | {NO_CONSENT if WHO[who].real and consent(who) else 'NOT RUN'} |")
                continue
            speed, share = b["per_second"], b["late"] / max(1, b["pictures"])
            out.append(f"| {name} | pictures a second while he speaks | card and line | {speed['n']} | {speed.get('p50', '')} | {speed.get('p95', '')} | 25 | {few(speed['n']) if speed.get('p95', 0) >= FPS else 'FAIL'} |")
            out.append(f"| | pictures a second while he listens | card and line | {b['tries']} | {b['listening_per_second']} | | 25, and {LEAST_LISTENING} counts: one picture more or less in {LISTENS:g} s | {few(b['tries']) if b['listening_per_second'] >= LEAST_LISTENING else 'FAIL'} |")
            out.append(f"| | late pictures | card and line | {b['pictures']} | {b['late']} | {100 * share:.1f} % | 1 % | {few(b['tries']) if share <= 0.01 else 'FAIL'} |")
            for words, name_ in (("speaks", "interval_speaking"), ("listens", "interval_listening")):
                v = b.get(name_) or {"n": 0}
                out.append(f"| | from picture to picture while he {words}, s; the longest {v.get('most', '')} | card and line | {v['n']} | {v.get('p50', '')} | {v.get('p95', '')} | | {'' if v['n'] else 'NOT RUN'} |")
            out.append(f"| | memory of the card, GB; load, % | card | {b['load'].get('n', 0)} | {'' if b['memory_gb'] is None else b['memory_gb']}; {b['load'].get('p50', '')} | {b['load'].get('p95', '')} | 96 | {'' if b['load'].get('n') else 'NOT RUN'} |")
            for what, words, target, where in ROWS:
                if way == "face" and what not in ("sound_to_picture", "stop_to_last", "lips"):
                    continue
                v = b["numbers"].get(what) or {"n": 0}
                lost = not_stopped(b, what)
                if lost[1]:
                    words = f"{words}; not stopped: {lost[0]} of {lost[1]}"
                if (seen := unseen(b, what))[1] and not unmoved(who, what, v):
                    words = f"{words}; seen only {seen[0]} of {seen[1]} times"
                mark = NO_CONSENT if unmoved(who, what, v) else "FAIL" if misses(b, what) else "NOT RUN" if not v["n"] else "" if target is None else few(v["n"])
                aim = "" if target is None else " / ".join("" if t is None else f"{t:g}" for t in target)
                out.append(f"| | {words} | {where} | {v['n']} | {v.get('p50', '')} | {v.get('p95', '')} | {aim} | {mark}{' (fewer than 20)' if 0 < v['n'] < TRIES and mark in ('', 'FAIL') else ''} |")
    dash = {"n": 0}

    def nothing(x: dict, what: str) -> str:
        return "" if x.get(what) else f"NOT RUN{': ' + x['problem'] if x.get('problem') else ''}"
    out += ["", f"A talk in each language, {WHO_SAYS}", "", "| Talk | Voices | Onset to the stop, s: n | p50 | p95 | Clause to its word, s: p50 | p95 | End to text, s: p50 | p95 | Right language | Pictures a second, p95 | |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for code, t in TALKS.items():
        b = said.get("talks", {}).get(code) or {}
        v = [b.get("numbers", {}).get(x) or dash for x in ("onset_to_stop", "clause_to_words", "end_to_text")]
        lost = not_stopped(b, "onset_to_stop")
        cells = [f"{v[0]['n']}{f', not stopped: {lost[0]} of {lost[1]}' if lost[1] else ''}", *(x.get(p, "") for x in v for p in ("p50", "p95"))]
        right = b.get("language_right", [])
        bad = b.get("tries") and (any(misses(b, x) for x in ("onset_to_stop", "clause_to_words")) or right[0] < right[1] or b["per_second"].get("p95", 0) < FPS)
        out.append(f"| {t.name} | {b.get('voices', '')} | " + " | ".join(str(c) for c in cells) + f" | {' of '.join(map(str, right))} | {(b.get('per_second') or {}).get('p95', '')} | {nothing(b, 'tries') or ('FAIL' if bad else f'no PASS: only {b["tries"]} tries')} |")
    e = said.get("small sounds") or {}
    out += ["", "Hums and single words of five computer voices over his answer, judged by the rule of the calls: " + (f"{e['wrong_stops'][0]} of {e['wrong_stops'][1]} hums stopped him wrongly, {e['missed_stops'][0]} of "
            f"{e['missed_stops'][1]} words did not stop him." if e.get("rows") else nothing(e, "rows"))]
    e = said.get("voice") or {}
    out += ["", f"The voice VoxCPM2 on the same card. Card before and with it: {e.get('before_gb', '')}; {e.get('memory_gb', '')} GB. Face meanwhile: {e.get('face_per_second') or ''} pictures a second. {nothing(e, 'times')}", "",
            "| Language | n | He listens, first sound, s: p50 | p95 | He speaks: p50 | p95 | Work for a second of sound, p95 | Longest gap, s |", "|---|---|---|---|---|---|---|---|"]
    for code in LANGUAGES if e.get("times") else ():
        a, b = e["times"][f"listens/{code}"], e["times"][f"speaks/{code}"]
        out.append(f"| {code} | {a['heard']['n']} | {a['heard']['p50']} | {a['heard']['p95']} | {b['heard']['p50']} | {b['heard']['p95']} | {b['share']['p95']} | {b['gap']['most']} |")
    out += ["", "The ears, one after the other on the same card, beside the face, the voices and the ear of the call. Seconds for a sentence of two to four seconds, in the container.", "",
            "| Ear | Language | n | He listens: p50 | p95 | He speaks: p50 | p95 | Right language | Card before and with it, GB | Face, pictures a second | |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, how, all_four in EARS:
        e = said.get("ears", {}).get(f"{name}/{how}") or {}
        for code in LANGUAGES if all_four else ("en",):
            a, b = (e.get("times", {}).get(f"{way}/{code}") or dash for way in ("listens", "speaks"))
            right = e.get("language_right", {}).get(code)
            why = nothing(e, "times") or ("" if a["n"] else "NOT RUN: no voice for it")
            out.append(f"| {name}, {how} | {code} | {a['n']} | {a.get('p50', '')} | {a.get('p95', '')} | {b.get('p50', '')} | {b.get('p95', '')} | {' of '.join(map(str, right)) if right and all_four else ''} | {e.get('before_gb', '')}; {e.get('memory_gb', '')} | {e.get('face_per_second') or ''} | {why} |")
    out += ["", "What this run says for each row of docs/STRICT_INTERACTION.md. It fills in numbers; whether a row is PASS, a person decides who has also seen and heard it.", "", "| Row | From this run |", "|---|---|"]
    out += [f"| {row} | {says} |" for row, says in for_rows(said).items()]
    return "\n".join(out)
