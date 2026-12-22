"""Local pilot index: only concise public product facts, no imported private files."""
from dataclasses import dataclass
import re

REVISION = "nancy-sales-kb-2026-12-22-v4"
REVIEW = "owner_review_pending"
UBOSS_HOME = "https://ubossai.com/"
UCXO_HOME = "https://ucxo.ai/"
UCXO = "https://ubossai.com/products/ucxo"
UAVATAR = "https://ubossai.com/products/ai-avatar"
CONTACT = "https://ubossai.com/contact"


@dataclass(frozen=True)
class Card:
    id: str
    source: str
    fact: str


COMPANY = Card("UBOSS-OVERVIEW-01", UBOSS_HOME,
               "UBOSS AI stands for Universal Business Operating Software System. "
               "It builds UCXO for business workflows and UAvatar AI for digital avatar conversations.")
MODULES = Card("UCXO-MODULES-01", UCXO_HOME,
               "The public UCXO site lists eight modules for objectives, workflow automation, team chat, tasks, "
               "records, forms, approvals, and dashboards. Do not infer a customer's setup or connector.")
MODULES_CARDS = {
    "uobjective": Card("UCXO-UOBJECTIVE-01", UCXO_HOME, "UObjective helps teams set and track business objectives."),
    "uengine": Card("UCXO-UENGINE-01", UCXO_HOME, "UEngine helps automate repetitive steps in business workflows."),
    "upingme": Card("UCXO-UPINGME-01", UCXO_HOME, "UPingMe is for business chat and team collaboration."),
    "udo": Card("UCXO-UDO-01", UCXO_HOME, "UDo helps teams assign, prioritize, and track tasks."),
    "urecords": Card("UCXO-URECORDS-01", UCXO_HOME, "URecords helps teams organize business records and documents."),
    "uforms": Card("UCXO-UFORMS-01", UCXO_HOME, "UForms helps turn paperwork into digital forms."),
    "uapprove": Card("UCXO-UAPPROVE-01", UCXO_HOME, "UApprove helps manage approvals based on who needs to sign off."),
    "udashview": Card("UCXO-UDASHVIEW-01", UCXO_HOME, "UDashView provides dashboards to track business performance."),
}
COVERAGE = Card("UCXO-OVERVIEW-01", UCXO,
                "UCXO is for business workflow management, including approval workflow automation, "
                "document control, and digital forms and records.")
RECORDS = Card("UCXO-RECORDS-01", UCXO,
               "The UCXO product page describes SOP and document control, and digital forms and records. "
               "The source does not establish versioning behavior, edit or archive actions, automatic distribution, "
               "permissions, latest-copy guarantees, workflows for specific customers or certification. "
               "For an example, describe a workflow to evaluate, not a button, behavior or automatic outcome.")
AVATAR = Card("UAVATAR-OVERVIEW-01", UAVATAR,
              "UBOSS describes UAvatar AI as a digital avatar designed for natural human-AI interaction. "
              "Do not infer real-time rendering capabilities or the call mode from this product description.")
# v4 (2026-12-22): dataset candidate facts FACT-001, FACT-007, FACT-003/010 (first-party public pages, verified
# 2026-12-18 by the dataset author). Paraphrased; owner review pending like every card here.
OFFERINGS = Card("UBOSS-OFFERINGS-01", UBOSS_HOME,
                 "The UBOSS website lists three offerings: UCXO.ai, UAvatar AI and Custom Solutions. "
                 "No commercial terms; separate products are not equated.")
CUSTOM = Card("UBOSS-CUSTOM-01", UBOSS_HOME,
              "UBOSS publicly describes Custom Solutions as scoped assistants and connected workflows tailored to "
              "customer needs. No promise of delivery, connectors, price or timeline.")
PREVIEW = Card("UCXO-PREVIEW-01", UCXO + "#guided-preview",
               "The UCXO page has a public guided preview that walks through a sample objective. It is an example "
               "workflow, not a live customer system, ERP sync or implementation proof.")
DEMO = Card("UBOSS-DEMO-01", CONTACT,
            "UBOSS has a public enquiry page for discussing UCXO demos and pilots. "
            "This call cannot send an enquiry, book, promise a response or collect contact details.")
FORMS = Card("UCXO-FORMS-01", UCXO,
             "UCXO includes digital forms and records. Do not infer specific form fields, automations or connectors.")
