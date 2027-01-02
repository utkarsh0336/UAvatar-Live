"""One spoken conversation over a WebSocket: VAD → STT → LLM (streaming) → TTS → audio to the browser.

Protocol (JSON text frames unless noted):
  client → server
    {"type":"hello","sampleRate":16000,"mode":"voice"|"video"|"live"}   then binary frames: PCM16 LE mono at 16 kHz
    {"type":"mic","enabled":bool}
    {"type":"playback","event":"started"|"ended"|"stopped","turn_id":n,
       "wait_ms":x, "output_latency_ms":y, "discarded_chunks":k}
    {"type":"sees","on":bool,"signs":[[name, how sure, for how many seconds], ...]}   SEES=1 and only after the visitor's yes: what his own browser makes of his own
                                                                    camera picture (seeing.py). Never a picture
    {"type":"interaction","v":2,"parts":[...]}   UAV_INTERACTION only: which of the parts of the ready message the page can do; then also "soft" and "measured" (docs/STRICT_INTERACTION.md)
    {"type":"bye"}
  server → client
    {"type":"ready", ...}  {"type":"state","state":"listening"|"thinking"|"speaking"}
    {"type":"caption","speaker":"user"|"avatar","text":...,"final":bool,"turn_id":n}
    binary audio: 8-byte header (uint32 LE turn_id, uint32 LE seq) + PCM16 LE mono at 24 kHz
    {"type":"turn_audio_done","turn_id":n,"chunks":k}
    {"type":"interrupt","turn_id":n}
    {"type":"reaction", ...}   only with UAV_REACTIONS=1 and only to a page that answered "reactions" in the ready message with {"type":"reactions","v":1}: what the avatar's face
                               does, and at which sample of which sound (reactions.py, docs/REACTIONS.md)
    {"type":"hearing"|"reaction_off"|"loud"|"hm", ...}   only with UAV_INTERACTION and only to a page that answered "interaction" (interaction.py, docs/STRICT_INTERACTION.md)
    {"type":"mood","mood":"glad"|"serious"|"neutral","turn_id":n}   Jarvis and Nancy: how what the caller said sounds (mood.py), as soon as the words are known, so perhaps
                                                                    before he has finished: a later one replaces it. Never for a noise or the avatar's own echo
    {"type":"metrics","turn_id":n, ...}   {"type":"error","message":...}
  Video replies mode (hello mode "video"): no reply audio frames. Instead
    {"type":"mode","mode":"video","renderer":label,"fixture":bool}
    {"type":"reply_state","turn_id":n,"state":"transcribing"|"preparing"|"rendering"|"ready"|"failed", ...}
    {"type":"video","turn_id":n,"url":"/api/clip/<token>.mp4", ...}   the clip carries the reply's own audio
  and the client reports playback started/ended/stopped for the clip exactly as for audio.
  Live Video Call (hello mode "live"): the call starts as voice while the GPU renderer is prepared, then
    {"type":"live_status","state":"starting"|"warming"|"ready"|"lost"|"unavailable","message":...,"eta_s":x}
    {"type":"avatar","live":true,"renderer":name,"label":...}   then binary JPEG frames (see live_avatar.py)
    {"type":"avatar","live":false}                               renderer gone: the call continues as voice
"""
from __future__ import annotations

import collections
import json
import queue
import re
import secrets
import shutil
import struct
import threading
import time
from dataclasses import dataclass, field, replace

import numpy as np

from .avatar import AvatarRenderer, NullRenderer
from .live_avatar import LiveAvatarError, StreamingAvatarClient
from .emotion import EMOTION_RULES, EmotionTagParser
from .llm import Cancelled, LLMError, StreamStats
from . import sales as sales_mod
from .caller import asks_name, display_name
from .speech import PLAIN, PRODUCT_TERMS, SentenceChunker, Transcript
from .vad import StreamingVAD
from .video_replies import MIN_RENDER_AUDIO_S, ClipStore, RenderJob, RenderResult, VideoReplyQueue, write_wav_24k
from .ws import ConnectionClosed, WebSocket

# English only for this release.
NOT_ENGLISH = "[[REPEAT_IN_ENGLISH]]"
FALLBACK_REPLY = "Sorry, I didn't catch that. Could you please say it again in English?"
UNCLEAR_CAPTION = "(Not understood. Please repeat in English.)"
UNCLEAR_ANY = "(Not understood. Please say it again.)"  # with the part "languages"
BASE_PERSONA = (
    "You are Nancy, a warm, professional assistant speaking with a visitor in a voice call. "
    "Reply in plain spoken English: one to three short sentences, "
    "no lists, no markdown, no emojis. Ask at most one question at a time. "
    "If you are asked about specific products, prices, or facts you do not know, say so briefly "
    "and offer to connect the visitor with the team. Never invent prices or commitments.\n"
)
LANGUAGE_RULES = (
    "Language rules for this release: always reply only in natural English. "
    "If the visitor asks you to speak Hindi, Hinglish, or any other language, reply in English, "
    "say kindly that you can only speak English for now, and continue helping in English. "
    "Never write words in other languages or scripts, and never translate into them. "
    f"Keep these names and product terms exactly as written: {', '.join(PRODUCT_TERMS)}.\n"
    "The visitor's words come from English speech recognition and may contain small recognition errors "
    "or Indian-English phrasing; treat those as English and answer normally. "
    f"Only if the visitor's message is clearly not English (for example Hindi or Hinglish written in Latin "
    f"letters, such as 'mujhe price batao') or is unintelligible, reply with exactly {NOT_ENGLISH} and nothing "
    "else. Do not guess what they meant in that case.\n"
)
SYSTEM_PROMPT = BASE_PERSONA + LANGUAGE_RULES + EMOTION_RULES  # default (SALES_NANCY off): unchanged text
VIDEO_MODE_RULE = ("\nThis call uses video replies: each answer is rendered as a video before it plays, so answer in "
                   "one or two short sentences.")
HISTORY_TURNS = 8
PRE_ROLL_S = 0.3
TOLD_LONGER = 1.25  # the page counts down this much more than the usual start: with the plain time 5 of 7 starts came after its end, and on 31 December 2026 a caller hung up 3 s before the picture
MAX_CARRY_S = 30.0  # longest caller audio kept across "kept talking before Nancy answered" merges
ECHO_WINDOW_S = 1.5  # caller audio starting this soon after Nancy's voice may be her echo
MERGE_WITHIN_S = 1.5  # caller resumes within this long after Nancy started speaking: same question, merge
# Natural turn-taking (Sales, owner 2026-12-23: replies were cut off mid-sentence).
BARGE_CONFIRM_S = 0.6  # while Nancy is audible, the caller must keep talking this long (from onset) to stop her
GLANCE_AFTER = 3  # a word over the answer is over since so many windows of 32 ms: a quick look whether it was "stop"
GLANCE_MOST_S = 1.4  # ...if it was no longer than this
GLANCE_LOGPROB = -1.1  # ...and the quick ear is this sure of it
GLANCE_STOP_LOGPROB = -1.5  # "stop", "wait", "hold on" sound like nothing else: of 284 short words and noises only "weight" was heard as one of them
LEAD_AFTER_S = 1.0  # a short word ("Let me see.") only when the answer is not there so long after the caller's last word...
LEAD_ASKED_S = 0.5  # ...and the language model has had this long
CAUGHT_S = 0.5  # from the first sound of a caller who goes on until an answer that nobody has heard yet is taken back: the onset, and the line to the page
TAKEN_BACK = 3  # ...so often in a row at most: in a loud room every noise would take it back
UNFINISHED_HOLD_S = 0.8  # "I want to know about..." : wait this much longer after the endpoint before answering
_UNFINISHED = re.compile(r"(?:\b(?:and|but|or|so|because|cause|if|the|a|an|to|of|for|with|about|in|on|at|from|into|"
                         r"my|your|our|their|its|um+|uh+|er+|erm|like)|,|-|\.\.\.|\u2026)\s*[.\u2026]*\s*$", re.I)
# Said while Nancy talks, these mean "I'm listening", not "stop" (unless she just asked a yes/no question).
_BACKCHANNEL = re.compile(r"^(?:(?:m{1,4}|m{1,4}[ -]?hm{1,4}|hmm+|uh[ -]?huh|mhm|ah+|oh+|wow|yeah|yes|yep|ok(?:ay)?|"
                          r"right|sure|i see|got it|alright|all right|cool|nice|great|true|exactly|interesting|good|"
                          r"perfect|indeed)[\s,.!]*){1,3}$", re.I)
_ANSWER_WORD = re.compile(r"\b(?:yes|yeah|yep|sure|ok(?:ay)?|no|nope|right|alright|all right|please)\b", re.I)
# Said over Nancy's welcome, these are answered by the welcome itself: she finishes it.
_GREETING_ONLY = re.compile(r"^(?:(?:hi|hello|hey|hiya|there|good (?:morning|afternoon|evening)|nancy|yeah|yes|"
                            r"ok(?:ay)?|m{1,4}|hmm+|mhm|can you hear me)[\s,.!?]*){1,5}$", re.I)
_STOP_WORD = re.compile(r"\b(?:stop|wait|hold on|sorry|excuse me|no|hello|hey|nancy|question|pause)\b", re.I)
# What the ear writes for a sound without words (a fan, a bump, a breath, music) and what is only politeness: no reason to stop.
_SOUND_ONLY = re.compile(r"^(?:(?:you|so|the|a|i|it|and|uh+|um+|er+|huh|ha+|thank you(?: (?:very|so) much)?|thanks(?: for watching)?)[\s,.!?]*){0,4}$", re.I)
_NOT_SAID = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|\u266a+")  # "[music]", "(coughing)": the ear describes a sound
# Said over an answer of Jarvis or Nancy, these stop it at once. Other words wait until the sentence is said (owner, 2026-12-30).
_STOP_NOW = re.compile(r"^\W*(?:(?:ok(?:ay)?|hey|please|oh|jarvis|nancy)\W+)*(?:stop(?!\s*cock)|wait|hold on|pause|enough|no|nope|sorry|excuse me|"
                       r"listen|one (?:moment|second|minute)|just a (?:moment|second|minute))\b", re.I)
_STOP_CLEAR = re.compile(r"^\W*(?:(?:ok(?:ay)?|hey|please|oh|jarvis|nancy)\W+)*(?:stop(?!\s*cock)|wait|hold on)\b", re.I)
SURE_LOGPROB = -0.8  # words count only when the ear is this sure of them (real lines of calls: -0.02 to -0.54; a noise: -1.34)
FAR_DB = 9.0  # a line so much quieter than the caller's own voice comes from somebody else in the room...
FAR_AGAIN_S = 12.0  # ...but said again so soon it is the caller, who has moved away from the microphone
LOOK_AGAIN_S = 0.5  # the caller's sound goes on without words so far: listen again after this
LOOK_AT_S = 6  # ...to so many seconds of it
FINISH_S = 8.0  # the sentence under way is said to its end, but no longer than this
SPEC_PAUSE_MS = 130  # silence after which the reply is prepared speculatively (released only at the endpoint)
ASK_PAUSE_S = 0.3  # ...but the language model, whose requests are counted, is asked only after this much
# A transcript Whisper flags as unusable is answered with "please repeat" only when there was
# real speech; short or barely voiced fragments (a cough, "uh", noise) are ignored silently.
UNCLEAR_MIN_UTTER_S = 1.0
UNCLEAR_MIN_VOICED_MS = 500
# The numbers of the page about one turn of live video (frontend/src/session/liveAvatar.ts, stats).
AVATAR_STATS = ("hold_ms", "frames_received", "frames_drawn", "expected_frames", "late_draws", "fps_delivered", "offset_ms_mean_abs", "offset_ms_p95_abs",
                "first_frame_after_audio_ms", "interrupted", "video_stop_ms")


def now() -> float:
    return time.perf_counter()


def _set_event() -> threading.Event:
    e = threading.Event()
    e.set()
    return e


@dataclass
class Turn:
    turn_id: int
    user_text: str = ""
    cancel: threading.Event = field(default_factory=threading.Event)
    spoken_text: list[str] = field(default_factory=list)
    said_at: list = field(default_factory=list)  # (second of this answer where it begins, the sentence), for the question how much of it was heard
    sent_s: float = 0.0  # seconds of sound that were sent
    language: str = ""  # in which one the line was heard; only with the part "languages"
    written: bool = False  # there is no voice for the language of this answer: it stands in writing, and nobody pretends to speak
    whole: tuple[str, ...] = ()  # every sentence of this answer, when that is known before the first one
    voice: object = None  # who says this answer from its first word to its last (voice_choice.py); None: self.tts
    chunks_sent: int = 0
    audio_done: bool = False
    m: dict = field(default_factory=dict)  # timestamps (perf_counter seconds)
    fallback: str | None = None  # why Nancy asked the caller to repeat in English
    llm: StreamStats = field(default_factory=StreamStats)
    emotion: str = "neutral"  # from the reply's emotion tag; drives the avatar's expression
    mood: str = ""  # Jarvis and Nancy: of what the caller said (mood.py)
    line: tuple[int, int] = (0, 0)  # which line of the caller it answers, and the last sample of it, counted on the line (reactions.py)
    video: bool = False  # video replies mode: audio is held back and rendered into a clip
    render_audio: list = field(default_factory=list)
    render_job: str | None = None
    delivered: bool = False  # clip URL sent to the client
    utter: object = None  # the caller's audio for this turn (float32, 16 kHz), incl. merged earlier audio
    voiced_ms: int = 0  # VAD-voiced time in that audio
    level_db: float | None = None  # typical level of the caller's voiced audio (dBFS)
    near_nancy: bool = False  # it began while Nancy was audible (or just after): may be her echo
    # Speculative turn: started at a short pause, before the endpoint. Nothing reaches the caller until the
    # endpoint confirms it (commit); if the caller speaks again first it is dropped without a trace.
    committed: threading.Event = field(default_factory=_set_event)
    spec_sample: int | None = None
    more: bool = False  # his words say that he may go on: he is listened to at the endpoint too
    carry: object = None  # carried audio this turn consumed (restored if a speculative turn is dropped)
    wrap: threading.Event = field(default_factory=threading.Event)  # end after the sentence that is being said (public calls)
    held: list = field(default_factory=list)  # messages for the caller held until commit
    reply_full: str = ""  # the complete reply text once all of it was sent (Sales Nancy: heard at playback end)
    said_core: str = ""  # Sales: the reviewed line this reply speaks (counted as heard once playback starts)
    said_topic: str = ""  # Sales: the topic a "tell me more" walk is on
    said_text: str = ""  # Sales: the whole fixed reply, for "can you repeat that?"


def message(payload: bytes) -> dict | None:
    """A message of the page. What is no object, or has a list where a number belongs, is left out: it used to end the call."""
    try:
        msg = json.loads(payload.decode("utf-8"))
        if not isinstance(msg, dict):
            return None
        for name in ("wait_ms", "output_latency_ms"):
            float(msg.get(name) or 0)
    except (ValueError, TypeError, RecursionError):
        return None
    return None if isinstance(msg.get("turn_id"), (dict, list)) else msg


