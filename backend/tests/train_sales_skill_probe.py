"""CPU-only pilot training experiment on original, English synthetic roleplays.

Read exactly two named inputs from the user's ZIP without extracting it.
Train a tiny token classifier locally; print scores, never raw dialogue.
This is a skill-router experiment, not model training for the avatar.
"""
from argparse import ArgumentParser
from collections import Counter
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

BASE = "05_Training_And_Evaluation/"
TRAIN = BASE + "nancy_sales_roleplays_train.jsonl"
EVAL = BASE + "nancy_sales_eval_holdout.jsonl"
AUGMENT = "04_Skill_Switching/DS30_Nancy_Sales_Skill_Switching.json"
STABLE_SKILLS = {
    "M01-S01": "cold_call", "M01-S02": "b2b", "M01-S03": "b2c", "M01-S04": "product_demo",
    "M01-S05": "objection_handling", "M01-S06": "negotiation", "M01-S07": "closing",
    "M01-S08": "follow_up",
}
ID = re.compile(r"^[TE]\d{2}$")


def words(text):
    return re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower())


def rows(archive, name):
    member = archive.getinfo(name)
    if member.file_size > 100_000:
        raise ValueError("Unexpectedly large JSONL input")
    return [json.loads(x) for x in archive.read(member).splitlines() if x.strip()]


def load(archive):
    train, holdout = rows(archive, TRAIN), rows(archive, EVAL)
    combined = train + holdout
    assert all(ID.fullmatch(x["id"]) for x in combined)
    assert len({x["id"] for x in combined}) == len(combined)
    assert all(x["id"].startswith("T") and x["origin"] == "original synthetic roleplay"
               and x["approved_for_public_deployment"] is False for x in train)
    assert all(x["id"].startswith("E") and x["split"] == "holdout_only" for x in holdout)
    en = [x for x in train if x["language"] == "en"]
    snippets = {" ".join(words(y["text"])) for item in en for y in item["dialogue"] if y["role"] == "prospect"}
    assert not any(" ".join(words(x["stimulus"])) in snippets for x in holdout)
    return en, holdout, len(train) - len(en)


def augment(archive, heldout):
    member = archive.getinfo(AUGMENT)
    if member.file_size > 100_000:
        raise ValueError("Unexpectedly large augmentation input")
    doc = json.loads(archive.read(member))
    if not doc["source"].startswith("Original synthetic examples"):
        raise ValueError("Unsupported augmentation provenance")
    holdout_lines = {" ".join(words(row["stimulus"])) for row in heldout}
    examples = []
    groups = set()
    for c in doc["conversations"]:
        if c["language"] != "English":
            continue
        for turn in c["turns"]:
            label = STABLE_SKILLS.get(turn.get("expected_skill"))
            if label and turn["action"] in {"start", "switch"}:
                text = turn["customer"]
                if " ".join(words(text)) in holdout_lines:
                    raise ValueError("Exact text overlap between training and held-out test")
                examples.append({"skills":[label], "dialogue":[{"role":"prospect","text":text}]})
                groups.add(c["id"])
    return examples, groups


def train(examples):
    labels = Counter()
    per_label = {}
    vocab = set()
    for row in examples:
        bag = Counter(word for turn in row["dialogue"] if turn["role"] == "prospect" for word in words(turn["text"]))
        for label in set(row["skills"]):
            labels[label] += 1
            per_label.setdefault(label, Counter()).update(bag)
        vocab.update(bag)
    return labels, per_label, vocab


def predict(text, model):
    labels, by_label, vocab = model
    tokens = [word for word in words(text) if word in vocab]
    if not tokens:
        return None
    scores = {}
    for label, freq in labels.items():
        bag = by_label[label]
        mass = sum(bag.values()) + len(vocab)
        scores[label] = math.log(freq / sum(labels.values())) + sum(
            math.log((bag[word] + 1)/mass) for word in tokens)
    return max(scores, key=scores.get)


def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=Path)
    args = ap.parse_args()
    with ZipFile(args.archive) as archive:
        examples, heldout, skipped_non_en = load(archive)
        extra, groups = augment(archive, heldout)
    model = train(examples)
    expanded = train(examples + extra)
    outcomes = [{"id":x["id"], "expected":x["skill"], "original":predict(x["stimulus"], model),
                 "augmented":predict(x["stimulus"], expanded)} for x in heldout]
    print(json.dumps({"mode":"evaluation-only", "original_training_scenarios":len(examples),
                      "non_english_roleplays_excluded":skipped_non_en, "heldout_scenarios":len(heldout),
                      "augmentation_turns":len(extra), "augmentation_conversations":len(groups),
                      "learned_labels":sorted(expanded[0]), "top1_original":sum(r["expected"]==r["original"] for r in outcomes),
                      "top1_augmented":sum(r["expected"]==r["augmented"] for r in outcomes),
                      "outcomes":outcomes, "enabled_in_voice":False}, indent=2))


if __name__ == "__main__":
    main()
