"""Narrow, source-bound Sales rehearsal. Not training, an LLM, or an approved facts catalogue."""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass

from .llm import Cancelled, StreamStats
from .sales import OFFER_CUT_NOTE, STAGE_NOTES, classify
from .sales_kb import AVATAR, COMPANY, FORMS, REVIEW, normalize_product_names
from .sales_grounded import COMPANY_OVERVIEW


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

    def __init__(self, tts, replies=None, *, whole_reply=False, background=False, log=None):
        self.tts = tts
        self.sample_rate = tts.sample_rate
        self.first_chunks = {}
        self.ready = threading.Event()
        items = list(COPY.values() if replies is None else replies)
        if background:
            # Hosted: ~200 phrases took 3.4 min on 4 CPUs (6+ min on 2), and the site was down for all of it
            # during a deploy. Serve at once; until a phrase is cached it is synthesized on demand.
            threading.Thread(target=self._fill, args=(items, whole_reply, log), daemon=True,
                             name="speech-prewarm").start()
        else:
            self._fill(items, whole_reply, log)

    def _fill(self, items, whole_reply, log=None) -> None:
        from .speech import SentenceChunker, clean_for_speech

        t0 = time.perf_counter()
        for reply in items:
            if whole_reply:
                first = clean_for_speech(reply)
            else:
                c = SentenceChunker()
                first = (c.feed(reply) + c.flush())[0]
            if first not in self.first_chunks:
                pcm = self.tts.synthesize(first).copy()
                pcm.setflags(write=False)
                self.first_chunks[first] = pcm
        self.ready.set()
        if log:
            log(f"speech prewarm: {len(self.first_chunks)} phrases in {time.perf_counter() - t0:.0f}s")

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


def _allowed_live_gpu() -> set[str]:
    """An owner-approved live GPU run (Phase 3) may add the RunPod provider; its spending caps, approval date and
    stop time are enforced by gpu_manager (fail closed). Without the explicit flag, local Sales stays CPU-only."""
    import os
    return {"none", "runpod"} if os.environ.get("SALES_LIVE_GPU_APPROVED") == "1" else {"none"}


def validate_hosted_sales(settings) -> None:
    """The hosted site (groq-sales): the local pilot's Sales pipeline, the official Groq endpoint, SALES_NANCY=1."""
    if settings.deploy_mode != "hosted" or not settings.sales_nancy:
        raise ValueError("groq-sales is the hosted Sales provider: it needs DEPLOY_MODE=hosted and SALES_NANCY=1")
    if not settings.groq_api_key.strip().startswith("gsk_"):
        raise ValueError("groq-sales needs GROQ_API_KEY in the private env file")
    if settings.groq_base_url != "https://api.groq.com/openai/v1":
        raise ValueError("Hosted Sales sends Groq requests only to the official HTTPS endpoint.")


def validate_local_settings(settings) -> None:
    """Must run before speech/renderer setup; refusing is safer than overriding unknown config."""
    if (settings.deploy_mode != "local" or settings.host not in ("127.0.0.1", "localhost")
            or not settings.sales_nancy
            or settings.whisper_device not in (("cpu", "cuda") if settings.llm_provider == "groq-sales-local" else ("cpu",))
            or settings.live_gpu not in _allowed_live_gpu() or settings.live_avatar not in {"none", "local-fixture"}
            or settings.video_renderer != "none" or settings.live_speech_port != 0):
        raise ValueError("Local Sales requires loopback, SALES_NANCY=1, CPU speech, and no real live/video provider")
    if settings.llm_provider == "groq-sales-local":
        if not settings.groq_free_plan_confirmed or not settings.groq_api_key.strip().startswith("gsk_"):
            raise ValueError("Groq blocked: verify Free Plan and configure the key in the ignored local env file.")
        if settings.groq_base_url != "https://api.groq.com/openai/v1":
            raise ValueError("Local Sales will send Groq requests only to the official HTTPS endpoint.")
