"""Offline unit checks (no network, no models): `python -m tests.test_units` from backend/."""
from __future__ import annotations

import io
import json
import threading
import urllib.request
from pathlib import Path
from types import SimpleNamespace

from uav_backend.config import load_settings
from uav_backend.llm import Cancelled, GroqLLM, LLMError, StreamStats, make_llm, parse_sse_lines
from uav_backend.speech import SentenceChunker, Transcript, clean_for_speech, fix_terms

FAKE_KEY = "gsk_test_not_a_real_key_0000"
passed = 0


def check(cond: bool, label: str) -> None:
    global passed
    if not cond:
        raise AssertionError(label)
    passed += 1
    print(f"  ok  {label}")


def sse(*objs) -> list[bytes]:
    lines = []
    for o in objs:
        lines.append(b"data: " + (o if isinstance(o, bytes) else json.dumps(o).encode()) + b"\n")
        lines.append(b"\n")
    return lines


def chunk(content=None, reasoning=None):
    d = {}
    if content is not None:
        d["content"] = content
    if reasoning is not None:
        d["reasoning"] = reasoning
    return {"id": "x", "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": d}]}


def test_sse() -> None:
    print("SSE parsing (OpenAI-compatible stream format)")
    lines = sse({"choices": [{"delta": {"role": "assistant", "content": ""}}]}, chunk(reasoning="thinking..."),
                chunk("Hello"), chunk(" there."), {"choices": [{"delta": {}, "finish_reason": "stop"}],
                                                  "x_groq": {"id": "req_1"}}, b"[DONE]", chunk("ignored"))
    out = list(parse_sse_lines(iter(lines)))
    check(out == ["Hello", " there."], "speaks only delta.content; skips reasoning, empty and post-[DONE] chunks")
    try:
        list(parse_sse_lines(iter(sse({"error": {"message": "rate limit"}}))))
        check(False, "error event raises")
    except LLMError as e:
        check("rate limit" in str(e), "error event raises LLMError with provider message")


def test_groq_offline() -> None:
    print("Groq adapter (offline: request built, never sent)")
    g = GroqLLM(FAKE_KEY, "openai/gpt-oss-20b", "https://api.groq.com/openai/v1", "low", 400)
    body = g.build_body([{"role": "user", "content": "hi"}])
    check(body["stream"] is True and body["model"] == "openai/gpt-oss-20b", "streaming body uses configured model")
    check(body.get("reasoning_effort") == "low", "reasoning_effort passed when configured")
    check(FAKE_KEY not in json.dumps(body), "key is not in the request body")
    check(FAKE_KEY not in repr(g), "key is not in repr()")
    settings = lambda knowledge: SimpleNamespace(llm_provider="groq", groq_api_key=FAKE_KEY, groq_model="m", groq_base_url="https://api.groq.com/openai/v1", groq_reasoning_effort="low",  # noqa: E731
                                                 groq_max_completion_tokens=400, knowledge=knowledge)
    check([make_llm(settings(k)).build_body([])["temperature"] for k in ("one", "")] == [0.1, 0.6], "with cards the model hardly varies its choice")
    g2 = GroqLLM("", "m", "https://api.groq.com/openai/v1")
    try:
        list(g2.stream([], threading.Event(), StreamStats()))
        check(False, "missing key refused")
    except LLMError as e:
        check("GROQ_API_KEY" in str(e) and FAKE_KEY not in str(e), "missing key refused before any network call")

    # Stream through a fake HTTP response: header carries the key, cancel stops the stream.
    captured = {}

    class FakeResp(io.BytesIO):
        pass

    def fake_urlopen(req, timeout=None):
        captured["auth"] = req.get_header("Authorization")
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data)
        return FakeResp(b"".join(sse(chunk("One."), chunk(" Two."), chunk(" Three."), b"[DONE]")))

    orig = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        stats = StreamStats()
        out = list(g.stream([{"role": "user", "content": "hi"}], threading.Event(), stats))
        check(out == ["One.", " Two.", " Three."], "streams deltas from the response")
        check(captured["auth"] == f"Bearer {FAKE_KEY}", "key sent only in the Authorization header")
        check(captured["url"] == "https://api.groq.com/openai/v1/chat/completions", "official endpoint URL")
        check(captured["body"]["messages"] == [{"role": "user", "content": "hi"}], "only the conversation is sent")
        check(stats.first_token_ms is not None and stats.first_token_ms >= 0, "first-token time recorded")
        cancel = threading.Event()
        got = []
        try:
            for d in g.stream([{"role": "user", "content": "hi"}], cancel, StreamStats()):
                got.append(d)
                cancel.set()
            check(False, "cancel raises")
        except Cancelled:
            check(got == ["One."], "cancel stops the stream after the current delta")
    finally:
        urllib.request.urlopen = orig


