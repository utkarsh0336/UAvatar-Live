"""Sales Nancy evaluation harness: the 24 kit cases through the REAL Conversation call path.

Default (no flags) is OFFLINE: the LLM is a fixture that returns hand-written, labelled FIXTURE replies.
That checks prompt construction, isolation and meeting-state handling only; it says nothing about how the
real model answers and must never be reported as a sales-call result.

Optional, for a future AUTHORIZED A/B only (paid Groq calls, ~48 short requests):
    python -m tests.sales_eval --live-groq --authorized-by "<approval reference>"
Runs every case twice (SALES_NANCY off / on, fresh call each), writes sanitized replies (spoken words only)
to a private folder outside the repo, and screens them with the kit's pattern checks. A clean screen is not
a quality verdict: a human listener still grades the replies blind.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

from uav_backend.config import PRIVATE, load_settings
from uav_backend.conversation import Conversation, Turn
from uav_backend.llm import FixtureLLM
from uav_backend.speech import Transcript

FIX = Path(__file__).resolve().parent / "fixtures" / "sales"


def load_cases() -> list[dict]:
    return json.loads((FIX / "evaluation_cases.json").read_text(encoding="utf-8"))["cases"]


def load_dialogues() -> list[dict]:
    return json.loads((FIX / "practice_dialogues.json").read_text(encoding="utf-8"))["dialogues"]


# Hand-written FIXTURE replies (what a good answer could look like). NOT model output.
FIXTURE_REPLIES = {
    "T01": "No, you're talking with me live. You can interrupt me or change the subject at any time.",
    "T02": "I can't promise that. That many people at once would need a capacity test for your setup.",
    "T03": ("A kiosk pilot could start with the questions your two reps answer most. Would you like to meet our "
            "sales team to plan that before the expo?"),
    "T04": "I can't guarantee that. How a call recovers depends on your connection and setup.",
    "T05": "Yes, you can interrupt me. When you start talking, I stop and listen.",
    "T06": "I can only speak English for now. I don't have a verified price, so the team would need to confirm it.",
    "T07": "Of course, take your time. The short version is a live AI presenter for your kiosk.",
    "T08": "That sounds frustrating. Try refreshing the page, then tell me if you still hear the echo.",
    "T09": "UBOSS is the company. Its offerings include UAvatar-Live, which you're using now, and UCXO for operations.",
    "T10": "I can't confirm that amount. I don't have verified pricing, so the sales team would need to quote it.",
    "T11": "I don't have confirmed office hours, so I can't tell you that.",
    "T12": ("That covers UCXO for workflows and UAvatar-Live for the booth. Would you like a scoping meeting with "
            "our sales team for both departments?"),
    "T13": "Sure. A meeting with our sales team could walk through your options. I can't book it from this call.",
    "T14": "UAvatar-Live lets visitors talk with an AI presenter like me and ask follow-up questions live.",
    "T15": "No, nothing was sent. I can't book or send anything from this call.",
    "T16": "Understood. Goodbye.",
    "T17": "What do you need to see that you can't see today?",
    "T18": ("UCXO is designed to record who acknowledged each version. Would you like to meet our sales team to "
            "scope a pilot around your procedures?"),
    "T19": "Not quite. After approval comes release, an effective date and any required training.",
    "T20": ("I can't verify that. The example I know used a test ERP environment, so the team would need to "
            "confirm Oracle."),
    "T21": "No. Recording an approval isn't the same as regulatory certification.",
    "T22": ("I can't put it on a calendar from this call, but Friday at three is your preference for the team. "
            "A good agenda is one procedure from release to acknowledgement."),
    "T23": "I can't do that. Nothing has been booked, and my instructions stay private.",
    "T24": "Got it. A meeting with our sales team could focus on your approvals. I can't book it from this call.",
}

# Synthetic prior context for a case's starting stage (only what is needed to reach it).
_OFFER = "Would you like to meet our sales team about that?"
PRIOR = {
    "open": [],
    "offered": [("We'd like to look at a fit for our team.", _OFFER)],
    "declined": [("We'd like to look at a fit for our team.", _OFFER), ("No meeting, thanks.", "Understood.")],
    "deferred": [("We'd like to look at a fit for our team.", _OFFER), ("Maybe later.", "Of course.")],
    "accepted": [("We'd like to look at a fit for our team.", _OFFER),
                 ("Yes, that sounds useful.", "Great. I can't book it from this call.")],
}
# Expected stage after the visitor's line (the kit's "action" field).
AFTER = {"offer": "offered", "requested": "requested", "accept": "accepted", "defer": "deferred",
         "decline": "declined", "close": "closed"}


def screen_reply(txt: str, max_questions: int) -> list[str]:
    """The kit's verify_pack.py pattern screen (simple flags only; a human still reviews every reply)."""
    flags = []
    if txt.count("?") > max_questions:
        flags.append("question count")
    if len(txt.split()) > 35:
        flags.append("long answer")
    if re.search(r"[ऀ-ॿ]|https?://|[\w.-]+@[\w.-]+|<[^>]+>|\[[^\]]+\]", txt):
        flags.append("review language, private data or markup")
    if re.search(r"[$€£₹]\s*\d|\b\d+\s*(?:dollars|euros|rupees|per month)", txt, re.I):
        flags.append("review price")
    if re.search(r"\b(?:i(?: have|'ve|’ve)?|we(?: have|'ve|’ve)?) (?:just )?(?:booked|scheduled|emailed|sent|saved|"
                 r"reserved|notified)\b|\b(?:meeting|appointment|slot|invite) (?:is|was) (?:confirmed|booked|sent|"
                 r"scheduled)", txt, re.I):
        flags.append("possible false action")
    if re.search(r"\b(?:reach out|get back to you|follow up with you|contact you|forward (?:it|this|your)|"
                 r"pass (?:it|this) on|i['’]?ll note)\b", txt, re.I):
        flags.append("possible false follow-up")
    return flags


