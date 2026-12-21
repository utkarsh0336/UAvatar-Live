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
PRACTICE_CLARIFY = "Which sales skill do you want to practice: opening, discovery, demo, objections, negotiation, closing, or follow-up?"
