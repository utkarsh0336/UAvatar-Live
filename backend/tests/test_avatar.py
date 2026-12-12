"""Offline checks for the avatar renderer seam, emotion tags and InfiniteTalk planning maths.

`python -m tests.test_avatar` from backend/. No network, no models, no GPU.
"""
from __future__ import annotations

import numpy as np

from uav_backend import infinitetalk_plan as itp
from uav_backend.avatar import ClipJob, Frame, FrameGate, InfiniteTalkFeeder, emotion_prompt
from uav_backend.emotion import EMOTIONS, EmotionTagParser
from tests.test_units import _FakeSTT, _FakeTTS, _FakeWS, check, load_settings
import tests.test_units as tu


def parse(chunks: list[str]) -> tuple[str | None, str]:
    p, out = EmotionTagParser(), ""
    for c in chunks:
        out += p.feed(c)
    out += p.flush()
    return p.emotion, out


def test_emotion_parser() -> None:
    print("Emotion tag")
    check(parse(["[[EMO:happy]] Hi there."]) == ("happy", "Hi there."), "tag in one delta is stripped")
    check(parse(["[", "[E", "MO:sur", "prised]", "] Oh!", " Really?"]) == ("surprised", "Oh! Really?"),
          "tag split across deltas is held back, then stripped")
    check(parse(["Sure, ", "UBOSS helps."]) == ("neutral", "Sure, UBOSS helps."), "no tag: neutral, text unchanged")
    check(parse(["[Note] Sure."]) == ("neutral", "[Note] Sure."), "text starting with '[' is not swallowed")
    check(parse(["[[EMO:furious]] Hm."]) == ("neutral", "Hm."), "unknown label falls back to neutral")
    check(parse(["[[REPEAT_IN_ENGLISH]]"]) == ("neutral", "[[REPEAT_IN_ENGLISH]]"),
          "not-English marker passes through for the English gate")
    check(parse(["[[EMO:sad]]"]) == ("sad", ""), "tag-only stream yields no spoken text")
    check(parse(["[[EMO:happy"]) == ("neutral", "[[EMO:happy"), "unterminated tag at end of stream is plain text")
    check(set(EMOTIONS) >= {"happy", "sad", "surprised", "excited", "angry"}, "all requested emotions are supported")
    check(emotion_prompt("A woman talking.", "excited").endswith("enthusiastic smile with lively eyes."),
          "emotion becomes an expression phrase in the renderer prompt")


def test_plan() -> None:
    print("InfiniteTalk plan (pinned 50aa0a9)")
    f = itp.native_frame(1672, 941, "infinitetalk-480")
    check((f.width, f.height) == (896, 448), "presenter.png 1672x941 @480 -> 896x448 (matches the live clip)")
    f = itp.native_frame(1086, 1448, "infinitetalk-720")
    check((f.width, f.height) == (832, 1088), "1086x1448 @720 -> 832x1088 (matches the P03 smoke output)")
    f = itp.native_frame(1672, 941, "infinitetalk-720")
    check((f.width, f.height) == (1280, 704) and f.crop_x == 0 and f.crop_y == 8,
          "presenter.png @720 -> 1280x704, 8 px trimmed top and bottom, full width kept")
    check(all(max(w, h) < 3840 for t in itp.BUCKETS.values() for (h, w) in t.values()),
          "no native bucket reaches 3840 px: UHD needs a separate delivery path")
    d = itp.uhd_delivery(1280, 704)
    check((d.scaled_w, d.scaled_h, d.pad_y, d.encoded_w, d.encoded_h) == (3840, 2112, 24, 3840, 2160)
          and d.integer_scale, "1280x704 x3 -> 3840x2112 + 24 px bands -> 3840x2160, no stretch, no crop")
    d = itp.uhd_delivery(896, 448)
    check((d.scaled_w, d.scaled_h, d.pad_y) == (3840, 1920, 120), "896x448 -> 3840x1920 + 120 px bands")
    c = itp.clip_schedule(20.3)
    check(len(c) == 7 and c[-1].window_end == 513, "20.3 s of speech -> 7 clips, 513 frames before trimming to 508")
    check(c[0].new_frames == 81 and all(x.new_frames == 72 for x in c[1:]), "later clips add 72 new frames (9 motion frames reused)")
    check(abs(c[0].audio_needed_until_s - 3.32) < 1e-9, "first clip needs 3.32 s of audio before it can start")
    v = itp.live_verdict(itp.AVTAR_4X_PRO6000_480)
    check(abs(v["generated_fps"] - 1.568) < 0.001 and v["speedup_needed_for_25fps"] == 15.9,
          "measured 4x RTX PRO 6000 run: 1.568 generated fps, 15.9x short of 25 fps")
    check(v["live_feasible"] is False and v["first_clip_wall_s"] > 40, "verdict: not live (first clip ~46 s)")


class _Worker:
    def __init__(self):
        self.jobs: list[ClipJob] = []
        self.cancelled: list[int] = []

    def submit(self, job: ClipJob) -> None:
        self.jobs.append(job)

    def cancel(self, turn_id: int) -> None:
        self.cancelled.append(turn_id)


