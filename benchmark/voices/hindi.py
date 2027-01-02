"""The four languages for talking, English, Hindi (also mixed with English), Hebrew and Spanish (docs/STRICT_INTERACTION.md, L09): the same lines by several voices. All lines are invented.
The Hebrew and the Spanish ones were written by an AI, and nobody who speaks these languages has read them.

    set VOICES_FOLDER to a private folder of its own; the rest as for manners_run.py

    python -m benchmark.voices.hindi kokoro           on the processor: as the call would read the caption today, the same voice with Hindi sounds, and the Hindi voices of Kokoro
    python -m benchmark.voices.hindi sofia            the voice that Sofia has (Supertonic 3, processor) in Hindi and Spanish; SOFIA_VOICE_DIR
    python -m benchmark.voices.hindi speak [small]    VoxCPM2, on the card: from the caption in Latin letters, and from speakable.py
    python -m benchmark.voices.hindi hear             gemma4:12b (Ollama, lies on this PC) writes down what it hears, small.en the English lines. Clips under 2 s are too short for gemma4
    python -m benchmark.voices.hindi second           the same with faster-whisper small (many languages), in envs/voxcpm with VOICES_EAR_ON=cuda. Two ears that fail together mean more than one
    python -m benchmark.voices.hindi table            results.json and the tables
    python -m benchmark.voices.hindi page <way> ...   index.html for a person who knows both languages, names hidden

No one who made this can judge how beautiful or how right a voice is in Hindi. The ear program only finds what is clearly wrong.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from .manners import add, folder, rows
from .sound import RATE, even, loudness, read, save, to_rate

WHO = {"jarvis": "Jarvis", "nancy": "Nancy", "sofia": "Sofia", "eitan": "AI teacher"}
ALL, MIXED = tuple(WHO), ("English", "Hinglish", "Hindi", "technical", "trap")


@dataclass(frozen=True)
class Line:
    id: str
    kind: str  # English, Hinglish, Hindi, technical: for the owner. trap: numbers, units, names, words that are also English
    say: str  # the caption
    who: tuple[str, ...] = ("jarvis", "nancy")
    must: tuple[str, ...] = field(default=())  # words that carry the meaning, as speakable.py writes them


LINES = [
    Line("what", "English", "Okay, what happened?"),
    Line("see", "English", "Let's see what we can do."),
    Line("left", "English", "Nice, that first part is done. What is left now?"),
    Line("order", "Hinglish", "Order mil gaya, lekin delivery mein problem hai.", must=("मिल", "लेकिन", "delivery", "problem")),
    Line("first", "Hinglish", "Achha, theek hai. Pehle yeh batao, sabse zaroori kaam kaunsa hai?", must=("पहले", "ज़रूरी", "काम")),
    Line("calm", "Hinglish", "Haan, boliye. Koi jaldi nahi hai.", must=("बोलिए", "जल्दी", "नहीं")),
    Line("step", "Hinglish", "Koi baat nahi, hum ek chhote step se shuru karte hain.", must=("नहीं", "छोटे", "step", "शुरू")),
    Line("hard", "Hindi", "अच्छा, यह तो मुश्किल है। सबसे ज़्यादा परेशानी किस बात की है?", must=("मुश्किल", "परेशानी", "किस")),
    Line("glad", "Hindi", "यह सुनकर अच्छा लगा! अब आगे क्या करना है?", must=("सुनकर", "अच्छा", "आगे")),
    Line("sorry", "Hindi", "माफ़ कीजिए, यह जानकारी मेरे पास नहीं है।", must=("माफ़", "जानकारी", "नहीं")),
    Line("wait", "Hindi", "थोड़ा रुकिए, पहले यह हिस्सा पूरा करते हैं।", must=("थोड़ा", "रुकिए", "हिस्सा", "पूरा")),
    Line("login", "technical", "Login ke baad dashboard par upload button dabaiye.", must=("Login", "dashboard", "upload", "दबाइए")),
    Line("server", "technical", "Server down hai, isliye report download nahi ho rahi.", must=("Server", "down", "report", "नहीं")),
    Line("backup", "technical", "Deadline Friday hai, to pehle testing aur backup complete karte hain.", must=("Deadline", "Friday", "testing", "backup")),
    Line("camera", "technical", "Camera aur microphone ki permission allow kijiye, phir page refresh kijiye.", must=("Camera", "microphone", "permission", "page", "refresh")),
    Line("training", "technical", "Installation mein teen din lagenge, aur training online hogi.", must=("Installation", "तीन", "दिन", "training", "online")),
    Line("units", "trap", "Delivery 3 din mein hogi, aur box 25 kg ka hai.", must=("तीन", "पच्चीस", "किलो")),
    Line("money", "trap", "Iska price ₹2,500 hai, aur tax alag se.", must=("दो", "हज़ार", "पाँच", "सौ", "रुपये", "tax")),
    Line("clock", "trap", "Meeting kal 4:30 baje hai.", must=("कल", "साढ़े", "चार", "बजे")),
    Line("share", "trap", "Hum 1.5 lakh orders bhej chuke hain, 20% baaki hain.", must=("डेढ़", "लाख", "बीस", "परसेंट")),
    Line("name", "trap", "Mera naam Jarvis hai, aur main ek AI hoon.", ("jarvis",), ("नाम", "Jarvis", "मैं", "AI")),
    Line("name", "trap", "Mera naam Nancy hai, aur main ek AI hoon.", ("nancy",), ("नाम", "Nancy", "मैं", "AI")),
    Line("code", "trap", "Code B4 hai, aur version 2.5 chal raha hai.", must=("B4", "version", "दो", "पॉइंट", "पाँच")),
    Line("both", "trap", "Woh log wahan the, to main ne do file bhej di.", must=("लोग", "वहाँ", "थे", "मैं", "दो", "file")),
    Line("size", "trap", "Screen 55 inch ki hai, aur weight 18.5 kg.", must=("Screen", "पचपन", "inch", "साढ़े", "अठारह", "किलो")),
    Line("es-what", "Spanish", "Bueno, ¿qué pasó?", ALL, ("qué", "pasó")),
    Line("es-order", "Spanish", "El pedido llegó, pero hay un problema con la entrega.", ALL, ("pedido", "pero", "problema", "entrega")),
    Line("es-see", "Spanish", "Veamos qué podemos hacer.", ALL, ("veamos", "podemos", "hacer")),
    Line("es-sorry", "Spanish", "Siento mucho escuchar eso. No hay prisa.", ALL, ("siento", "escuchar", "no", "prisa")),
    Line("es-glad", "Spanish", "¡Qué buena noticia, felicidades!", ALL, ("buena", "noticia", "felicidades")),
    Line("es-number", "Spanish", "La entrega llega en tres días, y la caja pesa veinticinco kilos.", ALL, ("tres", "días", "veinticinco", "kilos")),
    Line("es-login", "Spanish", "Después de iniciar sesión, hay que pulsar el botón Upload.", ALL, ("después", "sesión", "pulsar", "botón")),
    Line("es-step", "Spanish", "No pasa nada, empezamos con un paso pequeño.", ALL, ("nada", "empezamos", "paso", "pequeño")),
    Line("he-what", "Hebrew", "אוקיי, מה קרה?", ALL, ("מה", "קרה")),
    Line("he-order", "Hebrew", "ההזמנה התקבלה, אבל יש בעיה במשלוח.", ALL, ("ההזמנה", "אבל", "בעיה", "במשלוח")),
    Line("he-see", "Hebrew", "בואו נראה מה אפשר לעשות.", ALL, ("נראה", "אפשר", "לעשות")),
    Line("he-sorry", "Hebrew", "צר לי לשמוע. אין שום לחץ.", ALL, ("לשמוע", "אין", "לחץ")),
    Line("he-glad", "Hebrew", "איזה יופי, אלה חדשות נהדרות!", ALL, ("יופי", "חדשות", "נהדרות")),
    Line("he-number", "Hebrew", "המשלוח יגיע בעוד שלושה ימים, והקופסה שוקלת עשרים וחמישה קילו.", ALL, ("המשלוח", "שלושה", "ימים", "עשרים", "וחמישה")),
    Line("he-login", "Hebrew", "אחרי הכניסה למערכת אפשר ללחוץ על הכפתור Upload.", ALL, ("הכניסה", "למערכת", "ללחוץ", "הכפתור")),
    Line("he-step", "Hebrew", "אין בעיה, נתחיל בצעד אחד קטן.", ALL, ("בעיה", "נתחיל", "צעד", "קטן")),
]
CODES = {"Spanish": "es", "Hebrew": "he"}
WAYS = {"today": "Kokoro today (caption read as English)", "own": "Kokoro, the same voice with Hindi sounds", "hindi": "Kokoro, a Hindi voice", "blend": "Kokoro, half the same voice and half the Hindi one", "latin": "VoxCPM2 from the caption", "script": "VoxCPM2 from speakable.py", "native": "Kokoro, a Spanish voice", "native2": "Kokoro, em_santa", "sofia": "Supertonic 3, the voice Sofia has"}
SPANISH = {"jarvis": "em_alex", "nancy": "ef_dora", "sofia": "ef_dora", "eitan": "em_santa"}
HINDI = {"jarvis": "hm_omega", "nancy": "hf_alpha"}  # the other two are hm_psi and hf_beta
SEEDS = (11, 12, 13)
EAR, ROOM = "gemma4:12b", 16


def lines(who: str) -> list[Line]:
    return [x for x in LINES if who in x.who]


def line_of(name: str) -> Line:
    who, line = name.split("/")[:2]
    return next(x for x in (lines(who) if who != "sofia" else LINES) if x.id == line)


def script(say: str) -> str:
    if any(x.say == say and x.kind in CODES for x in LINES):
        return say
    from uav_backend.speakable import speakable
    return speakable(say)


def kokoro() -> None:
    from uav_backend.speakable import has_hindi, sounds
    from uav_backend.speech import KokoroTTS
    from uav_backend.voice_choice import BEST, SPEED, Mixed, as_loud, kind_of, trimmed, warmer

    from .kokoro_voices import MODEL
    tts = KokoroTTS(str(MODEL / "kokoro-v1.0.onnx"), str(MODEL / "voices-v1.0.bin"))
    tts.warm()
    done = rows(folder() / "spoken.jsonl")
    for who in WHO:
        voices = {"native": tts.k.get_voice_style(SPANISH[who])} | ({"own": Mixed(tts, BEST[{"jarvis": "eitan"}.get(who, who)]).style, "native2": tts.k.get_voice_style("em_santa")} if who == "jarvis" else {"own": Mixed(tts, BEST[who]).style} if who == "nancy" else {})
        for line in (x for x in lines(who) if x.kind == "Spanish"):
            for way, style in voices.items():
                name = f"{who}/{line.id}/{way}/1"
                if name not in done:
                    began = time.perf_counter()
                    made = tts.k.create(tts.k.tokenizer.phonemize(line.say, "es"), voice=style, speed=SPEED[kind_of(line.say)], is_phonemes=True)[0]
                    sound = as_loud(warmer(trimmed(np.asarray(made, np.float32))))
                    took, seconds = time.perf_counter() - began, len(sound) / RATE
                    save(folder() / "raw" / f"{name}.wav", sound, RATE)
                    add(folder() / "spoken.jsonl", {"name": name, "say": line.say, "first": round(took, 3), "share": round(took / seconds, 3), "seconds": round(seconds, 2)})
        if who not in ("jarvis", "nancy"):
            continue
        mixed = Mixed(tts, BEST[{"jarvis": "eitan"}.get(who, who)])
        voices = {"today": mixed.style, "own": mixed.style, "hindi": tts.k.get_voice_style(HINDI[who])}
        voices["blend"] = .5 * voices["own"] + .5 * voices["hindi"]
        for line in (x for x in lines(who) if x.kind in MIXED):
            for way, style in voices.items():
                name, text = f"{who}/{line.id}/{way}/1", line.say if way == "today" else script(line.say)
                if name in done:
                    continue
                spoken, phonemes = text, has_hindi(text) and way != "today"
                if phonemes:
                    spoken = sounds(text, tts.k.tokenizer.phonemize, indian=way in ("hindi", "blend"))
                took = []
                for _ in range(3):
                    began = time.perf_counter()
                    made = tts.k.create(spoken, voice=style, speed=SPEED[kind_of(line.say)], lang="en-us", is_phonemes=phonemes)[0]
                    sound = as_loud(warmer(trimmed(np.asarray(made, np.float32))))
                    took.append(time.perf_counter() - began)
                seconds = len(sound) / RATE
                save(folder() / "raw" / f"{name}.wav", sound, RATE)
                add(folder() / "spoken.jsonl", {"name": name, "say": text, "sounds": spoken if phonemes else "", "first": round(float(np.median(took)), 3), "share": round(float(np.median(took)) / seconds, 3), "seconds": round(seconds, 2)})
        print(WHO[who], "made", flush=True)


def jobs() -> list[dict]:
    from .manners_run import like
    return [{"name": f"{w}/{x.id}/{way}/{s}", "say": script(x.say) if way == "script" else x.say, "about": "", "like": str(like(w)), "seed": s}
            for w in WHO for x in lines(w) for way in ("latin", "script") for s in SEEDS if x.kind != {"script": "English", "latin": "Hindi"}[way] and not (way == "latin" and x.kind in CODES)]


def sofia() -> None:
    from uav_backend.sofia_voice import Voice
    voice, done = Voice(Path(os.environ["SOFIA_VOICE_DIR"])), rows(folder() / "spoken.jsonl")
    for line in LINES:
        name = f"sofia/{line.id}/sofia/1"
        if name in done or line.kind in ("English", "Hebrew") or line.id == "name":
            continue
        voice.settings.extra = {"lang": CODES.get(line.kind, "hi")}
        began = time.perf_counter()
        sound, rate = voice.render(script(line.say))
        took, seconds = time.perf_counter() - began, len(sound) / rate
        save(folder() / "raw" / f"{name}.wav", sound, rate)
        add(folder() / "spoken.jsonl", {"name": name, "say": script(line.say), "first": round(took, 3), "share": round(took / seconds, 3), "seconds": round(seconds, 2)})


# ---------- what was heard
def sound_of(text: str, read=None) -> str:
    """The text as sounds without length, stress and the fine differences that no one hears in a quick sentence, so that Hindi and Latin letters can be compared."""
    from uav_backend.speakable import sounds, speakable
    if read is None:
        from kokoro_onnx.tokenizer import Tokenizer
        global _TOKENS
        _TOKENS = globals().get("_TOKENS") or Tokenizer()
        read = _TOKENS.phonemize
    said = sounds(speakable(text), read, indian=True).lower()
    said = re.sub(r"[ˈˌːʰ̃.,!?;:\"“”—ᵊ-]", "", said)
    for a, b in (("ɖ", "d"), ("ʈ", "t"), ("ɽ", "d"), ("ɟ", "j"), ("ʤ", "j"), ("dʒ", "j"), ("tʃ", "c"), ("ʧ", "c"), ("ɡ", "g"), ("ʋ", "v"), ("w", "v"), ("ɔ", "o"), ("ɒ", "o"), ("ɑ", "a"), ("ʌ", "a"), ("ə", "a"), ("ɐ", "a"), ("æ", "e"), ("ɛ", "e"), ("ɜ", "a"), ("ɪ", "i"),
                 ("ᵻ", "i"), ("ʊ", "u"), ("ɾ", "r"), ("ɹ", "r"), ("ŋ", "n"), ("ɳ", "n"), ("ɲ", "n"), ("z", "j"), ("f", "p"), ("aa", "a"), ("aɪ", "ai")):
        said = said.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"\s+", " ", said)).strip()


def speakable_of(text: str) -> str:
    from uav_backend.speakable import speakable
    return speakable(text)


def near(a: str, b: str) -> float:
    """1: the same letters in the same order. The share of letters that are common to both."""
    return SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", ""), autojunk=False).ratio()


def letters(text: str) -> str:
    """Spanish and Hebrew letter by letter, without accents and points; the ear writes 3 for a number that was said as a word."""
    import unicodedata
    for figure, said in ((("25", "veinticinco"), ("3", "tres")) if not re.search("[\u05d0-\u05ea]", text) else (("25", "עשרים וחמישה"), ("3", "שלושה"))):
        text = re.sub(rf"(?<!\d){figure}(?!\d)", said, text)
    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", text))


def compare(line: Line, heard: str, read=None) -> dict:
    """`alike`: the whole sentence, sound against sound. `missing`: words that carry the meaning and to which no one or two words that were heard in a row come near."""
    if line.kind == "English":
        from .hear import compare as english
        found = english(line.say, heard)
        return {"heard": heard, "alike": round(near(sound_of(line.say, read), sound_of(heard, read)), 3), "missing": found["missing"], "right": found["right"]}
    form = (lambda t, _: letters(t)) if line.kind in CODES else sound_of
    words = form(heard, read).split()
    runs = [*words, *("".join(words[i:i + 2]) for i in range(len(words) - 1)), *("".join(words[i:i + 3]) for i in range(len(words) - 2))]
    there = lambda s: bool(s) and (s in "".join(words) or max((near(s, r) for r in runs), default=0) >= .72)  # noqa: E731 - "milgaya" holds "mil"
    missing = [w for w in line.must if not any(there(form(v, read).replace(" ", "")) for v in (w, *ALSO.get(w, ())))]
    alike = near(form(line.say, read), form(heard, read))
    wrote = {w.lower() for w in re.findall(r"[^\W_]+(?:[\u0900-\u0963]+[^\W_]*)*", speakable_of(heard))}
    exact = [w for w in line.must if w.lower() in wrote]
    return {"heard": heard, "alike": round(alike, 3), "missing": missing, "right": not missing and alike >= (.55 if line.kind == "trap" else .8), "letter_by_letter": round(len(exact) / len(line.must), 2)}


# Said in English inside of a Hindi sentence a number is as right; and the ear itself writes "fifty-five" for पचपन now and then
ALSO = {"पचपन": ("fifty five",), "अठारह": ("eighteen",), "तीन": ("three",), "पच्चीस": ("twenty five",), "चार": ("four",), "साढ़े": ("thirty", "point five"), "डेढ़": ("one point five", "एक पॉइंट पाँच", "एक दशमलव पाँच"), "हज़ार": ("thousand",), "सौ": ("hundred",),
        "रुपये": ("rupees", "रुपए"), "दो": ("two",), "पाँच": ("five",), "बीस": ("twenty",), "परसेंट": ("percent", "प्रतिशत"), "किलो": ("kg", "केजी", "kilogram"), "लाख": ("lakh",), "पॉइंट": ("दशमलव",)}


ASK = ("Write down word for word what is said in this recording. The speaker uses Hindi, English, or both in one sentence. Write Hindi words in Devanagari and English words in Latin letters. "
       "Write numbers as words. If a part cannot be understood, write [unclear] there. Only the words, nothing else.")


DEAF = re.compile(r"(?i)\b(?:cannot|unable|no audio|upload)\b.*\b(?:audio|recording|file)")  # it answers that there is no sound: a fault of the ear, not of the voice


def asked(clip: Path, layers: int, ask: str = ASK) -> str:
    """By the Ollama that runs on this PC anyway; nothing leaves the PC."""
    import base64
    import io
    import urllib.request
    import wave
    sound, rate = read(clip)
    file = io.BytesIO()
    with wave.open(file, "wb") as w:
        w.setparams((1, 2, 16000, 0, "NONE", ""))
        sound = to_rate(sound, rate, 16000)
        sound = np.pad(sound, (4800, max(4800, 4 * 16000 - len(sound))))
        w.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    body = {"model": EAR, "stream": False, "think": False, "keep_alive": "3m", "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 120} | ({} if layers < 0 else {"num_gpu": layers}),
            "messages": [{"role": "user", "content": ask, "images": [base64.b64encode(file.getvalue()).decode()]}]}
    with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=600) as answer:
        return json.load(answer)["message"]["content"].strip()


def unload() -> None:
    """It holds up to 12 GB of this PC, and other programs need them. Ollama itself goes on."""
    import urllib.request
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps({"model": EAR, "keep_alive": 0}).encode(), {"Content-Type": "application/json"}), timeout=60).read()
    except OSError as e:
        print("unload", EAR, "by hand:", e)


def free_gb() -> float:
    import ctypes

    class Memory(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong), *((n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e"))]
    m = Memory(size=ctypes.sizeof(Memory))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.free / 2**30


def hear(most: str = "9999") -> None:
    """Every answer goes into heard.jsonl at once, so the next run asks only for what is new. However it ends, the model is unloaded."""
    if free_gb() < ROOM:
        raise SystemExit(f"{EAR} needs {ROOM} GB of free memory: {free_gb():.1f} are free. Not started; `second` needs far less")
    try:
        _hear(int(most))
    finally:
        unload()


def _hear(most: int) -> None:
    """The clips one after another, those of each way in turn, so that a run that is stopped has a bit of everything."""
    spoken, file = rows(folder() / "spoken.jsonl"), folder() / "heard.jsonl"
    done, english, layers = rows(file), None, int(os.environ.get("EAR_LAYERS", "-1"))
    todo = sorted((n for n, r in spoken.items() if "problem" not in r and (done.get(n, {}).get("of") != (folder() / "raw" / f"{n}.wav").stat().st_mtime_ns or DEAF.search(done[n]["heard"]) and not done[n].get("again"))), key=lambda n: int(n.rsplit("/", 1)[1]))
    for n, name in enumerate(todo[:most]):
        clip, began = folder() / "raw" / f"{name}.wav", time.time()
        if line_of(name).kind == "English":  # short clips, and for English there is a better ear
            if english is None:
                from .hear import Ear
                english = Ear(threads=4)
            said = english.hear(*read(clip))
        else:
            said = asked(clip, layers, *["Transcribe this Hindi and English speech."] * (name in done))
        add(file, {"name": name, "of": clip.stat().st_mtime_ns} | compare(line_of(name), said) | {"ear": EAR if line_of(name).kind != "English" else "small.en", "again": name in done})
        if n % 10 == 0:
            print(time.strftime("%H:%M:%S"), n + 1, "of", len(todo), f"{time.time() - began:.1f} s", name, rows(file)[name]["heard"], flush=True)


def second() -> None:
    from .hear import MODEL, Ear
    spoken, file, ear = rows(folder() / "spoken.jsonl"), folder() / "second.jsonl", Ear(MODEL.with_name("small"))
    done, began = rows(file), time.time()
    for name in spoken:
        clip = folder() / "raw" / f"{name}.wav"
        if "problem" in spoken[name] or done.get(name, {}).get("of") == clip.stat().st_mtime_ns or line_of(name).kind == "English":
            continue
        sound, code = to_rate(*read(clip), 16000), CODES.get(line_of(name).kind, "hi")
        said, _ = ear.model.transcribe(sound, language=code, beam_size=5, condition_on_previous_text=False, temperature=0.0)
        _, free = ear.model.transcribe(sound, beam_size=1)  # which language it takes it for when nobody tells it
        add(file, {"name": name, "of": clip.stat().st_mtime_ns, "heard": " ".join(p.text.strip() for p in said), "language": free.language, "of_four": max("en hi he es".split(), key=dict(free.all_language_probs).get)})
    print(f"{time.time() - began:.0f} s")


def table() -> dict:
    spoken, heard, out = rows(folder() / "spoken.jsonl"), rows(folder() / "heard.jsonl"), {}
    for name, r in list(heard.items()):  # by the rules of today
        heard[name] = r | compare(line_of(name), r["heard"])
        if DEAF.search(r["heard"]):
            del heard[name]
    for name, r in rows(folder() / "second.jsonl").items():
        also = compare(line_of(name), r["heard"])
        if line_of(name).kind in CODES:
            heard[name] = r | also | {"second": r["heard"], "second_right": also["right"]}
        elif name in heard:
            heard[name] |= {"second": r["heard"], "of_four": r.get("of_four"), "second_right": also["right"], "missing_in_both": [w for w in heard[name]["missing"] if w in also["missing"]]}
    for way in WAYS:
        for kind in (*MIXED, *CODES):
            own = [n for n in spoken if n.split("/")[2] == way and line_of(n).kind == kind and "problem" not in spoken[n]]
            ears = [heard[n] for n in own if n in heard]
            if own:
                clock = lambda k: [spoken[n][k] for n in own]  # noqa: E731
                out[f"{way}/{kind}"] = {"clips": len(own), "heard": len(ears), "right": sum(e["right"] for e in ears), "second": sum(e.get("second_right", e["right"]) for e in ears), "language": dict(Counter(e["of_four"] for e in ears if "of_four" in e)), "one_of_both": sum(e["right"] or e.get("second_right", False) for e in ears), "alike": round(float(np.median([e["alike"] for e in ears])), 3) if ears else None,
                                        "first": round(float(np.median(clock("first"))), 3), "first_worst": round(max(clock("first")), 3), "share": round(float(np.median(clock("share"))), 3), "share_worst": round(max(clock("share")), 3)}
    wrong = {}
    for n, r in sorted(heard.items()):
        if not r["right"]:
            wrong[n] = {"said": spoken[n]["say"], "heard": r["heard"], "missing": r["missing"], "alike": r["alike"]} | {k: r[k] for k in ("second", "second_right", "missing_in_both") if k in r}
    (folder() / "results.json").write_text(json.dumps({"ways": out, "wrong": wrong}, indent=1, ensure_ascii=False), "utf-8")
    return {"ways": out, "wrong": wrong}


# ---------- the page
NAMES = {"today": "Aaj ki awaaz, aaj jaisi", "own": "Aaj ki awaaz, Hindi ke saath", "hindi": "Kokoro ki Hindi awaaz", "blend": "Aaj ki awaaz aur Hindi awaaz, aadhi aadhi", "latin": "VoxCPM2 (Latin)", "script": "VoxCPM2", "native": "Kokoro ki Spanish awaaz", "native2": "Kokoro ki doosri Spanish awaaz", "sofia": "Sofia ki aaj ki awaaz"}
WORDS = {
    "title": "Hindi, English, Spanish, Hebrew: kaun si awaaz sahi bolti hai?",
    "intro": "Yeh page us insaan ke liye hai jo Hindi aur English dono acche se bolta hai. Headphone lagao, sab suno, phir woh chuno jo sahi aur asli lagti hai. Koi shabd galat bola ho to neeche likh do. "
             "Spanish aur Hebrew ke sentences AI ne likhe hain. Abhi tak kisi Spanish ya Hebrew bolne wale ne inhe nahi padha: jo bhasha aap nahi bolte, use chhod do. "
             "Volume sab ka barabar hai. Jagah har sentence mein badal jaati hai. Sab AI awaazein hain, kisi asli insaan ki copy nahi.",
    "ask": "Play dabao, sab suno, phir ek chuno",
}


def page(*ways: str) -> dict:
    import hashlib
    import random
    import shutil
    spoken, heard, clips, solution, tries = rows(folder() / "spoken.jsonl"), rows(folder() / "heard.jsonl"), {}, {}, {}
    dice = random.Random(hashlib.sha256(json.dumps([ways, {n: (folder() / "raw" / f"{n}.wav").stat().st_mtime_ns for n in spoken if "problem" not in spoken[n]}], sort_keys=True).encode()).hexdigest())
    shutil.rmtree(folder() / "sounds", ignore_errors=True)
    for w in WHO:
        for n, x in enumerate((x for x in LINES if x.kind != "trap" and (w in x.who or w == "sofia" and x.kind != "English")), 1):
            own = {}
            for way in ways:
                real = {"script": "latin", "own": "today"}.get(way, way) if x.kind == "English" else way
                names = sorted((k for k in spoken if k.startswith(f"{w}/{x.id}/{real}/") and "problem" not in spoken[k]), key=lambda k: int(k.rsplit("/", 1)[1]))
                own[way] = next((k for k in names if heard.get(k, {}).get("right")), names[0]) if names else ""
            order = [v for v in ways if own[v]]
            if not order:
                continue
            dice.shuffle(order)
            clips[f"{w}/{x.id}"], solution[f"{w}/{x.id}"] = [], {}
            for letter, way in zip("ABCDE", order):
                sound, name = even(*read(folder() / "raw" / f"{own[way]}.wav")), f"sounds/{w}-{n}-{letter}.wav"
                save(folder() / name, sound, RATE)
                clips[f"{w}/{x.id}"].append({"letter": letter, "src": name})
                solution[f"{w}/{x.id}"][letter] = way
                tries[f"{w}/{x.id}/{way}"] = {"try": own[way], "lufs": round(loudness(sound, RATE), 1)}
    build = f"{dice.getrandbits(24):06x}"
    data = {"build": build, "avatars": [{"id": w, "name": n} for w, n in WHO.items()], "words": WORDS, "keyFile": "key.js", "lines": [{"id": x.id, "kind": {"technical": "Technical"}.get(x.kind, x.kind), "text": x.say} for x in LINES if x.kind != "trap"], "clips": clips}
    if (folder().parent / "index.html").is_file():  # manners_page.py
        data["more"] = {"href": "../index.html", "textContent": "Pehla page: English mein bhaav ke saath"}
    html = Path(__file__).with_name("page.html").read_text("utf-8").replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    (folder() / "index.html").write_text(html, "utf-8")
    key = {"build": build, "names": {w: NAMES[w] for w in ways}, "solution": solution, "tries": tries}
    (folder() / "key.js").write_text("window.KEY = " + json.dumps(key, indent=1, ensure_ascii=False) + ";\n", "utf-8")
    return key


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    what = args[0]
    if what == "speak":
        from .manners_run import speak
        speak(jobs(), small="small" in args)
    elif what == "table":
        found = table()
        for name, r in found["ways"].items():
            print(f"{name:18}", r)
        for name, r in found["wrong"].items():
            print(name, r["missing"], r["alike"], "|", r["said"], "|", r["heard"], "|", "right" if r.get("second_right") else r.get("missing_in_both", ""), r.get("second", ""))
    elif what == "page":
        print(page(*args[1:])["build"])
    else:
        {"kokoro": kokoro, "sofia": sofia, "hear": hear, "second": second}[what](*args[1:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