class Conversation:
    def __init__(self, ws: WebSocket, stt, tts, llm, settings, log=print, barge_in_min_ms: int = 200,
                 endpoint_silence_ms: int = 600, avatar: AvatarRenderer | None = None,
                 video_renderer=None, clips: ClipStore | None = None, presenter=None, video_dir=None,
                 owner: str | None = None, live_provider=None, sales_store=None, brain_for=None, visit=None, hms: dict | None = None, voice_in=None):
        self.ws = ws
        self.goodbye_done = False  # the goodbye of a public call was heard to its end, or could not be said
        self.video_since: float | None = None  # since when the caller sees the live picture
        self.video_s = 0.0  # seconds of live picture in this call (costs.py)
        self.pictures_s: list[float] = []  # seconds from the wish for video to its first picture
        self.asked = {"turns": collections.Counter(), "products": collections.Counter()}  # how the avatar answered, and about which products of the cards; counts only
        self.visit, self.leaving = visit, False  # a public call with its clock (visitors.py); leaving: he says or has said goodbye
        self.brain_before = None  # (turn, what the core knew before it): a turn that nobody heard did not happen
        self.sight = None  # SEES=1: what the visitor's own browser says of him, after his yes (seeing.py)
        if getattr(settings, "sees", False):
            from .seeing import Sight
            self.sight = Sight()
        self.offers = tuple(getattr(settings, "interaction", ())) if brain_for else ()  # UAV_INTERACTION, see interaction.py
        self.page_can: tuple | None = None  # what the page has answered to it
        self.voice_in = voice_in or (lambda avatar, tongue: None)  # who speaks Hebrew or Spanish for an avatar; None: nobody here can
        self.far_voices: dict[str, object] = {}  # the same at the GPU, by the name of the voice
        self.inter = None  # only then: everything that happens while he speaks
        self.hms = hms or {}  # small sounds that lie ready for the page: name -> path
        self.reactions_id = secrets.token_hex(8) if (getattr(settings, "reactions", False) or self.offers) and brain_for else ""  # UAV_REACTIONS=1, see reactions.py
        self.reacts = None  # only when the page has said that it can show them
        self.line_samples = 0  # every sample that came over the line, also while nobody listens: the page counts the same ones
        self.lines_begun, self.line_end, self.line_read = 0, 0, -1
        self.brain_for, self.brain = brain_for, None  # KNOWLEDGE=...: the avatar of the hello, with its cards and its voice (brain.py)
        # Sales Nancy (SALES_NANCY=1, default off): per-call meeting state; see sales.py
        self.sales_enabled = bool(getattr(settings, "sales_nancy", False))
        self.caller_name = ""
        self.greeting_started = False
        self.introduced = False  # Nancy welcomed the caller and said who she is in this call
        from .sales_flow import Memory
        self.flow = Memory(vary=getattr(settings, "sales_variation", False))  # no repeats; "tell me more" goes deeper
        self.persona = "sales"           # Nancy's role in this app; hello may name another persona (no sales text)
        self.meeting = sales_mod.MeetingTracker()
        self.meeting_epoch = self.meeting.new_epoch()
        self.sales_store = sales_store
        self.call_id: str | None = None
        self.live_provider = live_provider   # LiveProvider for hello mode "live" (None: not offered)
        self.live_label = "benchmark"
        self.pending_live: tuple | None = None
        self.live_requested = False
        self.awaiting_live = False       # live mode: caller audio is not answered until video is delivered
        self.live_request_id = ""        # safe id of the current live start attempt (logs + browser)
        self.live_cancel = threading.Event()
        self.live_started_at = 0.0
        self.live_cold: bool | None = None  # did this start have to wait for the GPU? None: not known yet
        self.live_media_deadline: float | None = None
        self.last_rx = now()
        self.rx_count = 0
        self.watchdog_started = False
        self.owner = owner              # access session of this caller; its clips are served to it only
        self.clip_tokens: list[str] = []
        self.video_renderer, self.clips, self.presenter, self.video_dir = video_renderer, clips, presenter, video_dir
        self.video_mode = False
        self.video_queue: VideoReplyQueue | None = None
        self.session_tag = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)  # unique across calls
        self.avatar: AvatarRenderer = avatar or NullRenderer()
        self.stt, self.tts, self.llm = stt, tts, llm
        self.local_stt, self.local_tts = stt, tts   # CPU models: fallback when the GPU speech worker is gone
        self.settings = settings
        self.log = log
        self.speculate = SPEC_PAUSE_MS > 0
        self.vad = StreamingVAD(min_speech_ms=96, min_silence_ms=endpoint_silence_ms,
                                pause_ms=SPEC_PAUSE_MS if self.speculate else 0)
        self.listen_min_ms = 96
        self.barge_in_min_ms = barge_in_min_ms
        self.spoke_until = 0.0  # when Nancy last stopped speaking
        self.voice_until = -1e9  # when the caller's voice was last heard (a line of his that ended)
        self.nancy_text = ""  # what Nancy said last (to recognise her echo)
        self.onset_near_nancy = False
        self.lock = threading.RLock()
        self.state = "listening"
        self.mic_enabled = True
        self.history: list[dict] = []
        self.turn: Turn | None = None
        self.turn_seq = 0
        self.audio: collections.deque[np.ndarray] = collections.deque()  # all audio since pre-roll start
        self.audio_start_sample = 0
        self.sample_clock: collections.deque[tuple[int, float]] = collections.deque(maxlen=2000)
        self.samples_in = 0
        self.utter_start_sample: int | None = None
        self.barge_onset_t: float | None = None
        self.ear_hints = ""  # the products of the cards, for the ear of this server
        self.glanced = -1  # the end of the last word over an answer that was looked at (_glance)
        self.barge_hold = None  # (turn, onset sample): caller sound while Nancy talks, not yet a confirmed barge-in
        self.far_t = -FAR_AGAIN_S  # when a line was last left alone because it was too quiet for the caller
        self.said_over: list = []  # what the caller said over a sentence that is being finished: answered after it
        self.interrupted: dict[int, Turn] = {}
        # Caller audio of a turn cancelled before Nancy said anything (the caller kept talking after a
        # pause): it is transcribed again together with the next utterance, so no words are lost.
        self.carry_audio: tuple[np.ndarray, int] | None = None
        self.ways: list[float] = []  # seconds from sending an answer until it is heard: line, page and face, the last three of this call
        self.taken_back = 0  # answers taken back in a row before anybody heard them
        self.drawn: set[str] = set()  # cards whose beginning the face server has (draw_ahead)
        self.sent_ahead = 0  # up to this sample the ear at the GPU has the line that he is saying
        self.spec_dropped = 0  # speculative turns dropped because the caller kept talking
        self.presence_sent: str | None = None
        self.closed = False
        self.live_avatar = None          # StreamingAvatarClient when LIVE_AVATAR is set (benchmark only)
        self.avatar_client_stats: dict[int, dict] = {}
        self.avatar_pod_events: dict[int, dict] = {}

    def attach_live_avatar(self, client) -> None:
        self.live_avatar = client
        self.avatar = client

    # ---------- Live Video Call ----------
    LIVE_MEDIA_TIMEOUT_S = 20.0   # backend ready -> first frame painted in the browser
    RX_TIMEOUT_S = 60.0           # no message or audio from the browser this long: the connection is gone

    def enable_live_mode(self) -> None:
        """Live Video Call. Nancy does not answer until her video is on screen (no silent switch to voice). On failure
        the browser offers Retry video, Use voice only and End call."""
        self.live_requested = True
        self.awaiting_live = True
        self._start_watchdog()
        self._start_live()

    def _start_live(self) -> None:
        self.live_request_id = secrets.token_hex(4)
        self.live_cancel = threading.Event()
        self.live_started_at, self.live_cold = now(), None
        if self.live_provider is None:
            self._live_fail("disabled", "no live provider on this server")
            return
        from .live_provider import video_for
        if self.brain and not video_for(self.live_provider, [self.brain.profile.id]):
            self._live_fail("face", f"no video of {self.brain.profile.id} on this server: nothing was started")
            return
        threading.Thread(target=self._live_worker, args=(self.live_request_id, self.live_cancel), daemon=True).start()

    def _live_status(self, state: str, message: str, eta_s: float | None = None, **extra) -> None:
        if not self.closed:
            if self.live_cold is None and state in ("allocating", "loading", "connecting"):
                self.live_cold = state != "connecting"  # a container that runs already is connected at once
            if self.visit:
                eta_s = None  # only the time until the start is given up: no measured time, so a visitor does not read it
                usual = getattr(getattr(self.live_provider, "m", None), "usual_s", None)  # no call of this kind yet: the last start in the ledger
                measured = self.visit.about_s(self.live_cold) or (self.live_cold and usual and usual()) if self.live_cold is not None else None
                if about := round(measured * TOLD_LONGER) if measured else self.live_cold and self.settings.live_gpu_usual_start_s:
                    extra["about_s"] = about  # measured in the calls before, or on another computer (LIVE_GPU_USUAL_START_S)
            self.send({"type": "live_status", "state": state, "message": message, "request_id": self.live_request_id,
                       **({"eta_s": round(eta_s, 1)} if eta_s is not None else {}), **extra})

    def _live_fail(self, code: str, detail: str) -> None:
        from .gpu_manager import FULL, REASONS
        self.log(f"live video failed [{self.live_request_id}] {code}: {detail}")
        if self.visit and code in FULL:
            self._live_status("failed", "Video calls are full for today", code="full")
        else:
            self._live_status("failed", REASONS.get(code, REASONS["provider"]), code=code)
        if self.visit and self.live_provider and code != "lost":  # `lost` gives it back itself
            self.live_provider.close(self.session_tag)  # a visitor cannot try again in this call: no GPU waits for him

    def _live_worker(self, rid: str, cancel: threading.Event) -> None:
        from .gpu_manager import GpuError

        def status(state, message, eta_s=None):
            if rid == self.live_request_id and not cancel.is_set():
                self._live_status(state, message, eta_s)
        client = None
        try:
            ep = self.live_provider.open(self.session_tag, status, cancel)
            if self.closed or cancel.is_set():
                return
            status("connecting", "Connecting Nancy's video.")
            client = StreamingAvatarClient(ep.stream_port, self.ws.send_bytes, self.on_avatar_event, log=self.log,
                                           avatar=self.brain.profile.id if self.brain else "")
            stt, tts = self.local_stt, self.local_tts
            if ep.speech_port and (ep.ear or ep.voice):
                from .remote_speech import RemoteSTT, RemoteTTS, hint_line, pack_names, worker_device
                self.speech_worker_device = worker_device(ep.speech_port) or "unreachable"
                if self.speech_worker_device == "unreachable":
                    client.close()
                    raise GpuError("speech worker unreachable", "boot")
                if ep.ear:
                    stt = RemoteSTT(ep.speech_port, self.local_stt, log=self.log, hints=hint_line(pack_names(self.brain.packs)) if self.brain else "", **({"languages": True} if getattr(self, "talks", False) else {}))
                if ep.voice and not getattr(self.local_tts, "here_only", False):  # sentences that lie ready are read here
                    tts = RemoteTTS(ep.speech_port, self.local_tts, log=self.log, voice=(getattr(self.local_tts, "far", None) or self.brain.profile.voice) if self.brain else "")
                for line in (stt, tts):
                    if line is not self.local_stt and line is not self.local_tts:
                        line.open_early()
            label = "rehearsal" if (client.hello or {}).get("fake") else ep.label
        except (GpuError, LiveAvatarError) as e:
            if rid == self.live_request_id and not self.closed and not cancel.is_set():
                self._live_fail(code := getattr(e, "code", "lost"), str(e))
                if self.visit and code == "lost":  # the face server did not answer: the visitor has no second try, so the container ends
                    self.live_provider.lost(self.session_tag)
                    self.live_provider.close(self.session_tag)
            return
        except Exception as e:  # noqa: BLE001  for example a full disk: the caller hears that there is no video, and nothing is held for him
            if client is not None:
                client.close()
            if rid == self.live_request_id:
                if not self.closed and not cancel.is_set():
                    self._live_fail("provider", f"{type(e).__name__}: {str(e)[:200]}")
                self.live_provider.close(self.session_tag)
            return
        if rid != self.live_request_id or self.closed or cancel.is_set():
            client.close()
            return
        self.log(f"live video [{rid}]: renderer + speech ready after {now() - self.live_started_at:.1f}s")
        with self.lock:
            self.pending_live = (client, stt, tts, label)
            idle = self.turn is None or self.turn.audio_done or self.turn.cancel.is_set()
        if idle:
            self._apply_pending_live()

    def _reset_capture(self) -> None:
        self.vad.reset()
        self.vad.samples_seen = self.samples_in  # keep the VAD's sample clock aligned with ours
        self.audio.clear()
        self.audio_start_sample = self.samples_in
        self.utter_start_sample = None
        self.drop_speculative()
        if self.inter:
            self.inter.dropped()

    def on_live_media(self, msg: dict) -> None:
        """The browser painted the first live frame of this attempt: the video call is live; Nancy now answers."""
        if msg.get("request_id") != self.live_request_id or not self.awaiting_live or self.live_avatar is None:
            return
        self.live_media_deadline = None
        self._reset_capture()
        self.awaiting_live = False
        self.video_since = now()
        self.pictures_s.append(self.video_since - self.live_started_at)
        if self.visit:
            self.visit.begin(self, self.pictures_s[-1], self.live_cold is not False)
        fixture = bool((self.live_avatar.hello or {}).get("fake"))
        self._live_status("ready", "Local video rehearsal is ready." if fixture else "Nancy's video is live.")
        self.local_voice_greeting()
        self.log(f"live video [{self.live_request_id}]: first frame shown in browser "
                 f"{now() - self.live_started_at:.1f}s after start")

    def on_live_retry(self) -> None:
        if self.visit or not self.live_requested or not self.awaiting_live:  # a public call has one try: the GPU is for the next visitor
            return
        self.live_cancel.set()
        self._drop_live("retry requested", notify=False)
        self._start_live()

    def on_live_voice_only(self) -> None:
        """The caller chose voice: stop the video attempt and release the GPU lease; Nancy answers by voice."""
        self.live_cancel.set()
        self._drop_live("caller chose voice only", notify=False)
        if self.live_requested and self.live_provider:
            self.live_provider.close(self.session_tag)
        self.live_requested = False
        self._reset_capture()
        self.awaiting_live = False
        self._live_status("voice", "Voice call. Nancy answers by voice.")
        self.local_voice_greeting()

    def _start_watchdog(self) -> None:
        if self.watchdog_started:
            return
        self.watchdog_started = True

        def loop():
            while not self.closed:
                time.sleep(5.0)
                if self.live_requested and self.live_provider is not None:
                    self.live_provider.heartbeat(self.session_tag)
                d = self.live_media_deadline
                if d is not None and now() > d and self.awaiting_live:
                    self.live_media_deadline = None
                    self._drop_live("no frame shown in the browser", notify=False)
                    self._live_fail("media", "browser did not confirm a painted frame")
                if now() - self.last_rx > self.RX_TIMEOUT_S:
                    self.log(f"session: no data from the browser for {now() - self.last_rx:.0f}s "
                             f"({self.rx_count} messages received); closing")
                    self.closed = True
                    try:
                        self.ws.close()
                    except Exception:  # noqa: BLE001
                        pass
                    return
        threading.Thread(target=loop, daemon=True).start()

    def _apply_pending_live(self) -> None:
        """Switch to the live renderer (and GPU speech) between replies, never in the middle of one."""
        with self.lock:
            if not self.pending_live:
                return
            client, stt, tts, label = self.pending_live
            self.pending_live = None
            self.live_avatar, self.avatar, self.live_label = client, client, label
            self.stt, self.tts = stt, tts
            if self.inter:
                self.inter.use(stt)
            self.presence_sent = None  # new renderers have not received this call's current pose
            presence = "listening" if self.utter_start_sample is not None else (
                "thinking" if self.state == "thinking" else "idle")
        self.send({"type": "avatar", "live": True, "renderer": client.name, "label": label, "hello": client.hello,
                   "request_id": self.live_request_id})
        self.live_media_deadline = now() + self.LIVE_MEDIA_TIMEOUT_S
        self._live_status("connecting", "Connecting Nancy's video.")
        self.avatar_presence(presence)
        self.log(f"live video on: {client.name} ({label or 'production'}); "
                 f"ear={('worker:' + self.speech_worker_device) if stt is not self.local_stt else 'local cpu'}, "
                 f"voice={('worker:' + self.speech_worker_device) if tts is not self.local_tts else 'local cpu'}")

    def _video_ends(self) -> None:
        with self.lock:
            if self.video_since is not None:
                self.video_s += now() - self.video_since
                self.video_since = None

    def _drop_live(self, why: str, notify: bool = True) -> None:
        with self.lock:
            client, self.live_avatar = self.live_avatar, None
            self.avatar = NullRenderer()
            self.presence_sent = None
            far, self.far_voices = self.far_voices, {}
            for m in (self.stt, self.tts, *far.values()):
                if m is not self.local_stt and m is not self.local_tts and hasattr(m, "close"):
                    m.close(over=self.closed)  # the call goes on: the local models take what is under way
            self.stt, self.tts = self.local_stt, self.local_tts
            if self.inter and not self.closed:
                self.inter.use(self.local_stt)
        if client is None:
            return
        self._video_ends()
        client.close()
        self.send({"type": "avatar", "live": False})
        self.log(f"live video off [{self.live_request_id}]: {why}")
        if not notify:
            return
        if self.visit and not self.awaiting_live:
            # A public call goes on by voice at once: what he is saying is said to its end, and the clock goes on.
            self.live_requested = False
            self.live_cancel.set()
            self._live_status("voice", "The video stopped. We go on by voice.", code="lost")
            if self.live_provider:
                self.live_provider.lost(self.session_tag)
                self.live_provider.close(self.session_tag)
            return
        # Lost during the call: Nancy pauses (no silent switch to voice) and the caller chooses what to do.
        self.cancel_turn(notify=True)
        self._reset_capture()
        self.awaiting_live = True
        self._live_fail("lost", why)
        if self.live_provider:
            self.live_provider.lost(self.session_tag)

    def on_avatar_event(self, ev: dict) -> None:
        t = ev.get("type")
        if t in ("first_frame", "turn_done", "cancelled"):
            self.avatar_pod_events.setdefault(int(ev.get("turn", 0)), {})[t] = ev
        elif t == "lost":
            if self.live_requested:
                threading.Thread(target=self._drop_live, args=(ev.get("error", "stream lost"),), daemon=True).start()
            else:
                self.send({"type": "error", "message": "The live avatar stream was lost; continuing with voice."})

    # ---------- helpers ----------
    def turn_send(self, turn: Turn, obj: dict) -> None:
        """Send a message that belongs to a turn: held back while the turn is still speculative."""
        obj = self.with_language(turn, obj)
        with self.lock:
            if not turn.committed.is_set():
                turn.held.append(obj)
                return
        self.send(obj)

    def with_language(self, turn: Turn, obj: dict) -> dict:
        """A caption says in which language it is (the part "languages"); without the part nothing is added."""
        if not self.talks or obj.get("type") != "caption":
            return obj
        return {**obj, "lang": turn.language or "en" if obj["speaker"] == "user" else self.tongue_of(obj["text"]), **({"written": True} if turn.written and obj["speaker"] == "avatar" else {})}

    def tongue_of(self, text: str) -> str:
        """The language of a sentence of his own. In a Spanish or Hebrew talk some are English: a fact without an approved wording."""
        from . import language
        if re.search(r"[\u05d0-\u05ea]", text):
            return "he"
        now = self.brain.tongue
        return "en" if now == "he" or now == "es" and language.kind(text)[:2] == "en" else now

    def other_voice(self, tongue: str):
        """Who says a sentence in Hebrew or Spanish: at the GPU if the worker there can, else here. None: nobody."""
        near = self.voice_in(self.brain.profile.id, tongue)
        conn = getattr(self.tts, "conn", None)
        if near is None or conn is None or tongue not in ((conn.first_said or {}).get("tongues") or ()) or getattr(near, "here_only", False):
            return near
        if near.voice not in self.far_voices:
            from .remote_speech import RemoteTTS
            self.far_voices[near.voice] = RemoteTTS(conn.addr[1], near, log=self.log, voice=near.voice)
        return self.far_voices[near.voice]

    def in_writing(self, turn: Turn, line: str) -> bool:
        """Hebrew and Spanish are never read by the voice of another language: without a voice for them the whole answer is written."""
        if self.talks and not turn.chunks_sent and not turn.written:
            turn.written = any(self.other_voice(t) is None for t in {self.tongue_of(s) for s in (line, *turn.whole)} & {"he", "es"})
            if turn.written:
                turn.m["outcome"] = "written"
        return turn.written

    def await_commit(self, turn: Turn) -> bool:
        """Block until the turn is committed (True) or cancelled (False)."""
        while not turn.committed.wait(0.02):
            if turn.cancel.is_set():
                return False
        return not turn.cancel.is_set()

    def send(self, obj: dict) -> None:
        try:
            self.ws.send_text(json.dumps(obj))
        except (OSError, ConnectionClosed):
            self.closed = True

    def set_state(self, state: str) -> None:
        with self.lock:
            if self.state == state:
                return
            if self.state == "speaking":
                self.spoke_until = now()
            self.state = state
            self.tune_ear()
        self.send({"type": "state", "state": state})
        if state == "thinking":
            self.avatar_presence("thinking")
        elif state == "listening":
            self.avatar_presence("listening" if self.utter_start_sample is not None else "idle")

    def unheard(self) -> bool:
        """The caller's line could go on (patience.py), and nobody has heard the answer to it yet: he is listened to as if it were not on its way."""
        turn = self.turn
        return turn is not None and turn.more and "playback_started" not in turn.m and self.taken_back < TAKEN_BACK

    def tune_ear(self) -> None:
        """Starting speech needs more while Nancy is busy."""
        free = self.state == "listening" or self.unheard()
        quick = self.state == "speaking" and self.inter and self.inter.quick  # every sound over the answer is looked at, so it may be a short one
        self.vad.set_min_speech_ms(self.inter.FAST_MS if quick and not free and self.inter.fast else self.listen_min_ms if free or quick else self.barge_in_min_ms)
        self.vad.set_strict(not free)

    def avatar_presence(self, state: str) -> None:
        """Tell the live renderer how Nancy should behave while silent (idle / listening / thinking)."""
        fn = getattr(self.avatar, "presence", None)
        if fn is None or state == self.presence_sent:
            return
        self.presence_sent = state
        fn(state)

    def on_line(self, sample: int) -> int:
        """The same moment counted on the line, as the page counts: also the samples while nobody listened."""
        return self.line_samples - (self.samples_in - sample)

    def time_of_sample(self, sample: int) -> float:
        for end, t in self.sample_clock:
            if end >= sample:
                return t
        return now()

    # ---------- main loop ----------
    def run(self) -> None:
        self.send({"type": "ready", "llm": self.llm.name, "model": getattr(self.llm, "model", ""),
                   "tts_voice": self.settings.kokoro_voice, "stt": "faster-whisper",
                   "barge_in_min_ms": self.barge_in_min_ms,
                   **({"reactions": {"v": 1, "session_id": self.reactions_id}} if getattr(self.settings, "reactions", False) and self.reactions_id else {}),
                   **({"interaction": {"v": 2, "session_id": self.reactions_id, "parts": list(self.offers), **({"hm": self.hms} if self.hms and "pause" in self.offers else {}),
                                       **({"measure": True} if self.settings.interaction_log else {})}} if self.offers else {})})
        if self.live_avatar:
            self.send({"type": "avatar", "live": True, "renderer": self.live_avatar.name,
                       "label": self.live_label, "hello": self.live_avatar.hello})
        self.send({"type": "state", "state": "listening"})
        try:
            while not self.closed:
                op, payload = self.ws.recv()
                self.last_rx = now()
                self.rx_count += 1
                if op == 0x2:
                    self.on_audio(payload)
                else:
                    if (msg := message(payload)) is not None:
                        self.on_message(msg)
        except (ConnectionClosed, OSError):
            pass
        finally:
            self.closed = True
            self.cancel_turn(notify=False)
            if self.inter:
                self.inter.close()
            if self.brain and hasattr(self.local_tts, "release"):
                self.local_tts.release(self)
            self.live_cancel.set()
            self._video_ends()
            if self.live_avatar:
                self.log("live avatar: relayed %d frames, rtt %s" % (self.live_avatar.frames_relayed,
                                                                     self.live_avatar.rtt_summary()))
                self.live_avatar.close()
            for m in (self.stt, self.tts, *self.far_voices.values()):
                if m is not self.local_stt and m is not self.local_tts and hasattr(m, "close"):
                    m.close()
            if self.live_requested and self.live_provider:
                self.live_provider.close(self.session_tag)
            if self.video_queue:
                self.video_queue.close()
            if self.clips:
                for t in self.clip_tokens:  # links to this call's clips stop working when it ends
                    self.clips.drop(t)
            if self.sales_active and self.sales_store is not None and self.call_id:
                with self.lock:
                    self.sales_store.save(self.owner, self.call_id, self.meeting, self.history)

    def enable_video_mode(self) -> None:
        if not (self.video_renderer and self.clips and self.presenter and self.video_dir):
            self.send({"type": "mode", "mode": "voice",
                       "error": "Video replies are not configured on the backend (VIDEO_RENDERER)."})
            return
        self.video_mode = True
        self.video_queue = VideoReplyQueue(self.video_renderer, self.on_render_state, self.on_render_result, self.log)
        self.send({"type": "mode", "mode": "video", "renderer": self.video_renderer.label,
                   "fixture": self.video_renderer.is_fixture})
        self.log(f"video replies mode: renderer={self.video_renderer.label}")

    def on_message(self, msg: dict) -> None:
        t = msg.get("type")
        if self.nobody_yet and t not in ("hello", "ping", "bye", "interaction"):
            return
        if t == "hello":
            if getattr(self, "hello_seen", False):
                return
            self.hello_seen = True
            self.meet_brain(msg.get("avatar"))
            if self.talks and msg.get("language"):
                from .language import LANGUAGES, Tongue
                if msg["language"] in LANGUAGES:
                    self.brain.memory.tongue = Tongue(msg["language"], sure=True)  # chosen on the sheet; his first clear line in another language changes it
            self.on_hello_sales(msg)
            if self.local_name_enabled or self.brain:
                self.caller_name = display_name(msg.get("display_name"))
            if msg.get("mode") == "video" and not self.visit:
                self.enable_video_mode()
            elif msg.get("mode") == "live":
                self.enable_live_mode()
                return  # greet after the browser confirms the first painted frame
            self.local_voice_greeting()
        elif t == "mic":
            self.mic_enabled = bool(msg.get("enabled"))
            if not self.mic_enabled:
                self.vad.reset()
                # keep the VAD's sample clock aligned with ours (reset() restarts it at 0)
                self.vad.samples_seen = self.samples_in
                self.audio.clear()
                self.audio_start_sample = self.samples_in
                self.utter_start_sample = None
                self.drop_speculative()
                if self.inter:
                    self.inter.dropped()
        elif t == "playback":
            self.on_playback(msg)
        elif t == "avatar_stats":
            self.on_avatar_stats(msg)
        elif t == "live_media":
            self.on_live_media(msg)
        elif t == "live_retry":
            self.on_live_retry()
        elif t == "live_voice_only":
            self.on_live_voice_only()
        elif t == "ping":
            pass
        elif t == "sees":
            self.on_sees(msg)
        elif t == "reactions":
            if getattr(self.settings, "reactions", False) and self.reactions_id and self.brain and self.reacts is None and msg.get("v") == 1:  # only what the first message offered
                from .reactions import Reactions
                self.reacts = Reactions(self.reactions_id)
        elif t == "interaction":
            if self.offers and self.page_can is None and msg.get("v") == 2 and isinstance(msg.get("parts"), list):
                self.page_can = tuple(p for p in self.offers if p in msg["parts"])
                self.meet_page()
        elif t == "soft":
            if self.inter:
                self.inter.softened(msg)
        elif t == "measured":
            from .interaction import MOST_MEASURED, numbers_of
            if self.inter and self.settings.interaction_log and self.inter.measured < MOST_MEASURED:
                self.inter.measured += 1
                self.log("measured " + json.dumps(numbers_of(msg)))
        elif t == "bye":
            self.log(f"the page ended the call{': ' + why if (why := re.sub(r'[^A-Za-z ,.]', '', str(msg.get('reason', '')))[:60]) else ''}")
            self.closed = True
            self.ws.close()

    @property
    def nobody_yet(self) -> bool:
        """With KNOWLEDGE on only an avatar with cards and guard speaks: before the page has named one, nothing is heard and nothing is answered."""
        return self.brain_for is not None and self.brain is None

    def on_avatar_stats(self, msg: dict) -> None:
        """What the page measured of a turn: only the numbers we know, only of a turn that runs or was just interrupted, and only the last few turns."""
        n, turn = int(msg.get("turn_id", 0)), self.turn
        if not (turn and n == turn.turn_id) and n not in self.interrupted:
            return
        self.avatar_client_stats[n] = {k: msg[k] for k in AVATAR_STATS if isinstance(msg.get(k), (int, float)) and abs(msg[k]) < 1e9} | (
            {"released_by": msg["released_by"]} if msg.get("released_by") in ("frame", "timeout") else {})  # timeout: the voice did not wait for the first picture any longer
        while len(self.avatar_client_stats) > 8:
            self.avatar_client_stats.pop(next(iter(self.avatar_client_stats)))

    # ---------- Sales Nancy (flag SALES_NANCY) ----------
    @property
    def sales_active(self) -> bool:
        return self.sales_enabled and self.persona == "sales" and self.brain is None

    @property
    def pipeline(self) -> bool:
        """The calm way of taking turns and speaking whole sentences: the sales calls, and every avatar with a brain."""
        return self.settings.sales_pipeline or self.brain is not None

    def meet_brain(self, avatar) -> None:
        """The page said which avatar is called: its profile, its cards and its voice are used from now on."""
        found = self.brain_for(avatar) if self.brain_for else None
        if found is None:
            return
        self.brain, voice = found
        if getattr(self.local_stt, "takes_hints", False):
            from .remote_speech import hint_line, pack_names
            self.ear_hints = hint_line(pack_names(self.brain.packs), 160)
        if self.tts is self.local_tts:  # a voice on the GPU keeps its own way (remote_speech.py)
            self.tts = voice
        self.local_tts = voice
        self.voice_idle(0)
        self.meet_page()

    def meet_page(self) -> None:
        """Both have said what they can: the page with "interaction", and whom it calls. From now on he is answered while he still speaks."""
        if self.page_can and self.brain and self.inter is None:
            from .interaction import Interaction
            self.inter = Interaction(self, self.page_can, self.hms)
            self.tune_ear()

    def brain_turn(self, turn: Turn, text: str, shown: str = "") -> None:
        """One turn by the core: a card, a fixed sentence, or at most two guarded sentences of the language model. `shown`: what the page writes for the caller, when he did not say it."""
        from .brain import spoken
        from .costs import answered
        if self.brain_before and (self.brain_before[0].chunks_sent == 0 or self.brain_before[0].m.get("outcome") == "merged_into_next"):
            self.brain.memory = self.brain_before[1]  # he went on speaking: that answer was never heard
        self.brain_before = (turn, self.brain.memory)
        self.brain.memory = replace(self.brain.memory, free=list(self.brain.memory.free))
        said = self.decided(text)
        if self.goes_on(turn, self.brain.may_go_on(said)):
            return
        turn.llm.model = f"brain-{said.lane}" + (f"-{said.why}" if said.why else "")
        self.turn_send(turn, {"type": "caption", "speaker": "user", "text": shown or text, "final": True, "turn_id": turn.turn_id})
        if said.table:
            self.turn_send(turn, {"type": "table", **said.table, "turn_id": turn.turn_id})

        turn.whole = tuple(said.sentences)
        lane, last = ["brain-free"], [said]

        def label(named) -> None:  # the language model named a topic (BRAIN_TOPICS): a card or a fixed answer speaks
            last[0], turn.whole = named, tuple(named.sentences)
            lane[0] = f"brain-topic-{named.lane}" + (f"-{named.why}" if named.why else "")
            if named.table:
                self.turn_send(turn, {"type": "table", **named.table, "turn_id": turn.turn_id})

        def sentences():
            if said.sentences:
                yield from said.sentences
                return
            if not turn.committed.is_set() and turn.cancel.wait(max(0.0, turn.m.get("speech_end", 0.0) + ASK_PAUSE_S - now())):
                return  # he goes on
            turn.m["llm_request"] = now()
            try:
                answer = self.brain.free(text, self.llm.stream(self.with_hint(self.brain.messages(text)), turn.cancel, turn.llm), label)
                if self.sight and self.sight.on:
                    answer = self.without_judging(answer)
                # Not in a video call: the face needs the sound of 1.12 s before it draws, so a lead alone only made it wait for the next sentence, up to 2.7 s (30 December 2026)
                yield from answer if self.live_avatar else self._with_lead(turn, text, answer)
            except LLMError as e:
                self.log(f"brain: the language model did not answer ({str(e)[:80]})")
                turn.m["llm_failed"] = True
                turn.whole = (self.brain.failed(),)
                yield turn.whole[0]
            finally:
                turn.llm.model = lane[0]
        self.speak_stream(turn, None, sentences=sentences(), spoken=spoken)
        if turn.chunks_sent and turn.m.get("outcome") != "merged_into_next":
            for group, what in answered(self.brain, last[0], text, "llm_failed" in turn.m):
                self.asked[group][what] += 1

    # ---------- what the visitor's own browser sees of him (SEES=1, seeing.py)
    def decided(self, text: str):
        """The answer of the core. Before it: a yes to what the avatar asked because of a sign, and "can you see me?"."""
        if self.sight is None:
            return self.brain.decide(text)
        from .brain import Said
        from .seeing import shorter
        meant = self.sight.meant(text)
        fixed = meant if isinstance(meant, tuple) else self.sight.answer(text)
        if fixed:
            return Said("fixed", tuple(self.own(s) for s in fixed), why="sees")
        said = self.brain.decide(meant)
        if said.lane == "talk" and len(said.sentences) > 2 and self.sight.busy():
            said = replace(said, sentences=shorter(said.sentences))
        return said

    def with_hint(self, messages: list[dict]) -> list[dict]:
        hint = self.sight.hint() if self.sight else ""
        return [{**messages[0], "content": messages[0]["content"] + hint}, *messages[1:]] if hint else messages

    def without_judging(self, answer):
        """The language model knows the hint, so a sentence about how the caller looks or feels is left out. Nothing left: the usual word for "I do not know"."""
        from .seeing import judges
        said = False
        try:
            for sentence in answer:
                if not judges(sentence):
                    said = True
                    yield sentence
        finally:
            answer.close()
        if not said:
            yield self.brain.without_model()

    def can_reword(self) -> bool:
        """Is there another wording of the last answer? Tried on a copy of what the core knows."""
        before = self.brain.memory
        self.brain.memory = replace(before, free=list(before.free))
        try:
            return self.brain.reworded("Can you say that in other words?") is not None
        finally:
            self.brain.memory = before

    def on_sees(self, msg: dict) -> None:
        """A few words of the page about the moment. They may make the avatar wait, or say one sentence; they never change what is true."""
        if self.sight is None or self.brain is None or self.awaiting_live or self.leaving or not self.sight.take(msg):
            return
        if self.reacts and self.turn is None:  # nobody speaks: his smile or his nod is answered
            self.react(lambda r: r.sees(self.sight.has, self.turn_seq, self.line_samples))
        with self.lock:
            turn = self.turn
            speaking = turn is not None and "playback_started" in turn.m and not turn.cancel.is_set()
            if turn is not None and (not speaking or turn.fallback in ("local_greeting", "local_goodbye")):
                return  # an answer is on its way, or the welcome sounds
            last = self.nancy_text.strip()
            what = self.sight.next(speaking=speaking, quiet_s=0.0 if speaking else now() - self.spoke_until, asks=bool(self.brain.memory.offer) and last.endswith("?"),
                                   can_reword=self.can_reword, caller_speaks=self.utter_start_sample is not None, spoke_s=now() - self.voice_until)
            if what is None:
                return
            kind, line = what
            if kind == "finish":
                if not turn.wrap.is_set():
                    self.log(f"turn {turn.turn_id} ends after this sentence: a hint of the page")  # not which one: see seeing.py
                self.finish_sentence(turn)
                return
            self.turn_seq += 1
            turn = self.turn = Turn(self.turn_seq, user_text=line if kind == "word" else "", fallback=None if kind == "word" else "sees")
            turn.m["ear_done"] = now()
        if kind == "word":
            self.set_state("thinking")

        def speak() -> None:
            try:
                if kind == "word":
                    self.brain_turn(turn, line, "(You nodded: yes.)" if line == "Yes." else "(You shook your head: no.)")
                else:
                    self.speak_stream(turn, None, fixed_reply=line)
            except Exception as exc:  # noqa: BLE001 - a small courtesy must never break the call
                self.log(f"a word of its own accord failed: {type(exc).__name__}")
                with self.lock:
                    if self.turn is turn:
                        self.turn = None
                        self.set_state("listening")
        threading.Thread(target=speak, daemon=True).start()

    def react(self, choose) -> None:
        """To the page, and to the face server if that one can choose its listening picture by them. Nothing waits for it, and a fault in it never costs an answer."""
        if self.inter and not self.inter.chooses():
            self.reacts = None
            return
        try:
            reactions = choose(self.reacts)
        except Exception as exc:  # noqa: BLE001
            self.log(f"reactions are off for this call: {type(exc).__name__}: {exc}")
            self.reacts = None
            return
        self.show(reactions)

    def show(self, reactions: list[dict]) -> None:
        """Reactions, or with UAV_INTERACTION also {"type": "reaction_off"}: to the page, and the one for a listening face to the face server too."""
        for one in reactions:
            self.send({"type": "reaction", **one})
        listens = next((r for r in reactions if r.get("phase") in ("listening", "thinking")), None)
        if listens and getattr(self.avatar, "can_react", False):
            self.avatar.react(listens)

    def _with_lead(self, turn: Turn, text: str, answer):
        """The sentences of the language model, and before them a short word if the first one is late."""
        came: queue.Queue = queue.Queue()

        def pull() -> None:
            try:
                for sentence in answer:
                    if turn.cancel.is_set():
                        break
                    came.put(sentence)
                came.put(None)
            except BaseException as e:  # noqa: BLE001 - raised again below, where the turn is
                came.put(e)
            finally:
                answer.close()

        threading.Thread(target=pull, daemon=True).start()
        try:
            one = came.get(timeout=max(LEAD_ASKED_S, turn.m.get("speech_end", now()) + LEAD_AFTER_S - now()))
        except queue.Empty:
            if lead := self.brain.lead(text):
                yield lead
            one = came.get()
        while one is not None:
            if isinstance(one, BaseException):
                raise one
            yield one
            one = came.get()

    def on_hello_sales(self, msg: dict) -> None:
        p = msg.get("persona")
        if isinstance(p, str) and p in sales_mod.PERSONAS:
            self.persona = p
        if not self.sales_active or self.sales_store is None:
            return
        cid = msg.get("call_id")
        if not sales_mod.SalesSessionStore.valid_call_id(cid):
            return
        self.call_id = cid
        hit = self.sales_store.resume(self.owner, cid)
        if hit is None:
            return
        with self.lock:  # same call reconnected: keep its meeting state and memory; old connection's events go stale
            tracker, history = hit
            self.meeting = tracker
            self.meeting_epoch = tracker.new_epoch()
            tracker.resumed = True
            self.history = history[-2 * HISTORY_TURNS:]
        self.log(f"sales: call resumed (stage={tracker.stage}, {len(self.history)} history messages)")

    @property
    def local_name_enabled(self) -> bool:
        if self.sales_active and self.settings.llm_provider == "groq-sales":
            return True  # the hosted site runs the same Sales pipeline (owner, 2026-12-22)
        return (self.sales_active and self.settings.deploy_mode == "local"
                and self.settings.host in ("localhost", "127.0.0.1")
                and self.settings.llm_provider in ("sales-pilot-local", "groq-sales-local", "groq"))

    @property
    def local_voice_knowledge(self) -> bool:
        return not self.video_mode and (self.live_avatar is None
                or bool((self.live_avatar.hello or {}).get("fake")))

    def local_voice_greeting(self) -> None:
        if not (self.local_name_enabled or self.brain) or self.greeting_started:
            return
        self.greeting_started = True
        if self.meeting.resumed:
            return  # a reconnected call continues; no second welcome
        from .sales_flow import OPENINGS
        line = self.brain.profile.welcome(self.caller_name) if self.brain else (f"Hi {self.caller_name}, and welcome! I'm Nancy, UBOSS's AI sales avatar. How can I help you today?"
                if self.caller_name else self.flow.pick(OPENINGS))
        with self.lock:
            if self.closed or self.turn is not None:
                if self.visit:
                    self.visit.begin(self)  # the visitor spoke first
                return
            self.turn_seq += 1
            turn = Turn(self.turn_seq, fallback="local_greeting")
            turn.said_text = line
            self.turn = turn
        self.introduced = True
        def greet():
            try:
                self.speak_stream(turn, None, fixed_reply=line)
            except Exception as exc:
                self.log(f"local greeting unavailable: {type(exc).__name__}")
                if self.visit:
                    self.visit.begin(self)
                with self.lock:
                    if self.turn is turn:
                        self.turn = None
                        self.set_state("listening")
        threading.Thread(target=greet, daemon=True).start()

    def finish_sentence(self, turn: Turn) -> None:
        """The sentence that sounds now is said to its end; those after it are left out."""
        with self.lock:
            if not turn.wrap.is_set():
                turn.wrap.set()
                self.send({"type": "finish", "turn_id": turn.turn_id})

    # ---------- the end of a public call (visitors.py) ----------
    def say_goodbye(self, hurry: bool) -> bool:
        """Once, near the end. The sentence that is being said is finished first, and a visitor who speaks may finish too, unless there is no
        more time (`hurry`). False: not yet, ask again. From the goodbye on nobody is listened to any more."""
        with self.lock:
            turn = self.turn
            if turn is not None and turn.committed.is_set() and not turn.cancel.is_set():
                self.finish_sentence(turn)
                if turn.chunks_sent or not hurry:
                    return False
            if turn is None and self.utter_start_sample is not None and not hurry:
                return False
            self.leaving = True
            self.drop_speculative()
            self.cancel_turn(notify=True, reason="goodbye")  # only an answer of which nothing was heard yet
            self._reset_capture()
            self.turn_seq += 1
            turn = self.turn = Turn(self.turn_seq, fallback="local_goodbye")
        self.send({"type": "goodbye"})
        line = self.brain.profile.goodbye if self.brain else "Thank you for calling. Goodbye."

        def speak() -> None:
            try:
                self.speak_stream(turn, None, fixed_reply=line)
                if not turn.chunks_sent:
                    self.goodbye_done = True
            except Exception as exc:  # noqa: BLE001 - the call ends by its clock anyway
                self.log(f"goodbye unavailable: {type(exc).__name__}")
                self.goodbye_done = True
        threading.Thread(target=speak, daemon=True).start()
        return True

    def finish_call(self, code: int, reason: str) -> None:
        """The call ends by itself. The line is read on until the browser has answered, so that the reason reaches it."""
        self.leaving = True
        self.log(f"call finished: {reason}")
        self.ws.close(code, reason)

    def _local_router(self):
        if getattr(self, "_router_llm", None) is None:
            from .llm import OllamaChat
            self._router_llm = OllamaChat(self.settings.sales_router_url, self.settings.sales_router_model, timeout_s=1.5)
        return self._router_llm

    def system_prompt(self, user_text: str) -> str:
        """The one system message of this turn. Flag off or another persona: the unchanged default."""
        video = VIDEO_MODE_RULE if self.video_mode else ""
        if not self.sales_active:
            return SYSTEM_PROMPT + video
        m = self.meeting
        stage = m.preview(user_text)
        pacing = ""
        facts = None
        if (self.pipeline and self.local_voice_knowledge):
            pacing = (
                " Answer the latest question first in a short, complete sentence, about five to eight words."
                " Make this a useful, direct answer, not a filler or a fragment. Add at most one brief"
                " sentence, and only if helpful. Preserve negations. General definitions are not product claims."
                " Sound warm and friendly, never curt."
            )
            from .sales_kb import context
            previous = next((message["content"] for message in reversed(self.history)
                             if message["role"] == "user"), "")
            facts = context(user_text, previous)
        return (sales_mod.PERSONA + LANGUAGE_RULES + EMOTION_RULES + video + pacing + "\n"
                + sales_mod.sales_context(enabled=True, persona="sales", stage=stage,
                                          offer_cut=m.offer_cut, resumed=m.resumed, facts=facts,
                                          introduced=self.introduced))

    def _say_fresh(self, turn: Turn, core: str) -> str:
        """A reviewed line, but never twice in one call: deeper on an overview, acknowledged otherwise."""
        from .sales_flow import citation, fresh
        reply, canon, topic = fresh(self.flow, core, stage=self.meeting.stage)
        if reply != core:
            turn.llm.reply_source = citation(canon) or turn.llm.reply_source
        turn.said_core, turn.said_topic, turn.said_text = canon, topic, reply
        return reply

    def _sales_user(self, turn: Turn) -> None:
        """The visitor's utterance entered the history: its meeting signal now counts."""
        if self.sales_active and turn.user_text and not turn.fallback:
            self.meeting.commit_user((self.meeting_epoch, turn.turn_id), turn.user_text)

    def _sales_heard(self, turn: Turn, text: str, complete: bool) -> None:
        if not self.sales_active or turn.fallback:
            return
        ev = (self.meeting_epoch, turn.turn_id)
        (self.meeting.commit_heard if complete else self.meeting.commit_cut)(ev, text)

    def on_playback(self, msg: dict) -> None:
        ev = msg.get("event")
        cut = self.interrupted.get(msg.get("turn_id"))
        if cut is not None:
            if ev == "stopped":
                self.interrupted.pop(cut.turn_id, None)
                cut.m["client_stopped"] = now()
                cut.m["discarded_chunks"] = msg.get("discarded_chunks")
                cut.m["client_stop_ms"] = msg.get("stop_ms")
                self.finish_metrics(cut)
            return
        with self.lock:
            turn = self.turn
            if not turn or msg.get("turn_id") != turn.turn_id:
                return
            if ev == "started" and "playback_started" not in turn.m:
                turn.m["playback_started"] = now()
                self.taken_back = 0
                self.tune_ear()
                if "first_audio_sent" in turn.m:
                    self.ways = [*self.ways[-2:], now() - turn.m["first_audio_sent"]]
                if turn.video:
                    self.set_state("speaking")
                turn.m["client_wait_ms"] = float(msg.get("wait_ms") or 0)
                turn.m["output_latency_ms"] = float(msg.get("output_latency_ms") or 0)
                if turn.said_core:
                    self.flow.heard(turn.said_core, turn.said_topic or None)
                if turn.said_text:
                    self.flow.last = turn.said_text
            elif ev == "ended" and turn.audio_done:
                if turn.wrap.is_set():
                    self.avatar.cancel(turn.turn_id)  # no pictures of sentences that were left out
                turn.m["playback_ended"] = now()
                if turn.reply_full and not turn.said_text:
                    self.flow.last = turn.reply_full  # a generated reply, for "can you repeat that?"
                if self.sales_active and not turn.video and not turn.fallback:
                    self.remember(turn.user_text, turn.reply_full)
                    self._sales_user(turn)
                self._sales_heard(turn, turn.reply_full or turn.m.get("reply_text", ""), complete=True)
                for k in ("gap_ms", "gap_count", "gap_max_ms"):
                    if msg.get(k) is not None:
                        turn.m["playback_" + k] = msg.get(k)
                self.finish_metrics(turn)
                self.turn = None
                self.set_state("listening")
                if turn.fallback == "local_goodbye":
                    self.goodbye_done = True

    def on_audio(self, payload: bytes) -> None:
        self.line_samples += len(payload) // 2
        if not self.mic_enabled or self.awaiting_live or self.leaving or self.nobody_yet:
            return
        t_recv = now()
        pcm = np.frombuffer(payload, dtype="<i2").astype(np.float32) / 32768.0
        self.samples_in += len(pcm)
        self.sample_clock.append((self.samples_in, t_recv))
        self.audio.append(pcm)
        # Bound the buffer to the pre-roll while nobody is speaking.
        if self.utter_start_sample is None:
            total = sum(len(a) for a in self.audio)
            while self.audio and total - len(self.audio[0]) >= PRE_ROLL_S * 16000:
                total -= len(self.audio[0])
                self.audio_start_sample += len(self.audio.popleft())
        for ev in self.vad.feed(pcm):
            if ev.kind == "speech_start":
                self.on_speech_start(ev.sample)
            elif ev.kind == "speech_end":
                self.on_speech_end(ev.sample, ev.voiced_ms, ev.level_db)
            elif ev.kind == "speech_pause":
                self.on_speech_pause(ev.sample, ev.voiced_ms, ev.level_db)
            elif ev.kind == "speech_resume":
                self.drop_speculative()
                if self.inter:
                    self.inter.goes_on(ev.sample)
        if self.inter:
            self.inter.sound(pcm)
        hold = self.barge_hold  # once: other threads put it back to None
        if hold and self.brain and self.vad.silent_run >= GLANCE_AFTER and self.glanced != self.vad.last_voiced_end and not (self.inter and self.inter.quick):
            self.glanced = self.vad.last_voiced_end
            if self.glanced - hold[1] < GLANCE_MOST_S * 16000:
                threading.Thread(target=self._glance, args=(hold[0],), daemon=True).start()
        self.hear_ahead()

    def hear_ahead(self) -> None:
        """The ear at the GPU gets his words while he still says them (remote_speech.py)."""
        start = self.utter_start_sample
        if start is None or not getattr(self.stt, "takes_ahead", False):
            return
        begun = max(self.sent_ahead, start)
        if self.samples_in - begun >= 1600:  # a tenth of a second
            sound = np.concatenate(list(self.audio))[begun - self.audio_start_sample:]
            if self.stt.ahead(start, (np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes()):
                self.sent_ahead = begun + len(sound)

    def voice_idle(self, seconds: float) -> None:
        """Sentences are laid ready beside the call (voices.py) only while the avatar speaks, so that they never slow down an answer."""
        if self.brain and hasattr(self.local_tts, "release"):
            self.local_tts.release(self, seconds) if seconds and not self.closed else self.local_tts.hold(self)

    def draw_ahead(self) -> None:
        """While the caller speaks the face server has nothing to draw, so it draws the beginning of one more card that lies ready here. Only where it keeps them."""
        face, voice = self.avatar, self.local_tts
        if not (self.brain and getattr(face, "can_keep", False) and hasattr(voice, "kept")):
            return
        with voice.lock:
            text, small = next(((t, s) for t, s in voice.kept.items() if t not in self.drawn and len(s) >= 28 * 960), (None, None))
        if text is not None:
            self.drawn.add(text)
            threading.Thread(target=lambda: face.draw_ahead(face.name_of(voice.voice, text, small), small.astype(np.float32) / 32767), daemon=True, name="draw-ahead").start()

    def on_speech_start(self, sample: int) -> None:
        self.voice_idle(0)
        self.draw_ahead()
        self.lines_begun += 1
        self.utter_start_sample = max(self.audio_start_sample, sample - int(PRE_ROLL_S * 16000))
        with self.lock:
            turn = self.turn
            unheard = self.unheard()  # he goes on: the answer is taken back at once, and both parts become one question
            self.taken_back += unheard
            self.onset_near_nancy = self.state == "speaking" and not unheard or now() - self.spoke_until < ECHO_WINDOW_S
            # The welcome counts from its first moment: at call start the caller's "hello", a noise or an
            # echo canceller that has not settled yet used to cut it off before a word was heard.
            audible = (turn is not None and self.pipeline and not self.video_mode and not unheard
                       and (self.state == "speaking" or turn.fallback == "local_greeting"))
            if audible:
                self.barge_hold = (turn, sample)
        if self.inter and not audible:
            self.inter.starts(sample, turn)  # before the answer that nobody heard is taken back
        if turn is not None:
            self.barge_onset_t = self.time_of_sample(sample)
            if audible and self.inter and self.inter.quick:
                self.inter.hush(turn)  # the rolling ear looks at it from its first words on (Interaction.over_answer)
            elif audible:
                # Nancy is talking: "mm-hmm", a cough or her own echo must not cut her off. She stops once the
                # caller keeps talking (_confirm_barge) or a short sound turns out to be words (_short_barge).
                timer = threading.Timer(max(0.05, BARGE_CONFIRM_S - (now() - self.barge_onset_t)),
                                        self._confirm_barge, args=(turn, sample))
                timer.daemon = True
                timer.start()
            else:
                self.cancel_turn(notify=True, reason="barge_in")
        if not audible:
            self.avatar_presence("listening")
        self.send({"type": "vad", "event": "speech_start"})

    def _glance(self, turn: Turn) -> bool:
        """A quick look at the sound so far, only for "stop", "wait" and "no": they stop him without waiting for the end of the line. Everything else is decided as before."""
        look, start = getattr(self.stt, "glance", None), self.utter_start_sample
        if look is None or start is None or turn.fallback == "local_greeting" or "playback_started" not in turn.m:
            return False
        try:
            text, sure = look(self.utterance(start, self.samples_in))
        except Exception as e:  # noqa: BLE001 - a check must never break the call
            self.log(f"turn {turn.turn_id} glance failed: {type(e).__name__}")
            return False
        if sure < (GLANCE_STOP_LOGPROB if _STOP_CLEAR.match(text) else GLANCE_LOGPROB) or not _STOP_NOW.match(text) or self.repeats(text) or self.is_echo(text):
            return False
        with self.lock:
            if self.turn is not turn or turn.cancel.is_set():
                return True
            self.barge_hold = None
            self.log(f"turn {turn.turn_id} a word to stop, at a glance: sure {sure:.2f}")
            self.cancel_turn(notify=True, reason="barge_in")
        return True

    def _confirm_barge(self, turn: Turn, sample: int) -> None:
        """Still sound after BARGE_CONFIRM_S. Jarvis and Nancy first listen whether there are words in it: noise alone never stops them,
        "stop" does at once, and for other words they finish their sentence. Without a brain (Sales): a real interruption, she stops."""
        upto = self.samples_in  # the usual look hears what it always heard, a glance only comes before it
        if self.brain and hasattr(self.stt, "glance") and turn.fallback != "local_greeting":
            if self.barge_hold != (turn, sample) or self._glance(turn):
                return
            time.sleep(GLANCE_AFTER * 0.032)  # a word that ends just now is looked at first
        while True:
            with self.lock:
                if self.barge_hold != (turn, sample) or turn.fallback == "local_greeting":
                    return  # already being checked, or the welcome: never cut off by sound alone
                start = self.utter_start_sample
                if start is None or self.turn is not turn:
                    self.barge_hold = None
                    return
                if not self.brain:
                    self.barge_hold = None
                    break
            try:
                text, sound = self._listen(turn, self.utterance(max(start, upto - LOOK_AT_S * 16000), upto))
            except ValueError:  # the line ended in this moment: _short_barge has it
                return
            with self.lock:
                if self.barge_hold != (turn, sample) or self.turn is not turn:
                    return
                if not sound and (_STOP_NOW.match(text) or "playback_started" not in turn.m):
                    self.barge_hold = None
                    break
                if not sound and len(text.split()) > 1 and not self.repeats(text):
                    self.finish_sentence(turn)
                    return  # the rest of the line comes with its end (_short_barge)
            time.sleep(LOOK_AGAIN_S)
            upto = self.samples_in
        self.cancel_turn(notify=True, reason="barge_in")

    def _listen(self, turn: Turn, utter: np.ndarray) -> tuple[str, str]:
        """The words in a sound that came while she spoke, and why they are no reason to stop ("" = the caller said something)."""
        tr = Transcript("")
        if len(utter) > 1600:
            try:
                tr = self.stt.transcribe((np.clip(utter, -1, 1) * 32767).astype("<i2").tobytes(), 16000)
            except Exception as e:  # a check must never break the call
                self.log(f"turn {turn.turn_id} barge check failed: {type(e).__name__}")
        text = tr.text
        if self.talks:
            from . import language
            text = language.latin(text)
        text = " ".join(_NOT_SAID.sub(" ", text).split())
        reason = tr.unusable_reason()
        said = (turn.said_text or " ".join(turn.spoken_text)).strip()
        unsure = self.brain and (tr.avg_logprob < SURE_LOGPROB or self.is_noise(tr))
        if reason in ("empty", "no_speech", "repetitive", "non_latin_script") or not any(c.isalnum() for c in text):
            why = "sound"
        elif (reason == "low_confidence" or unsure) and not _STOP_WORD.search(text):
            why = "unsure"
        elif self.is_echo(text):
            why = "echo"
        elif _BACKCHANNEL.match(text) and not (said.endswith("?") and _ANSWER_WORD.search(text)):
            why = "backchannel"
        elif self.brain and _SOUND_ONLY.match(text):
            why = "sound"
        else:
            why = ""
        # never the words themselves: this goes into the log of the server
        self.log(f"turn {turn.turn_id} sound over the answer: {len(utter) / 16000:.1f} s, {len(text.split())} words, "
                 f"sure {tr.avg_logprob:.2f}, no speech {tr.no_speech_prob:.2f} -> {why or 'words'}")
        return text, why

    def _short_barge(self, turn: Turn, utter: np.ndarray, t_end: float, voiced_ms: int,
                     level_db: float | None) -> None:
        """A sound while Nancy spoke has ended. "Mm-hmm", a cough or her own echo: she keeps talking.
        Words ("Stop", "What?", "Wait"): she stops, and the caller's line is a new turn."""
        with self.lock:
            current = self.turn is turn
        if not current:  # she had already finished: an ordinary turn
            self.start_turn(utter, t_end, voiced_ms, level_db=level_db)
            return
        text, sound = self._listen(turn, utter)
        greeting = turn.fallback == "local_greeting"
        if self.inter and self.inter.quick:
            self.inter.over_ended(turn, text, sound, (utter, t_end, voiced_ms, level_db))
            return
        if greeting and not sound and not _GREETING_ONLY.match(text):
            # Words over the welcome ("I want to know about UCXO"): she finishes it, a few seconds, then
            # answers them, as a person would.
            turn.m["words_over_welcome"] = True
            self._answer_after(turn, (utter, t_end, voiced_ms, level_db), 15)
            return
        if sound or greeting:
            turn.m["barge_ignored"] = turn.m.get("barge_ignored", 0) + 1
            self.barge_onset_t = None
            self.log(f"turn {turn.turn_id} kept talking over a short {'backchannel' if sound == 'backchannel' else 'sound'}")
            return
        if self.brain and "playback_started" in turn.m and not _STOP_NOW.match(text):
            turn.m["words_over_answer"] = True
            self.finish_sentence(turn)
            self._answer_after(turn, (utter, t_end, voiced_ms, level_db), FINISH_S)
            return
        with self.lock:
            current = self.turn is turn
        if current:
            self.cancel_turn(notify=True, reason="barge_in")
        self.start_turn(utter, t_end, voiced_ms, level_db=level_db)

    def _answer_after(self, turn: Turn, line: tuple, seconds: float) -> None:
        """The caller's line is answered when what she says now is over. Several lines meanwhile are one question."""
        with self.lock:
            self.said_over.append(line)
            if len(self.said_over) > 1:
                return  # the first of them waits for all
        deadline = now() + seconds
        while now() < deadline and self.turn is turn and not self.closed:
            time.sleep(0.05)
        if self.turn is turn:
            self.cancel_turn(notify=True, reason="barge_in")
        with self.lock:
            lines, self.said_over = self.said_over, []
            gap = np.zeros(int(0.2 * 16000), dtype=np.float32)
            utter = np.concatenate([x for one in lines for x in (gap, one[0].astype(np.float32, copy=False))][1:])
            voiced_ms = sum(one[2] for one in lines)
            if self.utter_start_sample is not None or self.turn is not None:  # the caller speaks on: one question with what comes now
                self.carry_audio = (utter[-int(MAX_CARRY_S * 16000):], voiced_ms)
                return
        self.start_turn(utter, lines[-1][1], voiced_ms, level_db=lines[-1][3])

    @property
    def talks(self) -> bool:
        """He may speak another language than English (the part "languages" of UAV_INTERACTION). This part needs no page that knows it: an old one, which has not answered the offer, shows
        the answer as text like any other. Without a voice for the language it is silent there and does not say why; that lasts until the page is loaded again, page and server come together."""
        return self.brain is not None and "languages" in self.settings.interaction

    def own(self, line: str) -> str:
        """A fixed English sentence of the call, as it is said to this person: in his language, when he may choose it (UAV_INTERACTION)."""
        return self.brain.say(line) if self.brain and self.settings.interaction else line

    def heard_as(self, turn: Turn, tr: Transcript) -> str:
        """Notes in which language the line was. -> its words in Latin letters, for the rules of the call that look for "stop", his echo and so on"""
        if not self.talks:
            return tr.text
        from . import language
        turn.language = tr.language or language.kind(tr.text)[:2] or self.brain.tongue
        turn.m["language"] = turn.language
        return language.latin(tr.text)

    def is_noise(self, tr: Transcript) -> bool:
        """An unsure line that is a noise and not a caller to be asked again. The small ear of this server also doubts then that there is
        speech at all; the large one at the GPU always reports 0 for that, but it is hardly ever unsure of a real line."""
        if tr.avg_logprob < SURE_LOGPROB:
            return tr.no_speech_prob > 0.3 or self.stt is not self.local_stt
        return tr.avg_logprob < -0.5 and tr.no_speech_prob > 0.4

    def is_far(self, turn: Turn) -> bool:
        """Much quieter than the caller's own voice so far: somebody else in the room, a television. Said again at once, it counts."""
        own = self.vad.speaker_db
        if own is None or turn.level_db is None or turn.carry is not None or turn.level_db > own - FAR_DB or now() - self.far_t < FAR_AGAIN_S:
            return False
        self.far_t = now()
        return True

    def repeats(self, text: str) -> bool:
        """It begins with three words in a row that she has just said (the first may be cut). While a line goes on, this may be her echo:
        that is decided at its end. Not the whole line: a question often names the same product."""
        words = lambda t: re.findall(r"[a-z0-9']+", t.lower())  # noqa: E731
        said, heard = words(self.nancy_text), words(text)[:4]
        return bool({tuple(said[i:i + 3]) for i in range(len(said) - 2)} & {tuple(heard[i:i + 3]) for i in range(len(heard) - 2)})

    def is_echo(self, text: str) -> bool:
        """The caller's line repeats what Nancy just said: her voice leaked from the speakers into the mic."""
        said = re.findall(r"[a-z0-9']+", self.nancy_text.lower())
        heard = re.findall(r"[a-z0-9']+", text.lower())
        if len(heard) < 3 or len(said) < 2:
            return False
        pairs = set(zip(said, said[1:]))
        heard_pairs = list(zip(heard, heard[1:]))
        return sum(p in pairs for p in heard_pairs) >= 0.75 * len(heard_pairs)

    def utterance(self, start: int, sample: int) -> np.ndarray:
        audio = np.concatenate(list(self.audio)) if self.audio else np.zeros(0, dtype=np.float32)
        a0 = start - self.audio_start_sample
        a1 = sample - self.audio_start_sample + int(0.15 * 16000)
        return audio[max(0, a0):max(0, a1)]

    def on_speech_pause(self, sample: int, voiced_ms: int = 0, level_db: float | None = None) -> None:
        """Short pause inside speech: prepare the reply now; it is released only if the endpoint follows."""
        start = self.utter_start_sample
        if start is None or self.video_mode:
            return
        self.line_end = self.line_samples - (self.samples_in - sample)
        if self.inter:
            self.inter.pause(sample)
        with self.lock:
            if self.turn is not None:
                return
        self.start_turn(self.utterance(start, sample), self.time_of_sample(sample), voiced_ms, spec_sample=sample,
                        level_db=level_db)

    def drop_speculative(self) -> None:
        """The caller spoke again (or muted) before the endpoint: drop the speculative turn silently."""
        with self.lock:
            turn = self.turn
            if turn is None or turn.committed.is_set():
                return
            turn.cancel.set()
            self.turn = None
            self.avatar.cancel(turn.turn_id)
            if turn.carry is not None and self.carry_audio is None:
                self.carry_audio = turn.carry
            self.spec_dropped += 1
        self.log(f"turn {turn.turn_id} speculative: dropped (caller kept talking)")

    def commit(self, turn: Turn) -> None:
        self.log(f"turn {turn.turn_id} speculative: committed at endpoint")
        with self.lock:
            turn.m["endpointed"] = now()
            turn.m["spec_lead_ms"] = round((turn.m["endpointed"] - turn.m["spec_started"]) * 1000, 1)
            held, turn.held = turn.held, []
            if self.state == "listening" and not turn.more:  # else the page would show thinking, listening, thinking
                self.set_state("thinking")
            for obj in held:
                self.send(obj)
            turn.committed.set()
            if self.inter and turn.m.get("line_over"):
                self.inter.ends(turn.line[1], turn.user_text)

    def on_speech_end(self, sample: int, voiced_ms: int = 0, level_db: float | None = None) -> None:
        self.voice_idle(0)
        start = self.utter_start_sample
        self.utter_start_sample = None
        if start is None:
            return
        self.voice_until = now()
        self.line_end = self.line_samples - (self.samples_in - sample)
        with self.lock:
            hold, self.barge_hold = self.barge_hold, None
            spec = self.turn if (self.turn is not None and not self.turn.committed.is_set()) else None
            busy = self.turn if (self.turn is not None and self.turn.committed.is_set()
                                 and not self.turn.cancel.is_set()) else None
        if spec is not None and spec.spec_sample != sample:
            self.drop_speculative()
            spec = None
        if spec is None:
            utter = self.utterance(start, sample)
        # Keep only the tail as the next pre-roll.
        self.audio.clear()
        self.audio_start_sample = self.samples_in
        self.send({"type": "vad", "event": "speech_end"})
        if spec is not None:
            self.commit(spec)
            return
        t_speech_end = self.time_of_sample(sample)
        if hold is not None or busy is not None:
            # A short sound while Nancy was talking: check it before cutting her off.
            threading.Thread(target=self._short_barge, args=(busy or hold[0], utter, t_speech_end, voiced_ms, level_db),
                             daemon=True).start()
            return
        self.start_turn(utter, t_speech_end, voiced_ms, level_db=level_db)

    # ---------- turns ----------
    def start_turn(self, utter: np.ndarray, t_speech_end: float, voiced_ms: int = 0,
                   spec_sample: int | None = None, level_db: float | None = None) -> None:
        with self.lock:
            if self.leaving or self.closed:  # nobody is there any more
                return
            self.turn_seq += 1
            turn = Turn(self.turn_seq)
            turn.spec_sample = spec_sample
            turn.line = self.lines_begun, self.line_end
            own_s = len(utter) / 16000
            carry, self.carry_audio = self.carry_audio, None
            turn.carry = carry
            if carry is not None:
                gap = np.zeros(int(0.2 * 16000), dtype=np.float32)
                utter = np.concatenate([carry[0], gap, utter.astype(np.float32, copy=False)])
                voiced_ms += carry[1]
                turn.m["merged_s"] = round(len(carry[0]) / 16000, 2)
            turn.utter, turn.voiced_ms = utter, voiced_ms
            turn.level_db, turn.near_nancy = level_db, self.onset_near_nancy
            turn.m["level_db"] = level_db
            turn.m.update(speech_end=t_speech_end, endpointed=now(), utter_s=own_s, voiced_ms=voiced_ms)
            if spec_sample is not None:
                turn.m["spec_started"] = turn.m["endpointed"]
                turn.committed.clear()
            self.turn = turn
        if spec_sample is None:
            self.set_state("thinking")
        if self.video_mode:
            self.reply_state(turn, "transcribing")
        threading.Thread(target=self.run_turn, args=(turn, utter), daemon=True).start()

    def cancel_turn(self, notify: bool, reason: str = "") -> None:
        with self.lock:
            turn = self.turn
            if not turn:
                return
            turn.cancel.set()
            self.turn = None
            self.avatar.cancel(turn.turn_id)
            if turn.render_job and self.video_queue:
                turn.m["render_cancel"] = self.video_queue.cancel(turn.turn_id)
            if turn.render_job:
                pass  # the reply was complete: neither carried into the next turn nor remembered (never seen)
            elif (reason == "barge_in" and turn.utter is not None
                  and (turn.chunks_sent == 0 or "playback_started" not in turn.m
                       or (not self.pipeline
                           and now() - turn.m["playback_started"] < MERGE_WITHIN_S))):
                # Before audible playback, preserve a thought split by an early endpoint.
                # Once local Nancy is audible, the next utterance is a fresh interruption.
                self.carry_audio = (turn.utter[-int(MAX_CARRY_S * 16000):], turn.voiced_ms)
                turn.m["outcome"] = "merged_into_next"
            elif self.inter and self.inter.stop:
                self.inter.cut(turn)
            elif turn.spoken_text:
                if not turn.fallback:
                    # Sent chunks are not proof of the words the buyer heard.
                    self.remember(turn.user_text, "[Reply interrupted; delivery uncertain.]"
                                  if self.sales_active else " ".join(turn.spoken_text) + " …")
                    self._sales_user(turn)
                    if "playback_started" in turn.m:
                        self._sales_heard(turn, " ".join(turn.spoken_text), complete=False)
            self.log(f"turn {turn.turn_id} cancel: reason={reason or '-'} outcome={turn.m.get('outcome', '-')} "
                     f"chunks={turn.chunks_sent} heard={'playback_started' in turn.m} "
                     f"carry={'yes' if self.carry_audio is not None else 'no'}")
            if notify:
                turn.m["interrupt_sent"] = now()
                turn.m["barge_onset"] = self.barge_onset_t or turn.m["interrupt_sent"]
                turn.m["interrupted"] = reason
                # Keep the cancelled turn reachable for the client's "stopped" report.
                self.interrupted[turn.turn_id] = turn
        if notify:
            self.send({"type": "interrupt", "turn_id": turn.turn_id, "reason": reason})
            self.set_state("listening")
            if turn.chunks_sent == 0 and not turn.delivered:
                self.interrupted.pop(turn.turn_id, None)
                self.finish_metrics(turn)

    def head_start(self) -> float:
        """How much earlier an answer may leave although the caller could go on. With a live face it is heard 1.6 to 2 s after it is sent; whoever goes on before that
        is caught (on_speech_start) and both parts become one question. So the silence that he has is counted until he hears something, not until it is sent."""
        return max(0.0, min(self.ways) - CAUGHT_S) if self.ways else 0.0

    def goes_on(self, turn: Turn, seconds: float) -> bool:
        """Lets the caller think until he has been silent for so many seconds in all, listening as before. True: he went on, and his next line begins with this audio."""
        if not seconds or "speech_end" not in turn.m:  # nothing to wait for, or a line that was not spoken
            return False
        turn.more = True
        if not self.await_commit(turn):
            return True
        until = turn.m["speech_end"] + seconds - self.head_start()
        if (left := until - now()) <= 0:
            self.set_state("thinking")
            return False
        turn.m["unfinished_hold_s"] = round(turn.m.get("unfinished_hold_s", 0) + left, 2)
        self.set_state("listening")
        while (left := until - now()) > 0 or (self.vad.voiced_run and left > -0.2):  # a sound just now: is it his voice again?
            if turn.cancel.wait(max(0.02, left)):
                return True
        with self.lock:
            if self.turn is not turn or turn.cancel.is_set():
                return True
            self.set_state("thinking")
        return False

    def remember(self, user: str, assistant: str) -> None:
        if user:
            self.history.append({"role": "user", "content": user})
        if assistant:
            self.history.append({"role": "assistant", "content": assistant})
        self.history = self.history[-2 * HISTORY_TURNS:]

    def run_turn(self, turn: Turn, utter: np.ndarray) -> None:
        try:
            if self.pending_live:
                self._apply_pending_live()
            t0 = turn.m["ear_from"] = now()
            pcm16 = (np.clip(utter, -1, 1) * 32767).astype("<i2").tobytes()
            abortable_stt = getattr(self.stt, "transcribe_cancelable", None)
            if len(utter) <= 1600:
                tr = Transcript("")
            elif self.ear_hints and self.stt is self.local_stt:
                tr = self.stt.transcribe(pcm16, 16000, cancel=turn.cancel, hints=self.ear_hints)
            elif self.pipeline and abortable_stt is not None:
                tr = abortable_stt(pcm16, 16000, turn.cancel)
            else:
                tr = self.stt.transcribe(pcm16, 16000)
            turn.m["ear_done"] = now()
            turn.m["stt_ms"] = (turn.m["ear_done"] - t0) * 1000
            turn.m["stt_avg_logprob"] = round(tr.avg_logprob, 3)
            if getattr(tr, "second_pass", ""):
                turn.m["stt_second_pass"] = tr.second_pass
            if turn.cancel.is_set():
                return
            reason = tr.unusable_reason()
            plain = self.heard_as(turn, tr)
            if reason is None and turn.near_nancy and self.is_echo(plain):
                reason = "echo"  # Nancy's own voice came back through the caller's speakers
            elif self.brain and reason in (None, "low_confidence") and self.is_noise(tr) and not _STOP_WORD.search(plain):
                reason = "noise"
            elif self.brain and reason is None and self.is_far(turn):
                reason = "far"
            elif (reason is None and not turn.near_nancy and turn.voiced_ms >= 600
                  and tr.avg_logprob > -0.6 and tr.no_speech_prob < 0.5):
                self.vad.learn_speaker(turn.level_db)  # a clean line from the caller: their level
            turn.m["stt_no_speech_prob"] = round(tr.no_speech_prob, 3)
            turn.m["stt_reason"] = reason
            short = (turn.m.get("utter_s", 0) + turn.m.get("merged_s", 0) < UNCLEAR_MIN_UTTER_S
                     or turn.voiced_ms < UNCLEAR_MIN_VOICED_MS)
            if reason in ("empty", "echo", "noise", "far") or (reason and short):
                # Cough, click, breath, "uh", or noise Whisper could not read: stay quiet, keep listening.
                if not self.await_commit(turn):
                    return
                turn.m["outcome"] = f"ignored_{reason}"
                if self.inter:
                    self.inter.dropped()
                with self.lock:
                    if self.turn is turn:
                        self.turn = None
                self.set_state("listening")
                self.finish_metrics(turn)
                return
            turn.user_text = tr.text
            if reason is None and self.brain:
                from .mood import mood
                turn.mood = mood(plain)
                keeps = {"keeps": True} if turn.mood in (getattr(self.avatar, "moods", None) or ()) else {}  # the live face begins with that face too
                self.send({"type": "mood", "mood": turn.mood, "turn_id": turn.turn_id, **keeps})  # at once: the face reacts while he may still go on
                if turn.language in ("he", "es"):
                    from .patience import other
                    waits = other(tr.text, turn.language)
                else:
                    waits = self.brain.patience(tr.text)
                if self.inter:
                    waits = self.inter.waits(tr.text, waits)
                if self.reacts and not turn.cancel.is_set():
                    line, end = turn.line
                    self.react(lambda r: r.hears(tr.text, turn.turn_id, end or self.line_samples, goes_on=bool(line) and (line == self.line_read or turn.carry is not None),
                                                 thinking=turn.committed.is_set() and not waits))
                    self.line_read = line
                if self.inter and waits:
                    self.inter.hm(turn, waits)
                if self.goes_on(turn, waits):
                    return
            elif reason is None and self.pipeline and _UNFINISHED.search(tr.text.strip()):
                # "I want to know about..." : they are probably still thinking, so give them a moment first.
                if not self.await_commit(turn):
                    return
                turn.m["unfinished_hold_s"] = UNFINISHED_HOLD_S
                if turn.cancel.wait(UNFINISHED_HOLD_S):
                    return  # they went on talking: this audio is carried into their next line
            if self.inter:
                with self.lock:  # an answer that is not committed yet may still be dropped: then his line goes on
                    turn.m["line_over"] = True
                    if turn.committed.is_set() and not turn.cancel.is_set():
                        self.inter.ends(turn.line[1], tr.text)
            if self.brain or (self.local_name_enabled and self.local_voice_knowledge
                              and self.pipeline):
                from .sales_grounded import listening_cue
                cue = listening_cue(plain, turn.m.get("utter_s", 0) + turn.m.get("merged_s", 0))
                if cue is None and self.inter:
                    cue = self.inter.cue(tr.text)
                if cue == "caller_hold" and self.brain and not turn.near_nancy:
                    cue = None  # he asks for a moment while nobody speaks: "Of course, take your time."
                if cue:
                    if not self.await_commit(turn):
                        return
                    turn.m["outcome"] = cue
                    with self.lock:
                        if self.turn is turn:
                            self.turn = None
                            self.set_state("listening")
                    self.finish_metrics(turn)
                    return
            if reason:
                turn.fallback = f"stt_{reason}"
                self.turn_send(turn, {"type": "caption", "speaker": "user", "text": UNCLEAR_ANY if self.talks else UNCLEAR_CAPTION, "final": True,
                                      "turn_id": turn.turn_id})
                self.speak_stream(turn, None)
                return
            if self.video_mode:
                self.reply_state(turn, "preparing")
            if self.brain:
                self.brain_turn(turn, tr.text)
                return
            if self.local_name_enabled and asks_name(tr.text):
                turn.fallback = "local_name_reply"
                self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text, "final": True,
                                      "turn_id": turn.turn_id})
                reply = f"You entered {self.caller_name}." if self.caller_name else "I don't have a name for you in this call."
                self.speak_stream(turn, None, fixed_reply=reply)
                return
            if self.local_name_enabled and self.pipeline and self.meeting.stage != "closed":
                from .sales_flow import citation, local_turn
                hit = local_turn(tr.text, self.flow, introduced=self.introduced or self.meeting.resumed,
                                 stage=self.meeting.stage)
                if hit is not None:
                    reply, core, kind, topic = hit
                    if kind == "small_talk":
                        self.introduced = True
                    turn.llm.model = "local-" + kind.replace("_", "-")
                    turn.llm.reply_source = citation(core) or turn.llm.reply_source
                    turn.said_core, turn.said_topic, turn.said_text = core, topic, reply
                    self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                          "final": True, "turn_id": turn.turn_id})
                    self.speak_stream(turn, None, fixed_reply=reply)
                    return
            if (self.local_name_enabled and self.local_voice_knowledge
                    and self.pipeline):
                import os
                from .local_sales_refs import locate, practice_topic, requested_topic
                topic, practice = requested_topic(tr.text), practice_topic(tr.text)
                if topic or practice:
                    turn.fallback = "local_reference_lookup"
                    if practice:
                        category, query = practice
                        hit = locate(os.environ.get("SALES_FULL_REFERENCE_INDEX", ""), query, practice=category)
                        reply = (f"I found a {category} practice example in D S {hit[0]}, row {hit[1]}."
                                 if hit else "I couldn't find a matching local practice example.")
                    else:
                        hit = locate(os.environ.get("SALES_REFERENCE_INDEX", ""), topic)
                        reply = (f"I found Sales reference D S {hit[0]}, page {hit[1]}."
                                 if hit else "I couldn't find a matching local Sales reference.")
                    self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                          "final": True, "turn_id": turn.turn_id})
                    self.speak_stream(turn, None, fixed_reply=reply)
                    return
                if self.meeting.stage != "closed":
                    from .sales_pilot import everyday_definition
                    definition = everyday_definition(tr.text, avg_logprob=tr.avg_logprob,
                                                     no_speech_prob=tr.no_speech_prob)
                    if definition:
                        turn.llm.model = "local-everyday-definition"
                        self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                              "final": True, "turn_id": turn.turn_id})
                        self.speak_stream(turn, None, fixed_reply=self._say_fresh(turn, definition))
                        return
            if (self.local_name_enabled and self.local_voice_knowledge
                    and self.pipeline
                    and self.settings.sales_pilot_prewarm and not self.history
                    and self.meeting.stage == "open" and not self.meeting.resumed
                    and not self.meeting.offer_cut):
                from .sales_pilot import grounded_quick_fact
                hit = grounded_quick_fact(tr.text, avg_logprob=tr.avg_logprob, no_speech_prob=tr.no_speech_prob)
                if hit:
                    quick, source = hit
                    turn.llm.reply_source = source.__dict__
                    turn.llm.model = "local-ucxo-fact" if source.id.startswith("UCXO-") else "local-sales-fact"
                    self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                          "final": True, "turn_id": turn.turn_id})
                    self.speak_stream(turn, None, fixed_reply=self._say_fresh(turn, quick))
                    return
            if (self.local_name_enabled and self.local_voice_knowledge
                    and self.pipeline):
                from .sales_coach_model import INTENT_PREFIX, RISK, coaching_intent, live_model
                if (self.meeting.stage != "closed" and INTENT_PREFIX.match(tr.text.strip())
                        and not RISK.search(tr.text) and live_model() is not None):
                    from .sales_coaching import PRACTICE_CLARIFY, PRACTICE_REPLIES
                    skill_id = coaching_intent(tr.text)
                    advice = PRACTICE_REPLIES.get(skill_id, PRACTICE_CLARIFY)
                    turn.llm.model = "local-trained-sales-coach" if skill_id else "local-sales-coach-clarify"
                    self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                          "final": True, "turn_id": turn.turn_id})
                    self.speak_stream(turn, None, fixed_reply=self._say_fresh(turn, advice))
                    return
                from .sales_grounded import answer
                previous = next((m["content"] for m in reversed(self.history) if m["role"] == "user"), "")
                from .sales_kb import normalize_product_names
                prior_user = [m["content"] for m in self.history[-8:] if m["role"] == "user"]
                recent_ucxo = any("ucxo" in normalize_product_names(line[:640]).casefold() for line in prior_user)
                grounded = answer(tr.text, previous, stage=self.meeting.stage,
                                  next_stage=self.meeting.preview(tr.text),
                                  recent_product="UCXO" if recent_ucxo else "")
                from .sales_grounded import UNKNOWN
                if grounded and grounded is not UNKNOWN:
                    turn.llm.model = "local-sales-grounded"
                    turn.llm.reply_source = grounded.citation
                    self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                          "final": True, "turn_id": turn.turn_id})
                    self.speak_stream(turn, None, fixed_reply=self._say_fresh(turn, grounded.text))
                    return
                if grounded is None:
                    from .sales_coaching import lookup_funnel, lookup_skill
                    skill = lookup_skill(tr.text)
                    advice = skill.reply if skill else lookup_funnel(tr.text)
                    if advice:
                        turn.llm.model = "local-sales-coaching"
                        self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                              "final": True, "turn_id": turn.turn_id})
                        self.speak_stream(turn, None, fixed_reply=self._say_fresh(turn, advice))
                        return
                if self.settings.sales_router:
                    # The model only labels the turn; approved cards (or guarded coaching/small talk) are spoken.
                    from .sales_router import classify as route_turn, classify_local_first, decide, guard_generated
                    if self.settings.sales_router_provider in ("local", "ollama"):
                        route, turn.m["router_ms"], turn.m["router_provider"] = classify_local_first(
                            self._local_router(), self.llm, tr.text, previous, turn.cancel)
                    else:
                        route, turn.m["router_ms"] = route_turn(self.llm, tr.text, previous, turn.cancel)
                    turn.m["router_route"] = route[0] if route else "unavailable"
                    choice = decide(route, tr.text, grounded=grounded)
                    if choice is not None and choice != "generate":
                        turn.llm.model = "local-sales-routed"
                        turn.llm.reply_source = choice.citation
                        self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                              "final": True, "turn_id": turn.turn_id})
                        self.speak_stream(turn, None, fixed_reply=self._say_fresh(turn, choice.text))
                        return
                    if choice == "generate":
                        system = self.system_prompt(tr.text)
                        if self.settings.sales_coaching_brief:
                            from .sales_coaching import with_brief
                            system = with_brief(system, route, tr.text)
                        messages = [{"role": "system", "content": system}, *self.history,
                                    {"role": "user", "content": tr.text}]
                        turn.m["llm_request"] = now()
                        try:
                            raw = "".join(self.llm.stream(messages, turn.cancel, turn.llm)).strip()
                        except Cancelled:
                            return
                        turn.llm.model = "groq-guarded"
                        if raw.startswith(NOT_ENGLISH):
                            turn.fallback = "llm_not_english"
                            self.turn_send(turn, {"type": "caption", "speaker": "user", "text": UNCLEAR_CAPTION,
                                                  "final": True, "turn_id": turn.turn_id})
                            self.speak_stream(turn, None, fixed_reply=FALLBACK_REPLY)
                            return
                        self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                              "final": True, "turn_id": turn.turn_id})
                        self.speak_stream(turn, None, fixed_reply=guard_generated(raw), split_sentences=True)
                        return
                if grounded is UNKNOWN:
                    turn.llm.model = "local-sales-grounded"
                    self.turn_send(turn, {"type": "caption", "speaker": "user", "text": tr.text,
                                          "final": True, "turn_id": turn.turn_id})
                    self.speak_stream(turn, None, fixed_reply=self._say_fresh(turn, grounded.text))
                    return
            system = self.system_prompt(tr.text)
            messages = [{"role": "system", "content": system}, *self.history,
                        {"role": "user", "content": tr.text}]
            self.speak_stream(turn, messages)
        except LLMError as e:
            if not self.await_commit(turn):
                return
            self.log(f"turn {turn.turn_id}: the language model did not answer: {str(e)[:300]}")
            self.send({"type": "error", "message": "The answer could not be made. Please ask again."})  # never the provider's own words
            with self.lock:
                if self.turn is turn:
                    self.turn = None
            self.set_state("listening")
        except Exception as e:  # keep the call alive; report a safe message
            self.log(f"turn {turn.turn_id} failed: {type(e).__name__}: {str(e)[:200]}")
            if not self.await_commit(turn):
                return
            self.send({"type": "error", "message": f"Reply failed ({type(e).__name__})."})
            with self.lock:
                if self.turn is turn:
                    self.turn = None
            self.set_state("listening")

    def one_voice(self, turn: Turn, said) -> None:
        """Before the first word of an answer: who says it. `said`: all its sentences as they are spoken, or nothing if they are not known yet."""
        if turn.voice is None and (pick := getattr(self.tts, "for_answer", None)):
            turn.voice = pick(said)

    def speak_stream(self, turn: Turn, messages: list[dict] | None, *, fixed_reply: str | None = None,
                     split_sentences: bool = False, sentences=None, spoken=None) -> None:
        """Speak a streamed model reply or a local prompt/identity response. `sentences`: whole sentences, each spoken as soon as it is there.
        `spoken`: how a sentence is said (codes letter by letter); the caption keeps it as written."""
        if spoken is None and self.brain:
            from .brain import spoken  # the welcome and the goodbye too: "S P M", and the clip that lies ready is found
        texts: queue.Queue[str | None] = queue.Queue()
        reply: list[str] = []

        def user_caption(text: str) -> None:
            self.turn_send(turn, {"type": "caption", "speaker": "user", "text": text, "final": True,
                                  "turn_id": turn.turn_id})

        def produce() -> None:
            chunker = SentenceChunker(sentence_first=self.pipeline)
            emo = EmotionTagParser()
            decided = messages is None
            try:
                if sentences is not None:
                    from .speech import clean_for_speech
                    for line in sentences:
                        if turn.cancel.is_set() or (turn.wrap.is_set() and turn.chunks_sent):
                            break
                        turn.m.setdefault("first_text", now())
                        reply.append(line if not reply else " " + line)
                        if self.in_writing(turn, line):
                            continue
                        self.turn_send(turn, {"type": "caption", "speaker": "avatar", "text": "".join(reply), "final": False, "turn_id": turn.turn_id})
                        said = clean_for_speech(spoken(line) if spoken else line)
                        if len(reply) == 1:
                            whole = [clean_for_speech(spoken(x) if spoken else x) for x in turn.whole]
                            self.one_voice(turn, whole if whole[:1] == [said] else ())  # else a short word that comes before the answer
                        if len(reply) == 1 and "; " in said and said not in getattr(turn.voice or self.tts, "cards", ()):
                            head, said = said.split("; ", 1)  # a list of codes: its first piece sounds while the others are made
                            texts.put(head + ";")
                        texts.put(said)
                elif messages is None:
                    local_line = self.own(fixed_reply or FALLBACK_REPLY)
                    reply.append(local_line)
                    if self.in_writing(turn, local_line):
                        pass
                    elif self.pipeline and split_sentences:
                        # A generated reply is not in the speech cache: the first sentence is synthesized
                        # first, so the caller hears it while the rest is still being made.
                        from .speech import clean_for_speech
                        for c in chunker.feed(clean_for_speech(spoken(local_line) if spoken else local_line)):
                            texts.put(c)
                    elif self.pipeline:
                        # These bounded local replies are known in full: synthesize once, with natural prosody.
                        from .speech import clean_for_speech
                        from .sales_flow import speech_parts
                        parts = [clean_for_speech(spoken(part) if spoken else part) for part in speech_parts(local_line)]  # bridge / line / question: each prewarmed, in the same words as the clip that lies ready
                        self.one_voice(turn, parts)
                        for part in parts:
                            texts.put(part)
                    else:
                        for c in chunker.feed(local_line):
                            texts.put(c)
                else:
                    turn.m["llm_request"] = now()
                    for delta in self.llm.stream(messages, turn.cancel, turn.llm):
                        was = emo.decided
                        delta = emo.feed(delta)
                        if not emo.decided:
                            continue  # could still be the emotion tag: hold it back
                        if not was:
                            turn.emotion = emo.emotion or "neutral"
                            turn.m["emotion_decided"] = now()
                        if not delta:
                            continue
                        turn.m.setdefault("first_text", now())
                        reply.append(delta)
                        so_far = "".join(reply).lstrip()
                        if not decided:
                            if so_far.startswith(NOT_ENGLISH):
                                # The model judged the input not English: stop the stream, ask to repeat.
                                turn.fallback = "llm_not_english"
                                decided = True
                                user_caption(UNCLEAR_CAPTION)
                                reply[:] = [FALLBACK_REPLY]
                                for c in chunker.feed(FALLBACK_REPLY):
                                    texts.put(c)
                                break
                            if NOT_ENGLISH.startswith(so_far):
                                continue  # could still be the marker: hold it back
                            decided = True
                            user_caption(turn.user_text)
                            delta = so_far
                        if not self.video_mode:  # video replies: the text appears with the clip
                            self.turn_send(turn, {"type": "caption", "speaker": "avatar",
                                                  "text": "".join(reply).lstrip(), "final": False,
                                                  "turn_id": turn.turn_id})
                        for c in chunker.feed(delta):
                            texts.put(c)
                    tail = emo.flush()
                    if not turn.cancel.is_set() and emo.emotion:
                        turn.emotion = emo.emotion
                    if tail:
                        reply.append(tail)
                        so_far = "".join(reply).lstrip()
                        if not decided and so_far.startswith(NOT_ENGLISH):
                            turn.fallback = "llm_not_english"
                            decided = True
                            user_caption(UNCLEAR_CAPTION)
                            reply[:] = [FALLBACK_REPLY]
                            tail = FALLBACK_REPLY
                        for c in chunker.feed(tail):
                            texts.put(c)
                if not decided:  # stream ended inside a marker prefix
                    user_caption(turn.user_text)
                for c in chunker.flush():
                    texts.put(c)
            except Cancelled:
                pass
            except LLMError as e:
                turn.m["llm_error"] = str(e)
                if not decided:
                    user_caption(turn.user_text)
            finally:
                texts.put(None)

        producer = threading.Thread(target=produce, daemon=True)
        producer.start()
        seq = -1  # the number of the sentence; it may come in pieces, which have the same number
        pts = 0.0  # seconds of this turn's audio already sent
        pieces = iter(())  # what is still to come of the sentence under way
        style, louder, whole, more = PLAIN, 1.0, [], False  # how this sentence is said, and its pieces so far (reactions.py)
        while True:
            audio = next(pieces, None)
            begins = audio is None  # a new sentence
            if not begins and style.gain_db:
                audio = audio * louder
            if begins:
                if self.reacts and whole and not turn.cancel.is_set():
                    self.react(lambda r: r.says_rest(turn.turn_id, np.concatenate(whole)))
                whole = []
                if turn.wrap.is_set() and turn.chunks_sent:
                    break
                local_cpu_path = self.pipeline
                try:
                    chunk = texts.get(timeout=0.05) if local_cpu_path else texts.get()
                except queue.Empty:
                    if turn.cancel.is_set():
                        return
                    continue
                if chunk is None or turn.cancel.is_set():
                    break
                t0 = now()
                seq += 1
                self.one_voice(turn, ())
                tongue, other = self.tongue_of(chunk) if self.talks else "", None
                if tongue in ("he", "es") and (other := self.other_voice(tongue)) is None:
                    seq -= 1
                    continue  # it stands in the caption
                tts = other or turn.voice or self.tts
                breath, more = style.pause_s, False  # `breath`: after the sentence before
                style = self.reacts.style(chunk) if self.reacts else PLAIN
                pace = style.pace if seq or not getattr(self.avatar, "can_keep", False) else 1.0  # the face may have the beginning of this answer ready, at the usual pace
                abortable_tts = getattr(tts, "synthesize_cancelable", None)
                if local_cpu_path and abortable_tts is not None:
                    # Keep voice identity unchanged; pace only when a real face worker negotiated.
                    renderer_hello = getattr(self.avatar, "hello", None)
                    styled_tts = getattr(tts, "synthesize_styled", None)
                    cue = "neutral_explain"
                    if self.sales_active and not turn.fallback and styled_tts is not None and renderer_hello:
                        from .sales_motion import FACE_PROFILE, VOICE_RATE, choose_cue, worker_profile
                        if worker_profile(renderer_hello) == FACE_PROFILE:
                            cue = choose_cue(turn.user_text, self.meeting.stage, self.meeting.preview(turn.user_text))
                    if pace != 1.0 and hasattr(tts, "synthesize_paced"):
                        audio, lock_ms = tts.synthesize_paced(chunk, turn.cancel, pace=pace)
                    elif cue == "neutral_explain":
                        audio, lock_ms = abortable_tts(chunk, turn.cancel)
                    else:
                        audio, lock_ms = styled_tts(chunk, turn.cancel, rate_scale=VOICE_RATE[cue])
                    if seq == 0:
                        turn.m["first_tts_lock_wait_ms"] = lock_ms
                elif hasattr(tts, "pieces") and not self.video_mode:
                    more = True
                    pieces = iter(tts.pieces(chunk, pace) if pace != 1.0 and getattr(tts, "takes_pace", False) else tts.pieces(chunk))
                    audio = next(pieces, np.zeros(0, np.float32))
                else:
                    audio = tts.synthesize(chunk)
                if style.gain_db:
                    louder = style.factor(audio)
                    audio = audio * louder
                if seq and len(audio) and turn.spoken_text and hasattr(tts, "rest"):  # a breath between two sentences
                    audio = np.concatenate([np.zeros(int((tts.rest(turn.spoken_text[-1]) + breath) * 24000), np.float32), audio])
                if seq == 0:
                    turn.m["first_tts_requested"] = t0
                    turn.m["first_voice"] = now()
                    turn.m["first_tts_ms"] = (turn.m["first_voice"] - t0) * 1000
                    turn.m["first_tts_chars"] = len(chunk)
            if turn.cancel.is_set() or (begins and turn.wrap.is_set() and turn.chunks_sent):
                break
            if self.video_mode and not turn.fallback:
                turn.video = True  # held back for the render; never played as separate audio
                turn.render_audio.append(audio)
                turn.spoken_text.append(chunk)
                self.nancy_text = " ".join(turn.spoken_text)
                continue
            pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
            first, early = begins and seq == 0, None
            known = {"begin": self.avatar.name_of((other or turn.voice or self.local_tts).voice, chunk, audio)} if first and self.brain and getattr(self.avatar, "can_keep", False) else {}
            if first and turn.mood == "serious" and getattr(self.avatar, "can_feel", False):
                known["mood"] = turn.mood
            if first and self.inter and self.inter.stop and getattr(self.avatar, "can_settle", False):
                known["settles"] = True  # his face comes to rest by itself after the last word
            if first and self.brain and not turn.committed.is_set() and getattr(self.avatar, "can_hold", False):
                early = self.avatar  # the face draws already while it is not sure yet that the caller has finished; drop_speculative cancels it
                early.begin_turn(turn.turn_id, turn.emotion, hold=True, **known)
                early.push_audio(turn.turn_id, seq, audio, pts)
            if first and not self.await_commit(turn):
                if early:
                    early.cancel(turn.turn_id)  # once more: the first may have come before begin_turn
                break  # speculative turn dropped: the caller kept talking
            if early:
                early.go(turn.turn_id)
            if first:
                if turn.fallback:
                    turn.emotion = "neutral"
                motion = getattr(self.avatar, "begin_sales_motion", None) if self.sales_active else None
                if motion is not None and not turn.fallback:
                    from .sales_motion import choose_cue
                    stage = self.meeting.stage
                    motion(turn.turn_id, turn.emotion,
                           choose_cue(turn.user_text, stage, self.meeting.preview(turn.user_text)))
                elif not early:
                    self.avatar.begin_turn(turn.turn_id, turn.emotion, **known)
                self.set_state("speaking")
                turn.m["first_audio_sent"] = now()
                if self.visit:
                    self.visit.begin(self)
            if self.reacts:
                if begins and len(audio):
                    self.react(lambda r: r.says(chunk, turn.turn_id, seq, round(pts * 24000), audio, more=more))
                whole.append(audio)
            try:
                self.ws.send_bytes(struct.pack("<II", turn.turn_id, seq) + pcm)
            except (OSError, ConnectionClosed):
                self.closed = True
                break
            if not early:
                self.avatar.push_audio(turn.turn_id, seq, audio, pts)
            if begins:
                turn.said_at.append((pts, chunk))
            pts += len(audio) / 24000
            turn.sent_s = pts
            if begins:
                turn.spoken_text.append(chunk)
                self.nancy_text = " ".join(turn.spoken_text)
                turn.chunks_sent += 1
        if self.pipeline and turn.cancel.is_set():
            return
        self.voice_idle(pts)
        producer.join(timeout=0 if turn.wrap.is_set() else 5)
        if not self.await_commit(turn):
            return
        if "llm_error" in turn.m and turn.chunks_sent == 0 and not turn.render_audio:
            raise LLMError(turn.m["llm_error"])
        if turn.cancel.is_set():
            return
        full = "".join(reply).strip()
        if turn.video:
            self.submit_render(turn, full)
            return
        if turn.chunks_sent:
            self.avatar.end_turn(turn.turn_id)
        caption = self.with_language(turn, {"type": "caption", "speaker": "avatar", "text": full, "final": True, "turn_id": turn.turn_id})
        if turn.llm.reply_source and not turn.fallback:
            caption["source"] = turn.llm.reply_source
        with self.lock:
            if self.turn is not turn or turn.cancel.is_set():
                return
            turn.audio_done = True
            turn.reply_full = full
            if not turn.fallback and not self.sales_active:
                self.remember(turn.user_text, full)
            self.send(caption)
            self.send({"type": "turn_audio_done", "turn_id": turn.turn_id, "chunks": turn.chunks_sent})
            if turn.chunks_sent == 0 and self.turn is turn:
                self.turn = None
                self.finish_metrics(turn)
                self.set_state("listening")

    # ---------- video replies ----------
    def reply_state(self, turn: Turn, state: str, **extra) -> None:
        turn.m.setdefault(f"state_{state}", now())
        self.send({"type": "reply_state", "turn_id": turn.turn_id, "state": state, **extra})

    def submit_render(self, turn: Turn, text: str) -> None:
        audio = np.concatenate(turn.render_audio) if turn.render_audio else np.zeros(0, dtype=np.float32)
        audio_s = len(audio) / 24000
        pad_s = max(0.0, MIN_RENDER_AUDIO_S - audio_s)
        if pad_s:  # trailing silence only; the spoken audio is unchanged
            audio = np.concatenate([audio, np.zeros(int(round(pad_s * 24000)), dtype=audio.dtype)])
        job_id = f"uav-{self.session_tag}-t{turn.turn_id:03d}"
        d = self.video_dir / self.session_tag / job_id
        d.mkdir(parents=True, exist_ok=True)
        write_wav_24k(d / "speech.wav", audio)
        shutil.copy2(self.presenter, d / "ref.png")
        job = RenderJob(job_id=job_id, turn_id=turn.turn_id, job_dir=d, text=text, emotion=turn.emotion,
                        audio_s=round(audio_s, 3), pad_s=round(pad_s, 3))
        (d / "job.json").write_text(json.dumps({
            "job_id": job_id, "turn_id": turn.turn_id, "user_text": turn.user_text, "reply_text": text,
            "emotion": turn.emotion, "reply_audio_s": job.audio_s, "trailing_silence_pad_s": job.pad_s,
            "renderer": self.video_renderer.label, "fixture": self.video_renderer.is_fixture,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, indent=1), encoding="utf-8")
        with self.lock:
            if self.turn is not turn or turn.cancel.is_set():
                return
            turn.render_job = job_id
            turn.m["render_submitted"] = now()
            turn.m["reply_audio_s"] = job.audio_s
            turn.m["pad_s"] = job.pad_s
            turn.m["reply_text"] = text
        self.video_queue.submit(job)

    def on_render_state(self, turn_id: int, state: str, detail: dict) -> None:
        with self.lock:
            turn = self.turn
        if turn and turn.turn_id == turn_id:
            self.reply_state(turn, state, **detail)

    def on_render_result(self, job: RenderJob, res: RenderResult) -> None:
        with self.lock:
            turn = self.turn
            current = turn is not None and turn.turn_id == job.turn_id and turn.render_job == job.job_id
        if not current:
            self.log(f"render {job.job_id}: turn {job.turn_id} is no longer current; result discarded")
            return
        turn.m["render_s"] = res.render_s
        turn.m["generate_s"] = res.generate_s
        turn.m["render_info"] = {k: v for k, v in res.info.items() if k != "server"}
        if res.info.get("server"):
            turn.m["worker"] = {k: res.info["server"].get(k) for k in
                                ("generate_s", "total_s", "frames", "peak_vram_gb", "load_s", "gpus", "job_index")}
        if not res.ok:
            turn.m["render_error"] = res.error
            self.reply_state(turn, "failed", error=res.error)
            self.send({"type": "caption", "speaker": "avatar", "text": "(The video reply could not be rendered.)",
                       "final": True, "turn_id": turn.turn_id})
            with self.lock:
                if self.turn is turn:
                    self.turn = None
            self.finish_metrics(turn)
            self.set_state("listening")
            return
        token = self.clips.add(res.clip, owner=self.owner)
        self.clip_tokens.append(token)
        turn.m["video_ready"] = now()
        with self.lock:
            turn.delivered = True
            turn.audio_done = True
        self.reply_state(turn, "ready", render_s=round(res.render_s or 0, 1))
        self.send({"type": "video", "turn_id": turn.turn_id, "url": f"/api/clip/{token}.mp4",
                   "renderer": self.video_renderer.label, "fixture": self.video_renderer.is_fixture,
                   "render_s": round(res.render_s or 0, 1)})
        self.send({"type": "caption", "speaker": "avatar", "text": turn.m.get("reply_text", ""), "final": True,
                   "turn_id": turn.turn_id})
        with self.lock:
            if not turn.fallback:
                self.remember(turn.user_text, turn.m.get("reply_text", ""))
                self._sales_user(turn)

    # ---------- metrics ----------
    def waited(self, turn: Turn) -> dict | None:
        """Where the time from the end of the caller's words to the first sound went, in ms, one part after the other; together they are eos_to_first_audible_ms.
        pause: silence before the ear began. brain: with the language model. commit: only waiting whether the caller goes on. line: to the face server and back. page: its reserve, and the way there."""
        m, at, parts = turn.m, turn.m.get("speech_end"), {}
        if at is None or "playback_started" not in m:
            return None
        sent = getattr(self.live_avatar, "sound_at", {}).get(turn.turn_id)
        here = getattr(self.live_avatar, "picture_at", {}).get(turn.turn_id)
        for part, until in (("pause", m.get("ear_from")), ("ear", m.get("ear_done")), ("brain", m.get("first_text")), ("voice", m.get("first_voice")),
                            ("commit", sent or m.get("first_audio_sent")), ("line", here), ("page", m["playback_started"] + m.get("client_wait_ms", 0) / 1000)):
            if until is not None:
                parts[part] = round((max(at, until) - at) * 1000)
                at = max(at, until)
        pod = self.avatar_pod_events.get(turn.turn_id, {}).get("first_frame") or {}
        if here is not None and (face := pod.get("audio_rx_to_first_frame_ms")) is not None:
            held = min(face, pod.get("held_ms", 0))  # the pictures lay ready there before the turn was committed
            parts["face"], parts["line"], parts["commit"] = round(face - held), max(0, round(parts["line"] - face)), parts["commit"] + round(held)
        return parts

    def finish_metrics(self, turn: Turn) -> None:
        if turn.m.get("_reported"):
            return
        turn.m["_reported"] = True
        m, out = turn.m, {"type": "metrics", "turn_id": turn.turn_id, "llm": self.llm.name,
                          "model": turn.llm.model}

        def ms(a: str, b: str) -> float | None:
            return round((m[b] - m[a]) * 1000, 1) if a in m and b in m else None

        out["utterance_s"] = round(m.get("utter_s", 0), 2)
        out["endpoint_wait_ms"] = ms("speech_end", "endpointed")
        out["stt_ms"] = round(m["stt_ms"], 1) if "stt_ms" in m else None
        out["llm_first_token_ms"] = round(turn.llm.first_token_ms, 1) if turn.llm.first_token_ms is not None else None
        out["llm_first_text_ms"] = ms("llm_request", "first_text")
        out["first_tts_ms"] = round(m["first_tts_ms"], 1) if "first_tts_ms" in m else None
        out["first_tts_chars"] = m.get("first_tts_chars")
        if self.pipeline:
            out["first_text_to_tts_ms"] = ms("first_text", "first_tts_requested")
            out["first_tts_lock_wait_ms"] = round(m["first_tts_lock_wait_ms"], 1) if "first_tts_lock_wait_ms" in m else None
            out["audio_sent_to_playout_ack_ms"] = ms("first_audio_sent", "playback_started")
        out["eos_to_first_audio_sent_ms"] = ms("speech_end", "first_audio_sent")
        if "playback_started" in m:
            if "speech_end" in m:  # proactive welcome has no end-of-speech timestamp
                out["eos_to_first_audible_ms"] = round((m["playback_started"] - m["speech_end"]) * 1000
                                                       + m.get("client_wait_ms", 0), 1)
            out["output_latency_ms"] = round(m.get("output_latency_ms", 0), 1)
            out["wait_ms"] = self.waited(turn)
        if m.get("interrupted"):
            out["interrupted"] = m["interrupted"]
            out["barge_onset_to_interrupt_sent_ms"] = ms("barge_onset", "interrupt_sent")
            out["barge_onset_to_playback_stop_ms"] = ms("barge_onset", "client_stopped")
            out["client_stop_ms"] = m.get("client_stop_ms")
            out["discarded_chunks"] = m.get("discarded_chunks")
            out["chunks_sent_before_interrupt"] = turn.chunks_sent
        out["chunks_sent"] = turn.chunks_sent
        if "playback_gap_ms" in m:  # silent gaps inside the reply (pacing check)
            out["playback_gap_ms"] = m["playback_gap_ms"]
            out["playback_gap_count"] = m.get("playback_gap_count")
            out["playback_gap_max_ms"] = m.get("playback_gap_max_ms")
        out["emotion"] = turn.emotion
        if turn.video:
            out["mode"] = "video"
            out["renderer"] = self.video_renderer.label
            out["fixture"] = self.video_renderer.is_fixture
            out["render_job"] = turn.render_job
            out["reply_audio_s"] = m.get("reply_audio_s")
            out["trailing_silence_pad_s"] = m.get("pad_s")
            out["eos_to_render_submitted_ms"] = ms("speech_end", "render_submitted")
            out["render_s"] = round(m["render_s"], 2) if m.get("render_s") is not None else None
            out["worker_generate_s"] = m.get("generate_s")
            out["eos_to_video_ready_ms"] = ms("speech_end", "video_ready")
            out["eos_to_video_playing_ms"] = ms("speech_end", "playback_started")
            if m.get("worker"):
                out["worker"] = m["worker"]
            if m.get("render_info"):
                out["render_marks"] = m["render_info"]
            if m.get("render_error"):
                out["render_error"] = m["render_error"]
            if m.get("render_cancel"):
                out["render_cancel"] = m["render_cancel"]
        if self.live_avatar:
            out["live_avatar"] = {"renderer": self.live_avatar.name,
                                  "client": self.avatar_client_stats.get(turn.turn_id),
                                  "pod": self.avatar_pod_events.get(turn.turn_id),
                                  "rtt": self.live_avatar.rtt_summary()}
        out["stt_avg_logprob"] = m.get("stt_avg_logprob")
        out["stt_no_speech_prob"] = m.get("stt_no_speech_prob")
        if m.get("stt_second_pass"):
            out["stt_second_pass"] = m["stt_second_pass"]
        out["voiced_ms"] = m.get("voiced_ms")
        out["level_db"] = m.get("level_db")
        out["speaker_db"] = None if self.vad.speaker_db is None else round(self.vad.speaker_db, 1)
        out["merged_s"] = m.get("merged_s")
        if "spec_lead_ms" in m:  # reply prepared this long before the endpoint confirmed it
            out["spec_lead_ms"] = m["spec_lead_ms"]
        out["spec_dropped_total"] = self.spec_dropped
        out["session"] = self.session_tag
        out["outcome"] = m.get("outcome") or (
            "interrupted" if m.get("interrupted") else
            turn.fallback if turn.fallback in ("local_greeting", "local_goodbye", "local_name_reply", "local_reference_lookup") else
            f"asked_repeat:{turn.fallback}" if turn.fallback else
            "answered" if turn.chunks_sent or turn.delivered else "no_reply")
        wd = "worker:" + getattr(self, "speech_worker_device", "remote")
        out["speech_device"] = {"stt": wd if getattr(self.stt, "used_remote", False) else "local cpu",
                                "tts": wd if getattr(self.tts, "used_remote", False) else "local cpu"}
        if turn.fallback:
            out["fallback"] = turn.fallback
        self.send(out)
        self.log("metrics " + json.dumps({k: v for k, v in out.items() if k != "type"}))
