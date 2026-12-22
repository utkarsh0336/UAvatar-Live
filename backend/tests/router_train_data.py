"""Authored training data for the local router (Qwen3.5-4B LoRA). Original utterances written for this task
(2026-12-22), expanded with spoken-style prefixes, casing and ASR-like product spellings. Holdouts A-E and the
router gold set are test-only: any example whose word set is within Jaccard 0.8 of a holdout turn is dropped.

    python -m tests.router_train_data <out_dir>     -> router_train.jsonl, router_dev.jsonl, stats.json
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

from uav_backend.sales_router import CARDS, LOCAL_PROMPT, ROUTES

HOLD = Path(__file__).resolve().parent / "fixtures" / "sales" / "phase2_holdout"

MOD = {  # card -> spoken names (ASR-like variants included)
    "UOBJECTIVE": ["UObjective", "you objective", "the objectives module"],
    "UENGINE": ["UEngine", "you engine", "the workflow automation module"],
    "UPINGME": ["UPingMe", "you ping me", "the team chat module"],
    "UDO": ["UDo", "U Do", "the tasks module"],
    "URECORDS": ["URecords", "you records", "the records module"],
    "UFORMS": ["UForms", "you forms", "the forms module"],
    "UAPPROVE": ["UApprove", "you approve", "the approvals module"],
    "UDASHVIEW": ["UDashView", "you dash view", "the dashboards module"],
}
MOD_Q = ["what's {m} all about", "explain {m} to me", "tell me a bit about {m}", "what is {m} used for",
         "how does {m} help a team", "can you describe {m}", "give me the short version of {m}", "what's the point of {m}",
         "i keep hearing about {m}, what is it", "what job does {m} do"]
UCXO = ["UCXO", "ucxo", "U C X O"]

CARD_U = {
    "UCXO-OVERVIEW": ["what is {x} exactly", "explain {x} in simple words", "what problem does {x} solve",
                      "so what's the idea behind {x}", "who is {x} meant for", "sum up {x} for me",
                      "what kind of software is {x}", "tell me what {x} is", "why would a business pick {x}",
                      "what's {x} in a nutshell"],
    "UCXO-MODULES": ["what are the parts of {x}", "list the {x} modules", "which pieces come with {x}",
                     "what modules are inside {x}", "go through each {x} module", "how many modules does {x} have",
                     "what are all the components of {x}", "name the modules in {x}"],
    "UCXO-APPROVALS": ["how do approval flows work in {x}", "can {x} route things for sign off",
                       "does {x} handle approvals", "how would {x} manage our purchase approvals",
                       "explain approval workflows in {x}", "can managers approve requests in {x}",
                       "can {x} manage leave approvals for our staff"],
    "UCXO-RECORDS": ["does {x} do document control", "how does {x} handle our sops",
                     "can {x} keep controlled documents", "how are records managed in {x}",
                     "can we keep our standard operating procedures in {x}", "does {x} manage document revisions"],
    "UCXO-FORMS": ["can {x} turn our paper forms digital", "does {x} have digital forms",
                   "we fill everything on paper, can {x} replace that", "can our inspection checklists go digital in {x}",
                   "can staff fill forms on screen in {x}", "can {x} replace paper registers for our hotel"],
    "UBOSS-OVERVIEW": ["what is UBOSS", "who is the company behind {x}", "who built {x}", "what does UBOSS stand for",
                       "tell me about your company", "which company made this", "who are you guys as a company",
                       "what kind of company is UBOSS"],
    "UAVATAR-OVERVIEW": ["what is UAvatar AI", "tell me about UAvatar", "what's the avatar product",
                         "what does UAvatar do", "explain the digital avatar thing you make", "what is you avatar"],
    "UBOSS-DEMO": ["how can i see a demo", "how do i request a demo", "how do i reach someone at UBOSS",
                   "who do i contact for a demo", "is there a way to speak to a real person",
                   "how do i get in touch with your team", "how can i contact sales myself", "where do i ask for a pilot"],
    "UBOSS-OFFERINGS": ["what does UBOSS sell", "what products do you have", "what else do you offer",
                        "what's in your product line", "besides {x}, what do you make", "list your products",
                        "what are your offerings"],
    "UBOSS-CUSTOM": ["do you build custom solutions", "can you make something tailored for us", "do you do custom work",
                     "what are UBOSS custom solutions", "can UBOSS build a bespoke assistant for us",
                     "do you take on tailored projects"],
    "UCXO-PREVIEW": ["is there a preview of {x}", "can i see an example before deciding", "is there a sample i can look at",
                     "can i try a guided preview", "do you have a walkthrough i can watch", "is there something i can see first"],
}
ROUTE_U = {
    "unsupported": [
        "does {x} integrate with oracle", "can {x} work without internet", "is there an android app", "is {x} hipaa ready",
        "which cloud hosts the data", "how many users can {x} handle", "does it support tamil", "how long does setup take",
        "is {x} better than monday dot com", "can it process ten thousand requests a day", "does {x} have single sign on",
        "can we put our logo on the forms", "who are your biggest clients", "is UBOSS soc 2 audited",
        "does UApprove do e-signatures", "can UDashView export to excel", "what's your uptime", "is {x} gdpr compliant",
        "will it suit a hospital pharmacy", "can it read handwritten forms", "does {x} work with quickbooks",
        "what's the price per user", "how much is the yearly plan", "is there a trial period",
        "can the avatar speak spanish", "can the avatar look like me", "what latency does the avatar have",
        "do you have customers in dubai", "can it replace our erp", "does it run on premise", "what database does {x} use",
        "can {x} send sms alerts", "how is it better than jira", "what results have customers seen", "is it fda validated",
        "can {x} be white labelled", "does it support two factor login", "how quickly can you onboard us",
        "is {x} right for a ten person firm", "can it handle multiple currencies"],
    "data_policy": [
        "is this conversation being recorded", "do you save what i'm saying", "will my voice be used to train anything",
        "who can listen to this call", "what happens to my data after this", "are you storing this chat",
        "is my information shared with anyone", "do you keep a log of this call", "is this call used for ai training",
        "how is my personal data handled here", "will you remember this conversation tomorrow", "is the video being saved"],
    "action": [
        "can you email me the details", "send me the pricing sheet", "book a meeting for thursday",
        "please schedule a call with your sales team", "add me to your mailing list", "did you already send that",
        "save my phone number", "remember that we use oracle", "transfer me to a manager", "confirm my slot for monday",
        "text me the link", "put a demo on my calendar", "can you forward this to my boss", "note down my email please",
        "set up a call with your team for next week", "send it over on whatsapp", "can you share the brochure by mail",
        "lock in friday at ten", "have you booked it", "call me back tomorrow", "connect me to your team right now",
        "make a note that i'm interested"],
    "hold": [
        "hang on a second", "give me a moment", "wait please", "not right now", "i'm busy at the moment",
        "can we do this later", "let me think, not now", "one moment please", "maybe some other time", "not this week",
        "i'm in the middle of something", "later please", "we'll circle back another day", "hold that thought",
        "not yet", "busy right now, sorry"],
    "competitor": [
        "we already use salesforce", "we built our own tool", "we're happy with zoho", "why should we switch",
        "convince me", "we have sap for this already", "our current system works fine", "we use jira for all of this",
        "another vendor already covers this", "we've got a homegrown app", "what makes you different from what we have",
        "we just signed with a competitor", "our team loves the tool we use", "we already pay for monday dot com"],
    "price_objection": [
        "that sounds too expensive", "we don't have budget", "it's out of our price range", "we can't afford it this year",
        "too pricey for us", "our budget is frozen", "can you give us a discount", "what if we pay upfront, any discount",
        "can you knock fifteen percent off", "a rival offered a better deal, beat it", "money is tight right now",
        "that's more than we want to spend"],
    "context": [
        "we're a forty person manufacturing firm", "approvals happen over email today", "we have three warehouses",
        "my team handles hospital procurement", "we track tasks in excel", "our auditors keep finding missing signatures",
        "we're a family run pharmacy chain", "most of our staff work in the field", "we run on paper checklists",
        "i lead operations at a logistics startup", "our month end close takes two weeks", "we have about two hundred employees",
        "the bottleneck is finance sign off", "our school has four campuses", "we lose time chasing people for updates"],
    "where_to_start": [
        "where should we start", "what would you recommend first", "what's a good first step", "which module first",
        "if we tried it, where do we begin", "what's the best place to start", "how would you suggest we begin",
        "what should we try first", "what's step one", "where would a small team start"],
    "coaching": [
        "how do i handle a customer who says no", "tips for cold calling", "how should i follow up with leads",
        "how do i close a sale", "what's the best way to open a sales pitch", "how do i get past a gatekeeper",
        "how do i handle a price objection from my client", "how can i sound less pushy on calls",
        "what should i ask in a first meeting with a buyer", "how do i leave a good voicemail",
        "how do i qualify a lead quickly", "how do i ask for referrals", "how should i present a demo to a ceo",
        "my prospect keeps delaying, what do i do", "how do i negotiate payment terms with a buyer",
        "how do i keep my pipeline moving"],
    "general": [
        "what's the weather like", "tell me a joke", "what is machine learning", "how are you today", "hello",
        "what's the capital of france", "what does erp mean", "who are you", "is this a bot", "good morning",
        "what time is it there", "okay", "got it", "interesting", "what is a crm", "thanks for explaining", "hmm, okay",
        "what's two plus two", "do you like your job", "what is cloud computing"],
    "goodbye": [
        "bye", "thanks, that's everything", "i have to go now", "okay goodbye", "end the call please", "talk to you later",
        "that's it from me", "i'm going to hang up", "gotta run, bye", "alright, take care", "stop selling to me",
        "i'm not interested, stop", "please don't pitch me again", "no meeting, thanks, i'm done", "don't call me again",
        "i'll pass, goodbye"],
}
PREFIX = ["", "", "", "so ", "okay, ", "um, ", "quick question, ", "sorry, ", "hi nancy, ", "and ", "right, ", "well, "]
PREVIOUS = ["", "", "", "What does UCXO do?", "We use paper for approvals.", "Is this call recorded?", "How much is it?",
            "Tell me about UForms.", "I run a small clinic.", "Can you email me?", "Hold on.", "Who makes UCXO?"]


def norm(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def holdout_turns() -> list[set[str]]:
    out = []
    for f in sorted(HOLD.glob("holdout_*.json")):
        for d in json.loads(f.read_text(encoding="utf-8"))["dialogues"]:
            out += [norm(t["say"]) for t in d["turns"] if t.get("say")]
    return out


def label(route: str, card: str | None = None) -> str:
    return json.dumps({"route": route, "card": card})


def expand(base: str, rng: random.Random) -> str:
    s = rng.choice(PREFIX) + base
    s = s[0].upper() + s[1:] if rng.random() < 0.6 else s
    return s + rng.choice(["?", "?", ".", ""]) if "?" not in s else s


def main() -> int:
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261222)
    rows = []
    for card, names in MOD.items():
        for m in names:
            for q in rng.sample(MOD_Q, 6):
                rows.append((q.format(m=m), label("card", card)))
    for card, qs in CARD_U.items():
        for q in qs:
            for x in rng.sample(UCXO, 2) if "{x}" in q else [""]:
                rows += [(q.format(x=x), label("card", card))] * 3  # fewer base phrasings: more spoken variants
    for route, qs in ROUTE_U.items():
        for q in qs:
            for x in rng.sample(UCXO, 2 if route == "unsupported" else 1) if "{x}" in q else [""]:
                rows += [(q.format(x=x), label(route))] * 2
    seen, ex, dropped = set(), [], 0
    held = holdout_turns()
    for text, lab in rows:
        utt = expand(text, rng)
        words = norm(utt)
        if not words or any(len(words & h) / len(words | h) >= 0.8 for h in held if h):
            dropped += 1
            continue
        if (utt.lower(), lab) in seen:
            continue
        seen.add((utt.lower(), lab))
        user = json.dumps({"previous_buyer_utterance": rng.choice(PREVIOUS), "latest_buyer_utterance": utt})
        ex.append({"messages": [{"role": "system", "content": LOCAL_PROMPT}, {"role": "user", "content": user},
                                {"role": "assistant", "content": lab}]})
    for e in ex:
        obj = json.loads(e["messages"][2]["content"])
        assert obj["route"] in ROUTES and (obj["card"] is None or obj["card"] in CARDS), obj
    rng.shuffle(ex)
    n_dev = max(40, len(ex) // 10)
    for name, part in (("router_dev.jsonl", ex[:n_dev]), ("router_train.jsonl", ex[n_dev:])):
        (out / name).write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in part), encoding="utf-8")
    counts: dict[str, int] = {}
    for e in ex:
        o = json.loads(e["messages"][2]["content"]); k = o["route"] if o["route"] != "card" else "card:" + o["card"]
        counts[k] = counts.get(k, 0) + 1
    stats = {"examples": len(ex), "dev": n_dev, "dropped_near_holdout": dropped, "per_label": dict(sorted(counts.items()))}
    (out / "stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