def test_chunker() -> None:
    print("Sentence chunker")
    c = SentenceChunker()
    out = []
    for tok in "Sure. Our starter plan includes onboarding, training, and support. Want a demo?".split(" "):
        out += c.feed(tok + " ")
    out += c.flush()
    check(out[0].startswith("Sure. Our starter plan"), "first chunk is not a lone short word")
    check("".join(out).replace(" ", "") == "Sure.Ourstarterplanincludesonboarding,training,andsupport.Wantademo?",
          "no text lost or duplicated")
    check(clean_for_speech("**Hi** `x` [link](http://a)") == "Hi x link", "markdown removed before speech")
    import uav_backend.speech as sp

    def chunks(text: str) -> list[str]:
        c, o = SentenceChunker(), []
        for tok in text.split(" "):
            o += c.feed(tok + " ")
        return o + c.flush()

    long_first = "Hi there! I'm Nancy, your product and sales presenter at UAvatar-Live. I can walk you through booking."
    out = chunks(long_first)
    check(out[0] == "Hi there! I'm Nancy,", f"first chunk ends at the first clause break ({out[0]!r})")
    check("".join(out).replace(" ", "") == long_first.replace(" ", ""), "clause cut loses no text")
    out = chunks("Absolutely, I can help with that. Our starter plan includes onboarding and staff training.")
    check(out[0] == "Absolutely, I can help with that.", "short comma opener is not cut off alone")
    nobreak = "I can walk you through the booking flow for your whole clinic team today and next week too"
    out = chunks(nobreak)
    check(len(out[0]) <= 48 and not out[0].endswith(" "), f"no break: first chunk cut at a word boundary ({out[0]!r})")
    old = sp.FIRST_CHUNK_MODE
    try:
        sp.FIRST_CHUNK_MODE = "legacy"
        check(chunks(long_first)[0].endswith("UAvatar-Live."), "legacy mode keeps the old whole-sentence first chunk")
    finally:
        sp.FIRST_CHUNK_MODE = old


def test_config(tmp: Path) -> None:
    print("Config")
    envf = tmp / "t.env"
    envf.write_text(f"GROQ_API_KEY={FAKE_KEY}\nGROQ_MODEL=openai/gpt-oss-120b\n", encoding="utf-8")
    s = load_settings(envf)
    check(s.groq_model == "openai/gpt-oss-120b" and s.groq_key_configured, "model and key read from env file")
    check(FAKE_KEY not in json.dumps(s.describe()) and FAKE_KEY not in repr(s), "describe()/repr() hide the key")
    envf.write_text("GROQ_API_KEY=your-groq-api-key-here\n", encoding="utf-8")
    check(not load_settings(envf).groq_key_configured, "placeholder key counts as not configured")


def test_repo_hygiene() -> None:
    print("Repo hygiene")
    root = Path(__file__).resolve().parents[2]
    ignore = (root / ".gitignore").read_text(encoding="utf-8")
    check("\n.env\n" in "\n" + ignore, ".env files are git-ignored")
    ex = (root / "backend" / ".env.example").read_text(encoding="utf-8")
    key_line = [ln for ln in ex.splitlines() if ln.startswith("GROQ_API_KEY=")][0]
    check(key_line == "GROQ_API_KEY=your-groq-api-key-here", ".env.example holds only a placeholder key")
    fe = root / "frontend" / "src"
    hits = [p for p in fe.rglob("*.ts*") if "GROQ" in p.read_text(encoding="utf-8")]
    check(not hits, "frontend source never references the Groq key")


