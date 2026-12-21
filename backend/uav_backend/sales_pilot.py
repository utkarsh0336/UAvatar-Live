"""Narrow, deterministic UCXO rehearsal. Not training, an LLM, or an approved facts catalogue."""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass

from .llm import Cancelled, StreamStats
from .sales import OFFER_CUT_NOTE, STAGE_NOTES
from .sales_kb import AVATAR, COMPANY, FORMS, REVIEW, normalize_product_names
from .sales_grounded import COMPANY_OVERVIEW, product_intro


@dataclass(frozen=True)
class Source:
    id: str
    url: str
    review: str = "owner_review_pending"


OVERVIEW = Source("UCXO-OVERVIEW-01", "https://ubossai.com/products/ucxo")
_OVERVIEW = re.compile(r"\b(?:ucxo|u c x o)\b", re.I)
_PRICE = re.compile(r"\b(?:price|pricing|cost|quote|discount|budget|how much)\b", re.I)
_FIT = re.compile(r"\b(?:sap|oracle|erp|connector|integration|integrate|compatible)\b", re.I)
_LIMIT = re.compile(r"\b(?:certif\w*|compliance|guarantee\w*|deploy\w*|security|retain\w*|retention|"
                    r"downtime|uptime|does\s+(?:it|ucxo)\s+support|can\s+(?:it|ucxo)\b)\b", re.I)
_INTEREST = re.compile(r"\b(?:want to explore|interested in exploring|see if ucxo fits)\b", re.I)
_NEGATIVE = re.compile(r"\b(?:no|not|never|don[’']t|do not|without)\b", re.I)
_GREETING = re.compile(r"^(?:hi|hello|hey)(?:\s+nancy)?[!. ]*$", re.I)

# Finite, hard-coded rehearsal copy. No user transcripts or arbitrary replies enter the cache.
COPY = {
    "closed": "Understood. Goodbye.",
    "declined": "Understood. I won't bring up a meeting again.",
    "requested": "A sales team conversation could cover your workflow and technical fit. I can't book it from this call.",
    "unverified": "I don't have a verified answer for that. I can't confirm pricing, integrations, or rollout terms from this call.",
    "offer": "Would you like to meet our sales team to review whether UCXO fits your workflow?",
    "overview": ("UCXO is a workspace for planning work and managing records and approvals. "
                 "Which approval step would you want to improve?"),
    "greeting": "Hi, I'm Nancy, UBOSS's AI sales avatar. What would you like to know about UCXO?",
    "other": "I can cover the basic UCXO overview in this rehearsal. What would you like to know?",
    "wrong_module": "This local rehearsal only supports Nancy Sales.",
}


AVATAR_DEFINITION = "An avatar is a digital representation of a person, like your character in a video game."
_DEFINITION = re.compile(r"^(?:what is (?:an? )?avatar|what does avatar mean|define (?:an? )?avatar)$")


def everyday_definition(text: str, *, avg_logprob: float, no_speech_prob: float) -> str | None:
    if avg_logprob < -0.65 or no_speech_prob > 0.30:
        return None
    clean = " ".join(text.lower().strip().rstrip("?.!").split())
    return AVATAR_DEFINITION if _DEFINITION.fullmatch(clean) else None


# Exact, standalone FAQs only. Match the entire first buyer turn; a follow-up or
# a mixed question needs context and stays with Groq. Ignore no speech or low confidence.
QUICK_FACTS = {
    "overview": "UCXO connects work planning and approvals.",
    "approvals": "UCXO connects approval decisions to records.",
    "forms": "UCXO includes digital forms and records.",
    "avatar": "UAvatar AI is a digital avatar for human AI interaction.",
    "company": COMPANY_OVERVIEW.text,
}
_QUICK_ALIASES = {
    "what is ucxo": "overview",
    "what does ucxo do": "overview",
    "what are ucxo approvals": "approvals",
    "how do approvals work in ucxo": "approvals",
    "what are ucxo digital forms": "forms",
    "what are digital forms in ucxo": "forms",
    "what is uboss": "company",
    "what does uboss do": "company",
    "what is uavatar": "avatar",
    "what is uavatar ai": "avatar",
    "what is u avatar ai": "avatar",
    "what is you avatar ai": "avatar",
    "what is uavatar-live": "avatar",
    "what is uavatar live": "avatar",
    "what is u avatar live": "avatar",
    "what is u avatar life": "avatar",
    "what is you avatar life": "avatar",
    "what is you avatar live": "avatar",
}


_QUICK_SOURCES = {
    "overview": OVERVIEW,
    "approvals": OVERVIEW,
    "forms": Source(FORMS.id, FORMS.source, REVIEW),
    "avatar": Source(AVATAR.id, AVATAR.source, REVIEW),
    "company": Source(COMPANY.id, COMPANY.source, REVIEW),
}


def grounded_quick_fact(text: str, *, avg_logprob: float, no_speech_prob: float) -> tuple[str, Source] | None:
    if avg_logprob < -0.45 or no_speech_prob > 0.30:
        return None
    key = " ".join(normalize_product_names(text).lower().strip().rstrip("?.!").split())
    intent = _QUICK_ALIASES.get(key)
    return (QUICK_FACTS[intent], _QUICK_SOURCES[intent]) if intent else None


