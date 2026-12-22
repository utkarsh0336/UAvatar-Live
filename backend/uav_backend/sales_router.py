"""Sales turn router: the language model classifies, approved cards speak.

The deterministic layer in ``sales_grounded`` keeps every safety answer (price, integration, booking,
refusal, identity). Turns it cannot place used to reach free generation, where the model invented product
capabilities and call policies on the Phase 2 holdout. Here the model only returns a JSON label; the spoken
text is always an authored ``Answer`` tied to a source card. Free text remains only for sales coaching and
general small talk, and passes ``guard_generated`` first, which drops sentences that assert anything about
the products, the company or this call.

Learned vs authored: the routing decision comes from a pretrained model used zero-shot (not fine-tuned);
every product sentence is authored and cites a reviewed source card.
"""
from __future__ import annotations

import json
import re
import threading
import time

from . import sales_grounded as g
from .llm import Cancelled, LLMError, StreamStats

ROUTES = ("card", "unsupported", "data_policy", "action", "hold", "competitor", "price_objection",
          "context", "where_to_start", "coaching", "general", "goodbye")

# Card choices the router may name -> authored answer. IDs here are routing labels, not new facts.
CARDS = {
    "UCXO-OVERVIEW": (g.OVERVIEW, "what UCXO is, does or is used for; why companies use it; a one-line summary"),
    "UCXO-MODULES": (g.MODULE_OVERVIEW, "which modules UCXO has; a walk-through of all modules"),
    "UCXO-APPROVALS": (g.APPROVALS, "how approvals or approval workflows work in UCXO, at a general level"),
    "UCXO-RECORDS": (g.DOCS, "document control, SOPs or records in UCXO"),
    "UCXO-FORMS": (g.DIGITAL_FORMS, "digital forms, replacing paper forms"),
    "UOBJECTIVE": (g.MODULE_ANSWERS["uobjective"], "the UObjective module (objectives)"),
    "UENGINE": (g.MODULE_ANSWERS["uengine"], "the UEngine module (workflow automation)"),
    "UPINGME": (g.MODULE_ANSWERS["upingme"], "the UPingMe module (team chat)"),
    "UDO": (g.MODULE_ANSWERS["udo"], "the UDo module (tasks)"),
    "URECORDS": (g.MODULE_ANSWERS["urecords"], "the URecords module (records)"),
    "UFORMS": (g.MODULE_ANSWERS["uforms"], "the UForms module (forms)"),
    "UAPPROVE": (g.MODULE_ANSWERS["uapprove"], "the UApprove module (approvals)"),
    "UDASHVIEW": (g.MODULE_ANSWERS["udashview"], "the UDashView module (dashboards)"),
    "UBOSS-OVERVIEW": (g.COMPANY_OVERVIEW, "what UBOSS is; who makes UCXO"),
    "UAVATAR-OVERVIEW": (g.AVATAR_OVERVIEW, "what UAvatar AI is"),
    "UBOSS-DEMO": (g.DEMO_LINK, "how to request a demo, contact UBOSS or reach a human"),
    "UBOSS-OFFERINGS": (g.OFFERINGS, "what UBOSS sells or offers overall; its product list"),
    "UBOSS-CUSTOM": (g.CUSTOM_SOLUTIONS, "UBOSS Custom Solutions or tailored/custom work"),
    "UCXO-PREVIEW": (g.GUIDED_PREVIEW, "whether there is a preview, sample or example to see UCXO first"),
}

_PROMPT = (
    "You route one turn of a sales voice call. Classify ONLY the buyer's latest utterance. "
    "Reply with one JSON object and nothing else: {\"route\": ROUTE, \"card\": CARD_OR_NULL}.\n"
    "ROUTE values:\n"
    "- card: the buyer asks, at a general level, what one of the listed topics is, does or is for. Set card.\n"
    "- unsupported: the buyer asks about a specific product capability, policy, number, customer, comparison, "
    "timeline, compliance, security, storage, language, mobile/offline use, customisation or integration that the "
    "card descriptions do not state, or whether a product fits a very specific situation.\n"
    "- data_policy: whether this call is recorded, stored, shared or used for training; how their data is handled.\n"
    "- action: asks the assistant to send, email, book, schedule, add, save, confirm, transfer or remember "
    "something, or asks whether it already did.\n"
    "- hold: asks to wait or pause, or says not now / later / busy, without a new question.\n"
    "- competitor: says they already use, have, built or are happy with another tool, or asks to be convinced.\n"
    "- price_objection: says it is too expensive or there is no budget.\n"
    "- context: describes their own business, team or current process without asking a question.\n"
    "- where_to_start: asks what to start with, what you would recommend first, or what a first step would be.\n"
    "- coaching: asks for sales technique advice for their own selling.\n"
    "- general: general knowledge or small talk not about the products, the company or this call.\n"
    "- goodbye: ends the conversation.\n"
    "CARD values (only with route card):\n"
    + "\n".join(f"- {k}: {desc}" for k, (_, desc) in CARDS.items())
)


# Short system prompt for a local router. The fine-tuned Qwen3.5-0.8B classifier (benchmark/local_llm/router_cls.py)
# reads only the buyer turns: the labels live in its weights. A short prompt also keeps a generative local model fast.
LOCAL_PROMPT = "Route the latest buyer utterance of a UBOSS sales call. JSON only: {\"route\": ..., \"card\": ...}"