def test_english_gate() -> None:
    print("English-only gate (speech recognition)")
    check(Transcript("What does UBOSS cost?", -0.2, 0.9, 0.0).unusable_reason() is None, "confident English passes")
    check(Transcript("Can you tell me the price of the UXO plan?", -0.8, 0.9, 0.0).unusable_reason() is None,
          "accented English at -0.8 still passes (loose local gate; the LLM decides)")
    check(Transcript("", 0, 0, 0).unusable_reason() == "empty", "empty transcript is ignored, not answered")
    check(Transcript("नमस्ते", -0.3, 0.9, 0.0).unusable_reason() == "non_latin_script", "Devanagari is rejected")
    check(Transcript("mm hmm uh", -1.4, 1.0, 0.2).unusable_reason() == "low_confidence", "very low confidence is rejected")
    check(Transcript("the the the the the the", -0.4, 3.1, 0.0).unusable_reason() == "repetitive", "repetitive hallucination is rejected")
    check(fix_terms("Is you Avatar Live built by the UXO team? UBOS too.") == "Is UAvatar-Live built by the UCXO team? UBOSS too.",
          "known mis-hearings of product names are restored")
    check(fix_terms("by Nancy") == "Bye Nancy" and fix_terms("By.") == "Bye."
          and fix_terms("I went by the shop") == "I went by the shop",
          "a lone 'by' is the farewell; 'by' inside a sentence is kept")
    import inspect
    from uav_backend import speech as _sp
    src = inspect.getsource(_sp.WhisperSTT._decode)
    check(_sp.STT_BEAM == 5 and "STT_PROMPT_MIN_S" in src,
          "STT: beam 5, product-term prompt only on utterances longer than STT_PROMPT_MIN_S")


def test_second_pass():
    """An unsure base.en line is heard again by the larger model; a confident one is not."""
    print("Second opinion (larger Whisper model)")
    import threading
    import types
    from uav_backend import speech as _sp

    class FakeModel:
        def __init__(self, text, lp):
            self.text, self.lp, self.calls = text, lp, []

        def transcribe(self, audio, **kw):
            self.calls.append(kw)
            seg = types.SimpleNamespace(text=self.text, avg_logprob=self.lp, tokens=[1, 2, 3],
                                        compression_ratio=1.2, no_speech_prob=0.05)
            return iter([seg]), None

    def stt(first, second):
        s = object.__new__(_sp.WhisperSTT)
        s.model, s.escalate, s.lock = first, second, threading.Lock()
        return s

    import numpy as np
    pcm = (np.zeros(16000, dtype="<i2")).tobytes()
    base, small = FakeModel(" What does UApprove do?", -0.2), FakeModel(" What does UApprove do?", -0.1)
    tr = stt(base, small).transcribe(pcm, 16000)
    check(len(small.calls) == 0 and tr.second_pass == "" and base.calls[0].get("temperature") == 0.0,
          "confident line: one greedy pass, larger model not asked")
    base, small = FakeModel(" What does a UB do?", -1.2), FakeModel(" What does UApprove do?", -0.3)
    tr = stt(base, small).transcribe(pcm, 16000)
    check(tr.text == "What does UApprove do?" and tr.second_pass == "used" and small.calls[0].get("temperature") == 0.0,
          "unsure line: the larger model's more confident text is used")
    base, small = FakeModel(" What does a UB do?", -1.2), FakeModel(" UAvatar AI, UAvatar AI, UAvatar", -0.2)
    tr = stt(base, small).transcribe(pcm, 16000)
    check(tr.text == "What does a UB do?" and tr.second_pass == "kept_first",
          "a second answer that only repeats the prompt is ignored")
    base = FakeModel(" Hello.", -1.2)
    tr = stt(base, None).transcribe(pcm, 16000)
    check(tr.second_pass == "" and "temperature" not in base.calls[0],
          "no second model (local PC): unchanged single pass with Whisper's temperature fallback")
    ear, base = stt(base, None), FakeModel(" Hello.", -1.2)
    ear.model, ear.one_try = base, True
    ear.transcribe(pcm, 16000)
    check(base.calls[0]["temperature"] == 0.0, "Jarvis and Nancy: one pass and no temperature fallback; they ask again when they are unsure")


class _FakeWS:
    def __init__(self):
        self.sent = []

    def send_text(self, s):
        self.sent.append(json.loads(s))

    def send_bytes(self, b):
        self.sent.append({"type": "_audio"})


class _FakeTTS:
    sample_rate = 24000

    def synthesize(self, text):
        import numpy as np

        return np.zeros(2400, dtype="float32")


class _FakeSTT:
    def __init__(self, tr):
        self.tr = tr

    def transcribe(self, pcm, sr):
        return self.tr


