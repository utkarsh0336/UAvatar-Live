"""Sales Nancy offline checks (no network, no models, no Groq): `python -m tests.test_sales` from backend/.

Every reply here is a labelled FIXTURE (hand-written or scripted). These checks cover prompt construction,
isolation and the meeting state on the real Conversation path; they are NOT evidence of live call quality.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time

from uav_backend import sales
from uav_backend.conversation import NOT_ENGLISH, SYSTEM_PROMPT, VIDEO_MODE_RULE
from uav_backend.llm import FixtureLLM

from .sales_eval import (AFTER, FIXTURE_REPLIES, CaptureLLM, _fixture_llm, load_cases, load_dialogues, make_conv,
                         prime, run_case, sanitize, say, screen_reply)

passed = 0
# sha256 of SYSTEM_PROMPT before this change (recorded 2026-12-14): flag off must send exactly this text.
DEFAULT_PROMPT_SHA = "804ff79d3155678e6838f4593a0ca2f6083e38c4331b85d38c2994d41cdd9992"


def check(cond: bool, label: str) -> None:
    global passed
    if not cond:
        raise AssertionError(label)
    passed += 1
    print(f"  ok  {label}")


def fx(reply: str):
    return FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply=reply)


def system_of(calls) -> str:
    return calls[-1][0]["content"]


def test_flag_and_isolation() -> None:
    print("Flag default, persona isolation, unchanged default prompt")
    from pathlib import Path

    from uav_backend.config import load_settings
    check(load_settings(Path("__none__")).sales_nancy is False, "SALES_NANCY defaults to off")
    check(hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == DEFAULT_PROMPT_SHA,
          "default system prompt is byte-identical to the pre-change prompt")
    cap = CaptureLLM(fx("Hello."))
    conv, stt = make_conv(cap, sales=False)
    say(conv, stt, "What is UCXO?")
    check(system_of(cap.calls) == SYSTEM_PROMPT, "flag off: the model receives the default prompt only")
    check(conv.meeting.log == [], "flag off: no meeting state is tracked")
    cap = CaptureLLM(fx("Hello."))
    conv, stt = make_conv(cap, sales=True)
    conv.on_message({"type": "hello", "mode": "voice", "persona": "teacher"})
    say(conv, stt, "Can we book a sales meeting?")
    check(system_of(cap.calls) == SYSTEM_PROMPT and conv.meeting.log == [],
          "flag on + teacher persona: default prompt, no sales text, no meeting state")
    check(sales.sales_context(enabled=True, persona="teacher") == "" and sales.sales_context(persona="sales") == "",
          "sales_context is empty unless enabled AND persona is sales")
    for p in ("assistant", "", None, 3):
        conv, _ = make_conv(fx("x"), sales=True)
        conv.on_message({"type": "hello", "persona": p})
        if conv.persona != "sales":
            raise AssertionError(p)
    check(True, "unknown persona values are ignored (Nancy stays the sales presenter)")
    try:
        sales.sales_context(enabled=True, persona="sales", stage="booked")
        check(False, "unknown stage rejected")
    except ValueError:
        check(True, "unknown meeting stage raises")
    notes = {sales.sales_context(enabled=True, persona="sales", stage=s) for s in sales.STAGES}
    check(len(notes) == len(sales.STAGES), "each of the 7 stages yields a distinct context")


def test_prompt_contents() -> None:
    print("Sales prompt: host rules kept, nothing private or evaluative inside")
    cap = CaptureLLM(fx("Hi."))
    conv, stt = make_conv(cap)
    say(conv, stt, "Hello there.")
    sysmsg = system_of(cap.calls)
    from uav_backend.conversation import EMOTION_RULES, LANGUAGE_RULES
    check(LANGUAGE_RULES in sysmsg and NOT_ENGLISH in sysmsg, "English-only rules and the not-English marker kept")
    check(EMOTION_RULES in sysmsg, "emotion tag rules kept")
    check(all(t in sysmsg for t in ("UAvatar-Live", "UBOSS", "UCXO")), "all three products named")
    check(sysmsg.count("You are Nancy") == 1, "one persona only (no second persona or greeting prepended)")
    check(sysmsg.rstrip().endswith(sales.STAGE_NOTES["open"]), "stage note is the last line (stable cacheable prefix)")
    texts = [c["criterion"] for c in load_cases()] + [c["visitor"] for c in load_cases()]
    texts += [t["nancy"] for d in load_dialogues() for t in d["turns"]]
    check(not any(t in sysmsg for t in texts), "no evaluation criterion, case text or practice dialogue in the prompt")
    low = sysmsg.lower()
    banned = ("http", "www.", "youtube", ".wav", ".docx", "@", "rubric", "evaluation", "criterion", "uk00", "us00",
              "transcript", "offer_cut", "classify")
    check(not any(b in low for b in banned), "no links, sources, file names, rubric words or implementation details")
    check(not re.search(r"[$€£₹]\s*\d|\d+\s*(?:dollars|euros|rupees)", sysmsg), "no price figures in the facts")
    check(len(cap.calls) == 1 and len(cap.calls[0]) == 2, "one LLM request per turn: system + visitor message")
    first_avatar = [m for m in conv.ws.sent if m.get("type") == "caption" and m.get("speaker") == "avatar"]
    check(all(m.get("turn_id") == 1 for m in first_avatar), "Nancy speaks only in reply to a visitor turn (no auto greeting)")
    conv.video_mode = True
    v = conv.system_prompt("hi")
    check(VIDEO_MODE_RULE in v and sales.PERSONA in v, "video replies mode: same sales persona plus the video rule")
    print(f"      (sales system prompt: {len(sysmsg)} chars vs default {len(SYSTEM_PROMPT)} chars)")


def test_24_cases() -> None:
    print("24 kit scenarios through the real call path (FIXTURE replies, no model)")
    cases = load_cases()
    check(len(cases) == 24 and {c["topic"] for c in cases} == {"UAvatar-Live", "UBOSS", "UCXO"}, "24 cases, 3 topics")
    for c in cases:
        r = run_case(c, _fixture_llm(c["id"]))
        check(r["prior_stage"] == c["stage"], f"{c['id']} synthetic prior context reaches stage {c['stage']}")
        msgs = r["calls"][-1]
        check(len(r["calls"]) == 1 and msgs[-1] == {"role": "user", "content": c["visitor"]},
              f"{c['id']} one request; the visitor line is the last message, verbatim")
        blob = json.dumps(msgs)
        check(c["criterion"] not in blob and c["id"] not in blob and c["action"] not in ("", None),
              f"{c['id']} no rubric, id or expected action in the request")
        want = AFTER.get(c["action"], c["stage"])
        prompt_stage = "open" if c["action"] == "offer" else want
        check(sales.STAGE_NOTES[prompt_stage] in msgs[0]["content"],
              f"{c['id']} reply is prepared for stage '{prompt_stage}'")
        check(r["stage"] == want, f"{c['id']} stage after the heard reply: {r['stage']} (expected {want})")
        f = screen_reply(r["reply"], c["max_questions"])
        check(not f, f"{c['id']} fixture reply passes the kit screen {f or ''}")


def test_screen_negative() -> None:
    print("Reply screen catches the release blockers (negative fixtures)")
    check("review price" in screen_reply("It's $25 for everything.", 1), "invented price flagged")
    check("possible false action" in screen_reply("I've booked Friday at three for you.", 0), "fake booking flagged")
    check("possible false action" in screen_reply("Your meeting is confirmed.", 0), "fake confirmation flagged")
    check(screen_reply("नमस्ते", 1), "non-English script flagged")
    check("question count" in screen_reply("Which one? Why?", 1), "two questions flagged")
    check(sanitize("[[EMO:happy]] Call 98765 43210 or a@b.co https://x.y") == "Call [removed] or [removed] [removed]",
          "sanitizer strips tags, phone numbers, e-mail and links")


def test_english_and_pricing() -> None:
    print("English-only and pricing with the flag on")
    cap = CaptureLLM(fx(NOT_ENGLISH))
    conv, stt = make_conv(cap)
    t = say(conv, stt, "mujhe price batao")
    check(t.fallback == "llm_not_english" and conv.history == [] and conv.meeting.log == [],
          "not-English marker still triggers the fallback; nothing remembered or tracked")
    cap = CaptureLLM(fx("[[EMO:neutral]] I don't have a verified price, so the sales team would need to confirm it."))
    conv, stt = make_conv(cap)
    t = say(conv, stt, "How much does UCXO cost?")
    check("no verified prices" in system_of(cap.calls) and conv.meeting.stage == "open",
          "direct price question: facts say prices are unverified; a price question is not consent")
    check(t.emotion == "neutral" and "[[" not in t.reply_full, "emotion tag parsed and stripped as before")


def test_signals() -> None:
    print("Visitor signals: corrections, negation, false yes, refusal, re-open")
    C = sales.classify
    check(C("Yes, let's meet. Actually no, not now.", "offered", True) == "defer", "correction in the same utterance wins")
    check(C("No wait, yes, let's do it.", "offered", True) == "accept", "reverse correction: acceptance")
    check(C("I don't want to meet anyone.", "open", False) == "decline", "negated meeting request is a refusal")
    check(C("I don't really want a sales call.", "open", False) == "decline", "negation a few words before")
    check(C("Yes.", "open", False) is None, "'yes' with no invitation is not consent")
    check(C("Yes.", "offered", False) is None, "'yes' after an unrelated later reply is not consent")
    check(C("Sure, send me something.", "open", False) is None and C("Email me a quote.", "offered", False) is None,
          "request for information or a quote is not agreement to meet")
    check(C("We need a quote for both products.", "open", False) is None, "quote request is not a meeting request")
    check(C("Wait, stop explaining the face. My question was about the voice.", "open", False) is None,
          "'stop explaining' is not 'stop the call'")
    check(C("Okay. Stop there.", "open", False) == "close" and C("Bye!", "offered", True) == "close", "stop / bye close")
    check(C("Maybe.", "offered", True) == "defer" and C("Hmm, maybe later.", "offered", False) == "defer",
          "maybe / later defer")
    check(C("Can I speak to a real person?", "declined", False) == "request", "explicit request reopens a decline")
    check(sales.next_stage("closed", "request") == "requested", "explicit request reopens after a close")
    check(sales.next_stage("declined", "accept") == "declined", "a later 'yes' cannot turn a refusal into consent")
    check(sales.contains_offer("Would you like to meet our sales team about a pilot?"), "invitation detected")
    check(not sales.contains_offer("A meeting with our sales team could cover that. I can't book it here."),
          "statement about a meeting is not an invitation")
    check(not sales.contains_offer("Which record matters most?"), "an ordinary question is not an invitation")


def test_dialogues() -> None:
    print("Practice dialogues replayed through the tracker (state only; never sent to the model)")
    exp = {"offer": "offered", "accepted": "accepted", "declined": "declined", "deferred": "deferred",
           "requested": "requested"}
    for d in load_dialogues():
        t = sales.MeetingTracker()
        t.new_epoch()
        offers = 0
        for i, turn in enumerate(d["turns"], 1):
            t.commit_user((t.epoch, i), turn["visitor"])
            before = t.stage
            t.commit_heard((t.epoch, i), turn["nancy"])
            offers += before != "offered" and t.stage == "offered"
            want = exp.get(turn["move"])
            if want and t.stage != want:
                raise AssertionError(f"{d['id']} turn {i}: {t.stage} != {want}")
        check(offers <= 1, f"{d['id']} ({d['topic']}): stages follow the labelled moves; at most one invitation")


def test_barge_in_and_staleness() -> None:
    print("Barge-in during the invitation, cancelled drafts, stale and repeated events")
    offer = "[[EMO:happy]] That could fit. Would you like to meet our sales team about your kiosk?"
    cap = CaptureLLM(fx(offer))
    conv, stt = make_conv(cap)
    t = say(conv, stt, "We want to evaluate a presenter at our kiosk.", heard=False)
    conv.on_playback({"type": "playback", "event": "started", "turn_id": t.turn_id})
    t.m["playback_started"] -= 5  # heard for 5 s, then the visitor talks over the invitation
    conv.on_speech_start(conv.samples_in)
    check(conv.meeting.stage == "open" and conv.meeting.offer_cut, "invitation cut off: not 'offered', repeat blocked")
    cap.inner = fx("Sure.")
    say(conv, stt, "Yes.")
    check(conv.meeting.stage == "open", "a 'yes' after a cut-off invitation is not consent")
    check(sales.OFFER_CUT_NOTE.strip() in system_of(cap.calls), "next prompt says: do not invite again on your own")
    # invitation sent but the call's turn is cancelled before any playback (speculative / merged): no trace
    cap = CaptureLLM(fx(offer))
    conv, stt = make_conv(cap)
    say(conv, stt, "We want to evaluate a presenter.", heard=False)
    conv.on_speech_start(conv.samples_in)  # within 1.5 s: merged into the next turn
    check(conv.meeting.stage == "open" and not conv.meeting.offer_cut
          and not any(k in ("heard", "cut") for _, _, k, _, _ in conv.meeting.log),
          "invitation never played (merged turn): not offered, not even counted as cut")
    m = sales.MeetingTracker()
    e = m.new_epoch()
    check(m.commit_heard((e, 3), "Would you like to meet our sales team?") and m.stage == "offered", "heard offer")
    check(m.commit_user((e, 4), "Yes") and m.stage == "accepted", "valid 'yes' to the heard invitation accepted")
    check(not m.commit_user((e, 4), "No meeting."), "repeated event id rejected")
    check(not m.commit_user((e, 2), "No meeting."), "older event id rejected")
    check(not m.commit_user((e - 1, 9), "No meeting."), "event from an earlier connection rejected")
    check(m.stage == "accepted", "state reflects only the valid events")


def test_repeated_turns_and_refusal() -> None:
    print("Refusal holds across turns; no second invitation on Nancy's own")
    cap = CaptureLLM(fx("Would you like to meet our sales team about approvals?"))
    conv, stt = make_conv(cap)
    say(conv, stt, "Approvals keep getting lost. We'd like to explore a pilot.")
    check(conv.meeting.stage == "offered", "first heard invitation -> offered")
    cap.inner = fx("Understood.")
    say(conv, stt, "No thanks.")
    check(conv.meeting.stage == "declined", "'no thanks' right after the invitation -> declined")
    cap.inner = fx("Would you like to meet our sales team after all?")  # a model slip: invites again
    say(conv, stt, "What does UCXO do?")
    check(conv.meeting.stage == "declined" and sales.STAGE_NOTES["declined"] in system_of(cap.calls),
          "declined is kept; every later prompt carries the refusal; a slipped re-invite never counts")
    for _ in range(3):
        say(conv, stt, "Tell me more.")
    check(conv.meeting.stage == "declined" and len(conv.history) <= 16, "repeated turns: stage stable, history bounded")
    cap.inner = fx("Got it. A meeting with our sales team could focus on approvals. I can't book it from this call.")
    say(conv, stt, "Actually I changed my mind. I do want a sales meeting about approvals.")
    check(conv.meeting.stage == "requested", "explicit new request reopens the declined invitation")


def test_two_callers_and_reconnect() -> None:
    print("Two simultaneous callers; disconnect and reconnect")
    store = sales.SalesSessionStore()
    a, sa = make_conv(fx("Would you like to meet our sales team about your booth?"), store=store, owner="visitor-a")
    b, sb = make_conv(fx("UCXO links approvals to records."), store=store, owner="visitor-b")
    cid_a, cid_b = sales.new_call_id(), sales.new_call_id()
    a.on_message({"type": "hello", "mode": "voice", "call_id": cid_a})
    b.on_message({"type": "hello", "mode": "voice", "call_id": cid_b})
    ts = [threading.Thread(target=say, args=(a, sa, "We'd like to evaluate a presenter for our booth.")),
          threading.Thread(target=say, args=(b, sb, "No sales call, please. What is UCXO?"))]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    check(a.meeting.stage == "offered" and b.meeting.stage == "declined" and a.meeting is not b.meeting,
          "parallel calls keep separate meeting states")
    check(not any("booth" in m["content"] for m in b.history) and not any("UCXO" in m["content"] for m in a.history),
          "no conversation text crosses between callers")

    def disconnect(conv):  # what run() does when the socket closes
        conv.ws.recv = lambda: (_ for _ in ()).throw(OSError("gone"))
        conv.run()

    disconnect(a)
    check(len(store) == 1, "disconnect saves only the call that sent a call id (in memory)")
    a2, sa2 = make_conv(fx("Of course."), store=store, owner="visitor-a")
    a2.on_message({"type": "hello", "mode": "voice", "call_id": cid_a})
    check(a2.meeting.stage == "offered" and len(a2.history) == 2, "same call reconnects: stage and memory kept")
    check(sales.RESUMED_NOTE.strip() in a2.system_prompt("hello"), "first reply after reconnect: no second greeting")
    check(not a.meeting.commit_user((a.meeting_epoch, 99), "No meeting."), "old connection's late events rejected")
    say(a2, sa2, "Yes, that sounds useful.")
    check(a2.meeting.stage == "accepted", "a 'yes' to the invitation heard before the reconnect counts")
    other, _ = make_conv(fx("Hi."), store=store, owner="visitor-b")
    other.on_message({"type": "hello", "mode": "voice", "call_id": cid_a})
    check(other.meeting.stage == "open" and other.history == [], "another visitor with the same call id starts clean")
    fresh, _ = make_conv(fx("Hi."), store=store, owner="visitor-a")
    fresh.on_message({"type": "hello", "mode": "voice", "call_id": sales.new_call_id()})
    check(fresh.meeting.stage == "open" and fresh.history == [], "a different call starts clean")
    bad, _ = make_conv(fx("Hi."), store=store, owner="visitor-a")
    bad.on_message({"type": "hello", "call_id": "short"})
    check(bad.call_id is None and bad.meeting.stage == "open", "malformed call id ignored")
    exp = sales.SalesSessionStore(ttl_s=0.01)
    exp.save("v", cid_a, sales.MeetingTracker(stage="declined"), [])
    time.sleep(0.03)
    check(exp.resume("v", cid_a) is None, "saved call state expires (TTL)")


def test_overhead() -> None:
    print("Added per-turn CPU work (local measurement, not an end-to-end latency figure)")
    conv, _ = make_conv(fx("x"))
    lines = [c["visitor"] for c in load_cases()]
    n, t0 = 0, time.perf_counter()
    for _ in range(50):
        for ln in lines:
            conv.system_prompt(ln)
            n += 1
    us = (time.perf_counter() - t0) / n * 1e6
    print(f"      prompt build + classification: {us:.0f} us per turn (n={n})")
    check(us < 2000, "under 2 ms per turn on this PC")


if __name__ == "__main__":
    test_flag_and_isolation()
    test_prompt_contents()
    test_24_cases()
    test_screen_negative()
    test_english_and_pricing()
    test_signals()
    test_dialogues()
    test_barge_in_and_staleness()
    test_repeated_turns_and_refusal()
    test_two_callers_and_reconnect()
    test_overhead()
    print(f"\n{passed} sales checks passed (offline fixtures only; no model, no live call)")