def local_quick_fact(text: str, *, avg_logprob: float, no_speech_prob: float) -> str | None:
    hit = grounded_quick_fact(text, avg_logprob=avg_logprob, no_speech_prob=no_speech_prob)
    return hit[0] if hit else None


class PilotSpeechCache:
    """Read-only cache of first chunks for this one voice. Unknown text is never retained."""

    def __init__(self, tts, replies=None, *, whole_reply=False):
        from .speech import SentenceChunker, clean_for_speech

        self.tts = tts
        self.sample_rate = tts.sample_rate
        self.first_chunks = {}
        for reply in COPY.values() if replies is None else replies:
            if whole_reply:
                first = clean_for_speech(reply)
            else:
                c = SentenceChunker()
                first = (c.feed(reply) + c.flush())[0]
            if first not in self.first_chunks:
                pcm = tts.synthesize(first).copy()
                pcm.setflags(write=False)
                self.first_chunks[first] = pcm

    def synthesize(self, text: str):
        cached = self.first_chunks.get(text)
        return cached if cached is not None else self.tts.synthesize(text)

    def synthesize_timed(self, text: str):
        return self.synthesize_cancelable(text)

    def synthesize_styled(self, text: str, cancel=None, *, rate_scale=1.0):
        if rate_scale == 1.0:
            return self.synthesize_cancelable(text, cancel)
        styled = getattr(self.tts, "synthesize_styled", None)
        return styled(text, cancel, rate_scale=rate_scale) if styled else self.synthesize_cancelable(text, cancel)

    def synthesize_cancelable(self, text: str, cancel=None):
        cached = self.first_chunks.get(text)
        if cached is not None:
            return cached, 0.0
        abortable = getattr(self.tts, "synthesize_cancelable", None)
        if abortable is not None:
            return abortable(text, cancel)
        timed = getattr(self.tts, "synthesize_timed", None)
        return timed(text) if timed else (self.tts.synthesize(text), 0.0)


def answer(text: str, system: str) -> tuple[str, Source | None]:
    if STAGE_NOTES["closed"] in system:
        return COPY["closed"], None
    if (STAGE_NOTES["declined"] in system or STAGE_NOTES["deferred"] in system) and (
            re.search(r"\b(?:no|not interested|not now|maybe later|not yet|changed my mind)\b", text, re.I)
            and not (_PRICE.search(text) or _FIT.search(text) or _LIMIT.search(text))):
        return COPY["declined"], None
    if STAGE_NOTES["requested"] in system or STAGE_NOTES["accepted"] in system:
        return COPY["requested"], None
    if _PRICE.search(text) or _FIT.search(text) or _LIMIT.search(text):
        return COPY["unverified"], None
    if (_INTEREST.search(text) and not _NEGATIVE.search(text)
            and STAGE_NOTES["open"] in system and OFFER_CUT_NOTE not in system):
        return COPY["offer"], None
    intro = product_intro(text)
    if intro and intro.card and intro.card.id != OVERVIEW.id:
        return intro.text, Source(intro.card.id, intro.card.source, REVIEW)
    if _OVERVIEW.search(normalize_product_names(text)):
        return COPY["overview"], OVERVIEW
    if _GREETING.fullmatch(text.strip()):
        return COPY["greeting"], None
    return COPY["other"], None


class LocalSalesPilot:
    """Shared stateless provider. Per-call stage comes only from the existing Conversation tracker."""

    name = model = "sales-pilot-local"

    def stream(self, messages: list[dict], cancel: threading.Event, stats: StreamStats):
        if cancel.is_set():
            raise Cancelled()
        stats.model = self.model
        stats.request_sent_at = stats.first_token_at = time.perf_counter()
        system = messages[0]["content"]
        if not any(note in system for note in STAGE_NOTES.values()):
            reply, source = COPY["wrong_module"], None
        else:
            reply, source = answer(messages[-1]["content"], system)
        stats.reply_source = source.__dict__ if source is not None else None
        stats.chunks = 1
        yield reply
        stats.finished_at = time.perf_counter()


def validate_local_settings(settings) -> None:
    """Must run before speech/renderer setup; refusing is safer than overriding unknown config."""
    if (settings.deploy_mode != "local" or settings.host not in ("127.0.0.1", "localhost")
            or not settings.sales_nancy or settings.whisper_device != "cpu"
            or settings.live_gpu != "none" or settings.live_avatar not in {"none", "local-fixture"}
            or settings.video_renderer != "none" or settings.live_speech_port != 0):
        raise ValueError("Local Sales requires loopback, SALES_NANCY=1, CPU speech, and no real live/video provider")
    if settings.llm_provider == "groq-sales-local":
        if not settings.groq_free_plan_confirmed or not settings.groq_api_key.strip().startswith("gsk_"):
            raise ValueError("Groq blocked: verify Free Plan and configure the key in the ignored local env file.")
        if settings.groq_base_url != "https://api.groq.com/openai/v1":
            raise ValueError("Local Sales will send Groq requests only to the official HTTPS endpoint.")