# Original short coaching policies, informed by the Sales catalogue.
# They are behavior, never evidence about product features.
_SALES_METHODS = (
    ("M01-S05", re.compile(r"\b(?:objections?|too expensive|outside (?:our|my) budget)\b", re.I),
     "Acknowledge the concern and ask one question to understand the tradeoff if they want to continue. Never invent a discount."),
    ("M01-S06", re.compile(r"\b(?:negotiat\w*|tradeoff|concession)\b", re.I),
     "Ask which tradeoff matters most. Never concede real terms or claim authorisation."),
    ("M01-S08", re.compile(r"\b(?:follow[ -]?up|send me|email|call me)\b", re.I),
     "Do not send, retain or promise follow-up. Respect refusal and only suggest a next step when invited."),
    ("M01-S04", re.compile(r"\b(?:demo|pilot|rollout|evaluate|try it)\b", re.I),
     "If they want a demonstration, focus on one workflow and one success measure. Never promise booking or access."),
    ("M01-S07", re.compile(r"\b(?:close the deal|next step|ready to buy)\b", re.I),
     "Confirm what they want next without pressure. State clearly that nothing is booked or purchased."),
    ("M01-S02", re.compile(r"\b(?:b2b|discovery|qualif\w*|procurement|buyer team)\b", re.I),
     "Ask one question about the present workflow or the people involved, not a pile of qualifying questions."),
    ("M01-S03", re.compile(r"\b(?:b2c|retail|shopper|consumer)\b", re.I),
     "Ask what the buyer needs, then compare options in plain language without pressure or invented policies."),
    ("M01-S01", re.compile(r"\b(?:cold call|cold calling|outbound prospecting)\b", re.I),
     "Say why the conversation is relevant, ask whether now is a good time, and respect a no."),
)
_FORMS = re.compile(r"\bforms?\b", re.I)
_UCXO = re.compile(r"\bu[ .-]*c[ .-]*x[ .-]*o\b|\b(?:approvals?|approval workflow)\b", re.I)
_UBOSS = re.compile(r"\buboss(?: ai)?\b", re.I)
_AVATAR = re.compile(r"\bu[ -]?avatar(?:[ -]live)?\b", re.I)
_DOCS = re.compile(r"\b(?:sops?|documents?|records?|forms?|revisions?)\b", re.I)
_DEMO = re.compile(r"\b(?:where|how)\b.{0,50}\b(?:enquire|request|arrange|contact|schedule|sign up)\b"
                   r".{0,55}\b(?:demo|pilot|uboss)\b", re.I)
_FOLLOWUP = re.compile(r"^(?:and |also |what about |how about |does it |can it |is it |tell me more)", re.I)
_PRICE = re.compile(r"\b(?:price|pricing|cost|budget|discount|quote|how much|commercial terms)\b", re.I)
_FIT = re.compile(r"\b(?:sap|oracle|erp|integration|integrate|connectors?)\b", re.I)


def normalize_product_names(text: str) -> str:
    """Only known spellings of the brand from local English speech tests."""
    text = re.sub(
        r"\b(?:u[ .-]*c[ .-]*x[ .-]*o|u[ .-]*x[ .-]*o|"
        r"you[ -]+(?:c[ .-]*x[ .-]*o|(?:see|sea)[ ,.-]+(?:x[ .-]*o|exo|ex[ .-]*(?:oh|o)|x[ .-]*oh)))"
        r"(?:\.ai| dot ai)?\b", "UCXO", text, flags=re.I)
    text = re.sub(r"\b(?:u[ .-]*boss|you[ .-]+boss)(?:[ .-]*ai)?\b", "UBOSS", text, flags=re.I)
    text = re.sub(r"\b(?:u[ .-]*avatar|you[ .-]+avatar)(?:[ .-]+(?:ai|live|life))?\b",
                  "UAvatar", text, flags=re.I)
    aliases = {
        "uobjective": "u objective", "uengine": "u engine", "upingme": "u ping me",
        "udo": "u do", "urecords": "u records", "uforms": "u forms",
        "uapprove": "u approve", "udashview": "u dash view",
    }
    for name, words in aliases.items():
        # Do not rewrite the ordinary phrase "you do" as a product.
        separated = r"[ .-]+".join(words.split())
        text = re.sub(rf"\b(?:{name}|{separated})\b", name, text, flags=re.I)
    return text


def lookup(text: str, previous_user: str = "") -> tuple[Card, ...]:
    """Keep context narrow; a new explicit product wins over the last question."""
    text = normalize_product_names(text[:512])
    previous_user = normalize_product_names(previous_user[:512])
    company = bool(_UBOSS.search(text))
    avatar = bool(_AVATAR.search(text))
    ucxo = bool(_UCXO.search(text))
    if not (company or avatar or ucxo) and _FOLLOWUP.search(text):
        company = bool(_UBOSS.search(previous_user[:512]))
        avatar = bool(_AVATAR.search(previous_user[:512]))
        ucxo = bool(_UCXO.search(previous_user[:512]))
    cards = []
    if _DEMO.search(text):
        cards.append(DEMO)
    if avatar:
        cards.append(AVATAR)
    if company and not (avatar or ucxo):
        cards.append(COMPANY)
    for name in re.findall(r"[a-z]+", text.casefold()):
        if name in MODULES_CARDS:
            cards.append(MODULES_CARDS[name])
    if ucxo:
        cards.append(FORMS if _FORMS.search(text) else RECORDS if _DOCS.search(text) else COVERAGE)
    return tuple(cards[:2])


def context(text: str, previous_user: str = "") -> str:
    cards = lookup(text, previous_user)
    lines = ["Product facts for this local voice turn:"]
    lines.extend(card.fact for card in cards)
    if not cards:
        lines.append("No relevant product facts found. For a general definition or ordinary example, answer directly from general knowledge, without asserting company features. Ask a brief clarifying question only if the meaning changes the answer; state unconfirmed company claims plainly.")
    if _PRICE.search(text):
        lines.append('For pricing, say "I don\'t have confirmed pricing." Never say pricing is unset, unavailable in the business, free, or not yet decided.')
    if _FIT.search(text):
        lines.append('For ERP fit, say "I can\'t confirm a live integration." Do not imply it exists or is impossible.')
    methods = [note for _, pattern, note in _SALES_METHODS if pattern.search(text)]
    if methods:
        lines.append("Sales technique, not a product fact. Never override the visitor's refusal: " + " ".join(methods[:2]))
    lines.append("Only state what the selected facts explicitly support. Do not infer reminders, notifications, or automatic approval from workflow automation. Do not read source metadata aloud.")
    return "\n".join(lines) + "\n"