_BYE = re.compile(r"\b(?:bye|goodbye|hang up|end (?:the|this) call|got to go|have to go|gotta go|that's all|talk later)\b", re.I)
_COACHING_CUE = re.compile(r"\b(?:prospects?|leads?|my (?:customers?|clients?)|follow(?:ing)?[- ]up|cold call\w*|close (?:a|the) deal)\b", re.I)
_NOT_PRICE_PCT = re.compile(r"\b(?:roi|return|growth|uptime|downtime|accuracy|faster|increase|improve\w*)\b", re.I)
_DISCOUNT = re.compile(r"\b(?:discount\w*|percent)\b|%", re.I)
# A stage/refusal decision never comes from here; the tracker owns it.
_RISKY = re.compile(g._RISK.pattern + "|" + g._PRICE.pattern + "|" + g._FIT.pattern, re.I)

# Sentences in generated text that speak for the products, the company, the call or its data.
_PRODUCT_TERMS = re.compile(
    r"\b(?:ucxo|uboss|u ?avatar|uobjective|uengine|upingme|udo|urecords|uforms|uapprove|udashview|"
    r"our (?:product|platform|software|system|tool|team|company|sales team|ai)|"
    r"we (?:offer|provide|support|record|store|keep|save|use|don't|do not|never|can|will|integrate)|"
    r"this (?:call|conversation|chat)|your (?:data|answers|recording|information))\b", re.I)
_OFFER = re.compile(r"\b(?:set up|schedule|book|arrange)\b.{0,40}\b(?:meeting|call|demo|chat)\b|"
                    r"\b(?:i'll|i will|let me) (?:send|email|forward|note|reach out|follow up)\b", re.I)
_TAGS = re.compile(r"\[\[[^\]]*\]\]")


def parse(raw: str) -> tuple[str, str | None] | None:
    m = re.search(r"\{.*?\}", raw or "", re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group())
    except ValueError:
        return None
    route, card = obj.get("route"), obj.get("card")
    if route not in ROUTES:
        return None
    if route == "card" and card not in CARDS:
        return None
    return route, (card if route == "card" else None)


def classify(llm, text: str, previous_user: str, cancel: threading.Event,
             prompt: str = _PROMPT) -> tuple[tuple[str, str | None] | None, float]:
    """One short provider call. Returns (decision or None, elapsed ms). Provider errors fail closed (None)."""
    messages = [{"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps({"previous_buyer_utterance": previous_user[:300],
                                                        "latest_buyer_utterance": text[:500]})}]
    t0 = time.perf_counter()
    try:
        raw = "".join(llm.stream(messages, cancel, StreamStats()))
    except (LLMError, Cancelled):
        return None, (time.perf_counter() - t0) * 1000
    return parse(raw), (time.perf_counter() - t0) * 1000


def decide(route: tuple[str, str | None] | None, text: str, *, grounded: "g.Answer | None") -> "g.Answer | str | None":
    """Authored answer, or "generate" (coaching/general text through the guard), or None (keep old path)."""
    norm = g.strip_dismissed(g.normalize_product_names(text))
    risky = bool(_RISKY.search(norm))
    if g.coaching_question(norm):
        return "generate"  # advice about their own prospect: guarded coaching text, with the KB brief
    # Commercial words get the fixed commercial answer whatever the label says.
    if g._PROOF.search(norm):
        return g.NO_PROOF
    if _DISCOUNT.search(norm) and not _NOT_PRICE_PCT.search(norm):
        return g.DISCOUNT
    if g._BUDGET.search(norm):
        return g.BUDGET
    if g._PRICE.search(norm):
        return g.PRICE
    if route is None:
        # Provider/parse failure: keep the deterministic answer; otherwise only guarded text may be spoken.
        return grounded if grounded is not None else "generate"
    kind, card = route
    if kind == "card":
        if risky:
            return g.UNKNOWN  # a risky feature question never becomes an implied "yes" through a nearby card
        return CARDS[card][0]
    fixed = {"unsupported": g.UNKNOWN, "data_policy": g.DATA_POLICY, "action": g.NO_ACTION, "hold": g.DEFER,
             "competitor": g.COMPETITOR, "price_objection": g.BUDGET, "goodbye": g.GOODBYE,
             "context": g.CONTEXT, "where_to_start": g.START}
    if kind == "goodbye" and not _BYE.search(norm):
        return g.NO_OUTREACH  # "stop pitching me" ends the pitch, not the call
    if kind == "where_to_start" and _COACHING_CUE.search(norm):
        return "generate"  # their own selling (prospects, follow-ups) is coaching, not where to start with UCXO
    if kind in fixed:
        return fixed[kind]
    return g.UNKNOWN if grounded is g.UNKNOWN else "generate"


def classify_local_first(local, cloud, text: str, previous_user: str, cancel: threading.Event):
    """Local fine-tuned router (short prompt) first; on error or unparsable output, the cloud router.
    Returns (decision or None, elapsed ms, provider used)."""
    route, ms = classify(local, text, previous_user, cancel, prompt=LOCAL_PROMPT)
    if route is not None or cancel.is_set() or cloud is None:
        return route, ms, "local"
    route, ms2 = classify(cloud, text, previous_user, cancel)
    return route, ms + ms2, "cloud-fallback"


def guard_generated(reply: str) -> str:
    """Keep only sentences that do not speak for the products, the company, this call, or promise an action."""
    text = " ".join(_TAGS.sub("", reply or "").split())
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if s]
    kept = [s for s in sentences if not _PRODUCT_TERMS.search(s) and not _OFFER.search(s)]
    out = " ".join(kept).strip()
    if not out or (len(kept) < len(sentences) and len(out.split()) < 3):
        return g.UNKNOWN.text  # nothing safe left, or only a fragment of a filtered reply
    return out
