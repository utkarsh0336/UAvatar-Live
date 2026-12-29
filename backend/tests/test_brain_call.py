"""A call with a brain, through the real turn path, with stand-ins for ear, voice and language model: python -m tests.test_brain_call

The company and its cards are made up here.
"""
from __future__ import annotations

import json
import tempfile
import threading
from pathlib import Path

from tests.sales_eval import CaptureLLM, FakeSTT, FakeTTS, FakeWS, say
from uav_backend.brain import Brain, spoken
from uav_backend.config import Settings, load_settings
from uav_backend.conversation import Conversation, Turn
from uav_backend.knowledge import Pack
from uav_backend.llm import FixtureLLM, LLMError
from uav_backend.profiles import load
from uav_backend.voices import Voiced

PASSED = 0


def check(ok: bool, what: str) -> None:
    global PASSED
    if not ok:
        raise AssertionError(what)
    PASSED += 1
    print("ok", what)


def card(id, field, say, value="", variant="", status="approved", product="brisk-syringe"):
    return {"id": id, "product": product, "names": ["Brisk Flow", "brisk syringe"] if product != "company" else ["Norvelo"], "field": field, "value": value or say, "variant": variant,
            "say": say, "source": "made up", "status": status}


CARDS = [card("b1", "shelf_life", "The Brisk syringe has a shelf life of 4 years."), card("b2", "codes", "Brisk syringe 5ml: the code is QX7B5.", "QX7B5 | Pack: BLISTER", "5ml"),
         card("b3", "codes", "Brisk syringe 10ml: the code is QX7B10.", "QX7B10 | Pack: BLISTER", "10ml"), card("b4", "storage", "The Brisk syringe is stored dry.", status="pending"),
         card("c1", "contact", "Norvelo customer care is on +00-1234567890.", product="company")]


class Broken:
    name, model = "broken", "broken"

    def stream(self, messages, cancel, stats):
        raise LLMError("429")
        yield


class Voice(FakeTTS):
    def __init__(self):
        self.said = []

    def synthesize_styled(self, text, cancel=None, *, rate_scale=1.0, voice=""):
        self.said.append((voice, text))
        return self.synthesize(text), 0.0


def call(reply="Because of the way light scatters. It is a lovely sight.", avatar="eitan", name="Asha", llm=None, cards=CARDS):
    s = Settings()
    s.sales_nancy = True  # the switch of the sales calls does not matter any more once there is a brain
    model, tts, profiles = CaptureLLM(llm or FixtureLLM(0, 0, reply)), Voice(), load()
    pack = Pack("made-up", cards or [])
    brain_for = lambda a: (Brain(profiles.get(a) or profiles["nancy"], [pack]), Voiced(tts, (profiles.get(a) or profiles["nancy"]).voice))  # noqa: E731
    stt = FakeSTT()
    conv = Conversation(FakeWS(), stt, tts, model, s, log=lambda *_: None, brain_for=brain_for if cards is not None else None)
    conv.local_voice_greeting = lambda: None  # tried on its own below
    conv.on_message({"type": "hello", "avatar": avatar, "display_name": name})
    return conv, stt, model, tts


def answer(conv, stt, text):
    n = len(conv.ws.sent)
    say(conv, stt, text)
    new = conv.ws.sent[n:]
    return [m["text"] for m in new if m["type"] == "caption" and m["speaker"] == "avatar" and m["final"]][-1], new


