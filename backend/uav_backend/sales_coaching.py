"""Local author-written, one-sentence coaching cards for the eight Sales skills."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    references: tuple[str, ...]
    aliases: str
    reply: str


SKILLS = (
    Skill("M01-S01", "Cold calling", ("DS05", "DS25"), r"cold call(?:ing|s)?|outbound prospecting",
          "Say why you're calling, ask if now is a good time, and respect a no."),
    Skill("M01-S02", "B2B discovery", ("DS06", "DS16", "DS17", "DS18", "DS19", "DS29"),
          r"b2b discovery|discovery call(?:s)?|b2b sales|sales discovery",
          "Start by asking how the buyer works today and which problem is worth solving first."),
    Skill("M01-S03", "B2C sales", ("DS12", "DS13", "DS14", "DS15", "DS21", "DS28"),
          r"b2c sales|retail selling|consumer sales",
          "Ask what the shopper needs, then compare the options that fit without adding pressure."),
    Skill("M01-S04", "Product demonstrations", ("DS07", "DS23"), r"product demo(?:s|nstration|nstrations)?|sales demo(?:s)?",
          "Show one workflow the buyer cares about, then check whether it solved their problem."),
    Skill("M01-S05", "Objection handling", ("DS08", "DS22", "DS26", "DS27"),
          r"objection handling|sales objection(?:s)?|handl(?:e|ing) (?:a |sales )?objection(?:s)?",
          "Acknowledge the objection and ask what is holding the buyer back before proposing a solution."),
    Skill("M01-S06", "Negotiation", ("DS09", "DS20"), r"(?:sales )?negotiation|negotiat(?:e|ing) (?:a )?(?:sale|deal)",
          "Find out which terms matter most, then discuss a tradeoff without promising terms you can't approve."),
    Skill("M01-S07", "Closing", ("DS04", "DS10"), r"(?:sales )?clos(?:e|ing) (?:a |the )?(?:sale|deal)|sales closing",
          "Agree on the buyer's next step in plain language without claiming the deal is done."),
    Skill("M01-S08", "Follow-up", ("DS11", "DS24"), r"sales follow[ -]?up|customer follow[ -]?up|follow[ -]?up (?:after a sales call|with a buyer)",
          "With their permission, recap the agreed next step and confirm when they want to hear from you."),
)
FUNNEL = "A sales funnel shows how potential buyers move from first hearing about a product to deciding whether to buy."
_PREFIX = r"(?:please )?(?:what is (?:an? )?|what are |how (?:do|should|can) i |explain |tell me about |give me (?:a |one )?tip (?:for|on) )"
_PATTERNS = tuple((re.compile(_PREFIX + r"(?:" + s.aliases + r")(?: in sales)?[?.! ]*", re.I), s) for s in SKILLS)


def lookup_skill(text: str) -> Skill | None:
    return next((skill for rx, skill in _PATTERNS if rx.fullmatch(text.strip()[:220])), None)


def lookup_funnel(text: str) -> str | None:
    if re.fullmatch(r"(?:what is (?:a |the )?|explain (?:a |the )?)sales funnel[?.! ]*", text.strip(), re.I):
        return FUNNEL
    return None

# Original practice language, not product policy or a promise by Nancy.
PRACTICE_REPLIES = {
    "M01-S01": "Start with a permission check. Say why you called, ask if they can spare a minute, and stop if they say no.",
    "M01-S02": "Ask the buyer how the work gets done today. Then ask who owns the decision and which problem matters most.",
    "M01-S03": "Ask what the shopper needs and what they want to spend. Compare only the choices that fit, without pressuring them.",
    "M01-S04": "Pick one buyer workflow for the demo. Show the steps, then ask whether the result covers what they needed.",
    "M01-S05": "Acknowledge that it feels expensive. Ask what they're comparing it with before you talk through options.",
    "M01-S06": "Ask which term matters most. Offer a tradeoff you can actually approve, and don't promise a concession you can't make.",
    "M01-S07": "Ask whether they want a next step. If they do, agree on one action and who owns it, without treating it as a sale.",
    "M01-S08": "If they agreed to follow-up, recap the need and the next action. If they declined, don't send another pitch.",
}
# Distilled from the dataset knowledge base (owner decision 2026-12-22: every source may be ingested). Original
# wording, no copied text. Evidence: DS05 p2,p17 | DS16 p1,p5 | DS06 p11 | DS25 p2 | DS13 p2,p11,p12 | DS07 p5,p7 |
# DS08 p5,p6,p15 | DS20 p2 | DS10 p8 | DS14 p2,p3,p5 | DS04 p149 (private index sales-kb-index/sales_full.sqlite).
# Coaching turns only; it carries no product facts, prices or results.
COACHING_BRIEF = (
    "Sales coaching notes from the UBOSS sales knowledge base. Use them only when the visitor asks for sales "
    "advice: give one or two practical tips in your own words, not a list.\n"
    "Cold calls: say who you are and why you are calling in one line, ask if they have a moment, and accept a "
    "no. On voicemail, give your name, company and the need you can help with, without selling.\n"
    "Discovery: ask open questions in order: their situation, the problem, what the problem costs them, then "
    "what solving it would be worth. Listen more than you talk and build on their last answer.\n"
    "Demos: learn who will watch and what hurts first, then show the one workflow that fixes it and check it did.\n"
    "Objections: pause and ask one question before answering; a price objection often hides a concern about "
    "value, risk or justifying the spend. Weigh risk against reward instead of arguing.\n"
    "Negotiation: trade rather than give; tie any concession to one from the other side, and learn which terms "
    "matter most to them.\n"
    "Closing: don't ask too early, skip an objection, push, or end without a clear next step the buyer owns.\n"
    "Follow-up: plan a cadence, bring something useful each time, recap the agreed next step, and stop on a no.\n"
    "Online shoppers: show the full cost early, since surprise shipping or fees drive checkout abandonment, and "
    "keep checkout free of distractions and forced sign-ups.\n"
    "Business buyers: map who decides, who influences and who controls access before you pitch.\n"
)
COACHING_ROUTES = ("coaching", "where_to_start")


def with_brief(system: str, route, text: str = "") -> str:
    """Coaching turns get the distilled playbook; every other turn keeps its prompt unchanged."""
    from .sales_grounded import coaching_question
    coaching = bool(route and route[0] in COACHING_ROUTES) or coaching_question(text)
    return system + "\n" + COACHING_BRIEF if coaching else system


PRACTICE_CLARIFY = "Which sales skill do you want to practice: opening, discovery, demo, objections, negotiation, closing, or follow-up?"
