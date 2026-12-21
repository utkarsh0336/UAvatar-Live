"""Narrow, source-bound Sales rehearsal. Not training, an LLM, or an approved facts catalogue."""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass

from .llm import Cancelled, StreamStats
from .sales import OFFER_CUT_NOTE, STAGE_NOTES, classify


@dataclass(frozen=True)
class Source:
    id: str
    url: str
    review: str = "owner_review_pending"


OVERVIEW = Source("UCXO-OVERVIEW-01", "https://ubossai.com/products/ucxo")
UBOSS_OVERVIEW = Source("UBOSS-OVERVIEW-01", "https://ubossai.com/")
UAVATAR_OVERVIEW = Source("UAVATAR-OVERVIEW-01", "https://ubossai.com/products/ai-avatar")
_OVERVIEW = re.compile(r"\b(?:ucxo|u c x o)\b", re.I)
_UBOSS = re.compile(r"\b(?:uboss(?: ai)?|u boss(?: ai)?)\b", re.I)
_UAVATAR = re.compile(r"\b(?:uavatar(?:[ -]live| ai)?|u avatar(?:[ -]live| ai)?)\b", re.I)
_PRICE = re.compile(r"\b(?:prices?|pricing|costs?|quotes?|discounts?|budgets?|how much|billing|invoices?|currency|tax(?:es)?|fees?|"
                    r"too expensive|too pricey|can't afford|can’t afford|cannot afford)\b", re.I)
_FIT = re.compile(r"\b(?:sap|oracle|erp|connector|integration|integrate|compatible)\b", re.I)
_LIMIT = re.compile(r"\b(?:certif\w*|compliance|guarantee\w*|deploy\w*|security|privacy|retain\w*|retention|"
                    r"downtime|uptime|replace\w*|camera feed|(?:does|can|will)\s+(?:it|ucxo|uboss|uavatar(?:-live)?)"
                    r"\s+(?:support|include|offer|provide|guarantee|store|save))\b", re.I)
_INTEREST = re.compile(r"\b(?:want to explore|interested in exploring|see if ucxo fits)\b", re.I)
_NEGATIVE = re.compile(r"\b(?:no|not|never|don[’']t|do not|without)\b", re.I)
_GREETING = re.compile(r"^(?:hi|hello|hey)(?:\s+nancy)?[!. ]*$", re.I)

# Finite, hard-coded rehearsal copy. No user transcripts or arbitrary replies enter the cache.
COPY = {
    "closed": "Understood. Goodbye.",
    "declined": "Understood. I won't bring up a meeting again.",
    "declined_price": "No meeting, understood. I don't have an approved price or discount to share.",
    "declined_fit": "No meeting, understood. I don't have verified information about that integration.",
    "declined_unverified": "No meeting, understood. I don't have verified information to confirm that.",
    "requested": "A sales team conversation could cover your workflow and technical fit. I can't book it from this call.",
    "unverified": "I don't have a verified answer for that. I can't confirm pricing, integrations, or rollout terms from this call.",
    "price": "I don't have an approved price to share. I can't confirm pricing on this call.",
    "fit": "I can't confirm that integration. Which part of your workflow would need to connect?",
    "offer": "Would you like to meet our sales team to review whether UCXO fits your workflow?",
    "overview": ("UCXO is a workspace for planning work and managing records and approvals. "
                 "Which approval step would you want to improve?"),
    "uboss_overview": "UBOSS AI works on business software, including UCXO for workflows and UAvatar AI for avatar interactions.",
    "uavatar_overview": "UAvatar AI is a digital avatar designed to let people interact with AI in a more natural way.",
    "clarify_product": "Which would you like an overview of first: UBOSS AI, UCXO, or UAvatar AI?",
    "greeting": "Hi, I'm Nancy. What would you like to know about UCXO?",
    "other": "I can cover UBOSS AI, UCXO, or UAvatar AI in this rehearsal. What would you like to know?",
    "wrong_module": "This local rehearsal only supports Nancy Sales.",
}


class PilotSpeechCache:
    """Read-only cache of at most two initial chunks per approved pilot reply."""

    def __init__(self, tts):
        from .speech import SentenceChunker

        self.tts = tts
        self.sample_rate = tts.sample_rate
        self.first_chunks = {}
        for reply in COPY.values():
            c = SentenceChunker()
            for chunk in (c.feed(reply) + c.flush())[:2]:
                if chunk not in self.first_chunks:
                    pcm = tts.synthesize(chunk).copy()
                    pcm.setflags(write=False)
                    self.first_chunks[chunk] = pcm

    def synthesize(self, text: str):
        cached = self.first_chunks.get(text)
        return cached if cached is not None else self.tts.synthesize(text)


def answer(text: str, system: str) -> tuple[str, Source | None]:
    if STAGE_NOTES["closed"] in system:
        return COPY["closed"], None
    price, fit, limit = _PRICE.search(text), _FIT.search(text), _LIMIT.search(text)
    declined = STAGE_NOTES["declined"] in system
    if declined and classify(text, "declined", False) == "decline":
        if limit or (price and fit):
            return COPY["declined_unverified"], None
        if price:
            return COPY["declined_price"], None
        if fit:
            return COPY["declined_fit"], None
        return COPY["declined"], None
    if (declined or STAGE_NOTES["deferred"] in system) and (
            re.search(r"\b(?:no|not interested|not now|maybe later|not yet|changed my mind)\b", text, re.I)
            and not (price or fit or limit)):
        return COPY["declined"], None
    # Their latest concrete question still deserves an answer after a meeting decision.
    if limit or (price and fit):
        return COPY["unverified"], None
    if price:
        return COPY["price"], None
    if fit:
        return COPY["fit"], None
    if STAGE_NOTES["requested"] in system or STAGE_NOTES["accepted"] in system:
        return COPY["requested"], None
    if (_INTEREST.search(text) and not _NEGATIVE.search(text)
            and STAGE_NOTES["open"] in system and OFFER_CUT_NOTE not in system):
        return COPY["offer"], None
    matches = [(key, source) for rx, key, source in ((_OVERVIEW, "overview", OVERVIEW),
                 (_UBOSS, "uboss_overview", UBOSS_OVERVIEW), (_UAVATAR, "uavatar_overview", UAVATAR_OVERVIEW)) if rx.search(text)]
    if len(matches) > 1:
        return COPY["clarify_product"], None
    if matches:
        key, source = matches[0]
        return COPY[key], source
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
            or settings.live_gpu != "none" or settings.live_avatar != "none"
            or settings.video_renderer != "none" or settings.live_speech_port != 0):
        raise ValueError("sales-pilot-local requires local loopback, SALES_NANCY=1, CPU speech, and all live/video providers off")