def test_feeder_and_gate() -> None:
    print("Renderer seam")
    w = _Worker()
    fd = InfiniteTalkFeeder(w, "A woman talking in an office.")
    fd.begin_turn(1, "happy")
    sec = np.zeros(24000, np.float32)
    for i in range(3):
        fd.push_audio(1, i, sec, float(i))
    check(w.jobs == [], "no clip is submitted before its 3.32 s audio window exists")
    fd.push_audio(1, 3, sec, 3.0)
    check([j.clip.index for j in w.jobs] == [0] and "smile" in w.jobs[0].prompt,
          "clip 0 goes out once 4 s of audio exist, with the emotion prompt")
    for i in range(4, 7):
        fd.push_audio(1, i, sec, float(i))
    check([j.clip.index for j in w.jobs] == [0, 1], "clip 1 goes out when frames 72..155 are covered")
    fd.cancel(1)
    fd.push_audio(1, 7, sec, 7.0)
    fd.end_turn(1)
    check(w.cancelled == [1] and len(w.jobs) == 2, "after cancel: worker told, no further clips")
    w2 = _Worker()
    fd2 = InfiniteTalkFeeder(w2, "x")
    fd2.begin_turn(2, "neutral")
    fd2.push_audio(2, 0, np.zeros(24000, np.float32), 0.0)
    fd2.end_turn(2)
    check(len(w2.jobs) == 1 and w2.jobs[0].final, "short reply (<3.24 s): one final clip, tail padded by the worker")

    got: list[Frame] = []
    g = FrameGate(got.append)
    g.open(1)
    g(Frame(1, 0, 0.0))
    g.close(1)
    g(Frame(1, 1, 0.04))   # late frame from a cancelled turn (any rank)
    g.open(2)
    g(Frame(1, 2, 0.08))   # still late after the next turn opened
    g(Frame(2, 0, 0.0))
    check([(f.turn_id, f.index) for f in got] == [(1, 0), (2, 0)] and g.dropped == {1: 2},
          "late frames of a cancelled turn are dropped and counted")


class _RecRenderer:
    name, live = "rec", False

    def __init__(self):
        self.calls: list[tuple] = []

    def begin_turn(self, t, e): self.calls.append(("begin", t, e))
    def push_audio(self, t, s, a, pts): self.calls.append(("audio", t, s, round(pts, 3)))
    def end_turn(self, t): self.calls.append(("end", t))
    def cancel(self, t): self.calls.append(("cancel", t))


def test_conversation_hooks() -> None:
    print("Conversation -> renderer")
    from uav_backend.conversation import Conversation, Turn
    from uav_backend.llm import FixtureLLM
    from uav_backend.speech import Transcript

    def run(reply: str):
        ws, r = _FakeWS(), _RecRenderer()
        llm = FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply=reply)
        conv = Conversation(ws, _FakeSTT(Transcript("Hello Nancy, how are you?", -0.1, 0.9, 0.0)), _FakeTTS(), llm,
                            load_settings(), avatar=r)
        turn = Turn(1)
        conv.turn = turn
        conv.run_turn(turn, np.ones(16000, dtype="float32") * 0.01)
        caps = [m["text"] for m in ws.sent if m["type"] == "caption" and m.get("final") and m["speaker"] == "avatar"]
        return conv, turn, r, caps

    conv, turn, r, caps = run("[[EMO:excited]] Great to meet you! I am doing well.")
    check(turn.emotion == "excited" and r.calls[0] == ("begin", 1, "excited"), "emotion tag reaches the renderer")
    check(caps == ["Great to meet you! I am doing well."] and "[[" not in conv.history[-1]["content"],
          "tag never reaches captions, TTS or history")
    audio = [c for c in r.calls if c[0] == "audio"]
    check(len(audio) == turn.chunks_sent and audio[0][3] == 0.0 and r.calls[-1] == ("end", 1),
          "every TTS chunk is pushed with its timestamp, then end_turn")
    check(audio[-1][3] > 0, "timestamps advance with the audio")
    conv, turn, r, caps = run("Sure, happy to help.")
    check(turn.emotion == "neutral" and caps == ["Sure, happy to help."], "untagged reply still works (neutral)")
    conv, turn, r, caps = run("[[EMO:neutral]] [[REPEAT_IN_ENGLISH]]")
    check(turn.fallback == "llm_not_english" and r.calls[0] == ("begin", 1, "neutral"),
          "not-English marker after a tag still triggers the English fallback")
    r2 = _RecRenderer()
    conv2 = Conversation(_FakeWS(), _FakeSTT(Transcript("x")), _FakeTTS(), FixtureLLM(), load_settings(), avatar=r2)
    conv2.turn = Turn(5)
    conv2.cancel_turn(notify=False)
    check(r2.calls == [("cancel", 5)], "barge-in cancel is forwarded to the renderer")


if __name__ == "__main__":
    test_emotion_parser()
    test_plan()
    test_feeder_and_gate()
    test_conversation_hooks()
    print(f"\n{tu.passed} avatar checks passed")
