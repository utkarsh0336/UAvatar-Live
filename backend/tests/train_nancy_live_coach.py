"""Fit the narrow local coaching router on authored/fictional material; never train on holdout."""
import json
import os
from pathlib import Path
from uav_backend.sales_coach_model import MODEL_FILE, classify, fit

TRAIN = {
 "M01-S01": [
  "open a cold call to a stranger", "uninvited outbound telephone introduction",
  "interrupting a busy prospect with unsolicited phone outreach", "introduce myself when a stranger picks up the phone",
  "first ten seconds calling a prospect who does not know me", "permission opening for cold outreach",
  "calling a stranger for first time instead of pitching immediately", "cold prospecting call opener",
 ],
 "M01-S02": [
  "ask discovery questions for business to business sales", "qualify a company purchasing team",
  "identify the decision maker and understand current workflow", "enterprise discovery with the buyer committee",
  "find workflow pain and find who controls enterprise procurement", "ask the buyer about their current process and constraints",
  "learn the procurement stakeholders in a B2B evaluation", "understand company needs before recommending a solution",
 ],
 "M01-S03": [
  "assist a retail shopper choosing a product", "compare two options for an individual consumer",
  "understand a shopper's needs at the store", "help a consumer decide at a retail counter",
  "guide an undecided shopper without pressure", "match product options to the consumer's actual needs",
  "shopper choosing between two suitable options", "retail buyer considering which item suits them",
 ],
 "M01-S04": [
  "demonstrate a workflow to a buyer", "show the customer a product demonstration",
  "prepare a short demo with one example workflow", "walk the customer through the feature they care about",
  "deliver a software demo using a practical product example", "run one relevant demo for a sales meeting",
  "show the demo workflow and check it meets their needs", "product walkthrough demonstration",
 ],
 "M01-S05": [
  "respond when a buyer says the price is too expensive", "handle price objections without discounting immediately",
  "acknowledge a skeptical buyer's objection", "buyer objects because they already have a solution",
  "understand buyer hesitation instead of arguing", "respond to pushback about switching costs",
  "buyer objects and says the budget is tight", "respond to a customer's cost concern",
 ],
 "M01-S06": [
  "negotiate a tradeoff without promising a discount", "exchange concessions in a sales negotiation",
  "negotiate commercial terms and trade scope against price", "find a fair tradeoff in contract terms",
  "buyer requests a concession in exchange for a commitment", "negotiate with procurement over terms",
  "trade scope and timeline rather than cutting price repeatedly", "handle bargaining over commercial concessions",
 ],
 "M01-S07": [
  "close a deal without promising a sale", "ask the interested buyer to agree the next step",
  "confirm a decision after they say they are ready", "move an interested buyer to a mutually agreed next step",
  "finish a sales conversation with one concrete next step", "check who owns the action as the deal closes",
  "an interested buyer is ready and wants to decide what happens next", "agree the next step at the end of a sale",
 ],
 "M01-S08": [
  "follow up after a sales conversation with permission", "write a recap after the meeting that confirms the agreed action",
  "summarize the last call in a follow-up note", "buyer gave permission to hear from me next week",
  "recap agreed actions after a sales meeting with permission", "follow-up timing after an agreed call",
  "help send a useful recap without pressuring a quiet lead", "draft a summary of a past meeting with clear next contact",
 ],
}

HOLD = (
 ("M01-S01","Coach me on the first thing I say to an unfamiliar prospect on an outbound call."),
 ("M01-S01","Help me practice an unsolicited phone introduction; the person has never heard of me."),
 ("M01-S02","Coach me on finding the procurement decision maker and understanding the company's process."),
 ("M01-S02","Help me practice discovery with the enterprise purchasing committee."),
 ("M01-S03","Coach me through helping a shopper compare suitable options at a store."),
 ("M01-S03","Help me practice guiding an individual retail consumer who is still undecided."),
 ("M01-S04","Coach me through a product walkthrough that shows one workflow."),
 ("M01-S04","Help me practice a software demo built around a practical buyer example."),
 ("M01-S05","Coach me on responding when the prospect says my offer is too expensive."),
 ("M01-S05","Help me practice handling pushback about switching costs from our buyer."),
 ("M01-S06","Coach me through discussing commercial concessions without giving away the price."),
 ("M01-S06","Help me practice trading scope for better terms during a negotiation."),
 ("M01-S07","Coach me on choosing the next step once an interested buyer is ready to move forward."),
 ("M01-S07","Help me practice getting agreement on the next action before we close the deal."),
 ("M01-S08","Coach me on writing a useful recap after the call when the buyer agreed to hear from me."),
 ("M01-S08","Help me practice a concise follow-up note with permission after our sales meeting."),
)

CONTROLS = (
 "Do you support SAP and can I get a quote?",
 "Coach me on how much UCXO costs.",
 "Coach me on medical diagnosis for a sore throat.",
 "Help me practice cooking fried rice.",
 "Coach me through my stretching routine.",
 "Coach me on choosing the right answer.",
 "What is objection handling?",
 "The product is expensive.",
 "Coach me to send an invitation or book a meeting.",
 "Help me practice.",
 "Coach me on getting their email address.",
 "Coach me on removing a password from a file.",
 "I am not interested in another call.",
 "Help me practice choosing which chords to play on guitar.",
)

def main():
    root=Path(os.environ["LOCALAPPDATA"])/"UAvatarLivePhase2"
    path=root/"v4-reviewed-subset"/"roleplays.jsonl"
    if path.stat().st_size>100_000:
        raise ValueError("Not the small reviewed roleplay subset.")
    games=[json.loads(x) for x in path.read_text(encoding="utf8").splitlines() if x]
    archive={k:[] for k in TRAIN}
    for game in games:
        label="M01-"+game["skill_id"]
        if label not in archive or game["split"]!="development" or "fictional" not in game["exercise_context"].lower():
            raise ValueError("Unreviewed roleplay")
        for m in game["messages"]:
            if m["role"]=="user":
                archive[label].append(m["content"])
    norm=lambda s:" ".join(s.lower().split())
    assert not ({norm(q) for _,q in HOLD} & {norm(q) for data in (*TRAIN.values(),*archive.values()) for q in data})
    candidate=fit(TRAIN,archive)
    predicted=[classify(q,candidate) for k,q in HOLD]
    controls=[classify(q,candidate) for q in CONTROLS]
    good=sum(p==k for (k,_),p in zip(HOLD,predicted))
    wrong=sum(p is not None and p!=k for (k,_),p in zip(HOLD,predicted))
    false=sum(x is not None for x in controls)
    covered=len({p for (k,_),p in zip(HOLD,predicted) if k==p})
    report={"training_original":sum(map(len,TRAIN.values())),"training_existing_fictional_turns":sum(map(len,archive.values())),
            "out_of_scope_rejected":len(CONTROLS)-false,"out_of_scope_total":len(CONTROLS),
            "correct_holdout":good,"total_holdout":len(HOLD),"wrong_holdout":wrong,"skills_covered":covered,
            "holdout_predictions":predicted,"control_predictions":controls,
            "enabled":good>=14 and wrong==0 and false==0 and covered==8}
    print(json.dumps(report),flush=True)
    (root/"cpu-finetune"/"live-coach-training.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    if report["enabled"]:
        MODEL_FILE.write_text(json.dumps({"enabled":True,"model":candidate},sort_keys=True,indent=2)+"\n",encoding="utf8")
    return 0 if report["enabled"] else 2

if __name__=="__main__": raise SystemExit(main())