def _turn_with(llm_reply: str | None, tr: Transcript):
    import numpy as np

    from uav_backend.conversation import Conversation, Turn
    from uav_backend.llm import FixtureLLM

    ws = _FakeWS()
    llm = FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply=llm_reply)
    conv = Conversation(ws, _FakeSTT(tr), _FakeTTS(), llm, load_settings())
    turn = Turn(1)
    turn.voiced_ms, turn.m["utter_s"] = 1000, 1.5  # real speech, as the VAD reports it
    conv.turn = turn
    conv.run_turn(turn, np.ones(16000, dtype="float32") * 0.01)
    caps = [(m["speaker"], m["text"]) for m in ws.sent if m["type"] == "caption" and m.get("final")]
    return conv, turn, caps


def test_fallbacks() -> None:
    from uav_backend.conversation import FALLBACK_REPLY, NOT_ENGLISH, SYSTEM_PROMPT, UNCLEAR_CAPTION

    print("Ask-to-repeat fallback and English-only instructions")
    for term in ("UAvatar-Live", "Nancy", "UBOSS", "UCXO"):
        check(term in SYSTEM_PROMPT, f"prompt preserves the term {term}")
    check("only in natural English" in SYSTEM_PROMPT and "can only speak English" in SYSTEM_PROMPT,
          "prompt: English only, even when asked to switch")
    check("Indian-English" in SYSTEM_PROMPT, "prompt: accented / Indian-English input is treated as English")
    conv, turn, caps = _turn_with(NOT_ENGLISH, Transcript("mujhe price batao", -0.8, 0.9, 0.0))
    check(turn.fallback == "llm_not_english", "LLM marker triggers the fallback")
    check(("user", UNCLEAR_CAPTION) in caps and ("user", "mujhe price batao") not in caps,
          "caller caption says 'not understood' instead of a guessed transcript")
    check(("avatar", FALLBACK_REPLY) in caps and not any(NOT_ENGLISH in c for _, c in caps), "Nancy asks to repeat in English; marker never shown")
    check(conv.history == [], "fallback turn is kept out of the conversation history")
    conv, turn, caps = _turn_with("ignored", Transcript("नमस्ते", -0.3, 0.9, 0.0))
    check(turn.fallback == "stt_non_latin_script" and ("avatar", FALLBACK_REPLY) in caps and turn.llm.model == "",
          "non-English script: fallback without calling the LLM")
    conv, turn, caps = _turn_with("[Note] Sure, UBOSS helps clinics.", Transcript("What is UBOSS?", -0.1, 0.9, 0.0))
    check(turn.fallback is None and ("avatar", "[Note] Sure, UBOSS helps clinics.") in caps and ("user", "What is UBOSS?") in caps,
          "a normal reply that merely starts with '[' is spoken unchanged")
    check(len(conv.history) == 2, "normal turn is remembered")