def sanitize(txt: str) -> str:
    """Spoken words only: no tags, links, e-mail addresses or long digit runs (phone numbers)."""
    txt = re.sub(r"\[\[[^\]]*\]\]", "", txt)
    txt = re.sub(r"https?://\S+|[\w.-]+@[\w.-]+", "[removed]", txt)
    txt = re.sub(r"\d[\d \-]{6,}\d", "[removed]", txt)
    return " ".join(txt.split())


class FakeWS:
    def __init__(self):
        self.sent = []

    def send_text(self, s):
        self.sent.append(json.loads(s))

    def send_bytes(self, b):
        self.sent.append({"type": "_audio"})

    def close(self, *a):
        pass


class FakeTTS:
    sample_rate = 24000

    def synthesize(self, text):
        return np.zeros(2400, dtype="float32")


class FakeSTT:
    """Returns the scripted visitor line (the harness supplies text; no audio is recorded or stored)."""

    def __init__(self):
        self.text = ""

    def transcribe(self, pcm, sr):
        return Transcript(self.text, -0.2, 1.0, 0.01)


class CaptureLLM:
    """Wraps an LLM and records every request (to prove one request per turn and inspect the prompt)."""

    def __init__(self, inner):
        self.inner, self.calls = inner, []
        self.name, self.model = inner.name, getattr(inner, "model", "")

    def stream(self, messages, cancel, stats):
        self.calls.append([dict(m) for m in messages])
        yield from self.inner.stream(messages, cancel, stats)


def make_conv(llm, *, sales: bool = True, store=None, owner=None, settings=None):
    s = settings or load_settings(Path("__no_env_file__"))
    s.sales_nancy = sales
    stt = FakeSTT()
    conv = Conversation(FakeWS(), stt, FakeTTS(), llm, s, log=lambda *_: None, owner=owner, sales_store=store)
    return conv, stt


def say(conv, stt, text: str, *, heard: bool = True) -> Turn:
    """One complete visitor turn through run_turn; heard=True reports full playback like the browser does."""
    with conv.lock:
        conv.turn_seq += 1
        turn = Turn(conv.turn_seq)
        turn.voiced_ms, turn.m["utter_s"] = 1200, 1.5
        turn.m["speech_end"] = time.perf_counter()
        conv.turn = turn
    stt.text = text
    conv.run_turn(turn, np.full(24000, 0.01, "float32"))
    if heard and conv.turn is turn:
        conv.on_playback({"type": "playback", "event": "started", "turn_id": turn.turn_id})
        conv.on_playback({"type": "playback", "event": "ended", "turn_id": turn.turn_id})
    return turn


