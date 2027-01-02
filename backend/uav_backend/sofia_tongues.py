"""Her voice in Spanish and Hindi, and Hebrew in writing (the part "languages" of SOFIA_INTERACTION). English stays in sofia_voice.py and sofia_lips.py.

Supertonic 3 speaks 31 languages with the same speaker, Spanish and Hindi among them: so she is the same person. Hindi it reads in Devanagari only. Hebrew it does not know: a Hebrew sentence is
never read with another voice, it goes to the page in writing. Her lips: the sounds of the words by the rules of their spelling, found in the recording as the English ones are.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from . import language, manner

_HEBREW = re.compile(r"[\u05d0-\u05ea]")
_SPANISH = [(re.compile(a), b) for a, b in (
    ("uavatar", " Y UW AA B AA T AA R "), ("ch", " CH "), ("ll|y(?=[aeiou])", " Y "), ("rr", " R "), ("qu(?=[ei])|k", " K "), ("gu(?=[ei])", " G "), ("c(?=[ei])|z", " S "), ("g(?=[ei])|j", " HH "), ("h", ""), ("x", " K S "), ("c", " K "), ("ñ", " N Y "), ("v|b", " B "), ("u(?=[aeio])|w", " W "),
    ("i(?=[aeou])", " Y "), ("a", " AA "), ("e", " EH "), ("i|y", " IY "), ("o", " OW "), ("u", " UW "), ("([dfglmnprst])", r" \1 "))]
_HINDI = [(re.compile(a), b) for a, b in (
    ("uavatar", " Y UW AH V T AA R "), ("chh|ch", " CH "), ("sh", " SH "), ("ph|f", " F "), ("th", " TH "), ("dh", " DH "), ("kh|k|q", " K "), ("gh|g", " G "), ("bh|b", " B "), ("jh|j", " JH "), ("aa", " AA "), ("ai", " EH "), ("au", " AO "), ("ee", " IY "), ("oo", " UW "), ("x", " K S "), ("c", " K "),
    ("a$", " AA "), ("a", " AH "), ("e", " EY "), ("i$", " IY "), ("i", " IH "), ("o", " OW "), ("u", " UH "), ("z", " Z "), ("v|w", " V "), ("y", " Y "), ("h", " HH "), ("([dlmnprst])", r" \1 "))]


# The words of her lines that speakable.py leaves in Latin letters: this voice reads Hindi only in Devanagari.
_ALSO = dict(w.split("=") for w in """ai=एआई alvida=अलविदा arabic=अरबी avatar=अवतार avatars=अवतार browser=ब्राउज़र education=एजुकेशन eitan=ऐतान english=अंग्रेज़ी hebrew=हिब्रू hindi=हिंदी is=इस israel=इज़राइल jarvis=जार्विस live=लाइव nancy=नैन्सी noa=नोआ oh=ओह sales=सेल्स
school=स्कूल schools=स्कूल smart=स्मार्ट sofia=सोफ़िया spanish=स्पैनिश student=स्टूडेंट supertonic=सुपरटॉनिक teacher=टीचर teachers=टीचर्स training=ट्रेनिंग ummeed=उम्मीद you=यू aam=आम access=एक्सेस account=अकाउंट app=ऐप board=बोर्ड box=बॉक्स
button=बटन call=कॉल chahenge=चाहेंगे cheezon=चीज़ों chehra=चेहरा class=क्लास code=कोड computer=कंप्यूटर contact=कॉन्टैक्ट course=कोर्स credits=क्रेडिट्स demo=डेमो device=डिवाइस documents=डॉक्यूमेंट्स emergency=इमरजेंसी facts=फ़ैक्ट्स
form=फ़ॉर्म guide=गाइड guzar=गुज़र harkatein=हरकतें in=इन istemal=इस्तेमाल jaanche=जाँचे jaanchiye=जाँचिए jaanchte=जाँचते jinki=जिनकी jinse=जिनसे jiska=जिसका kaale=काले khula=खुला laal=लाल lagbhag=लगभग lessons=लेसन्स local=लोकल
main=मैं microphone=माइक्रोफ़ोन muft=मुफ़्त number=नंबर online=ऑनलाइन paayi=पायी page=पेज phone=फ़ोन photos=फ़ोटो pichhle=पिछले presenter=प्रेज़ेंटर preview=प्रीव्यू products=प्रोडक्ट्स sabr=सब्र sandesh=संदेश save=सेव
sawaalon=सवालों screen=स्क्रीन seedhe=सीधे seema=सीमा server=सर्वर service=सर्विस sign=साइन site=साइट step=स्टेप steps=स्टेप्स stylus=स्टाइलस swagat=स्वागत tareekh=तारीख़ tasveer=तस्वीर team=टीम tok=टोक udaharan=उदाहरण un=उन
upload=अपलोड ve=वे video=वीडियो voice=वॉइस yojana=योजना zinda=ज़िंदा zor=ज़ोर minute=मिनट list=लिस्ट rough=रफ़ version=वर्ज़न time=टाइम workload=वर्कलोड line=लाइन sorry=सॉरी deadline=डेडलाइन ready=रेडी try=ट्राई break=ब्रेक busy=बिज़ी
fix=फ़िक्स test=टेस्ट exactly=एग्ज़ैक्टली message=मैसेज end=एंड goal=गोल clear=क्लियर perfect=परफ़ेक्ट last=लास्ट stress=स्ट्रेस backup=बैकअप decide=डिसाइड idea=आइडिया private=प्राइवेट start=स्टार्ट feedback=फ़ीडबैक risk=रिस्क safe=सेफ़""".split())


@lru_cache(None)
def _hers() -> dict[str, str]:
    from .sofia_manner import _FOR_ALL
    return {s: t for t in ("es", "hi", "he") for s in (*manner.lines(t), *manner.before_a_fact(t), *_FOR_ALL[t])}


def tongue_of(text: str) -> str:
    """In which language this sentence of hers is."""
    return "he" if _HEBREW.search(text) else _hers().get(text) or (k if (k := language.kind(text)[:2]) in ("es", "hi") else "en")


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.replace("ñ", "\0").replace("Ñ", "\0")) if not unicodedata.combining(c)).replace("\0", "ñ").lower()


def sounds(word: str, tongue: str) -> list[str]:
    """The sounds of a word as PocketSphinx names them: near enough to see where each one is in her recording."""
    w = word
    for says, means in _SPANISH if tongue == "es" else _HINDI:
        w = says.sub(means, w)  # what is done stands in capitals, so no later rule touches it
    return w.upper().split() or ["AH"]


def aloud(text: str, tongue: str) -> str:
    """What the voice reads. Product names as they are said."""
    if tongue == "hi":
        from .speakable import speakable
        return re.sub(r"[A-Za-z]+", lambda m: _ALSO.get(m[0].lower(), m[0]), speakable(text.replace("UAvatar", "You Avatar")))
    return text.replace("UAvatar", "Iú Ávatar").replace("Eitan", "Éitan")


class Lips:
    """LipTimes with the words of another language."""

    def __init__(self, tongue: str):
        from .sofia_lips import LipTimes
        self.tongue, self.times = tongue, LipTimes.__new__(LipTimes)
        import threading

        from pocketsphinx import Config, Decoder, get_model_path
        t = self.times
        t.sounds, t.lock, t.known = {}, threading.Lock(), set()
        t.decoder = Decoder(Config(hmm=get_model_path("en-us/en-us"), dict=get_model_path("en-us/cmudict-en-us.dict"), lm=None, loglevel="FATAL"))
        t._spell = lambda key: self.of[key]
        self.of: dict[str, list[str]] = {}

    def words(self, text: str) -> list[str]:
        return [w for part in text.split() if (w := "".join(re.findall(r"[a-zñ0-9]+", _plain(part))))]

    def track(self, pcm, rate: int, text: str) -> dict | None:
        words = self.words(text)
        keys = [f"{self.tongue}{w}".replace("ñ", "ny") for w in words]  # a name of its own: "me" is no English word here
        keys = [re.sub(r"\d", lambda m: "abcdefghij"[int(m[0])], k) for k in keys]
        for k, w in zip(keys, words):
            self.of[k] = sounds(w, self.tongue)
        made = self.times.track(pcm, rate, " ".join(keys))
        if not made or len(made["words"]) != len(words):
            return None
        for item, w in zip(made["words"], words):
            item["text"] = w
        return made