def test_turn_reliability() -> None:
    """Owner's staging call 2026-12-12: words were lost when the caller paused, then kept talking."""
    import threading
    import time as _t

    import numpy as np

    from uav_backend.conversation import Conversation, Turn
    from uav_backend.llm import FixtureLLM

    print("Turn reliability (pause-then-continue, noise fragments)")

    class SlowSTT:
        def __init__(self):
            self.lengths, self.gate = [], threading.Event()

        def transcribe(self, pcm, sr):
            self.lengths.append(len(pcm) // 2)
            if len(self.lengths) == 1:
                self.gate.wait(2)  # first call is still running when the caller continues
            return Transcript("What is seven plus five?", -0.2, 1.0, 0.01)

    ws, stt = _FakeWS(), SlowSTT()
    conv = Conversation(ws, stt, _FakeTTS(), FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="Twelve."),
                        load_settings())
    a, b = np.full(16000, 0.01, "float32"), np.full(8000, 0.01, "float32")
    conv.start_turn(a, _t.perf_counter(), 900)
    _t.sleep(0.05)
    conv.on_speech_start(conv.samples_in)  # caller continues while STT of the first part runs
    stt.gate.set()
    conv.start_turn(b, _t.perf_counter(), 400)
    for _ in range(100):
        if any(m.get("type") == "caption" and m.get("speaker") == "avatar" and m.get("final") for m in ws.sent):
            break
        _t.sleep(0.02)
    outcomes = [m.get("outcome") for m in ws.sent if m.get("type") == "metrics"]
    check(outcomes == ["merged_into_next"] and conv.turn is not None and conv.turn.chunks_sent > 0,
          f"first part merged into the next turn, which is answered ({outcomes})")
    check(stt.lengths[-1] == 16000 + 3200 + 8000, "second STT call hears both parts of the question")
    replies = [m["text"] for m in ws.sent if m.get("type") == "caption" and m.get("speaker") == "avatar" and m.get("final")]
    check(replies == ["Twelve."], "exactly one reply, no stale reply from the cancelled part")

    def run(tr, voiced_ms, utter_s):
        ws = _FakeWS()
        conv = Conversation(ws, _FakeSTT(tr), _FakeTTS(), FixtureLLM(first_token_delay_s=0, token_delay_s=0,
                                                                      reply="You're welcome."), load_settings())
        turn = Turn(1)
        turn.voiced_ms, turn.m["utter_s"] = voiced_ms, utter_s
        conv.turn = turn
        conv.run_turn(turn, np.full(int(utter_s * 16000), 0.01, "float32"))
        caps = [(m["speaker"], m["text"]) for m in ws.sent if m["type"] == "caption" and m.get("final")]
        out = [m.get("outcome") for m in ws.sent if m["type"] == "metrics"]
        return caps, out, conv

    caps, out, conv = run(Transcript("Hmm.", -1.3, 1.0, 0.7), 250, 0.6)
    check(caps == [] and out == ["ignored_low_confidence"] and conv.state == "listening",
          "short unclear fragment (noise, 'uh'): no 'please repeat', back to listening")
    from uav_backend.conversation import FALLBACK_REPLY, UNCLEAR_CAPTION
    caps, out, _ = run(Transcript("blorp snee waffa", -1.3, 1.0, 0.2), 1500, 2.0)
    check(("user", UNCLEAR_CAPTION) in caps and ("avatar", FALLBACK_REPLY) in caps,
          "long unclear speech still gets 'please repeat in English'")
    caps, out, _ = run(Transcript("Thank you.", -0.3, 1.0, 0.05), 600, 0.9)
    check(("user", "Thank you.") in caps and ("avatar", "You're welcome.") in caps,
          "'Thank you' is a normal phrase, never blacklisted")


def test_level_gate() -> None:
    """Noise, far voices and Nancy's echo: the VAD level gate and the echo check (no audio model needed)."""
    import math
    import types

    from uav_backend.conversation import Conversation
    from uav_backend.vad import StreamingVAD

    off = StreamingVAD(level_gate=False)
    check(off.gates() == (-math.inf, -math.inf), "level gate off: VAD behaves as before")
    v = StreamingVAD(level_gate=True)
    check(v.gates() == (-math.inf, -math.inf), "level gate: no limits before the room is measured")
    v.noise.extend([-60.0] * 20)
    check(v.gates() == (-56.0, -50.0), "level gate: speech must stand 10 dB above the noise floor")
    v.set_strict(True)
    check(v.gates()[1] == -46.0, "level gate: 14 dB while Nancy thinks or talks")
    v.set_strict(False)
    v.learn_speaker(-20.0)
    check(v.gates() == (-32.0, -35.0), "level gate: a start must come within 15 dB of the caller's own level")
    v.set_strict(True)
    check(v.gates()[1] == -30.0, "level gate: barge-in within 10 dB of the caller")
    v.learn_speaker(-40.0)
    check(abs(v.speaker_db + 24.0) < 1e-9, "level gate: a quieter clean line moves the caller level slowly")
    v.learn_speaker(-10.0)
    check(abs(v.speaker_db + 17.0) < 1e-9, "level gate: a louder (nearer) line moves it fast")
    v.learn_speaker(None)
    v.learn_speaker(-90.0)
    check(abs(v.speaker_db + 17.0) < 1e-9, "level gate: no level or digital silence is not learned")
    me = types.SimpleNamespace(nancy_text="UApprove helps your team manage approvals, based on who needs to sign off.")
    check(Conversation.is_echo(me, "helps your team manage approvals"), "echo: Nancy's own words are ignored")
    check(not Conversation.is_echo(me, "What does UApprove cost?"), "echo: a real question is not echo")
    check(not Conversation.is_echo(me, "who needs it"), "echo: a short overlap is not echo")
    check(not Conversation.is_echo(types.SimpleNamespace(nancy_text=""), "helps your team"), "echo: nothing said yet")


if __name__ == "__main__":
    import tempfile

    test_sse()
    test_groq_offline()
    test_chunker()
    test_english_gate()
    test_second_pass()
    test_fallbacks()
    test_turn_reliability()
    test_level_gate()
    with tempfile.TemporaryDirectory() as d:
        test_config(Path(d))
    test_repo_hygiene()
    print(f"\n{passed} unit checks passed")
