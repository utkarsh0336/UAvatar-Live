"""Nancy Sales: metadata-only archive review; hash only explicitly cleared entries.

Pass an approved private JSON manifest separately with --manifest. The verifier
does not authenticate licenses or consent; it checks structure and eligibility.
No files are extracted, uploaded or used to train by this command.
"""
from argparse import ArgumentParser
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
SCENARIOS = {"listening", "price_objection", "interruption_resume", "clear_refusal"}
VALID_SPLITS = {"train", "eval"}
ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def review(z, manifest):
    members = [x for x in z.infolist() if not x.is_dir()]
    videos = {x.filename for x in members if Path(x.filename).suffix.lower() in VIDEO}
    archive_duplicates = {name for name, n in Counter(x.filename for x in members).items() if n > 1}
    eligible = []
    group_split = {}
    groups = {}
    used_hashes = set()
    for row in manifest:
        if row.get("status") != "cleared_for_training":
            continue
        name = row.get("member", "")
        group = row.get("capture_group", "")
        split = row.get("split")
        scenario = row.get("scenario")
        angle = row.get("angle")
        digest = row.get("sha256", "")
        permission = row.get("permission_ref", "")
        if not (name in videos and name not in archive_duplicates and ":" not in name
                and not name.startswith("/") and "\\" not in name
                and ".." not in name.split("/") and ID.fullmatch(group)
                and ID.fullmatch(permission) and split in VALID_SPLITS
                and scenario in SCENARIOS and angle in {"front", "45"}
                and re.fullmatch(r"[0-9a-f]{64}", digest)
                and row.get("synthetic") is False
                and row.get("ai_training_approval") is True
                and row.get("same_character_motion_approval") is True
                and row.get("audio_and_likeness_approval") is True
                and row.get("commercial_approval") is True):
            raise ValueError("Cleared entry is missing a required permission or valid field.")
        if group in group_split and group_split[group] != (split, scenario):
            raise ValueError("A take cannot cross evaluation splits or scenarios.")
        group_split[group] = (split, scenario)
        seen_angles = groups.setdefault(group, set())
        if digest in used_hashes or angle in seen_angles:
            raise ValueError("Duplicate media or duplicate camera angle within a take.")
        size = z.getinfo(name).file_size
        if not 0 < size <= 1_000_000_000:
            raise ValueError("Review clip duration and size manually before hashing.")
        with z.open(name) as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("Clip bytes do not match the approved manifest.")
        eligible.append((group, name))
        used_hashes.add(digest)
        seen_angles.add(angle)
    paired = {group for group, angles in groups.items() if angles == {"front", "45"}}
    cards = Counter((group_split[group][0], group_split[group][1]) for group in paired)
    return {"archive_members":len(members), "archive_video_entries":len(videos),
            "permission_manifest_supplied":bool(manifest), "checked_cleared_clip_entries":len(eligible),
            "paired_take_groups":len(paired),
            "coverage": {s:{k:cards[(s,k)] for k in sorted(SCENARIOS)} for s in sorted(VALID_SPLITS)},
            "all_scenarios_have_train_and_eval_pair": all(cards[(s,k)] for s in VALID_SPLITS for k in SCENARIOS),
            "manual_gate":"Verify permissions, audio separation and sync, frame rate, pose visibility and renderer compatibility."}


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--manifest",type=Path)
    args = p.parse_args()
    rows = json.loads(args.manifest.read_text(encoding="utf-8")) if args.manifest else []
    with ZipFile(args.archive) as z:
        print(json.dumps(review(z, rows), indent=2))


if __name__ == "__main__":
    main()