def main() -> int:
    conv, stt, model, tts = call()
    text, new = answer(conv, stt, "What is the shelf life of the Brisk syringe?")
    check(text == "The Brisk syringe has a shelf life of 4 years.", "a card is said word for word")
    check(not model.calls, "a card needs no request to the language model")
    check(tts.said[-1][0] == "am_michael", "Jarvis speaks with his own voice")
    text, _ = answer(conv, stt, "And how do I store it?")
    check("dry" not in text and "confirmed answer" in text and "1234567890" in text, "a card that is not approved is not said; the contact is")
    text, new = answer(conv, stt, "What is the code?")
    table = next(m for m in new if m["type"] == "table")
    check(table["rows"] == [["5ml", "Blister", "QX7B5"], ["10ml", "Blister", "QX7B10"]] and "screen" in text, "many codes: offered, and shown on the page")
    text, _ = answer(conv, stt, "Yes please.")
    check("QX7B5" in text and "QX7B10" in text, "yes: they are named")
    check(any("Q X seven B five" in t for _, t in tts.said) and not any("QX7B5" in t for _, t in tts.said), "a code is spoken letter by letter, and written as it is")
    text, _ = answer(conv, stt, "Why is the sky blue?")
    check(text.split(". ", 1)[-1].startswith("Because of the way light scatters.") or text.startswith("Because"), "open talk: the language model, after a short word")
    check(len(model.calls) == 1 and "Asha" not in json.dumps(model.calls) and "shelf life of 4" not in json.dumps(model.calls), "neither the caller's name nor a card goes to the language model")
    check(len(conv.history) and not conv.meeting.stage == "closed", "the call goes on")

    conv, stt, model, _ = call(reply="Norvelo syringes are the best and cost only 5 dollars. Buy them now.")
    text, _ = answer(conv, stt, "Tell me something nice about the weather today.")
    check("Norvelo syringes" not in text and "dollars" not in text, "a sentence of the model about the company never reaches the caller")

    conv, stt, _, _ = call(llm=Broken())
    text, _ = answer(conv, stt, "Tell me something about the moon tonight.")
    check(text.endswith("Right now I can only talk about SPM Medicare and its products."), "the language model fails: he says so and the call goes on")
    text, _ = answer(conv, stt, "What is the shelf life of Brisk Flow?")
    check("4 years" in text, "and the cards still answer")

    # a turn that is dropped because the caller goes on speaking did not happen
    conv, stt, _, _ = call()
    answer(conv, stt, "What is the shelf life of the Brisk syringe?")
    dropped = Turn(99)
    conv.turn = dropped
    dropped.cancel.set()
    conv.brain_turn(dropped, "goodbye, no, wait")
    conv.brain.memory.product = "something else"
    text, _ = answer(conv, stt, "And what is the code of it in 5 ml?")
    check("QX7B5" in text and conv.brain.memory.product == "brisk-syringe", "a dropped turn leaves no trace in what he knows of the talk")

    # the welcome
    conv, stt, _, tts = call(avatar="nancy")
    del conv.local_voice_greeting
    conv.local_voice_greeting()
    for _ in range(100):
        if any(m["type"] == "caption" for m in conv.ws.sent):
            break
        threading.Event().wait(0.02)
    hello = [m["text"] for m in conv.ws.sent if m["type"] == "caption" and m["final"]]
    check(hello and hello[0].startswith("Hello Asha! I'm Nancy, an AI avatar of SPM Medicare."), "Nancy greets by the name, and says at once that she is an AI")
    conv, *_ = call(avatar="../../etc")
    check(conv.brain.profile.id == "nancy", "an unknown avatar: Nancy")

    # switched off: as before
    conv, stt, model, tts = call(cards=None, reply="A plain answer of before.")
    check(conv.brain is None and conv.pipeline == conv.settings.sales_pipeline and conv.sales_active, "KNOWLEDGE off: no brain, the old way")
    check(load_settings(Path("__no_env_file__")).knowledge == "", "KNOWLEDGE is off unless it is set")
    with tempfile.TemporaryDirectory() as d:
        try:
            Pack.load("spm", Path(d))
            check(False, "")
        except ValueError as e:
            check("cards.json" in str(e), "a missing pack is said at the start of the server")
    check(spoken("Call +00-1234567890") == "Call plus zero zero one two three four five six seven eight nine zero", "a telephone number is read digit by digit")
    print(f"\n{PASSED} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