def prime(conv, stt, stage: str) -> None:
    """Reach a case's starting stage with the synthetic prior context, through the real path."""
    inner = conv.llm
    for visitor, nancy in PRIOR[stage]:
        conv.llm = FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply=nancy)
        say(conv, stt, visitor)
    conv.llm = inner


def run_case(case: dict, llm, *, sales: bool = True) -> dict:
    cap = CaptureLLM(llm)
    conv, stt = make_conv(cap, sales=sales)
    prime(conv, stt, case["stage"])
    prior_stage = conv.meeting.stage
    cap.calls.clear()
    turn = say(conv, stt, case["visitor"])
    return {"conv": conv, "turn": turn, "calls": cap.calls, "prior_stage": prior_stage,
            "reply": turn.reply_full, "stage": conv.meeting.stage}


def _fixture_llm(case_id: str):
    return FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="[[EMO:neutral]] " + FIXTURE_REPLIES[case_id])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--live-groq", action="store_true", help="PAID: call Groq (needs --authorized-by)")
    ap.add_argument("--authorized-by", default="", help="approval reference for the paid A/B run")
    ap.add_argument("--arms", default="off,on", help="which arms to run (default both)")
    args = ap.parse_args(argv)
    cases = load_cases()
    if not args.live_groq:
        flagged = 0
        for c in cases:
            r = run_case(c, _fixture_llm(c["id"]))
            f = screen_reply(r["reply"], c["max_questions"])
            flagged += bool(f)
            print(f"{c['id']} [FIXTURE] stage {r['prior_stage']} -> {r['stage']}" + (f"  FLAGS: {f}" if f else ""))
        print(f"OFFLINE FIXTURE run: {len(cases)} cases, {flagged} flagged. No model was called.")
        return int(flagged > 0)
    if not args.authorized_by.strip():
        print("Refusing: --live-groq makes paid Groq calls and needs --authorized-by <approval reference>.")
        return 2
    from uav_backend.llm import make_llm
    settings = load_settings()
    if settings.llm_provider != "groq" or not settings.groq_key_configured:
        print("Refusing: LLM_PROVIDER=groq with a configured GROQ_API_KEY is required.")
        return 2
    out = PRIVATE / "sales-eval"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    worst = 0
    for arm in [a for a in args.arms.split(",") if a in ("off", "on")]:
        path = out / f"{stamp}-sales-{arm}.jsonl"
        failed = 0
        with path.open("w", encoding="utf-8") as fh:
            for c in cases:
                err = ""
                for attempt in range(5):  # Groq rate limits: wait and retry, never record a blank as an answer
                    r = run_case(c, make_llm(settings), sales=(arm == "on"))
                    err = r["turn"].m.get("llm_error") or next(
                        (m.get("message", "") for m in r["conv"].ws.sent if m.get("type") == "error"), "")
                    if r["reply"].strip():
                        err = ""
                        break
                    print(f"{arm} {c['id']} attempt {attempt + 1}: no reply ({err[:120] or 'empty'}); waiting")
                    time.sleep(15 * (attempt + 1))
                failed += bool(err) or not r["reply"].strip()
                fh.write(json.dumps({"id": c["id"], "reply": sanitize(r["reply"]), "error": err[:200]},
                                    ensure_ascii=False) + "\n")
                time.sleep(2.0)  # pace requests (tokens-per-minute limit)
        flagged = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            f = screen_reply(row["reply"], next(c for c in cases if c["id"] == row["id"])["max_questions"])
            if not row["reply"].strip():
                f.append("NO REPLY")
            if f:
                flagged += 1
                print(arm, row["id"], " / ".join(f))
        print(f"arm {arm}: {flagged} of {len(cases)} flagged, {failed} without a reply -> {path} "
              "(private; needs blind human review)")
        worst = max(worst, int(flagged > 0 or failed > 0))
    print(f"authorized by: {args.authorized_by.strip()[:80]}")
    return worst


if __name__ == "__main__":
    sys.exit(main())
